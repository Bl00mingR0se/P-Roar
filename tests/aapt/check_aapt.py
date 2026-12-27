#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_aapt, the binary AndroidManifest compiler.

usage: check_aapt.py BIN [--update]
Each tests/aapt/*.xml is compiled and decoded to text, which must equal the
matching .expect file. When aapt2 and framework-res are installed the same
manifest is also built by aapt2 and both binaries must decode identically
(attributes aapt2 adds on its own are left out). Samples named newer-*.xml use
values that host aapt2 may not know and are checked against .expect only.
Each halt case must stop with exit 1, the given message and no output file.
env PROAR_EMU runs an ARM64 binary, e.g. "qemu-aarch64 -L SYSROOT".
"""
import glob, os, shutil, struct, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "..", "..", "tools", "android", "android_public.tbl")
FRAMEWORK = "/usr/share/android-framework-res/framework-res.apk"
EMU = os.environ.get("PROAR_EMU", "").split()
ADDED = {"compileSdkVersion", "compileSdkVersionCodename", "platformBuildVersionCode", "platformBuildVersionName"}


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def pool(c):
    count, flags, start = u32(c, 8), u32(c, 16), u32(c, 20)
    out = []
    for i in range(count):
        p = start + u32(c, 28 + 4 * i)
        if flags & 0x100:
            lens = []
            for _ in range(2):
                v, p = c[p], p + 1
                if v & 0x80:
                    v, p = ((v & 0x7F) << 8) | c[p], p + 1
                lens.append(v)
            out.append(c[p:p + lens[1]].decode("utf-8", "surrogatepass"))
        else:
            n, p = u16(c, p), p + 2
            if n & 0x8000:
                n, p = ((n & 0x7FFF) << 16) | u16(c, p), p + 2
            out.append(c[p:p + 2 * n].decode("utf-16-le", "surrogatepass"))
    return out


def decode(b):
    assert u16(b, 0) == 3 and u32(b, 4) == len(b), "not a binary XML file"
    o, strings, ids, out = 8, [], [], []
    s = lambda i: None if i == 0xFFFFFFFF else strings[i]
    while o < len(b):
        t, size = u16(b, o), u32(b, o + 4)
        c = b[o:o + size]
        assert size >= 8 and size % 4 == 0 and len(c) == size, "bad chunk at %d" % o
        if t == 1:
            strings = pool(c)
        elif t == 0x180:
            ids = [u32(c, 8 + 4 * i) for i in range((size - 8) // 4)]
        elif t in (0x100, 0x101):
            out.append("%s %d %s=%s" % ("xmlns" if t == 0x100 else "/xmlns", u32(c, 8), s(u32(c, 16)), s(u32(c, 20))))
        elif t == 0x102:
            out.append("<%s line %d" % (s(u32(c, 20)), u32(c, 8)))
            start, asize, n = u16(c, 24), u16(c, 26), u16(c, 28)
            for i in range(n):
                a = 16 + start + i * asize
                ns, name, raw = u32(c, a), u32(c, a + 4), u32(c, a + 8)
                typ, data = c[a + 15], u32(c, a + 16)
                if s(name) in ADDED:
                    continue
                rid = "0x%08x" % ids[name] if name < len(ids) else "-"
                val = repr(s(data)) if typ == 3 else "0x%08x" % data
                out.append("  %s%s %s type=0x%02x %s raw=%r" % ("android:" if s(ns) else "", s(name), rid, typ, val, s(raw)))
        elif t == 0x103:
            out.append(">%s line %d" % (s(u32(c, 20)), u32(c, 8)))
        else:
            raise AssertionError("unexpected chunk 0x%04x" % t)
        o += size
    return "\n".join(out) + "\n"


def build(binary, src, out):
    return subprocess.run(EMU + [binary, src, out, TABLE], capture_output=True, text=True, timeout=600)


def aapt2_decode(src, tmp):
    apk = os.path.join(tmp, "ref.apk")
    r = subprocess.run(["aapt2", "link", "-I", FRAMEWORK, "--manifest", src, "-o", apk], capture_output=True, text=True)
    if r.returncode:
        return None, r.stderr
    with zipfile.ZipFile(apk) as z:
        return decode(z.read("AndroidManifest.xml")), ""


M = '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="a.b">\n%s\n</manifest>\n'
HALTS = [
    ("unknown attribute", M % '<application android:noSuchThing="1"/>', "unknown android: attribute"),
    ("app resource", M % '<application android:label="@string/app"/>', "needs app resources"),
    ("app theme attr", M % '<application android:theme="?attr/x"/>', "needs app resources"),
    ("unknown framework name", M % '<application android:theme="@android:style/NoSuch"/>', "not a public Android resource"),
    ("bad enum", M % '<application><activity android:name="A" android:launchMode="sideways"/></application>', "does not fit"),
    ("bad bool", M % '<application android:debuggable="maybe"/>', "does not fit"),
    ("duplicate", M % '<application android:label="a" android:label="b"/>', "given twice"),
    ("mismatch", M % '<application></manifest>', "does not match"),
    ("unclosed", M.replace("</manifest>\n", "") % "<application/>", "closing tag is missing"),
    ("comment", M % "<!-- never ends", "comment is never closed"),
    ("text", M % "<application>hello</application>", "text is not allowed"),
    ("doctype", "<!DOCTYPE x>\n" + M % "", "root element"),
    ("entity", M % '<application android:label="&nbsp;"/>', "unknown entity"),
    ("namespace", M % '<application xmlns:app="x" app:foo="1"/>', "unsupported namespace"),
    ("prefix", M % '<application app:foo="1"/>', "unknown prefix"),
    ("decimals", M % '<application android:maxAspectRatio="1.000000000001"/>', "too many digits"),
    ("hex float", M % '<application android:maxAspectRatio="0x1p3"/>', "hex float"),
    ("root", "<resources/>\n", "root element is not <manifest>"),
]


def main():
    binary = os.path.abspath(sys.argv[1])
    update = "--update" in sys.argv
    oracle = shutil.which("aapt2") and os.path.exists(FRAMEWORK)
    bad = same = 0
    with tempfile.TemporaryDirectory() as tmp:
        for src in sorted(glob.glob(os.path.join(HERE, "*.xml"))):
            name = os.path.basename(src)
            out = os.path.join(tmp, name + ".bin")
            r = build(binary, src, out)
            if r.returncode:
                print("FAIL", name, "rc", r.returncode, r.stderr)
                bad += 1
                continue
            text = decode(open(out, "rb").read())
            exp = src[:-4] + ".expect"
            if update:
                open(exp, "w").write(text)
            elif not os.path.exists(exp) or open(exp).read() != text:
                print("FAIL", name, "differs from", os.path.basename(exp))
                bad += 1
            if oracle and not name.startswith("newer-"):
                ref, err = aapt2_decode(src, tmp)
                if ref != text:
                    import difflib
                    print("FAIL", name, "differs from aapt2", err[-400:])
                    if ref is not None:
                        print("\n".join(list(difflib.unified_diff(ref.split("\n"), text.split("\n"), "aapt2", "proar", lineterm="", n=1))[:40]))
                    bad += 1
                else:
                    same += 1
        for label, xml, want in HALTS:
            src, out = os.path.join(tmp, "h.xml"), os.path.join(tmp, "h.bin")
            open(src, "w").write(xml)
            r = build(binary, src, out)
            if r.returncode != 1 or want not in r.stderr or os.path.exists(out):
                print("FAIL halt", label, "rc", r.returncode, repr(r.stderr[:200]))
                bad += 1
    print("aapt2 agreed on %d samples%s; %d halt cases" % (same, "" if oracle else " (aapt2 not installed)", len(HALTS)))
    print("AAPT %s bad=%d" % ("OK" if bad == 0 else "FAIL", bad))
    sys.exit(1 if bad else 0)


main()
