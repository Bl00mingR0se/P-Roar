/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#include <stddef.h>
struct small { char a; short b; };
struct pair { int x, y; };
struct mid { long a; int b; char c; };
struct big { long v[5]; char name[12]; };
union u { int i; unsigned char b[4]; float *fp; };
typedef struct node { int val; struct node *next; } Node;
static struct small mk_small(int a, int b) { struct small s = {a, b}; return s; }
static struct pair mk_pair(int x, int y) { struct pair p; p.x = x; p.y = y; return p; }
static struct mid mk_mid(long a) { struct mid m = {a, (int)a * 2, 'q'}; return m; }
static struct big mk_big(long k) { struct big b; for (int i = 0; i < 5; i++) b.v[i] = k + i; for (int i = 0; i < 11; i++) b.name[i] = 'A' + i; b.name[11] = 0; return b; }
static int take_small(struct small s) { return s.a * 100 + s.b; }
static int take_pair(struct pair p, int z) { p.x += z; return p.x * 1000 + p.y; }
static long take_mid(struct mid m) { return m.a + m.b * 10 + m.c * 100; }
static long take_big(struct big b) { b.v[0] += 1000; long s = 0; for (int i = 0; i < 5; i++) s += b.v[i]; return s + b.name[10]; }
int main(void) {
  struct small s = mk_small(3, 1234); print_num(take_small(s)); print_num(sizeof s);
  struct pair p = mk_pair(5, 6); print_num(take_pair(p, 7)); print_num(p.x);
  struct mid m = mk_mid(21); print_num(take_mid(m)); print_num(sizeof m);
  struct big b = mk_big(100); print_num(take_big(b)); print_num(b.v[0]); print_str(b.name); print_str("\n");
  print_num(mk_pair(8, 9).y); print_num(mk_big(7).v[4]); print_str(mk_big(1).name); print_str("\n");
  struct big c; c = b; c.v[4] = 9; print_num(b.v[4]); print_num(c.v[4]); print_num(sizeof c);
  struct pair arr[3] = {{1, 2}, {3, 4}, {5, 6}}; struct pair *pp = arr; pp++; print_num(pp->x + pp->y); pp->y = 40; print_num(arr[1].y);
  union u u; u.i = 0x04030201; print_num(u.b[0] + u.b[1] * 10 + u.b[2] * 100 + u.b[3] * 1000); print_num(sizeof u);
  Node n3 = {3, 0}, n2 = {2, &n3}, n1 = {1, &n2};
  int acc = 0; for (Node *it = &n1; it; it = it->next) acc = acc * 10 + it->val; print_num(acc);
  print_num(offsetof(struct big, name)); print_num(offsetof(struct mid, c));
  struct { int k; struct { short a, b; } in; union { int q; char r[2]; }; } anon = {1, {2, 3}, {0x4142}};
  print_num(anon.k + anon.in.a * 10 + anon.in.b * 100); print_num(anon.q); print_num(anon.r[1]); print_num(sizeof anon);
  struct pair *ph = &p; (*ph).x++; ph->y -= 2; print_num(p.x); print_num(p.y);
  struct pair q = *ph; q.x = 77; print_num(p.x); print_num(q.x);
  struct mid marr[2] = {mk_mid(1), mk_mid(2)}; print_num(marr[1].a * 10 + marr[0].b);
  return 0;
}
