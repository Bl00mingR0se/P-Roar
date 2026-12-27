#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Stop on duplicate function names, which older Inquisition builds compile wrongly without an error.
usage: check_names.py file.inq [file.inq ...]"""
import re, sys

for path in sys.argv[1:]:
    seen = set()
    for m in re.finditer(r"^fun (\w+)\(", open(path).read(), re.M):
        if m.group(1) in seen:
            sys.exit(f"{path}: duplicate function {m.group(1)}")
        seen.add(m.group(1))
    print(f"{path}: {len(seen)} functions, names unique")
