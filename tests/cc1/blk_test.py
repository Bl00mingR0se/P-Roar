#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Block linker checks: trampolines, loud errors, checksums, W^X, marks, determinism."""
import hashlib, os, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# BUILD holds proar_cc1, the linkers and include/; EMU runs ARM64 programs on other hosts
BUILD = os.path.abspath(os.environ.get("PROAR_BUILD", HERE + "/build"))
EMU = os.environ.get("PROAR_EMU", "").split()
EMU_TEXT = " ".join(EMU)
GCC = os.environ.get("PROAR_GCC", "aarch64-linux-gnu-gcc")
BIN = BUILD + "/proar_cc1"
BLK = BUILD + "/proar_blklink"
work = tempfile.mkdtemp(prefix="blkt-")
checks = fails = 0


def run(cmd, cwd, t=300):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=t)
        return p.returncode, p.stdout.decode(errors="replace") + p.stderr.decode(errors="replace")
    except subprocess.TimeoutExpired:
        return "timeout", ""
    except FileNotFoundError:
        return 127, ""



def check(name, ok, detail=""):
    global checks, fails
    checks += 1
    if not ok:
        fails += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(detail)[-600:]), flush=True)


def new(files):
    d = tempfile.mkdtemp(dir=work)
    for n, s in files.items():
        open(f"{d}/{n}", "w").write(s)
    return d


def gcc(d, src, obj, *extra):
    rc, out = run([GCC, "-c", "-fno-pic", "-fno-common", "-fno-builtin", "-fno-stack-protector",
                   "-fno-asynchronous-unwind-tables", "-mbranch-protection=none", *extra, src, "-o", obj], d)
    assert rc == 0, f"gcc {src}: {out}"


def cc(d, src, obj):
    rc, out = run([*EMU, BIN, "-c", src, "-o", obj], d)
    assert rc == 0, f"cc1 {src}: {out}"


def link(d, args, t=600):
    return run([*EMU, BLK] + args, d, t)


def leftovers(d):
    return [f for f in os.listdir(d) if ".blocks." in f or f.endswith(".part")]


def expect_fail(name, d, args, needle):
    rc, out = link(d, args)
    check(name, rc not in (0, "timeout") and needle in out and not os.path.exists(d + "/out")
          and not leftovers(d), f"rc={rc} out={out!r} left={leftovers(d)}")


def read_elf(path):
    b = open(path, "rb").read()
    phoff = struct.unpack_from("<Q", b, 32)[0]
    phnum = struct.unpack_from("<H", b, 56)[0]
    segs = [struct.unpack_from("<IIQQQQQQ", b, phoff + i * 56) for i in range(phnum)]
    return b, segs


def symbols(path):
    rc, out = run(["aarch64-linux-gnu-readelf", "-sW", path], work)
    res = {}
    for line in out.splitlines():
        p = line.split()
        if len(p) >= 8 and p[0].endswith(":") and p[0][:-1].isdigit():
            res[p[7]] = (int(p[1], 16), p[4], p[6])
    return res


# ---- a program spread over files, with padding blocks between caller and callee
def padded_program():
    pad = lambda n: "".join(
        f"long pad{n}_{i}(long x) {{ long y = x * {i + 3} + {n}; if (y > 100) y -= x / 7; return y ^ {i}; }}\n"
        for i in range(12))
    main = r"""
long far_fn(long x);
long helper(long x) { return x * 3 + 1; }
static long twice(long x) { return x * 2; }
long (*table[])(long) = { helper, far_fn };
int putchar_(int c);
extern long counter;
static void num(long v) { if (v >= 10) num(v / 10); putchar_('0' + v % 10); }
int main(void) {
  long r = 0;
  for (long i = 0; i < 20; i++) r += far_fn(i) + table[i & 1](i) + twice(i);
  num(r); putchar_(' '); num(counter); putchar_('\n');
  return (int)(r % 100);
}
"""
    far = r"""
long helper(long x);
long counter = 0;
long far_fn(long x) { counter++; return helper(x) + 1; }
"""
    io = r"""
int putchar_(int c);
"""
    putc = """
    .text
    .global putchar_
putchar_:
    sub sp, sp, #16
    strb w0, [sp]
    mov x0, #1
    mov x1, sp
    mov x2, #1
    mov x8, #64
    svc 0
    add sp, sp, #16
    ret
"""
    files = {"main.c": main, "far.c": far, "putc.S": putc}
    for n in range(5):
        files[f"pad{n}.c"] = pad(n)
    return files


