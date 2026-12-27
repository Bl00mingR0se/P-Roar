/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "008_multi.h"
int other = 40;
static int hidden(void) { return 2; }
static const char *tag = "from-b";
int add(int a, int b) { return a + b; }
int sub(int a, int b) { return a - b; }
int mul(int a, int b) { return a * b; }
void bump_other(void) { other += shared; }
int b_hidden(void) { return hidden(); }
const char *b_tag(void) { return tag; }
struct vec scale(struct vec v, int k) { v.x *= k; v.y *= k; v.z *= k; return v; }
long fact(int n) { return n <= 1 ? 1 : n * fact(n - 1); }
const struct opdef ops_table[] = {{"add", add}, {"sub", sub}};
