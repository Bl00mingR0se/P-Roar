#!/usr/bin/env python3
"""Differential test of proar_cpp2inq against g++.

usage: check_cpp.py CONVERTER INQC [--random N]
  CONVERTER  the built proar_cpp2inq
  INQC       a command that compiles: INQC SRC.inq OUT
PROAR_EMU (optional) runs ARM64 binaries, e.g. "qemu-aarch64 -L sysroot".

Each program is built twice, with g++ -fno-exceptions -fno-rtti -fwrapv
-ffp-contract=off -fno-strict-aliasing and
through the converter plus Inquisition. -funsigned-char gives every host the
ARM64 rule for plain char, which is what the converter targets. Both must start and give the same
output and exit code.
"""
import decimal
import os
import random
import shlex
import struct
import subprocess
import sys
import tempfile

CONV = os.path.abspath(sys.argv[1])
INQC = shlex.split(sys.argv[2])
EMU = shlex.split(os.environ.get("PROAR_EMU", ""))
RANDOM = int(sys.argv[sys.argv.index("--random") + 1]) if "--random" in sys.argv else 60
WORK = tempfile.mkdtemp(prefix="cpp2inq-")
BAD = 0

HEAD = """#include <cstdint>
#include <cstddef>
extern "C" int putchar(int);
"""

# print any value: unsigned 64-bit digits, then a newline
PRINT = """void digits(unsigned long v) {
    if (v >= 10) digits(v / 10);
    putchar('0' + static_cast<int>(v % 10));
}
void show(long v) { digits(static_cast<unsigned long>(v)); putchar('\\n'); }
"""


def fail(name, why):
    global BAD
    BAD += 1
    print(f"FAIL {name}: {why}", flush=True)


def run(cmd, timeout=60):
    return subprocess.run(cmd, cwd=WORK, capture_output=True, timeout=timeout)


def convert(name, code):
    src = os.path.join(WORK, name + ".cpp")
    with open(src, "w", encoding="utf-8") as f:
        f.write(code)
    out = os.path.join(WORK, name + ".inq")
    if os.path.exists(out):
        os.remove(out)
    return src, out, run(EMU + [CONV, src, out])


def both(name, code):
    src, out, r = convert(name, code)
    host = os.path.join(WORK, name + ".host")
    g = run(["g++", "-std=c++20", "-fno-exceptions", "-fno-rtti", "-fwrapv", "-funsigned-char", "-ffp-contract=off",
             "-fno-strict-aliasing", "-w", "-o", host, src])
    if g.returncode:
        return fail(name, "the test program does not compile with g++:\n" + g.stderr.decode()[:600])
    ref = run([host])
    if ref.returncode < 0:
        return fail(name, f"the g++ build did not run cleanly ({ref.returncode})")
    if r.returncode:
        return fail(name, "converter: " + r.stderr.decode()[:600])
    # Inquisition rejects an empty block; name it here before the compiler does
    with open(out, encoding="utf-8") as f:
        lines = [x for x in f.read().split("\n") if x.strip()]
    for i, x in enumerate(lines):
        deeper = lines[i + 1] if i + 1 < len(lines) else ""
        if x.endswith(":") and len(deeper) - len(deeper.lstrip()) != len(x) - len(x.lstrip()) + 3:
            return fail(name, f"the converter wrote an empty block: {x.strip()!r}")
    exe = os.path.join(WORK, name + ".bin")
    # plain names: the compile command runs from the work folder, as for rust
    c = run(INQC + [name + ".inq", name + ".bin"])
    if c.returncode or not os.path.exists(exe):
        return fail(name, "Inquisition: " + (c.stdout + c.stderr).decode()[-600:])
    os.chmod(exe, 0o755)
    got = run(EMU + [exe])
    if (got.returncode, got.stdout) != (ref.returncode, ref.stdout):
        a, b = got.stdout.split(b"\n"), ref.stdout.split(b"\n")
        at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        return fail(name, f"exit {got.returncode} vs {ref.returncode}, line {at}: {a[at:at + 1]} vs {b[at:at + 1]}")
    print(f"OK {name}: {len(ref.stdout.splitlines())} lines", flush=True)


