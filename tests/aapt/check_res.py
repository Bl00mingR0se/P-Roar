#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_aapt --res (values/*.xml to resources.arsc, R.java, R.txt and a
binary manifest that refers to them) against aapt2.

usage: check_res.py BIN
Needs aapt2, framework-res and javac: a missing one fails the test. env
PROAR_EMU runs an ARM64 binary, e.g. "qemu-aarch64 -L SYSROOT".
"""
import os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "..", "..", "tools", "android", "android_public.tbl")
FRAMEWORK = "/usr/share/android-framework-res/framework-res.apk"
EMU = os.environ.get("PROAR_EMU", "").split()
BIN = os.path.abspath(sys.argv[1])
ENV = {k: v for k, v in os.environ.items() if k != "JAVA_TOOL_OPTIONS"}
ADDED = ("compileSdkVersion", "compileSdkVersionCodename", "platformBuildVersionCode", "platformBuildVersionName")
bad = []

HEAD = '<?xml version="1.0" encoding="utf-8"?>\n'
NS = ' xmlns:xliff="urn:oasis:names:tc:xliff:document:1.2" xmlns:tools="http://schemas.android.com/tools"'

# every string form; each is compared with what aapt2 makes of it
STRINGS = [
    "plain", "a  b\n\t c", "  lead and trail  ", '"  quoted  "  x  ', "it\\'s", '"it\'s"', "q&quot;  x  &quot;",
    'say \\"hi\\"', "a\\nb\\tc", "\\u00e9\\u4e2d", "\\@x \\?y \\# z", "bad\\qesc", "&#32;&#32;x&#32;&#32;y",
    "  \\n  ", "\\ x \\ ", "\\ ", "a \\ ", "a\\  b", "a \\  b", "x\\ ", "t\\\t", "t \\\t ", "n\\\n", "\\\t", "m\\\tm", "x \\  ", "\\   x", "a \\u0020", "a \" \" ", ' " "', "a\\\\ ", "a \\\" ", '<![CDATA[ a  <b>  "c  d" \\n &amp; ]]>', '<xliff:g id="n">%1$s</xliff:g> files',
    '"unclosed', "\\u0020\\u0020z", "emoji \U0001F600 and \u00e9\u4e2d", "%1$s %2$s", "100%% %d",
    "a <!-- c --> b", "?", "@", "@foo", "mail a@b.com", "x\u00a0\u00a0y", 'a""b', '""', "", '"" b', 'a "" ',
    ' "" ', "a &lt;b&gt; &amp; \\&apos;c", "%", "50%% off %s", "really?! yes", "x" * 127, "y" * 128, "z" * 300,
    "\u00e9" * 200, "w" * 32767,
]


def check(cond, what):
    if not cond:
        bad.append(what)
        print("BAD:", what[:1500])


def sh(args, **kw):
    return subprocess.run(args, capture_output=True, timeout=600, env=ENV, **kw)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def values_files():
    a = [HEAD + "<resources%s>" % NS]
    for i, s in enumerate(STRINGS):
        a.append('    <string name="s%03d">%s</string>' % (i, s))
    a.append("""    <string name="empty_tag"/>
    <string name="not_formatted" formatted="false">%s and %s</string>
    <string name="fixed" translatable="false" tools:ignore="x">fixed</string>
    <string name="with.dots-and-dashes">d</string>
    <string name="\u00e9t\u00e9">ete</string>
    <string name="_under">u</string>
    <string name="Upper">U</string>
    <string name="ref">@string/s000</string>
    <string name="ref_fw">@android:string/ok</string>
    <string name="ref_attr">?android:attr/textColorPrimary</string>
    <string name="ref_null">@null</string>
    <string name="ref_empty">@empty</string>
    <string name="ref_later">@integer/max_items</string>
</resources>
""")
    b = HEAD + """<resources>
    <!-- a comment -->
    <color name="c3">#f52</color>
    <color name="c4">#8f52</color>
    <color name="c6"> #FF5722 </color>
    <color name="c8">#80112233</color>
    <color name="c_ref">@color/c6</color>
    <integer name="max_items">42</integer>
    <integer name="min">-2147483648</integer>
    <integer name="max">2147483647</integer>
    <integer name="hex">0xffffffff</integer>
    <integer name="neg">-7</integer>
    <bool name="yes">true</bool>
    <bool name="no"> false </bool>
    <bool name="shout">TRUE</bool>
    <item name="main_container" type="id"/>
    <id name="other_id"/>
