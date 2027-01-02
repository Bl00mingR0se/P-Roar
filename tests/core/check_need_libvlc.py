#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""proar --apk --need with EVLC's rebuilt libvlc, fetched from its GitHub release.

usage: check_need_libvlc.py BINDIR
BINDIR holds the proar tools. Needs curl, aapt2, javac 21, ANDROID_JAR and the
network (about 109 MB). Without d8 on PATH a stand-in writes the DEX, so the DEX
alone goes untested. PROAR_EMU=qemu-aarch64 runs the ARM64 tools on another CPU.
"""
import hashlib, io, os, shutil, subprocess, sys, tempfile, zipfile

SRC = os.path.abspath(sys.argv[1])
EMU = os.environ.get("PROAR_EMU", "").split()
URL = ("https://github.com/Bl00mingR0se/Evlc-libvlc/releases/download/"
       "libvlc-rebuilt-4.0.0-eap29/libvlc-all-4.0.0-eap29.aar")
# the hash EVLC's own build script pins (.github/scripts/use-rebuilt-libvlc.py)
SHA = "b9fea27993228c6817d1141d921e2011f8f113c361f7136a636ec350cf2c47fe"
TOOLS = ["proar", "proar_merge", "proar_unpack", "proar_zip", "proar_sign",
         "proar_aapt", "proar_jvm", "proar_kotlin", "proar_kpack"]
bad = []


def check(cond, what):
    if not cond:
        bad.append(what)
        print("BAD:", what[:3000])


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data)


def digest(data):
    return hashlib.sha256(data).hexdigest()


work = tempfile.mkdtemp(prefix="check_need.")
bindir = os.path.join(work, "bin")
os.makedirs(bindir)
for tool in TOOLS:
    real = os.path.join(SRC, tool)
    if EMU:
        put(os.path.join(bindir, tool), '#!/bin/sh\nexec %s "%s" "$@"\n' % (" ".join(EMU), real))
    else:
        shutil.copy(real, os.path.join(bindir, tool))
    os.chmod(os.path.join(bindir, tool), 0o755)
if EMU:
    beside = os.path.join(work, "jvm")
    os.makedirs(beside)
    shutil.copy(os.path.join(SRC, "proar_jvm"), os.path.join(beside, "proar_jvm"))
    for tool in ["proar_kotlin", "proar_kpack", "proar_zip"]:
        shutil.copy(os.path.join(bindir, tool), os.path.join(beside, tool))
    put(os.path.join(bindir, "proar_jvm"),
        '#!/bin/sh\nexec %s "%s" "$@"\n' % (" ".join(EMU), os.path.join(beside, "proar_jvm")))
path = os.environ["PATH"]
real_d8 = shutil.which("d8")
if not real_d8:
    stub = os.path.join(work, "stub", "d8")
    put(stub, '#!/bin/sh\nwhile [ "$1" != "--output" ]; do shift; done\nprintf dex > "$2/classes.dex"\n')
    os.chmod(stub, 0o755)
    path = os.path.dirname(stub) + os.pathsep + path

d = os.path.join(work, "app")
put(os.path.join(d, "AndroidManifest.xml"),
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.ex.vlc">\n'
    '<application android:label="@string/app_name"/>\n</manifest>\n')
put(os.path.join(d, "res/values/strings.xml"), '<resources><string name="app_name">Need</string></resources>')
put(os.path.join(d, "java/org/ex/vlc/Main.java"),
    "package org.ex.vlc; public class Main { public static Class<?> vlc() "
    "{ return org.videolan.libvlc.LibVLC.class; } }")

env = dict(os.environ, HOME=os.path.join(work, "home"), PATH=path, PROAR_MODULES=bindir)
os.makedirs(env["HOME"])
r = subprocess.run([os.path.join(bindir, "proar"), "--apk", d, "--need", '"%s#%s"' % (URL, SHA),
                    "-o", os.path.join(d, "out.apk"), "--keep-work"],
                   env=env, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800)
print(r.stdout[-4000:])
print(r.stderr[-3000:], file=sys.stderr)
check(r.returncode == 0, "the build failed with status %d" % r.returncode)
if r.returncode == 0:
    got = os.path.join(d, "Compile", "dependencies", "libvlc-all-4.0.0-eap29.aar")
    with open(got, "rb") as f:
        aar = f.read()
    check(digest(aar) == SHA, "the fetched library is not the pinned one: " + digest(aar))
    inside = zipfile.ZipFile(io.BytesIO(aar))
    apk = zipfile.ZipFile(os.path.join(d, "out.apk"))
    print("APK size: %d bytes (%.1f MB)" % (os.path.getsize(os.path.join(d, "out.apk")),
                                           os.path.getsize(os.path.join(d, "out.apk")) / 1e6))
    libs = sorted(n for n in apk.namelist() if n.startswith("lib/"))
    want = sorted("lib/" + n[4:] for n in inside.namelist()
                  if n.startswith("jni/arm64-v8a/") and n.endswith(".so"))
    check(want and libs == want, "native libraries in the APK: %s, wanted %s" % (libs, want))
    for n in want:
        if n in libs:
            same = digest(apk.read(n)) == digest(inside.read("jni/" + n[4:]))
            check(same, "differs from the library's own file: " + n)
            print("%s sha256 %s%s" % (n, digest(apk.read(n)), "" if same else "  DIFFERS"))

shutil.rmtree(work)
print("DEX: %s" % ("made by d8" if real_d8 else "NOT checked, no d8 here"))
print("NEED %s bad=%d" % ("OK" if not bad else "FAIL", len(bad)))
sys.exit(1 if bad else 0)
