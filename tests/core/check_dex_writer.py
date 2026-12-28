#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Test the DEX writer in tools/proar_dex.inq (dex_w_*).

A program made of the writer and the cases below builds several DEX files.
Each must pass Android's dexdump, keep its tables in the order the format
requires, and name the right strings, types, fields and methods in its code
after sorting. Bad input must be refused, and a buffer that is too small must
never be written past. With --keep, the runnable files and what they must
print are saved for tests/core/run_dex_on_android.py.

usage: check_dex_writer.py "INQ [FLAGS]" [--x64] [--keep DIR]
"""
import hashlib
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

# ---------------------------------------------------------------- harness

PUBLIC, PRIVATE, STATIC, ABSTRACT, INTERFACE = 1, 2, 8, 0x400, 0x200


class Method:
    """Lines of Inquisition that write one method's code and add it."""
    count = 0

    def __init__(self):
        self.lines = []
        self.pos = 0

    def unit(self, *units):
        for u in units:
            self.lines.append(f"   dex_write_code_unit(code, {self.pos}, {u})")
            self.pos += 2

    def op(self, op, reg=0):
        self.unit(f"{op} | (({reg}) << 8)")

    def ref(self, op, reg, handle):
        self.op(op, reg)
        self.unit(handle)

    def invoke(self, op, handle, *regs):
        r = list(regs) + [0] * (5 - len(regs))
        self.unit(f"{op} | ({len(regs)} << 12) | ({r[4]} << 8)", handle,
                  f"{r[0]} | ({r[1]} << 4) | ({r[2]} << 8) | ({r[3]} << 12)")


def add(cls, name, ret, params, flags, regs, ins, outs, m):
    out = [f"   store64(par + {i * 8}, \"{p}\")" for i, p in enumerate(params)]
    code = m.lines if m else []
    size = m.pos if m else 0
    return "\n".join(code + out + [
        f"   dex_w_add_class_method(w, {cls}, \"{name}\", \"{ret}\", par, {len(params)}, {flags}, {regs}, {ins}, {outs}, code, {size})"]) + "\n"


def method_ref(var, cls, name, ret, params):
    out = [f"   store64(par + {i * 8}, \"{p}\")" for i, p in enumerate(params)]
    out.append(f"   {var} = dex_w_add_method(w, \"{cls}\", \"{name}\", \"{ret}\", par, {len(params)})")
    return "\n".join(out) + "\n"


def printers():
    return ('   out = dex_w_add_field(w, "Ljava/lang/System;", "out", "Ljava/io/PrintStream;")\n'
            + method_ref("pl_i", "Ljava/io/PrintStream;", "println", "V", ["I"])
            + method_ref("pl_s", "Ljava/io/PrintStream;", "println", "V", ["Ljava/lang/String;"])
            + method_ref("obj_init", "Ljava/lang/Object;", "<init>", "V", []))


def constructor(cls, superclass_init="obj_init", this_reg=0):
    m = Method()
    m.invoke(0x70, superclass_init, this_reg)
    m.op(0x0E)
    return add(cls, "<init>", "V", [], PUBLIC, 1, 1, 1, m)


