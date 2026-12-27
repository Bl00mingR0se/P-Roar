#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""proar_cc1 as a drop-in gcc: options, dependency files and link mode, checked against gcc."""
import os, shutil, stat, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# BUILD holds proar_cc1, the linkers and include/; EMU runs ARM64 programs on other hosts
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
EMU_TEXT = " ".join(EMU)
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")
work = tempfile.mkdtemp(prefix="drv-")
# the compiler and linker side by side, as installed; the linker is a script here
# because this machine cannot start ARM64 programs directly
tools = work + "/tools"
os.makedirs(tools)
shutil.copy(BUILD + "/proar_cc1", tools)
shutil.copytree(BUILD + "/include", tools + "/include")
with open(tools + "/proar_blklink", "w") as f:
    f.write(f'#!/bin/sh\nexec {EMU_TEXT} {BUILD}/proar_blklink "$@"\n')
os.chmod(tools + "/proar_blklink", 0o755)
CC = [*EMU, tools + "/proar_cc1"]
checks = fails = 0


def run(cmd, cwd, inp=None, env=None):
    p = subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True, timeout=300, env=env)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def check(name, ok, detail=""):
    global checks, fails
    checks += 1
    fails += 0 if ok else 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(detail)[-500:]), flush=True)


def new(files):
    d = tempfile.mkdtemp(dir=work)
    for n, s in files.items():
        os.makedirs(os.path.dirname(f"{d}/{n}"), exist_ok=True)
        open(f"{d}/{n}", "w").write(s)
    return d


def read(path):
    try:
        return open(path).read()
    except FileNotFoundError:
        return None


DEPS = {
    "main.c": '#include "h.h"\n#include <s.h>\n#include "a b.h"\n#include "c$#.h"\nint main(void){return H + S + AB + C;}\n',
    "inc/h.h": "#ifndef H_H\n#define H_H\n#define H 1\n#include <t.h>\n#endif\n",
    "inc/t.h": "#define T 1\n",
    "sys/s.h": '#define S 1\n#include "u.h"\n#include "h.h"\n',
    "sys/u.h": "#define U 1\n",
    "sp ace/a b.h": "#define AB 0\n",
    "inc/c$#.h": "#define C 0\n",
    "forced.h": "#define F 1\n",
    "a_rather_long_header_directory_name_for_wrapping/second_long_header_name.h": "#define L 1\n",
    "long.c": '#include "a_rather_long_header_directory_name_for_wrapping/second_long_header_name.h"\n#include "h.h"\nint f(void){return L + H;}\n',
}
FLAGS = ["-nostdinc", "-I", "inc", "-isystem", "sys", "-I", "./sp ace"]


def t_deps():
    cases = [
        ("-MD -c -o obj.o", ["-MD", "-c", "main.c", "-o", "obj.o"], "obj.d"),
        ("-MMD -MP -c", ["-MMD", "-MP", "-c", "main.c"], "main.d"),
        ("-M", ["-M", "main.c"], None),
        ("-MM -MT -MQ", ["-MM", "-MT", "x y", "-MQ", "q$r #", "main.c"], None),
        ("-MM joined -MT", ["-MM", "-MTtgt", "-MFout.dep", "main.c"], "out.dep"),
        ("-MMD -MF -c", ["-MMD", "-MF", "dd.txt", "-c", "main.c", "-o", "sub.o"], "dd.txt"),
        ("-Wp,-MMD,file", ["-Wp,-MMD,kb.d", "-c", "main.c", "-o", "k.o"], "kb.d"),
        ("-Wp,-MD,file", ["-Wp,-MD,kb2.d", "-c", "main.c", "-o", "k.o"], "kb2.d"),
        ("-M -o file", ["-M", "main.c", "-o", "m.deps"], "m.deps"),
        ("-include", ["-include", "forced.h", "-MMD", "-c", "main.c", "-o", "inc.o"], "inc.d"),
        ("long lines wrap", ["-MD", "-c", "long.c"], "long.d"),
        ("-MD -E", ["-MD", "-E", "main.c", "-o", "main.i"], "main.d"),
    ]
    for name, args, depfile in cases:
        a, b = new(DEPS), new(DEPS)
        rg = run([GCC] + FLAGS + args, a)
        ro = run(CC + FLAGS + args, b)
        want = read(f"{a}/{depfile}") if depfile else rg[1]
        got = read(f"{b}/{depfile}") if depfile else ro[1]
        check(f"dependencies match gcc: {name}", rg[0] == 0 and ro[0] == 0 and want == got,
              f"rc={ro[0]} err={ro[2]!r}\n--- gcc\n{want}\n--- ours\n{got}")
    d = new(DEPS)
    r = run(CC + FLAGS + ["-M", "main.c", "long.c"], d)
    check("-M with two sources is refused", r[0] != 0 and "exactly one" in r[2], r)


