#!/usr/bin/env python3
"""proar_ktcheck against kotlinc.

usage: check_ktcheck.py BINDIR [--mutants N]
env KOTLINC.

The rule that matters: whatever the checker refuses, kotlinc refuses too.
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.abspath(sys.argv[1])
KOTLINC = os.environ.get("KOTLINC", "kotlinc")
MUTANTS = int(sys.argv[sys.argv.index("--mutants") + 1]) if "--mutants" in sys.argv else 300
bad = []


def check(ok, what):
    if not ok:
        bad.append(what)
        print("BAD:", what)


def run_checker(*paths):
    r = subprocess.run([os.path.join(BIN, "proar_ktcheck"), *paths], capture_output=True, timeout=300)
    return r.returncode, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")


def kotlinc_errors(paths, out):
    """the files kotlinc reports an error in"""
    r = subprocess.run([KOTLINC, *paths, "-d", out], capture_output=True, timeout=900)
    found = set()
    if r.returncode not in (0, 1):
        check(False, "kotlinc did not run: %d %s" % (r.returncode, r.stderr.decode(errors="replace")[-300:]))
    for line in r.stderr.decode(errors="replace").splitlines():
        m = re.match(r"(.*?\.kt):\d+:\d+: error:", line)
        if m:
            found.add(os.path.basename(m.group(1)))
    return found


# (line, column, part of the message, the program)
BROKEN = [
    (2, 13, "this string is never closed", 'fun main() {\n    println("a)\n}'),
    (2, 13, "this raw string is never closed", 'fun main() {\n    val r = """abc\n}'),
    (1, 1, "block comment is never closed", "/* a /* b */\nfun main() {}"),
    (2, 11, "single '=' used inside a condition", "fun f(a: Int) {\n    if (a = 1) {}\n}"),
    (3, 1, "found '}' but '(' opened at 2:12", "fun main() {\n    println((1 + 2)\n}"),
    (2, 22, "missing ',' between values", "fun main() {\n    val a = listOf(1 2)\n}"),
    (1, 1, "functions are not declared this way", "def add(a: Int) = a"),
    (2, 9, "no 'case'", "fun f(x: Int) { when (x) {\n        case 1: println()\n    }\n}"),
    (2, 18, "no 'elif'", "fun main() {\n    if (true) {} elif (false) {}\n}"),
    (2, 13, "'new' is not Kotlin", "class Foo\n    val x = new Foo()"),
    (2, 5, "type goes after the name", "fun main() {\n    int x = 1\n}"),
    (2, 22, "'=>' is not Kotlin", "fun main() {\n    val f = { x: Int => x }\n}"),
    (2, 11, "':=' is not Kotlin", "fun main() {\n    val x := 1\n}"),
    (2, 15, "single '|'", "fun main() {\n    val x = 1 | 2\n}"),
    (2, 15, "'^' is not Kotlin", "fun main() {\n    val x = 1 ^ 2\n}"),
    (2, 15, "';' inside the parentheses", "fun main() {\n    for (i = 0; i < 3; i++) {}\n}"),
    (2, 13, "curly quote", "fun main() {\n    println(\u201chi\u201d)\n}"),
    (2, 13, "character literal is never closed", "fun main() {\n    val c = 'ab'\n}"),
    (2, 13, "backtick name is never closed", "fun main() {\n    val x = `abc\n}"),
    (1, 12, "extra '}'", "fun main() }"),
    (2, 18, "found '}' but '[' opened", "fun main() {\n    val x = [1, 2}\n}"),
    (1, 12, "'{' was never closed", "fun main() {\n    println()"),
    (1, 24, "'$' only works inside a string", "fun main() { val x = 5 $ 2 }"),
    (2, 5, "'let' does not declare", "fun main() {\n    let x = 5\n}"),
    (1, 1, "no 'void'", "void main() {}"),
    (2, 15, "'<<' is not Kotlin", "fun main() {\n    val x = 1 << 2\n}"),
    (2, 11, "'<>' is not Kotlin", "fun f(x: Int) {\n    if (x <> 1) {}\n}"),
    (1, 22, "'~' is not Kotlin", "fun main() { val x = ~1 }"),
    (2, 5, "'const' needs 'val'", "fun main() {\n    const x = 1\n}"),
    (2, 15, "single '&'", "fun main() {\n    val x = 1 & 2\n}"),
    (2, 15, "'>>' is not Kotlin", "fun f(a: Int) {\n    val x = a >> 2\n}"),
    (2, 15, "no '? :' operator", "fun f(a: Boolean) {\n    val x = a ? 1 : 2\n}"),
    (3, 9, "no 'default'", "fun f(x: Int) { when (x) {\n        1 -> println()\n        default: println()\n    }\n}"),
    (2, 15, "no such escape", 'fun main() {\n    println("a\\qb")\n}'),
    (2, 15, "unicode escape is cut short", 'fun main() {\n    println("a\\u12 ")\n}'),
    (2, 14, "no such escape", "fun main() {\n    val c = '\\f'\n}"),
    (2, 13, "capital 'L'", "fun main() {\n    val x = 1l\n}"),
    (2, 13, "needs digits", "fun main() {\n    val x = 0x\n}"),
    (2, 13, "needs digits", "fun main() {\n    val x = 0x_1\n}"),
    (2, 13, "needs digits", "fun main() {\n    val x = 1_\n}"),
    (2, 13, "no octal numbers", "fun main() {\n    val x = 0755\n}"),
    (2, 13, "digits after the 'e'", "fun main() {\n    val x = 1e+\n}"),
    (2, 13, "Put a space after the number", "fun main() {\n    val x = 0b102\n}"),
    (2, 13, "Put a space after the number", "fun main() {\n    val x = 1and 2\n}"),
    # CRLF line ends: same line and column, also after a raw string over several lines
    (4, 19, "single '|'", 'fun main() {\r\n    val s = """a\r\n  b"""; println(s)\r\n    println(1 + 2 | 3)\r\n}\r'),
    (2, 44, "this string is never closed", 'fun main() {\n    println("x ${if (true) { 1 } else { 2 }")\n}'),
]


