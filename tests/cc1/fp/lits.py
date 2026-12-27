#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Write a C file full of random floating literals; the reference compiler gives the expected bits.
usage: lits.py seed count out.c"""
import random, struct, sys

seed, count, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
r = random.Random(seed)


def fits(text, single):
    v = float(text)
    if v == 0:
        return text.strip("0.eE+-") == "" or set(text.split("e")[0]) <= set("0.")
    if single:
        return 1e-44 < v < 3.4e38
    return v < 1.7e308 and v > 1e-320


def literal():
    single = r.random() < 0.4
    kind = r.randrange(4)
    if kind == 0:
        text = f"{r.randrange(10**r.randrange(1, 20))}.{r.randrange(10**r.randrange(1, 25)):d}"
    elif kind == 1:
        e = r.randrange(-44, 38) if single else r.randrange(-320, 305)
        text = f"{r.randrange(1, 10)}.{r.randrange(10**18)}e{e}"
    elif kind == 2:
        # exact values and halfway points between two neighbours
        bits = 24 if single else 53
        m = r.randrange(1 << (bits - 1), 1 << bits) * 2 + r.randrange(2)
        e = r.randrange(-30, 30)
        from decimal import Decimal, getcontext
        getcontext().prec = 200
        d = Decimal(m) * (Decimal(2) ** e)
        text = format(d, "f")
        if "." not in text:
            text += "."
    else:
        v = struct.unpack("<d", struct.pack("<Q", r.randrange(0, 0x7FEFFFFFFFFFFFFF)))[0]
        if single:
            v = struct.unpack("<f", struct.pack("<I", r.randrange(0, 0x7F7FFFFF)))[0]
        text = repr(v)
        if "." not in text and "e" not in text:
            text += ".0"
    if not fits(text, single):
        return literal()
    return text + ("f" if single else ""), single


lines = ['/* generated */', '#include "t.h"',
         "static void bits_d(double d) { union { double d; long u; } v; v.d = d; print_num(v.u); }",
         "static void bits_f(float f) { union { float f; int u; } v; v.f = f; print_num(v.u); }"]
stat, body = [], []
for i in range(count):
    text, single = literal()
    ty, fn = ("float", "bits_f") if single else ("double", "bits_d")
    if i % 2:
        stat.append(f"static {ty} s{i} = {'-' if i % 6 == 1 else ''}{text};")
        body.append(f"  {fn}(s{i});")
    else:
        body.append(f"  {fn}({text});")
open(out, "w").write("\n".join(lines + stat + ["int main(void) {"] + body + ["  return 0;", "}"]) + "\n")
