#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Run the DEX files that check_dex_writer.py --keep saved on the Android
device or emulator adb is connected to. ART must load, verify and run each
one: it has to end with status 0 and print exactly what is expected.

usage: run_dex_on_android.py DIR
"""
import glob
import os
import subprocess
import sys


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, text=True, timeout=300)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    files = sorted(p for p in glob.glob(os.path.join(sys.argv[1], "*.dex")) if not p.endswith(".driver.dex"))
    if not files:
        sys.exit("DEX ON ANDROID FAIL: no .dex files to run")
    bad = 0
    for path in files:
        stem = path[:-4]
        name = os.path.basename(stem)
        main_class = open(stem + ".main").read().strip()
        expected = open(stem + ".expected").read()
        remote = f"/data/local/tmp/{name}.dex"
        push = adb("push", path, remote)
        if push.returncode:
            sys.exit(f"DEX ON ANDROID FAIL: cannot copy {name}: {push.stderr}")
        cp = remote
        if os.path.exists(stem + ".driver.dex"):
            driver = f"/data/local/tmp/{name}.driver.dex"
            push = adb("push", stem + ".driver.dex", driver)
            if push.returncode:
                sys.exit(f"DEX ON ANDROID FAIL: cannot copy the driver of {name}: {push.stderr}")
            cp = f"{remote}:{driver}"
        r = adb("shell", f"dalvikvm -Xverify:all -cp {cp} {main_class}")
        got = r.stdout.replace("\r\n", "\n")
        if r.returncode or got != expected:
            bad += 1
            print(f"  FAIL {name}: status {r.returncode}, printed {got!r}, expected {expected!r}\n{r.stderr[-800:]}")
            print(adb("logcat", "-d", "-s", "dalvikvm", "art").stdout[-2000:])
        else:
            print(f"  ok   {name}: {main_class} ran and printed {got!r}")
    if bad:
        sys.exit(f"DEX ON ANDROID FAIL: {bad} of {len(files)}")
    print(f"DEX ON ANDROID OK: {len(files)} files ran")


if __name__ == "__main__":
    main()
