/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
static int sum(const int *p, int n) { int s = 0; for (int i = 0; i < n; i++) s += p[i]; return s; }
static void fill(int *p, int n) { for (int i = 0; i < n; ++i) *p++ = i * i; }
static long diff(const char *a, const char *b) { return b - a; }
int g[10];
int m[4][5];
int main(void) {
  fill(g, 10);
  print_num(sum(g, 10));
  print_num(sum(g + 3, 4));
  int *p = g + 9; int *q = &g[2];
  print_num(p - q); print_num(q - p); print_num(p > q); print_num(*(p - 1)); print_num(p[-2]);
  for (int i = 0; i < 4; i++) for (int j = 0; j < 5; j++) m[i][j] = i * 10 + j;
  print_num(m[3][4]); print_num(*(*(m + 2) + 1)); print_num(sizeof(m)); print_num(sizeof(m[0]));
  int (*row)[5] = m + 1; print_num((*row)[3]); print_num(row[1][2]); print_num(&m[3][0] - &m[1][0]);
  char buf[16]; for (int i = 0; i < 16; i++) buf[i] = 'a' + i; print_num(diff(buf + 2, buf + 12));
  long arr[6] = {1, 2, 3, 4, 5, 6}; long *lp = arr; lp += 2; print_num(*lp); lp++; print_num(*lp++); print_num(*--lp);
  short sh[4] = {-1, -2, -3, -4}; unsigned short *us = (unsigned short *)sh; print_num(us[1]); print_num(sh[1]);
  int x = 0x01020304; unsigned char *bytes = (unsigned char *)&x; print_num(bytes[0] * 1000 + bytes[3]);
  int y = 10; int *py = &y; int **ppy = &py; **ppy += 5; print_num(y);
  int local[20]; for (int i = 0; i < 20; i++) local[i] = i; print_num(sum(local, 20)); print_num(*(local + 7)); print_num(7[local]);
  void *vp = local; vp = (char *)vp + 8; print_num(*(int *)vp);
  int idx = -1; print_num((local + 5)[idx]);
  unsigned uidx = 3; print_num(local[uidx]);
  return 0;
}
