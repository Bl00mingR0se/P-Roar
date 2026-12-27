/* Copyright 2026 Bl00mingR0se. SPDX-License-Identifier: Apache-2.0 */
/* Integer code only, as in any arm64 kernel image. */
static const char banner[] = "phoenix kernel layout demo";
static char log_buffer[4096];
unsigned long log_used;
static void klog(const char *s) {
  while (*s && log_used < sizeof(log_buffer)) log_buffer[log_used++] = *s++;
}
void kmain(void) { klog(banner); }
