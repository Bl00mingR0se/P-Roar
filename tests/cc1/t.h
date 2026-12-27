/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#pragma once
#ifdef __PROAR__
static long sys_write(long fd, const void *buf, long n) { return __syscall(64, fd, buf, n); }
#else
static long sys_write(long fd, const void *buf, long n) {
  register long x8 __asm__("x8") = 64;
  register long x0 __asm__("x0") = fd;
  register long x1 __asm__("x1") = (long)buf;
  register long x2 __asm__("x2") = n;
  __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
  return x0;
}
__attribute__((weak)) void *memcpy(void *d, const void *s, unsigned long n) { char *a = d; const char *b = s; while (n--) *a++ = *b++; return d; }
__attribute__((weak)) void *memset(void *d, int c, unsigned long n) { char *a = d; while (n--) *a++ = c; return d; }
#endif
static void print_str(const char *s) { long n = 0; while (s[n]) n++; sys_write(1, s, n); }
static void print_num(long v) {
  char buf[32]; int i = 31; int neg = v < 0; unsigned long u = neg ? -(unsigned long)v : (unsigned long)v;
  buf[i] = '\n';
  do { buf[--i] = '0' + u % 10; u /= 10; } while (u);
  if (neg) buf[--i] = '-';
  sys_write(1, buf + i, 32 - i);
}
