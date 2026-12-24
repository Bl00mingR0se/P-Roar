#!/usr/bin/env bash
set -u

export ARCH=arm64

BIN_DIR="${1:-$HOME/proar_dl}"
SUBDIRS="${2:-lib init kernel mm ipc}"
MAX_FILES="${3:-0}"
BENCH="${BENCH:-0}"
ARM64_ONLY="${ARM64_ONLY:-1}"
HCACHE="${HCACHE:-1}"
HCACHE_MIN_FILES="${HCACHE_MIN_FILES:-15}"
HCACHE_DIR="${HCACHE_DIR:-$HOME/proar_hcache}"
HCACHE_SERVE="${HCACHE_SERVE:-0}"
REPO_URL="https://github.com/GrapheneOS/kernel_common-6.18.git"
BRANCH="17-qpr2"
WORK="$HOME/proar_kern_full"
SRC="$WORK/src"
RUN="$WORK/run"
LOG="$WORK/results_arm64.tsv"
SIG="$WORK/sigs_arm64.txt"
ERR_DUMP="${ERR_DUMP:-/storage/emulated/0/Download/proar_all_errors_arm64.txt}"

PP="$BIN_DIR/proar_c_pp-arm64"
CC="$BIN_DIR/proar_c_cc-arm64"

if [ ! -x "$PP" ] || [ ! -x "$CC" ]; then
  chmod +x "$PP" "$CC" 2>/dev/null || true
fi
if [ ! -x "$PP" ] || [ ! -x "$CC" ]; then
  echo "[FAIL] Missing proar_c_pp-arm64 or proar_c_cc-arm64 in $BIN_DIR"
  exit 1
fi

HAS_PY=0
if [ "$BENCH" = "1" ] && command -v python3 >/dev/null 2>&1; then
  HAS_PY=1
fi
HAS_GDATE_MS=0
if date +%s%3N 2>/dev/null | grep -q '^[0-9][0-9]*$'; then
  HAS_GDATE_MS=1
fi

now_ms() {
  if [ "$HAS_GDATE_MS" -eq 1 ]; then
    date +%s%3N
  else
    echo "$(date +%s)000"
  fi
}

run_bench() {
  local tmo="$1"
  local bin="$2"
  local out_file="$RUN/.last_out"
  if [ "$HAS_PY" -eq 1 ]; then
    python3 - "$RUN" "$tmo" "$bin" "$out_file" << 'PYEOF'
import resource, subprocess, sys, time
cwd, tmo, bin_path, out_file = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4]
t0 = time.monotonic()
rc = 0
with open(out_file, "wb") as fo:
    try:
        p = subprocess.run([bin_path], cwd=cwd, stdout=fo, stderr=subprocess.STDOUT, timeout=tmo)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        rc = 124
dt_ms = int((time.monotonic() - t0) * 1000)
rss_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
print(f"{rc}|{dt_ms}|{rss_kb}")
PYEOF
  else
    local rc
    (cd "$RUN" && timeout "${tmo}s" "$bin" > "$out_file" 2>&1)
    rc=$?
    echo "${rc}|0|0"
  fi
}

mkdir -p "$WORK" "$RUN"
ARM64_PREFIX="$WORK/arm64_prefix.h"
cat > "$ARM64_PREFIX" << 'HEOF'
/* P-Roar ARCH=arm64 target defines */
#define __aarch64__ 1
#define __arm64__ 1
#define __LP64__ 1
#define __SIZEOF_POINTER__ 8
#define CONFIG_ARM64 1
#define CONFIG_64BIT 1
#undef CONFIG_X86
#undef CONFIG_X86_64
#undef CONFIG_X86_32
#undef CONFIG_S390
#undef CONFIG_PPC
#undef CONFIG_RISCV
#undef __x86_64__
#undef __i386__
#undef __s390x__
HEOF

printf "file\tsrc_bytes\tstatus\tout_bytes\tpp_ms\tcc_ms\tpp_rss_kb\tcc_rss_kb\n" > "$LOG"
: > "$SIG"
mkdir -p "$(dirname "$ERR_DUMP")" 2>/dev/null || true
: > "$ERR_DUMP"

