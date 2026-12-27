#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Test-only copy of a tool with locked pages around every buffer, so that a read
# or write outside a buffer crashes at once instead of touching its neighbour.
# usage: guard_pages.py tool.inq out.inq end|start [alloc-function]
#   end: each buffer finishes against a locked page (catches reads/writes past it)
#   start: each buffer begins after a locked page (catches reads/writes before it)
import re, sys
src, out, mode = sys.argv[1:4]
s = open(src).read()
m = re.search(r"^fun (map_mem|n_map)\(n\):\n(?:   .*\n|      .*\n)+", s, re.M)
assert m, "no map function"
name = m.group(1)
# keep the tool's own mmap flags (the compiler reserves without committing)
flags = re.search(r"syscall\(222, 0, n, 3, (\d+),", m.group(0)).group(1)
ret = "base + 4096 + (r - a)" if mode == "end" else "base + 4096"
new = f'''fun {name}(n):
   a = (n + 7) & (0 - 8)
   r = (a + 4095) & (0 - 4096)
   base = syscall(222, 0, r + 8192, 3, {flags}, 0 - 1, 0)
   if (base < 0) & (base > (0 - 4096)):
      guard_oom()
   syscall(226, base, 4096, 0)
   syscall(226, base + 4096 + r, 4096, 0)
   return {ret}

fun guard_oom():
   syscall(64, 2, "guard: out of memory\\n", 21)
   syscall(94, 99)
   return 0

'''
s = s[:m.start()] + new + s[m.end():]
if len(sys.argv) > 4:
    f = sys.argv[4]
    m = re.search(rf"^fun {f}\((\w+), (\w+)\):\n(?:   .*\n|      .*\n)+", s, re.M)
    assert m, "no alloc function"
    st, n = m.group(1), m.group(2)
    s = s[:m.start()] + f"fun {f}({st}, {n}):\n   return {name}({n} + 0)\n\n" + s[m.end():]
open(out, "w").write(s)
