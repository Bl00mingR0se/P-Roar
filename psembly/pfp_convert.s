// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
// psembly: conversions between integers, float and double
// AArch64 only. Values arrive and leave as bit patterns in x0 (and x1), so the C
// compiler only has to call these. Only x0-x4, d0, d1 and flags are changed.
.text

// signed 64-bit integer to double
.global __ps_i2d
.type __ps_i2d, %function
__ps_i2d:
    scvtf d0, x0
    fmov x0, d0
    ret
.size __ps_i2d, . - __ps_i2d

// unsigned 64-bit integer to double
.global __ps_u2d
.type __ps_u2d, %function
__ps_u2d:
    ucvtf d0, x0
    fmov x0, d0
    ret
.size __ps_u2d, . - __ps_u2d

// signed 64-bit integer to float (one rounding)
.global __ps_i2f
.type __ps_i2f, %function
__ps_i2f:
    scvtf s0, x0
    fmov w0, s0
    ret
.size __ps_i2f, . - __ps_i2f

// unsigned 64-bit integer to float (one rounding)
.global __ps_u2f
.type __ps_u2f, %function
__ps_u2f:
    ucvtf s0, x0
    fmov w0, s0
    ret
.size __ps_u2f, . - __ps_u2f

// double to signed 64-bit
.global __ps_d2l
.type __ps_d2l, %function
__ps_d2l:
    fmov d0, x0
    fcvtzs x0, d0
    ret
.size __ps_d2l, . - __ps_d2l

// double to unsigned 64-bit
.global __ps_d2ul
.type __ps_d2ul, %function
__ps_d2ul:
    fmov d0, x0
    fcvtzu x0, d0
    ret
.size __ps_d2ul, . - __ps_d2ul

// double to signed 32-bit
.global __ps_d2i
.type __ps_d2i, %function
__ps_d2i:
    fmov d0, x0
    fcvtzs w0, d0
    ret
.size __ps_d2i, . - __ps_d2i

// double to unsigned 32-bit
.global __ps_d2u
.type __ps_d2u, %function
__ps_d2u:
    fmov d0, x0
    fcvtzu w0, d0
    ret
.size __ps_d2u, . - __ps_d2u

// float to signed 64-bit
.global __ps_f2l
.type __ps_f2l, %function
__ps_f2l:
    fmov s0, w0
    fcvtzs x0, s0
    ret
.size __ps_f2l, . - __ps_f2l

// float to unsigned 64-bit
.global __ps_f2ul
.type __ps_f2ul, %function
__ps_f2ul:
    fmov s0, w0
    fcvtzu x0, s0
    ret
.size __ps_f2ul, . - __ps_f2ul

// float to signed 32-bit
.global __ps_f2i
.type __ps_f2i, %function
__ps_f2i:
    fmov s0, w0
    fcvtzs w0, s0
    ret
.size __ps_f2i, . - __ps_f2i

// float to unsigned 32-bit
.global __ps_f2u
.type __ps_f2u, %function
__ps_f2u:
    fmov s0, w0
    fcvtzu w0, s0
    ret
.size __ps_f2u, . - __ps_f2u

// double to float
.global __ps_d2f
.type __ps_d2f, %function
__ps_d2f:
    fmov d0, x0
    fcvt s0, d0
    fmov w0, s0
    ret
.size __ps_d2f, . - __ps_d2f

// float to double
.global __ps_f2d
.type __ps_f2d, %function
__ps_f2d:
    fmov s0, w0
    fcvt d0, s0
    fmov x0, d0
    ret
.size __ps_f2d, . - __ps_f2d