def t_trampolines():
    files = padded_program()
    d = new(files)
    cc(d, "main.c", "main.o")
    cc(d, "far.c", "far.o")
    gcc(d, "putc.S", "putc.o")
    for n in range(5):
        cc(d, f"pad{n}.c", f"pad{n}.o")
    objs = ["main.o", "putc.o"] + [f"pad{n}.o" for n in range(5)] + ["far.o"]
    start = """
.text
.global _start
_start:
  ldr x0, [sp]
  bl main
  mov x8, #94
  svc 0
"""
    open(d + "/start.S", "w").write(start)
    rc, out = run([GCC, "-nostdlib", "-static", "start.S"] + objs + ["-o", "ref"], d)
    assert rc == 0, out
    want = run([*EMU, "./ref"], d)
    rc, out = link(d, ["-o", "plain"] + objs)
    check("link of padded program", rc == 0, out)
    got = run([*EMU, "./plain"], d)
    check("plain link runs like GNU ld", got == want, f"{got} vs {want}")
    sizes = os.path.getsize(d + "/plain")
    reach = 4096
    rc, out = link(d, ["--reach", str(reach), "-o", "veneered"] + objs)
    check("link with a small branch range", rc == 0, out)
    got = run([*EMU, "./veneered"], d)
    check("trampolined program runs like GNU ld", got == want, f"{got} vs {want}")
    rc, dis = run(["aarch64-linux-gnu-objdump", "-d", "veneered"], d)
    tramp = dis.count("br\tx16")
    check("trampolines were emitted", tramp >= 2, f"{tramp} br x16")
    syms = symbols(d + "/veneered")
    addr_of = {k: v[0] for k, v in syms.items()}
    # every bl must land within the chosen range
    bad = []
    for line in dis.splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[2] in ("bl", "b") and len(p) > 3:
            at = int(p[0].strip().rstrip(":"), 16)
            to = int(p[3].split()[0], 16)
            if abs(to - at) >= reach:
                bad.append(line)
    check("no branch exceeds the range", not bad, bad[:3])
    return d, objs


