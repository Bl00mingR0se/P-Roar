#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Copyright (c) 2026 Bl00mingR0se
# tools/proar_hcache.py - Auto-triggered fat-header scanner & incremental pre-cacher for P-Roar
#
# Scans a compile batch's #include graph (or header directory), identifies "fat" headers
# (>= min_bytes OR referenced by >= min_refs files), skips small batches (< min_files) so
# short compiles pay zero startup tax, and caches comment-stripped headers + extracted
# integer #defines + include-guard metadata keyed by (path, size, mtime_ns, arch/flags).

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict

INCLUDE_RE = re.compile(r'^\s*#\s*include\s*([<"])([^>"]+)[>"]', re.MULTILINE)
IFNDEF_GUARD_RE = re.compile(r'^\s*#\s*ifndef\s+([A-Za-z_][A-Za-z0-9_]*)', re.MULTILINE)
PRAGMA_ONCE_RE = re.compile(r'^\s*#\s*pragma\s+once\b', re.MULTILINE)
INT_DEFINE_RE = re.compile(
    r'^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\s+((?:0x[0-9A-Fa-f]+|0b[01]+|\d+))[uUlL]*\s*$'
)
# Matches C strings, char literals, // line comments, /* block comments */
STRIP_RE = re.compile(
    r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/)'
)


def strip_c_comments(text: str) -> str:
    def _repl(m: re.Match) -> str:
        s = m.group(0)
        if s.startswith("//"):
            return ""
        if s.startswith("/*"):
            return "\n" * s.count("\n")
        return s

    cleaned = STRIP_RE.sub(_repl, text)
    out_lines = []
    prev_blank = False
    for line in cleaned.splitlines():
        r = line.rstrip()
        if not r:
            if not prev_blank:
                out_lines.append("")
                prev_blank = True
        else:
            out_lines.append(r)
            prev_blank = False
    return "\n".join(out_lines) + "\n"


def detect_guard(text: str) -> tuple[bool, str]:
    if PRAGMA_ONCE_RE.search(text):
        return True, "__pragma_once__"
    m = IFNDEF_GUARD_RE.search(text[:2048])
    if m:
        name = m.group(1)
        if re.search(rf'^\s*#\s*define\s+{re.escape(name)}\b', text[:4096], re.MULTILINE):
            return True, name
    return False, ""



import ast

ANY_DEFINE_RE = re.compile(
    r'^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)[ \t]+([^\n\\]+)$',
    re.MULTILINE,
)
ENUM_BLOCK_RE = re.compile(r'\benum\b(?:\s+[A-Za-z_][A-Za-z0-9_]*)?\s*\{([^}]*)\}', re.DOTALL)
ENUM_ITEM_RE = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?:=\s*(.+?))?\s*$')
INT_SUFFIX_RE = re.compile(r'\b(0x[0-9A-Fa-f]+|0b[01]+|\d+)[uUlL]+\b')
BIT_HELPER_RE = re.compile(r'\b(?:BIT|BIT_ULL|_BITUL|_BITULL)\s*\(\s*([^()]+)\s*\)')
GENMASK_RE = re.compile(r'\b(?:GENMASK|GENMASK_ULL|GENMASK_U32|GENMASK_U64)\s*\(\s*([^,()]+)\s*,\s*([^,()]+)\s*\)')
AC_HELPER_RE = re.compile(r'\b(?:_AC|_UL|_ULL)\s*\(\s*([^,()]+)(?:\s*,\s*[A-Za-z]+)?\s*\)')
CAST_RE = re.compile(r'\(\s*(?:(?:__force|unsigned|signed|long|short|const|volatile)\s+)*(?:int|char|long|short|u8|u16|u32|u64|s8|s16|s32|s64|__u8|__u16|__u32|__u64|__s32|__s64|size_t|gfp_t|pgprot_t|pteval_t|pmdval_t|pudval_t|p4dval_t|pgdval_t|kuid_t|kgid_t)\s*\*?\s*\)')
SAFE_BIN_OPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a // b if b != 0 else 0,
    ast.BitOr: lambda a, b: a | b,
    ast.BitAnd: lambda a, b: a & b,
    ast.BitXor: lambda a, b: a ^ b,
    ast.LShift: lambda a, b: a << b if 0 <= b < 64 else 0,
    ast.RShift: lambda a, b: a >> b if 0 <= b < 64 else 0,
}
SAFE_UN_OPS = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
    ast.Invert: lambda a: ~a,
}