def case_hello(cls):
    """main prints answer()+1, a static field, a switch and a string."""
    body = printers()
    body += f'   c = dex_w_add_class(w, "{cls}", {PUBLIC}, "Ljava/lang/Object;")\n'
    body += f'   counter = dex_w_add_class_field(w, c, "counter", "I", {PUBLIC | STATIC})\n'
    body += method_ref("m_add", cls, "add", "I", ["I", "I"])
    body += method_ref("m_answer", cls, "answer", "I", [])
    body += method_ref("m_pick", cls, "pick", "I", ["I"])
    body += method_ref("m_init", cls, "<init>", "V", [])
    body += f'   self = dex_w_add_type(w, "{cls}")\n'
    body += '   text = dex_w_add_str(w, "done")\n'
    body += constructor("c")
    m = Method()                                   # add(II)I
    m.unit("144 | (0 << 8)", "1 | (2 << 8)")
    m.op(0x0F, 0)
    body += add("c", "add", "I", ["I", "I"], PUBLIC | STATIC, 3, 2, 0, m)
    m = Method()                                   # answer()I
    m.op(0x13, 0)
    m.unit(42)
    m.op(0x0F, 0)
    body += add("c", "answer", "I", [], PUBLIC | STATIC, 1, 0, 0, m)
    m = Method()                                   # pick(I)I with a packed-switch block
    m.op(0x2B, 1)
    m.unit(8, 0)
    m.op(0x12, 0 | (7 << 4))
    m.op(0x0F, 0)
    m.op(0x12, 0 | (5 << 4))
    m.op(0x0F, 0)
    m.op(0x00)
    m.unit(0x0100, 1, 0, 0, 5, 0)
    body += add("c", "pick", "I", ["I"], PUBLIC | STATIC, 2, 1, 0, m)
    m = Method()                                   # main: v0 out, v1 value, v2 spare, v3 args
    m.ref(0x62, 0, "out")
    m.invoke(0x71, "m_answer")
    m.op(0x0A, 1)
    m.op(0x12, 2 | (1 << 4))
    m.invoke(0x71, "m_add", 1, 2)
    m.op(0x0A, 1)
    m.ref(0x67, 1, "counter")
    m.ref(0x60, 1, "counter")
    m.invoke(0x6E, "pl_i", 0, 1)
    m.op(0x12, 1 | (0 << 4))
    m.invoke(0x71, "m_pick", 1)
    m.op(0x0A, 1)
    m.invoke(0x6E, "pl_i", 0, 1)
    m.ref(0x22, 1, "self")
    m.invoke(0x70, "m_init", 1)
    m.ref(0x1A, 1, "text")
    m.invoke(0x6E, "pl_s", 0, 1)
    m.op(0x0E)
    body += add("c", "main", "V", ["[Ljava/lang/String;"], PUBLIC | STATIC, 4, 1, 2, m)
    return body


def case_family():
    """A class added before the class and interface it builds on."""
    body = printers()
    body += f'   child = dex_w_add_class(w, "LChild;", {PUBLIC}, "LParent;")\n'
    body += '   dex_w_add_interface(w, child, "LGreeter;")\n'
    body += f'   greeter = dex_w_add_class(w, "LGreeter;", {PUBLIC | INTERFACE | ABSTRACT}, "Ljava/lang/Object;")\n'
    body += f'   parent = dex_w_add_class(w, "LParent;", {PUBLIC}, "Ljava/lang/Object;")\n'
    body += f'   size = dex_w_add_class_field(w, parent, "size", "I", {PUBLIC})\n'
    body += method_ref("m_greet", "LGreeter;", "greet", "I", [])
    body += method_ref("p_init", "LParent;", "<init>", "V", [])
    body += method_ref("c_init", "LChild;", "<init>", "V", [])
    body += '   t_child = dex_w_add_type(w, "LChild;")\n'
    body += constructor("parent")
    body += constructor("child", "p_init")
    body += add("greeter", "greet", "I", [], PUBLIC | ABSTRACT, 0, 0, 0, None)
    m = Method()                                   # v0 value, v1 this
    m.op(0x13, 0)
    m.unit(1234)
    m.ref(0x59, "0 | (1 << 4)", "size")
    m.ref(0x52, "0 | (1 << 4)", "size")
    m.op(0x0F, 0)
    body += add("child", "greet", "I", [], PUBLIC, 2, 1, 0, m)
    m = Method()                                   # v0 out, v1 object, v2 value, v3 args
    m.ref(0x62, 0, "out")
    m.ref(0x22, 1, "t_child")
    m.invoke(0x70, "c_init", 1)
    m.invoke(0x72, "m_greet", 1)
    m.op(0x0A, 2)
    m.invoke(0x6E, "pl_i", 0, 2)
    m.op(0x0E)
    body += add("child", "main", "V", ["[Ljava/lang/String;"], PUBLIC | STATIC, 4, 1, 2, m)
    return body


NAMER = """
fun name_of(buf, i):
   store8(buf, 109)
   k = 0
   cyc k < 5:
      store8(buf + 5 - k, 48 + i - (i / 10) * 10)
      i = i / 10
      k = k + 1
   store8(buf + 6, 0)
   return buf
"""


def case_many(count):
    """count methods in one class, the constructor's target sorted last."""
    body = f'   c = dex_w_add_class(w, "LBig;", {PUBLIC}, "Ljava/lang/Object;")\n'
    m = Method()
    m.op(0x0E)
    body += "\n".join(m.lines) + "\n"
    body += f"""   i = 0
   cyc i < {count}:
      dex_w_add_class_method(w, c, name_of(nm, {count} - 1 - i), "V", par, 0, {PUBLIC | STATIC}, 0, 0, 0, code, {m.pos})
      i = i + 1
"""
    return body


