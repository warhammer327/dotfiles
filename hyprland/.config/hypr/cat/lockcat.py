#!/usr/bin/env python3
"""Animate a pixel cat along the bottom of the lock screen.

hyprlock can't move widgets, so this redraws a transparent strip PNG that an
`image { reload_time = 0 }` widget shows, and sends hyprlock SIGUSR2 to reload
it. NEVER send SIGUSR1: that unlocks hyprlock.

  lockcat.py --init             write the first frame and exit
  lockcat.py --pid <hyprlock>   animate until that process exits
  lockcat.py --debug N DIR      write N frames to DIR, no signals
"""
import argparse
import os
import random
import signal
import sys
import time
from collections import deque
from pathlib import Path

from PIL import Image

SPRITES = Path(__file__).resolve().parent / "sprites"
OUT = Path("/tmp/lockcat-hdmi.png")
W, H = 1920, 260
FPS = 12
STEP = 3              # px per tick while walking (keeps paws from skating)
MARGIN = 10
POUNCE_ROOM = 120     # px of free floor needed in front for a pounce
MIN_S, MAX_S = 20, 120  # how long each walk / sit / sleep lasts (s)


def sec(s):
    return max(1, round(s * FPS))


def load():
    """{(anim, dir): [frames]} from sprites/<anim>_<NN>_<l|r>.png"""
    out = {}
    for p in sorted(SPRITES.glob("*_*_*.png")):
        anim, idx, d = p.stem.rsplit("_", 2)
        out.setdefault((anim, d), []).append(Image.open(p).convert("RGBA"))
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
        self.x = random.randint(MARGIN + 100, W - MARGIN - 100)   # centre of the cat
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
            for _ in range(walk // 2):
                self.q.append(("walk", frame % 6, 2, STEP))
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
        self.q.extend([("pounce", 0, sec(0.6), 0), ("pounce", 1, 2, 8),
                       ("pounce", 2, 3, 12), ("pounce", 3, 2, 6),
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
        w_pounce = self.w_pounce if room > POUNCE_ROOM + 100 else 0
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


def write(img, path=OUT):
    tmp = path.with_suffix(".tmp.png")
    img.save(tmp, compress_level=1)
    os.replace(tmp, path)   # atomic: hyprlock never reads half a frame


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def catches_usr2(pid):
    """True if pid installed a SIGUSR2 handler (else the signal would kill it)."""
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("SigCgt:"):
                return bool(int(line.split()[1], 16) >> (signal.SIGUSR2 - 1) & 1)
    except OSError:
        pass
    return False


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--init", action="store_true")
    g.add_argument("--pid", type=int)
    g.add_argument("--debug", nargs=2, metavar=("N", "DIR"))
    a = ap.parse_args()

    cat = Cat(load())
    cat.tick()
    if a.init:
        write(cat.render())
        return
    if a.debug:
        n, d = int(a.debug[0]), Path(a.debug[1])
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            cat.tick()
            write(cat.render(), d / f"{i:04d}.png")
        return

    # give hyprlock a moment to install its signal handlers
    for _ in range(50):
        if catches_usr2(a.pid) or not alive(a.pid):
            break
        time.sleep(0.1)
    if not catches_usr2(a.pid):
        print("lockcat: hyprlock does not handle SIGUSR2; not animating", file=sys.stderr)
        return 1

    period = 1 / FPS
    nxt = time.monotonic()
    while alive(a.pid):
        cat.tick()
        write(cat.render())
        try:
            os.kill(a.pid, signal.SIGUSR2)
        except ProcessLookupError:
            break
        nxt += period
        time.sleep(max(0, nxt - time.monotonic()))
    OUT.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
