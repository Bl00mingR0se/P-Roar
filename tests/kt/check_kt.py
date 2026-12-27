#!/usr/bin/env python3
"""Checks proar_kotlin.
usage: check_kt.py PROAR_KT [KOTLIN_TREE]
Always: the samples in tests/kt must give their .expect output and bad files must halt.
With KOTLIN_TREE (needs tree_sitter and tree_sitter_kotlin): every .kt file is compared,
declaration by declaration, with tree-sitter as an independent parser.
Env: PROAR_EMU="qemu-aarch64 -L SYSROOT" to run an ARM64 binary elsewhere."""
import collections, glob, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EMU = os.environ.get("PROAR_EMU", "").split()
BIN = os.path.abspath(sys.argv[1])

def run(args):
    r = subprocess.run(EMU + [BIN] + args, capture_output=True, timeout=1800)
    return r.returncode, r.stdout.decode(errors="replace"), r.stderr.decode(errors="replace")

bad = 0
def fail(msg):
    global bad
    bad += 1
    print("FAIL " + msg)

for src in sorted(glob.glob(HERE + "/*.kt")):
    code, out, err = run([src])
    out = out.replace("file\t" + src + "\n", "")
    want = open(src[:-3] + ".expect").read()
    if code != 0 or out != want:
        fail("%s exit=%d\n--- got\n%s%s" % (os.path.basename(src), code, out, err))

HALTS = {"open comment": ('fun f() {}\n/* a /* b */\n', "comment is never closed", ":2:1"),
         "open string": ('val a = "x\n', "string is never closed", ":1:9"),
         "open brace": ('class A {\n  fun f() {\n}\n', "bracket is never closed", ":1:9"),
         "extra brace": ('fun f() {}\n}\n', "closing bracket without an opening one", ":2:1")}
for name, (text, why, pos) in HALTS.items():
    with tempfile.TemporaryDirectory() as d:
        open(d + "/b.kt", "w").write(text)
        code, out, err = run([d + "/b.kt"])
        if code != 1 or why not in err or pos not in err or "Hint:" not in err:
            fail("%s: exit=%d %r" % (name, code, err))

# tree-sitter misreads stacked annotation lines before "private fun" as an expression.
# Blanking unindented lines that hold only an annotation changes no declaration, and proar_kotlin
# still reads the original file, so this cannot hide a proar_kotlin mistake.
ANNOTATION_LINE = re.compile(rb"^@[A-Za-z_][\w.]*(\([^\n]*\))?[ \t]*\r?$", re.M)