echo "=========================================="
echo "P-Roar KERNEL SWEEP v9 (INFERNO v35i) (ARCH=$ARCH, ARM64_ONLY=$ARM64_ONLY, BENCH=$BENCH)"
echo "Branch: $BRANCH"
echo "Subdirs: $SUBDIRS"
echo "Cap: $MAX_FILES files (0 = all)"
echo "Error dump: $ERR_DUMP"
echo "=========================================="

if [ ! -d "$SRC/.git" ]; then
  echo "[STEP] Sparse shallow-cloning $SUBDIRS..."
  rm -rf "$SRC"
  git clone --depth 1 --branch "$BRANCH" --filter=blob:none --no-checkout "$REPO_URL" "$SRC" || exit 1
  git -C "$SRC" sparse-checkout init --cone || exit 1
  # shellcheck disable=SC2086
  git -C "$SRC" sparse-checkout set $SUBDIRS || exit 1
  git -C "$SRC" checkout || exit 1
else
  echo "[STEP] Using cached repo at $SRC"
  # shellcheck disable=SC2086
  git -C "$SRC" sparse-checkout add $SUBDIRS 2>/dev/null || true
fi

RAW_LIST="$WORK/filelist_raw.txt"
LIST="$WORK/filelist_arm64.txt"
: > "$RAW_LIST"
: > "$LIST"
for d in $SUBDIRS; do
  if [ -d "$SRC/$d" ]; then
    find "$SRC/$d" -type f -name '*.c' | sort >> "$RAW_LIST"
  fi
done

