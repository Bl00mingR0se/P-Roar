#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Differential test for tools/proar_jc.inq against real javac + java.

Accepted programs are compiled by BOTH javac and proar_jc, both class files
run under java -Xverify:all, and stdout must match with exit status 0.
Refused programs must halt with the expected message and leave no file.
Programs marked "javac rejects" are also given to javac, so that the list
of invalid Java is checked and not just asserted.

usage: check_jc.py INQ_DRIVER [--x64]
       INQ_DRIVER may carry flags, e.g. "./inq_driver --emit-arm64"
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")

SYSMAP_ARM64_TO_X64 = {
    "34": "258",  # mkdirat
    "38": "264",  # renameat
    "56": "257",  # openat
    "57": "3",    # close
    "63": "0",    # read
    "64": "1",    # write
    "94": "231",  # exit_group
    "222": "9",   # mmap
}

ENV = {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS")}

P = "System.out.println"


def method(body):
    return "public static int run() { %s return 0; }" % body


def cls(name, body):
    return "public class %s {\n%s\n}\n" % (name, body)


# ---- accepted programs: (name, body of the class) -------------------------
GOOD = [
    ("Arith", method(
        f"{P}(2 + 3 * 4); {P}((2 + 3) * 4); {P}(100 / 7); {P}(100 % 7); {P}(0x2a & 0x0f);"
        f"{P}(0x20 | 0x0a); {P}(15 ^ 6); {P}((3 << 4) >> 1); {P}(-5); {P}(~0); {P}(+7);"
        f"int a = 7; int b = -3; {P}(a + b * a - (a % b) << 2 >> 1 & 255 ^ 9 | 64);"
        f"{P}(-a / 2); {P}(-a % 2); {P}(a << 33); {P}(-a >> 1); {P}(- -a);")),
    ("Wrap", method(
        f"int big = 2147483647; {P}(big + 1); {P}(-2147483648); int m = -2147483648; {P}(-m); {P}(m / -1);"
        f"{P}(0xFFFFFFFF); {P}(0x80000000); {P}(100000 * 100000); {P}(32767); {P}(32768); {P}(-32769); {P}(127); {P}(128);")),
    ("Literals", method(
        f"{P}(010); {P}(0); {P}(00); {P}(0b101); {P}(0x1_F); {P}(1_000_000); {P}(0_17); {P}(037777777777);")),
    ("Fields", """static int counter = 10;
    static int neg = -7;
    static int zero;
    static final int LIMIT = 100000;
    public static int bump(int n) { counter = counter + n; return Fields.counter; }
    public static int run() {
        System.out.println(counter); System.out.println(neg); System.out.println(zero);
        System.out.println(bump(5)); Fields.zero = bump(3); System.out.println(zero);
        System.out.println(LIMIT + Fields.LIMIT);
        return Fields.zero + neg;
    }"""),
    ("Control", """public static int abs(int x) { if (x < 0) { return -x; } else { return x; } }
    public static int sumTo(int n) { int i = 1; int s = 0; while (i <= n) { s = s + i; i = i + 1; } return s; }
    static int pick(int x) { if (x == 1) return 10; else if (x == 2) return 20; else return 30; }
    static void say(int x) { if (x > 0) { System.out.println(x); return; } System.out.println(-1); }
    public static int run() {
        System.out.println(abs(-42)); System.out.println(abs(19)); System.out.println(sumTo(100));
        if (5 == 5) { System.out.println(1); } else { System.out.println(0); }
        if (5 != 5) System.out.println(1); else System.out.println(0);
        if (((3 >= 3))) { System.out.println(1); }
        if (4 > 9) { System.out.println(1); } else { System.out.println(0); }
        System.out.println(pick(1) + pick(2) + pick(3));
        say(3); say(0);
        return sumTo(10);
    }"""),
    ("Recurse", """public static int fact(int n) { if (n <= 1) { return 1; } return n * fact(n - 1); }
    public static int fib(int n) { if (n < 2) { return n; } return fib(n - 1) + fib(n - 2); }
    public static int run() { int f10 = fact(10); int fb = Recurse.fib(15);
        System.out.println(f10); System.out.println(fb); return f10 + fb; }"""),
    ("Scopes", """static int x = 1;
    public static int run() {
        { int x = 5; System.out.println(x); System.out.println(Scopes.x); }
        System.out.println(x);
        { int t = 1; System.out.println(t); }
        { int t = 2; System.out.println(t); }
        int i = 0;
        while (i < 3) { int sq = i * i; System.out.println(sq); i = i + 1; }
        return 0;
    }"""),
    ("Overload", """static int f() { return 1; }
    static int f(int a) { return a + 1; }
    static int f(int a, int b) { return a * 100 + b; }
    static void g() { System.out.println(7); }
    static void g(int a) { System.out.println(a); }
    public static int run() { System.out.println(f()); System.out.println(f(5)); System.out.println(f(2, 3));
        g(); g(9); f(); f(1, 2); return 0; }"""),
    ("Assigned", """static int g(int c) { int x; if (c > 0) { x = 1; } else { x = 2; } return x; }
    static int h(int c) { int x; if (c > 0) { return 3; } else x = 4; return x; }
    static int k() { int x; if (1 == 1) x = 5; return x; }
    static int m() { if (2 > 1) return 6; return 7; }
    static int n() { int x; while (1 != 1 + 1) { x = 8; return x; } }
    static int o() { int x; int i = 0; while (i < 2) { x = i; System.out.println(x); i = i + 1; } x = 9; return x; }
    public static int run() { System.out.println(g(1) + g(-1) * 10); System.out.println(h(1) + h(0) * 10);
        System.out.println(k()); System.out.println(m()); System.out.println(n()); System.out.println(o()); return 0; }"""),
    ("Comments", "// line comment ended by CR only\r public static int run() { /* block\n comment */ System.out.println(1);\r\n// next\r System.out.println(2); return 0; }"),
    ("Locals", method(" ".join(f"int v{i} = {i};" for i in range(400)) + f" {P}(v43); {P}(v255); {P}(v256); {P}(v299); {P}(v399); v300 = v399 + 1; {P}(v300);")),
    ("ManyTokens", method("int s = 0; " + "s = s + 1; " * 6000 + f"{P}(s);")),
    ("FarIf", "static int f(int c) { int s = 0; if (c > 0) { " + "s = s + 100000; " * 7000 + "} else { s = -1; } return s; }\n" + method(f"{P}(f(1)); {P}(f(0));")),
    ("FarWhile", "static int f(int n) { int s = 0; int i = 0; while (i < n) { " + "s = s + 100000; " * 7000 + "i = i + 1; } return s; }\n" + method(f"{P}(f(2)); {P}(f(0));")),
    ("ManyMethods", "".join(f"static int f{i}(int a) {{ return a + {i}; }}\n" for i in range(700)) + method(f"{P}(f0(1) + f699(1));")),
    ("ManyFields", "".join(f"static int a{i} = {i};\n" for i in range(1500)) + method(f"{P}(a0 + a1499);")),
    ("ManyConstants", method("int s = 0; " + " ".join(f"s = s + {100000 + i};" for i in range(3000)) + f" {P}(s);")),
]

# A runner that reads instance fields, to prove <init> assigns them.
INSTANCE = ("Inst", """public int a = 5; public int b = -100000; public int c; public final int d = 7;
    static int e = 3;""", "Inst t = new Inst(); " + " ".join(f"{P}(t.{f});" for f in "abcd") + f" {P}(Inst.e);")

# ---- invalid Java: javac rejects it, so proar_jc must too ------------------
# (name, class body, message)
INVALID = [
    ("unknown_ident", "static int run() { return nope; }", "unknown identifier"),
    ("unknown_method", "static int run() { return nope(); }", "unknown static method"),
    ("wrong_arg_count", "static int f(int a) { return a; }\n" + method("f(1, 2);"), "cannot be applied"),
    ("duplicate_method", "static void f() {}\nstatic void f() {}", "already defined"),
    ("duplicate_field", "static int a; static int a;", "already defined"),
    ("duplicate_local", method("int t = 1; int t = 2;"), "already defined"),
    ("shadowed_local", method("int t = 1; { int t = 2; }"), "already defined"),
    ("duplicate_param", "static void f(int a, int a) {}", "already defined"),
    ("out_of_scope", method("{ int t = 1; } System.out.println(t);"), "unknown identifier"),
    ("unassigned", method("int t; System.out.println(t);"), "might not have been initialized"),
    ("self_init", method("int t = t + 1;"), "might not have been initialized"),
    ("assigned_one_way", "static int f(int c) { int x; if (c > 0) x = 1; return x; }", "might not have been initialized"),
    ("assigned_in_loop", method("int x; int i = 0; while (i < 1) { x = 1; i = i + 1; } System.out.println(x);"), "might not have been initialized"),
    ("missing_return", "static int f(int a) { if (a > 0) { return 1; } }", "missing return"),
    ("unreachable", "static int run() { return 0; System.out.println(1); }", "unreachable"),
    ("after_endless_loop", method("while (1 == 1) {}"), "unreachable"),
    ("false_loop", method("while (1 == 0) { System.out.println(1); }"), "unreachable"),
    ("instance_from_static", "int x;\n" + method("x = 5;"), "non-static variable"),
    ("instance_read", "int x;\n" + method("System.out.println(x);"), "non-static variable"),
    ("assign_final", "static final int A = 1;\n" + method("A = 2;"), "final variable"),
    ("final_unset", "static final int A;", "never initialized"),
    ("too_large", method("System.out.println(3000000000);"), "too large"),
    ("too_large_min", method("System.out.println(2147483648);"), "too large"),
    ("too_large_paren", method("System.out.println(-(2147483648));"), "too large"),
    ("bad_octal", method("System.out.println(09);"), "malformed"),
    ("bad_underscore", method("System.out.println(1_);"), "malformed"),
    ("int_and_bool", method("int x = 2; if (x & 1 == 0) {}"), "bad operand types"),
    ("chained_compare", method("if (1 < 2 < 3) {}"), "bad operand types"),
    ("int_condition", method("int x = 1; if (x) {}"), "condition must be"),
    ("bool_as_int", method("int x = 1 < 2;"), "boolean"),
    ("void_value", "static void f() {}\n" + method("int x = f();"), "void method used"),
    ("void_returns_value", "static void f() { return 1; }", "cannot return a value"),
    ("int_returns_nothing", "static int f() { return; }", "expected expression"),
    ("decl_as_body", method("if (1 == 2) int x = 1;"), "declaration not allowed"),
    ("deref_local", method("int Bad = 1; System.out.println(Bad.length);"), "cannot be dereferenced"),
    ("keyword_name", method("int while = 1;"), "keyword"),
    ("trailing_junk", "}\ngarbage {", "only one top-level class"),
    ("not_a_statement", method("int a = 1; a + 1;"), "unsupported statement"),
    ("public_private", "public private static void f() {}", "public and private"),
    ("static_static", "static static int a;", "repeated modifier"),
    ("open_comment", "/* never closed", "unterminated block comment"),
]

# ---- valid Java outside Stage-1: must halt, never be quietly miscompiled ----
UNSUPPORTED = [
    ("string_field", "static String s;", "unsupported member type"),
    ("instance_method", "public int foo() { return 1; }", "non-static method"),
    ("string_literal", method('System.out.println("x");'), "unexpected character"),
    ("char_literal", method("System.out.println('x');"), "unexpected character"),
    ("long_literal", method("System.out.println(10L);"), "unsupported or malformed"),
    ("float_literal", method("System.out.println(1.5);"), "unsupported or malformed"),
    ("compound_assign", method("int x = 1; x += 2;"), "unsupported statement"),
    ("increment", method("int x = 1; x++;"), "unsupported statement"),
    ("ushift", method("System.out.println(8 >>> 1);"), "unsupported operator"),
    ("and_and", method("if (1 < 2 && 2 < 3) {}"), "unsupported operator"),
    ("ternary", method("int x = 1 < 2 ? 1 : 2;"), "unsupported operator"),
    ("for_loop", method("for (int i = 0; i < 1; i = i + 1) {}"), "unsupported statement"),
    ("unicode_escape", "// \\u000a static int x;", "unicode escape"),
    ("external_class", method("System.out.println(Math.abs(1));"), "unsupported external class"),
]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=ENV, timeout=600, **kw)