def t_queries():
    d = new({})
    r = run(CC + ["--version"], d)
    check("--version", r[0] == 0 and "proar_cc1 (P-Roar)" in r[1], r)
    r = run(CC + ["-dumpmachine"], d)
    check("-dumpmachine", r == (0, "aarch64-linux-gnu\n", ""), r)
    r = run(CC + ["-dumpversion"], d)
    check("-dumpversion", r == (0, "4.2.1\n", ""), r)
    r = run(CC + ["-v"], d)
    check("-v alone", r[0] == 0 and "proar_cc1" in r[2] and r[1] == "", r)


def t_flags():
    src = "int f(void){return 1;}\n"
    d = new({"a.c": src})
    good = ["-O2", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused", "-std=gnu11", "-fno-strict-aliasing", "-fPIC",
            "-ffunction-sections", "-fdata-sections", "-march=armv8.2-a", "-mgeneral-regs-only", "-pipe",
            "-fno-asynchronous-unwind-tables", "-mbranch-protection=none", "-fdiagnostics-color=always"]
    r = run(CC + good + ["-c", "a.c"], d)
    check("common harmless flags are accepted", r[0] == 0, r)
    for flag in ["-fnot-a-flag", "-mstrict-align", "-fstack-protector-strong", "-m32", "-std=c++17", "-flto",
                 "-mbranch-protection=standard", "-fsanitize=address", "-Wa,-march=armv8.2-a", "--sysroot=/x",
                 "-mfloat-abi=hard", "-fshort-wchar"]:
        r = run(CC + [flag, "-c", "a.c"], d)
        check(f"{flag} is refused loudly", r[0] != 0 and flag.split(",")[0] in r[2], r)
    r = run(CC + ["-x", "c", "-", "-c", "-o", "in.o"], d, inp=src.encode())
    check("standard input compiles", r[0] == 0 and os.path.getsize(d + "/in.o") > 0, r)
    r = run(CC + ["-", "-c"], d, inp=b"x")
    check("standard input without -x c is refused", r[0] != 0 and "-x c" in r[2], r)
    r = run(CC + ["-x", "c", "/dev/null", "-c", "-o", "null.o"], d)
    check("-x c /dev/null compiles", r[0] == 0, r)
    r = run(CC + ["-E", "a.c", "-o", "a.i"], d)
    check("-E -o writes the file", r[0] == 0 and r[1] == "" and "return 1" in (read(d + "/a.i") or ""), r)
    r = run(CC + ["-E", "a.c"], d)
    check("-E prints to standard output", r[0] == 0 and "return 1" in r[1], r)
    d = new({"a.c": "int a(void){return 1;}\n", "b.c": "int b(void){return 2;}\n"})
    r = run(CC + ["-c", "a.c", "b.c"], d)
    check("-c with two sources makes two objects", r[0] == 0 and os.path.exists(d + "/a.o") and os.path.exists(d + "/b.o"), r)
    r = run(CC + ["-c", "a.c", "b.c", "-o", "x.o"], d)
    check("-c with two sources and -o is refused", r[0] != 0 and "-o" in r[2], r)


PUTC = """
    .text
    .global putchar_
putchar_:
    sub sp, sp, #16
    strb w0, [sp]
    mov x0, #1
    mov x1, sp
    mov x2, #1
    mov x8, #64
    svc 0
    add sp, sp, #16
    ret
"""
PROG = {
    "main.c": '#include "num.h"\nint twice(int x); int other(void);\nint main(void){ num(twice(21)); num(other()); putchar_(10); return 3; }\n',
    "num.h": "int putchar_(int c);\nstatic void num(long v){ if (v >= 10) num(v / 10); putchar_('0' + v % 10); }\n",
    "lib/x.c": "int twice(int x){ return x * 2; }\n",
    "more/x.c": "int other(void){ static int calls; calls++; return 6 + calls; }\n",
    "putc.S": PUTC,
}
OUT = (3, "427\n")


def program():
    d = new(PROG)
    assert run([GCC, "-c", "putc.S", "-o", "putc.o"], d)[0] == 0
    return d


def null_copy(path):
    """A private copy of /dev/null, so a driver that replaces its output cannot harm the real one.
    Only root may make device nodes; anyone else needs sudo without a password (CI runners have it).
    With neither, this raises: the check is never skipped."""
    if os.geteuid() == 0:
        os.mknod(path, stat.S_IFCHR | 0o666, os.makedev(1, 3))
    else:
        subprocess.run(["sudo", "-n", "mknod", "-m", "666", path, "c", "1", "3"], check=True)


