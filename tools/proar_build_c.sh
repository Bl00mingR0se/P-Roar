#!/bin/sh
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - End-to-end C -> hardened ARM64 ELF64 -> sealed INQIMG01 pipeline
# Usage: sh tools/proar_build_c.sh <in.c> <out.img>
set -eu
if [ $# -lt 2 ]; then
  echo "Usage: $0 <in.c> <out.img>" >&2
  exit 1
fi
IN_C="$1"
OUT_IMG="$2"
WORK="${TMPDIR:-.}/proar_pipe_$$"
mkdir -p "$WORK"
trap 'rm -rf "$WORK"' EXIT

echo "=== [1/4] Preprocess (proar_pp) ==="
proar_pp "$IN_C" "$WORK/unit.i"
cat "$WORK/unit.i"

echo "=== [2/4] Compile to hardened ARM64 ELF64 (proar_cc) ==="
proar_cc compile "$WORK/unit.i" "$WORK/unit.elf"

echo "=== [3/4] Security audit (proar_sec) ==="
proar_sec "$WORK/unit.elf"

echo "=== [4/4] Append & seal into single INQIMG01 image (inq_imgbuild) ==="
rm -f "$OUT_IMG"
inq_imgbuild init "$OUT_IMG"
inq_imgbuild add "$OUT_IMG" unit_elf "$WORK/unit.elf"
inq_imgbuild seal "$OUT_IMG"
inq_imgbuild status "$OUT_IMG"

echo "=== Running emitted binary directly ==="
chmod +x "$WORK/unit.elf"
"$WORK/unit.elf" || echo "exit=$?"
