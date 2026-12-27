#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""proar_java and proar_dex, the two tools that still stand on a drop-in.
usage: check_dropins.py BINDIR SUFFIX [--runner CMD] [--fetch]
--fetch also downloads the real D8 (needs dl.google.com) and makes a DEX file."""
import os, shutil, stat, subprocess, sys, tempfile


def main():
    args = sys.argv[1:]
    runner, fetch = [], "--fetch" in args
    if fetch:
        args.remove("--fetch")
    if "--runner" in args:
        at = args.index("--runner")
        runner = args[at + 1].split()
        del args[at:at + 2]
    bindir, suffix = args
    failed = []

    def expect(name, good, got=None):
        if not good:
            failed.append(name)
            print("FAIL", name, "" if got is None else (got.returncode, got.stderr[-600:]))

    with tempfile.TemporaryDirectory() as t:
        tools = os.path.join(t, "bin")
        os.mkdir(tools)
        for tool in ("proar_java", "proar_dex", "proar_unpack"):
            shutil.copy(os.path.join(bindir, tool + suffix), os.path.join(tools, tool + ".elf"))
            os.chmod(os.path.join(tools, tool + ".elf"), 0o755)
        # under an emulator a tool cannot start another directly, so a script does
        script = os.path.join(tools, "proar_unpack")
        with open(script, "w") as f:
            f.write('#!/bin/sh\nexec %s "%s.elf" "$@"\n' % (" ".join(runner), script))
        os.chmod(script, 0o755)

        def run(tool, *a, **env):
            e = dict(os.environ, **env)
            return subprocess.run(runner + [os.path.join(tools, tool + ".elf")] + list(a),
                                  capture_output=True, timeout=600, cwd=t, env=e)

        os.mkdir(os.path.join(t, "out"))
        with open(os.path.join(t, "Hello.java"), "w") as f:
            f.write('public class Hello { public static void main(String[] a) { System.out.println("hi"); } }\n')
        got = run("proar_java", "--release", "11", "-d", "out", "Hello.java")
        expect("javac compiles", got.returncode == 0 and os.path.exists(os.path.join(t, "out", "Hello.class")), got)
        expect("javac says it is a drop-in", b"drop-in javac" in got.stderr, got)
        with open(os.path.join(t, "Bad.java"), "w") as f:
            f.write("class Bad { int x = ; }\n")
        got = run("proar_java", "-d", "out", "Bad.java")
        expect("a javac error comes through", got.returncode != 0 and b"Bad.java" in got.stderr, got)

        # a jar that is not the pinned one is never run
        drop = os.path.join(t, "wrong")
        os.mkdir(drop)
        with open(os.path.join(drop, "r8-9.1.57.jar"), "wb") as f:
            f.write(b"not D8")
        got = run("proar_dex", "--version", PROAR_DROPINS=drop)
        expect("a wrong jar is refused", got.returncode == 1 and b"wrong SHA-256" in got.stderr, got)

        # a download that is not the pinned file is deleted
        fake, drop = os.path.join(t, "fake"), os.path.join(t, "empty")
        os.mkdir(fake)
        os.mkdir(drop)
        curl = os.path.join(fake, "curl")
        with open(curl, "w") as f:
            f.write('#!/bin/sh\necho "not D8" > "$3"\n')
        os.chmod(curl, 0o755)
        got = run("proar_dex", "--version", PROAR_DROPINS=drop, PATH=fake + os.pathsep + os.environ["PATH"])
        expect("a wrong download is refused", got.returncode == 1 and b"wrong SHA-256" in got.stderr, got)
        expect("and nothing is left", os.listdir(drop) == [])

        if fetch:
            drop = os.path.join(t, "real")
            os.mkdir(drop)
            os.mkdir(os.path.join(t, "dex"))
            got = run("proar_dex", "--min-api", "24", "--output", "dex", "out/Hello.class", PROAR_DROPINS=drop)
            dex = os.path.join(t, "dex", "classes.dex")
            made = os.path.exists(dex) and open(dex, "rb").read()
            expect("D8 fetched, checked and run",
                   got.returncode == 0 and bool(made) and made[:4] == b"dex\n" and b"LHello;" in made, got)
    if failed:
        sys.exit(1)
    print("drop-ins: javac and the pinned D8 %s" % ("both ran" if fetch else "checked, D8 not fetched here"))


if __name__ == "__main__":
    main()
