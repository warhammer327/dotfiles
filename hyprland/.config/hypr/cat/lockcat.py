#!/usr/bin/env python3
"""Animate a pixel cat along the bottom of the lock screen.

hyprlock can't move widgets, so the cat is redrawn by this script and
hyprlock only re-reads a file. Two modes (pick one in lock.sh):

  text  (default, ~10 fps) the cat is drawn as Pango markup of coloured
        half-block characters into /tmp/lockcat-hdmi.txt, which a
        `label { text = cmd[update:100] cat ... }` widget shows. hyprlock runs
        that command on its resource worker thread (not the input/render
        loop), skips an update if the previous one is still running, frees the
        old texture each time, and no signals are involved.
  image (1 fps) a transparent strip PNG that an `image { reload_time = 1 }`
        widget re-reads by mtime. reload_time is whole seconds, so 1 fps max.
        Falls back to this if PyGObject/Pango is missing.

Do NOT drive it with SIGUSR2: hyprlock's SIGUSR2 handler (v0.9.8) locks a mutex
and allocates inside the signal handler, so frequent signals eventually
deadlock hyprlock and leave the screen locked and frozen. NEVER send SIGUSR1
either: that unlocks hyprlock.

  lockcat.py [--mode M] --init             write the first frame and exit
  lockcat.py [--mode M] --pid <hyprlock>   animate until that process exits
  lockcat.py [--mode M] --debug N DIR      write N frames to DIR
"""
import argparse
import os
import random
import sys
import time
from collections import deque
from pathlib import Path

from PIL import Image

SPRITES = Path(__file__).resolve().parent / "sprites"
OUT = Path("/tmp/lockcat-hdmi.png")
OUT_TXT = Path("/tmp/lockcat-hdmi.txt")
FONT = "CaskaydiaMono Nerd Font Mono"  # must match the cat label's font_family
FONT_SIZE = 2    # must match the cat label's font_size
COLOUR_STEP = 17 # text mode colour step (0, 17, ... 255: one hex digit/channel)
GREY_TOL = 32    # text mode: pixels this close to neutral are drawn pure grey
SCALE = 2             # sprite magnification (nearest-neighbour, stays pixel-crisp)
W, H = 1920, 280      # H must match `size` of the image widget in hyprlock.conf
FPS = 12              # simulation rate (keeps gait/timings natural)
SHOW_EVERY = 1.0      # image mode: s between written frames; must match reload_time
STRIDE = 6 * SCALE    # px moved per walk frame: how far the planted paws shift
                      # between frames in sprites/walk_*, so the paws don't skate
WALK_TICKS = 2        # ticks each walk frame is shown (6 frames/s at FPS 12)
MARGIN = 10
POUNCE_ROOM = 120 * SCALE  # px of free floor needed in front for a pounce
MIN_S, MAX_S = 20, 120  # how long each walk / sit / sleep lasts (s)


def sec(s):
    return max(1, round(s * FPS))


def load():
    """{(anim, dir): [frames]} from sprites/<anim>_<NN>_<l|r>.png"""
    out = {}
    for p in sorted(SPRITES.glob("*_*_*.png")):
        anim, idx, d = p.stem.rsplit("_", 2)
        im = Image.open(p).convert("RGBA")
        im = im.resize((im.width * SCALE, im.height * SCALE), Image.NEAREST)
        out.setdefault((anim, d), []).append(im)
    return out


