#!/usr/bin/env python3
"""Target-aware Kconfig updater & public-repo scrubber for P-Roar."""
import argparse, hashlib, os, sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_FILE = os.path.join(TOOLS_DIR, "aosp.repo")
KDEF_FILE = os.path.join(TOOLS_DIR, "kernel.def")
DEFAULT_CFGS = ("gki_defconfig", "microdroid_defconfig", "hardening.config", "defconfig")

BLANK_REPO = """# P-Roar target repository registry (blank OS-agnostic template)
# Format: name|source_uri_or_local_path|branch|cfg_dir
# Examples:
#   grapheneos|https://github.com/GrapheneOS/kernel_common-6.18.git|17-qpr2|arch/arm64/configs
#   local|file:///path/to/kernel/src|main|arch/arm64/configs
"""

BLANK_KDEF = """# P-Roar kernel.def — OS-agnostic target Kconfig store (blank template)
# Populated locally by tools/update_kernel_def.py from tools/aosp.repo.
# Run `python3 tools/update_kernel_def.py --reset` before pushing public changes.
"""

def read_repos(path):
    entries = []
    if not os.path.isfile(path):
        return entries
    for raw in open(path, encoding="utf-8", errors="replace"):
        ln = raw.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = [p.strip() for p in ln.split("|")]
        if len(parts) >= 2:
            name = parts[0]
            uri = parts[1]
            branch = parts[2] if len(parts) > 2 else "main"
            cfg_dir = parts[3] if len(parts) > 3 else "arch/arm64/configs"
            entries.append((name, uri, branch, cfg_dir))
    return entries

def write_repo_entry(path, name, uri, branch, cfg_dir):
    entries = [e for e in read_repos(path) if e[0] != name]
    entries.append((name, uri, branch, cfg_dir))
    lines = [BLANK_REPO.rstrip("\n")]
    for n, u, b, c in entries:
        lines.append(f"{n}|{u}|{b}|{c}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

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

def current_target_sha(kdef_path, target_name):
    if not os.path.isfile(kdef_path):
        return None
    marker = f"[TARGET: {target_name.upper()}]"
    in_tgt = False
    for raw in open(kdef_path, encoding="utf-8", errors="replace"):
        ln = raw.strip()
        if ln.startswith("# ##### [TARGET:"):
            in_tgt = (marker in ln)
            continue
        if in_tgt and ln.startswith("# source_sha256:"):
            return ln.split(":", 1)[1].strip()
    return None

def build_target_block(name, uri, branch, cfg_dir, digest, names):
    seen = set()
    lines = [
        f"# ##### [TARGET: {name.upper()}] #####",
        f"# source_uri: {uri}",
        f"# branch: {branch}",
        f"# source_sha256: {digest}",
    ]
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
            lines.append(f"\n# === [{cfg}] ({len(sec)} defs) ===")
            lines.extend(sec)
    lines.append(f"# ##### [/TARGET: {name.upper()}] #####")
    return "\n".join(lines), len(seen)

def replace_target_block(kdef_path, name, block):
    start_m = f"# ##### [TARGET: {name.upper()}] #####"
    end_m = f"# ##### [/TARGET: {name.upper()}] #####"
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
        print("[kernel.def] reset aosp.repo and kernel.def to blank OS-agnostic templates")
        return 0

    if args.target and args.source:
        write_repo_entry(args.repo_file, args.target, args.source, args.branch, args.cfg_dir)
        print(f"[aosp.repo] registered target '{args.target}' -> {args.source}")

    entries = read_repos(args.repo_file)
    if not entries:
        print("[kernel.def] aosp.repo is empty (OS-agnostic blank mode)")
        return 0

    if args.target:
        entries = [e for e in entries if e[0] == args.target]
        if not entries:
            print(f"[kernel.def] target '{args.target}' not found in {args.repo_file}", file=sys.stderr)
            return 1

    for name, uri, branch, cfg_rel in entries:
        cdir = resolve_local_cfg_dir(uri, args.src_root, cfg_rel)
        if not cdir:
            print(f"[kernel.def] target '{name}': no local cfg dir found for {uri} (pass --src-root)")
            continue
        digest, found = sha256_configs(cdir, DEFAULT_CFGS)
        if not found:
            print(f"[kernel.def] target '{name}': no matching defconfigs in {cdir}")
            continue
        prev = current_target_sha(args.kdef_file, name)
        if prev == digest:
            print(f"[kernel.def] target '{name}' up to date (sha256={digest[:12]})")
            continue
        block, cnt = build_target_block(name, uri, branch, cdir, digest, found)
        replace_target_block(args.kdef_file, name, block)
        print(f"[kernel.def] target '{name}' updated: {cnt} unique defs ({','.join(found)}, sha256={digest[:12]})")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
