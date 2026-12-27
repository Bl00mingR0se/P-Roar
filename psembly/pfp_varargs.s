// Copyright 2026 Bl00mingR0se
// SPDX-License-Identifier: Apache-2.0
// psembly: va_arg for double (AAPCS64 va_list)
// AArch64 only. Values arrive and leave as bit patterns in x0 (and x1), so the C
// compiler only has to call these. Only x0-x4, d0, d1 and flags are changed.
.text
// va_list: +0 __stack, +8 __gr_top, +16 __vr_top, +24 __gr_offs, +28 __vr_offs

// x0 = address of the va_list; returns the address of the next double
.global __ps_vadbl
.type __ps_vadbl, %function
__ps_vadbl:
    ldrsw x1, [x0, #28]
    cmp x1, #0
    b.ge .Lpva_stack
    add x2, x1, #16
    str w2, [x0, #28]
    cmp x2, #0
    b.gt .Lpva_stack
    ldr x3, [x0, #16]
    add x0, x3, x1
    ret
.Lpva_stack:
    ldr x3, [x0]
    add x4, x3, #8
    str x4, [x0]
    mov x0, x3
    ret
.size __ps_vadbl, . - __ps_vadbl
