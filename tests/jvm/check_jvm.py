#!/usr/bin/env python3
"""proar_jvm (kotlinc in packets) against kotlinc on everything at once.

usage: check_jvm.py BINDIR [--seeds N]
BINDIR holds proar_jvm, proar_kotlin, proar_kpack and proar_zip.
Needs KOTLINC, KOTLIN_STDLIB and java/javac/javap on the path, and JAVA_BASE_JAR:
a jar of the java.base classes, standing in for android.jar (proar_jvm compiles
with -no-jdk, so the class path has to bring the Java classes).

For each project both builds must succeed, hold the same classes with the same
bytecode, and print the same when run (javac compiles the Java files against
each). Packets are made as small as the dependencies allow, to stress the
ordering.
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KOTLINC = os.environ["KOTLINC"]
STDLIB = os.environ["KOTLIN_STDLIB"]
CLASSPATH = os.environ["JAVA_BASE_JAR"] + ":" + STDLIB
ENV = {k: v for k, v in os.environ.items() if k not in ("JAVA_TOOL_OPTIONS", "_JAVA_OPTIONS", "JAVA_OPTS")}
BAD = 0


def fail(what, why=""):
    global BAD
    BAD += 1
    print(f"BAD {what}: {why[-3000:]}", flush=True)


def sh(cmd, cwd=None, timeout=900, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, capture_output=True, text=True, errors="replace", timeout=timeout)


def listing(jar, out):
    """class name -> its bytecode without constant pool numbers"""
    with zipfile.ZipFile(jar) as z:
        names = sorted(n for n in z.namelist() if n.endswith(".class"))
        z.extractall(out, names)
    found = {}
    for n in names:
        r = sh(["javap", "-c", "-p", "-s", os.path.join(out, n)])
        found[n] = re.sub(r"#\d+(, *\d+)?", "#", r.stdout.split("\n", 1)[1] if r.stdout.startswith("Compiled") else r.stdout)
    return found


def run_app(jar, java, main, work, name):
    classes = os.path.join(work, name + "-java")
    os.makedirs(classes)
    cp = jar + ":" + STDLIB
    if java:
        r = sh(["javac", "-d", classes, "-cp", cp, *java])
        if r.returncode:
            return None, "javac: " + r.stderr
    r = sh(["java", "-cp", cp + ":" + classes, main], timeout=60)
    return (r.returncode, r.stdout), r.stderr


def java_env(how):
    """proar_jvm finds Java through JAVACMD, then JAVA_HOME, then PATH"""
    env = {k: v for k, v in ENV.items() if k not in ("JAVACMD", "JAVA_HOME")}
    java = os.path.realpath(shutil.which("java"))
    if how == "JAVA_HOME":
        env["JAVA_HOME"] = os.path.dirname(os.path.dirname(java))
    if how == "JAVACMD":
        env["JAVACMD"] = java
    return env


def compare(bindir, label, files, main, packet_bytes, want_packets=0, find="PATH"):
    """files: paths of .kt and .java"""
    work = tempfile.mkdtemp(prefix="jvm-")
    try:
        kt = [f for f in files if f.endswith(".kt")]
        java = [f for f in files if f.endswith(".java")]
        whole = os.path.join(work, "whole.jar")
        r = sh([KOTLINC, "-no-jdk", "-jvm-target", "21", "-module-name", "main", "-classpath", CLASSPATH, "-d", whole, *kt, *java])
        if r.returncode:
            fail(label, "kotlinc rejects the test project: " + r.stderr)
            return
        sources = os.path.join(work, "sources.txt")
        with open(sources, "w") as f:
            f.write("".join(p + "\n" for p in files))
        os.makedirs(os.path.join(work, "w"))
        packed = os.path.join(work, "packed.jar")
        r = sh([os.path.join(bindir, "proar_jvm"), KOTLINC, CLASSPATH, packed, os.path.join(work, "w"), sources, str(packet_bytes)], env=java_env(find))
        if r.returncode:
            fail(label, f"proar_jvm rc={r.returncode}: {r.stdout}{r.stderr}")
            return
        if "compiling without" in r.stdout:
            fail(label, "no class cache: " + r.stdout)
        m = re.search(r"in (\d+) packets", r.stdout)
        packets = int(m.group(1)) if m else 0
        if packets < want_packets:
            fail(label, f"expected at least {want_packets} packets, got {packets}")
        a = listing(whole, os.path.join(work, "a"))
        b = listing(packed, os.path.join(work, "b"))
        if sorted(a) != sorted(b):
            fail(label, f"classes differ: only at once {set(a) - set(b)}, only packets {set(b) - set(a)}")
            return
        for n in a:
            if a[n] != b[n]:
                x, y = a[n].split("\n"), b[n].split("\n")
                at = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                fail(label, f"bytecode of {n} differs: {x[at:at + 3]} / {y[at:at + 3]}")
                return
        first, why1 = run_app(whole, java, main, work, "a")
        second, why2 = run_app(packed, java, main, work, "b")
        if first is None or first[0] != 0 or not first[1]:
            fail(label, "the all-at-once build does not run: " + why1)
        elif first != second:
            fail(label, f"outputs differ: {first} / {second} {why2}")
        else:
            print(f"OK {label}: {packets} packets", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def unused_imports(bindir):
    """An import nothing uses still needs its package to be there, or kotlinc
    stops. The files that name these packages come first in the list."""
    d = tempfile.mkdtemp(prefix="imports-")
    try:
        sources = {
            "Main.kt": "package start\nimport p.q.*\nimport r.*\nimport u.Box.inner\nfun main() { println(one()) }\n",
            "One.kt": "package start\nimport s.t.*\nfun one(): Int = 1\n",
            "Pq.kt": "package p.q\nfun pq(): Int = 2\n",
            "Rs.kt": "package r.s\nfun rs(): Int = 3\n",
            "St.kt": "package s.t\nimport start.*\nfun st(): Int = 4\n",
            "Box.kt": "package u\nobject Box { val inner: Int = 5 }\n",
        }
        paths = []
        for name, text in sources.items():
            paths.append(os.path.join(d, name))
            with open(paths[-1], "w") as f:
                f.write(text)
        compare(bindir, "unused imports", paths, "start.MainKt", 1, 4)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---- random projects: files that reference each other in the ways kotlin allows
def project(seed, out):
    r = random.Random(seed)
    packages = ["", "a", "a.b", "c"] if r.random() < 0.3 else ["g.x", "g.y", "g.x.z"]
    count = r.randrange(4, 10)
    items = []          # (file, package, kind, name)
    files = []
    for i in range(count):
        pkg = r.choice(packages)
        head, imports, body = [], set(), []
        if pkg:
            head.append(f"package {pkg}")
        usable = [it for it in items if it[1] == pkg or (it[1] and pkg is not None)]
        # the default package cannot be imported
        usable = [it for it in usable if it[1] or pkg == ""]

        def ref(it, expr_name):
            """how file i names something of package it[1]"""
            _, p, _, n = it
            if p == pkg:
                return expr_name
            style = r.choice(["import", "star", "full" if it[2] in ("fun", "val", "object", "class") else "import"])
            if style == "import":
                imports.add(f"import {p}.{n}")
                return expr_name
            if style == "star":
                imports.add(f"import {p}.*")
                return expr_name
            return f"{p}.{expr_name}"

        def use():
            it = r.choice(usable)
            _, p, kind, n = it
            if kind == "fun":
                return ref(it, f"{n}(2)")
            if kind == "val":
                return ref(it, n)
            if kind == "class":
                return ref(it, f"{n}(3).twice()")
            if kind == "object":
                return ref(it, f"{n}.four")
            if kind == "ext":
                if p != pkg:
                    imports.add(f"import {p}.{n}")
                return f"5.{n}()"
            if kind == "op":
                box, bp, opname = n
                q = ref((None, bp, "class", box), f"{box}(1)")
                if p != pkg:
                    imports.add(f"import {p}.{opname}")
                return f"({q} {dict(plus='+', minus='-', times='*')[opname]} 2)"
            if kind == "sealed":
                return ref((None, p, "fun", f"pick_{n}"), f"pick_{n}(1)")
            return "1"

        for j in range(r.randrange(1, 4)):
            kind = r.choice(["fun", "val", "class", "object", "ext", "op", "sealed"])
            name = f"{kind[0]}{i}_{j}"
            total = " + ".join([str(r.randrange(10))] + ([use() for _ in range(r.randrange(0, 3))] if usable else []))
            if kind == "fun":
                body.append(f"fun {name}(n: Int): Int = n + {total}")
            elif kind == "val":
                body.append(f"val {name}: Int = {total}" if r.random() < 0.5 else f"val {name} = {total}")
            elif kind == "class":
                name = f"C{i}_{j}"
                body.append(f"class {name}(val v: Int) {{ fun twice(): Int = v * 2 + {total} }}")
            elif kind == "object":
                name = f"O{i}_{j}"
                body.append(f"object {name} {{ val four: Int = {total} }}")
            elif kind == "ext":
                name = f"e{i}_{j}"
                body.append(f"fun Int.{name}(): Int = this + {total}")
            elif kind == "op":
                boxes = [it for it in usable if it[2] == "class" and (it[1] == pkg or it[1])]
                if not boxes:
                    continue
                box = r.choice(boxes)
                opname = r.choice(["plus", "minus", "times"])
                # one operator of a kind per class and package
                if any(it[2] == "op" and it[3][0] == box[3] and it[3][2] == opname for it in items):
                    continue
                if box[1] != pkg:
                    imports.add(f"import {box[1]}.{box[3]}")
                body.append(f"operator fun {box[3]}.{opname}(k: Int): Int = v + k + {total}")
                items.append((i, pkg, "op", (box[3], box[1], opname)))
                continue
            else:
                name = f"S{i}_{j}"
                body.append(f"sealed class {name} {{ class A : {name}() }}")
                body.append(f"fun pick_{name}(n: Int): Int = if (n > 0) w_{name}(B_{name}()) else w_{name}({name}.A())")
                # a second subclass and the exhaustive when live in their own files
                extra = os.path.join(out, f"F{i}_{j}b.kt")
                with open(extra, "w") as f:
                    f.write((f"package {pkg}\n" if pkg else "") + f"class B_{name} : {name}()\n")
                when = os.path.join(out, f"F{i}_{j}w.kt")
                with open(when, "w") as f:
                    f.write((f"package {pkg}\n" if pkg else "") + f"fun w_{name}(s: {name}): Int = when (s) {{ is {name}.A -> 1\n is B_{name} -> {r.randrange(10)} }}\n")
                files += [extra, when]
                items.append((i, pkg, "sealed", name))
                continue
            items.append((i, pkg, kind, name))
        path = os.path.join(out, f"F{i}.kt")
        with open(path, "w") as f:
            f.write("\n".join(head + sorted(imports) + body) + "\n")
        files.append(path)

    lines, imports = [], set()
    for _, p, kind, n in items:
        if kind == "op" or not p and False:
            continue
        if kind == "ext":
            if p:
                imports.add(f"import {p}.{n}")
            lines.append(f"    total = total * 31 + 7.{n}()")
            continue
        if p:
            imports.add(f"import {p}.{n}")
        if kind == "fun":
            lines.append(f"    total = total * 31 + {n}(1)")
        if kind == "val":
            lines.append(f"    total = total * 31 + {n}")
        if kind == "class":
            lines.append(f"    total = total * 31 + {n}(4).twice()")
        if kind == "object":
            lines.append(f"    total = total * 31 + {n}.four")
        if kind == "sealed":
            if p:
                imports.add(f"import {p}.pick_{n}")
            lines.append(f"    total = total * 31 + pick_{n}(1) + pick_{n}(0)")
    for _, p, kind, n in items:
        if kind == "op":
            box, bp, opname = n
            if bp:
                imports.add(f"import {bp}.{box}")
            if p:
                imports.add(f"import {p}.{opname}")
            lines.append(f"    total = total * 31 + ({box}(2) {dict(plus='+', minus='-', times='*')[opname]} 3)")
    default_package = any(not it[1] for it in items)
    main = os.path.join(out, "Main.kt")
    with open(main, "w") as f:
        f.write(("" if default_package else "package start\n") + "\n".join(sorted(imports)) +
                "\nfun main() {\n    var total = 0\n" + "\n".join(lines) + "\n    println(total)\n}\n")
    files.append(main)
    r.shuffle(files)
    return files, "MainKt" if default_package else "start.MainKt"


def main():
    bindir = os.path.abspath(sys.argv[1])
    seeds = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 20
    app = os.path.join(HERE, "app")
    files = sorted(os.path.join(d, n) for d, _, ns in os.walk(app) for n in ns)
    compare(bindir, "hand-written, smallest packets", files, "app.MainKt", 1, 8)
    compare(bindir, "hand-written, small packets", files, "app.MainKt", 400, 3, "JAVA_HOME")
    compare(bindir, "hand-written, one packet", files, "app.MainKt", 1000000, 1, "JAVACMD")
    unused_imports(bindir)
    ran = skipped = 0
    seed = 0
    while ran < seeds and seed < seeds * 3:
        seed += 1
        d = tempfile.mkdtemp(prefix="proj-")
        try:
            paths, start = project(seed, d)
            r = sh([KOTLINC, "-no-jdk", "-module-name", "main", "-classpath", CLASSPATH, "-d", os.path.join(d, "probe.jar"), *[p for p in paths]])
            if r.returncode:
                skipped += 1
                print(f"skipped seed {seed}: kotlinc rejects the generated project: {r.stderr[:300]}", flush=True)
                continue
            compare(bindir, f"random project {seed}", paths, start, 1 if seed % 2 else 300)
            ran += 1
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if ran < seeds:
        fail("random projects", f"only {ran} of {seeds} could be generated ({skipped} rejected)")
    print(f"JVM {'OK' if BAD == 0 else 'FAILED'} bad={BAD} (hand-written project and {ran} random projects, {skipped} rejected)")
    sys.exit(1 if BAD else 0)


if __name__ == "__main__":
    main()
