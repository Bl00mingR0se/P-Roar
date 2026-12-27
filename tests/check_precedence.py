#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Released Inquisition v1.3.7 binds & ^ | looser than comparisons (like C), while the
current compiler binds them tighter. So an unbracketed mix means two different things.
Fails on any such mix. usage: check_precedence.py FILE.inq [...]"""
import re, sys

TOK = re.compile(r'"(?:\\.|[^"\\])*"|#.*|==|!=|<=|>=|<<|>>|\b(?:and|or|not)\b|\w+|\S')
BIT, CMP = {"&", "|", "^"}, {"==", "!=", "<=", ">=", "<", ">"}
bad = 0
for path in sys.argv[1:]:
    for no, line in enumerate(open(path), 1):
        depth = [[False, False]]
        for t in TOK.findall(line):
            if t.startswith(("#", '"')):
                continue
            if t == "(":
                depth.append([False, False])
            elif t == ")":
                if len(depth) > 1:
                    depth.pop()
            elif t in ("and", "or", "not", ","):
                depth[-1] = [False, False]
            elif t in BIT or t in CMP:
                depth[-1][0 if t in BIT else 1] = True
                if all(depth[-1]):
                    bad += 1
                    print("%s:%d: bracket the bit operation: %s" % (path, no, line.strip()))
                    break
print("PRECEDENCE %s bad=%d" % ("OK" if bad == 0 else "FAIL", bad))
sys.exit(1 if bad else 0)
