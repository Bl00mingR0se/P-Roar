/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
struct pair { int x, y; };
struct three { long a, b, c; };
struct wide { long a; long b; };
static long many(int a, int b, int c, int d, int e, int f, int g, int h, int i, int j, int k, int l) {
  return a + b*2 + c*3 + d*4 + e*5 + f*6 + g*7 + h*8 + i*9 + j*10 + k*11 + l*12;
}
static long mixed(char a, short b, int c, long d, unsigned char e, unsigned short f, unsigned g, _Bool h, char i, short j, int k, long l) {
  print_num(a); print_num(b); print_num(c); print_num(d); print_num(e); print_num(f); print_num(g); print_num(h); print_num(i); print_num(j); print_num(k); print_num(l);
  return a + b + c + d + e + f + g + h + i + j + k + l;
}
static long structs(int a, int b, int c, int d, int e, int f, int g, struct pair p, struct wide w, int z, struct three t, struct pair q) {
  return a + b + c + d + e + f + g + p.x + p.y * 10 + w.a * 100 + w.b * 1000 + z * 10000 + t.a + t.b + t.c + q.x * 100000 + q.y * 1000000;
}
static long wide7(long a, long b, long c, long d, long e, long f, long g, struct wide w, long h) {
  return a + b + c + d + e + f + g + w.a * 100 + w.b * 1000 + h * 10000;
}
static int nine(int a, int b, int c, int d, int e, int f, int g, int h, int i) { return i * 100 + h * 10 + a; }
static int inc(int x) { return x + 1; }
int main(void) {
  print_num(many(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12));
  print_num(mixed(-1, -2, -3, -4, 250, 65530, 4000000000u, 1, -5, -6, -7, -8));
  struct pair p = {1, 2}, q = {5, 6}; struct wide w = {3, 4}; struct three t = {10, 20, 30};
  print_num(structs(1, 2, 3, 4, 5, 6, 7, p, w, 8, t, q));
  print_num(wide7(1, 2, 3, 4, 5, 6, 7, w, 9));
  print_num(nine(inc(1), inc(2), inc(3), inc(4), inc(5), inc(6), inc(7), inc(inc(8)), inc(inc(inc(9)))));
  print_num(many(inc(1), many(1,1,1,1,1,1,1,1,1,1,1,1), 3, 4, 5, 6, 7, 8, inc(9), 10, 11, many(0,0,0,0,0,0,0,0,0,0,0,inc(1))));
  return 0;
}
