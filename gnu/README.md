# P-Roar `gnu/` Extension Routing

Clean-room, pure-data definitions for GNU C attributes and Linux kernel qualifiers.
No GPL-licensed GCC C source files are copied here — P-Roar remains 100% pure `.inq`.

Files:
- `gnu_attrs.def`: Two-half routing table (`[INTERNAL]` compiler-locked ABI/ELF/CFG/hint entries vs `[USER]` CLI policy).
- `gnu_route.json`: Single-file, two-use JSON manifest (`internal` = read-only compiler rules, `user` = CLI-writable overrides).

Symlink note:
- `proar_ant_sweep.py` verifies and symlinks all 5 `*_idx.bin` caches plus `gnu/` (when present) into every isolated `ant_0..7/` worker directory.
