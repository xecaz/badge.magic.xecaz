#!/usr/bin/env python3
"""A zoom into a photo that goes from point to point (a zig-zag), cut into a few small pictures.

The badge hangs upright (11 LEDs wide, 44 high). The path is a list of views, each "X,Y,W": the middle of
what is seen (photo pixels) and its width (its height is 4 x W). From one view to the next the display
zooms (other width; about a fixed point, so a new middle is reached as it grows) or slides (same width:
slow at both ends). So "zoom in on A, slide to B, zoom in there" is  A,wide  A,narrow  B,narrow  B,narrower.
Every zoom gets its own picture: the part of the photo that is seen during it and during the slides after
it, as fine as the display can show at the zoom's end (1 pixel = 1 LED there).

  zoompath.py PHOTO NAME X,Y,W X,Y,W [X,Y,W ...] [--usb right|left] [--ms 2000] [--hold 1500]
              [--smooth 1] [--contrast 1.5] [--floor 0.05]

Limits (the engine's): a picture is at most 63 pixels across the badge's short side, so a stage that moves
far sideways cannot also zoom far; the tool says which stage does not fit. Needs firmware with the view
step's from=/to= (2026-12-29 17:00 or later).
Writes gfx/NAME_1.png ... and gfx/NAME.fx.
"""
import argparse
import math
import os

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIGHT = np.arange(16.0)  # light of levels 0..15: even steps since firmware "fastled" (measured 2026-12-29)


