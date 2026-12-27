/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include "008_multi.h"
int shared = 5;
extern int other;
static int hidden(void) { return 1; }
static const char *tag = "from-a";
int apply(op_t f, int a, int b) { return f(a, b); }
int main(void) {
  print_num(add(2, 3)); print_num(apply(add, 10, 20)); print_num(apply(sub, 10, 20));
  print_num(other); bump_other(); print_num(other); print_num(shared);
  print_num(hidden()); print_num(b_hidden());
  print_str(tag); print_str(b_tag()); print_str("\n");
  op_t ops[3] = {add, sub, mul}; for (int i = 0; i < 3; i++) print_num(ops[i](7, 3));
  struct vec v = scale((struct vec){1, 2, 3}, 4); print_num(v.x + v.y * 10 + v.z * 100);
  print_num(ops_table[1].fn(100, 1)); print_str(ops_table[0].name); print_str("\n");
  print_num(fact(10));
  return 0;
}