HAND = {
    "nothing_to_run": """
int main() {
    int n = 0;
    while (n < 3) { n++; continue; {} }
    while (n < 6) { n++; if (n) { continue; ; } }
    for (int i = 0; i < 3; i) { i++; }
    switch (n) { case 6: {} case 7: ; break; default: {} }
    for (;;) { break; {} }
    show(n);
    return 0;
}
""",
    "switch": """
enum Color { RED, GREEN = 5, BLUE };
constexpr int K = 40;
int pick(int v) {
    switch (v) {
    case 0: return 10;
    case 1:
    case 2: return 20;
    default: return 30;
    case K + 2: return 40;
    }
    return 50;
}
int fall(int v) {
    int n = 0;
    switch (v) {
    case 1: n += 1;
    case 2: n += 2; if (v == 1) break; n += 100;
    default: n += 4;
    case 3: n += 8; break;
    case 4: { int y = v * 3; n += y; } break;
    case -1:;
    }
    return n;
}
int main() {
    for (int i = -2; i < 45; i++) { show(pick(i)); show(fall(i)); }
    char c = 'b';
    switch (c) { case 'a': show(1); break; case 'b': show(2); break; }
    uint8_t u = 200;
    switch (u + 100) { case 300: show(3); break; default: show(4); }
    switch (GREEN) { case RED: show(5); break; case GREEN: show(6); break; case BLUE: show(7); break; }
    switch (7) {}
    int total = 0;
    for (int i = 0; i < 12; i++) {
        switch (i % 4) {
        case 0: continue;
        case 1:
            switch (i) {
            case 1: total += 1; break;
            case 5: continue;
            default: total += 2;
            }
            total += 10;
            break;
        case 2:
            for (int j = 0; j < 5; j++) { if (j == 3) break; if (j == 1) continue; total += 100; }
            break;
        default:
            if (i > 6) { break; }
            total += 1000;
        }
        total += 10000;
        show(total);
    }
    int k = 0;
    do { switch (++k) { case 3: continue; case 6: break; default: show(k); } } while (k < 8);
    while (k < 100) { switch (k) { case 20: return 7; default: k++; continue; } }
    return 0;
}
""",
    "types": """
int main() {
    char c = 127; c++; show(c);
    signed char s = -128; s--; show(s);
    uint8_t b = 250; b += 10; show(b);
    uint16_t h = 65535; h++; show(h);
    int i = 2147483647; i = i + 1; show(i);
    unsigned u = 0; u--; show(u);
    long l = 9223372036854775807L; l++; show(l);
    size_t z = 0; z -= 1; show(z); show(z / 7); show(z % 1000); show(z > 1);
    bool t = 5; show(t); t = !t; show(t);
    show(-7 / 2); show(-7 % 2); show(-16 >> 2); show(0xF0000000u >> 4); show(1u << 31);
    show(-1 < 1u); show(-1L < 1u); show(static_cast<int>(3000000000u));
    show((uint8_t)300 + (int8_t)200); show(~0u); show(-5 + 3u);
    show(sizeof(long) + sizeof(int) * 100 + sizeof(char) * 10000);
    auto a = 10u; a -= 11; show(a);
    int x{}; int y{5}; show(x + y * 'A');
    return 3;
}
""",
    "flow": """
namespace geo { const int K = 7; int twice(int v); namespace in { int add(int a, int b) { return a + b + K; } } int twice(int v) { return in::add(v, v) - K; } }
enum Color { RED, GREEN = 5, BLUE };
enum class Op : uint8_t { Add = 250, Sub };
constexpr long BIG = 1L << 40;
static constexpr int N = 10, M = N * 3 + 1;
extern "C" { int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); } }
void count(int n) { if (n == 0) return; count(n - 1); show(n); }
int main() {
    int sum = 0;
    for (int i = 0; i < M; ++i) {
        if (i % 3 == 0) continue;
        if (i > 20) break;
        for (int j = 0; ; j++) { if (j == i % 5) break; sum += j; }
        sum += i;
    }
    show(sum);
    int k = 0; while (true) { k++; if (k < 4) continue; else if (k == 9) break; show(k); }
    do { k--; if (k == 5) continue; } while (k > 0 && k != 2);
    show(k);
    int hits = 0;
    auto touch = 0;
    if (k == 0 && ++hits > 0) show(100);
    if (k == 2 || ++hits > 0) show(101);
    if (k == 2 && ++touch > 0) show(102);
    show(hits * 10 + touch);
    show(geo::twice(21)); show(geo::in::add(1, 2)); show(fib(15)); count(3);
    show(RED + GREEN * 10 + BLUE * 100);
    show(static_cast<int>(Op::Sub)); show(BIG);
    int v = 3; v += v++ * 0; show(v); show(v++ + 10); show(--v); show(v <<= 4); show(v ^= 0xff);
    for (unsigned q = 3; q != 0u - 1; q--) show(q);
    for (;;) { return sum & 255; }
}
""",
    "pointers": """
void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }
long *pick(long *a, long *b, bool first) { return first ? a : b; }
void through(int **pp, int v) { **pp = v; }
int length(const char *s) { int n = 0; while (*s++) n++; return n; }
int main() {
    int x = 3, y = 4;
    swap(&x, &y); show(x); show(y);
    int *p = &x; *p += 10; show(x); show(*p * 2);
    p = &y; (*p)++; ++*p; show(y);
    int *q = nullptr; if (!q) show(1); q = p; if (q && q == p) show(2);
    q = 0; show(q == nullptr); show(p != q);
    int **pp = &p; through(pp, 99); show(y); **pp += 1; show(y);
    *pp = &x; show(*p);
    long a = 1, b = 2; *pick(&a, &b, false) = 50; show(a); show(b);
    show(length("four")); show(length("")); show(sizeof("abc")); show(sizeof(int *) + sizeof(char *) * 100);
    int i = 7; *&i = 8; show(i); show(*&*&i);
    bool f = false; bool *pf = &f; *pf = true; show(f);
    int8_t small = 100; int8_t *ps = &small; *ps += 100; show(small); show((*ps)--); show(small);
    uint32_t w = 0; uint8_t *bytes = reinterpret_cast<uint8_t *>(&w);
    bytes[0] = 1; bytes[1] = 2; bytes[3] = 0x80; show(w);
    return 0;
}
""",
    "arrays": """
constexpr int N = 8;
long sum(const int a[], int n) { long s = 0; for (int i = 0; i < n; i++) s += a[i]; return s; }
void fill(int *a, int n, int k) { for (int i = 0; i < n; ++i) *a++ = i * k; }
int diag(int m[][3]) { return m[0][0] + m[1][1] + m[2][2]; }
void sort(long *v, int n) {
    for (int i = 1; i < n; i++)
        for (int j = i; j > 0 && v[j - 1] > v[j]; j--) { long t = v[j]; v[j] = v[j - 1]; v[j - 1] = t; }
}
int main() {
    int a[N] = {5, 3, 9, 1};
    show(sum(a, N)); show(a[7]); show(sizeof(a) / sizeof(a[0])); show(sizeof a / sizeof *a);
    fill(a, N, 3); show(sum(a, N)); show(*(a + 2)); show(*a);
    int m[3][3] = {{1, 2, 3}, {4, 5}, {7}};
    show(diag(m)); show(m[1][2]); show(sizeof(m)); show(sizeof(m[0]));
    int cube[2][3][4] = {};
    for (int i = 0; i < 24; i++) cube[i / 12][i / 4 % 3][i % 4] += i;
    show(cube[1][2][3] + cube[0][1][2] * 100);
    long v[] = {5, -2, 40, 0, 7, -9};
    sort(v, 6); for (int i = 0; i < 6; i++) show(v[i]);
    char text[16] = "hello"; text[0] -= 32; for (char *p = text; *p; p++) putchar(*p); putchar(10);
    show(sizeof(text));
    char exact[] = "hi"; show(sizeof(exact)); show(exact[2]);
    short h[4] = {-1, 2}; h[2] = h[0] * 300; h[3] = 70000; show(h[2]); show(h[3]); show(sizeof h);
    uint16_t uh[2] = {65535}; uh[0]++; show(uh[0]);
    int *begin = a, *end = a + N; show(end - begin); show(begin < end); show(end[-1]);
    int total = 0; for (int *p = end - 1; p >= begin; --p) total = total * 3 + *p; show(total);
    int i = 0; a[i++] = i + 100; show(a[0]); show(a[1]); show(i);
    a[++i] += i; show(a[i]); a[i]++; show(a[i]++); show(++a[i]); a[i] <<= 2; show(a[i]);
    for (int k = 0; k < 3; k++) { int once[4] = {k}; once[1] += k; show(once[0] + once[1] * 10 + once[2]); }
    return a[1] & 63;
}
""",
    "references": """
int count = 0;
void inc(int &r) { r++; count++; }
void add(long &r, const long &k) { r += k; }
int twice(const int &v) { return v * 2; }
void forward(int &r) { inc(r); inc(r); }
int main() {
    int x = 41; inc(x); show(x); forward(x); show(x); show(count);
    int &r = x; r += 10; show(x); x = 5; show(r);
    long total = 0; add(total, 7); add(total, x); add(total, total); show(total);
    show(twice(21)); show(twice(x + 1)); const int &t = x * 3; show(t);
    const long &widened = x; x = 100; show(widened);
    int a[3] = {1, 2, 3}; int &mid = a[1]; mid = 20; show(a[1]); inc(a[2]); show(a[2]);
    int *p = &r; *p = 8; show(x);
    int *q = a; int *&rq = q; rq++; show(*q);
    int y = 0; for (int i = 0; i < 4; i++) { int &z = y; z += i; } show(y);
    return 0;
}
""",
    "jumps": """
int hits = 0;
bool more(int &i, int n) { hits++; return i < n; }
int main() {
    long total = 0;
    for (int i = 0; i < 9; i++) { if (i == 2) continue; if (i == 7) break; total = total * 10 + i; }
    show(total);
    for (int i = 0; i < 6; i++) { int i2 = i; { int i = 40; if (i2 & 1) continue; total += i; } }
    show(total);
    int a = 0, b = 9;
    for (; a < b; a++, b--) { if (a == 1) continue; total += a * 100 + b; }
    show(total);
    int n = 0;
    do { n++; if (n == 3) continue; total += n; } while (n < 6);
    show(total);
    n = 0;
    do { n++; if (n > 2) continue; total += 1000; } while (more(n, 5));
    show(total); show(hits);
    n = 0;
    do { if (++n == 4) break; } while (true);
    show(n);
    for (;;) { if (n == 0) break; n--; if (n & 1) continue; total += n; }
    show(total);
    for (int i = 0; i < 8; i++) {
        switch (i & 3) {
            case 0: continue;
            case 1: total += 1; break;
            case 2: for (int k = 0; k < 9; k++) { if (k == 1) continue; if (k == 4) break; total += k; } break;
            default: total += 7;
        }
        total *= 2;
    }
    show(total);
    int k = 0;
    while (more(k, 4) && k != 3) { k++; if (k == 2) continue; total += k; }
    show(total); show(hits);
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) { if (j == i) continue; if (j > 2) break; total += i * 4 + j; }
    show(total);
    while (false) { total = 0; }
    int m = 5;
    while (m--) ;
    show(m);
    return 0;
}
""",
    "double_vars": """
double twice(double a) { double b = a; b += a; return b; }
void bump(double &r) { r += 1.25; }
double g = 2.5;
int main() {
    double a = 1.5, b = -0.0, c = 0.0, d, e{3.25}, f{};
    d = c = a * 2.0;
    show(static_cast<long>(c * 100)); show(static_cast<long>(d * 100));
    a += 2; show(static_cast<long>(a * 100));
    a -= 0.5; a *= 3; a /= 7.0; show(static_cast<long>(a * 1000000));
    double o = a++; show(static_cast<long>((a - o) * 1000));
    o = --a; show(static_cast<long>((a - o) * 1000 + a * 1000));
    if (b) show(1); else show(0);
    if (!e) show(1); else show(0);
    show(b == 0.0); show(a > b && e >= 3); show(a != a);
    double n = c - c; n = n / n; show(n == n); show(n < 1); show(n >= 1);
    show(static_cast<int>(e)); show(static_cast<long>(static_cast<float>(a) * 1000));
    show(static_cast<long>(twice(a) * 1000)); show(static_cast<long>(twice(e + f) * 1000));
    double t = a > 1 ? a : e; show(static_cast<long>(t * 1000));
    double m = 5.0; bump(m); show(static_cast<long>(m * 100));
    double &r = e; r += 1; show(static_cast<long>(e * 100));
    double *p = &f; *p = 9.5; show(static_cast<long>(f * 10));
    g += a; show(static_cast<long>(g * 1000));
    { double s = 1.0; for (double i = 0.5; i < 10; i += 1.5) s += i; show(static_cast<long>(s * 10)); }
    { int q = 7; q += 3; show(q); }
    { double s2 = 0.25; s2 = s2 + s2 * s2; show(static_cast<long>(s2 * 10000)); }
    { long q2 = 100; double w = q2; w /= 8; q2 = w; show(q2); }
    const double k = 4.5; double km = k * 2; show(static_cast<long>(km));
    double y = 0; for (int i = 0; i < 100000; i++) y = y * 0.999999 + 1.0 / (i + 1.0); show(static_cast<long>(y * 1e12));
    int sw = 2; switch (sw) { case 1: { double z = 1; show(z); break; } case 2: { double z = 2; z *= 3; show(z); break; } default: show(0); }
    return 0;
}
""",
    "floats": """
void bd(double d) { show(*reinterpret_cast<unsigned long*>(&d)); }
void bf(float f) { show(*reinterpret_cast<unsigned*>(&f)); }
double gd = 1.0 / 3.0;
const float PI = 3.14159265f;
float arr[3] = {1, 2.5f};
int main() {
    bd(0.1); bd(1e300); bd(4.9e-324); bd(2.2250738585072011e-308); bd(.5); bd(3.); bd(123456789012345678901234567890.0);
    bf(0.1f); bf(16777217.0f); bf(1.00000005960464477539f); bf(1.4e-45f); bf(3.4028235e38f);
    bd(gd); bf(PI); bf(arr[0] + arr[1] + arr[2]);
    double x = 2; x += 3; x *= 1.5f; x++; --x; x /= 7; bd(x); bd(-x); show(x < 1.0); show(x >= 1); show(x != x);
    float y = static_cast<float>(x) * 3; bf(y); bf(-y); show(static_cast<int>(y * 1000)); show(!y);
    unsigned long big = 18446744073709551615UL; bd(big); bf(big); big = 9223372036854775809UL; bd(static_cast<double>(big));
    double h = 1.5e19; show(static_cast<unsigned long>(h)); int n = -7; bd(n); unsigned u = 4000000000u; bd(u); bf(u);
    double z = 0.0; double nan = z / z; show(nan == nan); show(nan != nan); show(nan < 1); show(nan >= 1);
    if (nan < 1) show(1); else show(2);
    if (!(nan < 1)) show(3);
    int k = 0; while (!(k >= 2.5)) k++; show(k);
    auto q = 7 / 2.0; bd(q); show(sizeof(float) * 10 + sizeof q);
    double *p = &x; *p += 1; bd(x);
    bd(n > 0 ? 1 : 2.5);
    int m = 10; m += 2.9; show(m); m *= 0.5; show(m);
    return 0;
}
""",
    "globals": """
namespace cfg { int width = 5; int cells[4][5]; long grand; }
int fib_memo[64];
const char *days[] = {"mo", "tu", "we"};
const int squares[] = {0, 1, 4, 9, 16};
int start = 10, *where = &start;
char banner[] = "ok";
long fib(int n) {
    if (n < 2) return n;
    if (fib_memo[n]) return fib_memo[n];
    return fib_memo[n] = static_cast<int>(fib(n - 1) + fib(n - 2));
}
void print(const char *s) { while (*s) putchar(*s++); }
int twice(int v) { return v * 2; }
int later = twice(start);
int main() {
    for (int y = 0; y < 4; y++) for (int x = 0; x < cfg::width; x++) cfg::cells[y][x] = y * x;
    for (int y = 0; y < 4; y++) cfg::grand += cfg::cells[y][4];
    show(cfg::grand); show(fib(40)); show(later);
    for (int i = 0; i < 3; i++) { print(days[i]); putchar(' '); } putchar(10);
    show(squares[4] + squares[sizeof(squares) / sizeof(int) - 2]);
    *where += 5; show(start); print(banner); print("!\\tdone\\n");
    int width = 2; show(width + cfg::width);
    return 0;
}
""",
    "many_parameters": """
long mix(long a, int b, char c, short d, bool e, unsigned f, long g, int h, int i, int j, int k, int l, int m, int n, int o, long p) {
    return a + b * 2 + c * 3 + d * 5 + e * 7 + f * 11 + g * 13 + h * 17 + i * 19 + j * 23 + k * 29 + l * 31 + m * 37 + n * 41 + o * 43 + p * 47;
}
void bump(int &a, int &b, int &c, int &d, int &e, int &f, int &g, int &h, int &i, int &j) { a++; e += 5; j += 10; }
int main() {
    show(mix(1, 2, 3, 4, true, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16));
    int v[10] = {};
    bump(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9]);
    show(v[0] + v[4] * 100 + v[9] * 10000);
    return 0;
}
""",
    "recursion_with_frames": """
void permute(int *a, int k, int n, long &found) {
    if (k == n) { long v = 0; for (int i = 0; i < n; i++) v = v * 10 + a[i]; found += v; return; }
    for (int i = k; i < n; i++) {
        int t = a[k]; a[k] = a[i]; a[i] = t;
        permute(a, k + 1, n, found);
        t = a[k]; a[k] = a[i]; a[i] = t;
    }
}
int depth(int n) { int pad[64] = {n}; if (n == 0) return 0; return depth(n - 1) + pad[0] - n + 1; }
int main() {
    int a[6] = {1, 2, 3, 4, 5, 6};
    long found = 0; permute(a, 0, 6, found); show(found);
    show(depth(2000));
    int board[9][9] = {};
    int cleared[4][4] = {0};
    char blank[8] = {0};
    show(cleared[3][3] + blank[7]);
    int *cursor = &board[0][0];
    for (int i = 0; i < 81; i++) cursor[i] = i;
    show(board[4][5]); show(board[8][8]);
    return 0;
}
""",
}

