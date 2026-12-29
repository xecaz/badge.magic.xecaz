#!/usr/bin/env python3
"""List or set the webcam's controls (exposure, gain ...) without v4l2-ctl.
  camctl.py [/dev/video0]                 list
  camctl.py [/dev/video0] NAME=VALUE ...  set (NAME as listed, e.g. exposure_time_absolute=20)
"""
import fcntl
import struct
import sys

QUERYCTRL, G_CTRL, S_CTRL = 0xC0445624, 0xC008561B, 0xC008561C


def controls(fd):
    out, cid = {}, 0x80000000
    while True:
        buf = bytearray(struct.pack("II32siiiiI8x", cid, 0, b"", 0, 0, 0, 0, 0))
        try:
            fcntl.ioctl(fd, QUERYCTRL, buf)
        except OSError:
            return out
        i, typ, name, lo, hi, step, dflt, flags = struct.unpack("II32siiiiI8x", buf)
        if not flags & 1:  # not disabled
            key = name.split(b"\0")[0].decode().lower().replace(",", "").replace(" ", "_")
            out[key] = (i, lo, hi, step, dflt, flags)
        cid = i | 0x80000000


def get(fd, i):
    buf = bytearray(struct.pack("Ii", i, 0))
    fcntl.ioctl(fd, G_CTRL, buf)
    return struct.unpack("Ii", buf)[1]


def main():
    args = sys.argv[1:]
    dev = args.pop(0) if args and args[0].startswith("/dev/") else "/dev/video0"
    with open(dev, "rb+", buffering=0) as f:
        c = controls(f)
        for a in args:
            k, v = a.split("=")
            fcntl.ioctl(f, S_CTRL, bytearray(struct.pack("Ii", c[k][0], int(v))))
        for k, (i, lo, hi, step, dflt, flags) in c.items():
            try:
                print(f"{k:34s} {get(f, i):6d}  ({lo}..{hi} step {step}, default {dflt}{', inactive' if flags & 0x10 else ''})")
            except OSError:
                print(f"{k:34s} (not readable)")


if __name__ == "__main__":
    main()
