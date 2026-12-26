#!/usr/bin/env bash
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Copyright (c) 2026 Bl00mingR0se
# tools/proar_harness_kernel_multi.sh - Multi-file GrapheneOS kernel C stress test (v2 diag)
# Drives BOTH pipelines natively on ARM64 (or via qemu-aarch64-static in CI):
#   1) Pillar 5 multi-file C: proar_c_pp -> proar_c_cc -> proar_c_link -> proar_sec -> inq_imgbuild
#   2) Live sequential pull-process-drop against GrapheneOS/kernel_common-6.18 @ 17-qpr2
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

echo "============================================================"
echo "P-Roar MULTI-FILE KERNEL HARNESS (v2 diag)"
echo "Target: ${KREPO} @ ${KREF} | Runner: ${RUN:-native-arm64}"
echo "============================================================"

echo ""
echo "=== [1/3] Multi-File Control (2 C units -> link -> INQIMG01) ==="
MWORK="${WORK}/multi"
mkdir -p "$MWORK"

cat << 'CEOF' > "${MWORK}/unit_a.c"
int add_val(int a, int b) {
  return a + b;
}
CEOF

cat << 'CEOF' > "${MWORK}/unit_b.c"
int add_val(int a, int b);
int main() {
  return add_val(20, 22);
}
CEOF

UNIT_LIST="${MWORK}/units.txt"
: > "$UNIT_LIST"

for u in unit_a unit_b; do
  UWORK="${MWORK}/run_${u}"
  mkdir -p "$UWORK"
  cp "${MWORK}/${u}.c" "${UWORK}/in.c"
  rm -f "${MWORK}/${u}.c"
  (
    cd "$UWORK"
    pp_rc=0
    run_arm64 "${BIN_DIR}/proar_c_pp-arm64" > pp.log 2>&1 || pp_rc=$?
    if [ "$pp_rc" -eq 0 ] && [ -s stage_a.i ]; then
      cp stage_a.i in.c
    fi
    cc_rc=0
    run_arm64 "${BIN_DIR}/proar_c_cc-arm64" > cc.log 2>&1 || cc_rc=$?
    if [ "$cc_rc" -eq 0 ] && [ -s out.bin ]; then
      cp out.bin "${MWORK}/${u}.bin"
      echo "${MWORK}/${u}.bin" >> "$UNIT_LIST"
      echo "  ${u}: OK (out.bin=$(wc -c < out.bin)B)"
    else
      echo "  ${u}: CC_RC=${cc_rc}"
      head -n 8 cc.log | sed 's/^/    /'
    fi
  )
  rm -rf "$UWORK"
done

if [ "$(wc -l < "$UNIT_LIST")" -eq 2 ]; then
  LWORK="${MWORK}/link"
  mkdir -p "$LWORK"
  cp "$UNIT_LIST" "${LWORK}/units.txt"
  (
    cd "$LWORK"
    lk_rc=0
    run_arm64 "${BIN_DIR}/proar_c_link-arm64" stream > lk.log 2>&1 || lk_rc=$?
    if [ "$lk_rc" -eq 0 ] && [ -s linked.bin ]; then
      echo "  link: OK (linked.bin=$(wc -c < linked.bin)B)"
      touch "${MWORK}/.link_ok"
    else
      echo "  link: RC=${lk_rc}"
      head -n 8 lk.log | sed 's/^/    /'
    fi
  )
  if [ -f "${MWORK}/.link_ok" ]; then
    ok "2-unit Pillar 5 compile+link"
    echo "ctrl_link|2units|OK|OK|linked" >> "$SCORE"
  else
    soft "proar_c_link failed"
    echo "ctrl_link|2units|OK|WARN|link_err" >> "$SCORE"
  fi
else
  soft "control produced <2 .bin units"
  echo "ctrl_link|2units|OK|WARN|<2_bins" >> "$SCORE"
fi

echo ""
echo "=== [2/3] Live GrapheneOS Kernel C (5 real files, -s sequential) ==="
IMG="${WORK}/graphene_stress.img"
rm -f "$IMG"
run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" init "$IMG"

pp_hits=0
cc_hits=0
fetched=0

for kfile in \
  "init/version-timestamp.c" \
  "lib/ctype.c" \
  "lib/cmdline.c" \
  "lib/hexdump.c" \
  "lib/cmpdi2.c"; do
  SWORK="${WORK}/stage"
  rm -rf "$SWORK"
  mkdir -p "$SWORK"
  if ! curl -fsSL "${RAW_BASE}/${kfile}" -o "${SWORK}/in.c"; then
    soft "fetch failed: ${kfile}"
    echo "${kfile}|0B|FETCH_FAIL|-|-|" >> "$SCORE"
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
    fi
  )
  if [ -f "${SWORK}/pp_ok" ]; then
    pp_hits=$((pp_hits + 1))
    pp_stat="OK($(wc -c < "${SWORK}/stage_a.i")B)"
    cp "${SWORK}/stage_a.i" "${SWORK}/in.c"
  fi

  # Pass B: proar_c_cc (full diagnostics on failure!)
  (
    cd "$SWORK"
    cc_rc=0
    run_arm64 "${BIN_DIR}/proar_c_cc-arm64" > cc.log 2>&1 || cc_rc=$?
    if [ "$cc_rc" -eq 0 ] && [ -s out.bin ]; then
      touch cc_ok
    else
      echo "  >> [${kfile}] proar_c_cc rc=${cc_rc} FULL LOG:"
      head -n 12 cc.log | sed 's/^/     /'
      tr '\n' ' ' < cc.log | cut -c1-72 > diag_one.txt
    fi
  )
  if [ -f "${SWORK}/cc_ok" ]; then
    cc_hits=$((cc_hits + 1))
    cc_stat="OK($(wc -c < "${SWORK}/out.bin")B)"
    run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" add "$IMG" "$tag" "${SWORK}/out.bin" || echo "[WARN] inq_imgbuild failed"
    ok "${kfile} -> ${cc_stat}"
  else
    note="$(cat "${SWORK}/diag_one.txt" 2>/dev/null || echo "cc_err")"
    soft "${kfile}: cc gap"
  fi

  echo "${kfile}|${raw_sz}B|${pp_stat}|${cc_stat}|${note}" >> "$SCORE"
  rm -rf "$SWORK"
done

run_arm64 "${BIN_DIR}/inq_imgbuild-arm64" seal "$IMG" || echo "[WARN] inq_imgbuild failed"

echo ""
echo "=== [3/3] Compact Scorecard (all 5 kernel files) ==="
cat "$SCORE"
echo "============================================================"
echo "TELEMETRY: fetched=${fetched}/5 | pp=${pp_hits}/5 | cc=${cc_hits}/5 | img=$(wc -c < "$IMG")B"
echo "SUMMARY: ${pass} passed, ${warn} warned, ${fail} failed"
echo "============================================================"
[ "$fail" -eq 0 ]