REFUSED = {
    "case_var": "int main() { int a = 1; switch (a) { case a: break; } return 0; }\n",
    "case_twice": "int main() { switch (1) { case 2: break; case 2: break; } return 0; }\n",
    "case_decl": "int main() { switch (1) { case 1: int x = 2; break; } return 0; }\n",
    "case_nested": "int main() { switch (1) { { case 1: break; } } return 0; }\n",
    "continue_in_switch": "int main() { switch (1) { case 1: continue; } return 0; }\n",
    "before_case": "int main() { switch (1) { return 1; case 1: break; } return 0; }\n",
    "struct": "struct P { int x; };\nint main() { return 0; }\n",
    "void_pointer": "int main() { void *p = 0; return 0; }\n",
    "return_reference": "int g;\nint &f() { return g; }\nint main() { return 0; }\n",
    "array_assign": "int main() { int a[2], b[2]; a = b; return 0; }\n",
    "array_address": "int main() { int a[2]; auto p = &a; return 0; }\n",
    "too_many_values": "int main() { int a[2] = {1, 2, 3}; return 0; }\n",
    "string_too_long": "int main() { char a[2] = \"ab\"; return 0; }\n",
    "no_size": "int main() { int a[]; return 0; }\n",
    "vla": "int main() { int n = 3; int a[n]; return 0; }\n",
    "brace_elision": "int main() { int a[2][2] = {1, 2, 3, 4}; return 0; }\n",
    "pointer_as_number": "int main() { int x = 0; long v = &x; return 0; }\n",
    "bad_escape": "int main() { const char *s = \"\\x41\"; return 0; }\n",
    "huge_array": "int big[100000][100000];\nint main() { return 0; }\n",
    "range_for": "int main() { int a[2] = {}; for (int v : a) {} return 0; }\n",
    "members": "int main() { int x = 0; return x.y; }\n",
    "template": "template <class T> T f(T x) { return x; }\nint main() { return 0; }\n",
    "long_double": "int main() { long double d = 1; return 0; }\n",
    "long_double_literal": "int main() { double d = 1.5L; return 0; }\n",
    "hex_float": "int main() { double d = 0x1.8p3; return 0; }\n",
    "float_remainder": "int main() { double d = 1.5; d = d % 2; return 0; }\n",
    "float_shift": "int main() { float f = 1; int x = 1 << f; return 0; }\n",
    "float_not": "int main() { double d = 1; int x = ~d; return 0; }\n",
    "float_switch": "int main() { double d = 1; switch (d) { case 1: break; } return 0; }\n",
    "float_index": "int main() { int a[3] = {}; return a[1.0]; }\n",
    "float_size": "int main() { int a[2.5]; return 0; }\n",
    "float_address": "int main() { double d = 1; int *p = reinterpret_cast<int *>(d); return 0; }\n",
    "float_range": "int main() { double d = 1e400; return 0; }\n",
    "float_range_small_type": "int main() { float f = 1e39f; return 0; }\n",
    "overload": "int f(int x) { return x; }\nint f(long x) { return 1; }\nint main() { return 0; }\n",
    "throw": "int main() { throw 1; }\n",
    "stl": "int main() { std::vector<int> v; return 0; }\n",
    "const_write": "int main() { const int x = 1; x = 2; return x; }\n",
    "macro": "#define A 1\nint main() { return A; }\n",
    "unknown": "int main() { return nothing(); }\n",
    "no_main": "int f() { return 0; }\n",
}

