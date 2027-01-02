#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Checks proar_unpack against Python's own zipfile, tarfile, gzip and hashlib.
#   python3 check_unpack.py BINDIR      (PROAR_EMU="qemu-aarch64 ..." off ARM64)
import gzip
import hashlib
import io
import os
import random
import shlex
import subprocess
import sys
import tarfile
import tempfile
import zipfile

EMU = shlex.split(os.environ.get("PROAR_EMU", ""))
TOOL = os.path.join(os.path.abspath(sys.argv[1]), "proar_unpack")
bad = 0
halts = 0


def fail(what):
    global bad
    bad += 1
    print("FAIL:", what)


def run(*args):
    return subprocess.run(EMU + [TOOL] + list(args), capture_output=True, text=True, timeout=600)


def tree(root):
    out = {}
    for d, dirs, files in os.walk(root):
        for n in dirs:
            out[os.path.relpath(os.path.join(d, n), root) + "/"] = None
        for n in files:
            p = os.path.join(d, n)
            if os.path.islink(p):
                fail("a link was made: " + p)
                continue
            with open(p, "rb") as f:
                data = f.read()
            out[os.path.relpath(p, root)] = (data, bool(os.stat(p).st_mode & 0o100))
    return out


def sample_files():
    r = random.Random(7)
    files = {
        "a.txt": b"hello\n" * 500,
        "empty": b"",
        "one": b"x",
        "bin/random.bin": bytes(r.getrandbits(8) for _ in range(200000)),
        "bin/zeros.bin": bytes(400000),
        "src/deep/er/est/code.java": b"".join(b"int v%d = %d;\n" % (i, i * i) for i in range(20000)),
        "src/" + "n" * 150 + "/long-name-" + "y" * 90 + ".txt": b"long names\n",
        "run.sh": b"#!/bin/sh\necho hi\n",
    }
    # far back references: the same 30000 byte chunk again and again
    chunk = bytes(r.getrandbits(8) for _ in range(30000))
    files["far.bin"] = chunk * 9
    return files


def expect_tree(files, links):
    out = {}
    for name, data in files.items():
        parts = name.split("/")
        for i in range(1, len(parts)):
            out["/".join(parts[:i]) + "/"] = None
        out[name] = (data, name.endswith(".sh"))
    for name, target in links.items():
        out[name] = (target.encode(), False)
    out["hollow/"] = None
    return out


def make_zip(path, files, links, method, level=None):
    with zipfile.ZipFile(path, "w", method, compresslevel=level) as z:
        z.writestr(zipfile.ZipInfo("hollow/"), b"")
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            info.compress_type = method
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            z.writestr(info, data, compresslevel=level)
        for name, target in links.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o120777 << 16
            z.writestr(info, target)


def make_tar(path, files, links, mode, fmt):
    with tarfile.open(path, mode, format=fmt) as t:
        d = tarfile.TarInfo("hollow")
        d.type = tarfile.DIRTYPE
        t.addfile(d)
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith(".sh") else 0o644
            t.addfile(info, io.BytesIO(data))
        for name, target in links.items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            t.addfile(info)


def good(work, name, path, want):
    out = os.path.join(work, "out-" + name)
    r = run("extract", path, out)
    if r.returncode != 0:
        fail("%s: rc=%d %s" % (name, r.returncode, r.stderr.strip()))
        return
    got = tree(out)
    if got != want:
        missing = sorted(set(want) - set(got))
        extra = sorted(set(got) - set(want))
        differ = sorted(k for k in want if k in got and got[k] != want[k])
        fail("%s: missing %s extra %s differ %s" % (name, missing[:3], extra[:3], differ[:3]))
    if os.path.exists(out + ".tar.tmp"):
        fail(name + ": the temporary tar was left behind")


def halt(work, name, data, word):
    global halts
    halts += 1
    path = os.path.join(work, "bad-" + name)
    with open(path, "wb") as f:
        f.write(data)
    box = os.path.join(work, "box-" + name)
    os.mkdir(box)
    r = run("extract", path, os.path.join(box, "out"))
    if r.returncode != 1 or "proar_unpack halt!" not in r.stderr or word not in r.stderr:
        fail("%s: wanted a halt about %r, got rc=%d %r" % (name, word, r.returncode, r.stderr.strip()[:200]))
    if any(n not in ("out", "out.tar.tmp") for n in os.listdir(box)):
        fail(name + ": something was written outside the folder")


