#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Compare proar_gradle's manifests with what Gradle itself reported.
usage: compare.py OURS_DIR GRADLE_DIR

Every dependency and namespace proar_gradle wrote must be one Gradle has, and
every one Gradle has must be in ours. Dependencies that plugins add by
themselves are listed below by name; nothing else is passed over."""
import os, re, sys

# added by a plugin, not written in any build file
ADDED_BY_PLUGINS = []


def lines(path):
    if not os.path.exists(path):
        return set()
    got = set()
    for line in open(path).read().splitlines():
        if line.startswith("namespace ") or (line.startswith("dep ") and " files " not in line):
            got.add(line)
    return got


def main():
    ours, theirs = sys.argv[1], sys.argv[2]
    modules = sorted(f[:-len(".gradle.pgm")] for f in os.listdir(theirs) if f.endswith(".gradle.pgm"))
    wrong = same = passed = 0
    for module in modules:
        a = lines(os.path.join(ours, module + ".pgm"))
        b = lines(os.path.join(theirs, module + ".gradle.pgm"))
        added = {x for x in b - a if any(re.search(p, x) for p in ADDED_BY_PLUGINS)}
        passed += len(added)
        same += len(a & b)
        for x in sorted(a - b):
            print(f"{module}: only ours:   {x}")
            wrong += 1
        for x in sorted(b - a - added):
            print(f"{module}: only Gradle: {x}")
            wrong += 1
    print(f"{len(modules)} modules; {same} lines agree; {wrong} differ; {passed} added by plugins")
    # an empty comparison would pass for the wrong reason
    if wrong or len(modules) < 10 or same < 100:
        sys.exit(1)


if __name__ == "__main__":
    main()