TYPES = ["bool", "char", "int8_t", "int16_t", "int", "long", "uint8_t", "uint16_t", "unsigned", "unsigned long"]


def number(r):
    k = r.random()
    if k < 0.5:
        return str(r.randrange(20))
    if k < 0.6:
        return r.choice(["255", "256", "65535", "65536", "2147483647", "2147483648u", "4294967295u", "4294967296L",
                         "9223372036854775807L", "18446744073709551615ul", "0x80000000", "0xffffffffffffffff", "'z'", "true"])
    if k < 0.8:
        return f"{r.randrange(1 << r.randrange(1, 62))}" + r.choice(["", "", "u", "L", "ul"])
    return hex(r.randrange(1 << r.randrange(1, 63)))


def expr(r, names, funs, depth):
    if depth <= 0 or r.random() < 0.2:
        return r.choice(names) if names and r.random() < 0.6 else number(r)
    k = r.random()
    if k < 0.08:
        return f"{r.choice(['-', '~', '!', '+'])}({expr(r, names, funs, depth - 1)})"
    if k < 0.14:
        return f"static_cast<{r.choice(TYPES)}>({expr(r, names, funs, depth - 1)})"
    if k < 0.2 and funs:
        name, n = r.choice(funs)
        return f"{name}({', '.join(expr(r, names, funs, depth - 2) for _ in range(n))})"
    if k < 0.26:
        return f"({expr(r, names, funs, depth - 1)} ? {expr(r, names, funs, depth - 1)} : {expr(r, names, funs, depth - 1)})"
    a = expr(r, names, funs, depth - 1)
    op = r.choice(["+", "-", "*", "&", "|", "^", "<<", ">>", "/", "%", "==", "!=", "<", ">", "<=", ">=", "&&", "||"])
    if op in ("<<", ">>"):
        return f"(({a}) {op} {r.randrange(31)})"
    b = expr(r, names, funs, depth - 1)
    if op in ("/", "%"):
        # never zero, and never -1: both are undefined in C++
        return f"(({a}) {op} ((({b}) & 1023) + 2))"
    if r.random() < 0.3:
        return f"{a} {op} {b}"
    return f"({a} {op} {b})"


