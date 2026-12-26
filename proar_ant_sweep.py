#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""P-Roar Ant Colony Sweep:
  Route A (symlink+verify) || Route B (config) -> AND barrier
  -> Lane C warm-up -> firmware check -> HCID v2 cache via proar_ninja
  -> Worker Ants (parallel proar_c_pp-arm64) -> Queen Ant (strict -j1 proar_c_cc-arm64)
  -> Parity Guard (count/dup/SHA-256 check -> parity_arm64.tsv)
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import glob
import hashlib
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time


DEFAULT_SUBDIRS = ("lib", "init", "kernel", "mm", "ipc")
LINK_DIRS = (
    "include", "arch", "init", "lib", "kernel", "mm", "fs",
    "drivers", "ipc", "scripts", "crypto", "security", "net", "block", "sound",
)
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
FALLBACK_NON_ARM64_RE = re.compile(
    r"^lib/raid6/(?:avx|sse|mmx|altivec|vpermxor|loongarch|rvv|s390vx|recov_avx|recov_ssse3|recov_rvv|recov_s390).*\.c$"
    r"|^lib/zlib_dfltcc/"
    r"|_dfltcc\.c$"
)
TEST_RE = re.compile(
    r"^lib/test_.*\.c$|^lib/tests/|^lib/kunit/|_kunit\.c$|_test\.c$|^kernel/kunit/|^mm/kfence/kfence_test\.c$"
)


