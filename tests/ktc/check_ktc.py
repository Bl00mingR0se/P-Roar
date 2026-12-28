#!/usr/bin/env python3
"""P-Roar's Kotlin compiler against kotlinc on a real Java runtime.

usage: check_ktc.py BINDIR [--seeds N]

BINDIR holds proar_ktc and proar_ktgen. kotlinc and java come from PATH (or
env KOTLINC, JAVA). env KOTLIN_STDLIB names kotlin-stdlib.jar, env PROAR_MV
the metadata version to write (2.2).

A program passes only when both compilers' builds start, run under
-Xverify:all and give the same output and exit status. Every program prints
something first, so a JVM that never started cannot look like a pass.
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
SEEDS = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 40
KOTLINC = os.environ.get("KOTLINC", "kotlinc")
JAVA = os.environ.get("JAVA", "java")
STDLIB = os.environ.get("KOTLIN_STDLIB", "/usr/share/java/kotlin-stdlib.jar")
MV = os.environ.get("PROAR_MV", "2.2")

bad = []
ENV = dict(os.environ)
ENV.pop("JAVA_TOOL_OPTIONS", None)


def sh(args, timeout=900):
    return subprocess.run(args, capture_output=True, timeout=timeout, env=ENV)


def check(cond, what):
    if not cond:
        bad.append(what)
        print("BAD:", what)


def jvm(classpath, main):
    r = sh([JAVA, "-Xverify:all", "-cp", classpath + os.pathsep + STDLIB, main], 120)
    err = "\n".join(x for x in r.stderr.decode(errors="replace").split("\n") if "Picked up" not in x and "-Xverify" not in x)
    return r.returncode, r.stdout, err


def facade(path):
    name = os.path.basename(path)[:-3]
    name = "".join(c if c.isalnum() or c == "_" else "_" for c in name)
    cls = name[:1].upper() + name[1:] + "Kt"
    for line in open(path, encoding="utf-8"):
        if line.startswith("package "):
            return line.split()[1] + "." + cls
    return cls


def ours(src, out):
    return sh([os.path.join(BIN, "proar_ktc"), src, out, MV], 120)


def same_run(sources, work):
    """compile every file with both, then compare what the programs do"""
    ref = os.path.join(work, "ref")
    r = sh([KOTLINC, *sources, "-d", ref])
    if r.returncode != 0:
        check(False, "kotlinc rejected a test program: " + r.stderr.decode()[-800:])
        return
    for src in sources:
        name = os.path.basename(src)
        mine = os.path.join(work, "mine_" + name[:-3])
        c = ours(src, mine)
        if c.returncode != 0:
            check(False, "%s: we did not compile it: %s" % (name, c.stderr.decode()[-500:]))
            continue
        a = jvm(ref, facade(src))
        b = jvm(mine, facade(src))
        check(a[1] != b"", "%s: kotlinc's build printed nothing" % name)
        check("VerifyError" not in b[2] and "ClassFormatError" not in b[2] and "NoClassDefFoundError" not in b[2], "%s: the JVM refused our class: %s" % (name, b[2][:800]))
        check((a[0], a[1]) == (b[0], b[1]), "%s: kotlinc's build and ours differ (exit %d and %d)\n  kotlinc: %r\n  ours:    %r\n  kotlinc's error: %s\n  our error: %s" % (name, a[0], b[0], a[1][-600:], b[1][-600:], a[2][:600], b[2][:400]))
        if name.startswith("crash"):
            check(a[0] != 0 and "ArithmeticException" in b[2], "%s: it did not crash" % name)
        else:
            check(a[0] == 0 and b[0] == 0, "%s: did not exit cleanly (kotlinc %d, ours %d): %s" % (name, a[0], b[0], (a[2] or b[2])[:400]))


def ours_all(sources, out):
    return sh([os.path.join(BIN, "proar_ktc"), *sources, out, MV], 600)


def files_in(folder):
    return sorted(os.path.relpath(os.path.join(d, f), folder) for d, ds, fs in os.walk(folder) for f in fs + ds)


def same_program(sources, main, work):
    """many source files that make one program, compiled together by each"""
    ref = os.path.join(work, "ref")
    r = sh([KOTLINC, *sources, "-d", ref])
    if r.returncode != 0:
        check(False, "kotlinc rejected a multi-file program: " + r.stderr.decode()[-800:])
        return
    mine = os.path.join(work, "mine")
    c = ours_all(sources, mine)
    label = os.path.basename(work)
    if c.returncode != 0:
        check(False, "%s: we did not compile it: %s" % (label, c.stderr.decode()[-500:]))
        return
    a = jvm(ref, main)
    b = jvm(mine, main)
    check(a[1] != b"", "%s: kotlinc's build printed nothing" % label)
    check((a[0], a[1]) == (b[0], b[1]), "%s: kotlinc's build and ours differ (exit %d and %d)\n  kotlinc: %r\n  ours:    %r\n  our error: %s" % (label, a[0], b[0], a[1][-600:], b[1][-600:], b[2][:600]))
    check(a[0] == 0 and b[0] == 0, "%s: did not exit cleanly: %s" % (label, (a[2] or b[2])[:400]))
    check(not any(".proar-kt" in f for f in files_in(mine)), "%s: the work folder was left behind" % label)


def split_program(seed, old, folder):
    """a random program with its functions spread over several files"""
    g = Gen(seed, old)
    text = g.program().replace("private fun ", "internal fun ")
    r = random.Random(seed + 7919)
    funs = re.split(r"(?m)^(?=(?:internal )?fun )", text)
    funs = [f for f in funs if f.strip()]
    # half of the = functions lose their written result type, so it has to be
    # worked out, often from another file
    for i, f in enumerate(funs):
        if "{\n" not in f.split("\n")[0] and r.random() < 0.6:
            funs[i] = re.sub(r"^((?:internal )?fun \w+\([^)]*\)): \w+ = ", r"\1 = ", f)
    main_fun = funs.pop()
    files = [[] for _ in range(r.randrange(2, 5))]
    for f in funs:
        r.choice(files).append(f)
    files[r.randrange(len(files))].append(main_fun)
    paths = []
    main = None
    for n, part in enumerate(files):
        if not part:
            continue
        path = os.path.join(folder, "s%d_%d.kt" % (seed, n))
        with open(path, "w", encoding="utf-8") as f:
            f.write("package s%d\n" % seed + "".join(part))
        paths.append(path)
        if main_fun in part:
            main = "s%d.S%d_%dKt" % (seed, seed, n)
    r.shuffle(paths)
    return paths, main


# several files: what must stop, and at which file
MULTI_HALTS = [
    ("two functions with one name", "B", {"A": "fun f() = 1", "B": "fun f(x: Int) = 2"}),
    ("two functions with one name", "B", {"A": "private fun f() = 1", "B": "fun f() = 2"}),
    ("unknown function", "B", {"A": "private fun hidden() = 1\nfun open() = hidden()", "B": "fun g() = hidden()"}),
    ("unknown function", "B", {"A": "package a\nfun far() = 1", "B": "package b\nfun g() = far()"}),
    ("write it", "", {"A": "fun a(n: Int) = b(n)", "B": "fun b(n: Int) = a(n)"}),
    ("this import is not in the sources", "A", {"A": "import kotlin.math.abs\nfun g() = 1"}),
    ("this import is not in the sources", "B", {"A": "package a\nprivate fun p() = 1\nfun q() = p()", "B": "import a.p\nfun g() = 1"}),
    ("import aliases are not supported", "B", {"A": "package a\nfun p() = 1", "B": "import a.p as q\nfun g() = q()"}),
    ("more than one * import", "C", {"A": "package a\nfun p() = 1", "B": "package b\nfun p() = 2", "C": "import a.*\nimport b.*\nfun g() = p()"}),
    ("an import and a function of this package", "B", {"A": "package a\nfun p() = 1", "B": "import a.p\nfun p(x: Int) = x\nfun g() = p()"}),
    ("expected Int", "B", {"A": "fun s() = \"text\"", "B": "fun g(): Int = s()"}),
]


def multi_tests(work, old):
    base = os.path.join(HERE, "multi")
    for name in sorted(os.listdir(base)):
        d = os.path.join(work, "multi_" + name)
        os.mkdir(d)
        src = [os.path.join(base, name, f) for f in sorted(os.listdir(os.path.join(base, name)))]
        same_program(src, "app.main.MainKt", d)
    for seed in range(SEEDS // 5):
        d = os.path.join(work, "split%d" % seed)
        os.mkdir(d)
        paths, main = split_program(seed, old, d)
        same_program(paths, main, d)
    for i, (why, where, sources) in enumerate(MULTI_HALTS):
        d = os.path.join(work, "mhalt%d" % i)
        os.mkdir(d)
        paths = []
        for n, text in sources.items():
            paths.append(os.path.join(d, n + ".kt"))
            with open(paths[-1], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        out = os.path.join(d, "out")
        c = ours_all(paths, out)
        msg = c.stderr.decode(errors="replace")
        place = (where + ".kt:") if where else ".kt:"
        check(c.returncode == 1 and why in msg and place in msg, "several-file halt %d (%s): rc=%d %s" % (i, why, c.returncode, msg[-300:]))
        check(files_in(out) == [], "several-file halt %d left something behind: %s" % (i, files_in(out)))
    # two broken files are both reported; a good one among them is not built
    d = os.path.join(work, "broken")
    os.mkdir(d)
    paths = []
    for n, text in (("Good", "fun g() = 1"), ("Bad1", "fun a() {"), ("Bad2", "fun b() = \"")):
        paths.append(os.path.join(d, n + ".kt"))
        with open(paths[-1], "w", encoding="utf-8") as f:
            f.write(text + "\n")
    out = os.path.join(d, "out")
    c = ours_all(paths, out)
    msg = c.stderr.decode(errors="replace")
    check(c.returncode == 1 and "Bad1.kt:" in msg and "Bad2.kt:" in msg, "two broken files: rc=%d %s" % (c.returncode, msg[-300:]))
    check(files_in(out) == [], "broken files left something behind: %s" % files_in(out))
    # the files can be named in a list
    listing = os.path.join(d, "list.txt")
    with open(listing, "w") as f:
        f.write(paths[0] + "\n")
    out = os.path.join(d, "listed")
    c = ours_all(["@" + listing], out)
    check(c.returncode == 0 and "GoodKt.class" in files_in(out), "a file list: rc=%d %s" % (c.returncode, c.stderr.decode()[-300:]))


# ---------------------------------------------------------------- random programs
class Gen:
    def __init__(self, seed, old=False):
        self.old = old
        self.r = random.Random(seed)
        self.n = 0

    def name(self, p="v"):
        self.n += 1
        return "%s%d" % (p, self.n)

    def lit(self, t):
        r = self.r
        if t == "Int":
            return str(r.choice([0, 1, 2, 3, 5, 7, 100, 127, 128, 32767, 32768, 65536, 2147483647, r.randrange(1000), r.randrange(2**31)]))
        if t == "Long":
            return str(r.choice([0, 1, 2, 3, 1000, 2**31, 2**32, 2**63 - 1, r.randrange(2**62)])) + "L"
        if t == "Boolean":
            return r.choice(["true", "false"])
        return '"%s"' % r.choice(["", "a", "b", "ab", "x y", "0", "true", "é✓"])

    def var(self, scope, t, writable=False):
        c = [n for n, vt, w in scope if vt == t and (w or not writable)]
        return self.r.choice(c) if c else None

    def expr(self, t, scope, d):
        r = self.r
        if d > 3 or r.random() < 0.25:
            v = self.var(scope, t)
            return v if v and r.random() < 0.75 else self.lit(t)
        e = lambda ty=t: self.expr(ty, scope, d + 1)
        k = r.randrange(10)
        if k == 0:
            return "(if (%s) %s else %s)" % (e("Boolean"), e(), e())
        if k == 1:
            return "(when { %s -> %s; %s -> %s; else -> %s })" % (e("Boolean"), e(), e("Boolean"), e(), e())
        if k == 2:
            c = [f for f in self.funs if f[2] == t]
            if c:
                f = r.choice(c)
                return "%s(%s)" % (f[0], ", ".join(e(p) for p in f[1]))
        if t == "Int":
            if k == 3:
                return "%s.toInt()" % self.expr("Long", scope, d + 1).join("()")
            if k == 4:
                return "(%s).length" % e("String")
            if k == 5:
                return "(%s).inv()" % e()
            if k == 6:
                return "(-(%s))" % e()
            op = r.choice(["+", "-", "*", "shl", "shr", "ushr", "and", "or", "xor", "/", "%"])
            right = "((%s) or 1)" % e() if op in "/%" else e()
            return "((%s) %s (%s))" % (e(), op, right)
        if t == "Long":
            if k == 3:
                return "(%s).toLong()" % e("Int")
            if k == 6:
                return "(-(%s))" % e()
            op = r.choice(["+", "-", "*", "shl", "shr", "ushr", "and", "or", "xor", "/", "%"])
            if op in ("shl", "shr", "ushr"):
                return "((%s) %s (%s))" % (e(), op, e("Int"))
            if op in ("/", "%"):
                return "((%s) %s ((%s) or 1L))" % (e(), op, e())
            if op in ("and", "or", "xor"):
                return "((%s) %s (%s))" % (e(), op, e())
            other = e(r.choice(["Int", "Long"]))
            a, b = (e(), other) if r.random() < 0.5 else (other, e())
            return "((%s) %s (%s))" % (a, op, b)
        if t == "Boolean":
            if k == 3:
                return "(!(%s))" % e()
            if k == 4:
                num = r.choice(["Int", "Long"])
                lo, hi = e(num), e(num)
                form = r.choice(["(%s)..(%s)", "(%s) until (%s)", "((%s) %% 1000) downTo ((%s) %% 1000)"])
                # "in a downTo b" walks the whole progression in kotlinc's build,
                # so the bounds are kept small; crash_overflow.kt has a huge one
                form = form % (lo, hi)
                return "((%s) %s %s)" % (e(num), r.choice(["in", "!in"]), form)
            if k in (5, 6):
                a, b = r.choice([("Int", "Int"), ("Long", "Long"), ("Int", "Long"), ("Long", "Int"), ("String", "String")])
                return "((%s) %s (%s))" % (e(a), r.choice(["<", "<=", ">", ">="]), e(b))
            if k == 7:
                a = r.choice(["Int", "Long", "String", "Boolean"])
                return "((%s) %s (%s))" % (e(a), r.choice(["==", "!="]), e(a))
            return "((%s) %s (%s))" % (e(), r.choice(["&&", "||", "and", "or", "xor"]), e())
        if k in (3, 4):
            return '"<${%s}|${%s}>"' % (e(r.choice(["Int", "Long", "Boolean"])), e(r.choice(["Int", "Long"])))
        if k == 5:
            return "(%s).toString()" % e(r.choice(["Int", "Long", "Boolean"]))
        return "((%s) + (%s))" % (e(), e(r.choice(["Int", "Long", "Boolean"])))

    def stmts(self, scope, d, loop, left):
        r = self.r
        out = []
        scope = list(scope)
        for _ in range(r.randrange(1, 6 if d < 2 else 3)):
            k = r.randrange(12)
            t = r.choice(["Int", "Int", "Long", "Boolean", "String"])
            if k <= 2:
                n = self.name()
                kw = r.choice(["val", "var"])
                out.append("%s %s: %s = %s" % (kw, n, t, self.expr(t, scope, 1)))
                scope.append((n, t, kw == "var"))
            elif k == 3:
                v = self.var(scope, t, True)
                if v:
                    op = r.choice(["=", "+=", "-=", "*="]) if t in ("Int", "Long") else r.choice(["=", "+="]) if t == "String" else "="
                    rhs = self.expr(t, scope, 1)
                    if t == "String":
                        # keep strings short inside loops
                        rhs = self.expr(t, scope, 3)
                        if op == "+=" and d > 0:
                            op = "="
                    out.append("%s %s %s" % (v, op, rhs))
                    if t in ("Int", "Long") and r.random() < 0.3:
                        out.append(r.choice(["%s++", "%s--", "++%s", "--%s"]) % v)
            elif k == 4 and d < 3:
                out.append("if (%s) {\n%s\n} else {\n%s\n}" % (self.expr("Boolean", scope, 1), self.stmts(scope, d + 1, loop, left), self.stmts(scope, d + 1, loop, left)))
            elif k == 5 and d < 2:
                i = self.name("i")
                num = r.choice(["Int", "Long"])
                suf = "L" if num == "Long" else ""
                a = r.randrange(4)
                form = r.choice(["%d%s..%d%s" % (a, suf, a + r.randrange(4), suf), "%d%s until %d%s" % (a, suf, a + r.randrange(4), suf), "%d%s downTo %d%s" % (a + r.randrange(4), suf, a, suf)])
                out.append("for (%s in %s) {\n%s\n}" % (i, form, self.stmts(scope + [(i, num, False)], d + 1, True, left)))
            elif k == 6 and d < 2:
                c = self.name("c")
                shape = r.choice(["while", "do"])
                body = "%s++\n%s" % (c, self.stmts(scope, d + 1, True, left))
                out.append("var %s = 0" % c)
                if shape == "while":
                    out.append("while (%s < %d) {\n%s\n}" % (c, r.randrange(4), body))
                else:
                    out.append("do {\n%s\n} while (%s < %d)" % (body, c, r.randrange(4)))
            elif k == 7 and loop:
                out.append("if (%s) %s" % (self.expr("Boolean", scope, 1), r.choice(["break", "continue"])))
            elif k == 8 and d < 3:
                s = r.choice(["Int", "Long", "String"])
                tests = ", ".join(self.lit(s) for _ in range(r.randrange(1, 3)))
                inner = loop and not self.old
                out.append("when (%s) {\n%s -> {\n%s\n}\nelse -> {\n%s\n}\n}" % (self.expr(s, scope, 1), tests, self.stmts(scope, d + 1, inner, left), self.stmts(scope, d + 1, inner, left)))
            elif k == 9 and left and d > 0:
                out.append("if (%s) return %s" % (self.expr("Boolean", scope, 1), self.expr(left, scope, 1) if left != "Unit" else ""))
            else:
                out.append("println(%s)" % self.expr(t, scope, 0))
        return "\n".join(out)

    def program(self):
        r = self.r
        self.funs = []
        out = []
        for _ in range(r.randrange(1, 5)):
            name = self.name("f")
            params = [(self.name("p"), r.choice(["Int", "Long", "Boolean", "String"])) for _ in range(r.randrange(4))]
            res = r.choice(["Int", "Long", "Boolean", "String", "Unit"])
            scope = [(n, t, False) for n, t in params]
            head = "%sfun %s(%s)" % (r.choice(["", "", "private ", "internal "]), name, ", ".join("%s: %s" % p for p in params))
            if res != "Unit" and r.random() < 0.3:
                out.append("%s: %s = %s" % (head, res, self.expr(res, scope, 0)))
            else:
                body = self.stmts(scope, 0, False, res)
                if res != "Unit":
                    local = self.expr(res, scope, 1)
                    body += "\nreturn " + local
                out.append("%s%s {\nprint(\"%s;\")\n%s\n}" % (head, "" if res == "Unit" else ": " + res, name, body))
            self.funs.append((name, [t for _, t in params], res))
        main = ['println("start")']
        for name, params, res in self.funs:
            call = "%s(%s)" % (name, ", ".join(self.expr(p, [], 2) for p in params))
            main.append(call if res == "Unit" else "println(%s)" % call)
        main.append(self.stmts([], 0, False, None))
        main.append('println("end")')
        out.append("fun main() {\n%s\n}" % "\n".join(main))
        return "\n".join(out) + "\n"


# ---------------------------------------------------------------- what must halt
HALTS = [
    ("libraries cannot be imported yet", "import kotlin.math.max\nfun main() {}"),
    ("classes are not supported", "fun main() { class A }"),
    ("only top-level functions", "val x = 1"),
    ("only top-level functions", "class A"),
    ("annotations are not supported", "@Deprecated(\"x\") fun f() {}"),
    ("annotations are not supported", "fun main() { @Suppress val x = 1 }"),
    ("cannot tell yet whether kotlinc skips this upper bound", "fun f() = 3\nfun main() { println(1 in 6 / (1 + 1)..f()) }"),
    ("expected )", "fun main() { val a = 1\n println(1 in (a until 3)) }"),
    ("single '=' used inside a condition", "fun main() { var x = 0\n if (x = 1) {} }"),
    ("only top-level functions", "suspend fun f() {}"),
    ("lambdas are not supported", "fun main() { run { } }"),
    ("generic functions are not supported", "fun <T> f(x: Int) {}"),
    ("extension functions are not supported", "fun Int.f() {}"),
    ("default values are not supported", "fun f(x: Int = 1) {}"),
    ("named arguments are not supported", "fun f(x: Int) {}\nfun main() { f(x = 1) }"),
    ("nullable types are not supported", "fun f(x: Int?) {}"),
    ("type not supported yet: Double", "fun f(x: Double) {}"),
    ("floating point numbers", "fun main() { println(1.5) }"),
    ("Char is not supported", "fun main() { println('a') }"),
    ("raw strings are not supported", 'fun main() { println("""x""") }'),
    ("expected Long but found Int", "fun main() { val x: Long = 1 + 2 }"),
    ("expected Int but found Long", "fun main() { val x: Int = 3000000000 }"),
    ("expected Int but found String", "fun f(): Int = \"a\""),
    ("expected String but found Int", "fun f(s: String) {}\nfun main() { f(1) }"),
    ("two values of the same type", "fun main() { val a = 5L\n println(a == 5) }"),
    ("only a var can be changed", "fun main() { val a = 1\n a = 2 }"),
    ("only a var can be changed", "fun f(a: Int) { a += 2 }"),
    ("only a var can be changed", "fun main() { for (i in 1..2) i = 3 }"),
    ("expected Int but found Long", "fun main() { var a = 1\n a += 2L }"),
    ("unknown name: b", "fun main() { if (true) { val b = 1 }\n println(b) }"),
    ("unknown function: g", "fun main() { g() }"),
    ("declared twice: a", "fun main() { val a = 1\n val a = 2 }"),
    ("two functions with one name", "fun f() {}\nfun f(x: Int) {}"),
    ("a return is missing", "fun f(x: Int): Int { if (x > 0) return 1 }"),
    ("an if without else has no value", "fun main() { val x = if (true) 1 }"),
    ("when needs an else branch", "fun f(x: Int): Int = when (x) { 1 -> 2 }"),
    ("branches give different types", "fun f(x: Int) = if (x > 0) 1 else \"a\""),
    ("break and continue only work inside a loop", "fun main() { break }"),
    ("cannot work out the result type", "fun f(n: Int) = if (n > 0) f(n - 1) else 0"),
    ("a continue can jump past this variable", "fun main() { var i = 0\n do { i++\n if (i < 3) continue\n val j = i } while (j < 5) }"),
    ("cannot be stored", "fun main() { val x = println() }"),
    ("a range can only be used", "fun main() { val r = 1..2 }"),
    ("step is not supported", "fun main() { for (i in 1..9 step 2) {} }"),
    ("string is never closed", "fun main() { println(\"a) }"),
    ("comment is never closed", "/* /* */ fun main() {}"),
    ("number is too large", "fun main() { println(9223372036854775808) }"),
    ("labels are not supported", "fun main() { for (i in 1..2) { break@x } }"),
    ("expected a new line or ;", "fun main() { val a = 1 val b = 2 }"),
    ("only supported as statements", "fun main() { var i = 0\n println(++i) }"),
]


# ---------------------------------------------------------------- precedence
def flat_program(seed):
    """long expressions without brackets; the value shows how they grouped"""
    r = random.Random(1000 + seed)

    def atom():
        k = r.randrange(9)
        if k == 0:
            return "-%d.inv()" % r.randrange(50)
        if k == 1:
            return "-v%d" % r.randrange(3)
        if k == 2:
            return "v%d.inv()" % r.randrange(3)
        if k <= 4:
            return "v%d" % r.randrange(3)
        return str(r.randrange(1, 40))

    def chain(ops, lo=0, hi=5):
        out = atom()
        for _ in range(r.randrange(lo, hi)):
            op = r.choice(ops)
            right = str(r.randrange(1, 9)) if op in ("/", "%") else atom()
            out += " %s %s" % (op, right)
        return out

    arithmetic = ["+", "-", "*", "/", "%"]
    all_ops = arithmetic + ["shl", "shr", "ushr", "and", "or", "xor"]

    def test():
        k = r.randrange(6)
        if k == 0:
            return "%s %s %s..%s" % (chain(all_ops), r.choice(["in", "!in"]), chain(arithmetic, 0, 3), chain(arithmetic, 0, 3))
        if k == 1:
            return "%s %s %s until %s" % (chain(all_ops), r.choice(["in", "!in"]), chain(all_ops, 0, 3), chain(arithmetic, 0, 3))
        if k == 2:
            return r.choice(["p", "q", "!p", "!q"])
        return "%s %s %s" % (chain(all_ops), r.choice(["<", "<=", ">", ">="]), chain(all_ops))

    lines = []
    for i in range(250):
        if i % 2:
            e = chain(all_ops, 2, 8)
        else:
            e = test()
            for _ in range(r.randrange(0, 4)):
                e += " %s %s" % (r.choice(["&&", "||", "==", "!="]), test())
        lines.append("    println(%s)" % e)
    head = "fun main() {\n    val v0 = %d\n    val v1 = %d\n    val v2 = %d\n    val p = %s\n    val q = %s\n" % (r.randrange(1, 9), -r.randrange(1, 90), r.randrange(100, 5000), r.choice(["true", "false"]), r.choice(["true", "false"]))
    return head + "\n".join(lines) + "\n}\n"


# a String? used where Kotlin wants a String: kotlinc refuses each of these,
# and so must we
NULL_HALTS = [
    ("expected String but found String?", "fun f(s: String?) { println(s.length) }"),
    ("expected String but found String?", "fun f(s: String?) { val t: String = s }"),
    ("expected String but found Nothing?", "fun f() { val t: String = null }"),
    ("expected String but found String?", "fun f() { val s: String? = \"a\"\n println(s.length) }"),
    ("expected String but found String?", "fun f() { var s: String? = \"a\"\n println(s.length) }"),
    ("expected String but found String?", "fun f(s: String?) { if (s != null) { println(1) }\n println(s.length) }"),
    ("expected String but found String?", "fun f(x: String?) { var s = x\n if (s != null) { s = null\n println(s.length) } }"),
    ("expected String but found String?", "fun f(x: String?) { var s: String? = null\n if (x != null) { s = x }\n println(s.length) }"),
    ("expected String but found String?", "fun f(x: String?) { var s = x\n if (s == null) return\n var i = 0\n while (i < 3) { println(s.length)\n s = null\n i++ } }"),
    ("expected String but found String?", "fun f(x: String?) { var s = x\n if (s == null) return\n for (i in 0..2) { println(s.length)\n s = null } }"),
    ("expected String but found String?", "fun f(s: String?) { val n = s ?: \"d\"\n println(n + s.length) }"),
    ("expected String but found String?", "fun f(s: String?) { if (s != \"a\") println(s.length) }"),
    ("cannot be assigned inside a condition", "fun f(x: String?) { var s = x\n if (s != null && (if (s == \"a\") { s = null\n true } else true)) println(s.length) }"),
    ("expected String but found String?", "fun f(x: String?, z: String?) { var s = x\n if (s != null) { val y = z ?: if (s == \"a\") { s = null\n \"a\" } else \"b\"\n println(y + s.length) } }"),
]


def main():
    work = tempfile.mkdtemp()
    try:
        # hand-written programs, one kotlinc run for all of them
        run = os.path.join(HERE, "run")
        sources = [os.path.join(run, f) for f in sorted(os.listdir(run)) if f.endswith(".kt")]
        # break inside when arrived in Kotlin 1.4
        v = sh([KOTLINC, "-version"])
        found = re.search(r"kotlinc-jvm (\d+)\.(\d+)", (v.stderr + v.stdout).decode())
        check(found is not None, "cannot tell kotlinc's version")
        old = bool(found) and (int(found[1]), int(found[2])) < (1, 4)
        if old:
            print("note: kotlinc is older than 1.4; since14.kt skipped")
            sources = [s for s in sources if not s.endswith("since14.kt")]
        for src in sources:
            d = os.path.join(work, "one_" + os.path.basename(src)[:-3])
            os.mkdir(d)
            same_run([src], d)

        # operators with no brackets, so that only precedence decides
        for seed in range(3):
            d = os.path.join(work, "flat%d" % seed)
            os.mkdir(d)
            p = os.path.join(d, "flat%d.kt" % seed)
            with open(p, "w", encoding="utf-8") as f:
                f.write(flat_program(seed))
            same_run([p], d)

        # random programs; all go through one kotlinc run to save time
        rnd = os.path.join(work, "rnd")
        os.mkdir(rnd)
        files = []
        for seed in range(SEEDS):
            p = os.path.join(rnd, "r%d.kt" % seed)
            with open(p, "w", encoding="utf-8") as f:
                f.write("package r%d\n" % seed + Gen(seed, old).program())
            files.append(p)
        if files:
            same_run(files, rnd)

        multi_tests(work, old)

        # a kotlinc file calls what we compiled: every type, packages, internal
        lib = os.path.join(work, "Lib.kt")
        use = os.path.join(work, "Use.kt")
        with open(lib, "w", encoding="utf-8") as f:
            f.write("package lib.math\n"
                    "fun add(a: Int, b: Long): Long = a + b\n"
                    "fun yes(flag: Boolean): String = if (flag) \"yes\" else \"no\"\n"
                    "fun echo(text: String) { println(\"echo $text\") }\n"
                    "fun nothing() {}\n"
                    "internal fun inner(x: Int) = x + 1\n"
                    "private fun secret(x: Int) = x\n"
                    "fun door(x: Int) = secret(x)\n")
        with open(use, "w", encoding="utf-8") as f:
            f.write("package app\n"
                    "import lib.math.*\n"
                    "fun main() {\n"
                    "    println(add(b = 40L, a = 2))\n"
                    "    println(yes(flag = true) + yes(false))\n"
                    "    echo(text = \"t\")\n"
                    "    nothing()\n"
                    "    println(door(10))\n"
                    "}\n")
        out = os.path.join(work, "lib_out")
        c = ours(lib, out)
        check(c.returncode == 0, "Lib.kt did not compile: " + c.stderr.decode()[-500:])
        both = os.path.join(work, "use_out")
        r = sh([KOTLINC, use, "-cp", out, "-d", both])
        check(r.returncode == 0, "kotlinc cannot call our functions: " + r.stderr.decode()[-800:])
        if r.returncode == 0:
            got = jvm(both + os.pathsep + out, "app.UseKt")
            check(got[0] == 0 and got[1] == b"42\nyesno\necho t\n10\n", "calling our functions from kotlinc's code gave %r %s" % (got[:2], got[2][:400]))
        # and is refused what Kotlin would refuse: private, and internal from
        # another module
        for fn, word in (("secret", b"private"), ("inner", b"internal")):
            with open(use, "w", encoding="utf-8") as f:
                f.write("package app\nimport lib.math.%s\nfun main() { println(%s(1)) }\n" % (fn, fn))
            r = sh([KOTLINC, use, "-cp", out, "-d", os.path.join(work, "no_" + fn)])
            check(r.returncode != 0 and word in r.stderr, "%s is callable from another file: %r" % (fn, r.stderr[-400:]))

        # nullable types cross files and reach the metadata kotlinc reads
        lib = os.path.join(work, "Opt.kt")
        use = os.path.join(work, "UseOpt.kt")
        with open(lib, "w", encoding="utf-8") as f:
            f.write("fun opt(s: String?): String? = if (s == \"x\") null else s\n"
                    "fun sure(s: String?): String = s ?: \"sure\"\n")
        with open(use, "w", encoding="utf-8") as f:
            f.write("fun main() {\n"
                    "    println(opt(null) ?: \"n\")\n"
                    "    println(opt(\"x\") ?: \"n\")\n"
                    "    val r = opt(\"ab\")\n"
                    "    if (r != null) println(r.length)\n"
                    "    println(sure(null) + sure(\"y\").length)\n"
                    "}\n")
        both_dir = os.path.join(work, "opt_both")
        os.mkdir(both_dir)
        same_program([lib, use], "UseOptKt", both_dir)
        out = os.path.join(work, "opt_out")
        c = ours(lib, out)
        check(c.returncode == 0, "Opt.kt did not compile: " + c.stderr.decode()[-500:])
        r = sh([KOTLINC, use, "-cp", out, "-d", os.path.join(work, "opt_use")])
        check(r.returncode == 0, "kotlinc cannot pass null to our String? functions: " + r.stderr.decode()[-800:])
        with open(use, "w", encoding="utf-8") as f:
            f.write("fun main() { println(opt(\"a\").length) }\n")
        r = sh([KOTLINC, use, "-cp", out, "-d", os.path.join(work, "opt_bad")])
        check(r.returncode != 0 and b"nullable" in r.stderr, "our String? result does not look nullable to kotlinc: %r" % r.stderr[-400:])

        # what is not supported stops, with the file and line, and writes nothing
        for i, (why, text) in enumerate(NULL_HALTS):
            p = os.path.join(work, "Null%d.kt" % i)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            r = sh([KOTLINC, p, "-d", os.path.join(work, "nref%d" % i)])
            check(r.returncode != 0, "null case %d: kotlinc accepts it, so the test is wrong" % i)
            out = os.path.join(work, "null%d" % i)
            c = ours(p, out)
            msg = c.stderr.decode(errors="replace")
            check(c.returncode == 1 and why in msg and "Null%d.kt:" % i in msg, "null case %d (%s): rc=%d %s" % (i, why, c.returncode, msg[-300:]))
            left = [f for _, _, fs in os.walk(out) for f in fs]
            check(left == [], "null case %d left files behind: %s" % (i, left))
        for i, (why, text) in enumerate(HALTS):
            p = os.path.join(work, "Halt%d.kt" % i)
            with open(p, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            out = os.path.join(work, "halt%d" % i)
            c = ours(p, out)
            msg = c.stderr.decode(errors="replace")
            check(c.returncode == 1 and why in msg and "Halt%d.kt:" % i in msg, "halt case %d (%s): rc=%d %s" % (i, why, c.returncode, msg[-300:]))
            left = [f for _, _, fs in os.walk(out) for f in fs]
            check(left == [], "halt case %d left files behind: %s" % (i, left))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("KTC %s bad=%d (%d hand-written, %d random programs, %d halt cases; several files: %d split programs, %d halt cases)" % ("OK" if not bad else "FAILED", len(bad), len(sources), SEEDS, len(HALTS), SEEDS // 5, len(MULTI_HALTS)))
    sys.exit(1 if bad else 0)


main()
