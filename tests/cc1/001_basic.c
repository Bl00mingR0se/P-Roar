/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
int main(void) {
  print_str("hello\n");
  int a = 6, b = 7;
  print_num(a * b);
  print_num(a - b);
  print_num((a - b) / 2);
  print_num((a - b) % 2);
  unsigned int u = a - b;
  print_num(u);
  print_num(u / 3);
  long l = -1;
  print_num(l);
  return a + b;
}
