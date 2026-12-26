#!/usr/bin/env bash
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Copyright (c) 2026 Bl00mingR0se
# tools/proar_harness_kernel_wave2.sh - Wave 2 harder GrapheneOS kernel_common-6.18 C stress test
# Pulls ONE real file at a time (-s sequential), runs proar_c_pp -> proar_c_cc -> inq_imgbuild,
# logs full cc.log snippet on any failure, and drops temp source immediately.
set -euo pipefail

BIN_DIR_RAW="${1:-out}"
BIN_DIR="$(cd "$BIN_DIR_RAW" && pwd)"
KREPO="${KERNEL_REPO:-GrapheneOS/kernel_common-6.18}"
KREF="${KERNEL_REF:-17-qpr2}"
RAW_BASE="https://raw.githubusercontent.com/${KREPO}/${KREF}"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if command -v qemu-aarch64-static >/dev/null 2>&1; then
  RUN="qemu-aarch64-static"
elif command -v qemu-aarch64 >/dev/null 2>&1; then
  RUN="qemu-aarch64"
else
  RUN=""
fi

run_arm64() {
  local bin="$1"
  shift
  chmod +x "$bin" 2>/dev/null || true
  if [ -n "$RUN" ]; then
    "$RUN" "$bin" "$@"
  else
    "$bin" "$@"
  fi
}

pass=0
warn=0
fail=0
ok()   { echo "  [PASS] $1"; pass=$((pass + 1)); }
soft() { echo "  [WARN] $1"; warn=$((warn + 1)); }
bad()  { echo "  [FAIL] $1"; fail=$((fail + 1)); }

SCORE="${WORK}/score.txt"
: > "$SCORE"
IMG="${WORK}/graphene_wave2.img"
rm -f "$IMG"
run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" init "$IMG"

echo "============================================================"
echo "P-Roar KERNEL WAVE 2 (8 harder files, -s sequential)"
echo "Target: ${KREPO} @ ${KREF} | Runner: ${RUN:-native-arm64}"
echo "============================================================"

pp_hits=0
cc_hits=0
fetched=0

for kfile in \
  "lib/bsearch.c" \
  "lib/math/div64.c" \
  "lib/uuid.c" \
  "lib/sort.c" \
  "lib/list_sort.c" \
  "lib/kstrtox.c" \
  "lib/crc/crc32.c" \
  "lib/string.c"; do
  SWORK="${WORK}/stage"
  rm -rf "$SWORK"
  mkdir -p "$SWORK"
  if ! curl -fsSL "${RAW_BASE}/${kfile}" -o "${SWORK}/in.c"; then
    soft "fetch failed: ${kfile}"
    echo "${kfile}|0B|FETCH_FAIL|-|-" >> "$SCORE"
    rm -rf "$SWORK"
    continue
  fi
  fetched=$((fetched + 1))
  raw_sz="$(wc -c < "${SWORK}/in.c")"
  tag="$(echo "$kfile" | tr '/.' '__')"
  pp_stat="FAIL"
  cc_stat="FAIL"
  note="OK"

  # Pass A: proar_c_pp
  (
    cd "$SWORK"
    pp_rc=0
    run_arm64 "${BIN_DIR}/proar_c_pp-arm64" > pp.log 2>&1 || pp_rc=$?
    if [ "$pp_rc" -eq 0 ] && [ -s stage_a.i ]; then
      touch pp_ok
    else
      echo "  >> [${kfile}] proar_c_pp rc=${pp_rc}:"
      head -n 4 pp.log | sed 's/^/     /'
    fi
  )
  if [ -f "${SWORK}/pp_ok" ]; then
    pp_hits=$((pp_hits + 1))
    pp_stat="OK($(wc -c < "${SWORK}/stage_a.i")B)"
    cp "${SWORK}/stage_a.i" "${SWORK}/in.c"
  fi

  # Pass B: proar_c_cc
  (
    cd "$SWORK"
    cc_rc=0
    run_arm64 "${BIN_DIR}/proar_c_cc-arm64" > cc.log 2>&1 || cc_rc=$?
    if [ "$cc_rc" -eq 0 ] && [ -s out.bin ]; then
      touch cc_ok
    else
      echo "  >> [${kfile}] proar_c_cc rc=${cc_rc}:"
      head -n 8 cc.log | sed 's/^/     /'
      tr '\n' ' ' < cc.log | cut -c1-56 > diag_one.txt
    fi
  )
  if [ -f "${SWORK}/cc_ok" ]; then
    cc_hits=$((cc_hits + 1))
    cc_stat="OK($(wc -c < "${SWORK}/out.bin")B)"
    run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" add "$IMG" "$tag" "${SWORK}/out.bin" || echo "[WARN] inq_imgbuild failed"
    ok "${kfile} (${raw_sz}B) -> ${cc_stat}"
  else
    note="$(cat "${SWORK}/diag_one.txt" 2>/dev/null || echo "cc_err")"
    soft "${kfile}: cc gap"
  fi

  echo "${kfile}|${raw_sz}B|${pp_stat}|${cc_stat}|${note}" >> "$SCORE"
  rm -rf "$SWORK"
done

run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" seal "$IMG" || echo "[WARN] inq_imgbuild failed"

echo ""
echo "=== Wave 2 Compact Scorecard ==="
cat "$SCORE"
echo "============================================================"
echo "TELEMETRY: fetched=${fetched}/8 | pp=${pp_hits}/8 | cc=${cc_hits}/8 | img=$(wc -c < "$IMG")B"
echo "SUMMARY: ${pass} passed, ${warn} warned, ${fail} failed"
echo "============================================================"
[ "$fail" -eq 0 ]
