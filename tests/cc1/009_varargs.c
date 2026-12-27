/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stdarg.h>
struct s3 { long a, b, c; };
struct s2 { int a, b; };
static long sum(int n, ...) { va_list ap; va_start(ap, n); long s = 0; for (int i = 0; i < n; i++) s = s * 10 + va_arg(ap, int); va_end(ap); return s; }
static long vsum(int n, va_list ap) { long s = 0; for (int i = 0; i < n; i++) s += va_arg(ap, long); return s; }
static long fwd(int n, ...) { va_list ap, cp; va_start(ap, n); va_copy(cp, ap); long a = vsum(n, ap); long b = vsum(n, cp); va_end(ap); va_end(cp); return a * 1000 + b; }
static void fmt(const char *f, ...) {
  va_list ap; va_start(ap, f);
  for (; *f; f++) {
    if (*f != '%') { sys_write(1, f, 1); continue; }
    switch (*++f) {
    case 'd': print_num(va_arg(ap, int)); break;
    case 'l': print_num(va_arg(ap, long)); break;
    case 's': print_str(va_arg(ap, char *)); break;
    case 'c': { char c = va_arg(ap, int); sys_write(1, &c, 1); break; }
    case 'u': print_num(va_arg(ap, unsigned)); break;
    case 'p': { struct s2 p = va_arg(ap, struct s2); print_num(p.a * 10 + p.b); break; }
    case 't': { struct s3 t = va_arg(ap, struct s3); print_num(t.a + t.b * 10 + t.c * 100); break; }
    }
  }
  va_end(ap);
}
static long after(int a, int b, int c, int d, int e, int f, int g, int h, int i, ...) { va_list ap; va_start(ap, i); long x = va_arg(ap, int); long y = va_arg(ap, long); va_end(ap); return a + h + i * 100 + x * 1000 + y * 100000; }
int main(void) {
  print_num(sum(3, 1, 2, 3));
  print_num(sum(10, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0));
  print_num(fwd(9, 1L, 2L, 3L, 4L, 5L, 6L, 7L, 8L, 9L));
  char ch = 'x'; short sh = -3; unsigned char uc = 200;
  struct s2 p = {4, 2}; struct s3 t = {1, 2, 3};
  fmt("a=%d b=%l s=%s c=%c sh=%d uc=%d u=%u\n", 5, 1234567890123L, "str", ch, sh, uc, 4000000000u);
  fmt("%p%t%d%d%d%d%d%p%t\n", p, t, 1, 2, 3, 4, 5, p, t);
  print_num(after(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11L));
  return 0;
}
