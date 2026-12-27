#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Differential test: proar_cc1 (+ GNU ld) vs aarch64 gcc, comparing stdout and exit code.
usage: cc1_test.py [--chain | --chain-gcc | --blk | --blk-gcc] [name-substring ...]
  --chain      link proar_cc1 objects with P-Roar's own chain linker
  --chain-gcc  link gcc -O2 objects with the chain linker (linker cross-check)
  --blk        link proar_cc1 objects with the block linker
  --blk-gcc    link gcc -O2 objects with the block linker"""
import glob, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# BUILD holds proar_cc1, the linkers and include/; EMU runs ARM64 programs on other hosts
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
EMU_TEXT = " ".join(EMU)
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")
BIN = BUILD + "/proar_cc1"
START = """.text
.global _start
_start:
  ldr x0, [sp]
  add x1, sp, #8
  add x2, x1, x0, lsl #3
  add x2, x2, #8
  bl main
  mov x8, #94
  svc 0
"""
LINK = BUILD + "/proar_chain_link"
EMIT = BUILD + "/proar_chain_emit"
BLK = BUILD + "/proar_blklink"
MODE = "ld"
if len(sys.argv) > 1 and sys.argv[1] in ("--chain", "--chain-gcc", "--blk", "--blk-gcc"):
    MODE = sys.argv.pop(1)[2:]


def chain(objs, d):
    for o in objs:
        shutil.copy(f"{d}/{o}", f"{d}/out.o")
        rc, out, err = run([*EMU, LINK], d, 120)
        if rc != 0:
            return f"LINK-FAIL rc={rc} {out.decode(errors='replace')[-600:]}"
    rc, out, err = run([*EMU, EMIT], d, 120)
    if rc != 0:
        return f"EMIT-FAIL rc={rc} {out.decode(errors='replace')[-600:]}"
    os.rename(d + "/chain_linked.bin", d + "/ours")
    return None


def run(cmd, cwd, t=20):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=t)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return "timeout", b"", b""


def one(src, work):
    name = os.path.basename(src)
    d = tempfile.mkdtemp(prefix=name.split(".")[0] + "-", dir=work)
    open(d + "/start.S", "w").write(START)
    srcs = [src]
    extra = src[:-2] + "_b.c"
    if src.endswith("_a.c"):
        srcs = [src, src[:-4] + "_b.c"]
    ref = [GCC, "-O0", "-fwrapv", "-ffreestanding", "-nostdlib", "-static", "-fno-builtin",
           "-fno-stack-protector", "-w", "-I", os.path.dirname(src), "start.S"] + srcs + ["-o", "ref"]
    rc, out, err = run(ref, d, 60)
    if rc != 0:
        return name, "REF-BUILD-FAIL " + err.decode()[-600:]
    want = run([*EMU, "./ref"], d)
    objs = []
    for i, s in enumerate(srcs):
        obj = f"o{i}.o"
        if MODE in ("chain-gcc", "blk-gcc"):
            rc, out, err = run([GCC, "-O2", "-fwrapv", "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-w",
                                "-fno-pic", "-fno-common", "-I", os.path.dirname(src), "-c", s, "-o", obj], d, 60)
        else:
            rc, out, err = run([*EMU, BIN, "-I", os.path.dirname(src), "-c", s, "-o", obj], d, 120)
        if rc != 0:
            return name, f"CC1-FAIL rc={rc} {(out + err).decode(errors='replace')[-800:]}"
        objs.append(obj)
    if MODE.endswith("-gcc"):
        # same objects, linked by GNU ld, so only the linker differs
        rc, out, err = run([GCC, "-nostdlib", "-static", "start.S"] + objs + ["-o", "ref_ld"], d, 60)
        if rc != 0:
            return name, "REF-LINK-FAIL " + err.decode()[-600:]
        want = run([*EMU, "./ref_ld"], d)
    if MODE == "ld":
        rc, out, err = run([GCC, "-nostdlib", "-static", "start.S"] + objs + ["-o", "ours"], d, 60)
        if rc != 0:
            return name, "LINK-FAIL " + err.decode()[-800:]
    elif MODE.startswith("blk"):
        rc, out, err = run([*EMU, BLK, "-o", "ours"] + objs, d, 120)
        if rc != 0:
            return name, f"BLK-FAIL rc={rc} {(out + err).decode(errors='replace')[-800:]} dir={d}"
    else:
        fail = chain(objs, d)
        if fail:
            return name, fail + " dir=" + d
    got = run([*EMU, "./ours"], d)
    if got[0] != want[0] or got[1] != want[1]:
        g = got[1].decode(errors="replace").split("\n")
        w = want[1].decode(errors="replace").split("\n")
        first = next((i for i in range(max(len(g), len(w))) if (g + [None] * 999)[i] != (w + [None] * 999)[i]), None)
        detail = f"exit got {got[0]} want {want[0]}"
        if first is not None:
            detail += f"; first diff line {first + 1}: got {(g + [None] * 999)[first]!r} want {(w + [None] * 999)[first]!r}"
        return name, "DIFF " + detail + f" dir={d}"
    return name, "ok"


work = tempfile.mkdtemp(prefix="cc1t-")
tests = sorted(glob.glob(HERE + "/*.c"))
tests = [t for t in tests if not t.endswith("_b.c")]
if len(sys.argv) > 1:
    tests = [t for t in tests if any(a in os.path.basename(t) for a in sys.argv[1:])]
bad = 0
for t in tests:
    name, res = one(t, work)
    if res != "ok":
        bad += 1
    print(f"{name}: {res}")
print(f"{len(tests) - bad}/{len(tests)} passed")
sys.exit(1 if bad else 0)