class Cat:
    def __init__(self, sprites):
        self.s = sprites
        self.dir = random.choice((-1, 1))
        self.q = deque()      # steps: (anim, frame, ticks, dx_per_tick)
        self.cur = None
        self.left = 0
        # a new mood every lock: energetic cats walk/pounce more, lazy ones nap
        self.energy = random.uniform(0.4, 1.6)
        self.w_pounce = random.uniform(0.05, 0.25) * self.energy
        self.w_sleep = random.uniform(0.15, 0.45) / self.energy
        self.w_idle = random.uniform(0.3, 0.7)
        # start anywhere on the floor, doing anything (asleep, sitting, walking)
        self.x = random.randint(MARGIN + 100 * SCALE, W - MARGIN - 100 * SCALE)   # centre of the cat
        random.choice((self.plan_walk, self.plan_idle, self.plan_sleep))()

    # ---- behaviour -------------------------------------------------------
    @staticmethod
    def budget():
        """Ticks one behaviour lasts: random MIN_S..MAX_S seconds."""
        return sec(random.uniform(MIN_S, MAX_S))

    def plan_walk(self):
        total = self.budget()
        legs = random.randint(1, 3)             # walk in 1-3 legs, maybe turning between
        frame = random.randrange(6)
        for n in range(legs):
            pause = sec(random.uniform(0.4, 1.5)) if n < legs - 1 else 0
            walk = max(2, total // (legs - n) - pause)
            total -= walk + pause
            for _ in range(walk // WALK_TICKS):
                # move once, as the pose changes, then hold: body and legs
                # stay in step instead of gliding while a pose is held
                self.q.append(("walk", frame % 6, 1, STRIDE))
                self.q.append(("walk", frame % 6, WALK_TICKS - 1, 0))
                frame += 1
            if pause:
                self.q.append(("idle", 0, pause, 0))
                if random.random() < 0.6:
                    self.q.append(("turn", 0, 0, 0))
        self.q.append(("decide", 0, 0, 0))

    def plan_idle(self):
        total = self.budget()
        meow = [("meow", 0, sec(0.3), 0), ("meow", 1, sec(0.4), 0),
                ("meow", 2, sec(0.7), 0), ("meow", 3, sec(0.5), 0)]
        if random.random() < random.uniform(0.15, 0.45):
            total -= sum(m[2] for m in meow)
        else:
            meow = []
        while total > sec(1.5):
            hold = min(total - sec(0.5), sec(random.uniform(1, 5)))
            twitch = ("idle", 1, sec(0.5), 0) if random.random() < 0.5 \
                else ("idle", 2, sec(0.25), 0)                # tail flick / blink
            self.q.extend([("idle", 0, hold, 0), twitch])
            total -= hold + twitch[2]
        self.q.append(("idle", 0, max(1, total), 0))
        self.q.extend(meow)
        self.plan_walk()

    def plan_pounce(self):
        self.q.extend([("pounce", 0, sec(0.6), 0), ("pounce", 1, 2, 8 * SCALE),
                       ("pounce", 2, 3, 12 * SCALE), ("pounce", 3, 2, 6 * SCALE),
                       ("pounce", 4, sec(0.6), 0)])
        self.plan_walk()

    def plan_sleep(self):
        total = self.budget()
        wake = [("sleep", 2, sec(random.uniform(0.5, 1.5)), 0),
                ("sleep", 3, sec(random.uniform(0.8, 2)), 0)]
        total -= sum(w[2] for w in wake)
        breath = sec(random.uniform(1.2, 2.2))
        i = 0
        while total > 0:                                       # breathing
            self.q.append(("sleep", i % 2, min(breath, total), 0))
            total -= breath
            i += 1
        self.q.extend(wake)
        self.plan_walk()

    def decide(self):
        room = (W - MARGIN - self.x) if self.dir > 0 else (self.x - MARGIN)
        w_pounce = self.w_pounce if room > POUNCE_ROOM + 100 * SCALE else 0
        # every option ends by walking again, so walks never chain past MAX_S
        random.choices((self.plan_pounce, self.plan_sleep, self.plan_idle),
                       weights=(w_pounce, self.w_sleep, self.w_idle))[0]()

    # ---- per tick --------------------------------------------------------
    def frame(self):
        anim, idx = self.cur[0], self.cur[1]
        return self.s[(anim, "r" if self.dir > 0 else "l")][idx]

    def tick(self):
        while self.left <= 0:
            step = self.q.popleft()
            if step[0] == "decide":
                self.decide()
                continue
            if step[0] == "turn":
                self.dir = -self.dir
                continue
            self.cur, self.left = step, step[2]
        self.left -= 1
        dx = self.cur[3]
        if dx:
            half = self.frame().width // 2
            nx = self.x + self.dir * dx
            if nx - half < MARGIN or nx + half > W - MARGIN:
                self.dir = -self.dir      # turn around at the edge
            else:
                self.x = nx
        half = self.frame().width // 2
        self.x = max(MARGIN + half, min(self.x, W - MARGIN - half))

    def render(self):
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sp = self.frame()
        img.alpha_composite(sp, (self.x - sp.width // 2, H - MARGIN - sp.height))
        return img


class TextRenderer:
    """Draws a frame as Pango markup: each character cell is one sprite pixel
    wide and two tall (upper/lower half block with fg/bg colours). The cat is
    moved right by one block with letter_spacing per line, so a frame
    stays ~20-40 KB however far right the cat is. Cell metrics are measured
    with the same Pango/fontconfig hyprlock uses.

    hyprlock draws label text with alpha 1 and then multiplies the whole
    texture by the label colour's alpha, so the label colour must be OPAQUE
    and empty cells are hidden per glyph with fgalpha="1" (1/65536)."""

    PAD = '<span fgalpha="1" letter_spacing="{}">\u2580</span>'

    def __init__(self, sprites):
        import gi
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        import cairo
        from gi.repository import Pango, PangoCairo
        cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        self._layout = PangoCairo.create_layout(cr)
        self._layout.set_font_description(Pango.FontDescription(f"{FONT} {FONT_SIZE}"))
        self._scale = Pango.SCALE
        self.cw = self.size("\u2580" * 100)[0] / 100          # px per column
        self.rh = self.size("\n".join(["\u2580"] * 100))[1] / 100   # px per row
        if not (self.cw > 0 and self.rh > 0):
            raise RuntimeError("bad font metrics")
        big = 1000 * 1024
        # letter_spacing only shows when a glyph follows, so measure with one
        self.pad0 = self.size(self.PAD.format(0) + "\u2580")[0] - self.cw
        self.slope = (self.size(self.PAD.format(big) + "\u2580")[0] - self.cw - self.pad0) / big
        if self.slope <= 0:
            raise RuntimeError("letter_spacing not supported")
        self.frames = {k: [self.convert(im) for im in v] for k, v in sprites.items()}

    def size(self, markup):
        self._layout.set_markup(markup, -1)
        w, h = self._layout.get_size()
        return w / self._scale, h / self._scale

    def convert(self, im):
        """Scaled sprite -> list of markup lines, same on-screen size."""
        cols = max(1, round(im.width / self.cw))
        rows = max(1, round(im.height / self.rh))
        im = im.resize((cols, rows * 2), Image.NEAREST)
        px = im.load()

        def col(x, y):
            r, g, b, a = px[x, y]
            if a < 128:
                return None
            # fixed colour steps (no adaptive palette: those tint the black
            # fur green/brown). Near-neutral pixels become pure grey, rounded
            # down so the fur stays dark; this also merges the source's colour
            # noise into long runs, which keeps the markup small.
            if max(r, g, b) - min(r, g, b) < GREY_TOL:
                v = (r * 299 + g * 587 + b * 114) // 1000 // COLOUR_STEP
                return "#" + "%x" % (v * COLOUR_STEP >> 4) * 3
            return "#%x%x%x" % tuple(min(255, round(c / COLOUR_STEP) * COLOUR_STEP) >> 4
                                     for c in (r, g, b))

        lines = []
        for y in range(0, rows * 2, 2):
            runs = []                          # [(glyph, fg, bg), count]
            for x in range(cols):
                t, b = col(x, y), col(x, y + 1)
                if t and b:
                    # same colour: background only (fills the whole cell, so
                    # no hairline seams between rows like a full-block glyph)
                    key = ("\u2580", None, t) if t == b else ("\u2580", t, b)
                elif t:
                    key = ("\u2580", t, None)
                elif b:
                    key = ("\u2584", b, None)
                else:
                    key = ("\u2580", None, None)   # invisible, exact cell width
                if runs and runs[-1][0] == key:
                    runs[-1][1] += 1
                else:
                    runs.append([key, 1])
            out = []
            for (g, fg, bg), n in runs:
                if fg is None and bg is None:
                    out.append(f'<span fgalpha="1">{g * n}</span>')
                elif fg is None:
                    out.append(f'<span fgalpha="1" bgcolor="{bg}">{g * n}</span>')
                elif bg is None:
                    out.append(f'<span color="{fg}">{g * n}</span>')
                else:
                    out.append(f'<span color="{fg}" bgcolor="{bg}">{g * n}</span>')
            lines.append("".join(out))
        return lines

    def render(self, cat):
        anim, idx = cat.cur[0], cat.cur[1]
        lines = self.frames[(anim, "r" if cat.dir > 0 else "l")][idx]
        left = cat.x - cat.frame().width // 2
        pad = self.PAD.format(round((left - self.pad0) / self.slope)) if left > self.pad0 else ""
        return "\n".join(pad + ln for ln in lines)

    def key(self, cat):
        return (cat.cur[0], cat.cur[1], cat.dir, cat.x)


def write(img, path=OUT):
    tmp = path.with_suffix(".tmp.png")
    img.save(tmp, compress_level=1)
    os.replace(tmp, path)   # atomic: hyprlock never reads half a frame


def write_text(text, path=OUT_TXT):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("text", "image"), default="text")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--init", action="store_true")
    g.add_argument("--pid", type=int)
    g.add_argument("--debug", nargs=2, metavar=("N", "DIR"))
    a = ap.parse_args()

    sprites = load()
    cat = Cat(sprites)
    cat.tick()
    txt = None
    if a.mode == "text":
        try:
            txt = TextRenderer(sprites)
        except Exception as e:  # no PyGObject/Pango/font: fall back to 1 fps
            print(f"lockcat: text mode unavailable ({e}); using image mode", file=sys.stderr)

    if a.debug:
        n, d = int(a.debug[0]), Path(a.debug[1])
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            cat.tick()
            if txt:
                write_text(txt.render(cat), d / f"{i:04d}.txt")
            else:
                write(cat.render(), d / f"{i:04d}.png")
        return

    # the widget of the unused mode gets an empty frame
    if txt:
        write(Image.new("RGBA", (1, 1)))
    else:
        write_text("")
    if a.init:
        write_text(txt.render(cat)) if txt else write(cat.render())
        return

    try:
        if txt:
            run_text(cat, txt, a.pid)
        else:
            run_image(cat, a.pid)
    finally:
        OUT.unlink(missing_ok=True)
        OUT_TXT.unlink(missing_ok=True)


def run_text(cat, txt, pid):
    # simulate at FPS and rewrite the file only when the picture changes;
    # hyprlock polls it on its own label timer (no signals, see docstring)
    period = 1 / FPS
    nxt = time.monotonic()
    last = None
    while alive(pid):
        cat.tick()
        k = txt.key(cat)
        if k != last:
            write_text(txt.render(cat))
            last = k
        nxt += period
        time.sleep(max(0, nxt - time.monotonic()))


def run_image(cat, pid):
    # simulate at FPS but only write a frame every SHOW_EVERY s; hyprlock
    # picks it up on its own reload timer (no signals, see module docstring)
    ticks = max(1, round(FPS * SHOW_EVERY))
    nxt = time.monotonic()
    shown = cat.cur[:2]
    while alive(pid):
        # brief poses (blink, tail flick, meow) last < 1 s; show the first new
        # pose of this second rather than whatever the last tick landed on,
        # or a sitting cat looks frozen
        pick = None
        for _ in range(ticks):
            cat.tick()
            if pick is None and cat.cur[:2] != shown:
                pick = cat.render()
                shown = cat.cur[:2]
        write(pick or cat.render())
        nxt += SHOW_EVERY
        time.sleep(max(0, nxt - time.monotonic()))

if __name__ == "__main__":
    sys.exit(main())