def case_strings():
    """Order by UTF-16 units: a character past U+FFFF sorts before U+FFFF."""
    body = f'   c = dex_w_add_class(w, "LText;", {PUBLIC}, "Ljava/lang/Object;")\n'
    for n, data in enumerate((b"\xef\xbf\xbf", b"\xf0\x90\x80\x80", b"\xc3\xa9", b"z", b"a" * 200)):
        body += "".join(f"   store8(nm + {i}, {b})\n" for i, b in enumerate(data))
        body += f"   store8(nm + {len(data)}, 0)\n   dex_w_add_str(w, nm)\n"
    return body


# name, body, what it prints on Android (None: not meant to run), main class
CASES = [
    ("hello", case_hello("LHello;"), "43\n5\ndone\n", "Hello"),
    ("renamed", case_hello("Lz/Hello;"), "43\n5\ndone\n", "z.Hello"),
    ("family", case_family(), "1234\n", "Child"),
    ("many", case_many(3000), None, None),
    ("limit", case_many(65536), None, None),
    ("strings", case_strings(), None, None),
]

C = f'   c = dex_w_add_class(w, "LBad;", {PUBLIC}, "Ljava/lang/Object;")\n'


def one(units, flags=PUBLIC | STATIC, regs=1, ins=0):
    m = Method()
    m.unit(*units)
    return add("c", "f", "V", [], flags, regs, ins, 0, m)


# name, body, part of the message it must be refused with
BAD = [
    ("class twice", C + C, "class was added twice"),
    ("method twice", C + one([14]) + one([14]), "added to its class twice"),
    ("field twice", C + '   dex_w_add_class_field(w, c, "x", "I", 1)\n' * 2, "added to its class twice"),
    ("circle", '   dex_w_add_class(w, "LA;", 1, "LB;")\n   dex_w_add_class(w, "LB;", 1, "LA;")\n', "circle"),
    ("register count", C + one([14], PUBLIC, 1, 0), "register counts"),
    ("unused opcode", C + one([0x3E, 14]), "does not handle"),
    ("cut off instruction", C + one([0x13]), "cut off"),
    ("unknown handle", C + one([0x1A, 999, 14]), "never given out"),
    ("code on abstract", C + one([14], PUBLIC | ABSTRACT, 1, 1), "cannot have code"),
    ("too many methods", case_many(65537), "cannot hold them"),
]


def program(core, x64):
    mmap, write, exit_group, mprotect = (9, 1, 231, 10) if x64 else (222, 64, 94, 226)
    fns = []
    head = f"""
fun dex_write_code_unit(code, at, v):
   store8(code + at, v & 255)
   store8(code + at + 1, (v >> 8) & 255)
   return 0

fun pages(n):
   return syscall({mmap}, 0, n, 3, 34, 0 - 1, 0)

fun put(p, n):
   cyc n > 0:
      done = syscall({write}, 1, p, n)
      if done <= 0:
         syscall({exit_group}, 9)
      p = p + done
      n = n - done
   return 0

fun frame(p, n):
   h = pages(4096)
   dex_set_word(h, n)
   put(h, 4)
   put(p, n)
   return 0

fun dex_set_word(p, v):
   dx_set32(p, v)
   return 0

fun text(s):
   if s == 0:
      return frame("", 0)
   return frame(s, dx_len(s))
""" + NAMER
    setup = """   area = pages(268435456)
   w = dex_w_new(area, area + 268435456)
   par = pages(4096)
   nm = pages(4096)
   code = pages(65536)
"""
    calls = []
    for i, (_, body, _, _) in enumerate(CASES):
        fns.append(f"\nfun good{i}():\n{setup}{body}   buf = pages(16777216)\n"
                   f"   n = dex_w_finish(w, buf, 16777216)\n   text(dex_w_error(w))\n   frame(buf, n)\n"
                   f"   # a second finish gives the same bytes\n   again = pages(16777216)\n"
                   f"   m = dex_w_finish(w, again, 16777216)\n   frame(again, m)\n   return 0\n")
        calls.append(f"   good{i}()\n")
    for i, (_, body, _) in enumerate(BAD):
        fns.append(f"\nfun bad{i}():\n{setup}{body}   buf = pages(16777216)\n"
                   f"   n = dex_w_finish(w, buf, 16777216)\n   text(dex_w_error(w))\n   frame(buf, n)\n   return 0\n")
        calls.append(f"   bad{i}()\n")
    # every buffer size short of the file, right against a page that cannot be touched
    fns.append(f"""
fun small():
{setup}{case_hello("LHello;")}   buf = pages(65536)
   n = dex_w_finish(w, buf, 65536)
   guard = pages(131072)
   syscall({mprotect}, guard + 65536, 65536, 0)
   cap = 0
   bad = 0
   cyc cap < n:
      if dex_w_finish(w, guard + 65536 - cap, cap) != 0:
         bad = bad + 1
      if dex_w_error(w) == 0:
         bad = bad + 1
      cap = cap + 1
   if dex_w_finish(w, guard + 65536 - n, n) != n:
      bad = bad + 1
   dex_set_word(guard, bad)
   frame(guard, 4)
   dex_set_word(guard, cap)
   frame(guard, 4)
   return 0
""")
    calls.append("   small()\n")
    return core + head + "".join(fns) + "\nfun run_all():\n" + "".join(calls) + \
        f'   text("END")\n   return 0\n\nsyscall({exit_group}, run_all())\n'


