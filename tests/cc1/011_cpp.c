/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
#include "t.h"
#define SQ(x) ((x) * (x))
#define STR(x) #x
#define XSTR(x) STR(x)
#define CAT(a, b) a##b
#define CAT2(a, b) CAT(a, b)
#define LOG(fmt, ...) do { print_str(fmt); logn(__VA_ARGS__); } while (0)
#define NARG_(_1, _2, _3, _4, N, ...) N
#define NARG(...) NARG_(__VA_ARGS__, 4, 3, 2, 1)
#define FOREACH(X) X(alpha) X(beta) X(gamma)
#define DECL(n) n,
#define NAME(n) #n,
enum { FOREACH(DECL) COUNT };
static const char *const en[] = { FOREACH(NAME) };
#define EMPTY
#define VER 3
#if VER >= 2 && defined(SQ) && !defined(NOPE)
#define OK1 1
#elif 0
#define OK1 2
#else
#define OK1 3
#endif
#if (1 << 4) == 16 && -1 < 0 && 'a' == 97 && 10 / 3 == 3
#define OK2 1
#else
#define OK2 0
#endif
#ifdef UNDEFINED_THING
#error should not happen
#endif
#define ADD(a, ...) add_all(a, ##__VA_ARGS__, 0)
static void logn(int a, int b) { print_num(a * 100 + b); }
static int add_all(int first, ...) { __builtin_va_list ap; __builtin_va_start(ap, first); int s = first, v; while ((v = __builtin_va_arg(ap, int))) s += v; return s; }
static int self_v = 5;
#define self_v (self_v + 1)
#define A B
#define B A
static int A = 7;
static int f(int x) { return x; }
#define f(x) f((x) + 1)
int main(void) {
  print_num(SQ(3 + 1)); print_str(STR(hello   world)); print_str("\n"); print_str(XSTR(SQ(2))); print_str("\n");
  int CAT2(var, VER) = 42; print_num(var3);
  print_num(NARG(a)); print_num(NARG(a, b, c));
  LOG("log ", 1, 2);
  print_num(COUNT); print_str(en[2]); print_str("\n");
  print_num(OK1); print_num(OK2); EMPTY
  print_num(ADD(1)); print_num(ADD(1, 2, 3));
  print_num(__LINE__); print_num(__COUNTER__ + __COUNTER__ * 10);
  print_num(f(1));
  print_num(self_v); print_num(A);
  print_str(__func__); print_str("\n");
  return 0;
}