def mutate(rng, text):
    kind = rng.randrange(3)
    marks = [i for i, c in enumerate(text) if c in "()[]{}\"'`*/$=,"]
    at = rng.choice(marks)
    if kind == 0:
        return text[:at] + text[at + 1:]
    piece = rng.choice(["(", ")", "[", "]", "{", "}", '"', "'", "`", "/*", "*/", "$", "=", "|", "^", "~", "#", ";", ":", "<", ">", "&", ",", " 1", ' "s"', "\\", '"""', "${"])
    if kind == 1:
        return text[:at] + piece + text[at:]
    return text[:at] + piece + text[at + 1:]


work = tempfile.mkdtemp()
try:
    # everything kotlinc accepts passes
    valid = [os.path.join(HERE, "check", "nasty.kt")]
    valid += sorted(os.path.join(HERE, "run", f) for f in os.listdir(os.path.join(HERE, "run")) if f.endswith(".kt"))
    rc, out, err = run_checker(*valid)
    check(rc == 0 and out == "CHECK OK\n" and err == "", "valid files refused: rc=%d %s" % (rc, err[:1500]))
    # and kotlinc accepts them, each on its own (they share names)
    for n, src in enumerate(valid):
        found = kotlinc_errors([src], os.path.join(work, "v%d" % n))
        check(not found, "%s is not valid Kotlin, so it proves nothing" % os.path.basename(src))

    # the same file with CRLF line ends passes too
    p = os.path.join(work, "Crlf.kt")
    with open(valid[0], "rb") as f:
        data = f.read().replace(b"\n", b"\r\n")
    with open(p, "wb") as f:
        f.write(data)
    rc, out, err = run_checker(p)
    check(rc == 0, "CRLF file refused: %s" % err[:800])

    # each broken one is refused at the right place, and kotlinc agrees
    paths = []
    for i, (line, col, part, text) in enumerate(BROKEN):
        p = os.path.join(work, "B%d.kt" % i)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text + "\n")
        paths.append(p)
        rc, out, err = run_checker(p)
        want = "%s:%d:%d \u2014 " % (p, line, col)
        # one report: its first line says where, and it or its hint says what
        hit = [r for r in err.split("proar_ktcheck halt!") if want in r.split("\n")[0] and part in r]
        check(rc == 1 and hit and "Hint: " in err and "^" in err, "broken case %d (%s at %d:%d): rc=%d %s" % (i, part, line, col, rc, err[:700]))
    for i, p in enumerate(paths):
        with open(p, encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(work, "K%d.kt" % i), "w", encoding="utf-8") as f:
            f.write("package b%d\n%s" % (i, text))
    together = kotlinc_errors([os.path.join(work, "K%d.kt" % i) for i in range(len(paths))], os.path.join(work, "kb"))
    for i in range(len(paths)):
        name = "K%d.kt" % i
        if name not in together:
            alone = kotlinc_errors([os.path.join(work, name)], os.path.join(work, "one%d" % i))
            check(name in alone, "broken case %d: kotlinc accepts it, so the checker must not refuse it" % i)

    # many problems in one file are all reported, up to 50
    p = os.path.join(work, "Many.kt")
    with open(p, "w") as f:
        f.write("fun main() {\n" + "    val x = 1 | 2\n" * 60 + "}\n")
    rc, out, err = run_checker(p)
    check(rc == 1 and err.count("proar_ktcheck halt!") == 50 and "...and 10 more" in err and "60 error(s)" in err, "many errors: rc=%d %s" % (rc, err[-400:]))

    # random damage: whatever the checker refuses, kotlinc must refuse
    rng = random.Random(1)
    with open(valid[0], encoding="utf-8") as f:
        base = f.read().split("\n", 1)[1]
    flagged = []
    for i in range(MUTANTS):
        p = os.path.join(work, "M%d.kt" % i)
        with open(p, "w", encoding="utf-8") as f:
            f.write("package m%d\n%s" % (i, mutate(rng, base)))
        rc, out, err = run_checker(p)
        check(rc in (0, 1), "mutant %d: the checker died with %d: %s" % (i, rc, err[-300:]))
        if rc == 1:
            flagged.append((i, p, err))
    together = kotlinc_errors([p for _, p, _ in flagged], os.path.join(work, "mb")) if flagged else set()
    again = [(i, p, err) for i, p, err in flagged if os.path.basename(p) not in together]
    for i, p, err in again:
        alone = kotlinc_errors([p], os.path.join(work, "m%d" % i))
        if os.path.basename(p) not in alone:
            shutil.copy(p, os.path.join(tempfile.gettempdir(), "ktcheck_false_M%d.kt" % i))
            check(False, "mutant %d: refused, but kotlinc accepts it: %s" % (i, err[:600]))
finally:
    shutil.rmtree(work, ignore_errors=True)
print("KTCHECK %s bad=%d (%d valid files, %d broken cases, %d mutants, %d refused)" % ("OK" if not bad else "FAILED", len(bad), len(valid), len(BROKEN), MUTANTS, len(flagged)))
sys.exit(1 if bad else 0)
