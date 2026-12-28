# Kernel: file discovery and linking

Target: arm64 `common-android17-6.18`. `proar_pkparse` and `proar_pkconfig`
already produce the same `.config` as the kernel's own tool.

1. **Kbuild reader:** .config + Makefiles to a list of sources and flags.
2. **Full preprocessor:** `#include`, `#if` expressions, function-like macros;
   records every file opened; .c, .S, .lds.S. Neither `proar_c_pp` (no
   #include or #if) nor `proar_pp` is near this. Compare its file lists with
   `clang -M` in CI.
3. **Manifests** per directory, including every sourced Kconfig file.
4. **Proof:** build from only those files and compare with the full build.

Rust files are listed by `rustc --emit=dep-info` for now.

Linking: `proar_blklink` does joints, trampolines and streaming. Missing:
manifests per linker-script region, and each block recording per-section size
and alignment so placing needs only manifests. The kernel's `.head.text` is
real code and differs from the zero-byte `__head` markers. Tables such as
initcalls and exception entries collect from many blocks. Compare addresses and
boundary symbols with `ld.lld`, then boot it.
