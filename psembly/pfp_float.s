// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
// psembly: float arithmetic and comparisons
// AArch64 only. Values arrive and leave as bit patterns in x0 (and x1), so the C
// compiler only has to call these. Only x0-x4, d0, d1 and flags are changed.
.text

// a + b
.global __ps_fadd
.type __ps_fadd, %function
__ps_fadd:
    fmov s0, w0
    fmov s1, w1
    fadd s0, s0, s1
    fmov w0, s0
    ret
.size __ps_fadd, . - __ps_fadd

// a - b
.global __ps_fsub
.type __ps_fsub, %function
__ps_fsub:
    fmov s0, w0
    fmov s1, w1
    fsub s0, s0, s1
    fmov w0, s0
    ret
.size __ps_fsub, . - __ps_fsub

// a * b
.global __ps_fmul
.type __ps_fmul, %function
__ps_fmul:
    fmov s0, w0
    fmov s1, w1
    fmul s0, s0, s1
    fmov w0, s0
    ret
.size __ps_fmul, . - __ps_fmul

// a / b
.global __ps_fdiv
.type __ps_fdiv, %function
__ps_fdiv:
    fmov s0, w0
    fmov s1, w1
    fdiv s0, s0, s1
    fmov w0, s0
    ret
.size __ps_fdiv, . - __ps_fdiv

// -a
.global __ps_fneg
.type __ps_fneg, %function
__ps_fneg:
    fmov s0, w0
    fneg s0, s0
    fmov w0, s0
    ret
.size __ps_fneg, . - __ps_fneg

// a == b
.global __ps_feq
.type __ps_feq, %function
__ps_feq:
    fmov s0, w0
    fmov s1, w1
    fcmp s0, s1
    cset w0, eq
    ret
.size __ps_feq, . - __ps_feq

// a != b
.global __ps_fne
.type __ps_fne, %function
__ps_fne:
    fmov s0, w0
    fmov s1, w1
    fcmp s0, s1
    cset w0, ne
    ret
.size __ps_fne, . - __ps_fne

// a < b
.global __ps_flt
.type __ps_flt, %function
__ps_flt:
    fmov s0, w0
    fmov s1, w1
    fcmp s0, s1
    cset w0, mi
    ret
.size __ps_flt, . - __ps_flt

// a <= b
.global __ps_fle
.type __ps_fle, %function
__ps_fle:
    fmov s0, w0
    fmov s1, w1
    fcmp s0, s1
    cset w0, ls
    ret
.size __ps_fle, . - __ps_fle

// a != 0.0 (true for NaN, false for -0.0)
.global __ps_ftrue
.type __ps_ftrue, %function
__ps_ftrue:
    fmov s0, w0
    fmov s1, wzr
    fcmp s0, s1
    cset w0, ne
    ret
.size __ps_ftrue, . - __ps_ftrue