"""
    dims = ["0dp", "16dp", "-4px", "1.5dp", "0.5sp", "0.001mm", "2.25in", "100.75pt", "3dip", "-0.3dp", "1000000px",
            "8388607dp", "255.99609375dp", "0.3333333sp", "12.3456789dp", "4096.5px", "65535.999px", "0.0000001px",
            "1e2dp", "+5dp"]
    for i, d in enumerate(dims):
        b += '    <dimen name="d%02d">%s</dimen>\n' % (i, d)
    b += '    <item type="dimen" name="as_item">7dp</item>\n</resources>\n'
    return "".join(x + "\n" for x in a), b


MANIFEST = HEAD + """<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.example.evlc" android:versionCode="3" android:versionName="1.0">
    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="34"/>
    <application android:label="@string/s000" android:debuggable="@bool/yes" android:hasCode="false">
        <activity android:name=".Main" android:exported="true" android:label="42"
            android:screenOrientation="landscape" android:configChanges="orientation|screenSize"
            android:launchMode="singleTask">
            <meta-data android:name="n" android:resource="@integer/max_items"/>
            <meta-data android:name="c" android:value="@color/c6"/>
        </activity>
    </application>
</manifest>
"""

# (what our message says, values body or None, manifest application text, aapt2 also refuses)
HALTS = [
    ("unescaped apostrophe", '<string name="a">it\'s</string>', "", True),
    ("without positions", '<string name="a">%s and %s</string>', "", True),
    ("defined twice", '<string name="a">1</string><string name="a">2</string>', "", True),
    ("defined twice", '<string name="a.b">1</string><string name="a_b">2</string>', "", False),
    ("not a resource name", '<string name="1a">1</string>', "", True),
    ("not a resource name", '<string name="a b">1</string>', "", True),
    ("Java keyword", '<string name="class">1</string>', "", True),
    ("not a valid value", '<integer name="a">2147483648</integer>', "", True),
    ("not a valid value", '<integer name="a">-0x1</integer>', "", True),
    ("not a valid value", '<integer name="a">ten</integer>', "", True),
    ("not a valid value", '<color name="a">red</color>', "", True),
    ("not a valid value", '<bool name="a">yes</bool>', "", True),
    ("not a valid value", '<dimen name="a">1 dp</dimen>', "", True),
    ("not a valid value", '<dimen name="a">99999999px</dimen>', "", False),
    ("not supported yet", '<string-array name="a"><item>x</item></string-array>', "", False),
    ("markup inside a value", '<string name="a">a <b>b</b></string>', "", False),
    ("product variants", '<string name="a" product="tablet">x</string>', "", True),
    ("plain text is not allowed", '<string name="a">x</string> stray', "", True),
    ("closing tag does not match", '<string name="a">x</color>', "", True),
    ("no such app resource", '<string name="a">@string/nope</string>', "", True),
    ("too long", '<string name="a">' + "v" * 32768 + "</string>", "", False),
    ("surrogates are not supported", '<string name="a">\\uD83D\\uDE00</string>', "", False),
    ("bad \\u escape", '<string name="a">\\u12</string>', "", False),
    ("no such app resource", '<string name="a">x</string>', 'android:label="@string/nope"', True),
    ("app theme attributes", '<string name="a">?colorAccent</string>', "", True),
    ("app theme attributes", '<string name="a">?! really</string>', "", True),
]


def aapt2_build(work, files, manifest):
    res = os.path.join(work, "res", "values")
    for name, text in files:
        write(os.path.join(res, name), text)
    write(os.path.join(work, "AndroidManifest.xml"), manifest)
    compiled = os.path.join(work, "c.zip")
    apk = os.path.join(work, "ref.apk")
    r = sh(["aapt2", "compile", "--dir", os.path.join(work, "res"), "-o", compiled])
    if r.returncode != 0:
        return r, None
    r = sh(["aapt2", "link", "-o", apk, "--manifest", os.path.join(work, "AndroidManifest.xml"), "-I", FRAMEWORK,
            "--output-text-symbols", os.path.join(work, "R.txt"), "--no-resource-removal", compiled])
    return r, apk


def our_build(work, files, manifest):
    write(os.path.join(work, "AndroidManifest.xml"), manifest)
    paths = []
    for name, text in files:
        write(os.path.join(work, name), text)
        paths.append(os.path.join(work, name))
    out = os.path.join(work, "out")
    r = sh(EMU + [BIN, "--res", out, "--table", TABLE, os.path.join(work, "AndroidManifest.xml")] + paths)
    return r, out


def dump(kind, apk):
    args = ["aapt2", "dump", kind, apk]
    if kind == "xmltree":
        args += ["--file", "AndroidManifest.xml"]
    r = sh(args)
    check(r.returncode == 0 and r.stdout, "aapt2 dump %s %s failed: %s" % (kind, apk, r.stderr[-400:]))
    text = r.stdout.decode("utf-8", "surrogateescape")
    if kind == "xmltree":
        text = "\n".join(re.sub(r" \(line=\d+\)", "", x) for x in text.split("\n") if not any(a in x for a in ADDED))
    return text


def differ(a, b):
    a, b = a.split("\n"), b.split("\n")
    for i in range(max(len(a), len(b))):
        x, y = a[i] if i < len(a) else None, b[i] if i < len(b) else None
        if x != y:
            return "line %d\n  aapt2: %.300r\n  ours:  %.300r" % (i + 1, x, y)
    return ""


def main():
    for tool in ("aapt2", "javac"):
        check(shutil.which(tool) is not None, tool + " is not installed")
    check(os.path.exists(FRAMEWORK), "framework-res is not installed")
    if bad:
        sys.exit(1)
    work = tempfile.mkdtemp()
    try:
        a, b = values_files()
        files = [("strings.xml", a), ("other.xml", b)]
        r, ref = aapt2_build(os.path.join(work, "ref"), files, MANIFEST)
        check(r.returncode == 0, "aapt2 refused the sample: " + r.stderr.decode()[-1500:])
        c, out = our_build(os.path.join(work, "ours"), files, MANIFEST)
        check(c.returncode == 0, "we did not compile the sample: " + c.stderr.decode()[-1500:])
        if not bad:
            apk = os.path.join(work, "ours.apk")
            with zipfile.ZipFile(apk, "w", zipfile.ZIP_STORED) as z:
                for name in ("AndroidManifest.xml", "resources.arsc"):
                    z.write(os.path.join(out, name), name)
            x, y = dump("resources", ref), dump("resources", apk)
            check(x == y, "resources differ from aapt2's: " + differ(x, y))
            check(x.count("resource 0x7f") > 80, "the sample was not read")
            x, y = dump("xmltree", ref), dump("xmltree", apk)
            check(x == y, "the manifest differs from aapt2's: " + differ(x, y))
            x = sorted(open(os.path.join(work, "ref", "R.txt"), encoding="utf-8").read().split("\n"))
            y = sorted(open(os.path.join(out, "R.txt"), encoding="utf-8").read().split("\n"))
            check(x == y, "R.txt differs from aapt2's: " + differ("\n".join(x), "\n".join(y)))
            # R.java has to compile and hold the same numbers
            write(os.path.join(work, "j", "Show.java"), "import org.example.evlc.R;\npublic class Show { public static void main(String[] a) throws Exception {\n"
                  "for (Class<?> c : R.class.getDeclaredClasses()) for (java.lang.reflect.Field f : c.getFields())\n"
                  "System.out.println(\"int \" + c.getSimpleName() + \" \" + f.getName() + \" 0x\" + Integer.toHexString(f.getInt(null))); } }\n")
            classes = os.path.join(work, "j", "c")
            r = sh(["javac", "-encoding", "utf-8", "-d", classes, os.path.join(out, "R.java"), os.path.join(work, "j", "Show.java")])
            check(r.returncode == 0, "R.java does not compile: " + r.stderr.decode()[-800:])
            if r.returncode == 0:
                r = sh(["java", "-Dstdout.encoding=UTF-8", "-cp", classes, "Show"])
                got = sorted(r.stdout.decode().split("\n"))
                check(r.returncode == 0 and got == y, "R.java holds other numbers than R.txt: " + differ("\n".join(y), "\n".join(got)))

        for i, (why, body, app, aapt2_too) in enumerate(HALTS):
            d = os.path.join(work, "halt%d" % i)
            files = [("v.xml", HEAD + "<resources>\n" + body + "\n</resources>\n")]
            manifest = HEAD + ('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.example.h">'
                               '<application %s/></manifest>\n' % app)
            if aapt2_too:
                r, apk = aapt2_build(os.path.join(d, "ref"), files, manifest)
                if r.returncode == 0:
                    # aapt2 finds a Java keyword only when asked for R.java
                    r = sh(["aapt2", "link", "-o", apk, "--manifest", os.path.join(d, "ref", "AndroidManifest.xml"), "-I", FRAMEWORK,
                            "--java", os.path.join(d, "ref", "java"), os.path.join(d, "ref", "c.zip")])
                check(r.returncode != 0, "halt case %d: aapt2 accepts it, so the test is wrong" % i)
            c, out = our_build(os.path.join(d, "ours"), files, manifest)
            msg = c.stderr.decode(errors="replace")
            check(c.returncode == 1 and why in msg, "halt case %d (%s): rc=%d %s" % (i, why, c.returncode, msg[-400:]))
            left = os.listdir(out) if os.path.isdir(out) else []
            check(left == [], "halt case %d left files behind: %s" % (i, left))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("RES %s bad=%d (%d string forms, %d halt cases)" % ("OK" if not bad else "FAILED", len(bad), len(STRINGS), len(HALTS)))
    sys.exit(1 if bad else 0)


main()
