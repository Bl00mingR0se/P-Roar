#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""A tool with nothing behind it must fail, and say so.
usage: check_stubs.py BINDIR SUFFIX [--runner CMD]"""
import os, subprocess, sys

STUBS = """proar_aidl proar_apex proar_avb proar_dex proar_fetch proar_fs proar_hidl proar_iso
proar_java proar_mod proar_pe proar_pkg proar_proto proar_rust proar_secsign proar_stage ptool_pack""".split()


def main():
    args = sys.argv[1:]
    runner = []
    if "--runner" in args:
        at = args.index("--runner")
        runner = args[at + 1].split()
        del args[at:at + 2]
    bindir, suffix = args
    bad = []
    for tool in STUBS:
        path = os.path.abspath(os.path.join(bindir, tool + suffix))
        got = subprocess.run(runner + [path], capture_output=True, timeout=30)
        want = f"{tool}: not written yet, nothing was done\n".encode()
        if got.returncode != 2 or got.stderr != want or got.stdout:
            bad.append(f"{tool}: exit {got.returncode} {got.stderr!r}")
    for line in bad:
        print(line)
    print(f"{len(STUBS) - len(bad)} of {len(STUBS)} unwritten tools fail and say so")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