def statements(r, names, mut, funs, depth, ind, loops):
    out = []
    local, changeable = list(names), list(mut)
    for _ in range(r.randrange(2, 7)):
        k = r.random()
        if k < 0.3 or not changeable:
            t = r.choice(TYPES)
            n = f"{'b' if t == 'bool' else 'x'}{r.randrange(10**9)}"
            out.append(f"{ind}{t} {n} = {expr(r, local, funs, 3)};")
            local.append(n)
            changeable.append(n)
            out.append(f"{ind}show({n});")
        elif k < 0.55:
            n = r.choice(changeable)
            op = r.choice(["=", "+=", "-=", "*=", "&=", "|=", "^="])
            out.append(f"{ind}{n} {op} {expr(r, local, funs, 3)}; show({n});")
        elif k < 0.62:
            # C++ does not allow ++ or -- on a bool
            steppable = [c for c in changeable if not c.startswith("b")]
            if not steppable:
                continue
            n = r.choice(steppable)
            out.append(f"{ind}show(({n}{r.choice(['++', '--'])}) + 0); show({n});")
        elif k < 0.75 and depth > 0:
            out.append(f"{ind}if ({expr(r, local, funs, 3)}) {{")
            out += statements(r, local, changeable, funs, depth - 1, ind + "    ", loops)
            out.append(f"{ind}}} else {{")
            out += statements(r, local, changeable, funs, depth - 1, ind + "    ", loops)
            out.append(f"{ind}}}")
        elif k < 0.82 and depth > 0:
            values = r.sample(range(8), r.randrange(1, 6))
            labels = [f"case {v}:" for v in values]
            if r.random() < 0.6:
                labels.insert(r.randrange(len(labels) + 1), "default:")
            out.append(f"{ind}switch (({expr(r, local, funs, 3)}) & 7) {{")
            for label in labels:
                out.append(f"{ind}{label}")
                if r.random() < 0.8:
                    out.append(f"{ind}{{")
                    out += statements(r, local, changeable, funs, depth - 1, ind + "    ", loops)
                    out.append(f"{ind}}}")
                if r.random() < 0.6:
                    out.append(f"{ind}break;" if not loops or r.random() < 0.8 else f"{ind}continue;")
            out.append(f"{ind}break;")
            out.append(f"{ind}}}")
        elif k < 0.9 and depth > 0:
            i = f"i{r.randrange(10**9)}"
            kind = r.choice(["for", "while", "do"])
            inner = statements(r, local + [i], changeable, funs, depth - 1, ind + "    ", True)
            if kind == "for":
                out.append(f"{ind}for (int {i} = 0; {i} < {r.randrange(5)}; {i}++) {{")
                out += inner + [f"{ind}}}"]
            elif kind == "while":
                out += [f"{ind}int {i} = 0;", f"{ind}while ({i} < {r.randrange(5)}) {{", f"{ind}    {i}++;"]
                out += inner + [f"{ind}}}"]
                local.append(i)
            else:
                out += [f"{ind}int {i} = 0;", f"{ind}do {{", f"{ind}    {i}++;"]
                out += inner + [f"{ind}}} while ({i} < {r.randrange(1, 5)});"]
                local.append(i)
        elif loops:
            out.append(f"{ind}if ({expr(r, local, funs, 2)}) {r.choice(['break', 'continue'])};")
    return out