def _eval_ast_node(node: ast.AST, env: dict[str, int]):
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Name):
        return env.get(node.id)
    if isinstance(node, ast.UnaryOp) and type(node.op) in SAFE_UN_OPS:
        v = _eval_ast_node(node.operand, env)
        return SAFE_UN_OPS[type(node.op)](v) if v is not None else None
    if isinstance(node, ast.BinOp) and type(node.op) in SAFE_BIN_OPS:
        a = _eval_ast_node(node.left, env)
        b = _eval_ast_node(node.right, env)
        if a is None or b is None:
            return None
        if isinstance(node.op, ast.Div) and b == 0:
            return None
        if isinstance(node.op, (ast.LShift, ast.RShift)) and (b < 0 or b >= 64):
            return None
        return SAFE_BIN_OPS[type(node.op)](a, b)
    return None


def safe_eval_c_int_expr(expr: str, env: dict[str, int]) -> int | None:
    s = expr.strip()
    if not s or len(s) > 200:
        return None
    if any(ch in s for ch in ('"', "'", '{', '}', ';', '?', '[', ']', '->')):
        return None
    # Simplify common kernel wrappers
    s = AC_HELPER_RE.sub(r'(\1)', s)
    s = BIT_HELPER_RE.sub(r'(1 << (\1))', s)
    s = GENMASK_RE.sub(r'(((1 << ((\1) - (\2) + 1)) - 1) << (\2))', s)
    s = CAST_RE.sub('', s)
    s = INT_SUFFIX_RE.sub(r'\1', s)
    s = s.replace('&&', ' and ').replace('||', ' or ')
    if ' and ' in s or ' or ' in s or 'sizeof' in s or 'offsetof' in s or 'container_of' in s:
        return None
    try:
        tree = ast.parse(s, mode="eval")
        val = _eval_ast_node(tree.body, env)
        if val is None or val < -(1 << 63) or val >= (1 << 63):
            return None
        return int(val)
    except Exception:
        return None


def extract_int_defines_and_enums(stripped: str, global_env: dict[str, int] | None = None) -> tuple[dict[str, int], dict[str, str]]:
    defs: dict[str, int] = {}
    raw_exprs: dict[str, str] = {}
    env = dict(global_env) if global_env else {}

    # 1. Direct integer #defines + collect unresolved simple expressions
    for m in ANY_DEFINE_RE.finditer(stripped):
        name, body = m.group(1), m.group(2).strip()
        if not body or body.startswith("do ") or body.startswith("if "):
            continue
        im = INT_DEFINE_RE.match(f"#define {name} {body}")
        if im:
            try:
                v = int(im.group(2), 0)
                if -(1 << 63) <= v < (1 << 63):
                    defs[name] = v
                    env[name] = v
                continue
            except ValueError:
                pass
        v = safe_eval_c_int_expr(body, env)
        if v is not None:
            defs[name] = v
            env[name] = v
        elif len(body) <= 180 and not any(tok in body for tok in ("{", "}", ";", '"', "'")):
            raw_exprs[name] = body

    # 2. Extract enum { ... } values (auto-increment + explicit constant expressions)
    for em in ENUM_BLOCK_RE.finditer(stripped):
        block = em.group(1)
        cur = 0
        for item in block.split(","):
            item = item.strip()
            if not item or item.startswith("#"):
                continue
            im = ENUM_ITEM_RE.match(item)
            if not im:
                continue
            ename = im.group(1)
            expr = im.group(2)
            if expr is None:
                defs[ename] = cur
                env[ename] = cur
                cur += 1
            else:
                v = safe_eval_c_int_expr(expr, env)
                if v is not None:
                    defs[ename] = v
                    env[ename] = v
                    cur = v + 1
                else:
                    raw_exprs[ename] = expr
                    cur += 1

    return defs, raw_exprs