def view_at(a, b, f):
    """The view a fraction f (0..1, even in the zoom's octaves) of the way from view a to view b."""
    w = a[2] * (b[2] / a[2]) ** f
    g = (a[2] - w) / (a[2] - b[2]) if a[2] != b[2] else f
    return (a[0] + (b[0] - a[0]) * g, a[1] + (b[1] - a[1]) * g, w)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo")
    p.add_argument("name")
    p.add_argument("views", nargs="+")
    p.add_argument("--usb", choices=("right", "left"), default="right")
    p.add_argument("--ms", type=int, default=2000, help="time of every stage")
    p.add_argument("--slide", type=float, default=35, help="ms per LED of a slide")
    p.add_argument("--slide-min", type=int, default=700, help="shortest slide, ms")
    p.add_argument("--prefix", default="P", help="first letter(s) of the picture names in the scene")
    p.add_argument("--hold", type=int, default=1500, help="ms the first and the last view stand still")
    p.add_argument("--smooth", type=float, default=1)
    p.add_argument("--contrast", type=float, default=1.5)
    p.add_argument("--floor", type=float, default=0.05)
    a = p.parse_args()
    views = [tuple(float(v) for v in s.split(",")) for s in a.views]
    if len(views) < 2:
        raise SystemExit("at least two views")
    PAD = 64  # the photo's edge repeated this far out, for pictures that reach a little beyond it
    src = Image.open(a.photo).convert("L")
    # a view that would reach beyond the photo is moved back inside (its point is then off the middle)
    moved = [(min(max(v[0], v[2] / 2), src.width - v[2] / 2), min(max(v[1], 2 * v[2]), src.height - 2 * v[2]), v[2])
             for v in views]
    for v, w in zip(views, moved):
        if v != w:
            print(f"view {v[0]:g},{v[1]:g},{v[2]:g} moved to {w[0]:g},{w[1]:g} to stay inside the photo")
    views = moved
    im = Image.fromarray(np.pad(np.asarray(src), PAD, mode="edge"))
    views = [(v[0] + PAD, v[1] + PAD, v[2]) for v in views]

    # Stages: a zoom (the width changes) starts a new picture; slides (same width) that follow it use the same
    # picture, since they need the same fineness. Everything in a picture lies on its pixel grid: the view
    # at the end of the zoom exactly, the slides' ends a whole number of pixels from it. So each view's
    # middle is moved by up to half a pixel of its picture, and the next stage starts from the moved one.
    groups, cur = [], views[0]
    for nxt in views[1:]:
        if nxt[2] != cur[2] or not groups:
            groups.append(dict(r=nxt[2] / 11, moves=[]))
        g = groups[-1]
        dx, dy = round((nxt[0] - cur[0]) / g["r"]), round((nxt[1] - cur[1]) / g["r"])
        act = (cur[0] + dx * g["r"], cur[1] + dy * g["r"], nxt[2])
        g["moves"].append((cur, act))
        cur = act
    stages = []
    for k, g in enumerate(groups, 1):
        r = g["r"]
        anchor = g["moves"][0][1]  # the view the first move ends on
        vs = [g["moves"][0][0]] + [m[1] for m in g["moves"]]
        off = [(round((v[0] - anchor[0]) / r), round((v[1] - anchor[1]) / r)) for v in vs]
        left = max(math.ceil(v[2] / 2 / r - o[0] - 0.5) + 0.5 for v, o in zip(vs, off))
        right = max(math.ceil(v[2] / 2 / r + o[0] - 0.5) + 0.5 for v, o in zip(vs, off))
        up = max(math.ceil(2 * v[2] / r - o[1]) for v, o in zip(vs, off))
        down = max(math.ceil(2 * v[2] / r + o[1]) for v, o in zip(vs, off))
        if (up + down) % 2:
            down += 1
        if int(left + right) % 2 == 0:  # an odd number across, so that 11 LEDs can sit on 11 pixels
            right += 1
        pw, ph = int(left + right), up + down  # across the short side, along the long side
        if pw > 63:
            raise SystemExit(f"picture {k}: it would be {pw} pixels across (63 at most). Views of {anchor[2]:.0f} "
                             f"photo pixels reach over {pw * r:.0f} sideways here; slide at a wider view (at least "
                             f"{anchor[2] * pw / 63:.0f}) or less far.")
        box = (anchor[0] - left * r, anchor[1] - up * r, anchor[0] + right * r, anchor[1] + down * r)
        if box[0] < 0 or box[1] < 0 or box[2] > im.width or box[3] > im.height:
            raise SystemExit(f"picture {k}: needs photo area {[round(v - PAD) for v in box]}, more than {PAD} "
                             f"pixels beyond the photo ({im.width - 2 * PAD} x {im.height - 2 * PAD})")
        mid = [(left - pw / 2 + o[0], up - ph / 2 + o[1]) for o in off]  # views' middles off the picture's
        if max(abs(c) for m in mid for c in m) > 127:
            raise SystemExit(f"picture {k}: a view lies more than 127 pixels off its middle; slide less far")
        stages.append(dict(k=k, r=r, box=box, size=(pw, ph), views=vs, mid=mid))
    path = [views[0]] + [m[1] for g in groups for m in g["moves"]]

    # One "world" picture at the finest scale holds everything any stage shows; all filtering is done there.
    rf = min(s["r"] for s in stages)
    x0 = min(s["box"][0] for s in stages)
    y0 = min(s["box"][1] for s in stages)
    x1 = max(s["box"][2] for s in stages)
    y1 = max(s["box"][3] for s in stages)
    ww, wh = round((x1 - x0) / rf), round((y1 - y0) / rf)
    m = np.asarray(im.resize((ww, wh), Image.BOX, box=(x0, y0, x1, y1)), dtype=float) / 255

    def rect(v):  # a view in world pixels: x0, y0, x1, y1
        return ((v[0] - v[2] / 2 - x0) / rf, (v[1] - 2 * v[2] - y0) / rf,
                (v[0] + v[2] / 2 - x0) / rf, (v[1] + 2 * v[2] - y0) / rf)

    if a.smooth > 0:
        # size of an LED (world pixels) at the moment a spot leaves the display for good; detail smaller
        # than about --smooth of that is only noise while it is on show, and is taken out
        led = np.full(m.shape, path[0][2] / 11 / rf)
        for i in range(len(path) - 1):
            for f in np.linspace(0, 1, 80):
                v = view_at(path[i], path[i + 1], f)
                q = rect(v)
                led[max(0, round(q[1])):max(0, round(q[3])), max(0, round(q[0])):max(0, round(q[2]))] = v[2] / 11 / rf
        led = np.asarray(Image.fromarray(np.rint(np.clip(led * 10, 0, 255)).astype(np.uint8))
                         .filter(ImageFilter.BoxBlur(3)), dtype=float) / 10
        rad = a.smooth * (led - 1)
        radii = [0, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32]
        src = Image.fromarray(np.rint(m * 255).astype(np.uint8))
        lv = [m] + [np.asarray(src.filter(ImageFilter.MedianFilter(2 * r + 1)), dtype=float) / 255 for r in radii[1:]]
        out = np.zeros_like(m)
        for j in range(len(radii) - 1):
            lo, hi = radii[j], radii[j + 1]
            f = np.clip((rad - lo) / (hi - lo), 0, 1)
            sel = (rad >= lo) & ((rad < hi) | (j == len(radii) - 2))
            out[sel] = (lv[j] * (1 - f) + lv[j + 1] * f)[sel]
        m = out

    # Brightness: every view on the path gets its own stretch; around a view its stretch takes over softly.
    def stretch(v, con):
        q = [max(0, round(c)) for c in rect(v)]
        lo, hi = np.percentile(m[q[1]:q[3], q[0]:q[2]], [2, 98])
        t = np.clip((m - lo) / max(hi - lo, 0.05), 0, 1)
        if con != 1:
            t = np.where(t < 0.5, 0.5 * (2 * t) ** con, 1 - 0.5 * (2 - 2 * t) ** con)
        return t * (1 - a.floor) + a.floor
    yy, xx = np.mgrid[0:wh, 0:ww]
    tone = stretch(path[0], a.contrast)
    for i, v in enumerate(path[1:], 1):
        q = rect(v)
        dx = np.maximum(np.maximum(q[0] - xx, xx - q[2]), 0)
        dy = np.maximum(np.maximum(q[1] - yy, yy - q[3]), 0)
        wgt = np.clip(1 - np.hypot(dx, dy / 2) / ((q[2] - q[0]) * 1.5), 0, 1)
        wgt = wgt * wgt * (3 - 2 * wgt)
        last = i == len(path) - 1  # the last view keeps its half tones: it is what the zoom is for
        tone = tone * (1 - wgt) + stretch(v, 1 + (a.contrast - 1) * (0.3 if last else 1)) * wgt
    lin = Image.fromarray((tone ** 2.2).astype(np.float32), "F")  # light as the LEDs give it

    rot = Image.ROTATE_90 if a.usb == "right" else Image.ROTATE_270
    turned = (lambda x, y: (y, -x)) if a.usb == "right" else (lambda x, y: (-y, x))
    lines = [f"# {a.name}: a zoom from point to point (tools/zoompath.py), badge upright, USB down",
             "# views (photo x, y, width): " + "  ".join(f"{v[0] - PAD:.0f},{v[1] - PAD:.0f},{v[2]:.0f}" for v in path),
             "rate 76", "fade 500"]
    steps, total = [], 0
    for s in stages:
        b = [(s["box"][0] - x0) / rf, (s["box"][1] - y0) / rf, (s["box"][2] - x0) / rf, (s["box"][3] - y0) / rf]
        b = [max(0, b[0]), max(0, b[1]), min(ww, b[2]), min(wh, b[3])]  # rounding of the world's size
        want = np.asarray(lin.resize(s["size"], Image.BOX, box=b), dtype=float) * 15
        lvl = np.abs(want[..., None] - LIGHT).argmin(-1)
        g = np.where(lvl > 0, np.rint(255 * (lvl / 15) ** (1 / 2.2)), 0).astype(np.uint8)
        fn = f"{a.name}_{s['k']}.png"
        pic = Image.fromarray(g).transpose(rot)
        pic.save(os.path.join(ROOT, "gfx", fn))
        nm = f"{a.prefix}{s['k']}"
        lines.append(f"image {nm} {fn}")
        nbytes = (pic.width * pic.height + 1) // 2
        total += nbytes
        print(f"{fn}: {pic.width} x {pic.height}, {nbytes} bytes")
        for n in range(len(s["views"]) - 1):
            v0, v1 = s["views"][n], s["views"][n + 1]
            z0 = s["r"] * 11 / v0[2]
            fx, fy = turned(*s["mid"][n])
            tx, ty = turned(*s["mid"][n + 1])
            if not steps:
                steps.append(f"view {nm} {a.hold} zoom={z0:.5f},{z0:.5f} from={fx:g},{fy:g} to={fx:g},{fy:g}")
            if v0[2] != v1[2]:
                steps.append(f"view {nm} {a.ms} zoom={z0:.5f},1 from={fx:g},{fy:g} to={tx:g},{ty:g}")
            else:  # a slide: its time goes by how far it is on the display
                leds = math.hypot(tx - fx, ty - fy)
                steps.append(f"view {nm} {max(a.slide_min, round(leds * a.slide))} zoom=1,1 from={fx:g},{fy:g} "
                             f"to={tx:g},{ty:g}")
        if s is stages[-1]:
            steps.append(f"view {nm} {a.hold + 500} zoom=1,1 from={tx:g},{ty:g} to={tx:g},{ty:g}")
    out = os.path.join(ROOT, "gfx", a.name + ".fx")
    open(out, "w").write("\n".join(lines + ["dark 300"] + steps + ["dark 400"]) + "\n")
    print(f"{out}: {total} bytes of pictures")


if __name__ == "__main__":
    main()