def oracle(path, P):
    t = P.parse(ANNOTATION_LINE.sub(b"", open(path, "rb").read()))
    if t.root_node.has_error:
        return None
    out = []
    def leaves(n):
        if "comment" in n.type:
            return []
        if n.type in ("string_literal", "multiline_string_literal", "character_literal") or not n.children:
            return [n.text.decode()]
        return [x for c in n.children for x in leaves(c)]
    def esc(s):
        return s.replace("\r", "").replace("\n", "\\n").replace("\t", "\\t")
    def toks(ns):
        return "".join(esc(x) for n in ns for x in leaves(n)).replace(" ", "")
    def mods(n):
        return [x for c in n.children if c.type == "modifiers" for x in leaves(c)]
    def vis(n):
        m = mods(n)
        for v in ("private", "internal", "protected"):
            if v in m:
                return v
        return "public"
    def kid(n, *types):
        return next((c for c in n.children if c.type in types), None)
    def decl(n, pre):
        ch = n.children
        body = kid(n, "class_body", "enum_class_body")
        lam = None
        if body is None and n.type != "companion_object":
            # tree-sitter reads "by X() { body }" as a trailing lambda; Kotlin reads a class body
            d = kid(n, "delegation_specifiers")
            x = d
            while x is not None and x.children and x.type != "lambda_literal":
                x = x.children[-1]
            if x is not None and x.type == "lambda_literal":
                lam = x
        if n.type in ("class_declaration", "object_declaration", "companion_object"):
            name = n.child_by_field_name("name")
            nm = name.text.decode() if name else "Companion"
            if n.type == "class_declaration":
                kind = "interface" if kid(n, "interface") else ("enum" if "enum" in mods(n) else "class")
            else:
                kind = "object" if n.type == "object_declaration" else "companion"
            start = ch.index(name) if name else next(i for i, c in enumerate(ch) if c.type == "object")
            end = ch.index(body) if body else len(ch)
            full = pre + nm
            sig = toks(ch[start + 1:end])
            if lam is not None:
                sig = sig[:len(sig) - len(toks([lam]))]
            out.append((kind, full, vis(n), sig))
            pc = kid(n, "primary_constructor")
            if pc:
                for cp in (x for c in pc.children if c.type == "class_parameters" for x in c.children if x.type == "class_parameter"):
                    kw = kid(cp, "val", "var")
                    if kw:
                        i = next(i for i, c in enumerate(cp.children) if c.type == "identifier")
                        sig = cp.children[i + 1:i + 3]
                        out.append((kw.type, full + "." + cp.children[i].text.decode(), vis(cp), toks(sig)))
            for c in (body.children if body else []):
                decl(c, full + ".")
            if lam is not None:
                st = list(lam.children)
                while st:
                    c = st.pop(0)
                    if c.type == "statements":
                        st = list(c.children) + st
                    else:
                        decl(c, full + ".")
        elif n.type == "function_declaration":
            name = n.child_by_field_name("name")
            i = next(i for i, c in enumerate(ch) if c.type == "function_value_parameters")
            j = i + 1
            if j < len(ch) and ch[j].type == ":":
                j += 2
            out.append(("fun", pre + name.text.decode(), vis(n), toks(ch[i:j])))
        elif n.type == "property_declaration":
            kw = kid(n, "val", "var")
            v = kid(n, "variable_declaration")
            if v:
                out.append((kw.type, pre + v.children[0].text.decode(), vis(n), toks(v.children[1:])))
        elif n.type == "type_alias":
            out.append(("typealias", pre + kid(n, "identifier").text.decode(), vis(n), ""))
        elif n.type == "enum_entry":
            out.append(("entry", pre + kid(n, "identifier").text.decode(), "public", ""))
    for c in t.root_node.children:
        if c.type == "package_header":
            out.append(("package", "".join(leaves(c)[1:]).rstrip(";"), "", ""))
        elif c.type == "import":
            l = leaves(c)[1:]
            l = [x for x in l if x != ";"]
            nm = "".join(l[:l.index("as")]) + " as " + l[-1] if "as" in l else "".join(l)
            out.append(("import", nm, "", ""))
        else:
            decl(c, "")
    return out

if len(sys.argv) > 2:
    import tree_sitter, tree_sitter_kotlin
    P = tree_sitter.Parser(tree_sitter.Language(tree_sitter_kotlin.language()))
    files = sorted(glob.glob(os.path.abspath(sys.argv[2]) + "/**/*.kt", recursive=True))
    with tempfile.TemporaryDirectory() as d:
        open(d + "/list", "w").write("".join(f + "\n" for f in files))
        code, out, err = run(["@" + d + "/list"])
    if code != 0:
        fail("tree run exit=%d %s" % (code, err[-600:]))
    got, cur = {}, None
    for line in out.split("\n"):
        f = line.split("\t")
        if f[0] == "file":
            cur = got.setdefault(f[1], [])
        elif f[0] in ("package", "import"):
            cur.append((f[0], f[1], "", ""))
        elif len(f) == 4:
            cur.append((f[0], f[1], f[2], f[3].replace(" ", "")))
    same = skipped = 0
    shown = 0
    kinds = collections.Counter()
    for path in files:
        want = oracle(path, P)
        if want is None:
            skipped += 1
            continue
        have = got.get(path)
        if have is None:
            fail("no output for " + path)
            continue
        a, b = collections.Counter(have), collections.Counter(want)
        if a == b:
            same += 1
            kinds.update(x[0] for x in have)
        else:
            bad += 1
            if shown < 6:
                shown += 1
                print("DIFF %s\n  only proar_kotlin: %s\n  only oracle : %s" % (path.split("/src/")[-1], list((a - b).items())[:3], list((b - a).items())[:3]))
    print("tree: files %d, identical %d, different %d, oracle could not parse %d" % (len(files), same, len(files) - same - skipped, skipped))
    print("matched items:", dict(kinds.most_common()))

print("KT %s bad=%d" % ("OK" if bad == 0 else "FAIL", bad))
sys.exit(1 if bad else 0)
