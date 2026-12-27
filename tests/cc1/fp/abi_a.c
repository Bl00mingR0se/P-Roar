/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* Caller half: every argument class of AAPCS64 that the compiler supports. */
#include "t.h"
#include <stdarg.h>
#include "abi.h"
static void bits_d(double d) { union { double d; long u; } v; v.d = d; print_num(v.u); }
double (*through_pointer)(int, double, float, long) = abi_mixed;
int main(void) {
  bits_d(abi_many_d(1.5, 2.5, 3.5, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5, 10.5));
  bits_d(abi_many_f(1.25f, 2, 3, 4, 5, 6, 7, 8, 9.25f, 10.75f));
  bits_d(abi_interleave(1, 2.5, 3, 4.5f, 5, 6.5, 7, 8.5f, 9, 10.5, 11, 12.5, 13, 14.5f, 15, 16.5, 17, 18.5f, 19, 20.5));
  bits_d(abi_mixed(3, 0.25, 0.5f, 7));
  bits_d(through_pointer(4, 1.25, 1.5f, 9));
  bits_d(abi_float_ret(2.5f));
  print_num(abi_int_ret(123.75, -5.5f));
  bits_d(abi_sum(3, 1.5, 2.5, 3.5));
  float f = 0.5f;
  bits_d(abi_sum(10, f, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0));
  bits_d(abi_kinds("idipdidddddddiiiiiiiid", 1, 2.5, 3, "x", 4.5, 5, 1., 2., 3., 4., 5., 6., 7., 6, 7, 8, 9, 10, 11, 12, 13, 14.5));
  struct mixed s = {3, 2.5};
  bits_d(abi_struct(s, 1.5, s));
  return 0;
}
