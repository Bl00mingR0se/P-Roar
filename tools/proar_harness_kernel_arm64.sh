#!/usr/bin/env bash
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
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
TOOLS_DIR="$(dirname "$0")"
STD="${STD:-gnu11}"
STD_FILE="$TOOLS_DIR/standards/${STD}.std"
if [ ! -f "$STD_FILE" ]; then
  echo "[FAIL] Unknown C dialect STD=${STD} (missing $STD_FILE)"
  exit 1
fi
TARGET_FILE="$TOOLS_DIR/targets/${ARCH}.target"
ARM64_PREFIX="$WORK/${ARCH}_prefix.h"
if [ -f "$TARGET_FILE" ]; then
  if ! grep -qx 'POINTER_SIZE=8' "$TARGET_FILE" || ! grep -qx 'BITS=64' "$TARGET_FILE"; then
    echo "[FAIL] P-Roar is strictly 64-bit only (invalid target: $TARGET_FILE)"
    exit 1
  fi
  {
    echo "/* P-Roar ARCH=${ARCH} target defines (from targets/${ARCH}.target) */"
    while IFS='=' read -r tk tv; do
      case "$tk" in
        DEFINE)
          dk="${tv%%=*}"; dv="${tv#*=}"
          echo "#define $dk $dv" ;;
        UNDEF)
          echo "#undef $tv" ;;
      esac
    done < "$TARGET_FILE"
  } > "$ARM64_PREFIX"
else
  cat > "$ARM64_PREFIX" << 'HEOF'
/* P-Roar ARCH=arm64 target defines (fallback) */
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
fi
{
  echo "/* P-Roar STD=${STD} dialect defines (from standards/${STD}.std) */"
  while IFS='=' read -r sk sv; do
    case "$sk" in
      DEFINE)
        dk="${sv%%=*}"; dv="${sv#*=}"
        echo "#define $dk $dv" ;;
    esac
  done < "$STD_FILE"
} >> "$ARM64_PREFIX"

printf "file\tsrc_bytes\tstatus\tout_bytes\tpp_ms\tcc_ms\tpp_rss_kb\tcc_rss_kb\n" > "$LOG"
: > "$SIG"
mkdir -p "$(dirname "$ERR_DUMP")" 2>/dev/null || true
: > "$ERR_DUMP"

