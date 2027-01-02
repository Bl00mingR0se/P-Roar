#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_jc --build: own compiler first, javac only for refused files.

Every case checks the exit status and the messages, and the class files that
come out are run, so a build that did nothing cannot pass. A crash in proar_jc
must stop the build; it must never be handed to javac.

usage: check_jc_build.py INQ_DRIVER      (driver may carry flags)
Set PROAR_EMU=qemu-aarch64 to run the ARM64 binary on another CPU.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
ENV = {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")}
EMU = os.environ.get("PROAR_EMU", "").split()
JAVA = shutil.which("java")
bad = []


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=ENV, timeout=600, **kw)


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        bad.append(name)
        print(detail[-2000:])


def compile_jc(driver, src_text, tmp, name):
    inq = os.path.join(tmp, name + ".inq")
    out = os.path.join(tmp, name)
    open(inq, "w", encoding="utf-8").write(src_text)
    parts = driver.split()
    exe = os.path.abspath(parts[0])
    r = run([exe] + parts[1:] + [inq, out], cwd=os.path.dirname(exe))
    if r.returncode != 0:
        sys.exit(f"FAIL: compiling {name}.inq failed:\n{r.stdout}\n{r.stderr}")
    os.chmod(out, 0o755)
    return out


def write(path, text, mode=None):
    open(path, "w", newline="").write(text)
    if mode:
        os.chmod(path, mode)
    return path


def main():
    if not JAVA:
        sys.exit("FAIL: java not found in PATH")
    driver = sys.argv[1]
    src = open(os.path.join(ROOT, "tools", "proar_jc.inq"), encoding="utf-8").read()
    with tempfile.TemporaryDirectory() as tmp:
        jc = compile_jc(driver, src, tmp, "jc")
        os.chdir(tmp)
        log = os.path.join(tmp, "fetched.log")
        fetch = write("fetch.sh", "#!/bin/sh\n"
                      f"echo fetched >> '{log}'\n"
                      'mkdir -p "$1"\n'
                      f"printf '#!/bin/sh\\nexec \"{JAVA}\" \"$@\"\\n' > \"$1/javac-run\"\n"
                      'chmod +x "$1/javac-run"\n', 0o755)
        fetch = os.path.abspath(fetch)
        own = [write(f"A{i}.java", f"public class A{i} {{ static int f(int x) {{ return x * 3 + {i}; }} }}\n") for i in range(4)]
        other = [write(f"B{i}.java", f"public class B{i} {{ static int f(String s) {{ return s.length() + A{i}.f({i}); }} }}\n") for i in range(2)]

        def build(out, files, *flags, binary=jc, core="core"):
            return run(EMU + [binary, "--build", out, "--core", core] + list(flags) + files)

        def fetches():
            return len(open(log).readlines()) if os.path.exists(log) else 0

        r = build("o1", own, "--fetch", fetch)
        check("files proar_jc accepts never start java",
              r.returncode == 0 and "built 4 of 4" in r.stderr and "java was not started" in r.stderr
              and fetches() == 0 and len(os.listdir("o1")) == 4, r.stderr)

        r = build("o2", own + other, "--fetch", fetch)
        check("refused files, and only those, go to javac",
              r.returncode == 0 and "built 4 of 6" in r.stderr and "javac built 2 files" in r.stderr
              and fetches() == 1, r.stderr)
        write("Use.java", "public class Use { public static void main(String[] a) {"
              " System.out.println(B0.f(\"ab\") + B1.f(\"abc\") + A2.f(5) + A3.f(7)); } }\n")
        os.makedirs("u")
        c = run(["core/javac-run", "-m", "jdk.compiler/com.sun.tools.javac.Main",
                 "-cp", "o2", "-d", "u", "Use.java"])
        j = run([JAVA, "-cp", "u:o2", "Use"])
        want = str((2 + 0) + (3 + 4) + 17 + 24)
        check("classes from both compilers run together", c.returncode == 0 and j.returncode == 0 and j.stdout.strip() == want,
              c.stderr + j.stdout + j.stderr)

        r = build("o3", other[:1] + own, "--fetch", fetch)
        check("java that is already there is not fetched again", r.returncode == 0 and fetches() == 1, r.stderr)

        r = build("o4", [write("Bad.java", "public class Bad { int f( { }\n")], "--fetch", fetch)
        check("a real Java error fails the build", r.returncode != 0 and "Bad.java:1: error" in r.stderr, r.stderr)

        r = build("o5", own, "--fetch", fetch, "--java-only")
        check("--java-only sends everything to javac",
              r.returncode == 0 and "built 0 of 4" in r.stderr and "javac built 4 files" in r.stderr, r.stderr)

        r = build("o6", other, core="nowhere")
        check("no java and no --fetch is an error", r.returncode != 0 and "no Java in" in r.stderr, r.stderr)

        failing = os.path.abspath(write("failfetch.sh", "#!/bin/sh\nexit 7\n", 0o755))
        r = build("o7", other, "--fetch", failing, core="nowhere2")
        check("a failed fetch fails the build", r.returncode != 0 and "fetching Java failed (code 7)" in r.stderr, r.stderr)

        marker = "fun jc_one(boot, in_path, out_dir):\n"
        if marker not in src:
            sys.exit("FAIL: jc_one not found, cannot build the crashing copy")
        crash = compile_jc(driver, src.replace(marker, marker + '   if j_same(in_path, "Crash.java") != 0:\n      boom = load8(0)\n'), tmp, "jc_crash")
        before = fetches()
        r = build("o8", [write("Crash.java", "public class Crash {}\n")], "--fetch", fetch, binary=crash, core="core2")
        check("a crash in proar_jc stops the build, no javac",
              r.returncode != 0 and "proar_jc crashed" in r.stderr and "javac built" not in r.stderr
              and fetches() == before and not os.path.exists("o8/Crash.class"), r.stderr)

    if bad:
        sys.exit(f"FAIL: {len(bad)} of the --build checks")
    print("JC BUILD CHECK OK")


if __name__ == "__main__":
    main()
