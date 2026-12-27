/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
static int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }
static int classify(int c) {
  switch (c) {
  case 0: return 1;
  case 1: case 2: return 2;
  case 3 ... 10: return 3;
  case -5: return 4;
  default: return 9;
  case 100: break;
  }
  return 100;
}
static int usw(unsigned v) { switch (v) { case 0xfffffffe ... 0xffffffff: return 1; case 0: return 2; } return 3; }
static int duff(int count) {
  int to = 0; int n = (count + 7) / 8;
  switch (count % 8) {
  case 0: do { to++;
  case 7: to++;
  case 6: to++;
  case 5: to++;
  case 4: to++;
  case 3: to++;
  case 2: to++;
  case 1: to++; } while (--n > 0);
  }
  return to;
}
static int side = 0;
static int bump(int v) { side = side * 10 + v; return v; }
int main(void) {
  print_num(fib(15));
  for (int i = -6; i <= 11; i++) print_num(classify(i));
  print_num(classify(100));
  print_num(usw(-1)); print_num(usw(-2)); print_num(usw(0)); print_num(usw(5));
  print_num(duff(13)); print_num(duff(16));
  int i = 0, s = 0; while (i < 20) { i++; if (i % 3 == 0) continue; if (i > 15) break; s += i; } print_num(s);
  s = 0; do { s += 2; } while (s < 11); print_num(s);
  s = 0; for (;;) { if (++s == 9) break; } print_num(s);
  int r = 0; if (s > 3 && s < 10) r = 1; else if (s == 100) r = 2; else r = 3; print_num(r);
  print_num(bump(0) && bump(1)); print_num(bump(2) || bump(3)); print_num(bump(4) && bump(5)); print_num(side);
  int k = 0; again: k++; if (k < 5) goto again; print_num(k);
  for (int a = 0; a < 3; a++) { for (int b = 0; b < 3; b++) { if (b == 2) goto out; s += b; } } out: print_num(s);
  print_num(s > 10 ? s : -s); print_num(s ?: 5); print_num(0 ?: 5);
  int t = (side = 3, side + 1); print_num(t);
  print_num(({ int z = 4; z * z; }));
  return 0;
}
