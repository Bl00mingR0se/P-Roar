#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests the command lines of proar_fetch, ptool_pack, proar_mod, proar_stage.

Every case checks the exit status, the message and what is on disk afterwards,
so a tool that does nothing cannot pass.

usage: check_glue.py INQ_DRIVER      (driver may carry flags)
Set PROAR_EMU=qemu-aarch64 to run the ARM64 binaries on another CPU.
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
EMU = os.environ.get("PROAR_EMU", "").split()
TOOLS = ["proar_fetch", "ptool_pack", "proar_mod", "proar_stage", "proar_unpack"]
bad = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        bad.append(name)
        print(str(detail)[-2000:])


def build(driver, tool, out):
    parts = driver.split()
    exe = os.path.abspath(parts[0])
    src = os.path.join(ROOT, "tools", tool + ".inq")
    inq = os.path.join(out, tool + ".inq")
    binary = os.path.join(out, tool)
    open(inq, "wb").write(open(src, "rb").read())
    r = subprocess.run([exe] + parts[1:] + [inq, binary], cwd=os.path.dirname(exe),
                       capture_output=True, text=True, timeout=900)
    # the compiler has reported OK for an empty program before: size proves nothing
    if r.returncode != 0 or not os.path.exists(binary) or " fn=0" in r.stdout:
        sys.exit(f"FAIL: compiling {tool}:\n{r.stdout}\n{r.stderr}")
    os.chmod(binary, 0o755)