def program(seed):
    r = random.Random(seed)
    funs, code = [], []
    for f in range(r.randrange(1, 4)):
        n = r.randrange(0, 4)
        types = [r.choice(TYPES) for _ in range(n)]
        ps = [f"{'b' if t == 'bool' else 'p'}{i}" for i, t in enumerate(types)]
        sig = ", ".join(f"{t} {p}" for t, p in zip(types, ps))
        ret = r.choice(TYPES)
        body = statements(r, ps, ps, funs, 1, "    ", False)
        code += [f"{ret} f{f}({sig}) {{"] + body + [f"    return {expr(r, ps, funs, 3)};", "}"]
        funs.append((f"f{f}", n))
    main = statements(r, [], [], funs, 3, "    ", False)
    code += ["int main() {"] + main + [f"    return {r.randrange(200)};", "}"]
    return HEAD + PRINT + "\n".join(code) + "\n"


# random programs that move data through arrays, pointers, references and globals
MEM_TYPES = ["char", "int8_t", "int16_t", "int", "long", "uint8_t", "uint16_t", "unsigned", "unsigned long"]


def memory_program(seed):
    r = random.Random(seed)
    code, globals_ = [], []
    for g in range(r.randrange(1, 4)):
        t, n = r.choice(MEM_TYPES), r.randrange(2, 9)
        values = ", ".join(str(r.randrange(100)) for _ in range(r.randrange(0, n + 1)))
        code.append(f"{t} g{g}[{n}] = {{{values}}};")
        globals_.append((f"g{g}", t, n))
    t = r.choice(MEM_TYPES)
    code += [
        f"void bump({t} &r, int by) {{ r += by; }}",
        f"void poke({t} *p, int by) {{ *p ^= by; }}",
        f"long total(const {t} *p, int n) {{ long s = 0; while (n-- > 0) s = s * 31 + *p++; return s; }}",
    ]
    body = []
    arrays = []
    for a in range(r.randrange(1, 4)):
        n = r.randrange(2, 9)
        values = ", ".join(str(r.randrange(-100, 100)) for _ in range(r.randrange(1, n + 1)))
        body.append(f"{t} a{a}[{n}] = {{{values.replace('-', '0 - ')}}};")
        arrays.append((f"a{a}", n))
    arrays += [(name, n) for name, ty, n in globals_ if ty == t]
    rows, cols = r.randrange(2, 5), r.randrange(2, 5)
    body.append(f"{t} m[{rows}][{cols}] = {{}};")
    scalars = []
    for v in range(3):
        body.append(f"{t} x{v} = {r.randrange(100)};")
        scalars.append(f"x{v}")
    body.append(f"{t} *p = &x0;")
    body.append(f"{t} *q = {arrays[0][0]};")
    body.append(f"{t} &ref = x1;")

    def index(n):
        k = r.random()
        if k < 0.4:
            return str(r.randrange(n))
        return f"((int)({value(1)}) & 1023) % {n}"

    def place():
        k = r.random()
        if k < 0.3:
            name, n = r.choice(arrays)
            return f"{name}[{index(n)}]"
        if k < 0.4:
            return f"m[{index(rows)}][{index(cols)}]"
        if k < 0.5:
            name, n = r.choice(arrays)
            return f"(*({name} + {index(n)}))"
        if k < 0.65:
            return "(*p)"
        if k < 0.75:
            return "ref"
        return r.choice(scalars)

    def value(depth):
        k = r.random()
        if depth <= 0 or k < 0.3:
            return r.choice(scalars) if r.random() < 0.5 else str(r.randrange(300))
        if k < 0.6:
            return place() if depth > 0 else r.choice(scalars)
        if k < 0.65:
            name, n = r.choice(arrays)
            return f"total({name}, {r.randrange(n + 1)})"
        if k < 0.7:
            return f"(int)sizeof({r.choice(arrays)[0]})"
        op = r.choice(["+", "-", "*", "&", "|", "^", "<", "=="])
        return f"({value(depth - 1)} {op} {value(depth - 1)})"

    for step in range(r.randrange(10, 30)):
        k = r.random()
        if k < 0.3:
            body.append(f"{place()} {r.choice(['=', '+=', '-=', '*=', '^=', '|=', '&='])} {value(2)};")
        elif k < 0.4:
            where = place()
            body.append(r.choice([f"++{where};", f"{where}++;", f"--{where};", f"show({where}--);", f"show(++{where});"]))
        elif k < 0.48:
            where = place()
            body.append(f"p = &{where};")
        elif k < 0.55:
            name, n = r.choice(arrays)
            body.append(f"q = {name} + {r.randrange(n)}; show(q - {name}); show(*q);")
        elif k < 0.62:
            body.append(f"bump({place()}, {r.randrange(200)});")
        elif k < 0.69:
            body.append(f"poke(&{place()}, {r.randrange(200)});")
        elif k < 0.76:
            name, n = r.choice(arrays)
            body.append(f"for (int i = 0; i < {n}; i++) {name}[i] += i * {r.randrange(9)};")
        elif k < 0.83:
            # C++17 works out the right side first
            name, n = r.choice(arrays)
            body.append(f"{{ int i = 0; {name}[i++] = i + {r.randrange(50)}; show({name}[0]); show(i); "
                        f"i = 0; {name}[i] += ++i; show({name}[0]); show({name}[1]); }}")
        elif k < 0.9:
            body.append(f"if ({value(2)}) {{ {t} fresh[3] = {{{r.randrange(50)}}}; "
                        f"fresh[{r.randrange(3)}] += {r.randrange(50)}; show(total(fresh, 3)); }}")
        else:
            body.append(f"show({value(3)});")
        if r.random() < 0.4:
            body.append(f"show({place()});")
    for name, n in arrays:
        body.append(f"show(total({name}, {n}));")
    body.append(f"show(total(&m[0][0], {rows * cols}));")
    body.append("show(x0); show(x1); show(x2); show(*p);")
    for name, ty, n in globals_:
        body.append(f"for (int i = 0; i < {n}; i++) show({name}[i]);")
    code += ["int main() {"] + ["    " + b for b in body] + [f"    return {r.randrange(200)};", "}"]
    return HEAD + PRINT + "\n".join(code) + "\n"


