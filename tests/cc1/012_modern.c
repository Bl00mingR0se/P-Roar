/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stdbool.h>
#include <stdint.h>
struct P { int x, y; };
struct L { struct P a, b; int n[3]; };
#define typename(x) _Generic((x), int: 1, long: 2, unsigned long: 3, char *: 4, default: 5)
static int sum(int *p, int n) { int s = 0; while (n--) s += p[n]; return s; }
static int sp(const struct P *p) { return p->x * 10 + p->y; }
static struct P mk(int x) { return (struct P){x, x + 1}; }
int main(void) {
  print_num(sum((int[]){1, 2, 3, 4}, 4));
  print_num(sp(&(struct P){.y = 2, .x = 1}));
  struct L l = {.b = {5, 6}, .n[1] = 7, .a.y = 2};
  print_num(sp(&l.a)); print_num(sp(&l.b)); print_num(l.n[0] + l.n[1] * 10 + l.n[2] * 100);
  struct L m = l; m.a = mk(3); print_num(sp(&m.a)); print_num(sp(&l.a));
  __typeof__(l.n[0]) t = 5; typeof(struct P) u = mk(t); print_num(sp(&u));
  int i = 0; long j = 0; unsigned long k = 0; char *s = 0; short h = 0;
  print_num(typename(i) * 10000 + typename(j) * 1000 + typename(k) * 100 + typename(s) * 10 + typename(h));
  bool b = 3; print_num(b); print_num(sizeof b);
  uint64_t big = UINT64_C(1) << 63; print_num(big >> 60); print_num(INT32_MIN); print_num(INT64_MAX);
  int arr[] = {[2 ... 4] = 7, [0] = 1}; print_num(sizeof arr / sizeof arr[0]); print_num(sum(arr, 5));
  char text[8] = "abc"; print_num(sizeof text); print_num(text[3] + text[7]);
  char long_text[] = "a fairly long string initializer for a local array, over sixteen bytes";
  print_str(long_text); print_str("\n"); print_num(sizeof long_text);
  int zeroed[50] = {0}; print_num(sum(zeroed, 50));
  struct P parr[3] = {1, 2, 3, 4, 5}; print_num(sp(&parr[0]) + sp(&parr[1]) * 100 + sp(&parr[2]) * 10000);
  print_num(({ struct P q = mk(9); q; }).y);
  _Static_assert(sizeof(struct P) == 8, "size");
  print_num(_Alignof(struct L));
  return 0;
}
