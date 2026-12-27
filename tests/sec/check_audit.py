#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Exit status of the two auditors: 0 passed, 1 a check failed, 2 not checked.

usage: check_audit.py PROAR_SEC PROAR_SEPOLICY_CHECK     (PROAR_EMU for qemu,
PROAR_GCC for the AArch64 compiler)
"""
import os, shutil, subprocess, sys, tempfile

EMU = os.environ.get("PROAR_EMU", "").split()
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc" if EMU else "gcc")
SEC, POL = (os.path.abspath(p) for p in sys.argv[1:3])
W = tempfile.mkdtemp()
bad = 0
count = 0


def expect(what, tool, code, name):
    global bad, count
    count += 1
    r = subprocess.run(EMU + [tool, name], cwd=W, capture_output=True, text=True, timeout=60)
    if r.returncode != code:
        bad += 1
        print(f"FAIL {what}: exit {r.returncode}, wanted {code}\n     {(r.stdout + r.stderr)[-500:]!r}")


def put(name, data):
    with open(os.path.join(W, name), "wb") as f:
        f.write(data)


put("m.c", b"int main(void){return 0;}\n")
put("s.c", b"void _start(void){for(;;);}\n")
for name, args in (("plain", ["m.c"]), ("execstack", ["-Wl,-z,execstack", "m.c"]),
                   ("wx", ["-nostdlib", "-Wl,-N", "s.c"])):
    subprocess.run([GCC, "-static", "-O1", "-o", name, *args], cwd=W, check=True, capture_output=True)
elf = open(os.path.join(W, "plain"), "rb").read()
put("text", b"not a program\n" * 10)
put("short", elf[:40])
put("x86", elf[:18] + (62).to_bytes(2, "little") + elf[20:])
put("hugeph", elf[:54] + b"\xff\xff" + elf[56:])
put("cut", elf[:80])
expect("hardened program", SEC, 0, "plain")
expect("executable stack", SEC, 1, "execstack")
expect("writable and executable segment", SEC, 1, "wx")
for name in ("text", "short", "x86", "hugeph", "cut", "missing"):
    expect(f"audit of {name}", SEC, 2, name)

clean = b"# policy\nallow a b:file { read };\nneverallow a c:file *;\n"
for what, code, text in (
        ("clean policy", 0, clean),
        ("wildcard allow", 1, clean + b"allow a b:file *;\n"),
        ("wildcard without a last newline", 1, clean + b"allow a b:file *;"),
        ("indented wildcard", 1, clean + b"  \tallow a b:file *;\n"),
        ("wildcard at the end of a rule over lines", 1, clean + b"allow a b:file {\n    read\n    *\n};\n"),
        ("wildcard target", 1, clean + b"allow a *:file read;\n"),
        ("wildcard after another statement", 1, clean + b"type t; allow a b:file *;\n"),
        ("wildcard inside a macro", 1, clean + b"userdebug_or_eng(`allow a b:file *;')\n"),
        ("macro without a semicolon first", 1, clean + b"init_daemon_domain(a)\nallow a b:file *;\n"),
        ("permissive inside a macro", 1, clean + b"userdebug_or_eng(`permissive su;')\n"),
        ("stars only in comments and neverallow", 0, b"# allow * *:* *;\nallow a b:c d; # not *\nneverallow * *:file\n    *;\n"),
        ("permissive domain", 1, clean + b"permissive su;\n"),
        ("permissive without a last newline", 1, b"permissive su;"),
        ("line too long to read", 2, clean + b"allow " + b"a" * 600 + b" b:file *;\n")):
    put("p.te", text)
    expect(what, POL, code, "p.te")
expect("missing policy", POL, 2, "nothing")

shutil.rmtree(W, ignore_errors=True)
print(f"AUDIT {'OK' if bad == 0 else 'FAILED'} checks={count} bad={bad}")
sys.exit(1 if bad else 0)
