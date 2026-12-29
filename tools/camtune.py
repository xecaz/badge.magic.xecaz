#!/usr/bin/env python3
"""Measure the badge's light with the webcam as a light meter while driving the badge directly over USB.
Paper over the lens, badge a few cm in front. Needs firmware with "xgrs" 0x40 (tune-*.bin or later).

As a module: Rig(hidraw) gives  .codes(fn)  show a picture of raw plane codes (fn(x, y) -> 0..15, no table),
.tune(us4, lut=None)  set the four plane times,  .exposure(n)  camera exposure in 0.1 ms,
.read(secs)  mean picture value,  .light(v)  camera value -> light (the fitted response).
As a program:  camtune.py response | levels | area   (each prints and appends to notes/camtune-log.jsonl)
"""
import json
import os
import subprocess
import sys
import threading
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 640, 480


class Rig:
    def __init__(self, hid="/dev/hidraw0", cam="/dev/video0"):
        self.cam = cam
        self.fd = os.open(hid, os.O_RDWR | os.O_NONBLOCK)
        self._ctl("auto_exposure=1", "white_balance_automatic=0", "backlight_compensation=0",
                  "exposure_dynamic_framerate=0")
        self.ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "v4l2", "-input_format",
                                    "yuyv422", "-framerate", "30", "-video_size", f"{W}x{H}", "-i", cam,
                                    "-pix_fmt", "gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        self.vals, self.lock = [], threading.Lock()
        threading.Thread(target=self._pump, daemon=True).start()
        self.resp = (7.5, 1.24)  # light ~ (value + d)^q, first fit of 2026-12-29

    def _ctl(self, *a):
        subprocess.run([sys.executable, os.path.join(ROOT, "tools/camctl.py"), self.cam, *a], check=True,
                       capture_output=True)

    def _pump(self):
        n = W * H
        while True:
            b = self.ff.stdout.read(n)
            if len(b) < n:
                return
            a = np.frombuffer(b, np.uint8)
            with self.lock:
                self.vals.append((time.monotonic(), float(a.mean()), int(a.max())))

    def _send(self, payload):
        for _ in range(50):  # drop old answers
            try:
                os.read(self.fd, 64)
            except BlockingIOError:
                break
        os.write(self.fd, b"\0" + payload.ljust(64, b"\0"))
        time.sleep(0.004)

    def codes(self, fn):
        cols = [[fn(x, y) & 15 for y in range(11)] for x in range(44)]
        for first in range(0, 44, 10):
            pairs = min(5, (44 - first) // 2)
            nib = [v for c in range(first, first + pairs * 2) for v in cols[c]]
            data = bytes((nib[i] << 4) | nib[i + 1] for i in range(0, len(nib), 2))
            self._send(b"xgry" + bytes([1 if first + pairs * 2 >= 44 else 0, first, pairs]) + data)

    def tune(self, us, lut=None):
        p = b"xgrs" + bytes([0x40]) + b"".join(int(round(u)).to_bytes(2, "little") for u in us)
        self._send(p + (bytes(lut) if lut else b""))

    def leave(self):
        self._send(b"xgry" + bytes([2]))

    def exposure(self, e):
        self._ctl(f"exposure_time_absolute={int(e)}")
        time.sleep(0.5)

    def read(self, secs=0.7, settle=0.3):
        time.sleep(settle)
        with self.lock:
            self.vals.clear()
        time.sleep(secs)
        with self.lock:
            v = list(self.vals)
        if len(v) < 5:
            sys.exit("the camera delivers no pictures")
        return float(np.mean([x[1] for x in v])), max(x[2] for x in v)

    def light(self, v):
        d, q = self.resp
        return max(v + d, 0) ** q - d ** q

    def slope(self, exps=(258, 387, 516, 645, 774, 903), lo=9, hi=40):
        """Light of what is on show, as the rise of the picture value per 0.1 ms of exposure. Only values
        between lo and hi are used: below, the camera cuts weak light off; above, it flattens. The rise does
        not depend on the camera's black level, which drifts."""
        pts = []
        for e in exps:
            if pts and pts[-1][1] > hi:
                break
            self.exposure(e)
            v = self.read(0.8)[0]
            pts.append((e, v))
        use = [p for p in pts if lo < p[1] < hi]
        if len(use) < 2:
            return None, pts
        x, y = np.array(use).T
        return float(np.polyfit(x, y, 1)[0]), pts

    def close(self):
        self.ff.terminate()
        self._ctl("auto_exposure=3", "white_balance_automatic=1", "backlight_compensation=1")


def log(kind, data):
    with open(os.path.join(ROOT, "notes/camtune-log.jsonl"), "a") as f:
        f.write(json.dumps({"time": time.strftime("%H:%M:%S"), "kind": kind, **data}) + "\n")


def main():
    what = sys.argv[1]
    r = Rig()
    try:
        if what == "response":  # one steady light, many exposure times: the camera's own curve
            out = {}
            for code in (15, 6, 2):
                r.codes(lambda x, y: code)
                out[code] = []
                for e in (13, 26, 39, 52, 77, 103, 129, 161, 194, 226, 258, 290, 322):
                    r.exposure(e)
                    v, mx = r.read(1.0)
                    out[code].append((e, round(v, 2), mx))
                print(code, out[code], flush=True)
            r.codes(lambda x, y: 0)
            r.exposure(258)
            out["dark258"] = r.read(1.0)[0]
            print("dark at 25.8 ms", out["dark258"])
            log("response", {"data": out})
        elif what == "levels":
            for e in (258, 129):
                r.exposure(e)
                r.codes(lambda x, y: 0)
                dark = r.read()[0]
                v = []
                for code in list(range(16)) + [15, 0]:
                    r.codes(lambda x, y: code)
                    v.append(round(r.read()[0], 2))
                print(e, "dark", round(dark, 2), v, flush=True)
                log("levels", {"exposure": e, "dark": dark, "values": v})
        elif what == "area":  # does an LED give the same light whatever else is lit?
            r.exposure(258)
            pats = {"all 15": lambda x, y: 15, "left half 15": lambda x, y: 15 * (x < 22),
                    "right half 15": lambda x, y: 15 * (x >= 22), "even columns 15": lambda x, y: 15 * (x % 2 == 0),
                    "odd columns 15": lambda x, y: 15 * (x % 2), "even rows 15": lambda x, y: 15 * (y % 2 == 0),
                    "odd rows 15": lambda x, y: 15 * (y % 2), "chequered 15": lambda x, y: 15 * ((x + y) % 2),
                    "all 8": lambda x, y: 8, "chequered 8": lambda x, y: 8 * ((x + y) % 2),
                    "all 1": lambda x, y: 1, "all 4": lambda x, y: 4, "chequered 4": lambda x, y: 4 * ((x + y) % 2),
                    "dark": lambda x, y: 0}
            out = {}
            for k, fn in pats.items():
                r.codes(fn)
                out[k] = round(r.read(1.0)[0], 2)
                print(f"{k:18s} {out[k]:7.2f}", flush=True)
            log("area", {"data": out})
    finally:
        r.codes(lambda x, y: 0)
        r.close()


if __name__ == "__main__":
    main()