def build(driver, x64, tmp):
    src = open(os.path.join(ROOT, "tools", "proar_jc.inq"), encoding="utf-8").read()
    if x64:
        src = re.sub(r"\bsyscall\((\d+)\b",
                     lambda m: f"syscall({SYSMAP_ARM64_TO_X64.get(m.group(1), m.group(1))}", src)
    inq = os.path.join(tmp, "proar_jc.inq")
    out = os.path.join(tmp, "proar_jc")
    open(inq, "w", encoding="utf-8").write(src)
    parts = driver.split()
    exe = os.path.abspath(parts[0])
    comp = run([exe] + parts[1:] + [inq, out], cwd=os.path.dirname(exe))
    if comp.returncode != 0:
        sys.exit(f"FAIL: compiling proar_jc.inq failed:\n{comp.stdout}\n{comp.stderr}")
    os.chmod(out, 0o755)
    return out


def differential(jc, tmp, name, body, runner_body):
    base = os.path.join(tmp, "good_" + name)
    d_src, d_ref, d_ours = (os.path.join(base, d) for d in ("src", "ref", "ours"))
    for d in (d_src, d_ref, d_ours):
        os.makedirs(d)
    java = os.path.join(d_src, f"{name}.java")
    with open(java, "w", newline="") as f:
        f.write(cls(name, body))
    runner = os.path.join(d_src, "Runner.java")
    open(runner, "w").write("public class Runner { public static void main(String[] a) { %s } }\n" % runner_body)

    ref = run(["javac", "-d", d_ref, java, runner])
    if ref.returncode != 0:
        sys.exit(f"FAIL {name}: javac failed:\n{ref.stderr[:2000]}")
    ours = run([jc, java, "-o", d_ours])
    if ours.returncode != 0:
        sys.exit(f"FAIL {name}: proar_jc exited {ours.returncode}: {ours.stderr}")
    shutil.copy(os.path.join(d_ref, "Runner.class"), d_ours)

    out_ref = run(["java", "-Xverify:all", "-cp", d_ref, "Runner"])
    out_ours = run(["java", "-Xverify:all", "-cp", d_ours, "Runner"])
    if out_ref.returncode != 0 or not out_ref.stdout:
        sys.exit(f"FAIL {name}: reference did not run cleanly:\n{out_ref.stderr}")
    if out_ours.returncode != 0:
        sys.exit(f"FAIL {name}: proar_jc class failed (rc={out_ours.returncode}):\n{out_ours.stderr[:2000]}")
    if out_ours.stdout != out_ref.stdout:
        sys.exit(f"FAIL {name}: output differs\n--- javac ---\n{out_ref.stdout}\n--- proar_jc ---\n{out_ours.stdout}")

    again = os.path.join(base, "again")
    os.makedirs(again)
    run([jc, java, "-o", again])
    first = open(os.path.join(d_ours, f"{name}.class"), "rb").read()
    if open(os.path.join(again, f"{name}.class"), "rb").read() != first:
        sys.exit(f"FAIL {name}: two runs wrote different class files")
    print(f"ok   {name} ({len(out_ours.stdout.splitlines())} lines match javac, {len(first)} bytes)")


