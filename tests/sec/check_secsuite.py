#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Test of tools/proar_secsuite.inq.

usage: check_secsuite.py PROAR_SECSUITE     (PROAR_EMU for qemu)

The answers come from other programs: hashlib and coreutils for the hashes,
openssl for keys and signatures, and avbtool for boot images when AVBTOOL names
avbtool.py. Without AVBTOOL the images are built here from the format, and the
run says that avbtool was not checked.
"""
import hashlib, os, random, shutil, struct, subprocess, sys, tempfile

EMU = os.environ.get("PROAR_EMU", "").split()
TOOL = os.path.abspath(sys.argv[1])
AVBTOOL = os.environ.get("AVBTOOL", "")
W = tempfile.mkdtemp()
R = random.Random(1)
bad = 0
count = 0


def run(*args):
    return subprocess.run(EMU + [TOOL, *args], cwd=W, capture_output=True, text=True, timeout=300)


def sh(*cmd, data=None):
    return subprocess.run(cmd, cwd=W, input=data, capture_output=True, check=True).stdout


def put(name, data):
    with open(os.path.join(W, name), "wb") as f:
        f.write(data)
    return name


def get(name):
    with open(os.path.join(W, name), "rb") as f:
        return f.read()


def expect(what, code, *args, out=None, say=""):
    """The exit status must be code. A run that did not succeed must never say OK."""
    global bad, count
    count += 1
    r = run(*args)
    ok = r.returncode == code
    if out is not None:
        ok = ok and r.stdout == out
    if say:
        ok = ok and say in r.stdout + r.stderr
    if code == 2:
        ok = ok and "OK" not in r.stdout and ("halt!" in r.stderr or "usage:" in r.stderr)
    if not ok:
        bad += 1
        print(f"FAIL {what}: exit {r.returncode}, wanted {code}\n     {(r.stdout + r.stderr)[-600:]!r}")
    return r


def flip(data, at, bit=0):
    d = bytearray(data)
    d[at] ^= 1 << bit
    return bytes(d)


# ---- hashes ----------------------------------------------------------------
sizes = [0, 1, 3, 55, 56, 57, 63, 64, 65, 111, 112, 113, 119, 120, 127, 128, 129, 191, 192, 255, 256,
         4096, 65535, 65536, 65537, 131073, 1048579] + [R.randrange(1, 5000) for _ in range(20)]
names = [put(f"h{n}", R.randbytes(s)) for n, s in enumerate(sizes)]
for alg in ("sha256", "sha512"):
    want = "".join(f"{hashlib.new(alg, get(n)).hexdigest()}  {n}\n" for n in names)
    expect(f"{alg} of {len(names)} files", 0, alg, *names, out=want)
# a pipe arrives in pieces
os.mkfifo(os.path.join(W, "pipe"))
blob = R.randbytes(300000)
put("blob", blob)
feeder = subprocess.Popen(["sh", "-c", "cat blob > pipe"], cwd=W)
expect("sha256 of a pipe", 0, "sha256", "pipe", out=f"{hashlib.sha256(blob).hexdigest()}  pipe\n")
feeder.wait()
os.mkdir(os.path.join(W, "folder"))
expect("hash of a missing file", 2, "sha256", "nothing")
expect("hash of a folder", 2, "sha256", "folder")

good = hashlib.sha256(blob).hexdigest()
good5 = hashlib.sha512(blob).hexdigest()
expect("verify sha256", 0, "verify", "blob", good, out="OK: blob\n")
expect("verify sha512 upper case", 0, "verify", "blob", good5.upper(), out="OK: blob\n")
expect("verify wrong hash", 1, "verify", "blob", flip(good.encode(), 63, 1).decode(), say="FAILED")
for k, text in enumerate([good[:-1], good + "0", good[:-1] + "g", good + " ", "", good5[:96], good + good + "0"]):
    expect(f"verify malformed hash {k}", 2, "verify", "blob", text)
expect("verify with no hash", 2, "verify", "blob")
expect("unknown command", 2, "sign", "blob", "x")

# ---- sums files, written by coreutils --------------------------------------
some = names[:12] + ["blob"]
sums = sh("sha256sum", *some) + sh("sha512sum", "-b", *some[:4])
put("SUMS", sums)
listed = some + some[:4]
expect("check coreutils lists", 0, "check", "SUMS", out="".join(f"OK: {n}\n" for n in listed))
put("crlf", sums.replace(b"\n", b"\r\n") + b"\r\n\r\n")
expect("check with CRLF and blank lines", 0, "check", "crlf")
put("changed", flip(blob, 1000))
put("one", sh("sha256sum", "changed", "h1"))
put("changed", blob)
expect("check a changed file", 1, "check", "one", say="FAILED: changed: the hash does not match")
put("gone", sh("sha256sum", "h1") + good.encode() + b"  no_such_file\n")
expect("check a missing file", 1, "check", "gone", say="FAILED: no_such_file")
line = good.encode() + b"  "
for k, tail in enumerate([b"/etc/hostname", b"../x", b"a/../../x", b"a/..", b"..", b"", b"a\x1bb", b"a\tb"]):
    put("evil", sh("sha256sum", "h1") + line + tail + b"\n")
    expect(f"check refuses name {k}", 2, "check", "evil")
shutil.copy(os.path.join(W, "h1"), os.path.join(W, "..h1"))
put("dots", sh("sha256sum", "..h1", "./h1"))
expect("check a name that only starts with dots", 0, "check", "dots")
for k, text in enumerate([b"", b"\n\n", b"junk\n", good.encode() + b" blob\n", good.encode() + b"  blob\x00\n",
                          good[:40].encode() + b"  blob\n", sh("sha256sum", "h1") + b"# note\n"]):
    put("odd", text)
    expect(f"check malformed list {k}", 2, "check", "odd")

# ---- RSA signatures, made by openssl ---------------------------------------
def make_key(name, bits, exponent=65537):
    sh("openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", f"rsa_keygen_bits:{bits}",
       "-pkeyopt", f"rsa_keygen_pubexp:{exponent}", "-out", name + ".key")
    sh("openssl", "pkey", "-in", name + ".key", "-pubout", "-out", name + ".pem")
    sh("openssl", "pkey", "-in", name + ".key", "-pubout", "-outform", "DER", "-out", name + ".der")
    text = sh("openssl", "rsa", "-in", name + ".key", "-noout", "-modulus").decode()
    return int(text.strip().split("=")[1], 16)


def sign(key, alg, data):
    return sh("openssl", "dgst", "-" + alg, "-sign", key + ".key", data=data)


def raw_sign(key, block):
    put("block", block)
    return sh("openssl", "pkeyutl", "-decrypt", "-inkey", key + ".key", "-pkeyopt", "rsa_padding_mode:none",
              "-in", "block")


mod = {}
for name, bits, e in (("a", 2048, 65537), ("b", 2048, 65537), ("c", 3072, 65537), ("d", 4096, 65537),
                      ("e", 8192, 65537), ("f", 2048, 3), ("g", 2049, 65537)):
    mod[name] = make_key(name, bits, e)
put("msg", R.randbytes(10000))
msg = get("msg")
for name in mod:
    for alg in ("sha256", "sha512"):
        put("sig", sign(name, alg, msg))
        for form in ("pem", "der"):
            expect(f"rsa {name} {alg} {form}", 0, "rsa-verify", f"{name}.{form}", "sig", "msg", alg,
                   out="OK: msg: signature verified\n")
put("sig", sign("a", "sha256", msg))
sig = get("sig")
expect("rsa default hash", 0, "rsa-verify", "a.pem", "sig", "msg")
expect("rsa wrong hash choice", 1, "rsa-verify", "a.pem", "sig", "msg", "sha512")
expect("rsa wrong key", 1, "rsa-verify", "b.pem", "sig", "msg")
expect("rsa key of another size", 1, "rsa-verify", "d.pem", "sig", "msg")
put("msg2", flip(msg, 5000, 3))
expect("rsa changed file", 1, "rsa-verify", "a.pem", "sig", "msg2")
for at in (0, 1, 100, len(sig) - 1):
    put("s2", flip(sig, at, at % 8))
    expect(f"rsa changed signature byte {at}", 1, "rsa-verify", "a.pem", "s2", "msg")
for k, s in enumerate([b"", sig[:-1], sig + b"\0", b"\0" + sig, b"\0" * 256, b"\xff" * 256,
                       mod["a"].to_bytes(256, "big")]):
    put("s2", s)
    expect(f"rsa bad signature {k}", 1, "rsa-verify", "a.pem", "s2", "msg")
put("s2", (int.from_bytes(sig, "big") + mod["a"]).to_bytes(257, "big"))
expect("rsa signature plus the modulus", 1, "rsa-verify", "a.pem", "s2", "msg")

# padding that a lax reader accepts and a strict one must not
info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(msg).digest()
exact = b"\0\1" + b"\xff" * (256 - 3 - len(info)) + b"\0" + info
put("s2", raw_sign("a", exact))
expect("rsa hand-built correct block", 0, "rsa-verify", "a.pem", "s2", "msg")
no_null = bytes.fromhex("302f300b06096086480165030402010420") + hashlib.sha256(msg).digest()
forged = {
    "short padding with a tail": b"\0\1" + b"\xff" * 8 + b"\0" + info + b"\x5a" * (256 - 11 - len(info)),
    "type 2": b"\0\2" + exact[2:],
    "a zero in the padding": exact[:20] + b"\0" + exact[21:],
    "no NULL in the algorithm": b"\0\1" + b"\xff" * (256 - 3 - len(no_null)) + b"\0" + no_null,
    "bare digest": b"\0\1" + b"\xff" * (256 - 3 - 32) + b"\0" + hashlib.sha256(msg).digest(),
}
for what, block in forged.items():
    put("s2", raw_sign("a", block))
    expect(f"rsa {what}", 1, "rsa-verify", "a.pem", "s2", "msg")

# keys that are not RSA public keys
sh("openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", "ec.key")
sh("openssl", "ec", "-in", "ec.key", "-pubout", "-out", "ec.pem")
make_key("small", 1024)
der = get("a.der")
for k, key in enumerate([get("ec.pem"), get("a.key"), get("small.pem"), b"", b"junk", der[:-1], der + b"\0",
                         der[:50], flip(der, 10), get("a.pem").replace(b"END PUBLIC", b"END SECRET"),
                         get("a.pem")[:200], b"\x30\x82\xff\xff" + der[4:]]):
    put("k2", key)
    expect(f"rsa refuses key {k}", 2, "rsa-verify", "k2", "sig", "msg")

# ---- Android Verified Boot -------------------------------------------------
ALGS = {"SHA256_RSA2048": (1, "sha256", "a"), "SHA256_RSA4096": (2, "sha256", "d"),
        "SHA256_RSA8192": (3, "sha256", "e"), "SHA512_RSA2048": (4, "sha512", "a"),
        "SHA512_RSA4096": (5, "sha512", "d")}


def pad(b, to):
    return b + b"\0" * (-len(b) % to)


def avb_key(name):
    n = mod[name]
    bits = n.bit_length()
    n0 = (-pow(n, -1, 1 << 32)) % (1 << 32)
    return (struct.pack(">II", bits, n0) + n.to_bytes(bits // 8, "big")
            + pow(1 << bits, 2, n).to_bytes(bits // 8, "big"))


def hash_descriptor(part, data, alg):
    salt = R.randbytes(32)
    digest = hashlib.new(alg, salt + data).digest()
    body = (struct.pack(">Q32sIIII60x", len(data), alg.encode(), len(part), len(salt), len(digest), 0)
            + part.encode() + salt + digest)
    body = pad(body, 8)
    return struct.pack(">QQ", 2, len(body)) + body


def vbmeta(algorithm, descriptors, flags=0, rollback=7, key=None, signer=None):
    num, alg, kname = ALGS.get(algorithm, (0, "sha256", "a"))
    pk = avb_key(key or kname)
    hlen, slen_ = hashlib.new(alg).digest_size, mod[kname].bit_length() // 8
    aux = pad(descriptors + pk, 64)
    auth_size = len(pad(b"\0" * (hlen + slen_), 64))
    head = struct.pack(">4sIIQQIQQQQQQQQQQQII48s80x", b"AVB0", 1, 0, auth_size, len(aux), num,
                       0, hlen, hlen, slen_, len(descriptors), len(pk), 0, 0, 0, len(descriptors),
                       rollback, flags, 0, b"test")
    assert len(head) == 256
    digest = hashlib.new(alg, head + aux).digest()
    signature = sign(signer or kname, alg, head + aux)
    return head + pad(digest + signature, 64) + aux


def with_footer(data, meta, partition=1 << 20):
    image = pad(data, 4096)
    at = len(image)
    image += pad(meta, 4096)
    image += b"\0" * (partition - len(image) - 64)
    return image + struct.pack(">4sIIQQQ28x", b"AVBf", 1, 0, len(data), at, len(meta))


kernel = R.randbytes(200000)
for algorithm, (num, alg, kname) in ALGS.items():
    boot = with_footer(kernel, vbmeta(algorithm, hash_descriptor("boot", kernel, alg)))
    put("boot.img", boot)
    expect(f"avb {algorithm} boot image", 0, "avb-verify", "boot.img", kname + ".pem",
           out="OK: boot.img: signature verified, rollback index 7\n")

meta = vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel, "sha256"))
boot = with_footer(kernel, meta)
put("boot.img", boot)
at = len(pad(kernel, 4096))
expect("avb wrong trusted key", 1, "avb-verify", "boot.img", "b.pem", say="different key")
expect("avb key of another size", 1, "avb-verify", "boot.img", "d.pem", say="different key")
expect("avb key with exponent 3", 2, "avb-verify", "boot.img", "f.pem")
expect("avb without a key", 2, "avb-verify", "boot.img")
for k, where in enumerate([0, 1, 4096, len(kernel) - 1]):
    put("t.img", flip(boot, where, k))
    expect(f"avb changed image byte {where}", 1, "avb-verify", "t.img", "a.pem", say="does not match")
auth = struct.unpack(">Q", meta[12:20])[0]
for what, where in (("header rollback", at + 119), ("header algorithm", at + 31), ("stored hash", at + 256),
                    ("signature", at + 256 + 40), ("descriptor", at + 256 + auth + 30),
                    ("embedded key", at + 256 + auth + len(hash_descriptor("boot", kernel, "sha256")) + 40),
                    ("auth size", at + 19), ("aux size", at + 27), ("flags", at + 123),
                    ("footer offset", len(boot) - 64 + 27), ("footer image size", len(boot) - 64 + 19),
                    ("magic", at)):
    put("t.img", flip(boot, where))
    expect(f"avb changed {what}", 1, "avb-verify", "t.img", "a.pem", say="FAILED")
# every byte of the signed data, sampled
for where in R.sample(range(at, at + len(meta)), 60):
    put("t.img", flip(boot, where, R.randrange(8)))
    r = run("avb-verify", "t.img", "a.pem")
    # only the zero padding after the signature, inside its block, is unsigned
    unsigned = at + 256 + 32 + 256 <= where < at + 256 + auth
    if r.returncode != (0 if unsigned else 1):
        bad += 1
        print(f"FAIL avb change at byte {where - at} of the AVB data: exit {r.returncode}")
    count += 1
for what, image in {
    "signed by another key": with_footer(kernel, vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel, "sha256"), key="a", signer="b")),
    "key swapped with its signature": with_footer(kernel, vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel, "sha256"), key="b", signer="b")),
    "verification disabled": with_footer(kernel, vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel, "sha256"), flags=2)),
    "no descriptor": with_footer(kernel, vbmeta("SHA256_RSA2048", b"")),
    "two hashes": with_footer(kernel, vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel, "sha256") * 2)),
    "hash of part of the image": with_footer(kernel, vbmeta("SHA256_RSA2048", hash_descriptor("boot", kernel[:100], "sha256"))),
    "unsigned data": kernel,
    "tiny file": b"AVB0",
    "cut off": boot[:-1],
}.items():
    put("t.img", image)
    expect(f"avb {what}", 1, "avb-verify", "t.img", "a.pem", say="FAILED")
put("vbmeta.img", pad(vbmeta("SHA256_RSA4096", hash_descriptor("boot", kernel, "sha256")), 4096))
expect("avb vbmeta image", 0, "avb-verify", "vbmeta.img", "d.pem",
       say="not checked here (verify that image itself): boot")

if AVBTOOL:
    def avbtool(*args):
        sh(sys.executable, "-I", AVBTOOL, *args)

    for algorithm, (num, alg, kname) in ALGS.items():
        put("real.img", kernel)
        avbtool("add_hash_footer", "--image", "real.img", "--partition_name", "boot",
                "--partition_size", str(1 << 20), "--algorithm", algorithm, "--key", kname + ".key",
                "--hash_algorithm", alg, "--rollback_index", "5")
        expect(f"avbtool {algorithm} image", 0, "avb-verify", "real.img", kname + ".pem",
               out="OK: real.img: signature verified, rollback index 5\n")
        put("t.img", flip(get("real.img"), 77))
        expect(f"avbtool {algorithm} changed image", 1, "avb-verify", "t.img", kname + ".pem")
    avbtool("make_vbmeta_image", "--output", "vb.img", "--include_descriptors_from_image", "real.img",
            "--algorithm", "SHA256_RSA2048", "--key", "a.key", "--padding_size", "4096")
    expect("avbtool vbmeta image", 0, "avb-verify", "vb.img", "a.pem", say="boot")
else:
    print("note: AVBTOOL is not set: images were built here from the format, not by avbtool")

shutil.rmtree(W, ignore_errors=True)
print(f"SECSUITE {'OK' if bad == 0 else 'FAILED'} checks={count} bad={bad}")
sys.exit(1 if bad else 0)
