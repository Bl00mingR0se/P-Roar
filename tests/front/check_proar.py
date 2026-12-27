#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests the P-Roar front end. usage: check_proar.py BINDIR
BINDIR holds proar, proar_aapt, proar_zip, proar_sign, proar_kotlin and
android_public.tbl. Needs aapt2, javac 21+, apksigner, keytool and ANDROID_JAR
(or /usr/lib/android-sdk). d8 and kotlinc are stand-ins written by this test:
the real ones run in CI. A platform older than API 30 gets a stand-in core
library jar. env PROAR_EMU runs ARM64 binaries (wrappers are made).
"""
import tarfile
import hashlib
import glob, os, re, shutil, struct, subprocess, sys, tempfile, zipfile

EMU = os.environ.get("PROAR_EMU", "").split()
BINDIR = os.path.abspath(sys.argv[1])
JAR = os.environ.get("ANDROID_JAR") or sorted(glob.glob("/usr/lib/android-sdk/platforms/*/android.jar"))[-1]


def stand_in_platform(jar, out):
    """Only when the SDK platform is older than API 30: android.jar plus a
    core-for-system-modules.jar put together here from its java/javax classes
    and the JDK's lambda and record support classes."""
    os.makedirs(out)
    os.symlink(jar, os.path.join(out, "android.jar"))
    jdk = os.path.dirname(os.path.dirname(os.path.realpath(shutil.which("javac"))))
    core = os.path.join(out, "core-for-system-modules.jar")
    with zipfile.ZipFile(core, "w") as z:
        seen = set()
        with zipfile.ZipFile(jar) as src:
            for n in src.namelist():
                if n.startswith(("java/", "javax/")) and n.endswith(".class"):
                    z.writestr(n, src.read(n))
                    seen.add(n)
        with zipfile.ZipFile(os.path.join(jdk, "jmods/java.base.jmod")) as src:
            for n in src.namelist():
                m = n[len("classes/"):]
                if n.startswith("classes/") and m not in seen and (m.startswith(("java/lang/invoke/", "java/lang/runtime/")) or m == "java/lang/Record.class"):
                    z.writestr(m, src.read(n))
    return os.path.join(out, "android.jar")
MODULES = ["proar_aapt", "proar_zip", "proar_sign", "proar_kotlin", "proar_unpack", "proar_ktc", "proar_ktcheck"]
bad = 0


def fail(msg):
    global bad
    bad += 1
    print("FAIL", msg)


