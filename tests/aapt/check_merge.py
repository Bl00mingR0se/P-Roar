#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_merge, the manifest library merger.

usage: check_merge.py BIN
Each case is compared with the merge written out below (order of siblings and
attributes aside), and aapt2 must accept the result. These expectations follow
Android's documented merge rules; they are not produced by Google's merger.
env PROAR_EMU runs an ARM64 binary, e.g. "qemu-aarch64 -L SYSROOT".
"""
import os, shutil, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

BIN = os.path.abspath(sys.argv[1])
EMU = os.environ.get("PROAR_EMU", "").split()
FRAMEWORK = "/usr/share/android-framework-res/framework-res.apk"
NS = 'xmlns:android="http://schemas.android.com/apk/res/android" xmlns:tools="http://schemas.android.com/tools"'
bad = []


def check(cond, what):
    if not cond:
        bad.append(what)
        print("BAD:", what[:1500])


def manifest(body, package="org.ex.app", extra=""):
    return '<?xml version="1.0" encoding="utf-8"?>\n<manifest %s package="%s"%s>\n%s\n</manifest>\n' % (NS, package, extra, body)


def shape(e):
    return (e.tag, tuple(sorted((k, v) for k, v in e.attrib.items() if k != "package")), tuple(sorted(shape(c) for c in e)))


FILTER = '<intent-filter><action android:name="a.VIEW"/><data android:scheme="%s"/></intent-filter>'
LONG = "p" * 20000

# (name, main body, [library bodies], expected body, extra arguments)
CASES = [
    ("children of a shared component are kept",
     '<application><activity android:name=".A">' + FILTER % "http" + '</activity></application>',
     ['<application><activity android:name="org.ex.app.A">' + FILTER % "rtsp" + FILTER % "http" + '<meta-data android:name="m" android:value="1"/></activity></application>'],
     '<application><activity android:name="org.ex.app.A">' + FILTER % "http" + FILTER % "rtsp" + '<meta-data android:name="m" android:value="1"/></activity></application>', []),
    ("queries are joined",
     '<queries><package android:name="a.one"/></queries>',
     ['<queries><package android:name="a.two"/><package android:name="a.one"/><intent><action android:name="a.SEND"/></intent></queries>'],
     '<queries><package android:name="a.one"/><package android:name="a.two"/><intent><action android:name="a.SEND"/></intent></queries>', []),
    ("a library's minSdkVersion is held against --min-sdk when the app names none",
     '<application/>', ['<uses-sdk android:minSdkVersion="21"/><application/>'], '<application/>', ["--min-sdk", "24"]),
    ("more entries and attributes than the first room made for them",
     "".join('<uses-permission android:name="p.A%d"/>' % i for i in range(700)) + "<application/>",
     ["".join('<uses-permission android:name="p.B%d"/>' % i for i in range(700)) + "<application/>"],
     "".join('<uses-permission android:name="p.%s%d"/>' % (c, i) for c in "AB" for i in range(700)) + "<application/>", []),
    ("names without a dot get the library package",
     '<application android:name="App"/>',
     ['<application><service android:name="Svc"/><activity-alias android:name=".B" android:targetActivity="A"/></application>'],
     '<application android:name="org.ex.app.App"><service android:name="org.ex.lib0.Svc"/><activity-alias android:name="org.ex.lib0.B" android:targetActivity="org.ex.lib0.A"/></application>', []),
    ("a quote in a value survives",
     "<application android:label='say \"hi\"'/>", [""], '<application android:label="say &quot;hi&quot;"/>', []),
    ("long placeholder values",
     '<application><meta-data android:name="k" android:value="${long}"/></application>', [""],
     '<application><meta-data android:name="k" android:value="' + LONG + '"/></application>', ["--placeholder", "long=" + LONG]),
    ("a required feature wins",
     '<uses-feature android:name="f.one" android:required="false"/><uses-feature android:name="f.two" android:required="false"/>',
     ['<uses-feature android:name="f.one"/><uses-feature android:name="f.two" android:required="false"/>'],
     '<uses-feature android:name="f.one" android:required="true"/><uses-feature android:name="f.two" android:required="false"/>', []),
    ("permissions once, app id filled in",
     '<uses-permission android:name="p.A"/>',
     ['<uses-permission android:name="p.A"/><uses-permission android:name="${applicationId}.B"/>'],
     '<uses-permission android:name="p.A"/><uses-permission android:name="org.ex.app.B"/>', []),
    ("main removes a library component",
     '<application><service android:name="x.S" tools:node="remove"/></application>',
     ['<application><service android:name="x.S"/><service android:name="x.T"/></application>'],
     '<application><service android:name="x.T"/></application>', []),
    ("hundreds of components",
     "<application>%s</application>" % "".join('<service android:name="m.S%d"/>' % i for i in range(300)),
     ['<application><service android:name="m.L"/></application>'],
     "<application>%s<service android:name=\"m.L\"/></application>" % "".join('<service android:name="m.S%d"/>' % i for i in range(300)), []),
    ("tools:replace settles an attribute",
     '<application android:label="mine" tools:replace="android:label"/>',
     ['<application android:label="theirs"/>', '<application android:label="other"/>'],
     '<application android:label="mine"/>', []),
]

# (message, main body, [library bodies])
HALTS = [
    ("conflicting attribute without tools:replace", '<application android:label="a"/>', ['<application android:label="b"/>']),
    ("conflicting attribute between libraries", '<application/>', ['<application android:label="a"/>', '<application android:label="b"/>']),
    ("not supported yet", '<application><activity android:name=".A" tools:node="removeAll"/></application>', [""]),
    ("not supported yet", '<application tools:remove="android:label"/>', [""]),
    ("unknown manifest placeholder", '<application android:label="${nope}"/>', [""]),
    ("nest too deeply", "<a>" * 80 + "</a>" * 80, [""]),
    ("mismatched closing tag", "<application></queries>", [""]),
    ("expected an attribute name", "<application =/>", [""]),
    ("attribute given twice", '<application android:label="a" android:label="b"/>', [""]),
    ("content after the root element", '</manifest><manifest>', [""]),
    ("is never closed", '<application/><? open', [""]),
]


def run(work, main, libs, extra):
    args = []
    with open(os.path.join(work, "main.xml"), "w") as f:
        f.write(manifest(main))
    for i, body in enumerate(libs):
        p = os.path.join(work, "lib%d.xml" % i)
        with open(p, "w") as f:
            f.write(manifest(body, "org.ex.lib%d" % i))
        args += ["--lib", p]
    out = os.path.join(work, "out.xml")
    r = subprocess.run(EMU + [BIN, "--main", os.path.join(work, "main.xml")] + args + ["--out", out] + extra, capture_output=True, timeout=120)
    return r, out


def main():
    check(shutil.which("aapt2") is not None and os.path.exists(FRAMEWORK), "aapt2 and framework-res are needed")
    for name, main_body, libs, expect, extra in CASES:
        work = tempfile.mkdtemp()
        r, out = run(work, main_body, libs, extra)
        check(r.returncode == 0, "%s: %s" % (name, r.stderr.decode()[-500:]))
        if r.returncode == 0:
            try:
                got = shape(ET.parse(out).getroot())
            except ET.ParseError as e:
                check(False, "%s: output is not XML: %s" % (name, e))
            else:
                want = shape(ET.fromstring(manifest(expect).split("\n", 1)[1]))
                check(got == want, "%s:\n  want %r\n  got  %r" % (name, want, got))
                a = subprocess.run(["aapt2", "link", "-o", os.path.join(work, "o.apk"), "--manifest", out, "-I", FRAMEWORK], capture_output=True)
                check(a.returncode == 0, "%s: aapt2 refuses the result: %s" % (name, a.stderr.decode()[-500:]))
        shutil.rmtree(work)
    for i, (why, main_body, libs) in enumerate(HALTS):
        work = tempfile.mkdtemp()
        r, out = run(work, main_body, libs, [])
        check(r.returncode == 1 and why in r.stderr.decode(), "halt case %d (%s): rc=%d %s" % (i, why, r.returncode, r.stderr.decode()[-300:]))
        check(not os.path.exists(out), "halt case %d wrote output" % i)
        shutil.rmtree(work)
    print("MERGE %s bad=%d (%d merges, %d halt cases)" % ("OK" if not bad else "FAILED", len(bad), len(CASES), len(HALTS)))
    sys.exit(1 if bad else 0)


main()