echo "=========================================="
echo "P-Roar KERNEL SWEEP v9 (INFERNO v41i+ninja978) (ARCH=$ARCH, ARM64_ONLY=$ARM64_ONLY, BENCH=$BENCH)"
echo "Branch: $BRANCH"
echo "Subdirs: $SUBDIRS | STD: $STD"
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
SKIPPED_LOG="$WORK/skipped_arm64.tsv"
: > "$SKIPPED_LOG"
if [ "$ARM64_ONLY" = "1" ]; then
  if command -v python3 >/dev/null 2>&1; then
    SKIPPED=$(python3 - "$SRC" "$RAW_LIST" "$LIST" "$SKIPPED_LOG" << 'KBPY'
import os, re, sys
src, raw_list, out_list, skip_log = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

NON_ARM64_CFG = {
    "CONFIG_X86", "CONFIG_X86_32", "CONFIG_X86_64", "CONFIG_X86_PAE",
    "CONFIG_S390", "CONFIG_PPC", "CONFIG_PPC32", "CONFIG_PPC64",
    "CONFIG_RISCV", "CONFIG_LOONGARCH", "CONFIG_ARM", "CONFIG_MIPS",
    "CONFIG_SPARC", "CONFIG_SPARC32", "CONFIG_SPARC64", "CONFIG_SH",
    "CONFIG_SUPERH", "CONFIG_UML", "CONFIG_ALPHA", "CONFIG_M68K",
    "CONFIG_PARISC", "CONFIG_XTENSA", "CONFIG_MICROBLAZE", "CONFIG_NIOS2",
    "CONFIG_OPENRISC", "CONFIG_HEXAGON", "CONFIG_CSKY", "CONFIG_ARC",
    "CONFIG_ZLIB_DFLTCC", "CONFIG_PPC_PSERIES", "CONFIG_ALTIVEC",
    "CONFIG_KUNIT", "CONFIG_KUNIT_TEST", "CONFIG_X86_FEATURE_NAMES",
}
ARM64_CFG = {"CONFIG_ARM64", "CONFIG_64BIT", "CONFIG_NEON", "CONFIG_KERNEL_MODE_NEON", "CONFIG_ARM64_MODULE_PLTS"}

# Also load enabled CONFIG_ flags from arm64 defconfigs for transparency
cfg_dir = os.path.join(src, "arch", "arm64", "configs")
defcfg_names = [n.strip() for n in os.environ.get("DEFCONFIG", "gki_defconfig,microdroid_defconfig,hardening.config,defconfig").split(",") if n.strip()]
enabled_cfg = set(ARM64_CFG)
if os.path.isdir(cfg_dir):
    for name in defcfg_names:
        p = os.path.join(cfg_dir, name)
        if not os.path.isfile(p):
            continue
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                ln = raw.strip()
                if ln.startswith("CONFIG_") and "=" in ln:
                    k, v = ln.split("=", 1)
                    if v.strip() in ("y", "m"):
                        enabled_cfg.add(k.strip())

# Parse Kbuild Makefiles per directory to map stem.c -> set of gating arch flags / ifeq blocks
def read_logical_lines(path):
    lines = []
    cur = ""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            s = raw.split("#", 1)[0].rstrip("\r\n")
            if s.endswith("\\"):
                cur += s[:-1] + " "
            else:
                cur += s
                if cur.strip():
                    lines.append(cur.strip())
                cur = ""
    if cur.strip():
        lines.append(cur.strip())
    return lines

makefile_cache = {}
def parse_makefile_dir(d):
    if d in makefile_cache:
        return makefile_cache[d]
    info = {}  # obj_stem -> {"uncond": bool, "cfg_on": set(), "cfg_off": set(), "arch_only_non_arm64": bool}
    mp = os.path.join(d, "Makefile")
    if not os.path.isfile(mp):
        makefile_cache[d] = info
        return info
    stack = []  # list of (kind, is_non_arm64_only, is_arm64)
    obj_re = re.compile(r"^(?:obj|lib|hostprogs|targets)-(y|m|\$\((CONFIG_[A-Z0-9_]+)\))\s*[+:]?=\s*(.*)$")
    for ln in read_logical_lines(mp):
        m_if = re.match(r"^(ifeq|ifneq|ifdef|ifndef)\s+(.*)$", ln)
        if m_if:
            kw, expr = m_if.group(1), m_if.group(2)
            toks = set(re.findall(r"CONFIG_[A-Z0-9_]+|ARCH|x86|i386|arm64|aarch64|riscv|s390|powerpc|ppc|mips|loongarch", expr))
            is_non = False
            is_a64 = False
            if toks & NON_ARM64_CFG:
                is_non = (kw in ("ifeq", "ifdef"))
                is_a64 = (kw in ("ifneq", "ifndef"))
            elif "ARCH" in toks:
                if "arm64" in toks or "aarch64" in toks:
                    is_a64 = (kw in ("ifeq", "ifdef"))
                    is_non = (kw in ("ifneq", "ifndef"))
                elif toks & {"x86", "i386", "riscv", "s390", "powerpc", "ppc", "mips", "loongarch"}:
                    is_non = (kw in ("ifeq", "ifdef"))
                    is_a64 = (kw in ("ifneq", "ifndef"))
            stack.append((is_non, is_a64))
            continue
        if ln == "else":
            if stack:
                n, a = stack[-1]
                stack[-1] = (a, n)
            continue
        if ln == "endif":
            if stack:
                stack.pop()
            continue
        m = obj_re.match(ln)
        if not m:
            continue
        tgt_cfg = m.group(2)
        rhs = m.group(3)
        in_non = any(n for n, _ in stack)
        in_a64 = any(a for _, a in stack)
        for tok in rhs.split():
            if not tok.endswith(".o"):
                continue
            stem = tok[:-2]
            ent = info.setdefault(stem, {"keep": False, "non_arm64": False, "cfg_seen": set()})
            if tgt_cfg:
                ent["cfg_seen"].add(tgt_cfg)
                if tgt_cfg in NON_ARM64_CFG and not in_a64:
                    ent["non_arm64"] = True
                elif tgt_cfg in ARM64_CFG or (tgt_cfg in enabled_cfg and not in_non):
                    ent["keep"] = True
                elif in_non and not in_a64:
                    ent["non_arm64"] = True
                else:
                    ent["keep"] = True
            else:
                if in_non and not in_a64:
                    ent["non_arm64"] = True
                else:
                    ent["keep"] = True
    makefile_cache[d] = info
    return info

# Known non-ARM64 SIMD/arch filenames where Makefiles use dynamic $(eval)/$(wildcard) rules
FALLBACK_NON_ARM64_RE = re.compile(
    r"^lib/raid6/(?:avx|sse|mmx|altivec|vpermxor|loongarch|rvv|s390vx|recov_avx|recov_ssse3|recov_rvv|recov_s390).*\.c$"
    r"|^lib/zlib_dfltcc/"
    r"|_dfltcc\.c$"
)
TEST_RE = re.compile(
    r"^lib/test_.*\.c$|^lib/tests/|^lib/kunit/|_kunit\.c$|_test\.c$|^kernel/kunit/|^mm/kfence/kfence_test\.c$"
)

kept = []
skipped = []
reasons = {}
def add_skip(rel, reason):
    skipped.append((reason, rel))
    reasons[reason] = reasons.get(reason, 0) + 1

with open(raw_list, "r", encoding="utf-8", errors="replace") as fh:
    for raw in fh:
        fp = raw.strip()
        if not fp:
            continue
        rel = fp[len(src) + 1:] if fp.startswith(src + os.sep) else fp
        if TEST_RE.search(rel):
            add_skip(rel, "test_or_kunit")
            continue
        d = os.path.dirname(fp)
        stem = os.path.splitext(os.path.basename(fp))[0]
        minfo = parse_makefile_dir(d)
        ent = minfo.get(stem)
        if ent and ent["non_arm64"] and not ent["keep"]:
            add_skip(rel, "kbuild_non_arm64")
            continue
        if FALLBACK_NON_ARM64_RE.search(rel):
            add_skip(rel, "non_arm64_arch_simd")
            continue
        kept.append(fp)

with open(out_list, "w", encoding="utf-8") as fo:
    for fp in kept:
        fo.write(fp + "\n")
with open(skip_log, "w", encoding="utf-8") as fs:
    for reason, rel in skipped:
        fs.write(f"{reason}\t{rel}\n")

summary = ", ".join(f"{k}={v}" for k, v in sorted(reasons.items()))
print(len(skipped))
if summary:
    sys.stderr.write(f"[STEP] ARM64 filter breakdown: {summary}\n")
KBPY
)
  else
    while IFS= read -r f; do
      REL="${f#$SRC/}"
      case "$REL" in
        lib/raid6/avx*.c|lib/raid6/sse*.c|lib/raid6/mmx.c|lib/raid6/altivec*.c|lib/raid6/vpermxor*.c|lib/raid6/loongarch*.c|lib/raid6/rvv*.c|lib/raid6/s390vx*.c|lib/raid6/recov_avx*.c|lib/raid6/recov_ssse3.c|lib/raid6/recov_rvv.c|lib/raid6/recov_s390*.c)
          SKIPPED=$((SKIPPED + 1)); printf "non_arm64_arch_simd	%s
