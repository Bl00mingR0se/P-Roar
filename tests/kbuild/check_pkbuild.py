#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Compare proar_pkbuild with GNU make on every folder of a configured kernel.
usage: check_pkbuild.py KERNELTREE PKBUILD [--runner CMD]

KERNELTREE needs include/config/auto.conf, and the environment must be the one
kbuild would give (srctree, SRCARCH, CC and so on). Both programs read the same
script, which runs the kernel's own scripts/Makefile.build for one folder. The
folders are found from make's answers, starting at the top. Every folder's
output has to match byte for byte, and proar_pkbuild's own --walk has to visit
the same folders and print the same lists."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", "tools", "proar_pkbuild_dir.mk")


def run(cmd, tree):
    return subprocess.run(cmd, cwd=tree, capture_output=True, timeout=600)


def main():
    args = sys.argv[1:]
    runner = []
    if "--runner" in args:
        at = args.index("--runner")
        runner = args[at + 1].split()
        del args[at:at + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    tree, tool = os.path.abspath(args[0]), runner + [os.path.abspath(args[1])]
    make = ["make", "-rR", "--no-print-directory"]
    folders, index, bad, expected, objects = ["."], 0, [], {}, 0
    while index < len(folders):
        folder = folders[index]
        index += 1
        rest = ["-f", SCRIPT, "D=" + folder]
        real = run(make + rest + ["__pk"], tree)
        if real.returncode:
            sys.exit(f"make itself failed in {folder}:\n{real.stderr.decode()[-2000:]}")
        # make ends with a note that the goal needs nothing doing
        lines = [l for l in real.stdout.split(b"\n") if l and not l.startswith(b"make: ")]
        want = b"".join(l + b"\n" for l in lines)
        # the program has to start and end cleanly, not merely print the same
        ours = run(tool + rest, tree)
        if ours.returncode != 0 or ours.stdout != want:
            bad.append((folder, ours, want))
        expected[folder] = want
        for line in want.decode().splitlines():
            if line.startswith("subdir-ym:"):
                for sub in line.split()[1:]:
                    if sub not in folders:
                        folders.append(sub)
            if line.startswith(("real-obj-y:", "lib-y:")):
                objects += sum(w.endswith(".o") for w in line.split()[1:])
    for folder, ours, want in bad[:10]:
        got, wanted = ours.stdout.decode(errors="replace").splitlines(), want.decode().splitlines()
        print(f"DIFF in {folder} (exit {ours.returncode}) {ours.stderr.decode(errors='replace')[-300:]}")
        for i in range(max(len(got), len(wanted))):
            g = got[i] if i < len(got) else "(nothing)"
            w = wanted[i] if i < len(wanted) else "(nothing)"
            if g != w:
                print(f"  make: {w[:300]}\n  ours: {g[:300]}")
                break
    print(f"{len(folders) - len(bad)} of {len(folders)} folders match make; "
          f"{objects} objects in the build lists")
    with tempfile.TemporaryDirectory() as scratch:
        out = os.path.join(scratch, "build.kmf")
        walked = run(tool + ["--walk", out, "-f", SCRIPT], tree)
        whole = b"".join(b"folder " + f.encode() + b"\n" + expected[f] for f in folders)
        same = walked.returncode == 0 and open(out, "rb").read() == whole
    print("--walk " + ("matches" if same else f"DIFFERS (exit {walked.returncode}) "
                       + walked.stderr.decode(errors="replace")[-500:]))
    # fewer than this means the walk or the script broke, not that all is well
    if bad or not same or len(folders) < 500 or objects < 2000:
        sys.exit(1)


if __name__ == "__main__":
    main()
