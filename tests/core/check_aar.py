#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests the .aar and .jar support of proar --apk.

usage: check_aar.py BINDIR
BINDIR holds proar, proar_merge, proar_unpack, proar_zip, proar_sign and
proar_aapt. Needs aapt2, javac 21 and ANDROID_JAR (API 30 or newer). Without d8
on PATH a stand-in records what proar hands to d8, so only the DEX itself goes
untested. PROAR_EMU=qemu-aarch64 runs the ARM64 tools on another CPU.
"""
import io, os, shutil, subprocess, sys, tempfile, zipfile

SRC = os.path.abspath(sys.argv[1])
EMU = os.environ.get("PROAR_EMU", "").split()
JAR = os.environ["ANDROID_JAR"]
TOOLS = ["proar", "proar_merge", "proar_unpack", "proar_zip", "proar_sign", "proar_aapt"]
NS = 'xmlns:android="http://schemas.android.com/apk/res/android"'
bad = []


def check(cond, what):
    if not cond:
        bad.append(what)
        print("BAD:", what[:2000])


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data.encode() if isinstance(data, str) else data)


def zipped(entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return out.getvalue()


def compiled(work, tag, sources, keep):
    src, out = os.path.join(work, tag, "src"), os.path.join(work, tag, "out")
    files = []
    for name, text in sources.items():
        put(os.path.join(src, name), text)
        files.append(os.path.join(src, name))
    os.makedirs(out)
    subprocess.run(["javac", "--release", "17", "-d", out] + files, check=True)
    found = {}
    for name in keep:
        with open(os.path.join(out, name), "rb") as f:
            found[name] = f.read()
    return found


work = tempfile.mkdtemp(prefix="check_aar.")
bindir = os.path.join(work, "bin")
os.makedirs(bindir)
for tool in TOOLS:
    real = os.path.join(SRC, tool)
    if EMU:
        put(os.path.join(bindir, tool), '#!/bin/sh\nexec %s "%s" "$@"\n' % (" ".join(EMU), real))
    else:
        shutil.copy(real, os.path.join(bindir, tool))
    os.chmod(os.path.join(bindir, tool), 0o755)
real_d8 = shutil.which("d8")
d8args = os.path.join(work, "d8.args")
path = os.environ["PATH"]
if not real_d8:
    stub = os.path.join(work, "stub", "d8")
    put(stub, '#!/bin/sh\nprintf "%%s\\n" "$@" > "%s"\nwhile [ "$1" != "--output" ]; do shift; done\n'
              'printf dex > "$2/classes.dex"\n' % d8args)
    os.chmod(stub, 0o755)
    path = os.path.dirname(stub) + os.pathsep + path

# ---- the libraries
lib = compiled(work, "lib", {
    "org/ex/lib/Lib.java": "package org.ex.lib; public class Lib { public static int id() { return R.string.greeting; } }",
    "org/ex/lib/R.java": "package org.ex.lib; public class R { public static class string { public static int greeting; } }",
    "org/ex/lib/Boot.java": "package org.ex.lib; public class Boot {}",
}, ["org/ex/lib/Lib.class", "org/ex/lib/Boot.class"])
inner = compiled(work, "inner", {"org/ex/inner/Inner.java": "package org.ex.inner; public class Inner { public static int two() { return 2; } }"},
                 ["org/ex/inner/Inner.class"])
tool = compiled(work, "tool", {"org/ex/jarlib/Tool.java": "package org.ex.jarlib; public class Tool { public static int one() { return 1; } }"},
                ["org/ex/jarlib/Tool.class"])
manifest = ('<?xml version="1.0" encoding="utf-8"?>\n<manifest %s package="org.ex.lib">\n'
            '<uses-sdk android:minSdkVersion="21"/>\n<uses-permission android:name="android.permission.INTERNET"/>\n'
            '<application><provider android:name=".Boot" android:authorities="${applicationId}.boot" '
            'android:exported="false"/></application>\n</manifest>\n') % NS
strings = '<resources><string name="greeting">from the library</string><string name="lib_only">only here</string></resources>'
so = b"\x7fELF" + b"\0" * 60
aar = zipped({
    "AndroidManifest.xml": manifest,
    "classes.jar": zipped(lib),
    "libs/inner.jar": zipped(inner),
    "res/values/strings.xml": strings,
    "assets/lib/data.txt": "asset of the library",
    "jni/arm64-v8a/libthing.so": so,
    "R.txt": "int string greeting 0x7f010000\n",
})
tool_entries = dict(tool)
tool_entries.update({
    "META-INF/MANIFEST.MF": "Manifest-Version: 1.0\n",
    "META-INF/LICENSE": "text",
    "META-INF/services/org.ex.Service": "org.ex.jarlib.Tool",
    "org/ex/jarlib/tool.properties": "a=1\n",
})
other = zipped({"META-INF/MANIFEST.MF": "x", "META-INF/LICENSE": "text",
                "META-INF/services/org.ex.Service": "org.ex.other.Impl"})


def app(name, libs):
    d = os.path.join(work, name)
    put(os.path.join(d, "AndroidManifest.xml"),
        '<?xml version="1.0" encoding="utf-8"?>\n<manifest %s package="org.ex.app">\n'
        '<application android:label="@string/app_name"/>\n</manifest>\n' % NS)
    put(os.path.join(d, "res/values/strings.xml"),
        '<resources><string name="app_name">App</string><string name="greeting">from the app</string></resources>')
    put(os.path.join(d, "java/org/ex/app/Main.java"),
        "package org.ex.app; public class Main { public static int all() { return org.ex.lib.Lib.id() "
        "+ org.ex.lib.R.string.greeting + org.ex.lib.R.string.lib_only + org.ex.jarlib.Tool.one() "
        "+ org.ex.inner.Inner.two(); } }")
    for file, data in libs.items():
        put(os.path.join(d, "libs", file), data)
    return d


def build(d):
    env = dict(os.environ, HOME=os.path.join(work, "home"), PATH=path, PROAR_MODULES=bindir)
    os.makedirs(env["HOME"], exist_ok=True)
    return subprocess.run([os.path.join(bindir, "proar"), "--apk", d, "-o", os.path.join(d, "out.apk")],
                          env=env, capture_output=True, text=True, timeout=600)


d = app("app", {"mylib.aar": aar, "tool.jar": zipped(tool_entries), "other.jar": other})
r = build(d)
check(r.returncode == 0, "build failed:\n" + r.stdout[-3000:] + r.stderr[-3000:])
if r.returncode == 0:
    apk = os.path.join(d, "out.apk")
    z = zipfile.ZipFile(apk)
    names = set(z.namelist())
    for want in ["classes.dex", "lib/arm64-v8a/libthing.so", "assets/lib/data.txt",
                 "META-INF/services/org.ex.Service", "org/ex/jarlib/tool.properties"]:
        check(want in names, "missing from the APK: %s (has %s)" % (want, sorted(names)))
    for n in names:
        check(not n.endswith(".class") and n not in ("META-INF/LICENSE", "META-INF/MANIFEST.MF"), "must not be packed: " + n)
    if "lib/arm64-v8a/libthing.so" in names:
        check(z.read("lib/arm64-v8a/libthing.so") == so, "the native library changed")
    if "META-INF/services/org.ex.Service" in names:
        got = sorted(z.read("META-INF/services/org.ex.Service").decode().split())
        check(got == ["org.ex.jarlib.Tool", "org.ex.other.Impl"], "services not joined: %r" % got)
    tree = subprocess.run(["aapt2", "dump", "xmltree", apk, "--file", "AndroidManifest.xml"],
                          capture_output=True, text=True).stdout
    for want in ["android.permission.INTERNET", "org.ex.lib.Boot", "org.ex.app.boot"]:
        check(want in tree, "not in the merged manifest: " + want + "\n" + tree)
    res = subprocess.run(["aapt2", "dump", "resources", apk], capture_output=True, text=True).stdout
    check("from the app" in res and "from the library" not in res, "the app's string must win:\n" + res)
    check("only here" in res, "a library-only string is missing:\n" + res)
    if real_d8:
        dex = b"".join(z.read(n) for n in names if n.endswith(".dex"))
        for want in [b"Lorg/ex/lib/Lib;", b"Lorg/ex/jarlib/Tool;", b"Lorg/ex/inner/Inner;", b"Lorg/ex/lib/R$string;"]:
            check(want in dex, "not in the DEX: " + want.decode())
    else:
        with open(d8args) as f:
            got = f.read()
        check(got.count(".jar\n") >= 5, "d8 must get the app and the four library jars:\n" + got)
        check("/libs/tool.jar" in got and "/libs/other.jar" in got and "classes.jar" in got and "inner.jar" in got, got)

# a library with only 32-bit native code is refused
r = build(app("app32", {"old.aar": zipped({"AndroidManifest.xml": manifest, "jni/armeabi-v7a/libold.so": so})}))
check(r.returncode != 0 and "no arm64 native code" in r.stdout + r.stderr, "32-bit only library: " + r.stdout + r.stderr)
# a file that is not a library is refused
r = build(app("appbad", {"bad.aar": zipped({"x.txt": "x"})}))
check(r.returncode != 0 and "no AndroidManifest.xml" in r.stdout + r.stderr, "broken AAR: " + r.stdout + r.stderr)

# the machine check reports this host's own memory and system
r = subprocess.run([os.path.join(bindir, "proar"), "--host"], env=dict(os.environ, PROAR_MODULES=bindir),
                   capture_output=True, text=True, timeout=60)
with open("/proc/meminfo") as f:
    mb = int(f.readline().split()[1]) // 1024
system = "Android" if os.path.exists("/system/build.prop") else "Linux"
device = "phone or tablet" if system == "Android" else "computer"
check(r.returncode == 0 and r.stdout == "memory: %d MB\nsystem: %s\ndevice: %s\n" % (mb, system, device),
      "--host: %d %r %r" % (r.returncode, r.stdout, r.stderr))

shutil.rmtree(work)
print("AAR OK bad=0" if not bad else "AAR BAD bad=%d" % len(bad))
sys.exit(1 if bad else 0)
