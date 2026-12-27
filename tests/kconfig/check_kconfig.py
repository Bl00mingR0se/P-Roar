#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""proar_pkparse + proar_pkconfig against the kernel's own scripts/kconfig.

usage: check_kconfig.py KERNELTREE PKPARSE PKCONFIG [--random N] [--seed S]
Run with the environment make gives Kconfig (srctree, SRCARCH, CC, LD, ...).
PROAR_EMU (optional) runs ARM64 binaries. The reference "conf" is built from
the tree's scripts/kconfig with gcc, flex and bison. The .config files must be
equal byte for byte; the header, auto.conf and rustc_cfg line for line in any
order.
"""
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

TREE = os.path.abspath(sys.argv[1])
PARSE = os.path.abspath(sys.argv[2])
EVAL = os.path.abspath(sys.argv[3])
EMU = shlex.split(os.environ.get("PROAR_EMU", ""))
RANDOM = int(sys.argv[sys.argv.index("--random") + 1]) if "--random" in sys.argv else 20
SEED = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 1
WORK = tempfile.mkdtemp(prefix="kc-")
BASE = os.path.join(TREE, "arch/arm64/configs/gki_defconfig")
bad = 0
total = 0


def run(cmd, env=None, cwd=TREE, timeout=900):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).decode(errors="replace")


def check(name, ok, why=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
    print(f"{name}: {'ok' if ok else 'FAIL ' + why[-1500:]}", flush=True)


def build_oracle():
    src = os.path.join(TREE, "scripts/kconfig")
    out = os.path.join(WORK, "conf")
    for cmd in (["bison", "-t", "-o", "parser.tab.c", "--defines=parser.tab.h", f"{src}/parser.y"],
                ["flex", "-o", "lexer.lex.c", "-L", f"{src}/lexer.l"]):
        r = run(cmd, cwd=WORK)
        if r[0]:
            sys.exit("oracle: " + r[1])
    r = run(["gcc", "-O1", "-w", "-I", src, "-I", ".", "-I", f"{TREE}/scripts/include", "-o", out,
             *[f"{src}/{n}.c" for n in ("conf", "confdata", "expr", "menu", "preprocess", "symbol", "util")],
             "lexer.lex.c", "parser.tab.c"], cwd=WORK)
    if r[0]:
        sys.exit("oracle: " + r[1])
    return out


def lines_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return sorted(x for x in f.read().split("\n") if x.startswith(("#define", "CONFIG_", "--cfg")))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def compare(name, conf, manifests, defconfig, lists):
    ref = os.path.join(WORK, "ref.config")
    our = os.path.join(WORK, "our.config")
    for p in (ref, our):
        if os.path.exists(p):
            os.remove(p)
    r = run([conf, f"--defconfig={defconfig}", "Kconfig"], env=dict(os.environ, KCONFIG_CONFIG=ref))
    if r[0] or not os.path.exists(ref):
        return check(name, False, "the reference failed: " + r[1])
    extra = []
    if lists:
        extra = ["--autoconf", f"{WORK}/autoconf.h", "--auto-conf", f"{WORK}/auto.conf", "--rustc-cfg", f"{WORK}/rustc_cfg"]
    r = run([*EMU, EVAL, manifests, "--defconfig", defconfig, "-o", our, *extra])
    if r[0] or not os.path.exists(our):
        return check(name, False, "proar_pkconfig: " + r[1])
    a, b = read(ref), read(our)
    why = ""
    if a != b:
        x, y = a.split(b"\n"), b.split(b"\n")
        only_ref = [v for v in x if v not in set(y)][:6]
        only_our = [v for v in y if v not in set(x)][:6]
        why = f"sizes {len(a)}/{len(b)} only reference {only_ref} only ours {only_our}"
    check(name, a == b, why)
    if lists:
        # the lists come from a second step of the reference, which writes inside the tree
        r = run([conf, "--syncconfig", "Kconfig"], env=dict(os.environ, KCONFIG_CONFIG=ref))
        if r[0]:
            return check(name + " lists", False, r[1])
        for theirs, ours in (("include/generated/autoconf.h", "autoconf.h"), ("include/config/auto.conf", "auto.conf"),
                             ("include/generated/rustc_cfg", "rustc_cfg")):
            p, q = lines_of(os.path.join(TREE, theirs)), lines_of(os.path.join(WORK, ours))
            diff = sorted(set(p) ^ set(q))[:6]
            check(f"{name} {ours} ({len(p)} lines)", p == q and len(p) > 100, f"differ: {diff}")


def mutate(rng, base, known):
    """gki_defconfig with lines dropped and other settings added"""
    out = [x for x in base if rng.random() > rng.choice((0.0, 0.05, 0.3))]
    for _ in range(rng.choice((10, 60, 300))):
        name, value = rng.choice(known)
        if value.startswith('"'):
            new = rng.choice(('""', '"a b"', '"q\\"x\\\\y"', value))
        elif re.fullmatch(r"-?\d+", value):
            new = rng.choice(("0", "1", "-1", "7", "4096", "99999999", "abc", value))
        elif value.startswith("0x"):
            new = rng.choice(("0x0", "0x1000", "ffff", "0xffffffffffff", "zz", value))
        else:
            new = rng.choice(("y", "n", "m"))
        if new == "n" and rng.random() < 0.5:
            out.append(f"# CONFIG_{name} is not set")
        else:
            out.append(f"CONFIG_{name}={new}")
    if rng.random() < 0.15:
        out.append("# CONFIG_MODULES is not set")
    rng.shuffle(out)
    return out


conf = build_oracle()
manifests = os.path.join(WORK, "kmf")
r = run([*EMU, PARSE, TREE, manifests])
if r[0]:
    sys.exit("proar_pkparse: " + r[1])
print(r[1].strip())
compare("gki_defconfig", conf, manifests, BASE, True)

with open(os.path.join(WORK, "ref.config"), encoding="utf-8") as f:
    text = f.read()
known = [(m.group(1), m.group(2)) for m in re.finditer(r"^CONFIG_(\w+)=(.*)$", text, re.M)]
known += [(m.group(1), "n") for m in re.finditer(r"^# CONFIG_(\w+) is not set$", text, re.M)]
with open(BASE, encoding="utf-8") as f:
    base = [x for x in f.read().split("\n") if x]
rng = random.Random(SEED)
for i in range(RANDOM):
    path = os.path.join(WORK, f"mutant{i}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(mutate(rng, base, known)) + "\n")
    compare(f"mutant {i} (seed {SEED})", conf, manifests, path, i % 10 == 0)
    if bad > 3:
        break
shutil.rmtree(WORK, ignore_errors=True)
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
