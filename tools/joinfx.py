#!/usr/bin/env python3
"""Put several scene scripts into one, one after the other, with a short dark step between them.
  joinfx.py OUT.fx IN1.fx IN2.fx ... [--fade 250] [--dark 100]
The parts must use different picture names (zoompath.py --prefix). Their own rate, fade and dark lines at
the start and the end are dropped; the result gets "rate 76", one "fade" for every change to and from dark."""
import argparse

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("out")
p.add_argument("parts", nargs="+")
p.add_argument("--fade", type=int, default=250)
p.add_argument("--dark", type=int, default=100)
a = p.parse_args()
head, images, steps = [], [], []
for f in a.parts:
    lines = [ln.rstrip("\n") for ln in open(f)]
    head += [ln for ln in lines if ln.startswith("#")]
    images += [ln for ln in lines if ln.split()[:1] in (["image"], ["text"])]
    body = [ln for ln in lines if ln.split() and ln.split()[0] not in ("image", "text", "rate", "fade")
            and not ln.startswith("#")]
    while body and body[0].startswith("dark"):
        body.pop(0)
    while body and body[-1].startswith("dark"):
        body.pop()
    steps += body + [f"dark {a.dark}"]
names = [ln.split()[1] for ln in images]
if len(set(names)) != len(names):
    raise SystemExit("two parts use the same picture name")
open(a.out, "w").write("\n".join(head + ["rate 76", f"fade {a.fade}"] + images + steps) + "\n")