def resolve_expr_chains(all_defs: dict[str, int], all_exprs: dict[str, str], passes: int = 3) -> int:
    added = 0
    for _ in range(passes):
        progressed = 0
        for name, expr in list(all_exprs.items()):
            if name in all_defs:
                del all_exprs[name]
                continue
            v = safe_eval_c_int_expr(expr, all_defs)
            if v is not None:
                all_defs[name] = v
                del all_exprs[name]
                added += 1
                progressed += 1
        if progressed == 0:
            break
    return added


def extract_int_defines(stripped: str) -> dict[str, int]:
    defs: dict[str, int] = {}
    for line in stripped.splitlines():
        m = INT_DEFINE_RE.match(line)
        if not m:
            continue
        name, raw_val = m.group(1), m.group(2)
        try:
            defs[name] = int(raw_val, 0)
        except ValueError:
            pass
    return defs


def compute_key(abs_path: str, size: int, mtime_ns: int, arch: str, flags: str) -> str:
    h = hashlib.sha256()
    h.update(f"{abs_path}|{size}|{mtime_ns}|{arch}|{flags}".encode("utf-8"))
    return h.hexdigest()[:16]


def resolve_include(inc_name: str, inc_dirs: list[str], source_dir: str | None) -> str | None:
    if source_dir:
        cand = os.path.join(source_dir, inc_name)
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    for d in inc_dirs:
        cand = os.path.join(d, inc_name)
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    return None


def collect_source_files(target: str) -> list[str]:
    if os.path.isfile(target):
        with open(target, "r", encoding="utf-8", errors="ignore") as f:
            lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
        if lines and all(os.path.exists(p) for p in lines[: min(3, len(lines))]):
            return [p for p in lines if os.path.isfile(p)]
        return [os.path.abspath(target)]
    if os.path.isdir(target):
        found = []
        for root, _, files in os.walk(target):
            for fn in files:
                if fn.endswith((".c", ".cc", ".cpp", ".cxx")):
                    found.append(os.path.abspath(os.path.join(root, fn)))
        found.sort()
        return found
    return []


def load_manifest(manifest_path: str) -> dict:
    if os.path.isfile(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                return data
        except Exception:
            pass
    return {"version": 1, "entries": {}}



def write_hcache_idx_bin(all_defs: dict[str, int], out_path: str) -> tuple[int, int]:
    """Write HCID v2 c0-bucketed binary index with variable-length string table (no name cap)."""
    import struct
    items = []
    for k, v in all_defs.items():
        if not k:
            continue
        try:
            kb = k.encode("ascii")
        except UnicodeEncodeError:
            continue
        if v < -(1 << 63) or v >= (1 << 63):
            continue
        items.append((kb[0], kb, int(v)))
    items.sort(key=lambda x: (x[0], x[1]))

    buckets = [(0, 0)] * 256
    i = 0
    n = len(items)
    while i < n:
        c0 = items[i][0]
        j = i
        while j < n and items[j][0] == c0:
            j += 1
        buckets[c0] = (i, j - i)
        i = j

    str_off = 2064 + n * 16
    str_buf = bytearray()
    buf = bytearray()
    buf.extend(b"HCID")
    buf.extend(struct.pack("<III", 2, n, str_off))
    for start, cnt in buckets:
        buf.extend(struct.pack("<II", start, cnt))
    for _, kb, val in items:
        noff = len(str_buf)
        nlen = len(kb)
        str_buf.extend(kb)
        str_buf.append(0)
        buf.extend(struct.pack("<IIq", noff, nlen, val))
    buf.extend(str_buf)

    with open(out_path, "wb") as f:
        f.write(buf)
    return n, len(buf)



def load_defconfig_defs(src_root: str) -> tuple[dict[str, int], list[str]]:
    cfg_dir = os.path.join(src_root, "arch", "arm64", "configs")
    if not os.path.isdir(cfg_dir):
        return {}, []
    names = [n.strip() for n in os.environ.get("DEFCONFIG", "gki_defconfig,microdroid_defconfig,hardening.config,defconfig").split(",") if n.strip()]
    defs: dict[str, int] = {}
    used: list[str] = []
    for name in names:
        p = os.path.join(cfg_dir, name)
        if not os.path.isfile(p):
            continue
        used.append(name)
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                ln = raw.strip()
                if ln.startswith("# CONFIG_") and ln.endswith(" is not set"):
                    k = ln[2:-len(" is not set")].strip()
                    if k and k not in defs:
                        defs[k] = 0
                    continue
                if not ln.startswith("CONFIG_") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                k = k.strip()
                v = v.strip()
                if v in ("y", "m"):
                    defs[k] = 1
                elif v.startswith('"'):
                    continue
                else:
                    try:
                        defs[k] = int(v, 0)
                    except ValueError:
                        continue
    return defs, used

def write_defs_bucketed(all_defs: dict[str, int], out_path: str, arch: str, hdr_count: int) -> None:
    by_c0: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for k, v in all_defs.items():
        if not k:
            continue
        by_c0[k[0]].append((k, v))

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"# P-Roar hcache extracted integer constants (arch={arch}, headers={hdr_count})\n")
        f.write(f"# Buckets: {len(by_c0)} | Total unique constants: {len(all_defs)}\n")
        for c0 in sorted(by_c0.keys()):
            f.write(f"\n# [bucket:{c0}]\n")
            for k, v in sorted(by_c0[c0]):
                f.write(f"{k}={v}\n")


