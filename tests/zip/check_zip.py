#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_zip pack. usage: check_zip.py BIN
Checks contents and CRCs with Python's zipfile, stored method, fixed dates,
data alignment (16 KB for lib/*.so, 4 bytes otherwise), zipalign -c when
installed, byte-for-byte reproducibility and the halt cases.
env PROAR_EMU runs an ARM64 binary, e.g. "qemu-aarch64 -L SYSROOT".
"""
import os, random, shutil, struct, subprocess, sys, tempfile, zipfile

EMU = os.environ.get("PROAR_EMU", "").split()
BIN = os.path.abspath(sys.argv[1])
bad = 0


def run(args, cwd):
    return subprocess.run(EMU + [BIN, "pack"] + args, capture_output=True, text=True, cwd=cwd, timeout=900)


def fail(msg):
    global bad
    bad += 1
    print("FAIL", msg)


def data_offsets(path):
    raw = open(path, "rb").read()
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            n, x = struct.unpack_from("<HH", raw, i.header_offset + 26)
            yield i, i.header_offset + 30 + n + x


def verify(path, want, order):
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            fail("CRC mismatch in %s" % z.testzip())
        names = z.namelist()
        if names != order:
            fail("order %s != %s" % (names, order))
        for n in names:
            if z.read(n) != want[n]:
                fail("content of %r" % n)
    for i, off in data_offsets(path):
        align = 16384 if i.filename.startswith("lib/") and i.filename.endswith(".so") else 4
        if i.compress_type != 0 or i.date_time != (1980, 1, 1, 0, 0, 0) or off % align:
            fail("%r method %d date %s offset %d align %d" % (i.filename, i.compress_type, i.date_time, off, align))
    if shutil.which("zipalign"):
        r = subprocess.run(["zipalign", "-c", "-p", "4", path], capture_output=True, text=True)
        if r.returncode:
            fail("zipalign -c rejects " + path + r.stdout[-300:])


with tempfile.TemporaryDirectory() as t:
    rnd = random.Random(1)
    files = {
        "AndroidManifest.xml": b"\x03\x00\x08\x00" + bytes(rnd.getrandbits(8) for _ in range(2000)),
        "tree/lib/arm64-v8a/libx.so": bytes(rnd.getrandbits(8) for _ in range(100001)),
        "tree/lib/arm64-v8a/liby.so": b"\x7fELF" * 9000,
        "tree/res/a.txt": b"hello\n",
        "tree/res/sub/empty.bin": b"",
        "tree/res/zz/big.bin": os.urandom(1500000),
        "tree/assets/na\u00efve \u00fc.txt": "Grüße".encode(),
        "tree/.hidden": b"h",
        "extra.txt": b"x" * 65536,
    }
    for name, data in files.items():
        p = os.path.join(t, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)
    tree = sorted((n[5:] for n in files if n.startswith("tree/")), key=lambda s: [c.encode() for c in s.split("/")])
    want = {n: files["tree/" + n] for n in tree}
    want.update({"AndroidManifest.xml": files["AndroidManifest.xml"], "x/extra": files["extra.txt"], "lib/arm64-v8a/libz.so": files["extra.txt"]})
    open(os.path.join(t, "list.txt"), "w").write("# list file\r\nx/extra=extra.txt\r\n\nlib/arm64-v8a/libz.so=extra.txt\n")
    args = ["AndroidManifest.xml=AndroidManifest.xml", "-C", "tree", "@list.txt"]
    os.mkdir(os.path.join(t, "out"))
    r = run(["out/a.apk"] + args, t)
    if r.returncode:
        fail("pack rc %d %s" % (r.returncode, r.stderr))
    else:
        verify(os.path.join(t, "out/a.apk"), want, ["AndroidManifest.xml"] + tree + ["x/extra", "lib/arm64-v8a/libz.so"])
        run(["out/b.apk"] + args, t)
        if open(os.path.join(t, "out/a.apk"), "rb").read() != open(os.path.join(t, "out/b.apk"), "rb").read():
            fail("not reproducible")
        if os.path.exists(os.path.join(t, "out/a.apk.tmp")):
            fail("temporary file left behind")
    # prefix form, check and list
    r = run(["out/p.apk", "AndroidManifest.xml=AndroidManifest.xml", "lib/=tree/lib", "assets/=tree/assets/"], t)
    with zipfile.ZipFile(os.path.join(t, "out/p.apk")) if r.returncode == 0 else open(os.devnull) as z:
        names = z.namelist() if r.returncode == 0 else []
    if names != ["AndroidManifest.xml", "lib/arm64-v8a/libx.so", "lib/arm64-v8a/liby.so", "assets/na\u00efve \u00fc.txt"]:
        fail("prefix form %s %s" % (names, r.stderr))
    r = subprocess.run(EMU + [BIN, "check", "out/p.apk"], capture_output=True, text=True, cwd=t)
    if r.returncode or "check OK" not in r.stderr:
        fail("check rejects a good APK " + r.stderr)
    r = subprocess.run(EMU + [BIN, "list", "tree"], capture_output=True, text=True, cwd=t)
    if r.returncode or r.stdout.split("\n")[:-1] != ["tree/" + n for n in tree]:
        fail("list %r %s" % (r.stdout, r.stderr))
    good = open(os.path.join(t, "out/p.apk"), "rb").read()
    so = good.index(files["tree/lib/arm64-v8a/liby.so"][:64])
    broken = {"checksum": good[:so] + b"X" + good[so + 1:], "junk": b"x" * 100}
    run(["out/abi.apk", "AndroidManifest.xml=AndroidManifest.xml", "lib/armeabi-v7a/libx.so=extra.txt"], t)
    broken["abi"] = open(os.path.join(t, "out/abi.apk"), "rb").read()
    run(["out/nomf.apk", "a=extra.txt"], t)
    broken["no manifest"] = open(os.path.join(t, "out/nomf.apk"), "rb").read()
    run(["out/txt.apk", "AndroidManifest.xml=extra.txt"], t)
    broken["text manifest"] = open(os.path.join(t, "out/txt.apk"), "rb").read()
    with zipfile.ZipFile(os.path.join(t, "out/un.apk"), "w") as z:
        z.writestr("AndroidManifest.xml", files["AndroidManifest.xml"])
        z.writestr("lib/arm64-v8a/liba.so", b"\x7fELF" * 10)
    broken["unaligned"] = open(os.path.join(t, "out/un.apk"), "rb").read()
    for label, data, msg in [(k, v, m) for (k, v), m in zip(broken.items(), ["checksum mismatch", "not a plain ZIP", "only arm64-v8a", "no AndroidManifest", "not binary XML", "not aligned"])]:
        open(os.path.join(t, "bad.apk"), "wb").write(data)
        r = subprocess.run(EMU + [BIN, "check", "bad.apk"], capture_output=True, text=True, cwd=t)
        if r.returncode != 1 or msg not in r.stderr:
            fail("check %s rc %d %r" % (label, r.returncode, r.stderr[:200]))
    halts = [
        ("duplicate", ["a=extra.txt", "a=extra.txt"], "two entries are named"),
        ("missing", ["a=nope"], "cannot open"),
        ("dotdot", ["../a=extra.txt"], "bad entry name"),
        ("absolute", ["/a=extra.txt"], "bad entry name"),
        ("empty part", ["a//b=extra.txt"], "bad entry name"),
        ("folder as file", ["a=tree"], "cannot read"),
        ("no equals", ["extra.txt"], "expected NAME=PATH"),
        ("nothing", ["-C", "empty"], "nothing to pack"),
        ("self", ["-C", "."], "contain itself"),
    ]
    os.mkdir(os.path.join(t, "empty"))
    for label, extra, msg in halts:
        out = "h.apk"
        r = run([out] + extra, t)
        left = [p for p in (out, out + ".tmp") if os.path.exists(os.path.join(t, p))]
        if r.returncode != 1 or msg not in r.stderr or left:
            fail("halt %s rc %d left %s %r" % (label, r.returncode, left, r.stderr[:200]))
print("ZIP %s bad=%d (%d entries, %d halt and 6 check cases)" % ("OK" if bad == 0 else "FAIL", bad, len(want), len(halts)))
sys.exit(1 if bad else 0)
