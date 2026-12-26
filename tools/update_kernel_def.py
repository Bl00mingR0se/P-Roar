#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Target-aware Kconfig updater & public-repo scrubber for P-Roar.

- tools/aosp.repo holds all target metadata (name, source_uri, branch, source_sha256, cfg_dir).
- tools/kernel.def holds strictly clean [TARGET: ...] / === [config] === sections and CONFIG_* defs.
"""
import argparse, hashlib, os, shutil, sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_FILE = os.path.join(TOOLS_DIR, "aosp.repo")
KDEF_FILE = os.path.join(TOOLS_DIR, "kernel.def")
DEFAULT_CFGS = ("gki_defconfig", "microdroid_defconfig", "hardening.config", "defconfig")

BLANK_REPO = """# P-Roar target repository registry (blank OS-agnostic template)
# Format per target block:
#   #name: <TargetName>
#   #source_url: <https://...>   (or #source_uri: <file://path>)
#   # branch: <branch>
#   # source_sha256: <hash>
#   # cfg_dir: <relative_cfg_dir>
"""

BLANK_KDEF = """# P-Roar kernel.def — OS-agnostic target Kconfig store (blank template)
# Run `python3 tools/update_kernel_def.py --reset` before pushing public changes.
"""

def read_repos(path):
    entries = []
    if not os.path.isfile(path):
        return entries
    cur = {}
    for raw in open(path, encoding="utf-8", errors="replace"):
        ln = raw.strip()
        if not ln:
            continue
        low = ln.lower()
        if low.startswith("#name:"):
            if cur.get("name") and cur.get("source_uri"):
                entries.append(cur)
            cur = {"name": ln.split(":", 1)[1].strip(), "branch": "main", "cfg_dir": "arch/arm64/configs", "source_sha256": ""}
        elif low.startswith(("#source_uri:", "# source_uri:", "#source_url:", "# source_url:")):
            if cur:
                cur["source_uri"] = ln.split(":", 1)[1].strip()
        elif low.startswith("# branch:") or low.startswith("#branch:"):
            if cur:
                cur["branch"] = ln.split(":", 1)[1].strip()
        elif low.startswith("# source_sha256:") or low.startswith("#source_sha256:"):
            if cur:
                cur["source_sha256"] = ln.split(":", 1)[1].strip()
        elif low.startswith("# cfg_dir:") or low.startswith("#cfg_dir:"):
            if cur:
                cur["cfg_dir"] = ln.split(":", 1)[1].strip()
    if cur.get("name") and cur.get("source_uri"):
        entries.append(cur)
    return entries

def write_repos(path, entries):
    blocks = [BLANK_REPO.rstrip("\n")]
    for e in entries:
        blocks.append("\n".join([
            "",
            f"#name: {e['name']}",
            f"#source_url: {e['source_uri']}" if e['source_uri'].startswith(("http://", "https://")) else f"#source_uri: {e['source_uri']}",
            f"# branch: {e.get('branch', 'main')}",
            f"# source_sha256: {e.get('source_sha256', '')}",
            f"# cfg_dir: {e.get('cfg_dir', 'arch/arm64/configs')}",
        ]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks) + "\n")

def resolve_local_cfg_dir(uri, src_override, cfg_rel):
    if src_override:
        cand = os.path.join(src_override, cfg_rel)
        if os.path.isdir(cand):
            return cand
    if uri.startswith("file://"):
        cand = os.path.join(uri[7:], cfg_rel)
        if os.path.isdir(cand):
            return cand
    if os.path.isdir(uri):
        cand = os.path.join(uri, cfg_rel)
        return cand if os.path.isdir(cand) else uri
    return None

def sha256_configs(cfg_dir, names):
    h = hashlib.sha256()
    found = []
    for n in names:
        p = os.path.join(cfg_dir, n)
        if os.path.isfile(p):
            found.append(n)
            h.update(n.encode("utf-8") + b"\0")
            with open(p, "rb") as f:
                h.update(f.read())
            h.update(b"\0")
    return h.hexdigest(), found

def build_target_block(name, cfg_dir, names):
    seen = set()
    lines = [f"##### [TARGET: {name.upper()}] #####"]
    for cfg in names:
        p = os.path.join(cfg_dir, cfg)
        if not os.path.isfile(p):
            continue
        sec = []
        for raw in open(p, encoding="utf-8", errors="replace"):
            ln = raw.strip()
            if ln.startswith("# CONFIG_") and ln.endswith(" is not set"):
                k = ln[2:-len(" is not set")].strip()
                if k and k not in seen:
                    seen.add(k)
                    sec.append(f"{k}=0")
            elif ln.startswith("CONFIG_") and "=" in ln:
                k, v = [x.strip() for x in ln.split("=", 1)]
                if k in seen:
                    continue
                if v in ("y", "m"):
                    seen.add(k)
                    sec.append(f"{k}=1")
                elif not v.startswith('"'):
                    try:
                        seen.add(k)
                        sec.append(f"{k}={int(v, 0)}")
                    except ValueError:
                        pass
        if sec:
            lines.append(f"\n=== [{cfg}] ({len(sec)} defs) ===")
            lines.extend(sec)
    lines.append(f"##### [/TARGET: {name.upper()}] #####")
    return "\n".join(lines), len(seen)

def replace_target_block(kdef_path, name, block):
    start_m = f"##### [TARGET: {name.upper()}] #####"
    end_m = f"##### [/TARGET: {name.upper()}] #####"
    existing = open(kdef_path, encoding="utf-8").read() if os.path.isfile(kdef_path) else BLANK_KDEF
    if start_m in existing and end_m in existing:
        pre, rest = existing.split(start_m, 1)
        _, post = rest.split(end_m, 1)
        out = pre.rstrip() + "\n\n" + block + "\n" + post.lstrip()
    else:
        out = existing.rstrip() + "\n\n" + block + "\n"
    with open(kdef_path, "w", encoding="utf-8") as f:
        f.write(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-file", default=REPO_FILE)
    ap.add_argument("--kdef-file", default=KDEF_FILE)
    ap.add_argument("--cache-dir", default=os.environ.get("HCACHE_DIR", os.path.expanduser("~/proar_hcache")))
    ap.add_argument("--target", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--cfg-dir", default="arch/arm64/configs")
    ap.add_argument("--src-root", default="")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if args.reset:
        with open(args.repo_file, "w", encoding="utf-8") as f:
            f.write(BLANK_REPO)
        with open(args.kdef_file, "w", encoding="utf-8") as f:
            f.write(BLANK_KDEF)
        cache_msg = "cache already empty"
        if args.cache_dir and os.path.isdir(args.cache_dir):
            removed = 0
            for entry in os.listdir(args.cache_dir):
                ep = os.path.join(args.cache_dir, entry)
                if os.path.isdir(ep) and not os.path.islink(ep):
                    shutil.rmtree(ep)
                else:
                    os.unlink(ep)
                removed += 1
            cache_msg = f"cleared {removed} item(s) from {args.cache_dir}"
        print(f"[kernel.def] reset aosp.repo and kernel.def to blank OS-agnostic templates ({cache_msg})")
        return 0

    entries = read_repos(args.repo_file)
    if args.target and args.source:
        found_idx = next((i for i, e in enumerate(entries) if e["name"].lower() == args.target.lower()), None)
        rec = {
            "name": args.target,
            "source_uri": args.source,
            "branch": args.branch,
            "cfg_dir": args.cfg_dir,
            "source_sha256": entries[found_idx]["source_sha256"] if found_idx is not None else "",
        }
        if found_idx is not None:
            entries[found_idx] = rec
        else:
            entries.append(rec)
        write_repos(args.repo_file, entries)
        print(f"[aosp.repo] saved metadata for '{args.target}' -> {args.source}")

    if not entries:
        print("[kernel.def] aosp.repo is empty (OS-agnostic blank mode)")
        return 0

    dirty_repo = False
    for e in entries:
        if args.target and e["name"].lower() != args.target.lower():
            continue
        cdir = resolve_local_cfg_dir(e["source_uri"], args.src_root, e["cfg_dir"])
        if not cdir:
            print(f"[kernel.def] target '{e['name']}': no local cfg dir for {e['source_uri']} (pass --src-root)")
            continue
        digest, found = sha256_configs(cdir, DEFAULT_CFGS)
        if not found:
            print(f"[kernel.def] target '{e['name']}': no matching defconfigs in {cdir}")
            continue
        if e.get("source_sha256") == digest and os.path.isfile(args.kdef_file):
            if f"##### [TARGET: {e['name'].upper()}] #####" in open(args.kdef_file, encoding="utf-8").read():
                print(f"[kernel.def] target '{e['name']}' up to date (sha256={digest[:12]})")
                continue
        block, cnt = build_target_block(e["name"], cdir, found)
        replace_target_block(args.kdef_file, e["name"], block)
        e["source_sha256"] = digest
        dirty_repo = True
        print(f"[kernel.def] target '{e['name']}' updated: {cnt} unique defs ({','.join(found)}, sha256={digest[:12]})")

    if dirty_repo:
        write_repos(args.repo_file, entries)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
