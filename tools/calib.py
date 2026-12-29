#!/usr/bin/env python3
"""Test pictures for judging the LEDs' brightness steps by eye: writes gfx/calib_*.png and gfx/calib.fx.

  screen 1  the 15 lit levels as bars, 1 (left) to 15 (right), a dark column between them
  A         three ramps, dark (left) to full (right): top gamma 1.0, middle 1.4, bottom 1.8
  B         three ramps: top 2.2, middle 2.6, bottom 3.0

A ramp with gamma g lights the column at x (0..1) with x^g of full light, taking the LEDs' 16 levels as
even steps of light; in-between values are mixed from two neighbouring levels over its three rows. The ramp
that looks like an even run from dark to full tells which curve a photo should be turned into levels with.
"""
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAMMAS = (1.0, 1.4, 1.8, 2.2, 2.6, 3.0)


def save(lv, name):  # levels 0..15 -> grey values that fxscene.py turns back into exactly these levels
    g = np.where(lv > 0, np.rint(255 * (lv / 15) ** (1 / 2.2)), 0).astype(np.uint8)
    Image.fromarray(g).save(os.path.join(ROOT, "gfx", name))


wedge = np.zeros((11, 44), int)
for n in range(1, 16):
    wedge[:, (n - 1) * 3:(n - 1) * 3 + 2] = n
save(wedge, "calib_wedge.png")
thr = np.array([[3, 1, 5], [5, 3, 1], [1, 5, 3]]) / 6  # row x (column mod 3): which part gets the level above
for s in range(2):
    pic = np.zeros((11, 44), int)
    for k in range(3):
        for x in range(44):
            v = 15 * (x / 43) ** GAMMAS[s * 3 + k]
            for r in range(3):
                pic[k * 4 + r, x] = min(15, int(v) + (v - int(v) > thr[r, x % 3]))
    save(pic, f"calib_ramp{s + 1}.png")
open(os.path.join(ROOT, "gfx", "calib.fx"), "w").write("""# brightness test (tools/calib.py); badge lying level
rate 76
image W calib_wedge.png
image R1 calib_ramp1.png
image R2 calib_ramp2.png
text TA A
text TB B
show W 8000
dark 300
show TA 900
show R1 8000
dark 300
show TB 900
show R2 8000
dark 600
""")
