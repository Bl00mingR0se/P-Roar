/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
static void bits_d(double d) { union { double d; long u; } v; v.d = d; print_num(v.u); }
static void bits_f(float f) { union { float f; int u; } v; v.u = 0; v.f = f; print_num(v.u); }
static double g1 = 3.5, g2 = -0.1, g3 = 1e300, g4 = 4.9406564584124654e-324, g5 = .5, g6 = 7.;
static float h1 = 1.5f, h2 = 0.1, h3 = 16777217, h4 = -3.4028235e38f, h5 = 1.4e-45f;
static double g7 = 1.5f, g8 = 123456789012345678, g9 = -5;
static double table[4] = {1.0, 2.5, -1e-7, 6.02214076e23};
struct mix { int a; double d; float f; char c; };
static struct mix m0 = {7, 2.25, 1.25f, 'x'};
static void cmp(double a, double b) { print_num((a == b) + 10 * (a != b) + 100 * (a < b) + 1000 * (a <= b) + 10000 * (a > b) + 100000 * (a >= b)); }
static void cmpf(float a, float b) { print_num((a == b) + 10 * (a != b) + 100 * (a < b) + 1000 * (a <= b) + 10000 * (a > b) + 100000 * (a >= b)); }
int main(void) {
  volatile double zero = 0.0, one = 1.0, three = 3.0;
  volatile float fz = 0.0f, fo = 1.0f, ft = 3.0f;
  double nan = zero / zero, inf = one / zero, nz = -zero;
  float fnan = fz / fz, fnz = -fz;
  bits_d(g1); bits_d(g2); bits_d(g3); bits_d(g4); bits_d(g5); bits_d(g6); bits_d(g7); bits_d(g8); bits_d(g9);
  bits_f(h1); bits_f(h2); bits_f(h3); bits_f(h4); bits_f(h5);
  for (int i = 0; i < 4; i++) bits_d(table[i]);
  bits_d(m0.d); bits_f(m0.f); print_num(m0.a + m0.c);
  bits_d(one / three); bits_d(one + three * 0.1); bits_d(three - 0.3); bits_d(-three); bits_d(+three); bits_d(inf); bits_d(-inf);
  bits_f(fo / ft); bits_f(fo + ft * 0.1f); bits_f(ft - 0.3f); bits_f(-ft);
  bits_d(ft * 0.1); bits_f(ft * 0.1); bits_f(ft * 0.1f); bits_d(fo / ft);
  cmp(one, three); cmp(three, one); cmp(one, one); cmp(nan, one); cmp(one, nan); cmp(zero, nz);
  cmpf(fo, ft); cmpf(ft, fo); cmpf(fo, fo); cmpf(fnan, fo); cmpf(fz, fnz);
  print_num(!zero); print_num(!nz); print_num(!nan); print_num(!one); print_num(!fnz);
  print_num(zero ? 1 : 2); print_num(nz ? 1 : 2); print_num(nan ? 1 : 2); print_num(fo ? 1 : 2);
  print_num((nz && one) + 2 * (nan || zero));
  if (fnz) print_num(111); else print_num(222);
  _Bool b1 = 0.5, b2 = -0.0, b3 = nan; print_num(b1 + 10 * b2 + 100 * b3);
  print_num((int)3.9); print_num((int)-3.9); print_num((long)1e18); print_num((char)65.7); print_num((short)-1234.5);
  print_num((unsigned)4e9); print_num((unsigned long)1e19); print_num((unsigned char)200.9);
  volatile double big = 1e30; print_num((int)big); print_num((long)big); print_num((unsigned)big);
  volatile double neg = -1e30; print_num((int)neg); print_num((long)neg);
  volatile long L = 9007199254740993L; volatile unsigned long U = 18446744073709551615UL;
  volatile int I = -7; volatile unsigned int UI = 4000000000u; volatile char C = 200; volatile signed char SC = -100;
  bits_d(L); bits_d(U); bits_d(I); bits_d(UI); bits_d(C); bits_d(SC);
  bits_f(L); bits_f(U); bits_f(I); bits_f(UI);
  volatile long H = 0x4000004000000001L; bits_f(H); bits_d((double)(float)H);
  double a = 10; a += 3; bits_d(a); a -= 0.5; bits_d(a); a *= 2; bits_d(a); a /= 7; bits_d(a);
  int i = 10; i += 2.7; print_num(i); i *= 1.5; print_num(i); i -= 0.5f; print_num(i);
  double x = 1.5; bits_d(x++); bits_d(x); bits_d(++x); bits_d(x--); bits_d(--x);
  float y = 1.5f; bits_f(y++); bits_f(y); bits_f(--y);
  double arr[8]; for (int k = 0; k < 8; k++) arr[k] = k / 7.0;
  double sum = 0; for (double *p = arr; p < arr + 8; p++) sum += *p; bits_d(sum);
  struct mix m = m0; m.d += m.f; m.f *= 3; bits_d(m.d); bits_f(m.f);
  double loop = 0; while (loop < 10.0) loop += 0.3; bits_d(loop);
  for (float q = 3.0f; q; q -= 1.0f) bits_f(q);
  double t = I > 0 ? 1 : 2.5; bits_d(t); bits_d(nan ?: 4.0); bits_d(zero ?: 4.0);
  static double sl = 2.5; sl *= 2; bits_d(sl);
  print_num(sizeof(1.0f) + 10 * sizeof(1.0) + 100 * sizeof(fo + fo) + 1000 * sizeof(fo + one));
  return 0;
}
