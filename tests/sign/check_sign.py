#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Tests proar_sign. usage: check_sign.py PROAR_SIGN PROAR_ZIP
Every signed APK is checked by an independent v2 reader here (digests, the
signature with openssl, certificate and public key) and, when apksigner is
installed, must equal apksigner's own v2-only output byte for byte. Covers
several chunk sizes, re-signing, signing in place, a passphrase typed at the
prompt, and the halt cases. env PROAR_EMU runs ARM64 binaries.
"""
import hashlib, os, pty, random, shutil, struct, subprocess, sys, tempfile

EMU = os.environ.get("PROAR_EMU", "").split()
SIGN, ZIP = (os.path.abspath(a) for a in sys.argv[1:3])
MB = 1 << 20
bad = 0


def fail(msg):
    global bad
    bad += 1
    print("FAIL", msg)


def sh(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


def sign(cwd, src, out, key="key.pem", cert="cert.pem", env=None):
    return sh(EMU + [SIGN, "sign", src, out, key, cert], cwd=cwd, timeout=900, env=env)


def lp(b, o):
    n = struct.unpack_from("<I", b, o)[0]
    return b[o + 4:o + 4 + n], o + 4 + n


def seq(b):
    o, out = 0, []
    while o < len(b):
        x, o = lp(b, o)
        out.append(x)
    return out


def v2_check(path, tmp):
    b = open(path, "rb").read()
    e = b.rfind(b"PK\x05\x06")
    cdlen, cd = struct.unpack_from("<II", b, e + 12)
    assert b[cd - 16:cd] == b"APK Sig Block 42", "no signing block"
    size = struct.unpack_from("<Q", b, cd - 24)[0]
    start = cd - size - 8
    assert struct.unpack_from("<Q", b, start)[0] == size and start % 4096 == 0 and (size + 8) % 4096 == 0, "block frame"
    o, v2 = start + 8, None
    while o < cd - 24:
        n, pid = struct.unpack_from("<QI", b, o)
        if pid == 0x7109871A:
            v2 = b[o + 12:o + 8 + n]
        o += 8 + n
    signer = seq(lp(v2, 0)[0])
    assert len(signer) == 1
    sd, sigs, pub = seq(signer[0])[:3]
    digests, certs = seq(sd)[:2]
    (d,) = seq(digests)
    assert struct.unpack_from("<I", d, 0)[0] == 0x0103
    eocd = bytearray(b[e:])
    struct.pack_into("<I", eocd, 16, start)
    chunks = []
    for part in (b[:start], b[cd:cd + cdlen], bytes(eocd)):
        for i in range(0, len(part), MB):
            c = part[i:i + MB]
            chunks.append(hashlib.sha256(b"\xa5" + struct.pack("<I", len(c)) + c).digest())
    top = hashlib.sha256(b"\x5a" + struct.pack("<I", len(chunks)) + b"".join(chunks)).digest()
    assert d[8:] == top, "content digest differs"
    (sig,) = seq(sigs)
    assert struct.unpack_from("<I", sig, 0)[0] == 0x0103
    open(os.path.join(tmp, "v.sd"), "wb").write(sd)
    open(os.path.join(tmp, "v.sig"), "wb").write(sig[8:])
    open(os.path.join(tmp, "v.pub"), "wb").write(pub)
    r = sh(["openssl", "dgst", "-sha256", "-keyform", "DER", "-verify", "v.pub", "-signature", "v.sig", "v.sd"], cwd=tmp)
    assert r.returncode == 0, "signature does not verify " + r.stdout + r.stderr
    der = subprocess.run(["openssl", "x509", "-in", "cert.pem", "-outform", "DER"], cwd=tmp, capture_output=True).stdout
    assert seq(certs) == [der], "certificate differs"
    return len(chunks)


def apksigner_same(tmp, src, ours):
    if not shutil.which("apksigner"):
        return
    env = dict(os.environ, JAVA_TOOL_OPTIONS="", _JAVA_OPTIONS="")
    ref = os.path.join(tmp, "ref.apk")
    # build-tools 35 and newer realign libraries unless told to keep the alignment
    h = sh(["apksigner", "sign", "--help"], cwd=tmp, env=env)
    keep = ["--alignment-preserved", "true"] if "--alignment-preserved" in h.stdout + h.stderr else []
    r = sh(["apksigner", "sign", *keep, "--min-sdk-version", "24", "--v1-signing-enabled", "false", "--v2-signing-enabled", "true",
            "--v3-signing-enabled", "false", "--v4-signing-enabled", "false",
            "--key", "key.pk8", "--cert", "cert.der", "--out", ref, src], cwd=tmp, env=env)
    if r.returncode:
        fail("apksigner sign: " + r.stderr[-300:])
        return
    if open(ref, "rb").read() != open(os.path.join(tmp, ours), "rb").read():
        fail("%s differs from apksigner's output" % ours)
    v = sh(["apksigner", "verify", "--min-sdk-version", "24", ours], cwd=tmp, env=env)
    if v.returncode:
        fail("apksigner verify %s: %s" % (ours, v.stderr[-300:]))


with tempfile.TemporaryDirectory() as t:
    for name, key in (("key", ["rsa:2048"]), ("other", ["rsa:3072"]), ("ec", ["ec", "-pkeyopt", "ec_paramgen_curve:prime256v1"])):
        r = sh(["openssl", "req", "-x509", "-newkey"] + key + ["-sha256", "-days", "30", "-nodes", "-subj", "/CN=proar-test",
                "-keyout", name + ".pem", "-out", name + "-cert.pem"], cwd=t)
        assert r.returncode == 0, "openssl req " + name + r.stderr
    os.rename(os.path.join(t, "key-cert.pem"), os.path.join(t, "cert.pem"))
    assert sh(["openssl", "pkcs8", "-topk8", "-nocrypt", "-in", "key.pem", "-outform", "DER", "-out", "key.pk8"], cwd=t).returncode == 0
    assert sh(["openssl", "x509", "-in", "cert.pem", "-outform", "DER", "-out", "cert.der"], cwd=t).returncode == 0
    assert sh(["openssl", "pkcs8", "-topk8", "-v2", "aes-256-cbc", "-passout", "pass:test pass", "-in", "key.pem", "-out", "enc.pem"], cwd=t).returncode == 0

    rnd = random.Random(2)
    # sizes: below one chunk, several chunks, and entries ending exactly on a chunk boundary
    sizes = {"small": 3000, "multi": 3 * MB + 12345, "edge": 2 * MB - 4096 * 2}
    checked = 0
    for name, size in sizes.items():
        open(os.path.join(t, "data.bin"), "wb").write(bytes(rnd.getrandbits(8) for _ in range(min(size, 65536))) * (size // 65536) + b"x" * (size % 65536))
        open(os.path.join(t, "m.txt"), "wb").write(b"manifest stand-in\n")
        r = sh(EMU + [ZIP, "pack", name + ".apk", "AndroidManifest.xml=m.txt", "lib/arm64-v8a/libd.so=data.bin"], cwd=t)
        assert r.returncode == 0, r.stderr
        r = sign(t, name + ".apk", name + "-s.apk")
        if r.returncode:
            fail("sign %s: %s" % (name, r.stderr))
            continue
        try:
            v2_check(os.path.join(t, name + "-s.apk"), t)
            checked += 1
        except AssertionError as e:
            fail("%s: %s" % (name, e))
        apksigner_same(t, name + ".apk", name + "-s.apk")
        left = [p for p in os.listdir(t) if p.endswith((".tmp", ".signtmp"))]
        if left:
            fail("left behind %s" % left)

    again = sign(t, "multi-s.apk", "again.apk")
    if again.returncode or open(os.path.join(t, "again.apk"), "rb").read() != open(os.path.join(t, "multi-s.apk"), "rb").read():
        fail("re-signing changed the APK " + again.stderr)
    shutil.copy(os.path.join(t, "small.apk"), os.path.join(t, "place.apk"))
    r = sign(t, "place.apk", "place.apk")
    if r.returncode or open(os.path.join(t, "place.apk"), "rb").read() != open(os.path.join(t, "small-s.apk"), "rb").read():
        fail("signing in place " + r.stderr)

    # an encrypted key: openssl asks on the terminal and we type the passphrase there
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(t)
        os.execvp((EMU + [SIGN])[0], EMU + [SIGN, "sign", "small.apk", "enc.apk", "enc.pem", "cert.pem"])
    seen, sent = b"", False
    while True:
        try:
            chunk = os.read(fd, 4096)
        except OSError:
            break
        if not chunk:
            break
        seen += chunk
        if not sent and b"pass phrase" in seen:
            os.write(fd, b"test pass\n")
            sent = True
    status = os.waitpid(pid, 0)[1]
    if status or not sent or b"test pass" in seen or open(os.path.join(t, "enc.apk"), "rb").read() != open(os.path.join(t, "small-s.apk"), "rb").read():
        fail("passphrase prompt status %d sent %s %r" % (status, sent, seen[-300:]))

    open(os.path.join(t, "junk"), "wb").write(b"not a zip at all, just text" * 10)
    os.mkdir(os.path.join(t, "stale.apk.signtmp"))
    halts = [
        ("wrong key", "small.apk", "h.apk", "other.pem", "cert.pem", None, "does not match"),
        ("ec key", "small.apk", "h.apk", "ec.pem", "ec-cert.pem", None, "only RSA"),
        ("not a zip", "junk", "h.apk", "key.pem", "cert.pem", None, "not a ZIP"),
        ("missing input", "nope.apk", "h.apk", "key.pem", "cert.pem", None, "cannot open"),
        ("bad cert", "small.apk", "h.apk", "key.pem", "junk", None, "cannot read the certificate"),
        ("no openssl", "small.apk", "h.apk", "key.pem", "cert.pem", dict(os.environ, PATH="/nonexistent"), "not installed"),
        ("stale work folder", "small.apk", "stale.apk", "key.pem", "cert.pem", None, "cannot make the work folder"),
    ]
    emu = [shutil.which(EMU[0]) or EMU[0]] + EMU[1:] if EMU else []
    for label, src, out, key, cert, env, msg in halts:
        r = sh(emu + [SIGN, "sign", src, out, key, cert], cwd=t, env=env, timeout=900)
        left = [p for p in (out, out + ".tmp") if os.path.exists(os.path.join(t, p))]
        if label != "stale work folder" and os.path.exists(os.path.join(t, out + ".signtmp")):
            left.append(out + ".signtmp")
        if r.returncode != 1 or msg not in r.stderr or left:
            fail("halt %s rc %d left %s %r" % (label, r.returncode, left, r.stderr[-300:]))
print("SIGN %s bad=%d (%d v2 checks, %d halt cases%s)" % ("OK" if bad == 0 else "FAIL", bad, checked, len(halts),
      ", identical to apksigner" if shutil.which("apksigner") and bad == 0 else ""))
sys.exit(1 if bad else 0)
