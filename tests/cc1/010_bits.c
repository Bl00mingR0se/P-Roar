/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stddef.h>
struct bf { unsigned a : 3; int b : 5; unsigned c : 8; int d : 16; long e : 40; _Bool f : 1; unsigned g : 31; char h; };
struct bf2 { int x : 4; int : 0; int y : 4; short z : 7; };
enum color { RED, GREEN = 5, BLUE, NEG = -3, LAST };
typedef enum { A1 = 1 << 0, A2 = 1 << 1, ALL = 0xffffffffu } flags_t;
struct bf gbf = {5, -3, 200, -1000, 123456789012L, 1, 99, 'z'};
int main(void) {
  print_num(sizeof(struct bf)); print_num(sizeof(struct bf2)); print_num(offsetof(struct bf, h));
  print_num(gbf.a); print_num(gbf.b); print_num(gbf.c); print_num(gbf.d); print_num(gbf.e); print_num(gbf.f); print_num(gbf.g); print_num(gbf.h);
  struct bf x = {0}; x.a = 9; x.b = 15; x.b++; x.c = 300; x.d = 40000; x.e = -1; x.f = 5; x.g = -1;
  print_num(x.a); print_num(x.b); print_num(x.c); print_num(x.d); print_num(x.e); print_num(x.f); print_num(x.g);
  x.a += 3; x.c--; x.d *= 3; print_num(x.a); print_num(x.c); print_num(x.d);
  print_num(x.a - 10 < 0); print_num(x.g - 1 < 0);
  struct bf2 y = {0}; y.x = 7; y.y = -8; y.z = 100; print_num(y.x); print_num(y.y); print_num(y.z);
  enum color c = BLUE; print_num(c); print_num(RED + GREEN + LAST); print_num(sizeof c); print_num(NEG < 0);
  flags_t f = A1 | A2; print_num(f); print_num(ALL > 0); print_num(sizeof(flags_t));
  print_num(__builtin_popcount(0xff00ff)); print_num(__builtin_popcountl(-1L)); print_num(__builtin_clz(1)); print_num(__builtin_ctz(8)); print_num(__builtin_clzl(1)); print_num(__builtin_ctzll(1L << 40));
  print_num(__builtin_bswap32(0x01020304)); print_num(__builtin_bswap16(0x0102)); print_num(__builtin_bswap64(0x0102030405060708UL) >> 32);
  print_num(__builtin_expect(3, 1)); print_num(__builtin_constant_p(5)); print_num(__builtin_constant_p(c));
  return 0;
}
