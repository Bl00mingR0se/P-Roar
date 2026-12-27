#!/usr/bin/env python3
"""Differential test of proar_rust2inq against rustc.

usage: check_rust.py CONVERTER INQC [--random N]
  CONVERTER  the built proar_rust2inq
  INQC       a command that compiles: INQC SRC.inq OUT
PROAR_EMU (optional) runs ARM64 binaries, e.g. "qemu-aarch64 -L sysroot".

Each program is built twice, with rustc -C overflow-checks=on and through the
converter plus Inquisition. Both must start and give the same output and exit
code. A panic is exit code 101 in both.
"""
import os
import random
import shlex
import subprocess
import sys
import tempfile

CONV = os.path.abspath(sys.argv[1])
INQC = shlex.split(sys.argv[2])
EMU = shlex.split(os.environ.get("PROAR_EMU", ""))
RANDOM = int(sys.argv[sys.argv.index("--random") + 1]) if "--random" in sys.argv else 60
WORK = tempfile.mkdtemp()
BAD = 0
ENDED = {}
LINES = []


def fail(name, why):
    global BAD
    BAD += 1
    print(f"FAIL {name}: {why}")


def run(cmd, timeout=120):
    return subprocess.run(cmd, cwd=WORK, capture_output=True, timeout=timeout)


def both(name, rust, want=None):
    """want: the exit code the program is meant to end with."""
    src = os.path.join(WORK, name + ".rs")
    with open(src, "w", encoding="utf-8") as f:
        f.write(rust)
    r = run(["rustc", "--edition", "2021", "-C", "overflow-checks=on", "-A", "warnings", "-A", "arithmetic_overflow", "-A", "unconditional_panic",
             "-o", name + ".host", src])
    if r.returncode:
        return fail(name, "the test program does not compile with rustc:\n" + r.stderr.decode()[:600])
    ref = run([os.path.join(WORK, name + ".host")])
    if ref.returncode not in (0, 7, 101):
        return fail(name, f"the rustc build did not run cleanly ({ref.returncode})")
    ENDED[ref.returncode] = ENDED.get(ref.returncode, 0) + 1
    LINES.append(ref.stdout.count(b"\n"))
    if want is not None and ref.returncode != want:
        return fail(name, f"rustc build ended with {ref.returncode}, the test expects {want}")
    r = run(EMU + [CONV, src, name + ".inq"])
    if r.returncode:
        return fail(name, "converter: " + r.stderr.decode()[:600])
    # v1.3.7 accepts an empty block without a word and builds a wrong program from it
    with open(os.path.join(WORK, name + ".inq"), encoding="utf-8") as f:
        lines = [x for x in f.read().split("\n") if x.strip()]
    for i, x in enumerate(lines):
        deeper = lines[i + 1] if i + 1 < len(lines) else ""
        if x.endswith(":") and len(deeper) - len(deeper.lstrip()) != len(x) - len(x.lstrip()) + 3:
            return fail(name, f"the converter wrote an empty block: {x.strip()!r}")
    r = run(INQC + [name + ".inq", name + ".bin"])
    if r.returncode or not os.path.exists(os.path.join(WORK, name + ".bin")):
        return fail(name, "inquisition: " + (r.stdout + r.stderr).decode()[-600:])
    got = run(EMU + [os.path.join(WORK, name + ".bin")])
    if got.returncode != ref.returncode or got.stdout != ref.stdout:
        a, b = ref.stdout.split(b"\n"), got.stdout.split(b"\n")
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        return fail(name, f"exit {ref.returncode} vs {got.returncode}; first different line {i + 1}: "
                          f"{a[i:i + 1]} vs {b[i:i + 1]} {got.stderr[:200]}")
    return True


def halts(name, rust, needle):
    src = os.path.join(WORK, name + ".rs")
    with open(src, "w", encoding="utf-8") as f:
        f.write(rust)
    out = os.path.join(WORK, name + ".inq")
    r = run(EMU + [CONV, src, name + ".inq"])
    text = r.stderr.decode(errors="replace")
    if r.returncode != 1 or needle not in text or "halt" not in text:
        fail(name, f"expected a halt with '{needle}', got {r.returncode}: {text[:300]}")
    if os.path.exists(out):
        fail(name, "wrote output although it halted")


