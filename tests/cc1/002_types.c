/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
static char sc_f(int x) { return x; }
static unsigned char uc_f(int x) { return x; }
static short sh_f(int x) { return x; }
static unsigned short us_f(int x) { return x; }
static int in_f(long x) { return x; }
static unsigned ui_f(long x) { return x; }
static _Bool bo_f(long x) { return x; }
int main(void) {
  char c = 200; signed char s = 200; unsigned char uc = 300; short h = 70000; unsigned short uh = 70000;
  print_num(c); print_num(s); print_num(uc); print_num(h); print_num(uh);
  print_num(sc_f(511)); print_num(uc_f(-1)); print_num(sh_f(98304)); print_num(us_f(-2));
  print_num(in_f(0x100000005L)); print_num(ui_f(-1)); print_num(bo_f(256)); print_num(bo_f(0));
  int i = 2147483647; i = i + 1; print_num(i);
  unsigned u = 0; u = u - 1; print_num(u); print_num(u > 0); print_num(u >> 28);
  int n = -16; print_num(n >> 2); print_num((unsigned)n >> 2); print_num(n << 1);
  long big = 1L << 40; print_num(big); print_num(big >> 38); print_num(-big / 3); print_num(-big % 7);
  unsigned long ul = -1UL; print_num(ul / 10); print_num(ul % 10); print_num(ul > 1);
  print_num(-1 < 0); print_num(-1 < 0u); print_num(-1L < 0u); print_num((char)-1 < 0); print_num((signed char)-1 < 0);
  int x = 5; x += 10; x -= 3; x *= 4; x /= 5; x %= 7; x <<= 4; x >>= 2; x &= 13; x |= 66; x ^= 255; print_num(x);
  c = 10; c += 250; print_num(c); s = 100; s += 100; print_num(s); uc = 5; uc -= 10; print_num(uc);
  h = 32767; h++; print_num(h); uh = 0; uh--; print_num(uh);
  int k = 7; print_num(k++); print_num(k); print_num(++k); print_num(k--); print_num(--k);
  print_num(!k); print_num(!!k); print_num(~k); print_num(-k); print_num(+k);
  print_num(sizeof(char) + sizeof(short)*10 + sizeof(int)*100 + sizeof(long)*1000 + sizeof(long long)*10000);
  print_num(sizeof 'a'); print_num(sizeof("abc")); print_num(sizeof(int[10])); print_num(sizeof(void *));
  print_num(0x7fffffff + 1u); print_num(0xffffffff); print_num(017); print_num(0b101); print_num('A'); print_num('\x41'); print_num('\101'); print_num('\n');
  print_num(100 / -7); print_num(100 % -7); print_num(-100 / 7); print_num(-100 % 7);
  print_num((int)3000000000u); print_num((long)(int)3000000000u); print_num((unsigned long)-1);
  return 0;
}
