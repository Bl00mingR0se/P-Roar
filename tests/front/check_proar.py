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
import fcntl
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
        return subprocess.run([os.path.join(mods, "proar")] + list(args), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              cwd=cwd, env=e, timeout=900)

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
    out = os.path.join(t, "out/org.proar.hello-debug.apk")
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
    # a build works in Compile/ and writes to out/, where proar is run. A good one
    # empties Compile/ and leaves the output and its log; the app is not touched
    comp = os.path.join(t, "Compile")
    work = os.path.join(comp, "artifacts")
    log = out + ".log"
    def held():
        return sorted(os.path.relpath(os.path.join(d, n), comp) for d, dirs, names in os.walk(comp) for n in dirs + names)
    parts = [".proar-compile", "artifacts", "assembly", "core", "dependencies", "source"]
    if held() != parts:
        fail("left under Compile after a good build: %s" % held())
    if sorted(os.listdir(os.path.join(t, "out"))) != sorted([os.path.basename(out), os.path.basename(log)]):
        fail("left in out after a good build: %s" % os.listdir(os.path.join(t, "out")))
    if os.path.exists(os.path.join(native, "build")):
        fail("the app folder was written to")
    text = open(log).read() if os.path.exists(log) else ""
    for want in ["command:", "step: packing", "step: signing", "proar_zip", "output: ", "built, emptying"]:
        if want not in text:
            fail("the log does not say " + want)
    # whatever was put under Compile/ goes with it; a link is removed, never followed
    sentinel = os.path.join(t, "keep")
    write(sentinel, "precious", "x")
    r = run("--apk", "native", "--keep-work")
    if r.returncode or not os.path.exists(os.path.join(work, "unsigned.apk")):
        fail("--keep-work did not keep the work folder " + r.stderr)
    os.symlink(sentinel, os.path.join(work, "link"))
    os.symlink(sentinel, os.path.join(comp, "core", "java"))
    os.makedirs(os.path.join(comp, "dependencies/gradle/deep/er"))
    r = run("--apk", "native")
    if r.returncode or open(out, "rb").read() != first:
        fail("rebuild differs " + r.stderr)
    if not os.path.exists(os.path.join(sentinel, "precious")) or held() != parts:
        fail("emptying Compile followed a link, or left something: %s" % held())
    if "cannot be reused yet" not in open(log).read():
        fail("the log does not say why leftovers were cleared")
    # what has to survive may not be under Compile/
    for inside in ["Compile/x.apk", "Compile/artifacts/x.apk", "Compile/artifacts/base/../x.apk", "Compile/new/x.apk"]:
        r = run("--apk", "native", "-o", inside)
        if r.returncode != 1 or "may not go under Compile/" not in r.stderr:
            fail("output under Compile %s: %d %s" % (inside, r.returncode, r.stderr[-200:]))
    shutil.copytree(native, os.path.join(comp, "source/mine"))
    r = run("--apk", "Compile/source/mine")
    if r.returncode != 1 or "the app is under Compile/" not in r.stderr or not os.path.exists(os.path.join(comp, "source/mine/assets/a.txt")):
        fail("app under Compile: %d %s" % (r.returncode, r.stderr[-200:]))
    shutil.rmtree(os.path.join(comp, "source/mine"))
    # a failed build keeps everything, explains itself in out/build.log, and
    # leaves the last good output alone
    before = open(out, "rb").read()
    write(native, "res/values/bad.xml", "<resources><string name='x'>unclosed</resources>\n")
    r = run("--apk", "native")
    failed = os.path.join(t, "out/build.log")
    text = open(failed).read() if os.path.exists(failed) else ""
    if r.returncode == 0 or not os.listdir(work) or open(out, "rb").read() != before:
        fail("a failed build: rc %d, work holds %s" % (r.returncode, os.listdir(work)))
    if "proar halt!" not in text or "step failed" not in text or "bad.xml" not in text:
        fail("the failure log does not explain itself: " + text[-600:])
    shutil.rmtree(os.path.join(native, "res"))
    r = run("--apk", "native")
    if r.returncode or os.path.exists(failed) or held() != parts:
        fail("the build after a failed one: " + r.stderr[-300:])
    # one build at a time in a folder
    with open(os.path.join(comp, ".proar-compile")) as mark:
        fcntl.flock(mark, fcntl.LOCK_EX)
        r = run("--apk", "native")
        if r.returncode != 1 or "another build is running" not in r.stderr:
            fail("second build: %d %s" % (r.returncode, r.stderr[-200:]))
    # a Compile/ that P-Roar did not make is left alone
    other = os.path.join(t, "foreign")
    write(other, "Compile/source/mine.txt", "mine")
    r = run("--apk", native, cwd=other)
    if r.returncode != 1 or "was not made by P-Roar" not in r.stderr or not os.path.exists(os.path.join(other, "Compile/source/mine.txt")):
        fail("somebody else's Compile: %d %s" % (r.returncode, r.stderr[-200:]))

    # release stops unsigned and prints the command; run that command
    rel = os.path.join(t, "native2")
    shutil.copytree(native, rel)
    nohome = os.path.join(t, "nohome")
    os.makedirs(nohome)
    ks = os.path.join(t, "my release.keystore")
    subprocess.run(["keytool", "-genkeypair", "-keystore", ks, "-storepass", "secret1", "-keypass", "secret1", "-alias", "a",
                    "-keyalg", "RSA", "-keysize", "2048", "-validity", "30", "-dname", "CN=r"], check=True, capture_output=True, env=env)
    r = run("--apk", "native2", "--release", "--ks", ks, extra={"HOME": nohome})
    unsigned = os.path.join(t, "out/org.proar.hello-release-unsigned.apk")
    lines = [l.strip() for l in r.stdout.split("\n") if l.strip().startswith("apksigner sign")]
    if r.returncode or not os.path.exists(unsigned) or not lines or os.listdir(nohome):
        fail("release build %s %s %s" % (r.returncode, r.stdout, r.stderr))
    else:
        s = subprocess.run(lines[0], shell=True, input="secret1\n", capture_output=True, text=True, cwd=t, env=env)
        signed = os.path.join(t, "out/org.proar.hello-release.apk")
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
    r = run("--apk", "jv", "--keep-work")
    if r.returncode:
        fail("java build " + r.stdout + r.stderr)
    else:
        with zipfile.ZipFile(os.path.join(t, "out/org.proar.jtest-debug.apk")) as z:
            got = z.namelist()
        apk_ok(os.path.join(t, "out/org.proar.jtest-debug.apk"), got)
        if not {"AndroidManifest.xml", "resources.arsc", "classes.dex"} <= set(got):
            fail("java APK holds %s" % got)
        with zipfile.ZipFile(os.path.join(t, "Compile/artifacts/classes.jar")) as z:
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
        made = glob.glob(os.path.join(t, "out", want + "-debug.apk"))
        if r.returncode or not made:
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
    if r.returncode or not os.path.exists(os.path.join(t, "out/Rel-unsigned.apk")) or "Rel.apk" not in r.stdout:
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
    if r.returncode != 1 or "does not match -hash:" not in r.stderr or os.path.exists(os.path.join(t, "Compile/source/.proar-src/demo")):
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
    must_halt("wrong hash for an address", run(address, wrong, "-out:w1", extra=web_env), "does not match its SHA-256", ["Compile/source/.proar-src/demo-3.1.zip", "Compile/source/.proar-src/demo-3.1.zip.d"])
    must_halt("wrong hash for a file", run("-source:web/demo-3.1.zip", wrong, "-out:w2"), "does not match its SHA-256", ["Compile/source/.proar-src/demo-3.1.zip.d"])
    if not os.path.exists(packed):
        fail("a local archive was removed")
    must_halt("a commit hash for an archive", run(address, commit, "-out:w3", extra=web_env), "checked with its SHA-256", ["Compile/source/.proar-src/demo-3.1.zip"])
    write(web, "other.sums", "%s  somebody-else.zip\n%s  another.zip\n" % (sha, sha))
    must_halt("SHA file without the name", run(address, "-hash:web/other.sums", "-out:w4", extra=web_env), "no hash for demo-3.1.zip", ["Compile/source/.proar-src/demo-3.1.zip"])
    write(web, "two.sums", "%s  demo-3.1.zip\n%s  demo-3.1.zip\n" % (sha, "2" * 64))
    must_halt("SHA file with two hashes", run(address, "-hash:web/two.sums", "-out:w5", extra=web_env), "two hashes", ["Compile/source/.proar-src/demo-3.1.zip"])
    write(web, "empty.sums", "\n   \n# nothing\n")
    must_halt("empty SHA file", run(address, "-hash:web/empty.sums", "-out:w6", extra=web_env), "no hash for", [])
    must_halt("download fails", run("-source:https://example.invalid/rel/nothing.zip", "-hash:" + sha, "-out:w7", extra=web_env), "step failed", [])
    theirs = os.path.join(t, "Compile/source/.proar-src")
    shutil.rmtree(theirs, ignore_errors=True)
    os.makedirs(theirs)
    write(theirs, "demo-3.1.zip", "mine")
    must_halt("somebody else's file", run(address, "-hash:" + sha, "-out:w8", extra=web_env), "not made by P-Roar", [])
    if open(os.path.join(theirs, "demo-3.1.zip")).read() != "mine":
        fail("a file P-Roar did not make was changed")
    shutil.rmtree(theirs)
    # a name and password in an address stay out of the log
    r = run("-source:https://bob:hunter2@example.invalid/rel/nothing.zip", "-hash:" + "3" * 64, extra=web_env)
    said = open(os.path.join(t, "out/build.log")).read()
    if r.returncode != 1 or "hunter2" in said or "https://***@example.invalid" not in said:
        fail("password in the log: %d %s" % (r.returncode, said[-600:]))
    # a git repository may take its commit from a SHA file too
    write(t, "commits.txt", "# pinned\n%s  demo\n" % ("ab12" * 10))
    built("git with a SHA file", run(url, "-hash:commits.txt", "-out:from-git", extra=fake), "from-git", "source verified, commit " + "ab12" * 10)
    # outside dependencies: --need takes files and https links, each checked
    dep = os.path.join(t, "deps")
    os.makedirs(dep)
    for name in ("one.jar", "two.jar"):
        with zipfile.ZipFile(os.path.join(dep, name), "w") as z:
            z.writestr("org/x/%s.txt" % name, name)
    h = {n: hashlib.sha256(open(os.path.join(dep, n), "rb").read()).hexdigest() for n in ("one.jar", "two.jar")}
    write(dep, "one.jar.sha256", h["one.jar"] + "  one.jar\n")
    shutil.copy(os.path.join(dep, "two.jar"), os.path.join(web, "far.jar"))
    write(web, "far.jar.sha256", h["two.jar"] + "  far.jar\n")
    link = "https://example.invalid/rel/far.jar"

    def needs(label, value, want, extra=None, short=False):
        args = ["-apk", "-comp", "-source:jv", "-out:need-out", "-need:" + value] if short else ["--apk", "jv", "--need", value]
        r = run(*args, extra=extra)
        if want is None:
            if r.returncode or r.stdout.count("dependency verified") < 1:
                fail("need, %s: rc=%d %s %s" % (label, r.returncode, r.stdout[-400:], r.stderr[-300:]))
        elif r.returncode != 1 or "proar halt!" not in r.stderr or want not in r.stderr:
            fail("need, %s: rc=%d wanted %r, got %r" % (label, r.returncode, want, r.stderr[-400:]))
        return r

    r = needs("a file with its SHA file", "deps/one.jar", None)
    r = needs("a list with spaces, #hash and a link", "deps/one.jar , deps/two.jar#" + h["two.jar"].upper(), None)
    if r.stdout.count("dependency verified") != 2:
        fail("need: both entries of the list: " + r.stdout[-400:])
    needs("a link with the publisher's SHA file", link, None, extra=web_env)
    needs("a link with its hash", link + "#" + h["two.jar"], None, extra=web_env)
    needs("quotes kept by a script", '"deps/one.jar"', None)
    needs("the short form", "deps/one.jar", None, short=True)
    write(t, "good.list", '"deps/one.jar,\n deps/two.jar#%s"\n' % h["two.jar"])
    needs("a list file", "@good.list", None)
    for label, text in (("no closing quote", '"deps/one.jar'), ("no opening quote", 'deps/one.jar"'), ("no quotes", "deps/one.jar")):
        write(t, "bad.list", text + "\n")
        needs("list file with " + label, "@bad.list", "missing quote")
    needs("one quote on the command line", '"deps/one.jar', "missing quote")
    needs("wrong hash", "deps/two.jar#" + "0" * 64, "does not match its SHA-256")
    needs("wrong hash for a link", link + "#" + "0" * 64, "does not match its SHA-256", extra=web_env)
    needs("no hash anywhere", "deps/two.jar", "no SHA-256 for")
    needs("a doubled comma", "deps/one.jar,,deps/two.jar", "empty entry")
    needs("a trailing comma", "deps/one.jar,", "empty entry")
    needs("http", "http://example.invalid/a.jar", "only https")
    needs("not a library", "https://github.com/NAME/APP", "a .jar or .aar file")
    needs("no such file", "deps/none.jar", "no such dependency file")
    needs("the same name twice", "deps/one.jar,deps/one.jar", "same file name")
    # asked in a terminal, and only there
    for label, typed, rc, want in (("an answer", '"deps/one.jar"\n', 0, "dependency verified"),
                                   ("none", "\n", 0, "Any outside dependencies"),
                                   ("unquoted answer", "deps/one.jar\n", 1, "missing quote")):
        master, slave = os.openpty()
        os.write(master, typed.encode())
        p = subprocess.run([os.path.join(mods, "proar"), "--apk", "jv"], stdin=slave, capture_output=True, text=True, cwd=t, env=env, timeout=900)
        os.close(master)
        os.close(slave)
        if p.returncode != rc or want not in p.stdout + p.stderr or "Any outside dependencies" not in p.stdout:
            fail("asked, %s: rc=%d %s %s" % (label, p.returncode, p.stdout[-400:], p.stderr[-300:]))
    r = subprocess.run([os.path.join(mods, "proar"), "--apk", "jv"], stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=t, env=env, timeout=900)
    if r.returncode or "Any outside dependencies" in r.stdout:
        fail("asked without a terminal: " + r.stdout[-300:] + r.stderr[-300:])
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
