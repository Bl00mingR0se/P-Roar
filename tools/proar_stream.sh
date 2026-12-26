#!/bin/sh
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Copyright (c) 2026 Bl00mingR0se
# tools/proar_stream.sh - Single-file streaming builder driver for INQIMG01
# Pulls ONE file at a time -> optional compile -> appends to single .img -> deletes temp -> seals
# Usage:
#   sh tools/proar_stream.sh <manifest> <out.img>
set -eu

if [ $# -lt 2 ]; then
  echo "Usage: $0 <manifest> <out.img>" >&2
  exit 1
fi

MANIFEST="$1"
OUT_IMG="$2"
STATE="${OUT_IMG}.proar_state"
WORK="${TMPDIR:-.}/proar_one_$$"
IMGTOOL="${INQ_IMGBUILD:-inq_imgbuild}"
INQC="${INQUISITION_BIN:-}"

mkdir -p "$WORK"
cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT

if [ ! -f "$OUT_IMG" ]; then
  "$IMGTOOL" init "$OUT_IMG"
  : > "$STATE"
fi
touch "$STATE"

done_has() {
  grep -Fxq "$1" "$STATE" 2>/dev/null
}

while IFS='|' read -r kind name src || [ -n "$kind" ]; do
  case "$kind" in
    ""|"#"*) continue ;;
  esac
  key="${kind}:${name}:${src}"
  if done_has "$key"; then
    echo "[skip cached] $name"
    continue
  fi
  if [ "$kind" = "reloc" ]; then
    t_idx="$(echo "$src" | cut -d: -f1)"
    p_off="$(echo "$src" | cut -d: -f2)"
    s_idx="$(echo "$src" | cut -d: -f3)"
    "$IMGTOOL" reloc "$OUT_IMG" "$t_idx" "$p_off" "$s_idx"
    echo "$key" >> "$STATE"
    continue
  fi

  local_in="$WORK/unit.in"
  rm -f "$local_in" "$WORK/unit.out"
  case "$src" in
    http://*|https://*)
      echo "[fetch] $name"
      curl -fsSL "$src" -o "$local_in"
      ;;
    *)
      if [ ! -f "$src" ]; then
        echo "proar_stream: missing source file: $src" >&2
        exit 1
      fi
      cp "$src" "$local_in"
      ;;
  esac

  if [ "$kind" = "inq" ]; then
    if [ -z "$INQC" ]; then
      echo "proar_stream: set INQUISITION_BIN to compile 'inq' entry '$name'" >&2
      exit 1
    fi
    "$INQC" --emit-arm64 "$local_in" "$WORK/unit.out"
    "$IMGTOOL" add "$OUT_IMG" "$name" "$WORK/unit.out"
  else
    "$IMGTOOL" add "$OUT_IMG" "$name" "$local_in"
  fi
  rm -f "$local_in" "$WORK/unit.out"
  echo "$key" >> "$STATE"
done < "$MANIFEST"

"$IMGTOOL" seal "$OUT_IMG"
"$IMGTOOL" status "$OUT_IMG"
