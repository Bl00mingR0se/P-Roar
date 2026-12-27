#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""SHA-256 in proar_blklink against hashlib, over many block lengths."""
import hashlib, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
# BUILD holds proar_cc1, the linkers and include/; EMU runs ARM64 programs on other hosts
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
EMU_TEXT = " ".join(EMU)
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")
work = tempfile.mkdtemp(prefix="sha-")
sizes = list(range(1, 200)) + [255, 256, 257, 511, 512, 513, 4095, 4096, 4097, 65535, 65536, 65537, 1048576, 1048633]
bad = 0
for n in sizes:
    open(f"{work}/a.S", "w").write(".section .rodata\n.global r\nr:\n" + "".join(
        f"  .byte {(i * 7 + n) & 255}\n" for i in range(min(n, 300))) + (f"  .fill {n - 300}, 1, {n % 251}\n" if n > 300 else ""))
    subprocess.run(["aarch64-linux-gnu-as", "a.S", "-o", "a.o"], cwd=work, check=True)
    subprocess.run([*EMU, BUILD + "/proar_blklink", "--blockify", "a.o", "-o", "a.blk"], cwd=work, check=True)
    blk = open(f"{work}/a.blk", "rb").read()
    man = open(f"{work}/a.man", "rb").read()
    if man[128:160] != hashlib.sha256(blk).digest() or man[-32:] != hashlib.sha256(man[:-32]).digest():
        bad += 1
        print("MISMATCH at", n, len(blk), len(man))
print(f"sha_test: {len(sizes)} lengths, {bad} mismatches")
sys.exit(1 if bad else 0)
