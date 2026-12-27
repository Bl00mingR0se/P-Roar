/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stddef.h>
struct huge { int v[200]; };
struct packed1 { char c; int i; long l; } __attribute__((packed));
struct packed2 { char c; int i; } __attribute__((aligned(16)));
#pragma pack(push, 2)
struct packed3 { char c; int i; long l; };
#pragma pack(pop)
struct after { char c; int i; };
struct ops { int (*f)(int); int k; };
static int dbl(int x) { return x * 2; }
static int neg(int x) { return -x; }
static int (*pick(int which))(int) { return which ? dbl : neg; }
static struct ops table[] = {{dbl, 1}, {neg, 2}};
int arr[10] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9};
int *mid = &arr[5], *end = arr + 10;
struct { int a; int b[4]; } gs = {1, {2, 3, 4, 5}};
int *gsb = &gs.b[2];
char *names = "x" "y\tz" "\x41\102";
static long big_frame(int n) {
  char a[70000]; long b[3000]; int c;
  for (int i = 0; i < 70000; i += 7) a[i] = i % 100;
  for (int i = 0; i < 3000; i++) b[i] = i * n;
  c = a[69993] + b[2999] % 1000;
  return c;
}
static int many_locals(void) {
  long a0=0,a1=1,a2=2,a3=3,a4=4,a5=5,a6=6,a7=7,a8=8,a9=9,b0=10,b1=11,b2=12,b3=13,b4=14,b5=15,b6=16,b7=17,b8=18,b9=19;
  int c0=20,c1=21,c2=22,c3=23,c4=24,c5=25,c6=26,c7=27,c8=28,c9=29,d0=30,d1=31,d2=32,d3=33,d4=34,d5=35,d6=36,d7=37,d8=38,d9=39;
  short e0=40,e1=41,e2=42,e3=43; char f0=44,f1=45,f2=46,f3=47;
  return a0+a1+a2+a3+a4+a5+a6+a7+a8+a9+b0+b1+b2+b3+b4+b5+b6+b7+b8+b9+c0+c1+c2+c3+c4+c5+c6+c7+c8+c9+d0+d1+d2+d3+d4+d5+d6+d7+d8+d9+e0+e1+e2+e3+f0+f1+f2+f3 + (d9 * a9) + (f3 - e0);
}
int main(void) {
  struct huge h = {{1, 2, 3}}; struct huge h2; h2 = h; h2.v[199] = 7; h = h2; print_num(h.v[0] + h.v[2] * 10 + h.v[199] * 100 + h.v[100]);
  print_num(sizeof(struct packed1)); print_num(offsetof(struct packed1, l)); print_num(sizeof(struct packed2)); print_num(sizeof(struct packed3)); print_num(offsetof(struct packed3, l)); print_num(sizeof(struct after));
  struct packed1 p1 = {'a', 123456, -7}; print_num(p1.i + p1.l);
  _Alignas(16) char al[3]; print_num((unsigned long)al % 16);
  print_num(pick(1)(21)); print_num(pick(0)(21)); print_num((*pick(1))(5));
  for (int i = 0; i < 2; i++) print_num(table[i].f(table[i].k + 10));
  struct ops *op = table; print_num((op++)->k); print_num(op->k); print_num((++op, op - table));
  print_num(*mid); print_num(end - arr); print_num(*gsb); print_num(mid[-2]);
  print_str(names); print_str("\n");
  print_num(big_frame(3)); print_num(many_locals());
  int a[5] = {1, 2, 3, 4, 5}; int i = 0; a[i++] += 10; a[++i] *= 3; print_num(a[0] * 100 + a[1] * 10 + a[2] + i * 1000);
  int *q = a; *q++ += 1; q += 2; *q-- -= 1; print_num(a[0] + a[3] * 100 + (q - a) * 10000);
  struct after s = {1, 2}; struct after t = {3, 4}; struct after u = (a[0] > 5) ? s : t; print_num(u.c * 10 + u.i);
  struct after *ps = &s; ps->i += 5; ps->c++; print_num(s.i * 10 + s.c); print_num(ps->i++); print_num(--ps->i);
  signed char sc = -100; unsigned char uc = 200; print_num(sc + uc); print_num(sc < uc); print_num((signed char)uc); print_num((unsigned char)sc); print_num(sc * uc); print_num(uc << 4); print_num(sc >> 2);
  long lv = -5; int iv = 3; unsigned uv = 7; print_num(lv / iv); print_num(lv % iv); print_num(lv / uv); print_num(iv - uv > 0); print_num(lv < uv);
  unsigned long x = 0x8000000000000000UL; print_num(x >> 63); print_num(x / 3 > 0); print_num((long)x < 0); print_num(x > 1);
  switch (lv) { case -5: print_str("neg5\n"); break; default: print_str("bad\n"); }
  switch ((unsigned char)uc) { case 200: print_str("u200\n"); break; default: print_str("bad\n"); }
  return 0;
}