SKIPPED=0
if [ "$ARM64_ONLY" = "1" ]; then
  while IFS= read -r f; do
    REL="${f#$SRC/}"
    case "$REL" in
      lib/raid6/avx*.c|lib/raid6/sse*.c|lib/raid6/mmx.c|lib/raid6/altivec*.c|lib/raid6/vpermxor*.c|lib/raid6/loongarch*.c|lib/raid6/rvv*.c|lib/raid6/s390vx*.c|lib/raid6/recov_avx*.c|lib/raid6/recov_ssse3.c|lib/raid6/recov_rvv.c|lib/raid6/recov_s390*.c)
        SKIPPED=$((SKIPPED + 1)) ;;
      lib/zlib_dfltcc/*|*_dfltcc.c)
        SKIPPED=$((SKIPPED + 1)) ;;
      lib/test_*.c|lib/tests/*|lib/kunit/*|*_kunit.c|*_test.c|kernel/kunit/*|mm/kfence/kfence_test.c)
        SKIPPED=$((SKIPPED + 1)) ;;
      *)
        echo "$f" >> "$LIST" ;;
    esac
  done < "$RAW_LIST"
else
  cp "$RAW_LIST" "$LIST"
fi

TOTAL_AVAIL=$(wc -l < "$LIST")
if [ "$MAX_FILES" -gt 0 ] && [ "$TOTAL_AVAIL" -gt "$MAX_FILES" ]; then
  head -n "$MAX_FILES" "$LIST" > "$WORK/filelist_run.txt"
  RUN_LIST="$WORK/filelist_run.txt"
else
  RUN_LIST="$LIST"
fi

TOTAL=$(wc -l < "$RUN_LIST")
echo "[STEP] Kept $TOTAL_AVAIL ARM64-target .c files (skipped $SKIPPED non-ARM64/test); sweeping $TOTAL..."

PASS=0
PP_FAIL=0
CC_FAIL=0
TIMEOUT_N=0
TOTAL_IMG=0
IDX=0
SUM_PP_MS=0
SUM_CC_MS=0
MAX_PP_MS=0
MAX_CC_MS=0
PEAK_PP_RSS=0
PEAK_CC_RSS=0

if [ "$HCACHE" = "1" ] && command -v python3 >/dev/null 2>&1; then
  HCACHE_PY="$(dirname "$0")/proar_hcache.py"
  if [ -f "$HCACHE_PY" ]; then
    echo "[STEP] Running fat-header pre-cache scan (min_files=$HCACHE_MIN_FILES)..."
    python3 "$HCACHE_PY" scan "$RUN_LIST" \
      --inc "$SRC/include" \
      --inc "$SRC/arch/arm64/include" \
      --inc "$SRC/include/uapi" \
      --inc "$SRC/arch/arm64/include/uapi" \
      --inc "$SRC/include/generated" \
      --inc "$SRC/include/generated/uapi" \
      --inc "$SRC/include" --inc "$SRC/arch/arm64/include" \
      --cache-dir "$HCACHE_DIR" --arch "$ARCH" \
      --min-files "$HCACHE_MIN_FILES" || true
    if [ -f "$HCACHE_DIR/hcache_idx.bin" ]; then
      cp -f "$HCACHE_DIR/hcache_idx.bin" "$RUN/hcache_idx.bin"
      echo "[STEP] Staged lazy HCID cache index -> $RUN/hcache_idx.bin ($(wc -c < "$RUN/hcache_idx.bin")B)"
    fi
  fi
fi

WALL_START=$(now_ms)

while IFS= read -r f; do
  IDX=$((IDX + 1))
  REL="${f#$SRC/}"
  SZ=$(wc -c < "$f")
  rm -f "$RUN/in.c" "$RUN/stage_a.i" "$RUN/out.bin" "$RUN/text.tmp" "$RUN/rel.tmp" "$RUN/dbg.tmp"
  if [ "$HCACHE" = "1" ] && [ "$HCACHE_SERVE" = "1" ] && [ -f "${HCACHE_PY:-}" ]; then
    python3 "$HCACHE_PY" serve "$f" --inc "$SRC/include" --inc "$SRC/arch/arm64/include" --cache-dir "$HCACHE_DIR" --max-bytes 88000 --out "$RUN/.served.c" 2>/dev/null && cat "$ARM64_PREFIX" "$RUN/.served.c" > "$RUN/in.c" || cat "$ARM64_PREFIX" "$f" > "$RUN/in.c"
  else
    cat "$ARM64_PREFIX" "$f" > "$RUN/in.c"
  fi

  PP_META=$(run_bench 5 "$PP")
  PP_RC=${PP_META%%|*}
  REST=${PP_META#*|}
  PP_MS=${REST%%|*}
  PP_RSS=${REST#*|}
  SUM_PP_MS=$((SUM_PP_MS + PP_MS))
  [ "$PP_MS" -gt "$MAX_PP_MS" ] && MAX_PP_MS=$PP_MS
  [ "$PP_RSS" -gt "$PEAK_PP_RSS" ] && PEAK_PP_RSS=$PP_RSS

  if [ "$PP_RC" -eq 124 ]; then
    TIMEOUT_N=$((TIMEOUT_N + 1))
    printf "%s\t%s\tPP_TIMEOUT\t0\t%s\t0\t%s\t0\n" "$REL" "$SZ" "$PP_MS" "$PP_RSS" >> "$LOG"
    echo "PP_TIMEOUT" >> "$SIG"
    echo "PP_TIMEOUT|$REL|" >> "$ERR_DUMP"
    continue
  fi
  if [ "$PP_RC" -ne 0 ] || [ ! -s "$RUN/stage_a.i" ]; then
    PP_FAIL=$((PP_FAIL + 1))
    printf "%s\t%s\tPP_FAIL(%s)\t0\t%s\t0\t%s\t0\n" "$REL" "$SZ" "$PP_RC" "$PP_MS" "$PP_RSS" >> "$LOG"
    echo "PP_FAIL:rc=$PP_RC" >> "$SIG"
    echo "PP_FAIL:rc=$PP_RC|$REL|" >> "$ERR_DUMP"
    continue
  fi

  cp "$RUN/stage_a.i" "$RUN/in.c"
  CC_META=$(run_bench 8 "$CC")
  CC_RC=${CC_META%%|*}
  REST=${CC_META#*|}
  CC_MS=${REST%%|*}
  CC_RSS=${REST#*|}
  SUM_CC_MS=$((SUM_CC_MS + CC_MS))
  [ "$CC_MS" -gt "$MAX_CC_MS" ] && MAX_CC_MS=$CC_MS
  [ "$CC_RSS" -gt "$PEAK_CC_RSS" ] && PEAK_CC_RSS=$CC_RSS

  if [ "$CC_RC" -eq 124 ]; then
    TIMEOUT_N=$((TIMEOUT_N + 1))
    printf "%s\t%s\tCC_TIMEOUT\t0\t%s\t%s\t%s\t%s\n" "$REL" "$SZ" "$PP_MS" "$CC_MS" "$PP_RSS" "$CC_RSS" >> "$LOG"
    echo "CC_TIMEOUT" >> "$SIG"
    echo "CC_TIMEOUT|$REL|" >> "$ERR_DUMP"
    continue
  fi
  if [ "$CC_RC" -eq 0 ] && [ -s "$RUN/out.bin" ]; then
    BSZ=$(wc -c < "$RUN/out.bin")
    PASS=$((PASS + 1))
    TOTAL_IMG=$((TOTAL_IMG + BSZ))
    printf "%s\t%s\tPASS\t%s\t%s\t%s\t%s\t%s\n" "$REL" "$SZ" "$BSZ" "$PP_MS" "$CC_MS" "$PP_RSS" "$CC_RSS" >> "$LOG"
  else
    CC_FAIL=$((CC_FAIL + 1))
    printf "%s\t%s\tCC_FAIL(%s)\t0\t%s\t%s\t%s\t%s\n" "$REL" "$SZ" "$CC_RC" "$PP_MS" "$CC_MS" "$PP_RSS" "$CC_RSS" >> "$LOG"
    MISS=$(awk '/^MISS:/{getline; gsub(/^[ \t\r]+|[ \t\r]+$/,""); print "MISS:"$0; exit}' "$RUN/.last_out")
    if [ -n "$MISS" ]; then
      echo "$MISS" >> "$SIG"
      CTX=$(grep -A2 '^MISS:' "$RUN/.last_out" | tr '\r\n' ' ')
      echo "${MISS}|${REL}|${CTX}" >> "$ERR_DUMP"
    else
      SITE=$(grep -m1 '^SITE:' "$RUN/.last_out" | tr -d '\r')
      if [ -n "$SITE" ]; then
        echo "$SITE" >> "$SIG"
        CTX=$(grep -A10 '^SITE:' "$RUN/.last_out" | tr '\r\n' ' ')
        echo "${SITE}|${REL}|${CTX}" >> "$ERR_DUMP"
      else
        echo "CC_RC:$CC_RC" >> "$SIG"
        echo "CC_RC:$CC_RC|${REL}|" >> "$ERR_DUMP"
      fi
    fi
  fi

  if [ $((IDX % 25)) -eq 0 ] || [ "$IDX" -eq "$TOTAL" ]; then
    EL_MS=$(( $(now_ms) - WALL_START ))
    if [ "$BENCH" = "1" ]; then
      AVG_MS=$(( (SUM_PP_MS + SUM_CC_MS) / IDX ))
      MAX_RSS=$PEAK_PP_RSS
      [ "$PEAK_CC_RSS" -gt "$MAX_RSS" ] && MAX_RSS=$PEAK_CC_RSS
      echo "  [$IDX/$TOTAL] pass=$PASS cc_fail=$CC_FAIL img=${TOTAL_IMG}B | t=${EL_MS}ms avg=${AVG_MS}ms/f peak_rss=${MAX_RSS}KB"
    else
      echo "  [$IDX/$TOTAL] pass=$PASS cc_fail=$CC_FAIL img=${TOTAL_IMG}B | t=${EL_MS}ms"
    fi
  fi
done < "$RUN_LIST"

WALL_END=$(now_ms)
WALL_MS=$((WALL_END - WALL_START))
[ "$WALL_MS" -le 0 ] && WALL_MS=1
WALL_S=$((WALL_MS / 1000))
WALL_DEC=$(( (WALL_MS % 1000) / 10 ))
PCT=0
[ "$TOTAL" -gt 0 ] && PCT=$((PASS * 100 / TOTAL))
FPS_X10=$((TOTAL * 10000 / WALL_MS))

echo ""
echo "=========================================="
echo "BENCHMARK & SWEEP SUMMARY (ARCH=arm64)"
echo "Files: $TOTAL (skipped $SKIPPED) | PASS: $PASS ($PCT%) | PP_FAIL: $PP_FAIL | CC_FAIL: $CC_FAIL | TIMEOUT: $TIMEOUT_N"
echo "ARM64 emitted: ${TOTAL_IMG}B"
echo "Wall time: ${WALL_S}.$(printf '%02d' "$WALL_DEC")s | Rate: $((FPS_X10/10)).$((FPS_X10%10)) files/s"
echo "=========================================="
echo "=== TOP 20 UNIQUE GAP SIGNATURES ==="
sort "$SIG" | uniq -c | sort -rn | head -n 20
echo "=========================================="
echo "Full TSV: $LOG"
echo "Error dump: $ERR_DUMP"