" "$REL" >> "$SKIPPED_LOG" ;;
        lib/zlib_dfltcc/*|*_dfltcc.c)
          SKIPPED=$((SKIPPED + 1)); printf "non_arm64_arch_simd	%s
" "$REL" >> "$SKIPPED_LOG" ;;
        lib/test_*.c|lib/tests/*|lib/kunit/*|*_kunit.c|*_test.c|kernel/kunit/*|mm/kfence/kfence_test.c)
          SKIPPED=$((SKIPPED + 1)); printf "test_or_kunit	%s
" "$REL" >> "$SKIPPED_LOG" ;;
        *)
          echo "$f" >> "$LIST" ;;
      esac
    done < "$RAW_LIST"
  fi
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

# === P-Roar Order of Operations: Route A (symlink+verify) || Route B (config) -> AND barrier -> Lane C warm-up ===
RA_OK="$RUN/.route_a.ok"
RB_OK="$RUN/.route_b.ok"
rm -f "$RA_OK" "$RB_OK"

(
  # Route A: link kernel trees into $RUN and verify every symlink resolves (non-dangling)
  mkdir -p "$SRC/include/generated" "$SRC/arch/arm64/include/generated/asm"
  LINK_FAIL=0
  for d in include arch init lib kernel mm fs drivers ipc scripts crypto security net block sound; do
    if [ -d "$SRC/$d" ]; then
      ln -sfn "$SRC/$d" "$RUN/$d"
      if [ ! -L "$RUN/$d" ] || [ ! -d "$RUN/$d" ]; then
        echo "[ROUTE A] FAIL: broken symlink $RUN/$d -> $SRC/$d"
        LINK_FAIL=1
      fi
    fi
  done
  if [ "$LINK_FAIL" -eq 0 ] && [ -d "$RUN/include" ] && [ -d "$RUN/arch/arm64/include" ]; then
    echo "OK" > "$RA_OK"
    echo "[ROUTE A] READY: symlinks verified in $RUN"
  else
    echo "[ROUTE A] FAIL"
  fi
) &
PID_A=$!

(
  # Route B: confirm 64-bit target + std prefix ready
  if [ -s "$ARM64_PREFIX" ] && grep -q 'CONFIG_ARM64 1' "$ARM64_PREFIX" && grep -q 'CONFIG_64BIT 1' "$ARM64_PREFIX"; then
    echo "OK" > "$RB_OK"
    echo "[ROUTE B] READY: config prefix ready ($(wc -c < "$ARM64_PREFIX")B)"
  else
    echo "[ROUTE B] FAIL: missing/invalid $ARM64_PREFIX"
  fi
) &
PID_B=$!

wait "$PID_A" "$PID_B"
if [ ! -f "$RA_OK" ] || [ ! -f "$RB_OK" ]; then
  echo "[BARRIER] ABORT: Route A and Route B must both signal READY"
  exit 2
fi
echo "[BARRIER] AND-gate PASS -> Ninja warm-up"

# Lane C warm-up: verify or generate cpucap-defs.h and sysreg-defs.h
for pair in "proar_gen_cpucaps-arm64:arch/arm64/include/generated/asm/cpucap-defs.h" "proar_gen_sysreg-arm64:arch/arm64/include/generated/asm/sysreg-defs.h"; do
  GEN_EXE="${pair%%:*}"
  OUT_HDR="${pair#*:}"
  if [ ! -s "$SRC/$OUT_HDR" ] && [ -x "$BIN_DIR/$GEN_EXE" ]; then
    echo "[WARMUP] Generating $OUT_HDR via $GEN_EXE..."
    (cd "$SRC" && "$BIN_DIR/$GEN_EXE") || echo "[WARMUP] WARN: $GEN_EXE failed"
  fi
  if [ -s "$SRC/$OUT_HDR" ]; then
    echo "[WARMUP] $OUT_HDR OK ($(grep -c '^#define ' "$SRC/$OUT_HDR") #defines)"
  else
    echo "[WARMUP] WARN: $OUT_HDR missing"
  fi
done

if [ -d "$SRC/firmware" ]; then
  echo "[FIRMWARE] present ($(find "$SRC/firmware" -type f | wc -l) files)"
else
  echo "[FIRMWARE] none in $SRC/firmware"
fi

if [ "$HCACHE" = "1" ] && command -v python3 >/dev/null 2>&1; then
  HCACHE_PY="$(dirname "$0")/proar_hcache.py"
  if [ -f "$TOOLS_DIR/update_kernel_def.py" ]; then
    python3 "$TOOLS_DIR/update_kernel_def.py" --check --src-root "$SRC" || true
  fi
  if [ -f "$HCACHE_PY" ]; then
    mkdir -p "$HCACHE_DIR"
    sync_stamp() {
      if [ -f "$1" ]; then
        if [ ! -f "$2" ] || ! cmp -s "$1" "$2"; then cp -f "$1" "$2"; fi
      else
        if [ ! -f "$2" ]; then : > "$2"; fi
      fi
    }
    RL_STAMP="$HCACHE_DIR/.run_list.stamp"
    LM_STAMP="$HCACHE_DIR/.linux_macros.stamp"
    KD_STAMP="$HCACHE_DIR/.kernel_def.stamp"
    sync_stamp "$RUN_LIST" "$RL_STAMP"
    sync_stamp "$TOOLS_DIR/linux_macros.def" "$LM_STAMP"
    sync_stamp "$TOOLS_DIR/kernel.def" "$KD_STAMP"
    PY_BIN="$(command -v python3)"
    SH_BIN="$(command -v sh || echo /bin/sh)"
    HC_WRAP="$RUN/run_hcache_scan.sh"
    cat > "$HC_WRAP" << HC_EOF
#!/bin/sh
export PATH="$(dirname "$PY_BIN"):/usr/bin:/bin"
exec "$PY_BIN" "$HCACHE_PY" scan "$RUN_LIST" \
  --inc "$SRC/include" \
  --inc "$SRC/arch/arm64/include" \
  --inc "$SRC/include/uapi" \
  --inc "$SRC/arch/arm64/include/uapi" \
  --inc "$SRC/include/generated" \
  --inc "$SRC/include/generated/uapi" \
  --cache-dir "$HCACHE_DIR" --arch "$ARCH" \
  --min-files "$HCACHE_MIN_FILES"
HC_EOF
    chmod +x "$HC_WRAP"
    NINJA_BIN="${NINJA_BIN:-}"
    if [ -z "$NINJA_BIN" ]; then
      if [ -x "$BIN_DIR/proar_ninja-arm64" ]; then
        NINJA_BIN="$BIN_DIR/proar_ninja-arm64"
      elif [ -n "${CC_BIN:-}" ] && [ -x "$(dirname "$CC_BIN")/proar_ninja-arm64" ]; then
        NINJA_BIN="$(dirname "$CC_BIN")/proar_ninja-arm64"
      elif [ -x "$HOME/proar_kern_full/proar_ninja-arm64" ]; then
        NINJA_BIN="$HOME/proar_kern_full/proar_ninja-arm64"
      fi
    fi
    HC_T0=$(now_ms)
    if [ -n "$NINJA_BIN" ] && [ -x "$NINJA_BIN" ]; then
      HC_NINJA="$RUN/hcache.ninja"
      cat > "$HC_NINJA" << NJ_EOF
ninja_required_version = 1.12
rule hcache_scan
  command = $SH_BIN $HC_WRAP
  restat = 1
build $HCACHE_DIR/hcache_idx.bin: hcache_scan $RL_STAMP $LM_STAMP $KD_STAMP
NJ_EOF
      echo "[STEP] Coordinating fat-header cache via proar_ninja (min_files=$HCACHE_MIN_FILES)..."
      if "$NINJA_BIN" build "$HC_NINJA" -k1; then
        HC_MODE="proar_ninja"
      else
        echo "[WARN] proar_ninja failed for hcache edge; running wrapper directly"
        sh "$HC_WRAP" || true
        HC_MODE="python3-fallback"
      fi
    else
      echo "[STEP] Running fat-header pre-cache scan (min_files=$HCACHE_MIN_FILES)..."
      sh "$HC_WRAP" || true
      HC_MODE="python3"
    fi
    HC_T1=$(now_ms)
    echo "[STEP] hcache coordinated in $((HC_T1 - HC_T0))ms via $HC_MODE"
    if [ -f "$HCACHE_DIR/hcache_idx.bin" ]; then
      cp -f "$HCACHE_DIR/hcache_idx.bin" "$RUN/hcache_idx.bin"
      echo "[STEP] Staged lazy HCID cache index -> $RUN/hcache_idx.bin ($(wc -c < "$RUN/hcache_idx.bin")B)"
    fi
  fi
fi

WALL_START=$(now_ms)

if [ -n "${NINJA_BIN:-}" ] && [ -x "$NINJA_BIN" ]; then
  SH_RUN="$(command -v sh || echo /bin/sh)"
  RES_DIR="$RUN/res"
  rm -rf "$RES_DIR"
  mkdir -p "$RES_DIR"
  ONE_SH="$RUN/compile_one.sh"
  cat > "$ONE_SH" << ONE_EOF
#!/bin/sh
export PATH="$(dirname "$(command -v wc || echo /usr/bin/wc)"):/usr/bin:/bin"
F="\$1"
OUT_OK="\$2"
RUN="$RUN"
SRC="$SRC"
ARM64_PREFIX="$ARM64_PREFIX"
PP="$PP"
CC="$CC"
LOG="$LOG"
SIG="$SIG"
ERR_DUMP="$ERR_DUMP"
REL="\${F#\$SRC/}"
SZ=\$(wc -c < "\$F")
rm -f "\$RUN/in.c" "\$RUN/stage_a.i" "\$RUN/out.bin" "\$RUN/text.tmp" "\$RUN/rel.tmp" "\$RUN/dbg.tmp"
cat "\$ARM64_PREFIX" "\$F" > "\$RUN/in.c"
(cd "\$RUN" && "\$PP" > "\$RUN/.last_out" 2>&1)
PP_RC=\$?
if [ "\$PP_RC" -ne 0 ] || [ ! -s "\$RUN/stage_a.i" ]; then
  printf "%s\t%s\tPP_FAIL(%s)\t0\t0\t0\t0\t0\n" "\$REL" "\$SZ" "\$PP_RC" >> "\$LOG"
  echo "PP_FAIL:rc=\$PP_RC" >> "\$SIG"
  echo "PP_FAIL:rc=\$PP_RC|\$REL|" >> "\$ERR_DUMP"
  echo "PP_FAIL" > "\$OUT_OK"
  exit 0
fi
cp "\$RUN/stage_a.i" "\$RUN/in.c"
(cd "\$RUN" && "\$CC" > "\$RUN/.last_out" 2>&1)
CC_RC=\$?
if [ "\$CC_RC" -eq 0 ] && [ -s "\$RUN/out.bin" ]; then
  BSZ=\$(wc -c < "\$RUN/out.bin")
  printf "%s\t%s\tPASS\t%s\t0\t0\t0\t0\n" "\$REL" "\$SZ" "\$BSZ" >> "\$LOG"
  echo "\$BSZ" > "\$OUT_OK"
else
  printf "%s\t%s\tCC_FAIL(%s)\t0\t0\t0\t0\t0\n" "\$REL" "\$SZ" "\$CC_RC" >> "\$LOG"
  MISS=\$(awk '/^MISS:/{getline; gsub(/^[ \t\r]+|[ \t\r]+$/,""); print "MISS:"\$0; exit}' "\$RUN/.last_out")
  if [ -n "\$MISS" ]; then
    echo "\$MISS" >> "\$SIG"
    CTX=\$(grep -A2 '^MISS:' "\$RUN/.last_out" | tr '\r\n' ' ')
    echo "\${MISS}|\${REL}|\${CTX}" >> "\$ERR_DUMP"
  else
    SITE=\$(grep -m1 '^SITE:' "\$RUN/.last_out" | tr -d '\r')
    if [ -n "\$SITE" ]; then
      echo "\$SITE" >> "\$SIG"
      CTX=\$(grep -A10 '^SITE:' "\$RUN/.last_out" | tr '\r\n' ' ')
      echo "\${SITE}|\${REL}|\${CTX}" >> "\$ERR_DUMP"
    else
      echo "CC_RC:\$CC_RC" >> "\$SIG"
      echo "CC_RC:\$CC_RC|\${REL}|" >> "\$ERR_DUMP"
    fi
  fi
  echo "CC_FAIL" > "\$OUT_OK"
fi
exit 0
ONE_EOF
  chmod +x "$ONE_SH"
  SWEEP_NINJA="$RUN/kernel_sweep.ninja"
  {
    echo "ninja_required_version = 1.12"
    if [ -f "$HCACHE_DIR/hcache_idx.bin" ]; then
      echo "hcache = $HCACHE_DIR/hcache_idx.bin"
    fi
    echo "rule cc_one"
    echo "  command = $SH_RUN $ONE_SH \$in \$out"
    N_I=0
    while IFS= read -r f; do
      N_I=$((N_I + 1))
      printf "build %s/%04d.ok: cc_one %s\n" "$RES_DIR" "$N_I" "$f"
    done < "$RUN_LIST"
  } > "$SWEEP_NINJA"
  echo "[STEP] Dispatching $TOTAL edges directly through proar_ninja (-k0)..."
  "$NINJA_BIN" build "$SWEEP_NINJA" -k0 >/dev/null
  PASS=$(awk -F'\t' '$3=="PASS"{c++} END{print c+0}' "$LOG")
  PP_FAIL=$(awk -F'\t' '$3~/^PP_FAIL/{c++} END{print c+0}' "$LOG")
  CC_FAIL=$(awk -F'\t' '$3~/^CC_FAIL/{c++} END{print c+0}' "$LOG")
  TIMEOUT_N=$(awk -F'\t' '$3~/TIMEOUT/{c++} END{print c+0}' "$LOG")
  TOTAL_IMG=$(awk -F'\t' '$3=="PASS"{s+=$4} END{print s+0}' "$LOG")
  IDX="$TOTAL"
  WALL_END=$(now_ms)
  echo "  [$IDX/$TOTAL] pass=$PASS cc_fail=$CC_FAIL img=${TOTAL_IMG}B | t=$((WALL_END - WALL_START))ms (via proar_ninja)"
else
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
fi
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