def refused(jc, tmp, name, body, message, javac_must_reject):
    d = os.path.join(tmp, "rej_" + name)
    out = os.path.join(d, "out")
    os.makedirs(out)
    java = os.path.join(d, "Bad.java")
    open(java, "w").write(cls("Bad", body))
    r = run([jc, java, "-o", out])
    if r.returncode != 1 or message not in r.stderr:
        sys.exit(f"FAIL refuse {name}: rc={r.returncode} stderr={r.stderr!r} (wanted {message!r})")
    if os.listdir(out):
        sys.exit(f"FAIL refuse {name}: wrote {os.listdir(out)} although it halted")
    ref = run(["javac", "-d", os.path.join(d, "ref"), java])
    if javac_must_reject and ref.returncode == 0:
        sys.exit(f"FAIL refuse {name}: javac accepts this, so it is not invalid Java")
    if not javac_must_reject and ref.returncode != 0:
        sys.exit(f"FAIL refuse {name}: javac rejects this, so it belongs in INVALID:\n{ref.stderr}")


def main():
    args = sys.argv[1:]
    x64 = "--x64" in args
    if x64:
        args.remove("--x64")
    for tool in ("javac", "java"):
        if not shutil.which(tool):
            sys.exit(f"FAIL: {tool} not found in PATH")

    with tempfile.TemporaryDirectory() as tmp:
        jc = build(args[0], x64, tmp)
        for name, body in GOOD:
            differential(jc, tmp, name, body, f"System.out.println({name}.run());")
        differential(jc, tmp, *INSTANCE)
        for name, body, message in INVALID:
            refused(jc, tmp, name, body, message, True)
        print(f"ok   {len(INVALID)} invalid programs refused, as javac refuses them")
        for name, body, message in UNSUPPORTED:
            refused(jc, tmp, name, body, message, False)
        print(f"ok   {len(UNSUPPORTED)} unsupported programs halt with no output")

    print(f"JC CHECK OK: {len(GOOD) + 1} programs match javac+java, "
          f"{len(INVALID) + len(UNSUPPORTED)} refused cleanly")


if __name__ == "__main__":
    main()