def main():
    driver = sys.argv[1]
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = os.path.join(tmp, "bin")
        os.mkdir(bin_dir)
        for t in TOOLS:
            build(driver, t, bin_dir)
        work = os.path.join(tmp, "work")
        os.mkdir(work)
        os.chdir(work)

        # under an emulator a tool cannot start its neighbour by itself
        if EMU:
            for t in TOOLS:
                os.rename(f"{bin_dir}/{t}", f"{bin_dir}/{t}.real")
                open(f"{bin_dir}/{t}", "w").write(f"#!/bin/sh\nexec {' '.join(EMU)} \"{bin_dir}/{t}.real\" \"$@\"\n")
                os.chmod(f"{bin_dir}/{t}", 0o755)

        def run(tool, *args):
            return subprocess.run([f"{bin_dir}/{tool}", *args], capture_output=True, text=True, timeout=120)

        def says(name, r, code, text):
            check(name, r.returncode == code and text in r.stdout + r.stderr,
                  f"exit {r.returncode} out={r.stdout!r} err={r.stderr!r}")

        # proar_fetch
        says("fetch: local path", run("proar_fetch", "-u:."), 0, "local .\n")
        says("fetch: https", run("proar_fetch", "-u:https://h.org/a.zip"), 0, "https https://h.org/a.zip\n")
        says("fetch: git", run("proar_fetch", "-u:git://h/r"), 0, "git git://h/r\n")
        for src in ["-u:http://h/a", "-u:ftp://h/a", "-u:", "-u:https://", "-u:https://h/a b", "x"]:
            says(f"fetch refuses {src!r}", run("proar_fetch", src), 1, "not a source I accept")
        says("fetch: missing path", run("proar_fetch", "-u:nothing-here"), 1, "no such file")
        says("fetch: no argument", run("proar_fetch"), 2, "usage")

        # ptool_pack and proar_mod check
        a, b = b"source text", os.urandom(200000)
        open("a.inq", "wb").write(a)
        open("b.bin", "wb").write(b)
        r = run("ptool_pack", "o.ptool", "1:1:a.inq", "8:2:b.bin")
        says("pack: two entries", r, 0, "")
        d = open("o.ptool", "rb").read() if os.path.exists("o.ptool") else b""
        want = struct.pack("<4sHHII", b"PTO1", 1, 2, 16 + len(a) + len(b), 0) + a + b + \
            struct.pack("<IIII", 1, 1, 16, len(a)) + struct.pack("<IIII", 8, 2, 16 + len(a), len(b))
        check("pack: every byte as the layout says", d == want, f"{len(d)} bytes, want {len(want)}")
        for items, text in [(["1:3:a.inq"], "KIND"), (["0:1:a.inq"], "MODID"), (["junk"], "MODID"),
                            (["1:1:gone"], "cannot open"), (["1:1:a.inq", "1:1:a.inq"], "twice")]:
            says(f"pack refuses {items}", run("ptool_pack", "x.ptool", *items), 1, text)
            check(f"pack leaves nothing for {items}", not os.path.exists("x.ptool") and not os.path.exists("x.ptool.tmp"))
        says("mod check: good file", run("proar_mod", "check", "o.ptool"), 0, "CHECK_OK")
        for name, data in [("cut", d[:-1]), ("magic", b"X" + d[1:]), ("gap", d[:24] + d[25:]), ("short", d[:10])]:
            open(name, "wb").write(data)
            says(f"mod check refuses a {name} file", run("proar_mod", "check", name), 1, "halt")
        says("mod pack runs ptool_pack", run("proar_mod", "pack", "p.ptool", "4:1:a.inq"), 0, "")
        says("mod pack result is good", run("proar_mod", "check", "p.ptool"), 0, "CHECK_OK")

        # proar_mod comp: a stand-in front end records what it was given
        open(f"{bin_dir}/proar", "w").write("#!/bin/sh\necho \"got $*\"\n")
        os.chmod(f"{bin_dir}/proar", 0o755)
        says("mod comp hands the plan to proar", run("proar_mod", "comp", "--apk", "--java,dex,zip,sign=enabled", "-source:app"),
             0, "got -apk -comp -module:manifest, res, java, dex, zip, sign -source:app")
        says("mod comp needs sign", run("proar_mod", "comp", "--apk", "--zip", "-source:app"), 1, "NEED_SIGN")
        for extra, text in [(["--zip,nope"], "unknown module"), (["--zip,sign=no"], "=enabled"), (["-p", "--zip,sign"], "-p is not"),
                            (["--zip,sign", "-secure_os"], "not written"), (["--zip,sign,rust"], "takes only")]:
            says(f"mod comp refuses {extra}", run("proar_mod", "comp", "--apk", *extra, "-source:app"), 1, text)

        # proar_stage: one local item and one download, start to finish
        data = os.urandom(5000)
        digest = hashlib.sha256(data).hexdigest()
        open("local.txt", "w").write("mine")
        open("list", "w").write(f"-u:local.txt\n-u:https://h.org/x/lib.jar?v=1 {digest.upper()}\n")
        says("stage: start", run("proar_stage", "start", "C", "list"), 0, "")
        says("stage: no second start", run("proar_stage", "start", "C", "list"), 1, "already under way")
        says("stage: status", run("proar_stage", "status", "C"), 0, "idle 0 of 2 done")
        says("stage: out of order", run("proar_stage", "compiling", "C"), 1, "needs staged")

        def item(expect, artifact):
            says(f"stage: next {artifact}", run("proar_stage", "next", "C"), 0, expect)

        def finish(artifact):
            says(f"stage: compiling {artifact}", run("proar_stage", "compiling", "C"), 0, "")
            says(f"stage: chunked without {artifact}", run("proar_stage", "chunked", "C", artifact), 1, "no such artifact")
            open(f"C/artifacts/{artifact}", "w").write(artifact)
            says(f"stage: chunked {artifact}", run("proar_stage", "chunked", "C", artifact), 0, "")
            check(f"stage: {artifact} is in assembly only",
                  os.path.exists(f"C/assembly/{artifact}") and not os.path.exists(f"C/artifacts/{artifact}"))
            says(f"stage: drop {artifact}", run("proar_stage", "drop", "C"), 0, "")

        item("local local.txt local.txt", "one")
        says("stage: local staged", run("proar_stage", "staged", "C"), 0, "")
        finish("one")
        check("stage: a local source is kept", os.path.exists("local.txt"))
        item("https https://h.org/x/lib.jar?v=1 C/source/lib.jar", "two")
        says("stage: nothing downloaded yet", run("proar_stage", "staged", "C"), 1, "not there")
        open("C/source/lib.jar", "wb").write(data[:-1])
        says("stage: wrong hash stops", run("proar_stage", "staged", "C"), 1, "does not match")
        check("stage: the bad file is kept", os.path.exists("C/source/lib.jar"))
        says("stage: state is error", run("proar_stage", "status", "C"), 0, "error 1 of 2")
        says("stage: no drop past an error", run("proar_stage", "drop", "C"), 1, "needs chunked")
        says("stage: retry", run("proar_stage", "retry", "C"), 0, "")
        check("stage: retry removes the bad download", not os.path.exists("C/source/lib.jar"))
        item("https https://h.org/x/lib.jar?v=1", "two again")
        open("C/source/lib.jar", "wb").write(data)
        says("stage: right hash", run("proar_stage", "staged", "C"), 0, "")
        finish("two")
        check("stage: the download is deleted", not os.path.exists("C/source/lib.jar"))
        says("stage: all done", run("proar_stage", "next", "C"), 0, "done")
        for line, text in [("-u:https://h/a.jar\n", "SHA-256"), ("-u:git://h/r\n", "whole"), ("-u:http://h/a " + digest + "\n", "not a local"),
                           ("-u:https://h/.x " + digest + "\n", "not allowed"), ("\n", "empty")]:
            open("bad", "w").write(line)
            says(f"stage refuses {line.strip()[:30]!r}", run("proar_stage", "start", "D", "bad"), 1, text)
            check("stage: refused list makes no folder", not os.path.exists("D"))

        # proar_mod clean
        os.mkdir("keep")
        os.symlink(os.path.abspath("keep"), "C/assembly/link")
        open("keep/file", "w").write("x")
        says("clean: only our own folder", run("proar_mod", "clean", "keep"), 1, "did not make")
        says("clean: removes Compile", run("proar_mod", "clean", "C"), 0, "CLEANED")
        check("clean: gone, and the link was not followed", not os.path.exists("C") and os.path.exists("keep/file"))

    print(f"GLUE {'OK' if not bad else 'FAIL'} bad={len(bad)}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
