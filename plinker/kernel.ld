/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* Kernel layout, written by hand for P-Roar: high virtual address, boot code
   first, one 64 KiB aligned block per permission. Kernel images have no
   floating point. */
ENTRY(_start)
SECTIONS
{
  . = 0xffff800080000000;
  .head.text : { _text = .; KEEP(*(.head.text)) }
  .text : ALIGN(16) { _stext = .; *(.text .text.*) _etext = .; }
  . = ALIGN(0x10000);
  .rodata : { __start_rodata = .; *(.rodata .rodata.*) __end_rodata = .; }
  . = ALIGN(0x10000);
  .data : { _sdata = .; *(.data .data.*) _edata = .; }
  .bss : ALIGN(16) { __bss_start = .; *(.bss .bss.*) . = ALIGN(16); __bss_stop = .; }
  _end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame) }
}
