#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""P Manifest Manager: the repository's blueprints built with proar_ninja, then
rebuild triggers and every refusal.
usage: pmanifest_test.py
PROAR_BUILD holds proar_pmanifest, proar_ninja, proar_cc1, proar_psembly, proar_plinker, include/."""
import os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
NINJA = BUILD + "/proar_ninja"
PM = BUILD + "/proar_pmanifest"
work = tempfile.mkdtemp(prefix="pm-")
for part in ("pmanifest", "plinker", "psembly", "examples"):
    shutil.copytree(f"{ROOT}/{part}", f"{work}/{part}")
bad = 0
total = 0


def run(cmd, t=120):
    try:
        p = subprocess.run(cmd, cwd=work, capture_output=True, timeout=t)
        return p.returncode, (p.stdout + p.stderr).decode(errors="replace")
    except subprocess.TimeoutExpired:
        return "timeout", ""


def check(name, ok, why=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
    print(f"{name}: {'ok' if ok else 'FAIL ' + str(why)[-900:]}")


def ninja(*targets):
    return run([*EMU, NINJA, "build", "out/build.ninja", *targets])


def manage(folder="pmanifest/Blueprint", out="out"):
    return run([*EMU, PM, "--tools", BUILD, "--out", out, folder])


def built(output):
    for line in reversed(output.split("\n")):
        if line.startswith("built="):
            return int(line.split()[0][6:])
    return -1


def put(path, text):
    time.sleep(0.05)
    with open(f"{work}/{path}", "w") as f:
        f.write(text)


def get(path):
    with open(f"{work}/{path}", "rb") as f:
        return f.read()


r = manage()
check("manifest written", r[0] == 0, r)
frags = sorted(os.listdir(work + "/out/plan")) if r[0] == 0 else []
check("one fragment per module", len(frags) == 9 and all(f.endswith(".ninja") for f in frags), frags)
r = ninja()
check("first build", r[0] == 0 and built(r[1]) == 9, r)
r = run([*EMU, "./out/img/pfloat.elf"], 30)
check("floating point image runs", r == (0, "psembly ok\n"), r)
image = get("out/img/pkernel.img")
check("kernel flat image", len(image) > 0 and b"phoenix kernel layout demo" in image, len(image))
r = ninja()
check("nothing to do the second time", r[0] == 0 and built(r[1]) == 0, r)
ldscript = get("plinker/kernel.ld").decode()
put("plinker/kernel.ld", ldscript.replace("0xffff800080000000", "0xffff800081000000"))
r = ninja()
check("a changed linker script relinks one image", r[0] == 0 and built(r[1]) == 1, r)
put("examples/pkernel/main.c", get("examples/pkernel/main.c").decode().replace("layout demo", "layout DEMO"))
r = ninja()
check("a changed source rebuilds its object and image", r[0] == 0 and built(r[1]) == 2 and b"layout DEMO" in get("out/img/pkernel.img"), r)
put("pmanifest/Blueprint/extra.bp", 'cc_object { name: "extra", srcs: ["examples/pkernel/main.c"], general_regs_only: true }\n')
r = ninja()
check("a new blueprint file is picked up by ninja", r[0] == 0 and os.path.exists(work + "/out/obj/extra/main.o"), r)
os.remove(work + "/pmanifest/Blueprint/extra.bp")
r = ninja()
check("a removed blueprint file is dropped", r[0] == 0 and "extra" not in get("out/build.ninja").decode(), r)
bp = get("pmanifest/Blueprint/pkernel.bp").decode()
before = get("out/build.ninja")
put("pmanifest/Blueprint/pkernel.bp", bp.replace('objs: ["pkernel_start", "pkernel_main"]', 'objs: ["pkernel_start", "pkernel_main", "pfp_double"]'))
r = ninja()
check("ninja stops when a kernel image gets floating point", r[0] != 0 and "general_regs_only on module pfp_double" in r[1], r)
check("a refused run leaves the old build.ninja", get("out/build.ninja") == before)
put("pmanifest/Blueprint/pkernel.bp", bp)
r = ninja()
check("and builds again once fixed", r[0] == 0, r)
if shutil.which("ninja"):
    # real Ninja follows the same files (the tools need the emulator, so only planning there)
    r = run(["ninja", "-f", "out/build.ninja", "-n"])
    check("system ninja reads the files", r[0] == 0, r)

GOOD = 'cc_object { name: "m", srcs: ["examples/pkernel/main.c"] }\n'
CASES = [
    ("unknown_type", "unknown module type", "cc_thing { name: \"a\" }"),
    ("unknown_key", "unknown key", GOOD.replace("srcs", "sources")),
    ("wrong_key", "does not belong", 'cc_object { name: "a", srcs: ["x.c"], script: "s.ld" }'),
    ("key_twice", "given twice", 'cc_object { name: "a", name: "b", srcs: ["x.c"] }'),
    ("name_twice", "two modules have the name", GOOD + GOOD),
    ("no_name", "no name", 'cc_object { srcs: ["x.c"] }'),
    ("bad_name", "unsupported module name", 'cc_object { name: "a b", srcs: ["x.c"] }'),
    ("empty_srcs", "nothing to build", 'cc_object { name: "a", srcs: [] }'),
    ("shell_path", "unsupported source path", 'cc_object { name: "a", srcs: ["x.c;reboot"] }'),
    ("dollar_path", "unsupported source path", 'cc_object { name: "a", srcs: ["$HOME.c"] }'),
    ("parent_path", "unsupported source path", 'cc_object { name: "a", srcs: ["../x.c"] }'),
    ("shell_flag", "unsupported cflag", 'cc_object { name: "a", srcs: ["x.c"], cflags: ["-DX=`id`"] }'),
    ("output_flag", "unsupported cflag", 'cc_object { name: "a", srcs: ["x.c"], cflags: ["-o"] }'),
    ("same_object", "same object", 'cc_object { name: "a", srcs: ["p/x.c", "q/x.c"] }'),
    ("missing_obj", "does not exist", GOOD + 'plinker_image { name: "i", script: "plinker/user.ld", objs: ["nope"] }'),
    ("twice_obj", "a module twice", GOOD + 'plinker_image { name: "i", script: "plinker/user.ld", objs: ["m", "m"] }'),
    ("no_script", "needs a script", GOOD + 'plinker_image { name: "i", objs: ["m"] }'),
    ("same_output", "two images write", GOOD + 'plinker_image { name: "i", script: "s.ld", objs: ["m"], binary: "j" }\nplinker_image { name: "j", script: "s.ld", objs: ["m"] }'),
    ("not_bool", "true or false", 'cc_object { name: "a", srcs: ["x.c"], general_regs_only: 1 }'),
    ("open_string", "cannot hold line breaks", 'cc_object { name: "a'),
    ("open_comment", "comment is not closed", GOOD + "/* x"),
    ("open_block", "expected", 'cc_object { name: "a", srcs: ["x.c"]'),
    ("nothing", "no modules", "// empty\n"),
]
for name, message, text in CASES:
    os.makedirs(f"{work}/case/{name}")
    put(f"case/{name}/a.bp", text + "\n")
    r = manage(f"case/{name}", f"case/{name}-out")
    check("refuses " + name, r[0] == 1 and message in r[1] and not os.path.exists(f"{work}/case/{name}-out/build.ninja"), r)
os.makedirs(work + "/case/no_files")
r = manage("case/no_files", "case/none-out")
check("refuses a folder without blueprints", r[0] == 1 and "no .bp files" in r[1], r)
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
