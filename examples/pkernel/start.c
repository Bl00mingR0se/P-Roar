/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* Layout demonstration only: a real boot needs assembly start-up code that sets
   the stack, and P-Roar has no general assembler yet. */
void kmain(void);
void _start(void) {
  kmain();
  for (;;) {
  }
}