PROGRAMS = {}
PROGRAMS["basics"] = r'''
const SEED: u64 = 14695981039346656037;
const PRIME: u64 = 1099511628211;
const LIMIT: i32 = 10 * 10;

fn hash(n: u32) -> u64 {
    let mut h = SEED;
    for i in 0..n {
        h ^= i as u64;
        h = h.wrapping_mul(PRIME);
    }
    h
}

fn gcd(mut a: u64, mut b: u64) -> u64 {
    while b != 0 {
        let t = a % b;
        a = b;
        b = t;
    }
    a
}

fn fib(n: u32) -> u64 {
    if n < 2 { return n as u64; }
    fib(n - 1) + fib(n - 2)
}

fn noisy(tag: u32, v: bool) -> bool {
    println!("noisy {}", tag);
    v
}

fn main() {
    println!("hash {}", hash(1000));
    println!("gcd {}", gcd(1234567890, 987654321));
    println!("fib {}", fib(18));
    println!("limit {LIMIT_COPY}", LIMIT_COPY = LIMIT);
}
'''
PROGRAMS["basics"] = PROGRAMS["basics"].replace(
    'println!("limit {LIMIT_COPY}", LIMIT_COPY = LIMIT);',
    '''println!("limit {}", LIMIT);
    let a = noisy(1, false) && noisy(2, true);
    let b = noisy(3, true) || noisy(4, true);
    let c = noisy(5, true) && noisy(6, false);
    println!("{a} {b} {c} {}", !a);
    let x = 7;
    let x = x * 3;
    let y: i64 = if x > 20 { let k = x as i64; k * 2 } else { 0 };
    println!("{x} {y} {{braces}} \\"quotes\\" back\\\\slash \\\\n café # not a comment");
    print!("a\\tb\\n");
    let big = 18446744073709551615u64;
    let low = -9223372036854775808i64;
    println!("{big} {low} {} {}", -128i8, 255u8);''')

PROGRAMS["loops"] = r'''
fn main() {
    let mut total: u64 = 0;
    for i in 0..100 {
        if i % 3 == 0 { continue; }
        if i > 90 { break; }
        total += i;
    }
    println!("{total}");
    for i in 250u8..=255 { print!("{} ", i); }
    println!();
    for i in 5..=4 { println!("never {}", i); }
    for i in -3i8..=-1 { print!("{i};"); }
    println!();
    let mut n = 0u32;
    loop {
        n += 1;
        let mut m = 0;
        while m < n {
            m += 1;
            if m == 3 { continue; }
            if m == 5 { break; }
            total = total.wrapping_add(m as u64);
        }
        if n == 12 { break; }
    }
    println!("{n} {total}");
    let mut end = 5;
    for i in 0..end { end += i; }
    println!("{end}");
    let mut k = 10i32;
    while k > 0 {
        { k -= 1; }
        if k == 6 { continue; } else if k == 2 { break; }
        print!("{k},");
    }
    println!();
    let mut v = 3i64;
    v += { v = 10; 1 };
    println!("{v}");
}
'''

PROGRAMS["shifts_casts"] = r'''
fn show(a: i64) {
    println!("{} {} {} {}", a as i8, a as i16, a as i32, a as i64);
    println!("{} {} {} {}", a as u8, a as u16, a as u32, a as u64);
    println!("{} {}", a as usize, a as isize);
}
fn main() {
    show(0); show(-1); show(200); show(-129); show(70000); show(-3000000000); show(9223372036854775807);
    let a: i32 = -1000;
    let b: u32 = 4000000000;
    let c: i64 = -5;
    let d: u64 = 1 << 63;
    println!("{} {} {} {}", a >> 3, b >> 3, c >> 1, d >> 63);
    println!("{} {} {} {}", a << 3, b << 3, c << 62, d << 1);
    println!("{} {} {} {}", !a, !b, !c, !d);
    println!("{} {} {}", d > 1, d < 1, d >= d);
    println!("{} {}", d / 3, d % 7);
    println!("{} {}", 18000000000000000000u64 / 9000000000000000001, 18000000000000000000u64 % 9000000000000000001);
    println!("{} {} {}", -7i32 / 2, -7i32 % 2, 7i32 % -2);
    println!("{} {}", 100u8.wrapping_add(200), 100i8.wrapping_mul(100));
    println!("{} {}", true as u8 + 1, 300 as u64 + 1);
    let big: u64 = 4294967295 * 4294967295;
    println!("{big}");
}
'''

