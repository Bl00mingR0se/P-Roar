#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Differential test of tools/proar_ninja.inq against the real ninja.

usage: check_ninja.py PATH/TO/proar_ninja      (PROAR_EMU for qemu)

Each scenario runs under both tools in twin folders. After every step the
commands that ran (each appends its name to ran.log), success or failure, and
every produced file must match. Depfiles are left out of the file comparison:
ninja moves them into .ninja_deps, proar_ninja keeps them and reads them itself.
"""
import json, os, shutil, subprocess, sys, tempfile, time

EMU = os.environ.get("PROAR_EMU", "").split()
TOOL = os.path.abspath(sys.argv[1])
REAL = shutil.which(os.environ.get("REAL_NINJA", "ninja"))
if not REAL:
    sys.exit("check_ninja: the real ninja is needed")
SKIP = {".ninja_log", ".ninja_deps", ".proar_ninja_log", ".proar_ninja_lock", "ran.log"}
bad = 0


def sh(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600)


def ours(d, targets, flags):
    return sh(EMU + [TOOL, "build", "build.ninja", *flags, *targets], d)


def real(d, targets, flags):
    return sh([REAL, "-j1", *flags, *targets], d)


def write(d, files):
    for name, text in files.items():
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if text is None:
            if os.path.exists(p):
                os.remove(p)
        else:
            with open(p, "w") as f:
                f.write(text)


def snapshot(d):
    out = {}
    for root, _, names in os.walk(d):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), d)
            if n in SKIP or rel.endswith(".d"):
                continue
            with open(os.path.join(root, n), "rb") as f:
                out[rel] = f.read()
    return out


def ran(d):
    p = os.path.join(d, "ran.log")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        got = f.read().split()
    os.remove(p)
    return sorted(got)


def fail(what, detail=""):
    global bad
    bad += 1
    print("FAIL", what)
    if detail:
        print("     " + str(detail)[:600].replace("\n", "\n     "))


def scenario(name, files, steps, strict_ran=True):
    """steps: (changes, targets, flags, expect_ok)"""
    with tempfile.TemporaryDirectory() as tmp:
        dirs = [os.path.join(tmp, "ours"), os.path.join(tmp, "real")]
        for d in dirs:
            os.makedirs(d)
            write(d, files)
        for i, (changes, targets, flags, ok) in enumerate(steps):
            time.sleep(0.05)
            for d in dirs:
                write(d, changes)
            a, b = ours(dirs[0], targets, flags), real(dirs[1], targets, flags)
            where = f"{name} step {i + 1}"
            if (b.returncode == 0) != ok:
                fail(where + " (the scenario's own expectation)", b.stdout + b.stderr)
            if a.returncode < 0 or a.returncode >= 124 or "PROAR_NINJA BUILD" not in a.stdout and ok:
                fail(where + f": proar_ninja did not end cleanly ({a.returncode})", a.stdout + a.stderr)
                return
            if (a.returncode == 0) != (b.returncode == 0):
                fail(where + f": exit {a.returncode}, ninja {b.returncode}",
                     a.stdout + a.stderr + "--- ninja:\n" + b.stdout)
                return
            ra, rb = ran(dirs[0]), ran(dirs[1])
            if strict_ran and ra != rb:
                fail(where + f": ran {ra[:12]} ({len(ra)}), ninja ran {rb[:12]} ({len(rb)})",
                     a.stdout + a.stderr)
                return
            sa, sb = snapshot(dirs[0]), snapshot(dirs[1])
            if ok and sa != sb:
                diff = [k for k in set(sa) | set(sb) if sa.get(k) != sb.get(k)]
                fail(where + f": files differ: {sorted(diff)[:8]}",
                     {k: (sa.get(k, b'-')[:80], sb.get(k, b'-')[:80]) for k in sorted(diff)[:3]})
                return
    print("ok  ", name)


def S(changes=None, targets=(), flags=(), ok=True):
    return (changes or {}, list(targets), list(flags), ok)


CAT = "rule cat\n  command = echo $out >> ran.log && cat $in > $out\n"

scenario("chain", {"build.ninja": CAT + "build a.o: cat a.c\nbuild b.o: cat b.c\n"
                   "build app: cat a.o b.o\ndefault app\n", "a.c": "A\n", "b.c": "B\n"},
         [S(), S(), S({"a.c": "A2\n"}), S({"b.c": "B\n"}), S({"a.o": None}), S({"app": None}), S()])

scenario("depfile", {"build.ninja": "rule cc\n  command = echo $out >> ran.log && cat $in > $out && "
                     "if [ -f g.h ]; then cat g.h >> $out; fi && cat h.h >> $out && "
                     "printf '%s: h.h \\\\\\n g.h\\n' $out > $out.d\n  depfile = $out.d\n"
                     "build x.o: cc x.c\n", "x.c": "x\n", "h.h": "h\n", "g.h": "g\n"},
         [S(), S(), S({"h.h": "h2\n"}), S(), S({"g.h": None}), S({"x.o.d": None}), S()])

scenario("deps-gcc", {"build.ninja": CAT + "rule cc\n  command = echo $out >> ran.log && cat $in h.h > $out && "
                      "echo \"$out: h.h\" > $out.d\n  depfile = $out.d\n  deps = gcc\n"
                      "build x.o: cc x.c\nbuild y: cat x.o\n", "x.c": "x\n", "h.h": "h\n"},
         [S(), S(), S({"h.h": "h2\n"}), S(), S({"x.c": "x3\n"}), S()])

scenario("restat", {"build.ninja": "rule gen\n  command = echo $out >> ran.log && (cmp -s $in $out || cp $in $out)\n"
                    "  restat = 1\n" + CAT + "build mid: gen src\nbuild fin: cat mid\n", "src": "1\n"},
         [S(), S(), S({"src": "1\n"}), S(), S({"src": "2\n"}), S()])

scenario("edge kinds", {"build.ninja": "rule two\n  command = echo $out >> ran.log && cat $in > o1 && "
                        "cat $in > o2 && echo x > imp.out\n" + CAT +
                        "build o1 o2 | imp.out: two in1 | extra.h\nbuild ord.stamp: cat ord.src\n"
                        "build lib: cat o1 || ord.stamp\nbuild chk: cat val.src\n"
                        "build fin: cat lib imp.out |@ chk\ndefault fin\n",
                        "in1": "1\n", "extra.h": "e\n", "ord.src": "o\n", "val.src": "v\n"},
         [S(), S(), S({"extra.h": "e2\n"}), S({"ord.src": "o2\n"}), S({"val.src": "v2\n"}),
          S({"o2": None}), S({"imp.out": None}), S({"in1": "9\n"}), S()])

scenario("phony", {"build.ninja": CAT + "build all: phony p q\nbuild p: cat ps\nbuild q: cat qs\n"
                   "build alias: phony p\nbuild noinputs: phony\nbuild uses: cat ps | noinputs\n"
                   "default all\n", "ps": "p\n", "qs": "q\n"},
         [S(), S(), S({"p": None}, ["alias"]), S(targets=["uses"]), S(targets=["uses"]),
          S({"ps": "p2\n"}, ["q"]), S()])

CHG = ("flag = %s\nrule cat\n  command = echo $out >> ran.log && echo $flag > $out\n"
       "rule genr\n  command = echo $out >> ran.log && echo $flag > $out\n  generator = 1\n"
       "build x: cat\nbuild y: genr\n")
scenario("command change", {"build.ninja": CHG % "A"},
         [S(), S(), S({"build.ninja": CHG % "B"}), S()])

RSP = ("rule link\n  command = echo $out >> ran.log && cat $out.rsp > $out\n  rspfile = $out.rsp\n"
       "  rspfile_content = $in -- $flags\nbuild z: link a b c\n  flags = %s\n")
scenario("rspfile", {"build.ninja": RSP % "-O2", "a": "", "b": "", "c": ""},
         [S(), S(), S({"build.ninja": RSP % "-O3"}), S()])

scenario("include and subninja",
         {"build.ninja": "v = outer\nrule show\n  command = echo $out >> ran.log && echo $v $w > $out\n"
          "include inc.ninja\nsubninja sub.ninja\nbuild m: show\n"
          "build m2: show\n  v = edge\n", "inc.ninja": "w = included\n",
          "sub.ninja": "v = inner\nbuild s: show\n"},
         [S(), S()])

scenario("escapes",
         {"build.ninja": "rule cp\n  command = echo escapes >> ran.log && cp $in $out\n"
          "build with$ space.out: cp with$ space.in\nbuild dollar.out: cp a$$b.in\n"
          "build sub/dir/colon$:x: cp ./plain\nlong = one $\n    two\n"
          "rule ec\n  command = echo $out >> ran.log && echo '$long' '$$HOME' > $out\nbuild e.out: ec\n"
          "rule nl\n  command = echo $out >> ran.log && printf '%s' \"$in_newline\" > $out\n"
          "build lines: nl plain with$ space.in\n",
          "with space.in": "s\n", "a$b.in": "d\n", "plain": "p\n"},
         [S(), S(), S({"with space.in": "s2\n"}), S()])

FAILS = ("rule boom\n  command = echo $out >> ran.log && false\n" + CAT +
         "build f1: boom\nbuild ok1: cat s\nbuild dep: cat f1\nbuild ok2: cat s\ndefault f1 ok1 dep ok2\n")
scenario("failure, keep going", {"build.ninja": FAILS, "s": "s\n"},
         [S(flags=["-k0"], ok=False), S(flags=["-k0"], ok=False), S(targets=["ok1"])])
scenario("failure, stop at first", {"build.ninja": FAILS, "s": "s\n"},
         [S(flags=["-k1"], ok=False)], strict_ran=False)

scenario("partial output after failure",
         {"build.ninja": "rule maybe\n  command = echo $out >> ran.log && cat $in > $out && ! grep -q bad $in\n"
          "build p: maybe src\n", "src": "good\n"},
         [S(), S({"src": "bad\n"}, ok=False), S(ok=False), S({"src": "good2\n"}), S()])

scenario("killed by a signal",
         {"build.ninja": "rule k\n  command = echo $out >> ran.log && echo half > $out && kill -9 $$$$\n"
          "build p: k\n"}, [S(ok=False), S(ok=False)])

scenario("cycle", {"build.ninja": CAT + "build a: cat b\nbuild b: cat a\n"}, [S(ok=False)])
scenario("missing input", {"build.ninja": CAT + "build x: cat nope\n"}, [S(ok=False)])
scenario("two rules for one output", {"build.ninja": CAT + "build x: cat s\nbuild x: cat s\n", "s": ""},
         [S(ok=False)])
scenario("made-up rule variable", {"build.ninja": "rule r\n  command = true\n  x = 1\nbuild y: r\n"},
         [S(ok=False)])
scenario("unknown rule", {"build.ninja": "build x: nothing s\n", "s": ""}, [S(ok=False)])

scenario("dyndep",
         {"build.ninja": "rule scan\n  command = echo $out >> ran.log && "
          "printf 'ninja_dyndep_version = 1\\nbuild obj: dyndep | gen.h\\n' > $out\n"
          "rule cc\n  command = echo $out >> ran.log && cat $in gen.h > $out\n" + CAT +
          "build gen.h: cat h.src\nbuild obj.dd: scan src\nbuild obj: cc src || obj.dd\n  dyndep = obj.dd\n"
          "default obj\n", "h.src": "H\n", "src": "S\n"},
         [S(), S(), S({"h.src": "H2\n"}), S(), S({"src": "S2\n"}), S()])

N = 1200
big = [CAT, "pool small\n  depth = 3\n"]
for k in range(N):
    big.append(f"build obj/{k}.o: cat src/{k}.c\n  pool = small\n")
big.append("build big.out: cat " + " ".join(f"obj/{k}.o" for k in range(N)) + "\n")
files = {"build.ninja": "".join(big)}
files.update({f"src/{k}.c": f"{k}\n" for k in range(N)})
scenario(f"{N} edges, one {N}-input link", files, [S(), S(), S({"src/777.c": "changed\n"})])


scenario("builddir and variables in paths",
         {"build.ninja": "root = src\nbuilddir = out\no = $builddir/obj\n" + CAT +
          "build $o/./x: cat $root/sub/../x.c\nbuild ${o}/y: cat ${root}/y.c $o/x\ndefault $o/y\n",
          "src/x.c": "x\n", "src/y.c": "y\n", "src/sub/keep": ""},
         [S(), S(), S({"src/x.c": "x2\n"}), S(), S(targets=["out/obj/x"]), S()])

scenario("depfile with spaces",
         {"build.ninja": "rule cc\n  command = echo dep >> ran.log && cat $in > $out && cat 'h h.h' >> $out && "
          "printf '%%s: h\\\\ h.h\\n' 'x\\ y.o' > 'x y.o.d'\n  depfile = x y.o.d\n  deps = gcc\n"
          "build x$ y.o: cc x.c\n", "x.c": "x\n", "h h.h": "h\n"},
         [S(), S(), S({"h h.h": "h2\n"}), S()])

scenario("unknown target", {"build.ninja": CAT + "build x: cat s\n", "s": ""},
         [S(targets=["nope"], ok=False), S(targets=["x"]), S(targets=["s"])])
scenario("unknown default", {"build.ninja": CAT + "build x: cat s\ndefault nope\n", "s": ""}, [S(ok=False)])
scenario("order-only is not a trigger",
         {"build.ninja": CAT + "build stamp: cat t\nbuild x: cat s || stamp\n", "s": "s\n", "t": "t\n"},
         [S(), S({"t": "t2\n"}), S({"stamp": None}), S()])


def tools_checks():
    with tempfile.TemporaryDirectory() as d:
        write(d, {"build.ninja": CAT + "build o/a: cat s\nbuild b: cat o/a\ndefault b\n", "s": "1\n"})
        r = sh(EMU + [TOOL, "-t", "compdb", "build.ninja"], d)
        q = sh([REAL, "-t", "compdb"], d)
        try:
            a = sorted((e["command"], e["file"]) for e in json.loads(r.stdout))
            b = sorted((e["command"], e["file"]) for e in json.loads(q.stdout))
            if a != b:
                fail("-t compdb", f"{a} vs {b}")
            else:
                print("ok   -t compdb")
        except Exception as e:
            fail("-t compdb", f"{e}: {r.stdout}{r.stderr}")
        x = ours(d, [], [])
        r = sh(EMU + [TOOL, "-t", "query", "build.ninja", "o/a"], d)
        if x.returncode or r.returncode or "s" not in r.stdout or "b" not in r.stdout:
            fail("-t query", r.stdout + r.stderr)
        else:
            print("ok   -t query")
        r = sh(EMU + [TOOL, "-t", "graph", "build.ninja"], d)
        if r.returncode or not r.stdout.startswith("digraph") or "o/a" not in r.stdout:
            fail("-t graph", r.stdout + r.stderr)
        else:
            print("ok   -t graph")
        r = sh(EMU + [TOOL, "-t", "clean", "build.ninja"], d)
        left = sorted(n for n in snapshot(d) if n != "build.ninja")
        if r.returncode or left != ["s"]:
            fail("-t clean", f"{left} {r.stdout}{r.stderr}")
        else:
            print("ok   -t clean")
        # a log cut off mid-line must not break or confuse the next build
        ours(d, [], [])
        log = os.path.join(d, ".proar_ninja_log")
        data = open(log, "rb").read()
        open(log, "wb").write(data[:-7])
        r = ours(d, [], [])
        s = ours(d, [], [])
        if r.returncode or s.returncode or "built=0 " not in s.stdout:
            fail("damaged log", r.stdout + r.stderr + s.stdout)
        else:
            print("ok   damaged log")


def harness_check():
    """The way tools/proar_harness_kernel_arm64.sh calls it."""
    with tempfile.TemporaryDirectory() as d:
        write(d, {"build.ninja": "ninja_required_version = 1.12\nhcache = hc.bin\n"
                  "rule cc_one\n  command = cp $in $out\n"
                  "rule scan\n  command = test -f $out || cp $in $out\n  restat = 1\n"
                  "build h.scan: scan h.h\nbuild a.o: cc_one a.c | h.scan\nbuild b.o: cc_one b.c\n",
                  "a.c": "a\n", "b.c": "b\n", "h.h": "h\n"})
        for flags in (["-k1"], ["-k0"]):
            r = ours(d, [], flags)
            if r.returncode or "PROAR_NINJA BUILD OK" not in r.stdout:
                fail("harness " + flags[0], r.stdout + r.stderr)
                return
        if "built=0 " not in r.stdout:
            fail("harness rerun built something", r.stdout)
            return
        print("ok   harness usage")


# ---- a manifest that a build statement writes: it is brought up to date first ----
GEN = ("rule gen\n  command = echo $out >> ran.log && cat rules.in list.in > $out\n  generator = 1\n"
       "rule cat\n  command = echo $out >> ran.log && cat $in > $out\n"
       "build build.ninja: gen rules.in list.in\nbuild rules.in list.in: phony\n")
ONE = "build a.o: cat a.c\n"
TWO = ONE + "build b.o: cat b.c\n"
scenario("manifest rebuild", {"rules.in": GEN, "list.in": ONE, "build.ninja": GEN + ONE, "a.c": "A\n", "b.c": "B\n"},
         [S(), S(), S({"list.in": TWO}), S(), S({"list.in": TWO}, ["b.o"]), S({"list.in": ONE}), S()])

tools_checks()
harness_check()
print(f"NINJA {'OK' if bad == 0 else 'FAILED'} bad={bad}")
sys.exit(1 if bad else 0)
