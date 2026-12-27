// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
// psembly: double arithmetic and comparisons
// AArch64 only. Values arrive and leave as bit patterns in x0 (and x1), so the C
// compiler only has to call these. Only x0-x4, d0, d1 and flags are changed.
.text

// a + b
.global __ps_dadd
.type __ps_dadd, %function
__ps_dadd:
    fmov d0, x0
    fmov d1, x1
    fadd d0, d0, d1
    fmov x0, d0
    ret
.size __ps_dadd, . - __ps_dadd

// a - b
.global __ps_dsub
.type __ps_dsub, %function
__ps_dsub:
    fmov d0, x0
    fmov d1, x1
    fsub d0, d0, d1
    fmov x0, d0
    ret
.size __ps_dsub, . - __ps_dsub

// a * b
.global __ps_dmul
.type __ps_dmul, %function
__ps_dmul:
    fmov d0, x0
    fmov d1, x1
    fmul d0, d0, d1
    fmov x0, d0
    ret
.size __ps_dmul, . - __ps_dmul

// a / b
.global __ps_ddiv
.type __ps_ddiv, %function
__ps_ddiv:
    fmov d0, x0
    fmov d1, x1
    fdiv d0, d0, d1
    fmov x0, d0
    ret
.size __ps_ddiv, . - __ps_ddiv

// -a
.global __ps_dneg
.type __ps_dneg, %function
__ps_dneg:
    fmov d0, x0
    fneg d0, d0
    fmov x0, d0
    ret
.size __ps_dneg, . - __ps_dneg

// a == b
.global __ps_deq
.type __ps_deq, %function
__ps_deq:
    fmov d0, x0
    fmov d1, x1
    fcmp d0, d1
    cset w0, eq
    ret
.size __ps_deq, . - __ps_deq

// a != b
.global __ps_dne
.type __ps_dne, %function
__ps_dne:
    fmov d0, x0
    fmov d1, x1
    fcmp d0, d1
    cset w0, ne
    ret
.size __ps_dne, . - __ps_dne

// a < b
.global __ps_dlt
.type __ps_dlt, %function
__ps_dlt:
    fmov d0, x0
    fmov d1, x1
    fcmp d0, d1
    cset w0, mi
    ret
.size __ps_dlt, . - __ps_dlt

// a <= b
.global __ps_dle
.type __ps_dle, %function
__ps_dle:
    fmov d0, x0
    fmov d1, x1
    fcmp d0, d1
    cset w0, ls
    ret
.size __ps_dle, . - __ps_dle

// a != 0.0 (true for NaN, false for -0.0)
.global __ps_dtrue
.type __ps_dtrue, %function
__ps_dtrue:
    fmov d0, x0
    fmov d1, xzr
    fcmp d0, d1
    cset w0, ne
    ret
.size __ps_dtrue, . - __ps_dtrue
