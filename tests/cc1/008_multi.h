/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#ifndef MULTI_H
#define MULTI_H
typedef int (*op_t)(int, int);
struct vec { int x, y, z; };
struct opdef { const char *name; op_t fn; };
int add(int a, int b);
int sub(int, int);
int mul(int a, int b);
int apply(op_t f, int a, int b);
void bump_other(void);
int b_hidden(void);
const char *b_tag(void);
struct vec scale(struct vec v, int k);
long fact(int n);
extern int shared;
extern const struct opdef ops_table[];
#endif