def raw_zip(names):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.writestr(zipfile.ZipInfo(n), b"data " * 100)
    return b.getvalue()


def raw_tar(entries):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w", format=tarfile.GNU_FORMAT) as t:
        for name, kind, link in entries:
            info = tarfile.TarInfo(name)
            info.type = kind
            info.linkname = link
            data = b"evil" if kind == tarfile.REGTYPE else b""
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return b.getvalue()


def main():
    files = sample_files()
    links = {"link-out": "../../../etc/passwd"}
    want = expect_tree(files, links)
    with tempfile.TemporaryDirectory() as work:
        j = lambda n: os.path.join(work, n)
        make_zip(j("s.zip"), files, links, zipfile.ZIP_STORED)
        good(work, "zip-stored", j("s.zip"), want)
        for level in (1, 9):
            make_zip(j("d%d.zip" % level), files, links, zipfile.ZIP_DEFLATED, level)
            good(work, "zip-deflate-%d" % level, j("d%d.zip" % level), want)
        for fmt, tag in ((tarfile.PAX_FORMAT, "pax"), (tarfile.GNU_FORMAT, "gnu")):
            make_tar(j(tag + ".tar"), files, links, "w", fmt)
            good(work, "tar-" + tag, j(tag + ".tar"), want)
            make_tar(j(tag + ".tar.gz"), files, links, "w:gz", fmt)
            good(work, "targz-" + tag, j(tag + ".tar.gz"), want)
        short = {k: v for k, v in files.items() if len(k) < 100}
        make_tar(j("u.tar.gz"), short, links, "w:gz", tarfile.USTAR_FORMAT)
        good(work, "targz-ustar", j("u.tar.gz"), expect_tree(short, links))
        # two gzip members back to back, and a fixed-code block
        with open(j("pax.tar"), "rb") as f:
            whole = f.read()
        with open(j("two.tar.gz"), "wb") as f:
            f.write(gzip.compress(whole[:100000]) + gzip.compress(whole[100000:]))
        good(work, "targz-two-members", j("two.tar.gz"), want)
        for level in (0, 1):
            with open(j("l%d.tar.gz" % level), "wb") as f:
                f.write(gzip.compress(whole, level))
            good(work, "targz-level-%d" % level, j("l%d.tar.gz" % level), want)
        make_zip(j("tiny.zip"), {"t": b"abcabcabc"}, {}, zipfile.ZIP_DEFLATED)
        good(work, "zip-tiny", j("tiny.zip"), expect_tree({"t": b"abcabcabc"}, {}))

        # SHA-256 against hashlib, around the padding edges
        r = random.Random(11)
        for n in (0, 1, 3, 55, 56, 63, 64, 65, 119, 120, 127, 128, 4095, 4096, 4097, 1000003):
            data = bytes(r.getrandbits(8) for _ in range(n))
            with open(j("h%d" % n), "wb") as f:
                f.write(data)
            got = run("sha256", j("h%d" % n))
            if got.returncode != 0 or got.stdout.split()[:1] != [hashlib.sha256(data).hexdigest()]:
                fail("sha256 of %d bytes: %r" % (n, got.stdout[:80]))

        # must stop
        halt(work, "dotdot.zip", raw_zip(["../escape"]), "leaves its folder")
        halt(work, "dotdot-deep.zip", raw_zip(["a/b/../../../escape"]), "leaves its folder")
        halt(work, "absolute.zip", raw_zip(["/abs"]), "starts with /")
        halt(work, "twice.zip", raw_zip(["same", "same"]), "cannot create")
        halt(work, "dotdot.tar", raw_tar([("../escape", tarfile.REGTYPE, "")]), "leaves its folder")
        halt(work, "hardlink.tar", raw_tar([("h", tarfile.LNKTYPE, "x")]), "symbolic link")
        halt(work, "fifo.tar", raw_tar([("p", tarfile.FIFOTYPE, "")]), "symbolic link")
        # a link and then a file "through" it: the link is a plain file, so this stops
        halt(work, "through.tar", raw_tar([("d", tarfile.SYMTYPE, "/tmp"), ("d/x", tarfile.REGTYPE, "")]), "cannot create")
        good_zip = raw_zip(["f"])
        spot = good_zip.index(b"PK\x01\x02") + 16
        halt(work, "crc.zip", good_zip[:spot] + b"\0\0\0\0" + good_zip[spot + 4:], "checksum mismatch")
        halt(work, "cut.zip", good_zip[: len(good_zip) // 2], "not a zip")
        far = good_zip.index(b"PK\x05\x06") + 16
        halt(work, "offset.zip", good_zip[:far] + b"\xfe\xff\xff\xff" + good_zip[far + 4:], "damaged")
        local = good_zip.index(b"PK\x01\x02") + 42
        halt(work, "local.zip", good_zip[:local] + b"\xf0\xff\xff\x7f" + good_zip[local + 4:], "damaged")
        g = gzip.compress(whole)
        halt(work, "cut.tar.gz", g[: len(g) // 2], "ends too early")
        halt(work, "crc.tar.gz", g[:-8] + b"\0\0\0\0" + g[-4:], "gzip checksum")
        halt(work, "junk.tar.gz", g + b"junk", "after the gzip")
        halt(work, "name.tar.gz", b"\x1f\x8b\x08\x08" + bytes(6) + b"n" * 40, "ends too early")
        halt(work, "block.tar.gz", b"\x1f\x8b\x08\x00" + bytes(6) + b"\x07" + bytes(20), "block type")
        halt(work, "cut.tar", whole[:700], "ends too early")
        halt(work, "header.tar", whole[:100] + b"Z" + whole[101:], "header is damaged")
        halt(work, "other", b"not an archive at all, just some words", "not a .zip")
        for i in range(60):
            # random damage must end in a clean stop or a clean success, never a crash
            data = bytearray(good_zip if i % 2 else gzip.compress(whole[:4096]))
            for _ in range(1 + i % 4):
                data[r.randrange(len(data))] = r.getrandbits(8)
            path = j("fz%d" % i)
            with open(path, "wb") as f:
                f.write(data)
            got = run("extract", path, j("fzout%d" % i))
            if got.returncode not in (0, 1):
                fail("damaged input %d: rc=%d %r" % (i, got.returncode, got.stderr[:100]))
        # an Android library: only the 64-bit ARM folder under jni/ is written
        def library(name, names):
            with open(j(name), "wb") as f:
                with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
                    for n in names:
                        z.writestr(n, n * 50)
            return j(name)

        aar = library("fat.aar", ["classes.jar", "jni/arm64-v8a/a.so", "jni/armeabi-v7a/a.so",
                                  "jni/x86/a.so", "jni/x86_64/a.so", "assets/x86/kept.txt"])
        got = run("extract-arm64", aar, j("fat"))
        files = sorted(k for k, v in tree(j("fat")).items() if v is not None)
        if got.returncode != 0 or files != ["assets/x86/kept.txt", "classes.jar", "jni/arm64-v8a/a.so"]:
            fail("extract-arm64: rc=%d %r %r" % (got.returncode, got.stderr[:200], files))
        got = run("extract-arm64", library("old.aar", ["jni/armeabi-v7a/a.so"]), j("old"))
        if got.returncode != 1 or "no arm64 native code" not in got.stderr:
            fail("a 32-bit only library: rc=%d %r" % (got.returncode, got.stderr[:200]))
        got = run("extract-arm64", library("plain.aar", ["classes.jar"]), j("plain"))
        if got.returncode != 0:
            fail("a library with no native code: %r" % got.stderr[:200])
        with open(j("notzip.aar"), "wb") as f:
            f.write(g)
        got = run("extract-arm64", j("notzip.aar"), j("notzip"))
        if got.returncode != 1 or "not an Android library" not in got.stderr:
            fail("a tar.gz as a library: rc=%d %r" % (got.returncode, got.stderr[:200]))
        os.mkdir(j("there"))
        got = run("extract", j("s.zip"), j("there"))
        if got.returncode != 1 or "must be new" not in got.stderr:
            fail("an existing folder was accepted")
    if bad:
        print("UNPACK FAIL bad=%d" % bad)
        sys.exit(1)
    print("UNPACK OK bad=0 (%d halt cases, 60 damaged inputs)" % halts)


main()