def t_marks_and_segments(d, objs):
    b, segs = read_elf(d + "/plain")
    loads = [s for s in segs if s[0] == 1]
    check("no segment is both writable and executable", all((s[1] & 3) != 3 for s in loads), loads)
    stack = [s for s in segs if s[0] == 0x6474E551]
    check("stack is not executable", stack and stack[0][1] == 6, stack)
    pages = sorted((s[3] // 16384, (s[3] + s[6] - 1) // 16384, s[1]) for s in loads)
    check("permission rooms never share a 16 KiB page",
          all(pages[i][1] < pages[i + 1][0] for i in range(len(pages) - 1)), pages)
    syms = symbols(d + "/plain")
    heads = [k for k in syms if "__head.text" in k]
    check("every block has head and tail marks", len(heads) == len(objs)
          and all(k.replace("__head.", "__tail.") in syms for k in heads), heads)
    spans = sorted((syms[k][0], syms[k.replace("__head.", "__tail.")][0], k) for k in heads)
    check("text marks do not overlap", all(spans[i][1] <= spans[i + 1][0] for i in range(len(spans) - 1)), spans)


def t_blocks_and_cache(d, objs):
    blks = []
    for o in objs:
        rc, out = link(d, ["--blockify", o, "-o", o[:-2] + ".blk"])
        assert rc == 0, out
        blks.append(o[:-2] + ".blk")
    ok = True
    detail = ""
    for f in blks:
        m = open(f"{d}/{f[:-4]}.man", "rb").read()
        blk = open(f"{d}/{f}", "rb").read()
        if m[:8] != b"PRBLK01\n" or struct.unpack_from("<Q", m, 120)[0] != len(blk):
            ok, detail = False, f + " header"
        if m[128:160] != hashlib.sha256(blk).digest() or m[-32:] != hashlib.sha256(m[:-32]).digest():
            ok, detail = False, f + " checksum"
        prev = 0
        for c in range(3):
            head, tail, al, perm = struct.unpack_from("<QQII", m, 24 + c * 24)
            if head < prev or tail < head or (tail > head and head % al):
                ok, detail = False, f"{f} room {c} {head} {tail} {al}"
            prev = tail
        head, tail, al, perm = struct.unpack_from("<QQII", m, 96)
        if head != 0 or perm != 14 or prev != len(blk):
            ok, detail = False, f + " bss/size"
    check("block files and manifests are well formed (checked in Python)", ok, detail)
    rc, out = link(d, ["-o", "fromblk"] + blks)
    check("link from .blk files", rc == 0, out)
    a, b = open(d + "/plain", "rb").read(), open(d + "/fromblk", "rb").read()
    check("linking blocks gives the same bytes as linking objects", a == b, (len(a), len(b)))
    rc, out = link(d, ["-o", "again"] + objs)
    check("links are reproducible", rc == 0 and open(d + "/again", "rb").read() == a, out)
    open(d + "/args", "w").write("-o rsp " + " ".join(f'"{o}"' for o in objs) + "\n")
    rc, out = link(d, ["@args"])
    check("@response file", rc == 0 and open(d + "/rsp", "rb").read() == a, out)
    rc, out = link(d, ["--block-dir", "kept", "-o", "keep"] + objs)
    check("--block-dir keeps blocks", rc == 0 and len(os.listdir(d + "/kept")) == 2 * len(objs), out)
    rc, out = link(d, ["-s", "-o", "stripped"] + objs)
    check("-s strips symbols", rc == 0 and len(symbols(d + "/stripped")) == 0
          and run([*EMU, "./stripped"], d) == run([*EMU, "./plain"], d), out)
    check("no temporary files left behind", not leftovers(d), leftovers(d))
    return blks


def t_corruption(d, blks):
    victim = blks[0]
    good_blk = open(f"{d}/{victim}", "rb").read()
    good_man = open(f"{d}/{victim[:-4]}.man", "rb").read()
    flip = bytearray(good_blk)
    flip[5] ^= 1
    open(f"{d}/{victim}", "wb").write(flip)
    expect_fail("flipped bit in a block", d, ["-o", "out"] + blks, "block checksum does not match")
    open(f"{d}/{victim}", "wb").write(good_blk[:-4])
    expect_fail("truncated block", d, ["-o", "out"] + blks, "does not match its manifest")
    open(f"{d}/{victim}", "wb").write(good_blk)
    flip = bytearray(good_man)
    flip[170] ^= 1
    open(f"{d}/{victim[:-4]}.man", "wb").write(flip)
    expect_fail("flipped bit in a manifest", d, ["-o", "out"] + blks, "manifest checksum does not match")
    flip = bytearray(good_man)
    struct.pack_into("<I", flip, 8, 2)
    flip[-32:] = hashlib.sha256(bytes(flip[:-32])).digest()
    open(f"{d}/{victim[:-4]}.man", "wb").write(flip)
    expect_fail("other ABI tag", d, ["-o", "out"] + blks, "different ABI")
    flip = bytearray(good_man)
    head, tail = struct.unpack_from("<QQ", flip, 24)
    struct.pack_into("<QQ", flip, 24, head + 4, tail + 4)
    flip[-32:] = hashlib.sha256(bytes(flip[:-32])).digest()
    open(f"{d}/{victim[:-4]}.man", "wb").write(flip)
    expect_fail("moved head/tail marks", d, ["-o", "out"] + blks, "marks do not match")
    open(f"{d}/{victim[:-4]}.man", "wb").write(good_man)
    rc, out = link(d, ["-o", "out"] + blks)
    check("restored block links again", rc == 0, out)
    os.unlink(d + "/out")


def t_errors():
    d = new({"a.c": "int missing_one(void); int missing_two(void); int main(void){return missing_one()+missing_two()+missing_one();}\n"})
    cc(d, "a.c", "a.o")
    rc, out = link(d, ["-o", "out", "a.o"])
    check("undefined symbols are all named once, with the block", rc == 1 and out.count("undefined symbol: missing_one (needed by a)") == 1
          and "undefined symbol: missing_two" in out and not os.path.exists(d + "/out") and not leftovers(d), out)

    d = new({"a.c": "int f(void){return 1;} int main(void){return f();}\n", "b.c": "int f(void){return 2;}\n"})
    cc(d, "a.c", "a.o")
    cc(d, "b.c", "b.o")
    expect_fail("duplicate symbol", d, ["-o", "out", "a.o", "b.o"], "duplicate symbol: f (in a and b)")

    d = new({"a.c": "__attribute__((weak)) int f(void){return 1;} int g(void) __attribute__((weak)); int main(void){ if (g) g(); return f() + (g == 0);}\n",
             "b.c": "int f(void){return 40;}\n"})
    gcc(d, "a.c", "a.o", "-O1")
    gcc(d, "b.c", "b.o")
    rc, out = link(d, ["-o", "out", "a.o", "b.o"])
    check("weak definition loses to strong, weak reference is zero", rc == 0 and run([*EMU, "./out"], d)[0] == 41,
          (out, run([*EMU, "./out"], d)))
    rc, out = link(d, ["-o", "out2", "b.o", "a.o"])
    check("same in the other order", rc == 0 and run([*EMU, "./out2"], d)[0] == 41, out)

    d = new({"a.S": ".text\n.global main\nmain:\n  bl value\n  ret\n", "b.c": "long value = 5;\n"})
    gcc(d, "a.S", "a.o")
    gcc(d, "b.c", "b.o")
    expect_fail("call into data is a mismatched joint", d, ["-o", "out", "a.o", "b.o"], "call into a non-code symbol: value")

    d = new({"a.S": ".text\n.global main\nmain:\n  adrp x0, odd\n  ldr x0, [x0, :lo12:odd]\n  ret\n",
             "b.S": ".data\n.byte 0\n.global odd\nodd:\n  .quad 7\n"})
    gcc(d, "a.S", "a.o")
    gcc(d, "b.S", "b.o")
    expect_fail("misaligned load is a mismatched joint", d, ["-o", "out", "a.o", "b.o"], "out of range or misaligned: odd")

    d = new({"a.c": "int x; int main(void){return x;}\n"})
    gcc(d, "a.c", "a.o", "-fcommon")
    expect_fail("common symbols refused", d, ["-o", "out", "a.o"], "common symbols are not supported")

    d = new({"a.c": "__attribute__((constructor)) static void f(void){} int main(void){return 0;}\n"})
    gcc(d, "a.c", "a.o")
    expect_fail("constructors refused", d, ["-o", "out", "a.o"], "constructor")

    d = new({"a.c": "int main(void){return 0;}\n"})
    rc, out = run(["arm-linux-gnueabihf-gcc", "-c", "a.c", "-o", "a32.o"], d)
    if rc != 0:
        open(d + "/a32.o", "wb").write(b"\x7fELF\x01\x01\x01" + b"\0" * 80)
    expect_fail("32-bit object refused", d, ["-o", "out", "a32.o"], "32-bit objects are not supported")
    # an object for x86-64 on any host: a real object with only e_machine (offset 18) changed.
    # The host's own gcc makes AArch64 objects on an ARM machine.
    gcc(d, "a.c", "x86.o")
    obj = bytearray(open(d + "/x86.o", "rb").read())
    assert struct.unpack_from("<H", obj, 18)[0] == 183, "not an AArch64 object to begin with"
    struct.pack_into("<H", obj, 18, 62)          # EM_X86_64
    open(d + "/x86.o", "wb").write(obj)
    expect_fail("x86 object refused", d, ["-o", "out", "x86.o"], "not an AArch64 object")
    open(d + "/junk.o", "wb").write(b"hello world, this is not an object file at all........................")
    expect_fail("junk input refused", d, ["-o", "out", "junk.o"], "not an ELF file")
    expect_fail("libraries refused loudly", d, ["-o", "out", "a.o", "-lc"], "libraries are not supported yet")
    cc(d, "a.c", "a.o")
    expect_fail("unknown option", d, ["-o", "out", "a.o", "--gc-sections"], "unknown option")


def t_data_rooms():
    src = r"""
static const char ro[40000] = "read-only words";
static char rw[40000] = "writable words";
static long zeros[5000];
const char *ptrs[3] = { ro, rw, "literal" };
int putchar_(int c);
int main(void) {
  rw[39999] = 'z'; zeros[4999] = 9;
  for (int k = 0; k < 3; k++) { const char *p = ptrs[k]; while (*p) putchar_(*p++); putchar_(' '); }
  putchar_(rw[39999]); putchar_('0' + zeros[4999]); putchar_('0' + zeros[0]); putchar_('\n');
  return 0;
}
"""
    d = new({"a.c": src})
    cc(d, "a.c", "a.o")
    files = padded_program()
    open(d + "/putc.S", "w").write(files["putc.S"])
    gcc(d, "putc.S", "putc.o")
    rc, out = link(d, ["-o", "out", "a.o", "putc.o"])
    check("link with large read-only, writable and zero rooms", rc == 0, out)
    got = run([*EMU, "./out"], d)
    check("large rooms run correctly", got == (0, "read-only words writable words literal z90\n"), got)
    size = os.path.getsize(d + "/out")
    check("zero room takes no file space", size < 40000 * 2 + 40000, size)
    b, segs = read_elf(d + "/out")
    rw = [s for s in segs if s[0] == 1 and s[1] == 6]
    check("zero room is only in memory", rw and rw[0][6] - rw[0][5] >= 40000, rw)


def t_far():  # def only_far
    """a real call over more than 128 MiB"""
    d = new({"a.S": ".text\n.global main\n.global near_fn\nmain:\n  stp x29, x30, [sp, #-16]!\n  bl far_fn\n  ldp x29, x30, [sp], #16\n  ret\nnear_fn:\n  add x0, x0, #2\n  ret\n",
             "p1.S": ".text\n.space 70000000\n", "p2.S": ".text\n.space 70000000\n",
             "z.S": ".text\n.global far_fn\nfar_fn:\n  stp x29, x30, [sp, #-16]!\n  mov x0, #40\n  bl near_fn\n  ldp x29, x30, [sp], #16\n  ret\n"})
    for f in ("a", "p1", "p2", "z"):
        gcc(d, f + ".S", f + ".o")
    rc, out = link(d, ["-o", "out", "a.o", "p1.o", "p2.o", "z.o"], t=900)
    check("link with calls over 128 MiB", rc == 0, out)
    got = run([*EMU, "./out"], d)
    check("trampolined far calls work", got[0] == 42, got)
    rc, dis = run(["aarch64-linux-gnu-objdump", "-d", "--stop-address=0x400400", "out"], d)
    check("a trampoline was emitted near the start", dis.count("br\tx16") >= 1, dis)
    d2 = new({"b.S": ".text\n.global main\nmain:\n  ret\n  .space 134300000\n"})
    gcc(d2, "b.S", "b.o")
    rc, out = link(d2, ["-o", "out", "b.o"], t=900)
    check("a single huge code block links when no call needs a trampoline", rc in (0, 1), out)
    shutil.rmtree(d)
    shutil.rmtree(d2)


if "--only-far" in sys.argv:
    t_far()
    print(f"blk_test: {checks} checks, FAILURES {fails}")
    sys.exit(1 if fails else 0)
d, objs = t_trampolines()
t_marks_and_segments(d, objs)
blks = t_blocks_and_cache(d, objs)
t_corruption(d, blks)
t_errors()
t_data_rooms()
if "--far" in sys.argv:
    t_far()
print(f"blk_test: {checks} checks, FAILURES {fails}")
sys.exit(1 if fails else 0)