def t_link():
    tmp = tempfile.mkdtemp(dir=work)
    env = dict(os.environ, TMPDIR=tmp)
    d = program()
    r = run(CC + ["-O2", "main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "prog"], d, env=env)
    check("compile and link several sources", r[0] == 0, r)
    g = run([*EMU, "./prog"], d)
    check("the linked program runs", g[:2] == OUT, g)
    r = run(CC + ["main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "again"], d, env=env)
    check("links are reproducible", r[0] == 0 and open(d + "/again", "rb").read() == open(d + "/prog", "rb").read(), r)
    r = run(CC + ["main.c", "lib/x.c", "more/x.c", "putc.o"], d, env=env)
    check("default output is a.out", r[0] == 0 and run([*EMU, "./a.out"], d)[:2] == OUT, r)
    r = run(CC + ["--ld-path=" + tools + "/proar_blklink", "-static", "-s", "-lm", "-lc", "main.c", "lib/x.c",
                  "more/x.c", "putc.o", "-o", "s"], d, env=env)
    check("--ld-path, -s, -static and -lm", r[0] == 0 and run([*EMU, "./s"], d)[:2] == OUT
          and os.path.getsize(d + "/s") < os.path.getsize(d + "/prog"), r)
    r = run(CC + ["-MMD", "-MP", "main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "dp"], d, env=env)
    dep = read(d + "/dp.d") or ""
    mk = run(["make", "-n", "-f", "-", "dp"], d, inp=(b"dp:\n\techo relink\ninclude dp.d\n"))
    check("link mode writes one dependency file that make reads",
          r[0] == 0 and dep.startswith("dp: main.c num.h\n") and "dp: lib/x.c\n" in dep and "dp: more/x.c\n" in dep
          and "num.h:\n" in dep and mk[0] == 0, f"{r} dep={dep!r} make={mk}")
    check("temporary objects are removed", os.listdir(tmp) == [], os.listdir(tmp))
    check("no block folders are left", not [f for f in os.listdir(d) if ".blocks." in f or f.endswith(".part")], os.listdir(d))
    d = program()
    open(d + "/more/x.c", "w").write("int other(void){ return y; }\n")
    r = run(CC + ["main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "bad"], d, env=env)
    check("a compile error stops the link", r[0] == 1 and "more/x.c:1:" in r[2] and not os.path.exists(d + "/bad")
          and os.listdir(tmp) == [], f"{r} {os.listdir(tmp)}")
    d = program()
    r = run(CC + ["main.c", "lib/x.c", "putc.o", "-o", "u"], d, env=env)
    check("an undefined symbol fails the link", r[0] == 1 and "undefined symbol: other" in r[2]
          and not os.path.exists(d + "/u") and os.listdir(tmp) == [], r)
    for flag, needle in (("-shared", "shared libraries"), ("-lz", "libraries are not supported"),
                         ("-Wl,--gc-sections", "linker options")):
        r = run(CC + [flag, "main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "v"], d, env=env)
        check(f"{flag} is refused in link mode", r[0] != 0 and needle in r[2], r)
    # a device as output must be written to, never replaced (a copy of /dev/null)
    d = program()
    null_copy(d + "/nul")
    r = run(CC + ["main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "nul"], d, env=env)
    st = os.stat(d + "/nul")
    check("linking into a device keeps the device", r[0] == 0 and stat.S_ISCHR(st.st_mode)
          and os.listdir(tmp) == [] and sorted(os.listdir(d)) == sorted(["lib", "main.c", "more", "nul", "num.h", "putc.S", "putc.o"]),
          f"{r} mode={oct(st.st_mode)} {os.listdir(d)} {os.listdir(tmp)}")
    r = run(CC + ["main.c", "-c", "-o", "nul"], d, env=env)
    check("compiling into a device keeps the device", r[0] == 0 and stat.S_ISCHR(os.stat(d + "/nul").st_mode), r)
    r = run(CC + ["main.c", "lib/x.c", "more/x.c", "putc.o", "-o", "lib"], d, env=env)
    check("a folder as output is refused", r[0] != 0 and "directory" in r[2], r)
    r = run(CC + ["main.c", "putc.o", "lib/x.c", "more/x.c", "-o", "rsp", "-c"], d, env=env)
    check("-c warns about unused linker inputs", r[0] != 0 or "not used" in r[2], r)


t_deps()
t_queries()
t_flags()
t_link()
print(f"driver_test: {checks} checks, FAILURES {fails}")
sys.exit(1 if fails else 0)
