/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* A runnable program built through the same flow, using psembly for floating point. */
long __syscall(long number, long a, long b, long c, long d, long e, long f);
int main(void) {
  volatile double third = 1.0 / 3.0;
  double sum = 0;
  for (int i = 0; i < 300; i++) sum += third;
  int ok = sum > 99.999 && sum < 100.001;
  __syscall(64, 1, (long)(ok ? "psembly ok\n" : "psembly BAD\n"), ok ? 11 : 12, 0, 0, 0);
  return ok ? 0 : 1;
}
void _start(void) { __syscall(94, main(), 0, 0, 0, 0, 0); }
