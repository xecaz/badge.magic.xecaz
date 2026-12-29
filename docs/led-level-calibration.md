# LED level calibration with the laptop's webcam (2026-12-29, 15:45-16:15, badge 1)

Done in `~/haxx/magic.badge.demo`; ported to `~/haxx/magic.badge` the same day at the user's request.

## Why
A photo on the badge looked "way too busy". The engine and the picture converter both assumed that the 16
levels are 16 even steps of light. They are not.

## Method
- Badge 1 (mark `ff`) played `gfx/calib_levels.fx`: whole display at level 15 (1.5 s), dark (1 s), then
  levels 1..15 for 1.5 s each, dark (1 s).
- Laptop webcam (`/dev/video0`, integrated camera) as a light meter: white paper over the lens, badge about
  5 cm in front. Without the paper it does not work: exposures shorter than one display sweep (12.9 ms) catch
  only some column pairs, a different set in every picture; longer ones clip on the in-focus LED dots (the
  camera has no gain or aperture control).
- Manual exposure with `tools/camctl.py` (plain V4L2 ioctls; `v4l2-ctl` is not installed), recording and step
  finding with `tools/camlevels.py`: mean of the whole 640 x 480 picture, 30 pictures a second, exposures
  12.9, 25.8, 38.7 and 51.6 ms (asked for; the last two came out as 2.94 and 3.87 times the first).
- The camera's response was fitted from the four exposures: light ~ (value + 7.5)^1.24, rms error 3.7 %.
  Raw values: `notes/2026-12-29-webcam-levels-raw.json`; result: `notes/2026-12-29-led-levels.json`.

## Result (15 = level 15, whole display at one level)

| code | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| light | 1.34 | 2.61 | 4.71 | 3.24 | 4.18 | 6.43 | 8.25 | 7.54 | 9.26 | 9.13 | 11.49 | 11.31 | 12.62 | 13.18 | 15 |

- Not in order: 3 > 4 and 5, 7 > 8, 9 = 10, 11 = 12.
- The planes alone give 1.34, 2.61, 3.24, 7.54 (not 1 : 2 : 4 : 8), and they do not add up: two planes that
  follow each other give more than their sum (3: +0.76, 6: +0.58, 7: +1.06, 12: +0.53), two with a gap less
  (5: -0.40, 10: -1.02). Why is not known. One guess, not tested: an LED that stays lit from one plane into
  the next loses its turn-on time only once.
- Level 1 is 1.34 of 15 here, so not "much dimmer than a sixteenth" as it looked by eye on 2026-12-28.

## What was changed
- Firmware: `grey_lut[16] = {0,1,2,4,5,3,6,8,7,10,9,12,11,13,14,15}` in `fw/src/main.c`, used in
  `grey_pack()`: the engine's level n is shown with the code that gives the n-th brightest light. Image
  `fw/build-xecaz/levels-ca51d6e9.bin`, USB release `883f`, on badge 1 since 16:07. A recording afterwards
  showed all 15 steps rising (read from the raw trace; `camlevels.py` placed its windows one step late in
  that run, cause not found).
- The engine's levels 0..15 now give 0, 1.34, 2.61, 3.24, 4.18, 4.71, 6.43, 7.54, 8.25, 9.13, 9.26, 11.31,
  11.49, 12.62, 13.18, 15: about 12 distinct steps, gaps at 4.7-6.4, 9.3-11.3, 13.2-15.
- Picture conversion that uses this table: `LIGHT` in `tools/zoomstages.py` (demo project only).
  `tools/fxscene.py` still converts with round(15 x grey^2.2), as if the steps were even.

## Not done
- Badge 2 was not measured and still runs `534a9931` (no table).
- Mixed pictures: measured only with every LED at the same level.
- Retiming the four planes so the 16 levels come out evenly spaced (the camera setup can check a try in
  about 2 minutes per exposure). 32 levels were considered and not built: a fifth plane would be about 20 us
  long, or the sweep would drop to 38 a second.

---

# Second round, 16:15-16:40: the cause, and the fix (this supersedes "What was changed" above)

## Better method
- `tools/camtune.py`: the PC shows raw plane codes on the badge directly (USB "xgry", no scene, no table), sets
  the four plane times ("xgrs" 0x40, RAM only, new) and reads the camera in the same program.
- The camera cuts weak light off completely (picture value stays at a floor that drifts between 0 and 2) and
  flattens above about 40. In between it is straight. So light is now taken as the **rise of the picture value
  per unit of exposure** over several exposures (6.5 to 103 ms), using only values between 9 and 34. The
  black level drops out. The first round's figures (fit of a power law) were about right in order but not in size.
- Log of every run: `notes/camtune-log.jsonl`.

## The cause
One plane lit alone, its time varied (light per sweep, same unit throughout):

| plane time | 20 us | 39 | 78 | 117 | 156 | 234 | 312 | 468 |
|---|---|---|---|---|---|---|---|---|
| plane 0 | 21 | 23 | 23 | | 52 | | | |
| plane 1 | | 31 | 45 | | 49 | | 117 | |
| plane 2 | | | 45 | 34 | 52 | 86 | 117 | 180 |
| plane 3 | | | 42 | | 51 | | 112 | 174 |

This fits one model: **`led_write2dcol()` took about 83 us** (flash code, 23-pin loop, pins released at its
start and driven at its end). A plane shorter than that did not get its time: the timer ran out during the
write, the handler cleared that interrupt at its end, and the plane lasted until the timer's next round (78 us
became 156, 39 became 117). Plane 0's wait was over before the write returned, so plane 0 was a fixed
stretch whatever its time. Light = about 20 + 0.4 x (time from the end of one write to the start of the next).
Consequences that were not known before:
- planes 1 and 2 gave nearly the same light (45 and 52), hence 3 > 4, 7 > 8 and the rest;
- a column pair took about 707 us, not 585: **the display made about 64 sweeps a second, not 77.7**, so not
  every one of the 76 pictures a second was shown;
- nearly half the processor's time went into the display interrupt.

## The fix
`led_write2dcol_fast()` in `fw/src/leddrv.c` (RAM, no branches on picture bits, all pin words worked out
before the port registers are touched), used by the grey interrupt in `main.c`. The 1-bit display path still
uses the old function. Plane times are now variables (`grey_t[]`), `grey_lut` is 1:1 again.

Measured after it (plane times 39/78/156/312 us, light as 15 = level 15):
1.11, 2.13, 3.35, 4.34, 5.20, 6.81, 7.62, 8.61, 9.88, 10.44, 11.79, 12.98, 13.74, 14.52, 15 (the closing
reading of 15; the opening one was 12 % lower, the first reading after the laptop woke up, so drift of a few
per cent sits in these figures). Rising at every step, within about 4 % of even steps (worst: level 6, +7 %).

Images: `tune-d4aaa5a4.bin` (table + settable times, release 60bb), `fastled-3e2f6155.bin` (fast write, old
table, release 86f5), **`even-7cf22d6f.bin` (fast write, table 1:1, release cc58): on badge 1 since 16:40.**

## Not done
- Badge 2 still runs `534a9931`.
- The speed readout (KEY1) with the new image: the interrupt takes far less time, drawing should be faster.
- What the eye says. `tools/zoomstages.py` now treats the levels as even steps (`LIGHT = 0..15`), as
  `fxscene.py` always did.
- Fine tuning of the plane times (settable over USB) was not needed and not tried.