# ---------------------------------------------------------------- checks

def fail(msg):
    sys.exit("DEX WRITER FAIL: " + msg)


def uleb(d, p):
    v = shift = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 127) << shift
        shift += 7
        if b < 128:
            return v, p


def check_layout(name, d):
    u32 = lambda o: struct.unpack_from("<I", d, o)[0]
    if d[:8] != b"dex\n035\0" or u32(8) != zlib.adler32(d[12:]) or d[12:32] != hashlib.sha1(d[32:]).digest():
        fail(f"{name}: header, checksum or signature")
    if (u32(32), u32(36), u32(40)) != (len(d), 112, 0x12345678) or u32(104) + u32(108) != len(d) or len(d) % 4:
        fail(f"{name}: sizes in the header")
    (sn, so), (tn, to), (pn, po), (fn, fo), (mn, mo), (cn, co) = [struct.unpack_from("<II", d, o) for o in range(56, 104, 8)]
    strings = []
    for i in range(sn):
        units, p = uleb(d, u32(so + i * 4))
        raw = d[p:d.index(0, p)]
        key = raw.decode("utf-8", "surrogatepass").encode("utf-16-be", "surrogatepass")
        if len(key) != units * 2:
            fail(f"{name}: length of string {i}")
        strings.append(key)
    types = [u32(to + i * 4) for i in range(tn)]
    protos = []
    for i in range(pn):
        ret, plist = u32(po + i * 12 + 4), u32(po + i * 12 + 8)
        args = [struct.unpack_from("<H", d, plist + 4 + k * 2)[0] for k in range(u32(plist))] if plist else []
        protos.append((ret, args))
    fields = [struct.unpack_from("<HHI", d, fo + i * 8) for i in range(fn)]
    methods = [struct.unpack_from("<HHI", d, mo + i * 8) for i in range(mn)]
    for what, keys in (("string", strings), ("type", types), ("prototype", protos),
                       ("field", [(c, n, t) for c, t, n in fields]), ("method", [(c, n, p) for c, p, n in methods])):
        if any(a >= b for a, b in zip(keys, keys[1:])):
            fail(f"{name}: {what} ids are not in order")
    seen = set()
    defined = {u32(co + i * 32) for i in range(cn)}
    for i in range(cn):
        cls, sup, itf = u32(co + i * 32), u32(co + i * 32 + 8), u32(co + i * 32 + 12)
        needs = [sup] + ([struct.unpack_from("<H", d, itf + 4 + k * 2)[0] for k in range(u32(itf))] if itf else [])
        if any(t in defined and t not in seen for t in needs):
            fail(f"{name}: a class comes before what it inherits from")
        seen.add(cls)
    mp = u32(52)
    items = [struct.unpack_from("<HHII", d, mp + 4 + i * 12) for i in range(u32(mp))]
    offs = [it[3] for it in items]
    kinds = {it[0] for it in items}
    if offs != sorted(set(offs)) or (sn and 0x2002 not in kinds) or 0x1000 not in kinds:
        fail(f"{name}: map list")
    return sn, mn


def dump(dexdump, path, name):
    r = subprocess.run([dexdump, "-d", path], capture_output=True, text=True, errors="replace", timeout=600)
    if r.returncode or "Failure" in r.stderr:
        fail(f"{name}: dexdump rejects it: {r.stderr.strip()[-300:]}")
    return r.stdout


def targets(listing, method):
    """What the instructions of one method refer to, in order."""
    part = listing.split(f"] {method}", 1)[1]
    part = re.split(r"\n\S*\s*\|\[|\n\s+catches", part)[0]
    return re.findall(r"(?:invoke-\S+ \{[^}]*\}, |new-instance v\d+, |const-string v\d+, |s(?:get|put)\S* v\d+, |i(?:get|put)\S* v\d+, v\d+, )(\S+)", part)


