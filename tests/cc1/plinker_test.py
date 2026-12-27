#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""proar_plinker with the scripts in plinker/, against GNU ld + objcopy, byte for byte.
usage: plinker_test.py
PROAR_BUILD holds proar_cc1, proar_plinker, include/ and psembly/*.o."""
import glob, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
PRE = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")[:-3]
CC1 = BUILD + "/proar_cc1"
PL = BUILD + "/proar_plinker"
PS = [BUILD + f"/psembly/{n}.o" for n in ("pfp_double", "pfp_float", "pfp_convert", "pfp_varargs")]
# the program's entry, in the section the scripts put first
START = """.section .head.text,"ax"
.global _start
_start:
  ldr x0, [sp]
  add x1, sp, #8
  add x2, x1, x0, lsl #3
  add x2, x2, #8
  bl main
  mov x8, #94
  svc 0
"""
work = tempfile.mkdtemp(prefix="pl-")
bad = 0
total = 0


def run(cmd, t=120):
    try:
        p = subprocess.run(cmd, cwd=work, capture_output=True, timeout=t)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return "timeout", b"", b""


def check(name, ok, why=""):
    global bad, total
    total += 1
    if not ok:
        bad += 1
    print(f"{name}: {'ok' if ok else 'FAIL ' + why[-900:]}")


def text(r):
    return (r[1] + r[2]).decode(errors="replace")


def must(cmd):
    r = run(cmd)
    if r[0] != 0:
        sys.exit(f"setup failed: {cmd}: {text(r)}")
    return r


def symbols(path):
    return sorted(must([PRE + "nm", "-g", path])[1].decode().split("\n"))


def read(path):
    with open(os.path.join(work, path), "rb") as f:
        return f.read()


def segments_apart(name, path):
    """no two loaded segments may touch the same 16 KiB page: emulation allows it, Linux does not"""
    out = must([PRE + "readelf", "-lW", path])[1].decode()
    spans = []
    for line in out.split("\n"):
        f = line.split()
        if f and f[0] == "LOAD":
            off, addr, filesz, memsz = int(f[1], 16), int(f[2], 16), int(f[4], 16), int(f[5], 16)
            spans.append((addr, addr + memsz, off % 65536 == addr % 65536 and filesz <= memsz))
    shared = [(hex(a[0]), hex(b[0])) for a, b in zip(spans, spans[1:]) if (a[1] - 1) // 16384 >= b[0] // 16384]
    check(f"{name} segments", bool(spans) and not shared and all(s[2] for s in spans), f"shared pages {shared}")


def both(name, script, objs):
    """link with GNU ld and with plinker; the flat images and symbol lists must be equal"""
    r = run([PRE + "ld", "-T", script, "--build-id=none", "-o", f"{name}.ref", *objs])
    if r[0] != 0:
        check(name, False, "GNU ld failed: " + text(r))
        return False
    must([PRE + "objcopy", "-O", "binary", f"{name}.ref", f"{name}.refbin"])
    r = run([*EMU, PL, "-T", script, "-o", f"{name}.elf", "--binary", f"{name}.bin", *objs])
    if r[0] != 0:
        check(name, False, "plinker failed: " + text(r))
        return False
    a, b = read(f"{name}.refbin"), read(f"{name}.bin")
    first = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), None)
    sa, sb = symbols(f"{name}.ref"), symbols(f"{name}.elf")
    ok = a == b and sa == sb
    check(name, ok, f"sizes {len(a)}/{len(b)} first difference {first} symbols only in ld {sorted(set(sa) - set(sb))[:5]} only in plinker {sorted(set(sb) - set(sa))[:5]}")
    segments_apart(name, f"{name}.elf")
    return ok


open(work + "/start.s", "w").write(START)
must([PRE + "as", "start.s", "-o", "start.o"])
programs = {}
for src in sorted(glob.glob(HERE + "/*.c")):
    # 008_multi_a.c and 008_multi_b.c are one program
    name = os.path.basename(src)[:-2]
    if name.endswith(("_a", "_b", "_c")):
        name = name[:-2]
    programs.setdefault(name, []).append(src)
if not programs:
    sys.exit("no test programs found")
for base, srcs in programs.items():
    objs = []
    for src in srcs:
        obj = os.path.basename(src)[:-2] + ".o"
        must([*EMU, CC1, "-I", HERE, "-c", src, "-o", obj])
        objs.append(obj)
    must([PRE + "gcc", "-O0", "-fwrapv", "-ffreestanding", "-nostdlib", "-static", "-fno-builtin", "-fno-stack-protector", "-w",
          "-I", HERE, "start.o", *srcs, "-Wl,-e,_start", "-o", base + ".want"])
    want = run([*EMU, f"./{base}.want"], 30)
    for kind in ("user", "kernel"):
        if not both(f"{base}-{kind}", f"{ROOT}/plinker/{kind}.ld", ["start.o", *objs, *PS]):
            continue
        if kind == "user":
            got = run([*EMU, f"./{base}-user.elf"], 30)
            check(f"{base} runs", got[0] == want[0] and got[1] == want[1], f"exit {got[0]} want {want[0]}")

# a .bss that is empty in every input after .data of an odd size
open(work + "/odd_data.c", "w").write("char d[3] = {1, 2, 3}; int _start(void) { return d[0]; }\n")
must([*EMU, CC1, "-c", "odd_data.c", "-o", "odd_data.o"])
both("empty_bss", ROOT + "/plinker/user.ld", ["odd_data.o"])

# .bss followed by initialised data in one page: the gap must be zeros in the file
open(work + "/mixed.s", "w").write('.section .head.text,"ax"\n.global _start\n_start:\n  adrp x1, z\n  add x1, x1, :lo12:z\n  ldr x2, [x1]\n'
                                   '  adrp x1, v\n  add x1, x1, :lo12:v\n  ldr x0, [x1]\n  add x0, x0, x2\n  mov x8, #94\n  svc 0\n'
                                   '.section .bss,"aw",%nobits\nz: .skip 100000\n.section .late,"aw"\nv: .quad 42\n')
must([PRE + "as", "mixed.s", "-o", "mixed.o"])
open(work + "/mixed.ld", "w").write("ENTRY(_start) SECTIONS { . = 0x400000; .head.text : { *(.head.text) } . = ALIGN(0x10000);\n"
                                    ".bss : { *(.bss) } .late : { *(.late) } /DISCARD/ : { *(.text) *(.data) } }\n")
r = run([*EMU, PL, "-T", "mixed.ld", "-o", "mixed.elf", "mixed.o"])
check("data after bss links", r[0] == 0, text(r))
if r[0] == 0:
    segments_apart("data after bss", "mixed.elf")
    check("data after bss runs", run([*EMU, "./mixed.elf"], 30)[0] == 42, "wrong value or crash")

# refusals: each must stop with its message and leave no output behind
open(work + "/one.c", "w").write("int f(void) { return 1; }\n")
open(work + "/main.c", "w").write("int missing(void); int main(void) { return missing(); }\n")
open(work + "/ok.c", "w").write("int _start(void) { return 0; }\n")
for n in ("one", "main", "ok"):
    must([*EMU, CC1, "-c", n + ".c", "-o", n + ".o"])
open(work + "/odd.s", "w").write('.section .odd,"ax"\n  ret\n')
must([PRE + "as", "odd.s", "-o", "odd.o"])
user = open(ROOT + "/plinker/user.ld").read()


def refuse(name, message, script, objs):
    open(f"{work}/{name}.ld", "w").write(script)
    r = run([*EMU, PL, "-T", f"{name}.ld", "-o", f"{name}.out", "--binary", f"{name}.outbin", *objs])
    left = os.path.exists(f"{work}/{name}.out") or os.path.exists(f"{work}/{name}.outbin")
    check("refuses " + name, r[0] == 1 and message in text(r) and not left, f"rc={r[0]} {text(r)} left={left}")


refuse("undefined", "undefined symbol", user, ["start.o", "main.o"])
refuse("twice", "symbol defined twice", user, ["ok.o", "ok.o"])
refuse("orphan", "does not place a section", user, ["ok.o", "odd.o"])
refuse("no_entry_symbol", "entry symbol is not defined", user, ["one.o"])
refuse("no_entry_line", "no ENTRY", user.replace("ENTRY(_start)", ""), ["ok.o"])
refuse("unknown_command", "unsupported script command", "MEMORY { }\n" + user, ["ok.o"])
refuse("unknown_text", "expected = or :", user.replace("_end = .;", "PROVIDE(_end = .);"), ["ok.o"])
open(work + "/data.c", "w").write("int d = 5; int _start(void) { return d; }\n")
must([*EMU, CC1, "-c", "data.c", "-o", "data.o"])
refuse("shared_page", "share a page", user.replace(". = ALIGN(0x10000);", ""), ["data.o"])
refuse("open_comment", "comment is not closed", user + "/* x", ["ok.o"])
refuse("bad_align", "power of two", user.replace("ALIGN(16)", "ALIGN(3)"), ["ok.o"])
open(work + "/junk.bin", "wb").write(b"x" * 200)
refuse("not_an_object", "not a 64-bit little-endian ELF", user, ["ok.o", "junk.bin"])
open(work + "/cut.bin", "wb").write(read("ok.o")[:200])
refuse("cut_object", "damaged", user, ["cut.bin"])
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