# floating point: results are printed as bit patterns, so one wrong bit shows.
# Which NaN comes out differs between processors, so every NaN prints alike.
FLOATS = """void bd(double d) { if (d != d) { show(77); return; } show(*reinterpret_cast<long *>(&d)); }
void bf(float f) { if (f != f) { show(78); return; } show(*reinterpret_cast<unsigned *>(&f)); }
long sl(double d) { if (!(d > -1e18 && d < 1e18)) return 7; return static_cast<long>(d); }
int si(double d) { if (!(d > -2e9 && d < 2e9)) return 7; return static_cast<int>(d); }
unsigned su(double d) { if (!(d > -0.9 && d < 4e9)) return 7; return static_cast<unsigned>(d); }
unsigned long sul(double d) { if (!(d > -0.9 && d < 1.8e19)) return 7; return static_cast<unsigned long>(d); }
"""
FLOAT_TYPES = ["float", "double"]
WHOLE_TYPES = ["int", "long", "unsigned", "unsigned long", "int8_t", "uint16_t", "char", "bool"]


def float_literal(r):
    k = r.random()
    if k < 0.3:
        return r.choice(["0.0", "1.0", "0.5f", "2.0f", ".1", ".1f", "3.", "100.0", "1e10", "1e-10", "1e38f", "1e308",
                         "4.9e-324", "1.4e-45f", "2.2250738585072014e-308", "1.17549435e-38f", "16777217.0f",
                         "9007199254740993.0", "4294967295.0", "9223372036854775808.0", "0.1", "1'000.5"])
    digits = "".join(r.choice("0123456789") for _ in range(r.randrange(1, 25)))
    cut = r.randrange(0, len(digits) + 1)
    text = (digits[:cut] or "0") + "." + digits[cut:]
    single = r.random() < 0.4
    if r.random() < 0.5:
        text += f"e{r.randrange(-30, 12) if single else r.randrange(-330, 280)}"
    return text + ("f" if single else "")


def float_expr(r, names, depth):
    if depth <= 0 or r.random() < 0.25:
        k = r.random()
        if names and k < 0.65:
            return r.choice(names)
        if k < 0.85:
            return float_literal(r)
        return str(r.choice([0, 1, 2, 3, 7, 100, 16777217, 4294967295, -1, -9]))
    k = r.random()
    if k < 0.08:
        return f"(-({float_expr(r, names, depth - 1)}))"
    if k < 0.18:
        return f"static_cast<{r.choice(FLOAT_TYPES)}>({float_expr(r, names, depth - 1)})"
    if k < 0.28:
        return f"{r.choice(['sl', 'si', 'su', 'sul'])}({float_expr(r, names, depth - 1)})"
    if k < 0.34:
        return f"(({float_expr(r, names, depth - 1)}) ? ({float_expr(r, names, depth - 1)}) : ({float_expr(r, names, depth - 1)}))"
    a, b = float_expr(r, names, depth - 1), float_expr(r, names, depth - 1)
    op = r.choice(["+", "-", "*", "/", "+", "*", "==", "!=", "<", ">", "<=", ">=", "&&", "||"])
    if op == "/":
        # a whole number over zero is undefined; over a float zero it is not
        return f"(static_cast<double>({a}) / ({b}))"
    return f"(({a}) {op} ({b}))"


