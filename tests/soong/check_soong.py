#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Test of tools/proar_soong.inq.

usage: check_soong.py BUILDDIR [--no-compile]     (PROAR_EMU for qemu)

BUILDDIR holds proar_soong and proar_ninja, and for the full test proar_cc1
(built with the current compiler) and proar_blklink. --no-compile runs only the
checks that need no C compiler and says so. The full test builds a project with
proar_soong + proar_ninja and compares each program's output both with the value
the blueprint asks for and with the same sources built by gcc.
"""
import os, shutil, stat, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EMU = os.environ.get("PROAR_EMU", "").split()
BUILD = os.path.abspath(sys.argv[1])
COMPILE = "--no-compile" not in sys.argv
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc" if EMU else "gcc")
bad = 0


def tool(name):
    for p in (os.path.join(BUILD, name), os.path.join(BUILD, name + "-arm64")):
        if os.path.isfile(p):
            return p
    sys.exit(f"check_soong: {name} is missing from {BUILD}")


def sh(cmd, cwd, env=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=900, env=env)


def fail(what, detail=""):
    global bad
    bad += 1
    print("FAIL", what)
    if detail:
        print("     " + str(detail)[-900:].replace("\n", "\n     "))


def write(d, files):
    for name, text in files.items():
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w") as f:
            f.write(text)


def script(path, text):
    write(os.path.dirname(path), {os.path.basename(path): text})
    os.chmod(path, 0o755)


WORK = tempfile.mkdtemp()
SOONG, NINJA = tool("proar_soong"), tool("proar_ninja")


def make_modules_dir():
    """Where proar_soong looks for proar_cc1. Under qemu the ARM programs that
    ninja and the compiler start need a wrapper each; natively they do not."""
    d = os.path.join(WORK, "modules")
    real = os.path.join(WORK, "real")
    os.makedirs(d)
    os.makedirs(real)
    if not COMPILE:
        script(d + "/proar_cc1", "#!/bin/sh\nexit 1\n")
        return d
    if not EMU:
        for n in ("proar_cc1", "proar_blklink"):
            shutil.copy(tool(n), d + "/" + n)
        return d
    emu = " ".join(EMU)
    shutil.copy(tool("proar_cc1"), real + "/proar_cc1")
    shutil.copy(tool("proar_blklink"), real + "/blklink.bin")
    script(real + "/proar_blklink", f'#!/bin/sh\nexec {emu} {real}/blklink.bin "$@"\n')
    script(d + "/proar_cc1", f'#!/bin/sh\nexec {emu} {real}/proar_cc1 "$@"\n')
    return d


ENV = dict(os.environ, PROAR_MODULES=make_modules_dir())


def soong(d, *args):
    return sh(EMU + [SOONG, *args], d, ENV)


def ninja(d, *args):
    return sh(EMU + [NINJA, "build", "out.ninja", *args], d, ENV)


def project(name, files):
    d = os.path.join(WORK, name)
    os.makedirs(d)
    write(d, files)
    return d


# ---- halts: each must say where and why, and write nothing -----------------
A = 'cc_binary { name: "a", srcs: ["a.c"], %s }\n'
HALTS = [
    ("unknown module type", 'java_library { name: "j" }\n', "module type is not supported", 1),
    ("unknown property", A % "vndk: {}", "property is not supported", 1),
    ("unknown dependency", A % 'static_libs: ["libx"]', "unknown module", 1),
    ("missing source", 'cc_binary { name: "a",\n  srcs: ["gone.c"] }\n', "source file not found", 2),
    ("shared library dependency", A % 'shared_libs: ["libc"]', "shared libraries cannot", 1),
    ("shared library module", 'cc_library_shared { name: "s" }\n', "shared libraries are not", 1),
    ("C++ source", 'cc_binary { name: "a", srcs: ["a.cpp"] }\n', "this kind of source", 1),
    ("library circle", 'cc_library_static { name: "x", static_libs: ["y"] }\n'
     'cc_library_static { name: "y", static_libs: ["x"] }\n', "in a circle", 2),
    ("defaults circle", 'cc_defaults { name: "x_defaults", defaults: ["y_defaults"] }\n'
     'cc_defaults { name: "y_defaults", defaults: ["x_defaults"] }\n' + A % 'defaults: ["x_defaults"]',
     "in a circle", 2),
    ("name used twice", A % "" + A % "", "used twice", 2),
    ("open string", 'cc_binary { name: "a\n}\n', "never closed", 1),
    ("open comment", "/* x\n", "never closed", 1),
    ("missing comma", 'cc_binary {\n  name: "a"\n  srcs: ["a.c"],\n}\n', "expected ',' or '}'", 3),
    ("undefined variable", A % "cflags: nothing", "undefined variable", 1),
    ("+= after use", 'v = ["-DA"]\nw = v\nv += ["-DB"]\n', "changed after it was used", 3),
    ("set twice", "v = 1\nv = 2\n", "already set", 2),
    ("disabled dependency", 'cc_library_static { name: "l", enabled: false }\n' + A % 'static_libs: ["l"]',
     "disabled module", 2),
    ("bad $ in cmd", 'genrule { name: "g", out: ["o"], cmd: "echo $X" }\n', "must be $( or $$", 1),
    ("unknown $()", 'genrule { name: "g", out: ["o"], cmd: "$(what)" }\n', "unknown $(...)", 1),
    ("32-bit only", A % 'compile_multilib: "32"', "32-bit", 1),
    ("old module form", 'cc_binary(name="a")\n', "old name(...)", 1),
    ("property twice", 'cc_binary { name: "a", name: "b" }\n', "set twice", 1),
    ("select", A % 'cflags: select(x)', "select()", 1),
    ("unknown arch", A % "arch: { armv9: {} }", "not a variant", 1),
    ("-I in cflags", A % 'cflags: ["-Ix"]', "-I is not allowed", 1),
    ("path leaves folder", 'cc_binary { name: "a", srcs: ["../a.c"] }\n', "may not leave", 1),
    ("gtest", 'cc_test { name: "t", srcs: ["a.c"] }\n', "gtest", 1),
    ("output tag", 'cc_binary { name: "a", srcs: [":g{.h}"] }\n', "output tags", 1),
    ("copy without src", 'prebuilt_etc { name: "p" }\n', "has no src", 1),
    ("copy of a missing file", 'sh_binary { name: "p",\n src: "no.sh" }\n', "source file not found", 2),
    ("copy of many files", 'filegroup { name: "f", srcs: ["a.c", "a.cpp"] }\nprebuilt_etc { name: "p", src: ":f" }\n',
     "exactly one file", 2),
    ("folder in filename", 'prebuilt_etc { name: "p", src: "a.c", filename: "d/p" }\n', "plain file name", 1),
    ("two names", 'prebuilt_etc { name: "p", src: "a.c", filename: "q",\n filename_from_src: true }\n',
     "cannot both be set", 1),
    ("two folders", 'prebuilt_etc { name: "p", src: "a.c", sub_dir: "a", relative_install_path: "b" }\n',
     "cannot both be set", 1),
    ("same installed file", 'prebuilt_etc { name: "p", src: "a.c" }\nprebuilt_etc { name: "q", src: "a.c", filename: "p" }\n',
     "write the same file", 2),
    ("installable false", 'sh_binary { name: "p", src: "a.c", installable: false }\n', "not supported for this module", 1),
]
for k, (what, bp, say, line) in enumerate(HALTS):
    d = project(f"halt{k}", {"Android.bp": bp, "a.c": "int main(void){return 0;}\n", "a.cpp": ""})
    r = soong(d, "emit", "Android.bp", "out.ninja")
    left = [n for n in os.listdir(d) if n.startswith("out")]
    if r.returncode != 1 or "proar_soong halt!" not in r.stderr or say not in r.stderr \
            or f"Android.bp:{line}:" not in r.stderr or "nothing was written" not in r.stderr \
            or "^" not in r.stderr or left:
        fail("halt: " + what, f"exit {r.returncode} left {left}\n{r.stdout}{r.stderr}")
chain = "".join(f'cc_library_static {{ name: "c{k}", static_libs: ["c{k + 1}"] }}\n' for k in range(700))
d = project("chain", {"Android.bp": chain + 'cc_library_static { name: "c700" }\n'})
r = soong(d, "emit", "Android.bp", "out.ninja")
if r.returncode != 1 or "longer than 600" not in r.stderr:
    fail("halt: very long chain", f"exit {r.returncode}\n{r.stderr}")
print(f"halts checked: {len(HALTS) + 1}")
d = project("samename", {"Android.bp": A.replace('"a",', '"a.c",') % "", "a.c": "int main(void){return 0;}\n"})
r = soong(d, "emit", "Android.bp", "out.ninja")
text = open(d + "/out.ninja").read() if r.returncode == 0 else ""
if "also a file" not in r.stdout or "build a.c: phony" in text or "default out_soong/bin/a.c\n" not in text:
    fail("module named like a file", r.stdout + r.stderr + text)
d = project("bpout", {"Android.bp": A % "", "a.c": ""})
r = soong(d, "emit", "Android.bp", "Android.bp")
if r.returncode != 1 or "refusing" not in r.stderr or open(d + "/Android.bp").read() != A % "":
    fail("halt: writing over a blueprint", r.stderr)

# ---- a cc_binary used as a genrule tool -------------------------------------
d = project("tooluse", {"Android.bp": 'cc_binary { name: "gentool", srcs: ["g.c"] }\n'
            'genrule { name: "g", tools: ["gentool"], out: ["x.h"], cmd: "$(location gentool) -o $(out)" }\n',
            "g.c": "int main(void){return 0;}\n"})
r = soong(d, "emit", "Android.bp", "out.ninja")
text = open(d + "/out.ninja").read() if r.returncode == 0 else ""
if "out_soong/bin/gentool -o out_soong/gen/g/x.h" not in text or "| out_soong/bin/gentool\n" not in text:
    fail("genrule tools", r.stderr + text)

# ---- the project ------------------------------------------------------------
ROOT_BP = r'''// root blueprint
flags_common = ["-DBASE=1"]
flags_common += ["-DEXTRA=2"]
/* variables join with + */
where = "math" + "lib"
cc_defaults {
    name: "base_defaults",
    cflags: ["-DFROM_BASE=10"],
    srcs: ["common/base.c"],
}
cc_defaults {
    name: "mid_defaults",
    defaults: ["base_defaults"],
    cflags: ["-DFROM_MID=20"] + flags_common,
    local_include_dirs: ["include_mid"],
    arch: {
        arm64: { cflags: ["-DON_ARM64=1"] },
        x86_64: { cflags: ["-DON_X86=1"], srcs: ["nope_x86.c"] },
    },
    target: {
        android: { cflags: ["-DON_ANDROID=1"] },
        host: { cflags: ["-DON_HOST=1"] },
    },
}
cc_library_static {
    name: "libmath",
    srcs: ["mathlib/**/*.c"],
    exclude_srcs: ["mathlib/broken.c"],
    export_include_dirs: ["mathlib/include"],
    header_libs: ["hdrs"],
    export_header_lib_headers: ["hdrs"],
    cflags: ["-DIN_MATH=1"],
}
cc_library_headers { name: "hdrs", export_include_dirs: ["hdrs"] }
filegroup { name: "app_files", srcs: ["app/util.c"] }
genrule {
    name: "gen_config",
    srcs: ["gen.txt"],
    tool_files: ["gen.sh"],
    out: ["gen_config.h"],
    cmd: "sh $(location) $(in) > $(out)",
}
genrule {
    name: "gen_dollar",
    out: ["gen_dollar.h"],
    cmd: "X=5; echo \"#define DOLLAR $$X\" > $(out)",
}
genrule {
    name: "gen_code",
    out: ["gencode.c"],
    cmd: "printf 'int gen_code(void) { return %s; }\\n' 77 > $(out)",
}
cc_binary {
    name: "app",
    defaults: ["mid_defaults"],
    srcs: ["app/main.c", ":app_files", ":gen_code"],
    generated_headers: ["gen_config", "gen_dollar"],
    static_libs: ["libmath"],
    cflags: ["-DOWN=100"],
}
cc_test { name: "unit", gtest: false, srcs: ["unit.c"], static_libs: ["libsub"] }
cc_binary { name: "off", enabled: false, srcs: ["does_not_exist.c"] }
subdirs = ["sub"]
'''
SUB_BP = '''cc_library {
    name: "libsub",
    srcs: ["s.c"],
    export_include_dirs: ["."],
    static_libs: ["libmath"],
    export_static_lib_headers: ["libmath"],
}
cc_binary { name: "subapp", stem: "sub_app", srcs: ["main.c"], static_libs: ["libsub"],
            cflags: flags_common, include_dirs: ["."] }
'''
FILES = {
    "Android.bp": ROOT_BP, "sub/Android.bp": SUB_BP,
    "common/base.c": "#if defined(ON_X86) || defined(ON_HOST)\n#error wrong variant applied\n#endif\n"
                     "int base_value(void) { return FROM_BASE + FROM_MID + BASE + EXTRA + ON_ARM64 + ON_ANDROID + OWN; }\n",
    "include_mid/mid.h": "#define MID_H 1000\n",
    "mathlib/add.c": '#include "mathlib.h"\nint add(int a, int b) { return a + b + IN_MATH + HDR_VALUE; }\n',
    "mathlib/deep/er/mul.c": '#include "mathlib.h"\nint mul(int a, int b) { return a * b; }\n',
    "mathlib/broken.c": "#error this file is excluded\n",
    "mathlib/include/mathlib.h": "#include <hdr.h>\nint add(int, int);\nint mul(int, int);\n",
    "hdrs/hdr.h": "#define HDR_VALUE 3\n",
    "app/util.c": "int util(void) { return 5; }\n",
    "app/main.c": '#include "t.h"\n#include "mathlib.h"\n#include "mid.h"\n#include "gen_config.h"\n'
                  '#include "gen_dollar.h"\nint base_value(void);\nint util(void);\nint gen_code(void);\n'
                  "int main(void) {\n  print_num(base_value());\n  print_num(add(2, 3));\n"
                  "  print_num(mul(6, 7));\n  print_num(util() + gen_code() + MID_H + CONFIG_VALUE + DOLLAR);\n"
                  "  return 0;\n}\n",
    "gen.sh": "printf '#define CONFIG_VALUE %s\\n' \"$(cat \"$1\")\"\n", "gen.txt": "9\n",
    "unit.c": '#include "t.h"\n#include "s.h"\n#include "mathlib.h"\n'
              "int main(void) { print_num(sub_value() + mul(1, 1)); return 0; }\n",
    "sub/s.h": "int sub_value(void);\n",
    "sub/s.c": '#include "mathlib.h"\nint sub_value(void) { return add(10, mul(2, 5)); }\n',
    "sub/main.c": '#include "t.h"\n#include "s.h"\nint main(void) { print_num(sub_value() + EXTRA + BASE); return 0; }\n',
}
p = project("proj", FILES)
shutil.copy(os.path.join(HERE, "..", "cc1", "t.h"), p + "/t.h")
r = soong(p, "parse", "Android.bp")
if r.returncode or "cc_binary subapp" not in r.stdout or "cc_binary off (disabled)" not in r.stdout:
    fail("parse", r.stdout + r.stderr)
r = soong(p, "emit", "Android.bp", "out.ninja")
if r.returncode or "only the static library" not in r.stdout or os.path.exists(p + "/out.ninja.part"):
    fail("emit", r.stdout + r.stderr)
else:
    print("ok   emit")

START = (".global _start\n_start:\n  ldr x0, [sp]\n  add x1, sp, #8\n  bl main\n"
         "  mov x8, #94\n  svc 0\n")


def gcc_output(sources, flags):
    write(p, {"start.S": START})
    r = sh([GCC, "-O0", "-ffreestanding", "-nostdlib", "-static", "-fno-builtin", "-fno-stack-protector",
            "-w", "start.S", *sources, *flags, "-o", "ref.bin"], p)
    if r.returncode:
        return "gcc failed: " + r.stderr
    return sh(EMU + [p + "/ref.bin"], p).stdout


def check_program(name, want, sources, flags):
    r = sh(EMU + [p + "/out_soong/bin/" + name], p)
    ref = gcc_output(sources, flags)
    if r.returncode != 0 or r.stdout != want or ref != want:
        fail(f"{name}: got {r.stdout!r} (exit {r.returncode}), wanted {want!r}, gcc {ref!r}")
    else:
        print("ok  ", name, want.split())


if COMPILE:
    r = ninja(p)
    if r.returncode or "BUILD OK" not in r.stdout:
        fail("ninja build", r.stdout + r.stderr)
    else:
        inc = ["-I.", "-Iinclude_mid", "-Imathlib/include", "-Ihdrs", "-Iout_soong/gen/gen_config",
               "-Iout_soong/gen/gen_dollar"]
        math = ["mathlib/add.c", "mathlib/deep/er/mul.c"]
        app_src = ["common/base.c", "app/main.c", "app/util.c", "out_soong/gen/gen_code/gencode.c", *math]
        app_flags = ["-DFROM_BASE=10", "-DFROM_MID=20", "-DBASE=1", "-DEXTRA=2", "-DON_ARM64=1",
                     "-DON_ANDROID=1", "-DOWN=100", "-DIN_MATH=1", *inc]
        check_program("app", "135\n9\n42\n1096\n", app_src, app_flags)
        sub_flags = ["-DIN_MATH=1", "-DBASE=1", "-DEXTRA=2", "-Isub", *inc]
        check_program("unit", "25\n", ["unit.c", "sub/s.c", *math], sub_flags)
        check_program("sub_app", "27\n", ["sub/main.c", "sub/s.c", *math], sub_flags)
        r = ninja(p)
        if r.returncode or "built=0 " not in r.stdout:
            fail("second build ran something", r.stdout)
        write(p, {"gen.txt": "10\n"})
        r = ninja(p)
        if r.returncode:
            fail("rebuild", r.stdout + r.stderr)
        check_program("app", "135\n9\n42\n1097\n", app_src, app_flags)
        write(p, {"hdrs/hdr.h": "#define HDR_VALUE 4\n"})
        r = ninja(p)
        check_program("sub_app", "28\n", ["sub/main.c", "sub/s.c", *math], sub_flags)

# ---- prebuilt_etc and sh_binary: one file installed as it is ----------------
files = {
    "Android.bp": 'prebuilt_etc { name: "plain.conf", src: "conf/a.conf" }\n'
                  'prebuilt_etc { name: "renamed", src: "conf/a.conf", sub_dir: "x/y", filename: "b.conf" }\n'
                  'prebuilt_etc { name: "keepname", src: "conf/a.conf", relative_install_path: "r", filename_from_src: true }\n'
                  'genrule { name: "made", cmd: "echo generated > $(out)", out: ["g.txt"] }\n'
                  'prebuilt_etc { name: "from_gen", src: ":made", filename_from_src: true }\n'
                  'sh_binary { name: "tool", src: "tool.sh" }\n'
                  'sh_binary { name: "tool2", src: "tool.sh", sub_dir: "extra", filename: "t" }\n',
    "conf/a.conf": "key=1\n",
    "tool.sh": "#!/bin/sh\necho from the script\n",
}
p = project("copy", files)
r = soong(p, "emit", "Android.bp", "out.ninja")
if r.returncode:
    fail("copy modules", r.stdout + r.stderr)
else:
    r = ninja(p)
    want = {"etc/plain.conf": ("key=1\n", 0o644), "etc/x/y/b.conf": ("key=1\n", 0o644),
            "etc/r/a.conf": ("key=1\n", 0o644), "etc/g.txt": ("generated\n", 0o644),
            "bin/tool": (files["tool.sh"], 0o755), "bin/extra/t": (files["tool.sh"], 0o755)}
    got = {}
    for top, _, names in os.walk(p + "/out_soong"):
        for n in names:
            rel = os.path.relpath(os.path.join(top, n), p + "/out_soong")
            if rel.split("/")[0] in ("etc", "bin"):
                full = os.path.join(top, n)
                got[rel] = (open(full).read(), stat.S_IMODE(os.stat(full).st_mode))
    ran = sh([p + "/out_soong/bin/tool"], p) if "bin/tool" in got else None
    if r.returncode or got != want or ran is None or ran.returncode or ran.stdout != "from the script\n":
        fail("copy build", f"{got}\n{r.stdout}{r.stderr}")
    else:
        print("ok   prebuilt_etc and sh_binary install the files and the script runs")
    write(p, {"conf/a.conf": "key=2\n"})
    os.utime(p + "/conf/a.conf", (2_000_000_000, 2_000_000_000))
    r = ninja(p)
    if r.returncode or open(p + "/out_soong/etc/plain.conf").read() != "key=2\n":
        fail("copy rebuild after a change", r.stdout + r.stderr)

# ---- the front end: proar --aosp runs both steps --------------------------
front = [n for n in ("proar", "proar-arm64") if os.path.isfile(os.path.join(BUILD, n))]
if COMPILE and front:
    p = project("aosp", {"tree/Android.bp": 'cc_binary { name: "hi", srcs: ["hi.c"], include_dirs: ["."] }\n',
                         "tree/hi.c": '#include "t.h"\nint main(void) { print_str("hi\\n"); return 0; }\n'})
    shutil.copy(os.path.join(HERE, "..", "cc1", "t.h"), p + "/tree/t.h")
    if EMU:
        for n in ("proar_soong", "proar_ninja"):
            script(ENV["PROAR_MODULES"] + "/" + n, f'#!/bin/sh\nexec {" ".join(EMU)} {tool(n)} "$@"\n')
    else:
        for n in ("proar_soong", "proar_ninja"):
            shutil.copy(tool(n), ENV["PROAR_MODULES"] + "/" + n)
    r = sh(EMU + [os.path.join(BUILD, front[0]), "--aosp", "tree"], p, ENV)
    out = sh(EMU + [p + "/out_soong/bin/hi"], p) if r.returncode == 0 else r
    if r.returncode or out.stdout != "hi\n":
        fail("proar --aosp", r.stdout + r.stderr)
    else:
        print("ok   proar --aosp builds and the program runs")
elif COMPILE:
    print("note: no proar in BUILDDIR: proar --aosp not checked")

# ---- size: past the old 256-module and 256 KiB limits, silently cut before ---
N = 300
bp = ["// " + "x" * 300000 + "\n"]
libs = []
files = {}
for k in range(N):
    bp.append(f'cc_library_static {{ name: "l{k}", srcs: ["s/{k}.c"] }}\n')
    files[f"s/{k}.c"] = f"int f{k}(void) {{ return {k}; }}\n"
    libs.append(f'"l{k}"')
bp.append(f'cc_binary {{ name: "sum", srcs: ["sum.c"], static_libs: [{", ".join(libs)}], include_dirs: ["."] }}\n')
files["sum.c"] = ('#include "t.h"\n' + "".join(f"int f{k}(void);\n" for k in range(N)) +
                  "int main(void) { long s = 0;\n" + "".join(f"  s += f{k}();\n" for k in range(N)) +
                  "  print_num(s); return 0; }\n")
files["Android.bp"] = "".join(bp)
p = project("big", files)
shutil.copy(os.path.join(HERE, "..", "cc1", "t.h"), p + "/t.h")
r = soong(p, "emit", "Android.bp", "out.ninja")
if r.returncode or open(p + "/out.ninja").read().count(": cc ") != N + 1:
    fail("large blueprint", r.stdout + r.stderr)
else:
    print(f"ok   {N} libraries, {len(files['Android.bp']) // 1024} KiB blueprint")
if COMPILE and not bad:
    r = ninja(p)
    out = sh(EMU + [p + "/out_soong/bin/sum"], p)
    if r.returncode or out.stdout != f"{N * (N - 1) // 2}\n":
        fail("large build", r.stdout[-600:] + r.stderr + out.stdout)
    else:
        print(f"ok   large build runs: {out.stdout.strip()}")

shutil.rmtree(WORK, ignore_errors=True)
if not COMPILE:
    print("note: --no-compile: nothing was compiled or run")
print(f"SOONG {'OK' if bad == 0 else 'FAILED'} bad={bad}")
sys.exit(1 if bad else 0)
