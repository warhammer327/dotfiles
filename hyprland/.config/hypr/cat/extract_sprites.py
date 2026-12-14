#!/usr/bin/env python3
"""One-off: cut the cat animation frames out of the sprite sheet.

Usage: python3 extract_sprites.py [sheet.jpg]
Writes sprites/<anim>_<NN>_r.png (as drawn) and _l.png (mirrored). Every frame
of one animation shares the same canvas size and offset, so frames line up.
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SHEET = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "Gemini_Generated_Image_wwfjviwwfjviwwfj.jpeg"
OUT = HERE / "sprites"

# Cell edges (x) and row span (y) in the 2688x1512 sheet.
SQ = [334, 670, 1006, 1342, 1678]
ROWS = {
    "idle":   (SQ, 81, 335),
    "walk":   ([334, 707, 1087, 1466, 1846, 2226, 2602], 376, 629),
    "meow":   (SQ, 670, 924),
    "pounce": ([334, 670, 1024, 1425, 1762, 2098], 965, 1240),
    "sleep":  (SQ, 1259, 1462),
}
INSET = 4          # skip the cell border line
# Drawn facing left (the rest face right or front): name their as-drawn copy _l.
FACES_LEFT = {"pounce", "sleep"}
# Frames drift inside their cells; pin the head (bbox right edge) so loops don't jump.
ALIGN_HEAD = {"walk"}
SCALE = 0.5
LIGHT = 150        # min channel value counted as paper/grid
SPREAD = 22        # max channel spread counted as unsaturated


def components(mask):
    """Label 4-connected True regions; returns list of index arrays."""
    h, w = mask.shape
    seen = np.zeros_like(mask)
    out = []
    for sy, sx in zip(*np.nonzero(mask)):
        if seen[sy, sx]:
            continue
        q = deque([(sy, sx)])
        seen[sy, sx] = True
        pts = []
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        out.append(np.array(pts))
    return out


def cut(cell: Image.Image) -> Image.Image:
    a = np.asarray(cell.convert("RGB")).astype(int)
    paper = (a.min(2) >= LIGHT) & ((a.max(2) - a.min(2)) <= SPREAD)
    fg = ~paper
    # keep the cat: largest component plus big pieces; drops frame numbers/specks
    comps = sorted(components(fg), key=len, reverse=True)
    keep = np.zeros_like(fg)
    for c in comps:
        if len(c) >= 0.02 * len(comps[0]):
            keep[c[:, 0], c[:, 1]] = True
    # refill small paper holes inside the cat (eye glints, whiskers)
    for c in components(~keep):
        ys, xs = c[:, 0], c[:, 1]
        touches = ys.min() == 0 or xs.min() == 0 or ys.max() == fg.shape[0] - 1 or xs.max() == fg.shape[1] - 1
        if not touches and len(c) < 150:
            keep[ys, xs] = True
    rgba = np.dstack([a, keep * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    sheet = Image.open(SHEET)
    for anim, (xs, y0, y1) in ROWS.items():
        frames = []
        for x0, x1 in zip(xs, xs[1:]):
            frames.append(cut(sheet.crop((x0 + INSET, y0 + INSET, x1 - INSET, y1 - INSET))))
        # common canvas: union bbox of all frames, keeping cell-relative offsets
        W = max(f.width for f in frames)
        H = frames[0].height
        canv = []
        for f in frames:
            c = Image.new("RGBA", (W, H))
            c.paste(f, (0, 0))
            canv.append(c)
        if anim in ALIGN_HEAD:
            rights = [c.getchannel("A").getbbox()[2] for c in canv]
            W2 = W + max(rights) - min(rights)
            shifted = []
            for c, r in zip(canv, rights):
                n = Image.new("RGBA", (W2, H))
                n.paste(c, (max(rights) - r, 0))
                shifted.append(n)
            canv = shifted
        boxes = [c.getchannel("A").getbbox() for c in canv]
        box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
               max(b[2] for b in boxes), max(b[3] for b in boxes))
        for i, c in enumerate(canv):
            c = c.crop(box)
            c = c.resize((round(c.width * SCALE), round(c.height * SCALE)), Image.BOX)
            al = c.getchannel("A").point(lambda v: 255 if v >= 140 else 0)
            c.putalpha(al)
            drawn, mirror = ("l", "r") if anim in FACES_LEFT else ("r", "l")
            c.save(OUT / f"{anim}_{i:02d}_{drawn}.png")
            c.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(OUT / f"{anim}_{i:02d}_{mirror}.png")
        print(f"{anim}: {len(canv)} frames, {c.size}")


if __name__ == "__main__":
    main()
