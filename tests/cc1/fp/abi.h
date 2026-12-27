/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
struct mixed { long a; double b; };
double abi_many_d(double a, double b, double c, double d, double e, double f, double g, double h, double i, double j);
float abi_many_f(float a, float b, float c, float d, float e, float f, float g, float h, float i, float j);
double abi_interleave(int a, double b, int c, float d, int e, double f, int g, float h, int i, double j, int k, double l, int m, float n, int o, double p, int q, float r, int s, double t);
double abi_mixed(int a, double b, float c, long d);
float abi_float_ret(float a);
int abi_int_ret(double a, float b);
double abi_sum(int n, ...);
double abi_kinds(const char *kinds, ...);
double abi_struct(struct mixed x, double y, struct mixed z);
