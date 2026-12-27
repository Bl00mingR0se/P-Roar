/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* Callee half. */
#include <stdarg.h>
#include "abi.h"
double abi_many_d(double a, double b, double c, double d, double e, double f, double g, double h, double i, double j) {
  return a + 2 * b + 3 * c + 4 * d + 5 * e + 6 * f + 7 * g + 8 * h + 9 * i + 10 * j;
}
float abi_many_f(float a, float b, float c, float d, float e, float f, float g, float h, float i, float j) {
  return a + 2 * b + 3 * c + 4 * d + 5 * e + 6 * f + 7 * g + 8 * h + 9 * i + 10 * j;
}
double abi_interleave(int a, double b, int c, float d, int e, double f, int g, float h, int i, double j, int k, double l, int m, float n, int o, double p, int q, float r, int s, double t) {
  double x = a; x = x * 3 + b; x = x * 3 + c; x = x * 3 + d; x = x * 3 + e; x = x * 3 + f; x = x * 3 + g; x = x * 3 + h;
  x = x * 3 + i; x = x * 3 + j; x = x * 3 + k; x = x * 3 + l; x = x * 3 + m; x = x * 3 + n; x = x * 3 + o; x = x * 3 + p;
  x = x * 3 + q; x = x * 3 + r; x = x * 3 + s; return x * 3 + t;
}
double abi_mixed(int a, double b, float c, long d) { return a * 1000.0 + b * 100 + c * 10 + d; }
float abi_float_ret(float a) { return a / 3; }
int abi_int_ret(double a, float b) { return (int)(a * b); }
double abi_sum(int n, ...) {
  va_list ap; va_start(ap, n);
  double s = 0;
  for (int i = 0; i < n; i++) s = s * 2 + va_arg(ap, double);
  va_end(ap);
  return s;
}
double abi_kinds(const char *kinds, ...) {
  va_list ap, copy; va_start(ap, kinds); va_copy(copy, ap);
  double s = 0;
  for (int i = 0; kinds[i]; i++) {
    if (kinds[i] == 'd') s = s * 3 + va_arg(copy, double);
    else if (kinds[i] == 'i') s = s * 3 + va_arg(copy, int);
    else s = s * 3 + *va_arg(copy, const char *);
  }
  va_end(copy); va_end(ap);
  return s;
}
double abi_struct(struct mixed x, double y, struct mixed z) { return x.a * 100 + x.b * 10 + y + z.a + z.b; }
