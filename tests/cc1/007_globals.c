/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stdint.h>
struct pt { int x, y; const char *name; };
static const char *const names[] = {"zero", "one", "two", "three"};
int primes[] = {2, 3, 5, 7, 11, 13};
char msg[] = "global text";
char *mp = msg + 7;
int *pp = &primes[2];
long addr_calc = sizeof(primes) / sizeof(primes[0]);
struct pt pts[] = {{1, 2, "a"}, {.y = 5, .name = "bee"}, [3] = {7, 8}};
struct pt *first = &pts[0];
int zeros[100];
int partial[10] = {1, [5] = 6, 7};
static int counter;
int tentative;
int tentative = 4;
int8_t i8 = -1; uint16_t u16 = 65535; long big = -123456789012345L; unsigned long ub = 0xfedcba9876543210UL;
static const int table[4][3] = {{1}, {2, 3}, {4, 5, 6}};
char strs[3][6] = {"ab", "cde", "fghij"};
struct { short s; char c[3]; long l; } mix = {-2, "xy", 99};
union { long l; char c[8]; } un = {.c = "hi"};
static int (*const fns[])(int) = {0};
static int next_id(void) { static int id = 100; return ++id; }
const struct pt origin = {0, 0, "origin"};
int main(void) {
  for (int i = 0; i < 4; i++) { print_str(names[i]); print_str(" "); }
  print_str("\n");
  for (unsigned i = 0; i < sizeof primes / sizeof *primes; i++) print_num(primes[i]);
  print_str(msg); print_str("|"); print_str(mp); print_str("\n");
  print_num(*pp); print_num(addr_calc); print_num(sizeof msg);
  for (int i = 0; i < 4; i++) { print_num(pts[i].x * 100 + pts[i].y); print_str(pts[i].name ? pts[i].name : "-"); print_str("\n"); }
  print_num(first->y); print_num(sizeof pts / sizeof pts[0]);
  print_num(zeros[99]); for (int i = 0; i < 10; i++) print_num(partial[i]);
  counter += 5; print_num(counter); print_num(tentative);
  print_num(i8); print_num(u16); print_num(big); print_num(ub >> 32); print_num(ub & 0xffffffff);
  for (int i = 0; i < 4; i++) print_num(table[i][0] * 100 + table[i][1] * 10 + table[i][2]);
  print_str(strs[0]); print_str(strs[1]); print_str(strs[2]); print_str("\n"); print_num(sizeof strs);
  print_num(mix.s); print_str(mix.c); print_num(mix.l); print_str(un.c); print_str("\n");
  print_num(fns[0] == 0);
  print_num(next_id()); print_num(next_id()); print_num(next_id());
  print_str(origin.name); print_str("\n");
  static char buf[64] = "buffer"; buf[0] = 'B'; print_str(buf); print_str("\n");
  return 0;
}