# order of evaluation, constants in format strings, deeper recursion
PROGRAMS["order"] = r'''
const K: u8 = 3;
const J: u8 = K * 5;
fn pick(a: i32, b: i32, c: i32) -> i32 { a * 100 + b * 10 + c }
fn nothing() {}
fn down(n: u32) -> u32 { if n == 0 { 0 } else { 1 + down(n - 1) } }
fn main() {
    let mut v = 1;
    println!("{}", pick(v, { v = 2; v }, if v > 1 { v += 1; v } else { 0 }));
    println!("{}", v + { v = 40; 2 });
    println!("{J} {}", J + K);
    nothing();
    for _i in 0..3 {}
    while v > 100 {}
    if v > 0 {} else {}
    println!("{} {}", down(2000), true);
}
'''

# nothing left to run after break or continue
PROGRAMS["nothing_after"] = r'''
fn main() {
    let mut n = 0;
    while n < 3 { n += 1; continue; {} }
    loop { n += 1; if n > 5 { break; } {} }
    loop { break; {} }
    println!("{n}");
}
'''

PANICS = {
    "add_i32": "let a: i32 = 2147483600; let mut s = a; loop { s = s + 7; println!(\"{s}\"); }",
    "sub_u32": "let mut a: u32 = 3; loop { println!(\"{a}\"); a -= 1; }",
    "add_u8": "let mut a: u8 = 250; loop { a += 1; println!(\"{a}\"); }",
    "mul_u32": "let a: u32 = 4294967295; println!(\"go\"); let b = a * a; println!(\"{b}\");",
    "mul_u64": "let mut a: u64 = 3; loop { a *= 1000; println!(\"{a}\"); }",
    "add_u64": "let mut a: u64 = 18446744073709551600; loop { a += 4; println!(\"{a}\"); }",
    "mul_i64": "let mut a: i64 = -1; a = a << 63; let b: i64 = -1; println!(\"go\"); println!(\"{}\", a * b);",
    "mul_i64b": "let mut a: i64 = 3; loop { a *= -1000; println!(\"{a}\"); }",
    "sub_i64": "let mut a: i64 = -9223372036854775800; loop { a -= 3; println!(\"{a}\"); }",
    "div0": "let mut d = 3u32; loop { d -= 1; println!(\"{}\", 100 / d); }",
    "rem0": "let d = 0i64; println!(\"{}\", 5 % d);",
    "div_min": "let a: i32 = -2147483648; let b = -1; println!(\"go\"); println!(\"{}\", a / b);",
    "rem_min": "let a: i64 = -9223372036854775808; let b = -1; println!(\"go\"); println!(\"{}\", a % b);",
    "shl_over": "let mut n = 30u32; loop { println!(\"{}\", 1u32 << n); n += 1; }",
    "shr_neg": "let n: i32 = -1; println!(\"{}\", 8 >> n);",
    "neg_min": "let a: i8 = -128; println!(\"go\"); println!(\"{}\", -a);",
    "assert": "let a = 5; assert!(a == 5); assert_eq!(a, 5); println!(\"ok\"); assert_eq!(a, 6, \"bad\");",
    "panic": "println!(\"x\"); panic!(\"boom\");",
}

HALTS = [
    ("struct", "struct S; fn main() {}", "only functions and constants"),
    ("float", "fn main() { let a = 1.5; }", "floating point"),
    ("string", "fn main() { let a = \"x\"; }", "strings are only supported"),
    ("ref", "fn main() { let a = 1; let b = &a; }", "references are not supported"),
    ("vec", "fn main() { let a: Vec = 1; }", "type is not supported"),
    ("macro", "fn main() { let a = vec![1]; }", "macro is not supported"),
    ("immutable", "fn main() { let a = 1; a = 2; }", "immutable"),
    ("unknown", "fn main() { let a = b + 1; }", "unknown name"),
    ("mismatch", "fn main() { let a: u8 = 1; let b: u32 = 2; let c = a + b; }", "mismatched types"),
    ("range_lit", "fn main() { let a: u8 = 256; }", "out of range"),
    ("noret", "fn f() -> u32 { let a = 1; } fn main() {}", "mismatched types"),
    ("args7", "fn f(a: u8, b: u8, c: u8, d: u8, e: u8, g: u8, h: u8) {} fn main() {}", "more than 6"),
    ("method", "fn main() { let a = 1u32; let b = a.pow(2); }", "method is not supported"),
    ("nomain", "fn f() {}", "no fn main"),
    ("brk", "fn main() { loop { let a = if true { 1 } else { break }; } }", "inside a value"),
    ("match", "fn main() { let a = 1; match a { _ => {} } }", ""),
]

