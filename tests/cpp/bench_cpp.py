#!/usr/bin/env python3
"""Speed, size, memory and build time of converted C++ against -O0 and -O2.

usage: bench_cpp.py CONVERTER INQC [--cxx clang++] [--runs 5] [--md FILE]
  CONVERTER  the built proar_cpp2inq
  INQC       a command that compiles: INQC SRC.inq OUT
PROAR_EMU (optional) runs ARM64 binaries; timings are then only relative.

Every build of a program has to start, exit with 0 and print the same output,
or the run fails and its numbers are not reported.
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("converter")
ap.add_argument("inqc")
ap.add_argument("--cxx", default="clang++")
ap.add_argument("--runs", type=int, default=5)
ap.add_argument("--md")
args = ap.parse_args()
CONV = os.path.abspath(args.converter)
INQC = shlex.split(args.inqc)
EMU = shlex.split(os.environ.get("PROAR_EMU", ""))
CXX = shlex.split(args.cxx)


def measure(cmd, cwd, out=None):
    """(exit code, seconds, peak RSS in KB) of one run."""
    with open(out or os.devnull, "wb") as f:
        start = time.perf_counter()
        p = subprocess.Popen(cmd, cwd=cwd, stdout=f)
        _, status, usage = os.wait4(p.pid, 0)
        seconds = time.perf_counter() - start
        p.returncode = os.waitstatus_to_exitcode(status)
    return p.returncode, seconds, usage.ru_maxrss


SUITE = os.environ.get("BENCH_DIR", "bench")


def bench(name, work):
    src = os.path.join(HERE, SUITE, name + ".cpp")
    shutil.copy(src, os.path.join(work, name + ".cpp"))
    builds = {
        "inq": [EMU + [CONV, name + ".cpp", name + ".inq"], INQC + [name + ".inq", name + ".inqbin"]],
        "O0": [CXX + ["-O0", "-fno-exceptions", "-fno-rtti", "-fwrapv", "-funsigned-char", "-ffp-contract=off", "-o", name + ".O0", name + ".cpp"]],
        "O2": [CXX + ["-O2", "-fno-exceptions", "-fno-rtti", "-fwrapv", "-funsigned-char", "-ffp-contract=off", "-o", name + ".O2", name + ".cpp"]],
    }
    exe = {"inq": name + ".inqbin", "O0": name + ".O0", "O2": name + ".O2"}
    row, outputs = {}, {}
    for kind, steps in builds.items():
        build_time = 0.0
        for step in steps:
            code, seconds, _ = measure(step, work)
            if code:
                sys.exit(f"BENCH FAILED {name} {kind}: build step exited {code}: {' '.join(step)}")
            build_time += seconds
        path = os.path.join(work, exe[kind])
        os.chmod(path, 0o755)
        times, rss = [], 0
        out = os.path.join(work, name + "." + kind + ".out")
        for _ in range(args.runs):
            code, seconds, peak = measure(EMU + [path], work, out)
            with open(out, "rb") as f:
                got = f.read()
            if code != 0 or not got:
                sys.exit(f"BENCH FAILED {name} {kind}: exit {code}, {len(got)} bytes of output")
            times.append(seconds)
            rss = max(rss, peak)
        outputs[kind] = got
        row[kind] = (min(times), rss, os.path.getsize(path), build_time)
    if len(set(outputs.values())) != 1:
        sys.exit(f"BENCH FAILED {name}: outputs differ: {outputs}")
    return row


def main():
    names = sorted(f[:-4] for f in os.listdir(os.path.join(HERE, SUITE)) if f.endswith(".cpp"))
    work = tempfile.mkdtemp(prefix="cppbench-")
    lines = ["| program | run s: inq / O0 / O2 | inq vs O0 | inq vs O2 | peak RSS KB: inq / O0 / O2 |"
             " size bytes: inq / O0 / O2 | build s: inq / O0 / O2 |", "|---|---|---|---|---|---|---|"]
    ratios = {"O0": 1.0, "O2": 1.0}
    for name in names:
        r = bench(name, work)
        for k in ratios:
            ratios[k] *= r["inq"][0] / r[k][0]

        def three(i, f):
            return " / ".join(f.format(r[k][i]) for k in ("inq", "O0", "O2"))

        lines.append(f"| {name} | {three(0, '{:.3f}')} | {r['inq'][0] / r['O0'][0]:.2f}x | {r['inq'][0] / r['O2'][0]:.2f}x |"
                     f" {three(1, '{}')} | {three(2, '{}')} | {three(3, '{:.2f}')} |")
        print(lines[-1], flush=True)
    for k in ratios:
        lines.append(f"\nRun time against -{k}, geometric mean: {ratios[k] ** (1 / len(names)):.2f}x (under 1 is faster)")
    text = "\n".join(lines)
    print(text)
    if args.md:
        with open(args.md, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    print(f"BENCH OK ({len(names)} programs, outputs equal)")


if __name__ == "__main__":
    main()
