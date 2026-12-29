#!/usr/bin/env python3
"""Cut a photo into the few small pictures a staged zoom needs, and write the scene script for it.

The badge hangs upright (11 LEDs wide, 44 high). The zoom goes from a tall strip of the photo into a point of
it, 18 times in all. Instead of one large picture there are four small ones, each holding just what the
display can show at the end of its stage (1 pixel = 1 LED there):

  A  33 x 132   the whole strip          zoom 1/3 -> 1    ends on a third of it      (2,178 bytes)
  B  33 x 132   that third               zoom 1/3 -> 1    ends on a third of that    (2,178 bytes)
  C  22 x  88   that ninth               zoom 1/2 -> 1    ends on half of it         (  968 bytes)
  D  11 x  44   the last picture, shown as it is                                     (  242 bytes)

All four are cut from one "master" of 198 x 792 on the same grid, so the last picture of a stage and the
first of the next show the same thing, pixel on LED.

  zoomstages.py PHOTO NAME --strip X,Y,W --blue CX,CY --green CX,CY [--usb right|left]

  --strip   left, top and width of the tall strip in photo pixels (height = 4 x width)
  --blue    middle of the second stage in photo pixels (snapped to the grid)
  --green   middle of the last picture in photo pixels (snapped to the grid)
  --usb     where the USB socket is when the badge lies level and readable; it then points down

Writes gfx/NAME_a.png .. gfx/NAME_d.png and gfx/NAME.fx.
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MW, MH = 198, 792  # the master: 18 x the display
# Light of the engine's levels 0..15 (15 = full). Even steps since firmware "fastled" of 2026-12-29 16:30
# (measured with the webcam as a light meter: within 4 % of even; docs/led-level-calibration.md).
LIGHT = np.arange(16.0)


def box(a, k):
    h, w = a.shape
    return a.reshape(h // k, k, w // k, k).mean(axis=(1, 3))


def declutter(m, regs, k):
    """Flatten small detail with a median whose radius grows with the distance from where the zoom ends.

    A spot of the picture is on the display only until the zoom has passed it. px[y, x] is the size of an LED
    (in master pixels) at the moment that spot leaves; detail smaller than about k of those LEDs is never
    seen as a shape, only as noise, so it is removed. The place the zoom ends at keeps everything."""
    px = np.full(m.shape, 18.0)
    for i in range(3):
        r, n = regs[i], regs[i + 1]
        for f in np.linspace(0, 1, 60):
            w = r[2] * (n[2] / r[2]) ** f  # width of what is in view
            g = (r[2] - w) / (r[2] - n[2])
            cx = r[0] + r[2] / 2 + (n[0] + n[2] / 2 - r[0] - r[2] / 2) * g
            cy = r[1] + r[3] / 2 + (n[1] + n[3] / 2 - r[1] - r[3] / 2) * g
            x0, y0 = max(0, round(cx - w / 2)), max(0, round(cy - 2 * w))
            px[y0:round(cy + 2 * w), x0:round(cx + w / 2)] = w / 11
    px = np.asarray(Image.fromarray(np.rint(px * 10).astype(np.uint8)).filter(ImageFilter.BoxBlur(3)), dtype=float) / 10
    rad = k * (px - 1)  # nothing is taken away where the zoom ends
    radii = [0, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32]
    src = Image.fromarray(np.rint(m * 255).astype(np.uint8))
    lv = [m] + [np.asarray(src.filter(ImageFilter.MedianFilter(2 * r + 1)), dtype=float) / 255 for r in radii[1:]]
    out = np.zeros_like(m)
    for j in range(len(radii) - 1):
        lo, hi = radii[j], radii[j + 1]
        f = np.clip((rad - lo) / (hi - lo), 0, 1)
        sel = (rad >= lo) & ((rad < hi) | (j == len(radii) - 2))
        out[sel] = (lv[j] * (1 - f) + lv[j + 1] * f)[sel]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo")
    p.add_argument("name")
    p.add_argument("--strip", required=True)
    p.add_argument("--blue", required=True)
    p.add_argument("--green", required=True)
    p.add_argument("--usb", choices=("right", "left"), default="right")
    p.add_argument("--smooth", type=float, default=0, help="flatten small detail: radius in LEDs at the moment "
                   "a spot leaves the display (0 = off)")
    p.add_argument("--contrast", type=float, default=1, help="1 = as it is, 2 = strong S curve")
    p.add_argument("--floor", type=float, default=0.1, help="the darkest tone, 0..1 (0 = LEDs off)")
    p.add_argument("--octave", type=int, default=2200, help="ms for every doubling of the zoom")
    p.add_argument("--hold", type=int, default=1500, help="ms the first and the last picture stand still")
    a = p.parse_args()

    sx, sy, sw = (float(v) for v in a.strip.split(","))
    s = sw / MW  # photo pixels per master pixel
    im = Image.open(a.photo).convert("L")
    if sx < 0 or sy < 0 or sx + sw > im.width or sy + 4 * sw > im.height + 0.5:
        raise SystemExit("the strip does not fit in the photo")
    m = np.asarray(im.resize((MW, MH), Image.BOX, box=(sx, sy, sx + sw, sy + 4 * sw)), dtype=float) / 255

    def snap(cx, cy, w, h, grid, lo):  # origin of a w x h block around a photo point, on the grid, inside lo
        x = round(((cx - sx) / s - w / 2 - lo[0]) / grid) * grid + lo[0]
        y = round(((cy - sy) / s - h / 2 - lo[1]) / grid) * grid + lo[1]
        return (min(max(x, lo[0]), lo[0] + lo[2] - w), min(max(y, lo[1]), lo[1] + lo[3] - h))

    bcx, bcy = (float(v) for v in a.blue.split(","))
    gcx, gcy = (float(v) for v in a.green.split(","))
    A = (0, 0, MW, MH)
    B = snap(bcx, bcy, 66, 264, 6, A) + (66, 264)
    D0 = snap(gcx, gcy, 11, 44, 1, B)
    C = snap(sx + (D0[0] + 5.5) * s, sy + (D0[1] + 22) * s, 22, 88, 2, B) + (22, 88)
    D = snap(gcx, gcy, 11, 44, 1, C) + (11, 44)
    regs = [A, B, C, D]

    if a.smooth > 0:
        m = declutter(m, regs, a.smooth)

    # Brightness: every stage gets its own stretch (its darkest 2 % to nearly dark, its brightest 2 % to
    # full), and inside a picture the stretch of the next stage takes over around the place the zoom goes to,
    # so nothing jumps at the change of pictures.
    def stretch(r, con):
        part = m[r[1]:r[1] + r[3], r[0]:r[0] + r[2]]
        lo, hi = np.percentile(part, [2, 98])
        v = np.clip((m - lo) / max(hi - lo, 0.05), 0, 1)
        if con != 1:  # an S curve about the middle: fewer half tones, clearer shapes
            v = np.where(v < 0.5, 0.5 * (2 * v) ** con, 1 - 0.5 * (2 - 2 * v) ** con)
        return v * (1 - a.floor) + a.floor
    yy, xx = np.mgrid[0:MH, 0:MW]
    tone = stretch(A, a.contrast)
    for r in regs[1:]:
        # 1 inside the region, falling softly to 0 one and a half region widths outside it
        dx = np.maximum(np.maximum(r[0] - xx, xx - (r[0] + r[2] - 1)), 0)
        dy = np.maximum(np.maximum(r[1] - yy, yy - (r[1] + r[3] - 1)), 0)
        wgt = np.clip(1 - np.hypot(dx, dy / 2) / (r[2] * 1.5), 0, 1)
        wgt = wgt * wgt * (3 - 2 * wgt)
        # the last picture keeps its half tones: it is what the zoom is for
        tone = tone * (1 - wgt) + stretch(r, 1 + (a.contrast - 1) * (0.3 if r is D else 1)) * wgt
    lin = tone ** 2.2  # light as the LEDs give it

    rot = Image.ROTATE_90 if a.usb == "right" else Image.ROTATE_270
    lines = [f"# {a.name}: a zoom in four small pictures (tools/zoomstages.py), badge upright, USB down",
             f"# photo strip {sx:g},{sy:g} {sw:g} x {4 * sw:g}; USB socket on the {a.usb} when the badge lies level",
             "rate 76", "fade 500"]
    steps = []
    for i, (r, k) in enumerate(zip(regs, (6, 2, 1, 1))):
        want = box(lin[r[1]:r[1] + r[3], r[0]:r[0] + r[2]], k) * 15
        lv = np.abs(want[..., None] - LIGHT).argmin(-1)  # the level whose measured light is nearest
        # as grey values that fxscene.py turns back into exactly these levels
        g = np.where(lv > 0, np.rint(255 * (lv / 15) ** (1 / 2.2)), 0).astype(np.uint8)
        fn = f"{a.name}_{'abcd'[i]}.png"
        pic = Image.fromarray(g).transpose(rot)
        pic.save(os.path.join(ROOT, "gfx", fn))
        lines.append(f"image {'ABCD'[i]} {fn}")
        print(f"{fn}: {pic.width} x {pic.height}, {(pic.width * pic.height + 1) // 2} bytes, "
              f"photo {sx + r[0] * s:.0f},{sy + r[1] * s:.0f} {r[2] * s:.0f} x {r[3] * s:.0f}")
        if i == 3:
            break
        n = regs[i + 1]
        # middle of the next region, off this picture's middle, in this picture's pixels (upright) ...
        ox = (n[0] + n[2] / 2 - r[0] - r[2] / 2) / k
        oy = (n[1] + n[3] / 2 - r[1] - r[3] / 2) / k
        # ... and as the stored (turned) picture has it
        tx, ty = (oy, -ox) if a.usb == "right" else (-oy, ox)
        z = r[2] / k / 11  # picture pixels per LED when the whole picture is in view
        ms = round(a.octave * np.log2(z))
        if i == 0:
            steps.append(f"view A {a.hold} zoom={1 / z:.5f},{1 / z:.5f}")
        steps.append(f"view {'ABCD'[i]} {ms} zoom={1 / z:.5f},1 start={tx:g},{ty:g}")
    steps.append(f"show D {a.hold + 500}")
    out = os.path.join(ROOT, "gfx", a.name + ".fx")
    open(out, "w").write("\n".join(lines + ["dark 300"] + steps + ["dark 400"]) + "\n")
    print(out)


if __name__ == "__main__":
    main()