def cmd_scan(args: argparse.Namespace) -> int:
    t0 = time.monotonic()
    sources = collect_source_files(args.target)
    n_files = len(sources)

    if not args.force and n_files < args.min_files:
        print(
            f"[hcache] skip: batch has {n_files} file(s) (< min_files={args.min_files}); direct compile is faster"
        )
        return 0

    inc_dirs = [os.path.abspath(d) for d in (args.inc or []) if os.path.isdir(d)]
    cache_dir = os.path.abspath(args.cache_dir)
    hdr_dir = os.path.join(cache_dir, "hdr")
    manifest_path = os.path.join(cache_dir, "manifest.json")
    defs_path = os.path.join(cache_dir, "hcache_defs.def")
    os.makedirs(hdr_dir, exist_ok=True)

    refs: Counter[str] = Counter()
    seen_headers: set[str] = set()
    hdr_sizes: dict[str, int] = {}

    # Walk #include edges from compile batch (depth-1 direct + depth-2 header->header)
    work_queue: list[tuple[str, str | None, int]] = [(s, os.path.dirname(s), 0) for s in sources]
    # Seed foundational kernel headers so core constants/enums/errnos/__NR_* are always indexed
    for seed_rel in (
        "generated/autoconf.h",
        "asm-generic/unistd.h",
        "asm-generic/errno-base.h",
        "asm-generic/errno.h",
        "asm/page.h",
        "asm/memory.h",
        "linux/gfp_types.h",
        "linux/kern_levels.h",
        "linux/module.h",
        "linux/bpf.h",
        "linux/capability.h",
        "linux/limits.h",
        "linux/uidgid.h",
        "linux/mm_types.h",
        "linux/mm.h",
        "linux/slab.h",
        "linux/xarray.h",
        "linux/radix-tree.h",
        "linux/idr.h",
        "linux/scatterlist.h",
        "linux/err.h",
        "linux/uaccess.h",
        "linux/sched.h",
        "linux/time.h",
        "linux/signal.h",
        "asm/pgtable-prot.h",
        "asm/pgtable.h",
        "uapi/linux/eventpoll.h",
        "uapi/linux/fcntl.h",
        "uapi/linux/mman.h",
        "uapi/linux/audit.h",
        "uapi/linux/bpf.h",
        "uapi/linux/capability.h",
        "uapi/asm-generic/signal.h",
    ):
        rseed = resolve_include(seed_rel, inc_dirs, None)
        if rseed:
            refs[rseed] += 10
            if rseed not in seen_headers:
                seen_headers.add(rseed)
                try:
                    hdr_sizes[rseed] = os.path.getsize(rseed)
                except OSError:
                    hdr_sizes[rseed] = 0
            work_queue.append((rseed, os.path.dirname(rseed), 0))
    visited_src: set[str] = set()

    while work_queue:
        fpath, sdir, depth = work_queue.pop()
        if fpath in visited_src:
            continue
        visited_src.add(fpath)
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                data = f.read(131072)  # fast head scan (first 128 KiB)
        except OSError:
            continue

        for m in INCLUDE_RE.finditer(data):
            inc_name = m.group(2)
            resolved = resolve_include(inc_name, inc_dirs, sdir)
            if not resolved:
                continue
            refs[resolved] += 1
            if resolved not in seen_headers:
                seen_headers.add(resolved)
                try:
                    hdr_sizes[resolved] = os.path.getsize(resolved)
                except OSError:
                    hdr_sizes[resolved] = 0
            if depth < args.max_depth:
                work_queue.append((resolved, os.path.dirname(resolved), depth + 1))

    # Select only fat OR heavily-reused headers
    candidates = [
        h for h in sorted(seen_headers)
        if hdr_sizes.get(h, 0) >= args.min_bytes or refs.get(h, 0) >= args.min_refs
    ]

    manifest = load_manifest(manifest_path)
    old_entries = manifest.get("entries", {})
    new_entries: dict[str, dict] = {}
    all_defs: dict[str, int] = {}
    _cfg_root = os.environ.get("KERNEL_SRC", "")
    if not _cfg_root:
        for _d in inc_dirs:
            _cur = _d
            for _ in range(4):
                if os.path.isdir(os.path.join(_cur, "arch", "arm64", "configs")):
                    _cfg_root = _cur
                    break
                _nxt = os.path.dirname(_cur)
                if _nxt == _cur:
                    break
                _cur = _nxt
            if _cfg_root:
                break
    _cfg_defs, _cfg_used = load_defconfig_defs(_cfg_root) if _cfg_root else ({}, [])
    if _cfg_defs:
        all_defs.update(_cfg_defs)
        print(f"[hcache] defconfig: {','.join(_cfg_used)} (+{len(_cfg_defs)} CONFIG_ defs)")
    _tools_dir = os.path.dirname(os.path.abspath(__file__))
    for _def_name in ("kernel.def", "linux_macros.def"):
        _dp = os.path.join(_tools_dir, _def_name)
        if not os.path.isfile(_dp):
            continue
        _added = 0
        with open(_dp, "r", encoding="utf-8", errors="replace") as _df:
            for _raw in _df:
                _ln = _raw.strip()
                if not _ln or _ln.startswith(("#", "===", "#####")) or "=" not in _ln:
                    continue
                _k, _v = _ln.split("=", 1)
                _k = _k.strip()
                try:
                    _iv = int(_v.strip(), 0)
                except ValueError:
                    continue
                if _k not in all_defs:
                    all_defs[_k] = _iv
                    _added += 1
        print(f"[hcache] {_def_name}: +{_added} verified fallback defs")
    all_exprs: dict[str, str] = {}

    hits = 0
    rebuilt = 0
    raw_total = 0
    stripped_total = 0
    guarded = 0

    for hpath in candidates:
        try:
            st = os.stat(hpath)
        except OSError:
            continue
        size = st.st_size
        mtime_ns = st.st_mtime_ns
        key = compute_key(hpath, size, mtime_ns, args.arch, args.flags)
        cache_file = os.path.join(hdr_dir, f"{key}.h")
        defs_json = os.path.join(hdr_dir, f"{key}.defs.json")
        exprs_json = os.path.join(hdr_dir, f"{key}.exprs.json")

        prev = old_entries.get(hpath)
        if (
            not args.force
            and prev
            and prev.get("key") == key
            and os.path.isfile(cache_file)
            and os.path.isfile(defs_json)
        ):
            hits += 1
            entry = dict(prev)
            entry["refs"] = refs[hpath]
            new_entries[hpath] = entry
            raw_total += entry.get("raw_bytes", size)
            stripped_total += entry.get("stripped_bytes", size)
            if entry.get("has_guard"):
                guarded += 1
            try:
                with open(defs_json, "r", encoding="utf-8") as df:
                    for k, v in json.load(df).items():
                        all_defs[k] = v
            except Exception:
                pass
            if os.path.isfile(exprs_json):
                try:
                    with open(exprs_json, "r", encoding="utf-8") as ef:
                        for k, v in json.load(ef).items():
                            all_exprs[k] = v
                except Exception:
                    pass
            else:
                # Backfill exprs once from already-stripped cached header
                try:
                    with open(cache_file, "r", encoding="utf-8", errors="ignore") as cf:
                        _stripped = cf.read()
                    _bdefs, _bexprs = extract_int_defines_and_enums(_stripped, all_defs)
                    all_defs.update(_bdefs)
                    all_exprs.update(_bexprs)
                    with open(exprs_json, "w", encoding="utf-8") as ef:
                        json.dump(_bexprs, ef, separators=(",", ":"))
                except Exception:
                    pass
            continue

        # Cache miss: read, strip comments, detect guard, extract int #defines
        try:
            with open(hpath, "r", encoding="utf-8", errors="ignore") as f:
                raw_text = f.read()
        except OSError:
            continue

        stripped = strip_c_comments(raw_text)
        has_guard, guard_name = detect_guard(stripped)
        defs, rexprs = extract_int_defines_and_enums(stripped, all_defs)
        all_exprs.update(rexprs)
        sbytes = len(stripped.encode("utf-8"))

        with open(cache_file, "w", encoding="utf-8") as cf:
            cf.write(stripped)
        with open(defs_json, "w", encoding="utf-8") as df:
            json.dump(defs, df, separators=(",", ":"))
        with open(exprs_json, "w", encoding="utf-8") as ef:
            json.dump(rexprs, ef, separators=(",", ":"))

        rebuilt += 1
        raw_total += size
        stripped_total += sbytes
        if has_guard:
            guarded += 1
        all_defs.update(defs)

        new_entries[hpath] = {
            "key": key,
            "size": size,
            "mtime_ns": mtime_ns,
            "refs": refs[hpath],
            "raw_bytes": size,
            "stripped_bytes": sbytes,
            "defines_count": len(defs),
            "has_guard": has_guard,
            "guard_name": guard_name,
            "cache_file": cache_file,
        }

    manifest["version"] = 1
    manifest["arch"] = args.arch
    manifest["flags"] = args.flags
    manifest["updated_at"] = int(time.time())
    manifest["entries"] = new_entries

    with open(manifest_path, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)

    chain_added = resolve_expr_chains(all_defs, all_exprs, passes=8)
    write_defs_bucketed(all_defs, defs_path, args.arch, len(new_entries))
    idx_path = os.path.join(cache_dir, "hcache_idx.bin")
    idx_n, idx_bytes = write_hcache_idx_bin(all_defs, idx_path)

    dt_ms = int((time.monotonic() - t0) * 1000)
    saved_pct = 0.0
    if raw_total > 0:
        saved_pct = max(0.0, (1.0 - (stripped_total / raw_total)) * 100.0)

    print(
        f"[hcache] batch={n_files} files | seen={len(seen_headers)} hdrs | cached={len(new_entries)} "
        f"(hits={hits}, rebuilt={rebuilt}, guarded={guarded}) | "
        f"bytes={raw_total}->{stripped_total} (-{saved_pct:.1f}%) | "
        f"defs={len(all_defs)} (+{chain_added} exprs) | {dt_ms}ms"
    )
    print(f"[hcache] manifest: {manifest_path}")
    print(f"[hcache] defs:     {defs_path}")
    print(f"[hcache] idx:      {idx_path} ({idx_n} entries, {idx_bytes}B)")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    cache_dir = os.path.abspath(args.cache_dir)
    manifest_path = os.path.join(cache_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        print(f"[hcache] empty (no manifest at {manifest_path})")
        return 0
    manifest = load_manifest(manifest_path)
    entries = manifest.get("entries", {})
    raw_total = sum(e.get("raw_bytes", 0) for e in entries.values())
    strip_total = sum(e.get("stripped_bytes", 0) for e in entries.values())
    guarded = sum(1 for e in entries.values() if e.get("has_guard"))
    defs_total = sum(e.get("defines_count", 0) for e in entries.values())
    print(
        f"[hcache] arch={manifest.get('arch', '?')} | headers={len(entries)} (guarded={guarded}) | "
        f"raw={raw_total}B | stripped={strip_total}B | raw_defs_sum={defs_total}"
    )
    return 0


def cmd_clear(args: argparse.Namespace) -> int:
    cache_dir = os.path.abspath(args.cache_dir)
    if os.path.isdir(cache_dir):
        shutil.rmtree(cache_dir)
        print(f"[hcache] cleared {cache_dir}")
    else:
        print(f"[hcache] nothing to clear at {cache_dir}")
    return 0




def _load_cached_header_map(cache_dir: str) -> tuple[dict, dict[str, str]]:
    manifest_path = os.path.join(cache_dir, "manifest.json")
    manifest = load_manifest(manifest_path)
    entries = manifest.get("entries", {})
    return entries, {}


def cmd_serve(args: argparse.Namespace) -> int:
    """Serve a source file with cached fat headers resolved (bounded to max_bytes)."""
    cache_dir = os.path.abspath(args.cache_dir)
    entries, _ = _load_cached_header_map(cache_dir)
    inc_dirs = [os.path.abspath(d) for d in (args.inc or []) if os.path.isdir(d)]

    src_path = os.path.abspath(args.source)
    sdir = os.path.dirname(src_path)
    with open(src_path, "r", encoding="utf-8", errors="ignore") as f:
        src_text = f.read()

    budget = max(0, args.max_bytes - len(src_text.encode("utf-8")))
    seen_guards: set[str] = set()
    hits = 0
    guard_skips = 0
    misses = 0
    skipped_budget = 0
    injected_chunks: list[str] = []

    for m in INCLUDE_RE.finditer(src_text):
        resolved = resolve_include(m.group(2), inc_dirs, sdir)
        if not resolved:
            continue
        ent = entries.get(resolved)
        if not ent:
            misses += 1
            continue
        gname = ent.get("guard_name", "")
        if ent.get("has_guard") and gname and gname != "__pragma_once__":
            if gname in seen_guards:
                guard_skips += 1
                continue
            seen_guards.add(gname)
        elif ent.get("has_guard") and resolved in seen_guards:
            guard_skips += 1
            continue
        else:
            seen_guards.add(resolved)

        cfile = ent.get("cache_file", "")
        if not cfile or not os.path.isfile(cfile):
            misses += 1
            continue
        sbytes = ent.get("stripped_bytes", 0)
        if sbytes > budget:
            skipped_budget += 1
            continue
        with open(cfile, "r", encoding="utf-8", errors="ignore") as cf:
            injected_chunks.append(cf.read())
        budget -= sbytes
        hits += 1

    out_text = "".join(injected_chunks) + src_text
    if args.out:
        with open(args.out, "w", encoding="utf-8") as of:
            of.write(out_text)
    else:
        sys.stdout.write(out_text)

    if args.stats:
        print(
            f"[hcache:serve] hits={hits} guard_skips={guard_skips} misses={misses} "
            f"budget_skips={skipped_budget} out_bytes={len(out_text.encode('utf-8'))}",
            file=sys.stderr,
        )
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    """Measure real speedup: serving cached stripped headers vs. raw read + comment strip."""
    cache_dir = os.path.abspath(args.cache_dir)
    entries, _ = _load_cached_header_map(cache_dir)
    if not entries:
        print("[hcache:bench] cache is empty; run scan first")
        return 1

    inc_dirs = [os.path.abspath(d) for d in (args.inc or []) if os.path.isdir(d)]
    sources = collect_source_files(args.target)

    # Resolve all (source -> cached header) references once
    plan: list[tuple[str, str, bool, str]] = []  # (hpath, cfile, has_guard, gkey)
    for sp in sources:
        sdir = os.path.dirname(sp)
        try:
            with open(sp, "r", encoding="utf-8", errors="ignore") as f:
                data = f.read(131072)
        except OSError:
            continue
        seen_tu: set[str] = set()
        for m in INCLUDE_RE.finditer(data):
            resolved = resolve_include(m.group(2), inc_dirs, sdir)
            if not resolved or resolved not in entries:
                continue
            ent = entries[resolved]
            cfile = ent.get("cache_file", "")
            if not cfile or not os.path.isfile(cfile):
                continue
            has_g = bool(ent.get("has_guard"))
            gkey = ent.get("guard_name") or resolved
            if gkey == "__pragma_once__":
                gkey = resolved
            if has_g and gkey in seen_tu:
                plan.append((resolved, cfile, True, "SKIP"))
            else:
                if has_g:
                    seen_tu.add(gkey)
                plan.append((resolved, cfile, has_g, "HIT"))

    if not plan:
        print("[hcache:bench] no matching cached header references found in batch")
        return 0

    # Baseline: raw read + comment strip every time
    t0 = time.monotonic()
    raw_bytes = 0
    for hpath, _, _, kind in plan:
        try:
            with open(hpath, "r", encoding="utf-8", errors="ignore") as f:
                raw = f.read()
        except OSError:
            continue
        raw_bytes += len(raw.encode("utf-8"))
        _ = strip_c_comments(raw)
    raw_ms = (time.monotonic() - t0) * 1000.0

    # Cached serve (warm cache read + guard skip)
    t1 = time.monotonic()
    cache_bytes = 0
    hits = 0
    guard_skips = 0
    ram_cache: dict[str, str] = {}
    for _, cfile, _, kind in plan:
        if kind == "SKIP":
            guard_skips += 1
            continue
        txt = ram_cache.get(cfile)
        if txt is None:
            with open(cfile, "r", encoding="utf-8", errors="ignore") as cf:
                txt = cf.read()
            ram_cache[cfile] = txt
        cache_bytes += len(txt.encode("utf-8"))
        hits += 1
    cache_ms = (time.monotonic() - t1) * 1000.0

    speedup = raw_ms / cache_ms if cache_ms > 0.001 else 999.0
    saved_pct = (1.0 - (cache_bytes / raw_bytes)) * 100.0 if raw_bytes > 0 else 0.0
    print(
        f"[hcache:bench] refs={len(plan)} (hits={hits}, guard_skips={guard_skips}) | "
        f"raw={raw_bytes}B in {raw_ms:.1f}ms | cached={cache_bytes}B in {cache_ms:.1f}ms | "
        f"saved={saved_pct:.1f}% bytes | speedup={speedup:.1f}x"
    )
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="P-Roar fat-header cache scanner")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("scan", help="Scan compile batch and pre-cache fat/reused headers")
    ps.add_argument("target", help="Source filelist, directory, or single source file")
    ps.add_argument("--inc", action="append", default=[], help="Include root directory (repeatable)")
    ps.add_argument("--cache-dir", default=os.path.expanduser("~/proar_hcache"))
    ps.add_argument("--arch", default=os.environ.get("ARCH", "arm64"))
    ps.add_argument("--flags", default="")
    ps.add_argument("--min-files", type=int, default=15, help="Auto-trigger threshold (batch size)")
    ps.add_argument("--min-bytes", type=int, default=16384, help="Fat header threshold in bytes")
    ps.add_argument("--min-refs", type=int, default=2, help="Reuse threshold (include count)")
    ps.add_argument("--max-depth", type=int, default=3, help="Include walk depth")
    ps.add_argument("--force", action="store_true", help="Ignore min-files threshold and warm cache")
    ps.set_defaults(func=cmd_scan)

    pt = sub.add_parser("stats", help="Show cache stats")
    pt.add_argument("--cache-dir", default=os.path.expanduser("~/proar_hcache"))
    pt.set_defaults(func=cmd_stats)

    pc = sub.add_parser("clear", help="Delete cache directory")
    pc.add_argument("--cache-dir", default=os.path.expanduser("~/proar_hcache"))
    pc.set_defaults(func=cmd_clear)

    pv = sub.add_parser("serve", help="Emit source with cached headers resolved (budget-capped)")
    pv.add_argument("source", help="Input C/C++ source file")
    pv.add_argument("--inc", action="append", default=[], help="Include root directory (repeatable)")
    pv.add_argument("--cache-dir", default=os.path.expanduser("~/proar_hcache"))
    pv.add_argument("--out", default="", help="Output file path (stdout if omitted)")
    pv.add_argument("--max-bytes", type=int, default=90000, help="Output byte cap (fits 96 KiB pp buffer)")
    pv.add_argument("--stats", action="store_true", help="Print serve stats to stderr")
    pv.set_defaults(func=cmd_serve)

    pb = sub.add_parser("bench", help="Benchmark cached serve vs. raw read + comment strip")
    pb.add_argument("target", help="Source filelist, directory, or single source file")
    pb.add_argument("--inc", action="append", default=[], help="Include root directory (repeatable)")
    pb.add_argument("--cache-dir", default=os.path.expanduser("~/proar_hcache"))
    pb.set_defaults(func=cmd_bench)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