def main():
    args = sys.argv[1:]
    x64 = "--x64" in args
    if x64:
        args.remove("--x64")
    keep = None
    if "--keep" in args:
        i = args.index("--keep")
        keep = os.path.abspath(args[i + 1])
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit(__doc__)
    dexdump = shutil.which("dexdump")
    if not dexdump:
        fail("dexdump is not installed (Ubuntu package 'dexdump')")
    compiler = shlex.split(args[0])
    compiler[0] = os.path.abspath(compiler[0])
    source = open(os.path.join(ROOT, "tools", "proar_dex.inq"), encoding="utf-8").read()
    core = source[:source.index("# ---- command line")]

    with tempfile.TemporaryDirectory() as tmp:
        src, exe = os.path.join(tmp, "h.inq"), os.path.join(tmp, "h")
        with open(src, "w", encoding="utf-8") as f:
            f.write(program(core, x64))
        c = subprocess.run(compiler + [src, exe], cwd=os.path.dirname(compiler[0]), capture_output=True, text=True)
        if c.returncode or not os.path.exists(exe):
            fail("the test program did not compile:\n" + (c.stdout + c.stderr)[-2000:])
        r = subprocess.run([exe], capture_output=True, timeout=600)
        if r.returncode:
            fail(f"the test program ended with {r.returncode}: {r.stderr[-400:]!r}")
        raw, frames, p = r.stdout, [], 0
        while p < len(raw):
            n = struct.unpack_from("<I", raw, p)[0]
            frames.append(raw[p + 4:p + 4 + n])
            p += 4 + n
        if len(frames) != 3 * len(CASES) + 2 * len(BAD) + 3 or frames[-1] != b"END":
            fail(f"the test program did not finish: {len(frames)} results")
        if keep:
            os.makedirs(keep, exist_ok=True)

        k = 0
        for name, _, prints, main_class in CASES:
            err, dex, again = frames[k:k + 3]
            k += 3
            if err or not dex:
                fail(f"{name}: refused: {err.decode()}")
            if dex != again:
                fail(f"{name}: a second finish gave other bytes")
            path = os.path.join(tmp, name + ".dex")
            open(path, "wb").write(dex)
            sn, mn = check_layout(name, dex)
            listing = dump(dexdump, path, name)
            if prints is not None:
                cls = main_class.replace(".", "/")
                if name in ("hello", "renamed"):
                    want = [f"Ljava/io/PrintStream;.println:(I)V"]
                    got = targets(listing, main_class + ".main:")
                    expect = ["Ljava/lang/System;.out:Ljava/io/PrintStream;", f"L{cls};.answer:()I", f"L{cls};.add:(II)I",
                              f"L{cls};.counter:I", f"L{cls};.counter:I", want[0], f"L{cls};.pick:(I)I", want[0],
                              f"L{cls};", f"L{cls};.<init>:()V", '"done"', "Ljava/io/PrintStream;.println:(Ljava/lang/String;)V"]
                    if got != expect:
                        fail(f"{name}: main refers to the wrong things: {got}")
                    if targets(listing, main_class + ".<init>:") != ["Ljava/lang/Object;.<init>:()V"]:
                        fail(f"{name}: the constructor calls {targets(listing, main_class + '.<init>:')}")
                if keep:
                    open(os.path.join(keep, f"{name}.dex"), "wb").write(dex)
                    open(os.path.join(keep, f"{name}.main"), "w").write(main_class + "\n")
                    open(os.path.join(keep, f"{name}.expected"), "w").write(prints)
            print(f"  ok   {name}: {len(dex)} bytes, {sn} strings, {mn} methods")
        for name, _, message in BAD:
            err, dex = frames[k:k + 2]
            k += 2
            if dex or message not in err.decode():
                fail(f"{name}: expected a refusal about '{message}', got {len(dex)} bytes and {err.decode()!r}")
            print(f"  ok   refused: {name}")
        wrong, caps = struct.unpack("<I", frames[k])[0], struct.unpack("<I", frames[k + 1])[0]
        if wrong or caps < 500:
            fail(f"small buffers: {wrong} wrong answers over {caps} sizes")
        print(f"  ok   all {caps} buffers that are too small: refused, nothing written past the end")
    print(f"DEX WRITER OK: {len(CASES)} files accepted by dexdump, {len(BAD)} bad inputs refused")


if __name__ == "__main__":
    main()
