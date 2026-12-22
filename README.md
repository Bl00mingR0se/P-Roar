# P-Roar (Apache-2.0)

Single-target **AArch64 Android** streaming compiler & self-growing image builder written in pure **Inquisition** (`.inq`).

## Repository Split
- **`Bl00mingR0se/Inquisition-language`** (Apache-2.0): language spec, compiler, and GitHub Action runner
- **`Bl00mingR0se/P-Roar`** (Apache-2.0): streaming AArch64 toolchain, `INQIMG01` image builder, minimal ELF64/linker & Binder primitives
- **`Bl00mingR0se/Inquisition-Termux`** (GPL-3.0): `InqTerm` terminal app, `inqbox`, and ported `termux-tools`

## What's Here (v1)
- **`tools/inq_imgbuild.inq`** — single self-growing append-only **`INQIMG01`** image builder (64 KiB static `mmap` arena, zero libc, zero heap, zero GC, `lmkd`-safe streaming `pread64`/`pwrite64`).
  - `init <imgfile>`
  - `add <imgfile> <name> <payload>`
  - `list <imgfile>`
  - `seal <imgfile>`
  - `status <imgfile>`

## Next Milestones
1. Unresolved relocation/fixup records inside `INQIMG01` + 2-pass `seal` patcher
2. Minimal C `#define`/`#include` preprocessor & AAPCS64 arg lowering (pure `.inq`)
3. Minimal `/dev/binder` wire-compatible core (`binder_open`, `binder_call`, text lookup table)