def float_program(seed):
    r = random.Random(seed)
    code = ["double gd[4] = {1.5, -0.0, 1e300};", "float gf[5] = {0.1f, 3, -2.5f};", "const double CD = 1.0 / 3.0;",
            "const float CF = 10 / 4.0f;",
            "double mix(double a, float b, int c, unsigned long d) { return a * b + c - d; }",
            "float half(float &x) { x /= 2; return x; }"]
    names = ["CD", "CF", "gd[0]", "gd[1]", "gd[2]", "gd[3]", "gf[0]", "gf[1]", "gf[2]", "gf[4]"]
    body, floats, wholes = [], [], []
    for v in range(r.randrange(3, 8)):
        t = r.choice(FLOAT_TYPES + FLOAT_TYPES + WHOLE_TYPES)
        n = f"v{v}"
        value = float_expr(r, names, 2)
        if t not in FLOAT_TYPES:
            if t != "bool":
                value = f"{r.choice(['si', 'sl'])}({value})"
            wholes.append(n)
        else:
            floats.append((n, t))
        body.append(f"    {t} {n} = {value};")
        names.append(n)
    if not floats:
        body.append("    double w = 2.5;")
        floats.append(("w", "double"))
        names.append("w")

    def show_one(n, t):
        return f"b{t[0]}({n});"

    for _ in range(r.randrange(4, 16)):
        k = r.random()
        n, t = r.choice(floats)
        if k < 0.35:
            body.append(f"    {n} {r.choice(['=', '+=', '-=', '*=', '/='])} {float_expr(r, names, 3)}; {show_one(n, t)}")
        elif k < 0.45:
            body.append(f"    {show_one(n + r.choice(['++', '--']), t)} {show_one(n, t)}")
        elif k < 0.55:
            body.append(f"    {show_one(r.choice(['++', '--']) + n, t)}")
        elif k < 0.65 and wholes:
            w = r.choice(wholes)
            body.append(f"    {w} {r.choice(['=', '+=', '-=', '*='])} {r.choice(['si', 'sl'])}({float_expr(r, names, 2)}); show({w});")
        elif k < 0.75:
            body.append(f"    if ({float_expr(r, names, 2)} {r.choice(['<', '>', '<=', '>=', '==', '!='])} {float_expr(r, names, 2)}) show(1); else show(0);")
        elif k < 0.8:
            body.append(f"    {{ int i = 0; while (i < 6 && !({n} {r.choice(['<', '>='])} {float_literal(r)})) {{ i++; {n} += {float_literal(r)}; }} show(i); }}")
        elif k < 0.85:
            body.append(f"    {{ double m = mix({float_expr(r, names, 2)}, {float_expr(r, names, 2)}, si({float_expr(r, names, 1)}), sul({float_expr(r, names, 1)})); bd(m); }}")
        elif k < 0.9:
            body.append(f"    {{ float x = {float_expr(r, names, 2)}; bf(half(x)); bf(x); float *p = &x; *p += {float_expr(r, names, 1)}; bf(x); }}")
        else:
            slot = r.choice(["gd[0]", "gd[1]", "gd[3]", "gf[1]", "gf[3]"])
            body.append(f"    {slot} {r.choice(['=', '+=', '*='])} {float_expr(r, names, 2)}; {show_one(slot, 'double' if slot[1] == 'd' else 'float')}")
    for n, t in floats:
        body.append("    " + show_one(n, t))
    for n in wholes:
        body.append(f"    show({n});")
    code += ["int main() {"] + body + [f"    return {r.randrange(200)};", "}"]
    return HEAD + PRINT + FLOATS + "\n".join(code) + "\n"


def literal_program(seed):
    """Literals at and beside the points where rounding turns."""
    r = random.Random(seed)
    decimal.getcontext().prec = 1200
    body = []
    for _ in range(60):
        single = r.random() < 0.5
        if single:
            word = r.randrange(0, 0x7F7FFFFF) if r.random() < 0.8 else r.randrange(0, 0x01000000)
            a, b = (struct.unpack("<f", struct.pack("<I", w))[0] for w in (word, word + 1))
        else:
            word = r.randrange(0, 0x7FEFFFFFFFFFFFFF) if r.random() < 0.8 else r.randrange(0, 0x0020000000000000)
            a, b = (struct.unpack("<d", struct.pack("<Q", w))[0] for w in (word, word + 1))
        mid = (decimal.Decimal(a) + decimal.Decimal(b)) / 2
        digits, exponent = mid.as_tuple().digits, mid.as_tuple().exponent
        number = int("".join(map(str, digits)))
        number, exponent = number * 100000 + r.choice([0, 0, 1, -1]), exponent - 5
        if r.random() < 0.25:
            text = str(number)
            keep = r.randrange(1, 22)
            number, exponent = int(text[:keep]), exponent + max(0, len(text) - keep)
        text = f"{number}.e{exponent}" if r.random() < 0.3 else f"{number}e{exponent}"
        body.append(f"    b{'f' if single else 'd'}({text}{'f' if single else ''});")
    return HEAD + PRINT + FLOATS + "int main() {\n" + "\n".join(body) + "\n    return 0;\n}\n"


def main():
    for name, code in HAND.items():
        both(name, HEAD + PRINT + code)
    for name, code in REFUSED.items():
        src, out, r = convert(name, code)
        if r.returncode != 1 or os.path.exists(out) or b"halt!" not in r.stderr:
            fail("refuse " + name, f"rc={r.returncode} wrote={os.path.exists(out)} {r.stderr.decode()[:300]}")
    for seed in range(1, RANDOM + 1):
        both(f"random{seed}", program(seed))
    for seed in range(1, RANDOM + 1):
        both(f"memory{seed}", memory_program(seed))
    for seed in range(1, RANDOM + 1):
        both(f"float{seed}", float_program(seed))
    for seed in range(1, RANDOM // 10 + 2):
        both(f"literal{seed}", literal_program(seed))
    print(f"CPP {'OK' if BAD == 0 else 'FAILED'} bad={BAD} ({len(HAND)} hand-written, {len(REFUSED)} refused, {RANDOM}+{RANDOM}+{RANDOM} random and {RANDOM // 10 + 1} literal)")
    sys.exit(1 if BAD else 0)


if __name__ == "__main__":
    main()
