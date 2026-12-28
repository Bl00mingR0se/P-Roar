#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Test proar_dex --own, the first-stage .class to DEX translator.

javac compiles fixed and random classes of static int methods. The JVM says
what each must print. The DEX from proar_dex must pass dexdump and give the
same results in the small interpreter below. Input outside this stage must
halt and leave no output. With --keep and d8 available, the files are saved
for tests/core/run_dex_on_android.py, where ART runs them.

usage: check_dex_reader.py PROAR_DEX [--seeds N] [--keep DIR --d8 D8 --android-jar JAR]
"""
import argparse
import os
import random
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile

# ---------------------------------------------------------------- DEX reading


def uleb(d, p):
    v = s = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 127) << s
        s += 7
        if b < 128:
            return v, p


class Dex:
    def __init__(self, d):
        u32 = lambda o: struct.unpack_from("<I", d, o)[0]
        u16 = lambda o: struct.unpack_from("<H", d, o)[0]

        def text(i):
            p = u32(u32(60) + 4 * i)
            _, p = uleb(d, p)
            return d[p:d.index(0, p)].decode()
        types = [text(u32(u32(68) + 4 * i)) for i in range(u32(64))]
        self.methods = []
        for i in range(u32(88)):
            o = u32(92) + 8 * i
            self.methods.append((types[u16(o)], text(u32(o + 4))))
        self.code = {}
        for i in range(u32(96)):
            data = u32(u32(100) + 32 * i + 24)
            if not data:
                continue
            p = data
            counts = []
            for _ in range(4):
                n, p = uleb(d, p)
                counts.append(n)
            assert counts[0] == counts[1] == counts[3] == 0
            idx = 0
            for _ in range(counts[2]):
                diff, p = uleb(d, p)
                _, p = uleb(d, p)
                off, p = uleb(d, p)
                idx += diff
                regs, ins = u16(off), u16(off + 2)
                units = struct.unpack_from(f"<{u32(off + 12)}H", d, off + 16)
                self.code[idx] = (regs, ins, units)

    def find(self, cls, name):
        for i, m in enumerate(self.methods):
            if m == (f"L{cls};", name) and i in self.code:
                return i
        raise KeyError(name)


class Thrown(Exception):
    pass


def s32(v):
    v &= 0xffffffff
    return v - (1 << 32) if v >> 31 else v


def s16(v):
    return v - 65536 if v >= 32768 else v


def div(a, b):
    if b == 0:
        raise Thrown("ArithmeticException")
    q = abs(a) // abs(b)
    return s32(q if (a < 0) == (b < 0) else -q)


def rem(a, b):
    return s32(a - div(a, b) * b)


BIN = [lambda a, b: a + b, lambda a, b: a - b, lambda a, b: a * b, div, rem,
       lambda a, b: a & b, lambda a, b: a | b, lambda a, b: a ^ b,
       lambda a, b: a << (b & 31), lambda a, b: a >> (b & 31),
       lambda a, b: (a & 0xffffffff) >> (b & 31)]
CMP = [lambda a, b: a == b, lambda a, b: a != b, lambda a, b: a < b,
       lambda a, b: a >= b, lambda a, b: a > b, lambda a, b: a <= b]


def run(dex, idx, args, budget):
    regs_n, ins, units = dex.code[idx]
    assert len(args) == ins
    r = [None] * (regs_n - ins) + list(args)
    pc, result = 0, None

    def get(i):
        assert r[i] is not None, f"v{i} read before it was set"
        return r[i]
    while True:
        budget[0] -= 1
        if budget[0] < 0:
            raise Thrown("too many steps")
        u = units[pc]
        op, a = u & 255, u >> 8
        if op == 2:
            r[a] = get(units[pc + 1])
            pc += 2
        elif op == 19:
            r[a] = s16(units[pc + 1])
            pc += 2
        elif op == 20:
            r[a] = s32(units[pc + 1] | units[pc + 2] << 16)
            pc += 3
        elif 144 <= op <= 154:
            x = units[pc + 1]
            r[a] = s32(BIN[op - 144](get(x & 255), get(x >> 8)))
            pc += 2
        elif 141 <= op <= 143:
            v = get(u >> 12)
            r[(u >> 8) & 15] = [((v & 255) ^ 128) - 128, v & 65535, s16(v & 65535)][op - 141]
            pc += 1
        elif op == 42:
            pc += s32(units[pc + 1] | units[pc + 2] << 16)
        elif 56 <= op <= 61:
            pc += s16(units[pc + 1]) if CMP[op - 56](get(a), 0) else 2
        elif 50 <= op <= 55:
            pc += s16(units[pc + 1]) if CMP[op - 50](get((u >> 8) & 15), get(u >> 12)) else 2
        elif op == 14:
            return None
        elif op == 15:
            return get(a)
        elif op == 119:
            first = units[pc + 2]
            result = run(dex, units[pc + 1], [get(first + i) for i in range(a)], budget)
            pc += 3
        elif op == 10:
            r[a] = result
            pc += 1
        else:
            raise AssertionError(f"opcode {op:#x} at {pc}")


# ---------------------------------------------------------------- programs

FIXED = """
   static int fact(int n) { return n < 2 ? 1 : n * fact(n - 1); }
   static int gcd(int a, int b) { while (b != 0) { int t = a % b; a = b; b = t; } return a; }
   static int narrow(int x) { return (byte) x + (char) x * 3 + (short) x * 7; }
   static int shifts(int x, int y) { return (x << y) ^ (x >> y) ^ (x >>> y) ^ -x ^ ~y; }
   static int consts() { return 5 + 100 * 1000 - 40000 + 2147483647 + (-2147483648) + 123456789; }
   static int bump(int x) { x++; x += 100; x -= 100000; int y = x; y--; return x * 31 + y; }
   static int chain(int a, int b) { int c = a = b + 1; return c * 1000 + a; }
   static int steps(int x) { x += 127; x -= 128; x += 128; x -= 129; x += 32767; x -= 32768; x += 32768; return x; }
   static int many(int a, int b, int c, int d, int e, int f, int g, int h, int i, int j,
                   int k, int l, int m, int n, int o, int p, int q, int r) {
      int s = 0; for (int z = 0; z < 3; z++) s = s * 7 + a - b + c - d + e - f + g - h + i - j + k - l + m - n + o - p + q - r;
      return s; }
   static void nothing() { }
   static int test(int x) {
      nothing();
      return fact(x & 7) + gcd(1071, x * 21) + narrow(x * 40503) + shifts(x, 5) + consts() + bump(x)
         + chain(x, x) + steps(x) + many(x, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18); }
