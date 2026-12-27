#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Floating point in proar_cc1 (with psembly), against aarch64 gcc bit for bit.
usage: fp_test.py [--seeds N]
PROAR_BUILD holds proar_cc1, proar_blklink, include/ and psembly/*.o.
Every program must start and end normally; a case that should stop must stop with its message."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FP = HERE + "/fp"
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")
CC1 = BUILD + "/proar_cc1"
PS = [BUILD + f"/psembly/{n}.o" for n in ("pfp_double", "pfp_float", "pfp_convert", "pfp_varargs")]
START = """.text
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
# no fused multiply-add: psembly rounds after every operation, as written
REF = [GCC, "-O0", "-fwrapv", "-ffreestanding", "-nostdlib", "-static", "-fno-builtin",
       "-fno-stack-protector", "-ffp-contract=off", "-w", "-I", FP, "-I", HERE]
seeds = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 3
work = tempfile.mkdtemp(prefix="fp-")
open(work + "/start.S", "w").write(START)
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


def build(name, compilers, sources, how):
    """compile each source with 'cc1' or 'gcc', then link; returns the program or None"""
    objs = []
    for who, src in zip(compilers, sources):
        obj = f"{name}-{len(objs)}-{who}.o"
        if who == "cc1":
            rc, out, err = run([*EMU, CC1, "-I", FP, "-I", HERE, "-c", src, "-o", obj])
        else:
            rc, out, err = run([GCC, "-O2", "-fwrapv", "-ffreestanding", "-fno-builtin", "-fno-stack-protector", "-fno-pic",
                                "-ffp-contract=off", "-w", "-I", FP, "-I", HERE, "-c", src, "-o", obj])
        if rc != 0:
            check(name, False, f"{who} failed: " + (out + err).decode(errors="replace"))
            return None
        objs.append(obj)
    exe = f"./{name}-{how}"
    if how == "gnuld":
        rc, out, err = run([GCC, "-nostdlib", "-static", "start.S"] + objs + PS + ["-o", exe])
    else:
        rc, out, err = run([*EMU, BUILD + "/proar_blklink", "-o", exe] + objs + PS)
    if rc != 0:
        check(name, False, "link failed: " + (out + err).decode(errors="replace"))
        return None
    return exe


def compare(name, sources, mixes):
    rc, out, err = run(REF + ["start.S"] + sources + ["-o", f"{name}-ref"])
    if rc != 0:
        return check(name, False, "reference build failed: " + err.decode())
    want = run([*EMU, f"./{name}-ref"], 30)
    if want[0] != 0 or not want[1]:
        return check(name, False, f"the reference program did not run cleanly: {want[0]}")
    for how, compilers in mixes:
        label = f"{name} [{'+'.join(compilers)}, {how}]"
        exe = build(name + "-" + "".join(compilers), compilers, sources, how)
        if exe is None:
            continue
        got = run([*EMU, exe], 30)
        if got[0] == want[0] and got[1] == want[1]:
            check(label, True)
            continue
        g = got[1].decode(errors="replace").split("\n")
        w = want[1].decode(errors="replace").split("\n")
        diff = [i for i in range(min(len(g), len(w))) if g[i] != w[i]]
        where = f"first diff at output line {diff[0] + 1}: got {g[diff[0]]} want {w[diff[0]]}" if diff else f"{len(g)} lines, want {len(w)}"
        check(label, False, f"exit {got[0]}; {where}")


# ---- psembly: the assembler against GNU as, byte for byte ----
ASM = BUILD + "/proar_psembly"
ROOT = os.path.dirname(os.path.dirname(HERE))
PRE = GCC[:-3]
for f in ("pfp_double", "pfp_float", "pfp_convert", "pfp_varargs"):
    src = f"{ROOT}/psembly/{f}.s"
    a = run([*EMU, ASM, "-o", f"{f}.our.o", src])
    b = run([PRE + "as", "-o", f"{f}.gas.o", src])
    if a[0] != 0 or b[0] != 0:
        check("psembly " + f, False, (a[1] + a[2] + b[1] + b[2]).decode(errors="replace"))
        continue
    same = True
    for who in ("our", "gas"):
        run([PRE + "objcopy", "-O", "binary", "--only-section=.text", f"{f}.{who}.o", f"{f}.{who}.bin"])
    with open(f"{work}/{f}.our.bin", "rb") as x, open(f"{work}/{f}.gas.bin", "rb") as y:
        one_text, two_text = x.read(), y.read()
    names = []
    for who in ("our", "gas"):
        out = run([PRE + "nm", "-S", "-g", f"{f}.{who}.o"])[1].decode()
        names.append(sorted(out.split("\n")))
    check("psembly " + f, len(one_text) > 0 and one_text == two_text and names[0] == names[1],
          f"text {len(one_text)}/{len(two_text)} symbols {set(names[0]) ^ set(names[1])}")
# the first line decides where the reader first looks: it must not look before the file
for name, source in (("empty file", ""), ("blank first line", "\n  ret\n"), ("comment first line", "// c\n  ret\n"),
                     ("spaces only", "   \n"), ("no final newline", ".text\n  ret")):
    with open(work + "/edge.s", "w") as h:
        h.write(source)
    a = run([*EMU, ASM, "-o", "edge.our.o", "edge.s"])
    b = run([PRE + "as", "-o", "edge.gas.o", "edge.s"])
    for who in ("our", "gas"):
        run([PRE + "objcopy", "-O", "binary", "--only-section=.text", f"edge.{who}.o", f"edge.{who}.bin"])
    same = a[0] == 0 and b[0] == 0
    if same:
        with open(work + "/edge.our.bin", "rb") as x, open(work + "/edge.gas.bin", "rb") as y:
            same = x.read() == y.read()
    check("psembly " + name, same, f"rc={a[0]} {(a[1] + a[2]).decode(errors='replace')}")
for name, message, line, flags in (("unknown instruction", "instruction is not supported", "  madd x0, x1, x2, x3", []),
                                   ("float in a kernel object", "general-regs-only", "  fadd d0, d0, d1", ["--general-regs-only"])):
    open(work + "/bad.s", "w").write(".text\n" + line + "\n")
    r = run([*EMU, ASM, *flags, "-o", "bad.o", "bad.s"])
    text = (r[1] + r[2]).decode(errors="replace")
    check("psembly refuses " + name, r[0] != 0 and message in text and not os.path.exists(work + "/bad.o"), f"rc={r[0]} {text}")

one = [("gnuld", ["cc1"]), ("blklink", ["cc1"])]
compare("arith", [FP + "/001_arith.c"], one)
compare("abi", [FP + "/abi_a.c", FP + "/abi_b.c"],
        [("gnuld", ["cc1", "cc1"]), ("gnuld", ["cc1", "gcc"]), ("gnuld", ["gcc", "cc1"]), ("blklink", ["cc1", "cc1"])])
for seed in range(seeds):
    src = f"{work}/lits{seed}.c"
    rc, out, err = run([sys.executable, "-I", FP + "/lits.py", str(seed), "400", src])
    if rc != 0:
        check(f"literals seed {seed}", False, err.decode())
        continue
    compare(f"lits{seed}", [src], one[:1])

for line in open(FP + "/refuse.txt"):
    if line.startswith("#") or not line.strip():
        continue
    name, message, source, *flags = line.rstrip("\n").split("|")
    open(f"{work}/{name}.c", "w").write(source.replace("\\n", "\n") + "\n")
    rc, out, err = run([*EMU, CC1, *flags, "-c", f"{name}.c", "-o", f"{name}.o"])
    text = (out + err).decode(errors="replace")
    check("refuses " + name, rc == 1 and message in text and not os.path.exists(f"{work}/{name}.o"), f"rc={rc} {text}")

# -mgeneral-regs-only still builds integer code, variadic functions included, and touches no q register
open(work + "/kern.c", "w").write("#include <stdarg.h>\nstatic int add(int n, ...) { va_list a; va_start(a, n); int s = 0; while (n--) s += va_arg(a, int); return s; }\n"
                                  "int main(void) { return add(10, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10) == 55 ? 7 : 1; }\n")
rc, out, err = run([*EMU, CC1, "-mgeneral-regs-only", "-I", BUILD + "/include", "kern.c", "-o", "kern"])
got = run([*EMU, "./kern"], 30) if rc == 0 else (None, b"", err)
dis = run(["aarch64-linux-gnu-objdump", "-d", "kern"])[1].decode(errors="replace")
uses_fp = any(f"\t{r}" in dis or f" {r}," in dis for r in ("q0", "d0", "s0"))
check("general-regs-only program", rc == 0 and got[0] == 7 and not uses_fp, f"rc={rc} run={got[0]} fp={uses_fp}")
# and the compiler's own link step finds psembly by itself
open(work + "/drv.c", "w").write("int main(void) { volatile double x = 6.5; return (int)(x * 2.0) == 13 ? 7 : 1; }\n")
rc, out, err = run([*EMU, CC1, "drv.c", "-o", "drv"])
got = run([*EMU, "./drv"], 30) if rc == 0 else (None, b"", err)
check("driver links psembly", rc == 0 and got[0] == 7, f"rc={rc} run={got[0]} {err.decode(errors='replace')}")
print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
