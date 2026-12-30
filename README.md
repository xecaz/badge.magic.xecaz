# badge.magic.xecaz

A demo-scene firmware for the 11 x 44 LED name badge sold as "magic badge" / "Badge Magic" (WCH CH582M chip).
The badge draws its effects itself, 76 pictures a second with 16 brightness levels per LED: zoom and rotation,
plasma, moire, a chequered wormhole, wire cubes, sine scrollers and more, all from a small scene script.

It is a fork of [FOSSASIA's Badge Magic firmware](https://github.com/fossasia/badgemagic-firmware) (Apache 2.0),
stripped down and rebuilt around an effects engine. The firmware's full history is kept under `fw/`.

**Warning:** flashing replaces the badge's factory firmware for good (it is read-protected and cannot be saved
first). Board revisions differ in their LED pins and buttons; a wrong build can leave the display dark. You do
this at your own risk.

## The demo: "Identity: NULL"

![the first 48 seconds](gfx/whoami_preview.gif)

Shown at a demo compo on 29 December 2026: the badge introduces itself. It has a CPU, a battery, 484 LEDs and
no name. Four minutes, 6.6 KB of scene, every line of text over an effect that builds up to the end.
`gfx/whoami_make.py` writes it: `gfx/whoami.fx` loops, `gfx/whoami_once.fx` plays once and stays dark.

```
python3 tools/fxscene.py gfx/whoami.fx --send /dev/hidrawN
```

## What is different from FOSSASIA's firmware

- 16 brightness levels per LED (bit planes, 39 µs unit), display swept about 77 times a second. The levels
  rise evenly: the pin write of the display interrupt runs from RAM. How that was measured, with a webcam as
  a light meter, is in `docs/led-level-calibration.md`.
- An effects engine (`fw/src/fx.c`): the badge plays a scene of up to 64 pictures and texts and a list of steps, stored in
  its flash. Text is stored as letters and drawn by the badge. The same C file is compiled on the PC to make previews.
- Firmware update over USB (`tools/fwupdate.py`, about 7 seconds), so the bootloader is only needed once.
- Bluetooth, the menu, the clock and the games are gone. WCH's Bluetooth library also held the scheduler, so
  there is a small one of our own (`fw/src/sched.c`). The image is 53 KB instead of about 200 KB.
- Keys: KEY1 short shows the speed ("FF MM": pictures in the last second, slowest picture in ms), KEY2 long
  switches off, KEY1 wakes.
- KEY1 works on both wirings of these boards: the key pulling its pin (PA1) to the supply, or to ground as on
  newer boards (FOSSASIA issue #213, where KEY1 did nothing). The firmware finds out by itself which one it is
  on; `tools/keyprobe.py` shows what it found. Tested on one badge of each kind: speed readout, off and wake.

## Folders

| Folder | Content |
|---|---|
| `fw/` | the firmware (build with `make`, see below) |
| `tools/fxscene.py` | scene script -> scene, preview on the PC, send to the badge |
| `tools/fwupdate.py` | sends a firmware image to a badge that already runs this firmware |
| `tools/build-fw.sh` | builds `fw/` inside a bubblewrap sandbox |
| `tools/fxspeed.py` | reads from the badge how fast each step of a scene is drawn |
| `tools/keyprobe.py` | reads the keys' state and the reason for the last start |
| `tools/joinfx.py` | joins scene scripts into one |
| `tools/zoomstages.py`, `tools/zoompath.py` | make a zoom into a photo from a few small pictures (straight, or zoom-slide-zoom along a list of views) |
| `tools/calib.py`, `tools/camctl.py`, `tools/camtune.py` | level bars and gamma ramps for the eye; measuring the LED levels with a webcam |
| `tools/badge.py` | sends classic 1-bit messages ("wang" protocol), for stock and FOSSASIA firmware |
| `tools/greystream.py`, `tools/logo_*.py` | older grey-level picture tools from before the engine |
| `tools/99-wch-isp.rules` | udev rule for access to the badge and the chip's bootloader |
| `gfx/` | scene scripts (`*.fx`), their pictures and some previews |

## Building

You need the MounRiver RISC-V GCC (`riscv-none-embed-`), which is not included. `tools/build-fw.sh` expects it
in `tools/toolchain/RISC-V_Embedded_GCC/` and builds for the board this was made on:

```
tools/build-fw.sh          # = make KEY_COUNT=2 LED_PIN_T_B6=1 ..., output in fw/build-xecaz/
```

That board is printed `B1144C_250901`: two buttons, USB-C, LED line T on PB6. Other boards need other settings
(see `fw/README.md` and the Makefile). Building with `make` directly: the option is `LED_PIN_T_B6=1`; FOSSASIA's
names `LED_T_PB6=1` and `SWAP_KEYS=1` are understood too, `KEY1_ACTIVE_LOW=1` is not needed. Without the T option
the badge restarts in a loop on these boards, because line T is then driven on PB23, the reset pin (issue #1).
The same image also runs on a second badge of this kind whose KEY1 is
wired the other way round (pulling to ground).

## Getting it onto a badge

The first time, the image goes in through the chip's bootloader with
[wchisp](https://github.com/ch32-rs/wchisp): `wchisp flash fw/build-xecaz/badgemagic-ch582.bin`. On this board
the bootloader starts when KEY2 (next to the USB socket) is held while capacitor C3 is shorted for a moment;
it stays for about 10 seconds. Do not run `wchisp config reset`; it is not needed.

After that, updates go over USB:

```
python3 tools/fwupdate.py --send /dev/hidrawN
```

## Scenes

```
python3 tools/fxscene.py gfx/cubes.fx                        # check, show the size
python3 tools/fxscene.py gfx/cubes.fx --preview out.gif      # draw it on the PC with the engine's own code
python3 tools/fxscene.py gfx/cubes.fx --send /dev/hidrawN    # store it on the badge
```

A scene script is a few lines of text:

```
rate 76
image logo xecaz_still.png
text  line Hello from the badge!

show     logo 2000
zoom     logo 3000 from=0.034 to=9 turns=1 twin=1 gain=0.6
plasma   7000 over=line scroll=1 wait=800 tail=700
wormhole 3000 squares=12 depth=22 curve=3
cubes    4000 count=4 size=2.6 bounces=4
```

All words and options are listed at the top of `tools/fxscene.py`; the step format is in `fw/src/fx.h`.
A scene may take up to 16,376 bytes. Previews need `gcc` and Python with Pillow.

![cubes](gfx/cubes_preview.gif) ![wormhole](gfx/wormhole_preview.gif) ![twin](gfx/twin_preview.gif)

## Licence

Apache License 2.0, as the firmware it is based on (`fw/LICENSE.md`). The font in `tools/font.json` comes from
FOSSASIA's Badge Magic app. WCH's libraries under `fw/CH5xx_ble_firmware_library/` carry their own terms.