"""


def rand_expr(rng, names, calls, depth):
    if depth <= 0 or rng.random() < 0.3:
        if rng.random() < 0.6 and names:
            return rng.choice(names)
        return str(rng.choice([0, 1, -1, 7, 127, -128, 128, 32767, -32769, 2147483647, rng.randint(-99999, 99999)]))
    k = rng.random()
    a = rand_expr(rng, names, calls, depth - 1)
    b = rand_expr(rng, names, calls, depth - 1)
    if k < 0.55:
        op = rng.choice(["+", "-", "*", "&", "|", "^", "<<", ">>", ">>>"])
        return f"({a} {op} {b})"
    if k < 0.65:
        return f"({a} {rng.choice(['/', '%'])} (({b}) | 1))"
    if k < 0.73:
        return f"(({rng.choice(['byte', 'char', 'short'])}) {a})"
    if k < 0.8:
        return f"(- {a})"
    if k < 0.9 or not calls:
        return f"({cond(rng, names, calls, depth - 1)} ? {a} : {b})"
    name, n = rng.choice(calls)
    return f"{name}({', '.join(rand_expr(rng, names, calls, depth - 1) for _ in range(n))})"


def cond(rng, names, calls, depth):
    a = rand_expr(rng, names, calls, depth)
    b = rng.choice(["0", rand_expr(rng, names, calls, depth)])
    c = f"{a} {rng.choice(['==', '!=', '<', '>=', '>', '<='])} {b}"
    if depth > 0 and rng.random() < 0.2:
        c = f"{c} {rng.choice(['&&', '||'])} {cond(rng, names, calls, depth - 1)}"
    return c


def rand_block(rng, names, calls, depth, indent, loops):
    out = []
    local = list(names)
    for _ in range(rng.randint(1, 4)):
        k = rng.random()
        writable = [n for n in local if not n.startswith("i")]
        if k < 0.25 or not writable:
            v = f"v{rng.randrange(10**6)}"
            out.append(f"{indent}int {v} = {rand_expr(rng, local, calls, 3)};")
            local.append(v)
        elif k < 0.55:
            out.append(f"{indent}{rng.choice(writable)} {rng.choice(['=', '+=', '-=', '*=', '^=', '>>>='])} {rand_expr(rng, local, calls, 3)};")
        elif k < 0.75 and depth > 0:
            out.append(f"{indent}if ({cond(rng, local, calls, 2)}) {{")
            out += rand_block(rng, local, calls, depth - 1, indent + "   ", loops)
            out.append(f"{indent}}} else {{")
            out += rand_block(rng, local, calls, depth - 1, indent + "   ", loops)
            out.append(f"{indent}}}")
        elif depth > 0:
            i = f"i{rng.randrange(10**6)}"
            out.append(f"{indent}for (int {i} = 0; {i} < {rng.randint(0, 5)}; {i}++) {{")
            out += rand_block(rng, local + [i], [], depth - 1, indent + "   ", loops + 1)
            out.append(f"{indent}}}")
        else:
            out.append(f"{indent}{rng.choice(writable)}++;")
    return out


def rand_class(seed):
    rng = random.Random(seed)
    calls, body = [], []
    for m in range(rng.randint(1, 4)):
        n = rng.randint(0, 7)
        names = [f"p{j}" for j in range(n)]
        body.append(f"   static int m{m}({', '.join('int ' + x for x in names)}) {{")
        body.append(f"      int acc = {seed};")
        body += rand_block(rng, names + ["acc"], calls, 2, "      ", 0)
        body.append(f"      return {rand_expr(rng, names + ['acc'], calls, 3)} ^ acc;")
        body.append("   }")
        calls.append((f"m{m}", n))
    total = " * 31 + ".join(f"{name}({', '.join(['x'] * n)})" for name, n in calls)
    body.append(f"   static int test(int x) {{ return {total}; }}")
    return "\n".join(body) + "\n"


INPUTS = [0, 1, -1, 5, 12345, -99999, 2147483647, -2147483648]

# (name, java source of class Bad, what the message must hold)
HALTS = [
    ("field", "class Bad { static int f; static int t() { return 1; } }", "fields"),
    ("long", "class Bad { static long t() { return 1; } }", "int or void"),
    ("param", "class Bad { static int t(long a) { return 1; } }", "int parameters"),
    ("instance", "class Bad { int t() { return 1; } }", "only static"),
    ("array", "class Bad { static int t() { int[] a = new int[3]; return a.length; } }", "not handled"),
    ("switch", "class Bad { static int t(int x) { switch (x) { case 1: return 2; case 2: return 3; default: return 0; } } }", "not handled"),
    ("catch", "class Bad { static int t(int x) { try { return 1 / x; } catch (ArithmeticException e) { return 0; } } }", "exception"),
    ("outside", "class Bad { static int t(int x) { return Math.abs(x); } }", "not among"),
    ("ctor", "class Bad { Bad() { System.gc(); } }", "default constructor"),
    ("super", "class Bad extends Thread { }", "java.lang.Object"),
    ("iface", "interface Bad { static int t() { return 1; } }", "interfaces"),
    ("impl", "class Bad implements Runnable { public void run() { } }", "implements"),
    ("sync", "class Bad { static synchronized void t() { } }", "synchronized"),
    ("clinit", "class Bad { static { System.gc(); } static int t() { return 1; } }", "not"),
]


def fail(msg):
    sys.exit("DEX READER FAIL: " + msg)


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=300, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tool")
    ap.add_argument("--seeds", type=int, default=60)
    ap.add_argument("--keep")
    ap.add_argument("--d8")
    ap.add_argument("--android-jar")
    opt = ap.parse_args()
    tool = shlex.split(opt.tool)
    tool[0] = os.path.abspath(tool[0])
    dexdump = shutil.which("dexdump")
    if not dexdump:
        fail("dexdump is not installed")
    env = {k: v for k, v in os.environ.items() if k != "JAVA_TOOL_OPTIONS"}
    ran = 0
    with tempfile.TemporaryDirectory() as tmp:
        cases = [("Fixed", FIXED)] + [(f"R{s}", rand_class(s)) for s in range(opt.seeds)]
        for name, body in cases:
            d = os.path.join(tmp, name)
            os.makedirs(os.path.join(d, "out"))
            with open(os.path.join(d, name + ".java"), "w") as f:
                f.write(f"class {name} {{\n{body}}}\n")
            calls = "\n".join(
                f"      try {{ System.out.println({name}.test({x if x != -2147483648 else 'Integer.MIN_VALUE'})); }}"
                f" catch (ArithmeticException e) {{ System.out.println(\"ArithmeticException\"); }}" for x in INPUTS)
            with open(os.path.join(d, "Driver.java"), "w") as f:
                f.write(f"public class Driver {{\n   public static void main(String[] a) {{\n{calls}\n   }}\n}}\n")
            c = sh(["javac", "-nowarn", "--release", "17", "-d", d, os.path.join(d, name + ".java"), os.path.join(d, "Driver.java")], env=env)
            if c.returncode:
                fail(f"{name}: javac failed: {c.stderr[-800:]}")
            j = sh(["java", "-cp", d, "Driver"], env=env)
            if j.returncode:
                fail(f"{name}: java failed: {j.stderr[-800:]}")
            t = sh(tool + ["--own", "--output", os.path.join(d, "out"), os.path.join(d, name + ".class")])
            dex = os.path.join(d, "out", "classes.dex")
            if t.returncode or not os.path.exists(dex):
                fail(f"{name}: proar_dex: status {t.returncode}: {t.stderr[-600:]}")
            v = sh([dexdump, "-d", dex])
            if v.returncode or "Verification" in v.stderr:
                fail(f"{name}: dexdump refused the file: {v.stderr[-600:]}")
            with open(dex, "rb") as f:
                parsed = Dex(f.read())
            got = []
            for x in INPUTS:
                try:
                    got.append(str(run(parsed, parsed.find(name, "test"), [x], [3_000_000])))
                except Thrown as e:
                    got.append(str(e))
            if got != j.stdout.split():
                fail(f"{name}: DEX gives {got}, the JVM {j.stdout.split()}\n{body}")
            ran += 1
            if opt.keep:
                os.makedirs(opt.keep, exist_ok=True)
                part = os.path.join(d, "driver")
                os.makedirs(part)
                b = sh([opt.d8, "--min-api", "26", "--lib", opt.android_jar, "--classpath", d, "--output", part,
                        os.path.join(d, "Driver.class")], env=env)
                if b.returncode:
                    fail(f"d8 could not build the driver: {b.stderr[-600:]}")
                stem = os.path.join(opt.keep, "own-" + name)
                shutil.copy(dex, stem + ".dex")
                shutil.copy(os.path.join(part, "classes.dex"), stem + ".driver.dex")
                with open(stem + ".main", "w") as f:
                    f.write("Driver\n")
                with open(stem + ".expected", "w") as f:
                    f.write(j.stdout)
        # two classes that call into each other
        d = os.path.join(tmp, "Pair")
        os.makedirs(os.path.join(d, "out"))
        with open(os.path.join(d, "A.java"), "w") as f:
            f.write("class A { static int f(int n) { return n <= 0 ? 7 : B.g(n - 1) + n; } }\n"
                    "class B { static int g(int n) { return n <= 0 ? 11 : A.f(n - 1) * 3; } }\n")
        c = sh(["javac", "--release", "17", "-d", d, os.path.join(d, "A.java")], env=env)
        t = sh(tool + ["--own", "--output", os.path.join(d, "out"), os.path.join(d, "A.class"), os.path.join(d, "B.class")])
        if c.returncode or t.returncode:
            fail(f"two classes: {c.stderr[-300:]} {t.stderr[-300:]}")
        with open(os.path.join(d, "out", "classes.dex"), "rb") as f:
            pair = Dex(f.read())
        with open(os.path.join(d, "P.java"), "w") as f:
            f.write("public class P { public static void main(String[] a) { for (int n = 0; n < 12; n++) System.out.println(A.f(n)); } }\n")
        c = sh(["javac", "--release", "17", "-cp", d, "-d", d, os.path.join(d, "P.java")], env=env)
        j = sh(["java", "-cp", d, "P"], env=env)
        if c.returncode or j.returncode or len(j.stdout.split()) != 12:
            fail(f"two classes: the JVM run failed: {c.stderr[-300:]} {j.stderr[-300:]}")
        got = [str(run(pair, pair.find("A", "f"), [n], [100000])) for n in range(12)]
        if got != j.stdout.split():
            fail(f"two classes: DEX gives {got}, the JVM {j.stdout.split()}")
        ran += 1
        # a method declared twice: rename the second one in the constant pool
        d = os.path.join(tmp, "Twice")
        os.makedirs(os.path.join(d, "out"))
        with open(os.path.join(d, "T.java"), "w") as f:
            f.write("class T { static int aaa() { return 1; } static int aab() { return 2; } }\n")
        sh(["javac", "--release", "17", "-d", d, os.path.join(d, "T.java")], env=env)
        with open(os.path.join(d, "T.class"), "rb") as f:
            data = f.read()
        assert data.count(b"aab") == 1
        with open(os.path.join(d, "T.class"), "wb") as f:
            f.write(data.replace(b"aab", b"aaa"))
        t = sh(tool + ["--own", "--output", os.path.join(d, "out"), os.path.join(d, "T.class")])
        if t.returncode != 1 or "declared twice" not in t.stderr or os.listdir(os.path.join(d, "out")):
            fail(f"a method declared twice: status {t.returncode}: {t.stderr[-300:]}")
        halted = 1
        for name, src, want in HALTS:
            d = os.path.join(tmp, "halt-" + name)
            os.makedirs(os.path.join(d, "out"))
            with open(os.path.join(d, "Bad.java"), "w") as f:
                f.write(src)
            c = sh(["javac", "-nowarn", "--release", "17", "-d", d, os.path.join(d, "Bad.java")], env=env)
            if c.returncode:
                fail(f"{name}: javac failed: {c.stderr[-800:]}")
            t = sh(tool + ["--own", "--output", os.path.join(d, "out"), os.path.join(d, "Bad.class")])
            if t.returncode != 1 or want not in t.stderr or os.listdir(os.path.join(d, "out")):
                fail(f"{name}: expected a halt naming '{want}', got status {t.returncode}: {t.stderr[-400:]}")
            halted += 1
        # damaged input: any cut must halt, and no changed byte may crash the tool
        with open(os.path.join(tmp, "Fixed", "Fixed.class"), "rb") as f:
            good = f.read()
        rng = random.Random(1)
        bad = os.path.join(tmp, "Cut.class")
        out = os.path.join(tmp, "cutout")
        os.makedirs(out)
        damaged = 0
        for i in range(600):
            if i < 200:
                data = good[:rng.randrange(len(good))]
            else:
                data = bytearray(good)
                for _ in range(rng.randint(1, 4)):
                    data[rng.randrange(len(data))] = rng.randrange(256)
            with open(bad, "wb") as f:
                f.write(data)
            t = sh(tool + ["--own", "--output", out, bad])
            if t.returncode not in (0, 1) or (i < 200 and t.returncode != 1):
                fail(f"damaged input {i}: status {t.returncode}: {t.stderr[-300:]}")
            damaged += 1
    print(f"DEX READER OK: {ran} classes match the JVM, {halted} halt cases, {damaged} damaged files")


if __name__ == "__main__":
    main()
