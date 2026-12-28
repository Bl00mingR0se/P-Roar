# Licences

P-Roar is Apache-2.0 and this repository is public. The downloaded reference
sources are **not** committed here. Commit ids: `data/reference-commits.txt`.

| Reference | Licence | Use |
|---|---|---|
| AOSP (Soong, AIDL, apexer) | Apache-2.0 | may adapt; keep notices and say what you changed |
| rustc, core, alloc | MIT or Apache-2.0 | same |
| Linux kernel, including `vmlinux.lds.S` and kernel Rust | GPL-2.0 | study behaviour only; don't copy code |

For the kernel layout, generate it on the phone from the kernel tree at build
time rather than committing a copy. For other plugin sources (Gradle, Kotlin,
KSP, Hilt), check each file's header before adapting anything.
