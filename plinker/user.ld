/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* The same shape at a user-space address, so the result can be run and tested. */
ENTRY(_start)
SECTIONS
{
  . = 0x400000;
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