def script(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


FAKE_D8 = '''#!/usr/bin/env python3
# stand-in for d8: checks its inputs are Java 21 classes, writes a placeholder
import sys, zipfile, struct
a = sys.argv[1:]
open(sys.argv[0] + ".log", "a").write(" ".join(a) + "\\n")
out = a[a.index("--output") + 1]
skip = {"--min-api", "--lib", "--output"}
jars = [x for i, x in enumerate(a) if x.endswith(".jar") and a[i - 1] not in skip]
for j in jars:
    with zipfile.ZipFile(j) as z:
        for n in z.namelist():
            if n.endswith(".class"):
                assert struct.unpack(">H", z.read(n)[6:8])[0] == 65, n + " is not Java 21"
open(out + "/classes.dex", "wb").write(b"dex\\n039\\0" + b"\\0" * 100)
'''
FAKE_KOTLINC = '''#!/usr/bin/env python3
# stand-in for kotlinc: records its arguments and writes a jar
import sys, zipfile
a = sys.argv[1:]
open(sys.argv[0] + ".log", "a").write(" ".join(a) + "\\n")
with zipfile.ZipFile(a[a.index("-d") + 1], "w") as z:
    z.writestr("META-INF/main.kotlin_module", b"x")
'''

FAKE_GIT = '''#!/usr/bin/env python3
# stand-in for git: checks the arguments and "fetches" a copy of $FAKE_REPO
import os, shutil, sys
a = sys.argv[1:]
open(sys.argv[0] + ".log", "a").write(" ".join(a) + "\\n")
assert a[:6] == ["-c", "core.symlinks=false", "-c", "protocol.ext.allow=never", "-c", "fetch.fsckObjects=true"], a
a = a[6:]
cwd = None
if a[0] == "-C":
    cwd, a = a[1], a[2:]
if a[0] == "init":
    os.makedirs(a[-1], exist_ok=True)
elif a[0] == "fetch":
    assert "--" in a and a[-2].startswith("https://"), a
    open(os.path.join(cwd, ".fetched"), "w").write(a[-1])
elif a[0] == "checkout":
    shutil.copytree(os.environ["FAKE_REPO"], cwd, dirs_exist_ok=True)
elif a[0] == "rev-parse":
    print(os.environ.get("FAKE_HEAD") or open(os.path.join(cwd, ".fetched")).read())
'''
FAKE_CURL = '''#!/usr/bin/env python3
# stand-in for curl: checks the arguments and "downloads" from $FAKE_WEB
import os, shutil, sys
a = sys.argv[1:]
open(sys.argv[0] + ".log", "a").write(" ".join(a) + "\\n")
assert a[:6] == ["-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https"], a
assert a[6] == "-o" and a[8] == "--" and a[9].startswith("https://") and len(a) == 10, a
src = os.path.join(os.environ["FAKE_WEB"], a[9].split("?")[0].rsplit("/", 1)[1])
if not os.path.exists(src):
    sys.exit("curl: (22) The requested URL returned error: 404")
shutil.copy(src, a[7])
'''
M = '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.proar.%s">\n  <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="36"/>\n  <application android:hasCode="%s"%s>\n%s  </application>\n</manifest>\n'
ACT = '    <activity android:name="%s" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>\n'


def write(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(data if isinstance(data, bytes) else data.encode())


with tempfile.TemporaryDirectory() as t:
    mods, tools, home = (os.path.join(t, d) for d in ("mods", "sdk/bin", "home"))
    for d in (mods, tools, home, os.path.join(t, "sdk/lib")):
        os.makedirs(d)
    proar = os.path.join(BINDIR, "proar")
    for m in MODULES + ["proar"]:
        if EMU:
            script(os.path.join(mods, m), "#!/bin/sh\nexec %s %s \"$@\"\n" % (" ".join(EMU), os.path.join(BINDIR, m)))
        else:
            os.symlink(os.path.join(BINDIR, m), os.path.join(mods, m))
    shutil.copy(os.path.join(BINDIR, "android_public.tbl"), mods)
    script(os.path.join(tools, "d8"), FAKE_D8)
    script(os.path.join(tools, "kotlinc"), FAKE_KOTLINC)
    script(os.path.join(tools, "git"), FAKE_GIT)
    script(os.path.join(tools, "curl"), FAKE_CURL)
    with zipfile.ZipFile(os.path.join(t, "sdk/lib/kotlin-stdlib.jar"), "w") as z:
        z.writestr("kotlin/stdlib.txt", b"x")
    real_jar = JAR
    stand_in = not os.path.exists(os.path.join(os.path.dirname(JAR), "core-for-system-modules.jar"))
    platform = os.path.join(t, "platform")
    if stand_in:
        JAR = stand_in_platform(JAR, platform)
    else:  # a copy the test may touch
        os.makedirs(platform)
        os.symlink(JAR, os.path.join(platform, "android.jar"))
        shutil.copy(os.path.join(os.path.dirname(JAR), "core-for-system-modules.jar"), platform)
        JAR = os.path.join(platform, "android.jar")
    core = os.path.join(platform, "core-for-system-modules.jar")
    env = dict(os.environ, HOME=home, PROAR_MODULES=mods, ANDROID_JAR=JAR, JAVA_TOOL_OPTIONS="", _JAVA_OPTIONS="",
               PATH=tools + ":" + mods + ":" + os.environ["PATH"])

    def run(*args, extra=None, cwd=t):
        e = dict(env, **(extra or {}))
        e = {k: v for k, v in e.items() if v is not None}
        return subprocess.run([os.path.join(mods, "proar")] + list(args), capture_output=True, text=True, cwd=cwd, env=e, timeout=900)

    def apk_ok(path, want):
        v = subprocess.run(["apksigner", "verify", "--min-sdk-version", "24", path], capture_output=True, text=True, env=env)
        if v.returncode:
            fail("apksigner rejects %s: %s" % (path, v.stderr[-300:]))
            return
        raw = open(path, "rb").read()
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.startswith("META-INF/")]  # apksigner's v1 files
            for i in z.infolist():
                n, x = struct.unpack_from("<HH", raw, i.header_offset + 26)
                if i.filename.endswith(".so") and (i.header_offset + 30 + n + x) % 16384:
                    fail("%s lost 16 KB alignment in %s" % (i.filename, os.path.basename(path)))
        if sorted(names) != sorted(want):
            fail("%s holds %s, wanted %s" % (os.path.basename(path), names, want))

    r = run("--list")
    if r.returncode or "--manifest  %s" % os.path.join(mods, "proar_aapt") not in r.stdout or "--apk" not in r.stdout:
        fail("--list " + r.stdout + r.stderr)

    # a native app: manifest, one library, one asset
    native = os.path.join(t, "native")
    write(native, "AndroidManifest.xml", M % ("hello", "false", "", ACT % "android.app.NativeActivity"))
    write(native, "lib/arm64-v8a/libhello.so", b"\x7fELF" + os.urandom(5000))
    write(native, "assets/a.txt", "asset\n")
    r = run("--apk", "native")
    out = os.path.join(native, "build/org.proar.hello-debug.apk")
    base = ["AndroidManifest.xml", "lib/arm64-v8a/libhello.so", "assets/a.txt"]
    if r.returncode:
        fail("native build " + r.stderr + r.stdout)
    else:
        apk_ok(out, base)
    first = open(out, "rb").read() if os.path.exists(out) else b""
    if not os.path.exists(os.path.join(home, ".proar/debug-key.pem")):
        fail("no debug key made")
    elif os.stat(os.path.join(home, ".proar/debug-key.pem")).st_mode & 0o77:
        fail("debug key is readable by others")
    # a link left in the work folder is removed, not followed
    sentinel = os.path.join(t, "keep")
    write(sentinel, "precious", "x")
    os.symlink(sentinel, os.path.join(native, "build/proar/link"))
    os.makedirs(os.path.join(native, "build/proar/base/deep/er"))
    r = run("--apk", "native")
    if r.returncode or open(out, "rb").read() != first:
        fail("rebuild differs " + r.stderr)
    if not os.path.exists(os.path.join(sentinel, "precious")) or os.path.exists(os.path.join(native, "build/proar/link")):
        fail("work folder cleanup followed a link")

    # release stops unsigned and prints the command; run that command
    rel = os.path.join(t, "native2")
    shutil.copytree(native, rel, ignore=shutil.ignore_patterns("build"))
    nohome = os.path.join(t, "nohome")
    os.makedirs(nohome)
    ks = os.path.join(t, "my release.keystore")
    subprocess.run(["keytool", "-genkeypair", "-keystore", ks, "-storepass", "secret1", "-keypass", "secret1", "-alias", "a",
                    "-keyalg", "RSA", "-keysize", "2048", "-validity", "30", "-dname", "CN=r"], check=True, capture_output=True, env=env)
    r = run("--apk", "native2", "--release", "--ks", ks, extra={"HOME": nohome})
    unsigned = os.path.join(rel, "build/org.proar.hello-release-unsigned.apk")
    lines = [l.strip() for l in r.stdout.split("\n") if l.strip().startswith("apksigner sign")]
    if r.returncode or not os.path.exists(unsigned) or not lines or os.listdir(nohome):
        fail("release build %s %s %s" % (r.returncode, r.stdout, r.stderr))
    else:
        s = subprocess.run(lines[0], shell=True, input="secret1\n", capture_output=True, text=True, cwd=t, env=env)
        signed = os.path.join(rel, "build/org.proar.hello-release.apk")
        if s.returncode or not os.path.exists(signed):
            fail("printed apksigner command: %s %s" % (lines[0], s.stderr[-300:]))
        else:
            apk_ok(signed, base)
    for c in (("key.pem", "cert.pem"),):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=r", "-days", "30",
                        "-keyout", c[0], "-out", c[1]], check=True, capture_output=True, cwd=t)
    r = run("--apk", "native2", "--release", "--key", os.path.join(t, "key.pem"), "--cert", os.path.join(t, "cert.pem"),
            "-o", os.path.join(t, "native2/x.apk"), extra={"HOME": nohome})
    lines = [l.strip() for l in r.stdout.split("\n") if l.strip().startswith("proar --sign sign")]
    if r.returncode or not lines or os.listdir(nohome):
        fail("release with PEM %s %s" % (r.stdout, r.stderr))
    else:
        s = subprocess.run(lines[0], shell=True, capture_output=True, text=True, cwd=t, env=env)
        if s.returncode:
            fail("printed proar command: " + s.stderr[-300:])
        else:
            apk_ok(os.path.join(t, "native2/x-signed.apk"), base)

    # resources, Java and Kotlin
    jv = os.path.join(t, "jv")
    write(jv, "AndroidManifest.xml", M % ("jtest", "true", ' android:label="@string/hello"', ACT % ".Main"))
    write(jv, "res/values/strings.xml", '<resources><string name="hello">Hi there</string></resources>\n')
    write(jv, "java/org/proar/jtest/Main.java", """package org.proar.jtest;
import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;
public class Main extends Activity {
    record Msg(String text) {}
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        TextView t = new TextView(this);
        Runnable r = () -> t.setText(new Msg(getString(R.string.hello)).text());
        r.run();
        setContentView(t);
    }
}
""")
    write(jv, "java/org/proar/jtest/name with space.java", "package org.proar.jtest;\nclass Extra {}\n")
    write(jv, "kotlin/K.kt", "class K\n")
    r = run("--apk", "jv")
    if r.returncode:
        fail("java build " + r.stdout + r.stderr)
    else:
        with zipfile.ZipFile(os.path.join(jv, "build/org.proar.jtest-debug.apk")) as z:
            got = z.namelist()
        apk_ok(os.path.join(jv, "build/org.proar.jtest-debug.apk"), got)
        if not {"AndroidManifest.xml", "resources.arsc", "classes.dex"} <= set(got):
            fail("java APK holds %s" % got)
        with zipfile.ZipFile(os.path.join(jv, "build/proar/classes.jar")) as z:
            cls = set(z.namelist())
        if not {"org/proar/jtest/Main.class", "org/proar/jtest/R$string.class", "org/proar/jtest/Extra.class"} <= cls:
            fail("classes %s" % cls)
        k = open(os.path.join(tools, "kotlinc.log")).read()
        d = open(os.path.join(tools, "d8.log")).read()
        if "-no-jdk -jvm-target 21 -classpath " + JAR not in k or "/gen" not in k:
            fail("kotlinc arguments " + k)
        if "--debug --min-api 24 --lib " + JAR not in d or "kotlin-stdlib.jar" not in d:
            fail("d8 arguments " + d)
        step = "preparing Android's Java library (1 of 3)"
        if step not in r.stdout:
            fail("first build did not prepare the Java library " + r.stdout)
        r = run("--apk", "jv")
        if r.returncode or step in r.stdout:
            fail("second build did not reuse the Java library " + r.stdout + r.stderr)
        st = os.stat(core)
        os.utime(core, ns=(st.st_atime_ns, st.st_mtime_ns + 1))
        r = run("--apk", "jv")
        if r.returncode or step not in r.stdout:
            fail("a changed platform was not noticed " + r.stdout + r.stderr)
        cached = sorted(os.listdir(os.path.join(home, ".proar")))
        if len([n for n in cached if n.startswith("android-java-21-")]) != 2 or any(".tmp-" in n for n in cached):
            fail("cache folder holds %s" % cached)
        relhome = os.path.join(t, "relhome")
        os.makedirs(relhome)
        r = run("--apk", "jv", "--release", extra={"HOME": relhome})
        if r.returncode or "apksigner sign --ks" not in r.stdout or os.path.exists(os.path.join(relhome, ".proar/debug-key.pem")):
            fail("java release build " + r.stdout + r.stderr)

    script(os.path.join(t, "javac17"), "#!/bin/sh\necho 'javac 17.0.2'\n")
    old = os.path.join(t, "old")
    os.makedirs(old)
    os.symlink(os.path.join(t, "javac17"), os.path.join(old, "javac"))
    write(t, "unmarked/build/proar/mine.txt", "mine")
    write(t, "unmarked/AndroidManifest.xml", M % ("u", "false", "", ""))
    os.makedirs(os.path.join(t, "empty"))
    write(t, "awt/AndroidManifest.xml", M % ("a", "true", "", ""))
    write(t, "awt/java/A.java", "public class A { Object c = java.awt.Color.RED; }\n")
    bare = os.path.join(t, "bare")
    os.makedirs(bare)
    os.symlink(real_jar, os.path.join(bare, "android.jar"))
    halts = [
        (["--apk", "empty"], None, "no AndroidManifest.xml"),
        (["--apk", "native", "--ks", "x"], None, "--ks and --key are for --release"),
        (["--apk", "native2", "--release", "--key", "key.pem"], None, "--key needs --cert"),
        (["--apk", "native", "--colour", "red"], None, "unknown option"),
        (["--apk", "native", "--min-sdk", "26"], None, "need res/"),
        (["--apk", "jv"], {"ANDROID_JAR": None}, "needs android.jar"),
        (["--apk", "jv"], {"PATH": old + ":" + env["PATH"]}, "Java 21 or newer"),
        (["--apk", "unmarked"], None, "was not made by P-Roar"),
        (["--apk", "awt"], None, "package java.awt does not exist"),
        (["--nope"], None, "unknown module"),
    ]
    for args, extra, msg in halts:
        r = run(*args, extra=extra)
        if r.returncode != 1 or msg not in r.stderr:
            fail("halt %s rc %d %r" % (args, r.returncode, r.stderr[-300:]))
    r = run("--apk", "awt", extra={"ANDROID_JAR": os.path.join(bare, "android.jar")})
    if r.returncode != 1 or "API 30 or newer" not in r.stderr:
        fail("old platform halt " + r.stderr[-300:])
    if open(os.path.join(t, "unmarked/build/proar/mine.txt")).read() != "mine":
        fail("a folder P-Roar did not make was touched")
    # --module:"a, b, c" builds the folder with those modules; same bytes as --apk
    for args in (["--module:manifest, zip, sign", "native"], ["--module:manifest,zip,sign", "native"],
                 ["--module:", "manifest, zip, sign", "native"], ["--module:all", "native"], ["--module:apk", "native"]):
        os.remove(out)
        r = run(*args)
        if r.returncode or not os.path.exists(out) or open(out, "rb").read() != first:
            fail("%s: %s%s" % (args, r.stdout[-200:], r.stderr[-300:]))
    r = run("--module:all", "native", "-o", os.path.join(t, "named.apk"))
    if r.returncode or not os.path.exists(os.path.join(t, "named.apk")):
        fail("--module: with -o " + r.stderr[-300:])
    module_halts = [
        (["--module:zip, sign", "native"], 'modules: manifest\n  Hint: proar --module:"manifest, zip, sign" native'),
        (["--module:res, kotlin, zip, sign", "jv"], "modules: java dex"),
        (["--module:manifest, nosuch", "native"], "unknown module: nosuch"),
        (["--module:", "  "], "no module named"),
        (["--module:manifest, zip"], "give the source folder"),
        (["--module:manifest, zip", "empty"], "no AndroidManifest.xml or Android.bp"),
    ]
    for args, msg in module_halts:
        r = run(*args)
        if r.returncode != 1 or msg not in r.stderr:
            fail("halt %s rc %d %r" % (args, r.returncode, r.stderr[-300:]))
    # the default output is named after the app
    for i, (manifest, want) in enumerate((
            ('<!-- <manifest package="wrong.one"> -->\n<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
             "  package = 'org.proar.q'\n  android:versionName = '2.5-rc1'>", "org.proar.q-2.5-rc1"),
            ('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="org.proar.v" android:versionName="../../x">',
             "org.proar.v"))):
        d = os.path.join(t, "name%d" % i)
        write(d, "AndroidManifest.xml", manifest + '\n  <application android:hasCode="false"/>\n</manifest>\n')
        r = run("--module:all", "name%d" % i)
        made = glob.glob(os.path.join(d, "build/*.apk"))
        if r.returncode or [os.path.basename(m) for m in made] != [want + "-debug.apk"]:
            fail("app name %s: %s %s" % (want, made, r.stderr[-300:]))
    # one module: the arguments after it go to the module
    r = run("--module:zip", "pack", "z2.apk", "AndroidManifest.xml=native/AndroidManifest.xml")
    if r.returncode or not os.path.exists(os.path.join(t, "z2.apk")):
        fail("--module:zip pass-through " + r.stderr)
    # the short form: -apk -comp -module: -source: -out: -name:
    repo = os.path.join(t, "repo")
    main = os.path.join(repo, "app/src/main")
    write(repo, "app/build.gradle", "plugins {}\n")
    write(main, "AndroidManifest.xml", (M % ("g", "false", "", ACT % "android.app.NativeActivity")).replace(
        'package="org.proar.g"', 'package="org.proar.g" android:versionName="3.1"'))
    write(main, "jniLibs/arm64-v8a/libg.so", b"\x7fELF" + os.urandom(3000))
    write(main, "jniLibs/armeabi-v7a/lib32.so", b"\x7fELF" + os.urandom(3000))
    write(main, "assets/a.txt", "asset\n")
    fake = {"FAKE_REPO": repo}
    url = "-source:https://example.invalid/someone/demo.git"
    commit = "-hash:" + "AB12" * 10
    want = ["AndroidManifest.xml", "lib/arm64-v8a/libg.so", "assets/a.txt"]  # never the 32-bit library
    r = run("-apk", "-comp", "-module:manifest, zip, sign", url, commit, "-out:res/apks", extra=fake)
    made = os.path.join(t, "res/apks/org.proar.g-3.1-debug.apk")
    if r.returncode or not os.path.exists(made):
        fail("url build " + r.stdout[-300:] + r.stderr[-300:])
    else:
        apk_ok(made, want)
        if "source verified, commit " + "ab12" * 10 not in r.stdout or "Gradle project" not in r.stdout:
            fail("url build output " + r.stdout)
        if "fetch -q --depth 1 -- https://example.invalid/someone/demo.git " + "ab12" * 10 not in open(os.path.join(tools, "git.log")).read():
            fail("git arguments " + open(os.path.join(tools, "git.log")).read())
    r = run(url, commit, "-out:res/apks", "-name:Mine.apk", extra=fake)  # again: the old clone is replaced
    if r.returncode or not os.path.exists(os.path.join(t, "res/apks/Mine.apk")):
        fail("-name: " + r.stderr[-300:])
    r = run("-apk", "-comp", "-module:", "manifest,", "zip,", "sign", "-source:native", "-out:~/built", "-name:n_1-2.x")
    if r.returncode or not os.path.exists(os.path.join(home, "built/n_1-2.x.apk")):
        fail("unquoted module list and ~ " + r.stderr[-300:])
    os.remove(out)
    r = run("-apk", "-comp", "-source:native")
    if r.returncode or not os.path.exists(out) or open(out, "rb").read() != first:
        fail("-source: alone " + r.stderr[-300:])
    r = run("-source:native", "-release", "-name:Rel", extra={"HOME": nohome})
    if r.returncode or not os.path.exists(os.path.join(native, "build/Rel-unsigned.apk")) or "Rel.apk" not in r.stdout:
        fail("short release " + r.stdout + r.stderr[-300:])
    short_halts = [(["-source:native", "-name:" + n], "takes only letters, digits and . _ -") for n in
                   ("a;b", "a b", "x+y", "a*b", "a|b", "a&b", "$(id)", "`id`", "a>b", "a=b", "../x", "a/b", "-x", ".x", "a%b", "~x", "a!b")]
    short_halts += [
        ([url], "only fetched with -hash:"),
        ([url, "-hash:abc123"], "not a full hash or a SHA file"),
        ([url, "-hash:" + "g" * 40], "not a full hash or a SHA file"),
        ([url, "-hash:http://example.invalid/SHA256SUMS.txt"], "only https"),
        (["-source:native", commit], "-hash: is for an address or an archive"),
        (["-source:http://example.invalid/x"], "only https"),
        (["-source:nothing-here"], "no such folder"),
        (["-source:native/assets/a.txt"], "not a folder, an address or an archive"),
        (["-apk"], "no -source: given"),
        (["-apk", "native"], "not a setting"),
        (["-source:native", "-colour:red"], "unknown setting"),
        (["-source:native", "-module:zip, sign"], 'modules: manifest\n  Hint: proar -apk -comp -module:"manifest, zip, sign" -source:native'),
        (["-aosp", "-source:native"], "needs an Android.bp tree"),
        (["-source:empty"], "cannot build this yet"),
    ]
    for args, msg in short_halts:
        r = run(*args, extra=fake)
        if r.returncode != 1 or msg not in r.stderr:
            fail("halt %s rc %d %r" % (args, r.returncode, r.stderr[-300:]))
    r = run(url, commit, "-out:res/apks", extra=dict(fake, FAKE_HEAD="0" * 40))
    if r.returncode != 1 or "does not match -hash:" not in r.stderr or os.path.exists(os.path.join(t, "res/apks/.proar-src/demo")):
        fail("wrong commit " + r.stderr[-300:])
    # archives: a folder inside, as repository archives have, checked by SHA-256
    web = os.path.join(t, "web")
    os.makedirs(web)
    packed = os.path.join(web, "demo-3.1.zip")
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, names in os.walk(repo):
            for n in names:
                z.write(os.path.join(d, n), "demo-3.1/" + os.path.relpath(os.path.join(d, n), repo))
    tgz = os.path.join(web, "demo.tar.gz")
    with tarfile.open(tgz, "w:gz") as tf:
        tf.add(repo, "demo-9")
    sha = hashlib.sha256(open(packed, "rb").read()).hexdigest()
    sha_tgz = hashlib.sha256(open(tgz, "rb").read()).hexdigest()
    sums = "# release files\n%s  other.bin\n%s *demo.tar.gz\r\n%s  ./dist/demo-3.1.zip\n" % ("0" * 64, sha_tgz, sha)
    write(web, "SHA256SUMS.txt", sums)
    web_env = {"FAKE_WEB": web}
    address = "-source:https://example.invalid/rel/demo-3.1.zip?raw=true"

    def built(label, r, folder, text):
        apk = os.path.join(t, folder, "org.proar.g-3.1-debug.apk")
        if r.returncode or not os.path.exists(apk) or text not in r.stdout:
            fail("%s: rc=%d %s %s" % (label, r.returncode, r.stdout[-400:], r.stderr[-300:]))
        else:
            apk_ok(apk, want)
            os.remove(apk)

    built("address with a hash", run(address, "-hash:" + sha.upper(), "-out:from-web", extra=web_env), "from-web", "source verified, SHA-256 " + sha)
    built("again, with a local SHA file", run(address, "-hash:web/SHA256SUMS.txt", "-out:from-web", extra=web_env), "from-web", "source verified, SHA-256 " + sha)
    built("with a SHA file address", run(address, "-hash:https://example.invalid/rel/SHA256SUMS.txt", "-out:from-web2", extra=web_env), "from-web2", "source verified")
    built("local zip, SHA file beside it", run("-source:web/demo-3.1.zip", "-out:local1"), "local1", "source verified, SHA-256 " + sha)
    built("local tar.gz, * and CRLF", run("-source:web/demo.tar.gz", "-out:local2"), "local2", "source verified, SHA-256 " + sha_tgz)
    write(web, "demo.tar.gz.sha256", sha_tgz + "\n")
    built("a bare hash in NAME.sha256", run("-source:web/demo.tar.gz", "-out:local3"), "local3", "source verified, SHA-256 " + sha_tgz)
    os.makedirs(os.path.join(t, "plain dir"))
    shutil.copy(packed, os.path.join(t, "plain dir/My App (1).zip"))
    built("no hash anywhere", run("-source:plain dir/My App (1).zip", "-out:local4"), "local4", "note: not verified")

    def must_halt(label, r, msg, gone):
        if r.returncode != 1 or msg not in r.stderr or "unpacking the source" in r.stdout:
            fail("%s: rc=%d %r" % (label, r.returncode, r.stderr[-300:]))
        for g in gone:
            if os.path.exists(os.path.join(t, g)):
                fail(label + ": left " + g)

    wrong = "-hash:" + "1" * 64
    must_halt("wrong hash for an address", run(address, wrong, "-out:w1", extra=web_env), "does not match its SHA-256", ["w1/.proar-src/demo-3.1.zip", "w1/.proar-src/demo-3.1.zip.d"])
    must_halt("wrong hash for a file", run("-source:web/demo-3.1.zip", wrong, "-out:w2"), "does not match its SHA-256", ["w2/.proar-src/demo-3.1.zip.d"])
    if not os.path.exists(packed):
        fail("a local archive was removed")
    must_halt("a commit hash for an archive", run(address, commit, "-out:w3", extra=web_env), "checked with its SHA-256", ["w3/.proar-src/demo-3.1.zip"])
    write(web, "other.sums", "%s  somebody-else.zip\n%s  another.zip\n" % (sha, sha))
    must_halt("SHA file without the name", run(address, "-hash:web/other.sums", "-out:w4", extra=web_env), "no hash for demo-3.1.zip", ["w4/.proar-src/demo-3.1.zip"])
    write(web, "two.sums", "%s  demo-3.1.zip\n%s  demo-3.1.zip\n" % (sha, "2" * 64))
    must_halt("SHA file with two hashes", run(address, "-hash:web/two.sums", "-out:w5", extra=web_env), "two hashes", ["w5/.proar-src/demo-3.1.zip"])
    write(web, "empty.sums", "\n   \n# nothing\n")
    must_halt("empty SHA file", run(address, "-hash:web/empty.sums", "-out:w6", extra=web_env), "no hash for", [])
    must_halt("download fails", run("-source:https://example.invalid/rel/nothing.zip", "-hash:" + sha, "-out:w7", extra=web_env), "step failed", [])
    os.makedirs(os.path.join(t, "w8/.proar-src"))
    write(t, "w8/.proar-src/demo-3.1.zip", "mine")
    must_halt("somebody else's file", run(address, "-hash:" + sha, "-out:w8", extra=web_env), "not made by P-Roar", [])
    if open(os.path.join(t, "w8/.proar-src/demo-3.1.zip")).read() != "mine":
        fail("a file P-Roar did not make was changed")
    # a git repository may take its commit from a SHA file too
    write(t, "commits.txt", "# pinned\n%s  demo\n" % ("ab12" * 10))
    built("git with a SHA file", run(url, "-hash:commits.txt", "-out:from-git", extra=fake), "from-git", "source verified, commit " + "ab12" * 10)
    # Termux wake lock: held for the build and released however it ends
    locks = os.path.join(t, "lockbin")
    held = os.path.join(t, "wake.log")
    os.makedirs(locks)
    for verb in ("lock", "unlock"):
        script(os.path.join(locks, "termux-wake-" + verb), "#!/bin/sh\necho %s >> '%s'\n" % (verb, held))
    withlock = {"PATH": locks + ":" + env["PATH"]}
    for label, args, extra, rc, want in (
            ("build", ["--apk", "jv"], {}, 0, "lock\nunlock\n"),
            ("kept lock", ["--apk", "jv"], {"PROAR_WAKE_LOCK": "keep"}, 0, "lock\n"),
            ("no lock", ["--apk", "jv"], {"PROAR_WAKE_LOCK": "0"}, 0, ""),
            ("failing build", ["--apk", "jv", "--key", "k.pem"], {}, 1, "lock\nunlock\n")):
        if os.path.exists(held):
            os.remove(held)
        r = run(*args, extra=dict(withlock, **extra))
        got = open(held).read() if os.path.exists(held) else ""
        if r.returncode != rc or got != want or (rc and "proar halt!" not in r.stderr):
            fail("wake lock, %s: rc=%d lock calls %r %s" % (label, r.returncode, got, r.stderr[-300:]))
    # module pass-through
    r = run("--zip", "pack", "z.apk", "AndroidManifest.xml=native/AndroidManifest.xml")
    if r.returncode or not os.path.exists(os.path.join(t, "z.apk")):
        fail("--zip pass-through " + r.stderr)
    r = run("--manifest", "native/AndroidManifest.xml", "m.bin")
    if r.returncode or open(os.path.join(t, "m.bin"), "rb").read(2) != b"\x03\x00":
        fail("--manifest pass-through " + r.stderr)
print("PROAR %s bad=%d (%d halt cases; curl, git, d8 and kotlinc are stand-ins here%s)" % ("OK" if bad == 0 else "FAIL", bad, len(halts) + len(module_halts) + len(short_halts) + 10,
      "; so is the core library jar" if stand_in else ""))
sys.exit(1 if bad else 0)