def extract_sig(stdout: str, stderr: str, rc: int) -> str:
    lines = [ln.strip() for ln in (stdout + "\n" + stderr).splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if ln == "MISS:" and i + 1 < len(lines):
            return f"MISS:{lines[i + 1]}"
        if ln.startswith(("MISS:", "PATCH_FAIL:")):
            return ln
    for ln in lines:
        if ln.startswith("SITE:"):
            return ln
    if rc < 0:
        return f"SIG={-rc}"
    return lines[0][:80] if lines else f"RC={rc}"


def link_tree(src: str, dst: str) -> tuple[bool, str]:
    os.makedirs(dst, exist_ok=True)
    for d in LINK_DIRS:
        sp = os.path.join(src, d)
        dp = os.path.join(dst, d)
        if os.path.isdir(sp):
            if os.path.islink(dp) or os.path.exists(dp):
                if os.path.islink(dp) and os.path.realpath(dp) == os.path.realpath(sp):
                    continue
                if os.path.islink(dp):
                    os.unlink(dp)
            if not os.path.exists(dp):
                os.symlink(sp, dp)
            if not (os.path.islink(dp) and os.path.isdir(dp)):
                return False, f"broken symlink {dp} -> {sp}"
    return True, f"symlinks verified in {dst}"


def build_prefix(tools_dir: str, out_path: str) -> tuple[bool, str]:
    tgt = os.path.join(tools_dir, "targets", "arm64.target")
    std = os.path.join(tools_dir, "standards", "gnu11.std")
    lines = ["/* P-Roar ARCH=arm64 target + gnu11 defines */"]
    if os.path.isfile(tgt):
        with open(tgt, "r", errors="replace") as f:
            txt = f.read()
        if "POINTER_SIZE=8" not in txt or "BITS=64" not in txt:
            return False, f"invalid 64-bit target: {tgt}"
        for raw in txt.splitlines():
            if raw.startswith("DEFINE="):
                tv = raw[7:]
                k, v = tv.split("=", 1)
                lines.append(f"#define {k} {v}")
            elif raw.startswith("UNDEF="):
                lines.append(f"#undef {raw[6:]}")
    else:
        return False, f"missing target descriptor: {tgt}"
    if os.path.isfile(std):
        with open(std, "r", errors="replace") as f:
            for raw in f:
                if raw.startswith("DEFINE="):
                    k, v = raw[7:].strip().split("=", 1)
                    lines.append(f"#define {k} {v}")
    content = "\n".join(lines) + "\n"
    if "CONFIG_ARM64 1" not in content or "CONFIG_64BIT 1" not in content:
        return False, "prefix missing CONFIG_ARM64/CONFIG_64BIT"
    with open(out_path, "w") as f:
        f.write(content)
    return True, f"config prefix ready ({len(content)}B)"


def filter_arm64_files(src: str, subdirs: tuple[str, ...]) -> tuple[list[str], int]:
    raw_files = []
    for d in subdirs:
        base = os.path.join(src, d)
        if os.path.isdir(base):
            raw_files.extend(glob.glob(os.path.join(base, "**/*.c"), recursive=True))
    raw_files.sort()

    enabled_cfg = set(ARM64_CFG)
    cfg_dir = os.path.join(src, "arch", "arm64", "configs")
    if os.path.isdir(cfg_dir):
        for name in ("gki_defconfig", "microdroid_defconfig", "hardening.config", "defconfig"):
            p = os.path.join(cfg_dir, name)
            if os.path.isfile(p):
                with open(p, "r", errors="replace") as fh:
                    for raw in fh:
                        ln = raw.strip()
                        if ln.startswith("CONFIG_") and "=" in ln:
                            k, v = ln.split("=", 1)
                            if v.strip() in ("y", "m"):
                                enabled_cfg.add(k.strip())

    mk_cache = {}
    obj_re = re.compile(r"^(?:obj|lib|hostprogs|targets)-(y|m|\$\((CONFIG_[A-Z0-9_]+)\))\s*[+:]?=\s*(.*)$")

    def parse_mk(d: str):
        if d in mk_cache:
            return mk_cache[d]
        info = {}
        mp = os.path.join(d, "Makefile")
        if os.path.isfile(mp):
            stack = []
            cur = ""
            logical = []
            with open(mp, "r", errors="replace") as fh:
                for raw in fh:
                    s = raw.split("#", 1)[0].rstrip("\r\n")
                    if s.endswith("\\"):
                        cur += s[:-1] + " "
                    else:
                        cur += s
                        if cur.strip():
                            logical.append(cur.strip())
                        cur = ""
            if cur.strip():
                logical.append(cur.strip())
            for ln in logical:
                m_if = re.match(r"^(ifeq|ifneq|ifdef|ifndef)\s+(.*)$", ln)
                if m_if:
                    kw, expr = m_if.group(1), m_if.group(2)
                    toks = set(re.findall(r"CONFIG_[A-Z0-9_]+|ARCH|x86|i386|arm64|aarch64|riscv|s390|powerpc|ppc|mips|loongarch", expr))
                    is_non = is_a64 = False
                    if toks & NON_ARM64_CFG:
                        is_non = kw in ("ifeq", "ifdef")
                        is_a64 = kw in ("ifneq", "ifndef")
                    elif "ARCH" in toks:
                        if "arm64" in toks or "aarch64" in toks:
                            is_a64 = kw in ("ifeq", "ifdef")
                            is_non = kw in ("ifneq", "ifndef")
                        elif toks & {"x86", "i386", "riscv", "s390", "powerpc", "ppc", "mips", "loongarch"}:
                            is_non = kw in ("ifeq", "ifdef")
                            is_a64 = kw in ("ifneq", "ifndef")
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
                tgt_cfg, rhs = m.group(2), m.group(3)
                in_non = any(n for n, _ in stack)
                in_a64 = any(a for _, a in stack)
                for tok in rhs.split():
                    if not tok.endswith(".o"):
                        continue
                    ent = info.setdefault(tok[:-2], {"keep": False, "non_arm64": False})
                    if tgt_cfg:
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
        mk_cache[d] = info
        return info

    kept = []
    skipped = 0
    for fp in raw_files:
        rel = fp[len(src) + 1:]
        if TEST_RE.search(rel):
            skipped += 1
            continue
        ent = parse_mk(os.path.dirname(fp)).get(os.path.splitext(os.path.basename(fp))[0])
        if ent and ent["non_arm64"] and not ent["keep"]:
            skipped += 1
            continue
        if FALLBACK_NON_ARM64_RE.search(rel):
            skipped += 1
            continue
        kept.append(fp)
    return kept, skipped


def main() -> int:
    ap = argparse.ArgumentParser(description="P-Roar Ant Colony Sweep (parallel PP -> -j1 CC -> Parity)")
    ap.add_argument("--bin", default=os.path.expanduser("~/proar_v136"))
    ap.add_argument("--src", default=os.path.expanduser("~/proar_kern_full/src"))
    ap.add_argument("--work", default=os.path.expanduser("~/proar_kern_full"))
    ap.add_argument("--tools", default=os.path.expanduser("~/P-Roar/tools"))
    ap.add_argument("--pp-jobs", type=int, default=4, help="Parallel worker ants for PP (CC stays strictly -j1)")
    ap.add_argument("--pp-timeout", type=int, default=45)
    ap.add_argument("--cc-timeout", type=int, default=15)
    ap.add_argument("--err", default="/storage/emulated/0/Download/proar_all_errors_arm64.txt")
    args = ap.parse_args()

    pp_bin = os.path.join(args.bin, "proar_c_pp-arm64")
    cc_bin = os.path.join(args.bin, "proar_c_cc-arm64")
    for p in (pp_bin, cc_bin):
        if not os.path.isfile(p):
            print(f"ERROR: missing binary {p}", file=sys.stderr)
            return 1

    run_dir = os.path.join(args.work, "run")
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(os.path.join(args.src, "include/generated"), exist_ok=True)
    os.makedirs(os.path.join(args.src, "arch/arm64/include/generated/asm"), exist_ok=True)
    prefix_path = os.path.join(args.work, "arm64_prefix.h")

    # Parallel Route A || Route B -> AND-gate barrier
    with ThreadPoolExecutor(max_workers=2) as ex:
        fa = ex.submit(link_tree, args.src, run_dir)
        fb = ex.submit(build_prefix, args.tools, prefix_path)
        ra_ok, ra_msg = fa.result()
        rb_ok, rb_msg = fb.result()

    print(f"[ROUTE A] {'READY' if ra_ok else 'FAIL'} | {ra_msg}", flush=True)
    print(f"[ROUTE B] {'READY' if rb_ok else 'FAIL'} | {rb_msg}", flush=True)
    if not (ra_ok and rb_ok):
        print("[BARRIER] ABORT — both routes must be READY", file=sys.stderr)
        return 2
    print("[BARRIER] AND-gate PASS -> Lane C warm-up", flush=True)

    # Lane C warm-up
    for exe, rel_hdr in (
        ("proar_gen_cpucaps-arm64", "arch/arm64/include/generated/asm/cpucap-defs.h"),
        ("proar_gen_sysreg-arm64", "arch/arm64/include/generated/asm/sysreg-defs.h"),
    ):
        hp = os.path.join(args.src, rel_hdr)
        if not os.path.isfile(hp) or os.path.getsize(hp) == 0:
            gp = os.path.join(args.bin, exe)
            if os.path.isfile(gp):
                subprocess.run([gp], cwd=args.src, check=False)
        if os.path.isfile(hp):
            with open(hp, "r", errors="replace") as f:
                defs = sum(1 for ln in f if ln.startswith("#define "))
            print(f"[WARMUP] {rel_hdr} OK ({defs} #defines)", flush=True)
        else:
            print(f"[WARMUP] WARN: {rel_hdr} missing", flush=True)

    # Filter ARM64 target files
    files, skipped = filter_arm64_files(args.src, DEFAULT_SUBDIRS)
    total = len(files)
    n_ants = max(1, min(args.pp_jobs, total))
    print(f"[COLONY] {total} files (skipped {skipped}) | {n_ants} PP worker ants -> 1 Queen Ant (-j1 CC) -> Parity Guard", flush=True)

    with open(prefix_path, "rb") as pf:
        prefix_bytes = pf.read()

    # Prepare isolated ant workdirs + symlink trees + staging dir for .i files
    stage_dir = os.path.join(run_dir, "ant_stage")
    if os.path.isdir(stage_dir):
        shutil.rmtree(stage_dir)
    os.makedirs(stage_dir, exist_ok=True)
    ant_dirs = []
    idx_files = [
        fn for fn in ("autoconf_idx.bin", "hcache_idx.bin", "kcache_idx.bin", "lcache_idx.bin", "ppid_idx.bin", "gnu")
        if os.path.exists(os.path.join(run_dir, fn))
    ]
    if idx_files:
        print(f"[INDEX] Symlinking {len(idx_files)} resource(s) into {n_ants} ants: {', '.join(idx_files)}", flush=True)
    for wid in range(n_ants):
        wd = os.path.join(run_dir, f"ant_{wid}")
        ok, msg = link_tree(args.src, wd)
        if not ok:
            print(f"[ANT {wid}] FAIL: {msg}", file=sys.stderr)
            return 2
        for fn in idx_files:
            sp = os.path.join(run_dir, fn)
            dp = os.path.join(wd, fn)
            if os.path.lexists(dp):
                if os.path.islink(dp) and os.path.realpath(dp) == os.path.realpath(sp):
                    continue
                if os.path.islink(dp):
                    os.unlink(dp)
            if not os.path.exists(dp):
                os.symlink(sp, dp)
        ant_dirs.append(wd)

    # Bounded queue keeps RAM low while keeping Queen Ant fed 100% of the time
    q: queue.Queue = queue.Queue(maxsize=n_ants * 4)
    sentinels = object()
    stop_event = threading.Event()
    pp_lock = threading.Lock()
    pp_seen = set()

    def worker_ant(wid: int, shard_items: list[tuple[int, str]]):
        wd = ant_dirs[wid]
        in_p = os.path.join(wd, "in.c")
        si_p = os.path.join(wd, "stage_a.i")
        for idx, fp in shard_items:
            if stop_event.is_set():
                return
            rel = fp[len(args.src) + 1:]
            t0 = time.monotonic()
            if os.path.exists(si_p):
                os.remove(si_p)
            with open(fp, "rb") as sf, open(in_p, "wb") as df:
                df.write(prefix_bytes)
                df.write(sf.read())
            try:
                p = subprocess.run([pp_bin], cwd=wd, capture_output=True, text=True, timeout=args.pp_timeout)
                pp_ms = int((time.monotonic() - t0) * 1000)
                if p.returncode == 0 and os.path.isfile(si_p) and os.path.getsize(si_p) > 0:
                    handoff = os.path.join(stage_dir, f"{idx:04d}.i")
                    shutil.move(si_p, handoff)
                    item = (idx, rel, os.path.getsize(fp), "OK", 0, pp_ms, handoff, "")
                else:
                    item = (idx, rel, os.path.getsize(fp), "PP_FAIL", p.returncode, pp_ms, "", extract_sig(p.stdout, p.stderr, p.returncode))
            except subprocess.TimeoutExpired:
                pp_ms = int((time.monotonic() - t0) * 1000)
                item = (idx, rel, os.path.getsize(fp), "PP_TIMEOUT", 124, pp_ms, "", "PP_TIMEOUT")
            with pp_lock:
                pp_seen.add(idx)
            while not stop_event.is_set():
                try:
                    q.put(item, timeout=0.2)
                    break
                except queue.Full:
                    continue

    # Launch Worker Ants in balanced interleaved shards
    indexed = list(enumerate(files))
    threads = []
    for wid in range(n_ants):
        shard = indexed[wid::n_ants]
        t = threading.Thread(target=worker_ant, args=(wid, shard), daemon=True)
        t.start()
        threads.append(t)

    # Queen Ant: STRICTLY -j1 proar_c_cc-arm64 consumer
    t_wall0 = time.monotonic()
    passed = pp_fail = cc_fail = timeouts = total_bytes = done = 0
    sum_pp_ms = sum_cc_ms = 0
    gaps = collections.Counter()
    tsv_rows = ["file\tsrc_bytes\tstatus\tout_bytes\tpp_ms\tcc_ms\tsha256"]
    parity_rows = ["idx\tfile\tstatus\tout_bytes\tsha256"]
    err_lines = []
    cc_seen = set()
    dups = 0

    def queen_done_waiter():
        for t in threads:
            t.join()
        q.put(sentinels)

    waiter = threading.Thread(target=queen_done_waiter, daemon=True)
    waiter.start()

    cc_in = os.path.join(run_dir, "in.c")
    cc_out = os.path.join(run_dir, "out.bin")
    try:
        while True:
            item = q.get()
            if item is sentinels:
                break
            idx, rel, src_sz, pp_st, pp_rc, pp_ms, handoff, pp_sig = item
            done += 1
            sum_pp_ms += pp_ms
            if idx in cc_seen:
                dups += 1
            cc_seen.add(idx)

            if pp_st != "OK":
                if pp_st == "PP_TIMEOUT":
                    timeouts += 1
                else:
                    pp_fail += 1
                gaps[f"PP:{pp_sig}"] += 1
                tsv_rows.append(f"{rel}\t{src_sz}\t{pp_st}\t0\t{pp_ms}\t0\t")
                parity_rows.append(f"{idx}\t{rel}\t{pp_st}\t0\t")
                err_lines.append(f"{pp_st}|{rel}|{pp_sig}")
            else:
                for tmp in (cc_out, os.path.join(run_dir, "out.bin.part")):
                    if os.path.exists(tmp):
                        os.remove(tmp)
                shutil.move(handoff, cc_in)
                tc0 = time.monotonic()
                try:
                    c = subprocess.run([cc_bin], cwd=run_dir, capture_output=True, text=True, timeout=args.cc_timeout)
                    cc_ms = int((time.monotonic() - tc0) * 1000)
                    sum_cc_ms += cc_ms
                    if c.returncode == 0 and os.path.isfile(cc_out) and os.path.getsize(cc_out) > 0:
                        data = open(cc_out, "rb").read()
                        bsz = len(data)
                        h = hashlib.sha256(data).hexdigest()[:16]
                        passed += 1
                        total_bytes += bsz
                        tsv_rows.append(f"{rel}\t{src_sz}\tPASS\t{bsz}\t{pp_ms}\t{cc_ms}\t{h}")
                        parity_rows.append(f"{idx}\t{rel}\tPASS\t{bsz}\t{h}")
                    else:
                        cc_fail += 1
                        sig = "EMPTY_OUT" if (c.returncode == 0) else extract_sig(c.stdout, c.stderr, c.returncode)
                        gaps[sig] += 1
                        tsv_rows.append(f"{rel}\t{src_sz}\tCC_FAIL({c.returncode})\t0\t{pp_ms}\t{cc_ms}\t")
                        parity_rows.append(f"{idx}\t{rel}\tCC_FAIL({c.returncode})\t0\t")
                        err_lines.append(f"{sig}|{rel}|{(c.stdout + c.stderr).replace(chr(10), ' ')[:260]}")
                except subprocess.TimeoutExpired:
                    cc_ms = int((time.monotonic() - tc0) * 1000)
                    sum_cc_ms += cc_ms
                    timeouts += 1
                    gaps["CC_TIMEOUT"] += 1
                    tsv_rows.append(f"{rel}\t{src_sz}\tCC_TIMEOUT\t0\t{pp_ms}\t{cc_ms}\t")
                    parity_rows.append(f"{idx}\t{rel}\tCC_TIMEOUT\t0\t")
                    err_lines.append(f"CC_TIMEOUT|{rel}|")

            if done % 25 == 0 or done == total:
                el = time.monotonic() - t_wall0
                rate = done / el if el > 0 else 0.0
                print(
                    f"  [{done}/{total}] pass={passed} cc_fail={cc_fail} pp_fail={pp_fail} "
                    f"img={total_bytes}B | {rate:.2f} f/s | t={el:.1f}s",
                    flush=True,
                )
    except KeyboardInterrupt:
        stop_event.set()
        print("\nInterrupted — saving partial results...", flush=True)

    wall = time.monotonic() - t_wall0
    rate = (done / wall) if wall > 0 else 0.0
    pct = (100 * passed // done) if done else 0
    avg_pp = (sum_pp_ms // done) if done else 0
    avg_cc = (sum_cc_ms // max(1, passed + cc_fail))
    missing_n = total - len(cc_seen)

    tsv_path = os.path.join(args.work, "results_arm64.tsv")
    parity_path = os.path.join(args.work, "parity_arm64.tsv")
    with open(tsv_path, "w") as f:
        f.write("\n".join(tsv_rows) + "\n")
    with open(parity_path, "w") as f:
        f.write("\n".join(parity_rows) + "\n")
    try:
        os.makedirs(os.path.dirname(args.err), exist_ok=True)
        with open(args.err, "w") as f:
            f.write("\n".join(err_lines) + "\n")
    except OSError:
        pass

    print("=" * 56)
    print(f"ANT COLONY SWEEP SUMMARY (ARCH=arm64, PP_JOBS={n_ants}, CC=-j1)")
    print(f"Files: {done}/{total} (skipped {skipped}) | PASS: {passed} ({pct}%) | PP_FAIL: {pp_fail} | CC_FAIL: {cc_fail} | TIMEOUT: {timeouts}")
    print(f"ARM64 emitted: {total_bytes}B | Avg PP: {avg_pp}ms/f | Avg CC: {avg_cc}ms/f")
    print(f"Wall time: {wall:.2f}s | Rate: {rate:.2f} files/s")
    print(f"[PARITY] seen={len(cc_seen)}/{total} dups={dups} missing={missing_n} -> {'OK' if (dups == 0 and missing_n == 0) else 'MISMATCH'}")
    print("=== TOP 20 UNIQUE GAP SIGNATURES ===")
    for k, v in gaps.most_common(20):
        print(f"  {v:4d} {k}")
    print("=" * 56)
    print(f"TSV: {tsv_path}")
    print(f"Parity: {parity_path}")
    print(f"Errors: {args.err}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