TYPES = ["i8", "i16", "i32", "i64", "u8", "u16", "u32", "u64", "isize", "usize"]


def bounds(t):
    w = {"8": 8, "16": 16, "32": 32, "64": 64, "size": 64}[t[1:]]
    return (-(1 << (w - 1)), (1 << (w - 1)) - 1, w) if t[0] == "i" else (0, (1 << w) - 1, w)


def value(rng, t):
    lo, hi, _ = bounds(t)
    pick = rng.choice([0, 1, 2, lo, hi, hi - 1, lo + 1, rng.randint(lo, hi), rng.randint(lo, hi) // 1000, rng.randint(0, 40)])
    return max(lo, min(hi, pick))


def random_program(rng):
    t = rng.choice(TYPES)
    _, _, w = bounds(t)
    names = ["a", "b", "c", "d"]
    body = [f"let mut {n}: {t} = {value(rng, t)};" for n in names]
    for step in range(24):
        x, y, z = rng.choice(names), rng.choice(names), rng.choice(names)
        kind = rng.randrange(10)
        if kind == 0:
            body.append(f"{x} = {y}.wrapping_{rng.choice(['add', 'sub', 'mul'])}({z});")
        elif kind == 1:
            body.append(f"{x} = {y} {rng.choice(['&', '|', '^'])} {z};")
        elif kind == 2:
            body.append(f"{x} = {y} {rng.choice(['<<', '>>'])} {rng.randrange(w)};")
        elif kind == 3:
            body.append(f"if {y} != 0 && {y} != !0 {{ {x} = {z} {rng.choice(['/', '%'])} {y}; }}")
        elif kind == 4:
            u = rng.choice(TYPES)
            body.append(f"{x} = (({y} as {u}).wrapping_add({value(rng, u)})) as {t};")
        elif kind == 5:
            body.append(f"if {y} {rng.choice(['<', '>', '<=', '>=', '==', '!='])} {z} {{ {x} = !{x}; }} else {{ {x} ^= {z}; }}")
        elif kind == 6:
            body.append(f"{x} = {y} / 3 + {z} / 3;")
        elif kind == 7:
            body.append(f"{x} = {y} / 2 {rng.choice(['-', '+'])} {z} / 4;")
        elif kind == 8:
            body.append(f"{x} = {y} % 11 * ({z} % 7);")
        else:
            body.append(f"{x} {rng.choice(['+=', '-=', '*='])} {value(rng, t) if step > 18 else rng.randrange(3)};")
        body.append(f'println!("{{}} {{}}", {x}, {x} > {y});')
    return "fn main() {\n    " + "\n    ".join(body) + "\n}\n"



def flow_program(rng):
    """Random control flow: nested loops and ifs, break, continue, early
    return, if values, && and || with side effects, calls."""
    t = rng.choice(TYPES)
    count = [0]

    def expr(vs, depth=0):
        k = rng.randrange(6 if depth < 2 else 2)
        if k == 0:
            return rng.choice(vs)
        if k == 1:
            return str(rng.randrange(0, 20))
        if k == 2:
            return f"{rng.choice(vs)}.wrapping_{rng.choice(['add', 'sub', 'mul'])}({expr(vs, depth + 1)})"
        if k == 3:
            return f"(if {cond(vs, depth + 1)} {{ {expr(vs, depth + 1)} }} else {{ {expr(vs, depth + 1)} }})"
        if k == 4:
            return f"helper({expr(vs, depth + 1)}, {expr(vs, depth + 1)})"
        return f"({{ let q: {t} = {expr(vs, depth + 1)}; q ^ {rng.choice(vs)} }})"

    def cond(vs, depth=0):
        k = rng.randrange(5 if depth < 2 else 1)
        if k <= 1:
            return f"{rng.choice(vs)} % 7 {rng.choice(['<', '>', '==', '!=', '<=', '>='])} {rng.randrange(5)}"
        if k == 2:
            return f"({cond(vs, depth + 1)} && noisy({rng.randrange(9)}, {cond(vs, depth + 1)}))"
        if k == 3:
            return f"({cond(vs, depth + 1)} || noisy({rng.randrange(9)}, {cond(vs, depth + 1)}))"
        return f"!({cond(vs, depth + 1)})"

    def block(vs, depth, in_loop, pad):
        out = []
        for _ in range(rng.randrange(1, 4)):
            k = rng.randrange(10)
            count[0] += 1
            n = count[0]
            if k == 0 and depth < 3:
                op = rng.choice(["..", "..="])
                lo = rng.randrange(0, 3)
                out.append(f"for i{n} in {lo}{op}{lo + rng.randrange(0, 4)} {{")
                out.append(f"    let w{n}: {t} = i{n};")
                out += block(vs + [f"w{n}"], depth + 1, True, "    ")
                out.append("}")
            elif k == 1 and depth < 3:
                out.append(f"let mut c{n} = 0u32;")
                out.append(f"while c{n} < {rng.randrange(1, 5)} {{")
                out.append(f"    c{n} += 1;")
                out += block(vs, depth + 1, True, "    ")
                out.append("}")
            elif k == 2 and depth < 3:
                out.append(f"let mut c{n} = 0u32;")
                out.append("loop {")
                out.append(f"    c{n} += 1;")
                out.append(f"    if c{n} > {rng.randrange(1, 4)} {{ break; }}")
                out += block(vs, depth + 1, True, "    ")
                out.append("}")
            elif k == 3 and depth < 4:
                out.append(f"if {cond(vs)} {{")
                out += block(vs, depth + 1, in_loop, "    ")
                out.append("} else {")
                out += block(vs, depth + 1, in_loop, "    ")
                out.append("}")
            elif k == 4 and in_loop:
                out.append(f"if {cond(vs)} {{ {rng.choice(['break', 'continue'])}; }}")
            elif k == 5 and depth > 0 and rng.random() < 0.3:
                out.append(f"if {cond(vs)} {{ return {expr(vs)}; }}")
            elif k == 6:
                out.append(f"{rng.choice(['a', 'b'])} ^= {expr(vs)};")
            elif k == 7:
                out.append(f'println!("{n} {{}} {{}}", {expr(vs)}, {cond(vs)});')
            else:
                out.append(f"{rng.choice(['a', 'b', 'c'])} = {expr(vs)};")
        return [pad + line for line in out]

    body = "\n".join(block(["a", "b", "c"], 0, False, "    ") + block(["a", "b", "c"], 0, False, "    "))
    return f"""fn helper(x: {t}, y: {t}) -> {t} {{
    if x > y {{ return x.wrapping_sub(y); }}
    y ^ x
}}
fn noisy(n: u32, v: bool) -> bool {{ print!("<{{n}}>"); v }}
fn work(mut a: {t}, mut b: {t}) -> {t} {{
    let mut c: {t} = 1;
{body}
    println!("end {{a}} {{b}} {{c}}");
    a ^ b ^ c
}}
fn main() {{
    println!("{{}}", work({rng.randrange(0, 100)}, {rng.randrange(0, 100)}));
    println!("{{}}", work({rng.randrange(0, 100)}, {rng.randrange(0, 100)}));
}}
"""


for name, text in PROGRAMS.items():
    if both(name, text, 0):
        print("ok  ", name)
good = 0
for name, body in PANICS.items():
    if both("panic_" + name, "fn main() { " + body + " }\n", 101):
        good += 1
print(f"panics matched: {good}/{len(PANICS)}")
if both("exit", "use std::process;\nfn f() -> i32 { 3 }\nfn main() { println!(\"a\"); process::exit(f() + 4); }\n", 7):
    print("ok   exit code")
before = BAD
for name, text, needle in HALTS:
    halts("halt_" + name, text, needle)
print(f"halts checked: {len(HALTS)}, wrong: {BAD - before}")
good = 0
for seed in range(RANDOM):
    rng = random.Random(seed)
    if both(f"rand{seed}", random_program(rng)):
        good += 1
print(f"random programs matched: {good}/{RANDOM}")
good = 0
for seed in range(RANDOM):
    if both(f"flow{seed}", flow_program(random.Random(100000 + seed)), 0):
        good += 1
print(f"control-flow programs matched: {good}/{RANDOM}")
print(f"exit codes seen: {dict(sorted(ENDED.items()))}, output lines compared: {sum(LINES)}")
print("RUST OK bad=0" if BAD == 0 else f"RUST FAIL bad={BAD}  (files in {WORK})")
sys.exit(1 if BAD else 0)
