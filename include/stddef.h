/* SPDX-License-Identifier: Apache-2.0  Copyright 2026 Bl00mingR0se */
#ifndef _PROAR_STDDEF_H
#define _PROAR_STDDEF_H
typedef unsigned long size_t;
typedef long ptrdiff_t;
typedef unsigned int wchar_t;
typedef long max_align_t;
#define NULL ((void *)0)
#define offsetof(type, member) __builtin_offsetof(type, member)
#endif
