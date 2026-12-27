<p align="center">
  <img src="assets/phoenix_roar_logo.jpg" width="220" alt="Phoenix Roar Compiler" />
</p>

<h1 align="center">Phoenix Roar (P-Roar)</h1>

<p align="center">
  <strong>Zero-GC, Zero-libc, Strictly 64-bit Modular Compiler Toolchain</strong><br />
  Built in <a href="https://github.com/Bl00mingR0se/Inquisition-language">Inquisition Language</a> &bull; Designed for on-demand low-RAM kernel &amp; OS builds
</p>

<p align="center">
  <img src="https://img.shields.io/badge/license-Apache--2.0-d97706?style=flat-square" alt="License: Apache-2.0" />
  <img src="https://img.shields.io/badge/arch-64--bit%20only%20(arm64%20%7C%20x86__64)-0ea5e9?style=flat-square" alt="Arch: 64-bit only" />
  <img src="https://img.shields.io/badge/stage--0-Inquisition%20v1.0.2-f59e0b?style=flat-square" alt="Inquisition v1.0.2" />
  <img src="https://img.shields.io/badge/C11%20kernel%20sweep-459%2F978%20(46.9%25)-22c55e?style=flat-square" alt="C11 Kernel Sweep" />
</p>

---

## Core Design Principles

- **Strictly 64-bit Only** — Zero 32-bit baggage. Every target descriptor under `tools/targets/` enforces `BITS=64` and `POINTER_SIZE=8`; the harness fails loudly otherwise.
- **Zero-GC, Zero-libc Footprint** — Built on top of [`Inquisition-language` v1.0.2](https://github.com/Bl00mingR0se/Inquisition-language) (`commit 27eec90`) with deterministic native ELF64 output and ~6.5 MB peak compiler RSS.
- **OS-Agnostic Public Templates** — `tools/aosp.repo` and `tools/kernel.def` ship blank so anyone can target their own kernel tree without distro assumptions baked into the compiler.
- **No Band-Aids** — Zero fake zero-stubs, zero silent error suppression, zero skip-to-`;` recovery hacks. Missing symbols fail loudly and honestly (`MISS:<symbol>`).
- **Kbuild-Aware Filtering** — Parses directory `Makefile`s and target defconfigs so only architecture-appropriate sources enter the sweep; excluded files are logged to `skipped_arm64.tsv`.

---

## Modular Layout

```text
tools/
├── proar_c_cc.inq                 # Core compiler (pure logic, no hardcoded distro config)
├── proar_hcache.py                # Fat-header pre-cache & constant/expr extractor
├── proar_harness_kernel_arm64.sh  # Target-aware sweep runner + Kbuild ARM64 filter
├── linux_macros.def               # Verified Linux 6.18 / ARM64 fallback constants
├── kernel.def                     # Blank OS-agnostic Kconfig store (populated locally)
├── aosp.repo                      # Blank target repo registry (populated locally)
├── update_kernel_def.py           # SHA-256 auto-updater + --reset public-repo scrubber
└── targets/
    ├── arm64.target               # AArch64 LP64 (BITS=64, POINTER_SIZE=8)
    └── x86_64.target              # AMD64 LP64 (BITS=64, POINTER_SIZE=8)
```

---

## Quick Start

1. **Point `aosp.repo` at your local kernel source tree** (writes locally only — nothing leaves your machine):
   ```bash
   python3 tools/update_kernel_def.py \
     --target mytarget \
     --source https://example.com/kernel.git \
     --branch main \
     --src-root /path/to/kernel/src
   ```
   Subsequent runs automatically check `source_sha256` and only rewrite that target's `# ##### [TARGET: ...] #####` block when the upstream defconfigs change.

2. **Run a sweep** (defaults to `ARCH=arm64`):
   ```bash
   bash tools/proar_harness_kernel_arm64.sh /path/to/proar_bins
   ```

3. **Scrub local target data before pushing public changes:**
   ```bash
   python3 tools/update_kernel_def.py --reset
   ```

---

## Kotlin in packets (the `jvm` module)

`--module:"..., jvm, ..."` compiles Kotlin with `kotlinc` in packets instead of the `kotlin` module's single run. Files that need each other stay together, and an app smaller than one packet (256 KB of source; `PROAR_PACKET_KB` changes it) is compiled in one go. Java gets low-memory settings, and more memory only when a compile runs out.

- The first build prewarms: it compiles a small file of P-Roar's own and keeps Java's loaded compiler classes in `$HOME/.proar-java-base.jsa` and `$HOME/.proar-kotlinc.jsa` (about 95 MB together). Later compiler starts are faster.
- On Termux a build holds the wake lock and releases it afterwards. Termux has one lock, so this also releases one you set yourself: `PROAR_WAKE_LOCK=keep` leaves it on, `PROAR_WAKE_LOCK=0` never touches it.
- For long builds in the background, turn off Android's child process restrictions (Developer options) if Android stops them.

## C++ converter (`proar_cpp2inq`)

`proar_cpp2inq IN.cpp OUT.inq` turns a small 64-bit-only C++ core into
Inquisition: functions (up to 6 parameters), namespaces, `extern "C"`, enums,
constants, integer types, `bool`, `char`, casts, control flow and `putchar`.
Signed overflow wraps (`-fwrapv`) and plain `char` is unsigned, as on ARM64. Anything else stops with file, line and
column. Structs, classes, references, pointers, arrays, `switch` and floats are
not converted yet. CI compares it with g++. It is not wired into `-module` yet.

## P (Phoenix) Manifest Manager, plinker and psembly

Every `P` in these folder names stands for Phoenix.

| Part | Where | Does |
| :--- | :--- | :--- |
| P Manifest Manager | `tools/proar_pmanifest.inq`, `pmanifest/Blueprint/*.bp` | reads one blueprint at a time, writes one Ninja file per module, then `build.ninja` |
| P Kconfig | `tools/proar_pkparse.inq`, `tools/proar_pkconfig.inq` | kernel Kconfig to manifests, one file at a time, then `.config` from a defconfig (same bytes as the kernel's `conf` for arm64 `gki_defconfig`) |
| P Kbuild | `tools/proar_pkbuild.inq`, `tools/proar_pkbuild_dir.mk` | reads the kernel's Makefiles folder by folder and lists what each one builds; CI compares every folder with GNU make |
| P Gradle | `tools/proar_gradle.inq`, `tools/proar_gradle_export.gradle` | tells how a folder is built, and reads a Gradle app into one manifest per module; CI compares with what Gradle reports. It does not fetch libraries: Gradle does that and writes the class path with a SHA-256 per jar |
| plinker | `tools/proar_plinker.inq`, `plinker/*.ld` | links by a linker script; CI compares it with GNU ld byte for byte |
| psembly | `tools/proar_psembly.inq`, `psembly/*.s` | floating point routines that `proar_cc1` calls |

```sh
proar_pmanifest --tools "$PREFIX/bin" pmanifest/Blueprint
proar_ninja build out/build.ninja
```

`kernel: true` images accept only modules built with `general_regs_only`, so no
floating point reaches a kernel image. `long double` and structs made only of
floating point members passed by value are refused. The kernel example shows
layout only: it does not boot, because there is no general assembler for
start-up code yet.

## Progress & Roadmap

**Latest verified C11 / Linux 6.18 (`17-qpr2`) ARM64 sweep (`v36i`):**

| Metric | Value |
| :--- | :--- |
| **Pass rate** | `459 / 978` (**`46.9%`**) |
| **Preprocessor fails / timeouts** | `0` / `0` |
| **Parser `SITE` errors** | **`9`** (down `-92.4%` from `118`) |
| **ARM64 machine code emitted** | **`989,208 B`** |
| **Remaining `CC_FAIL` breakdown** | `9` `SITE` / `510` `MISS` |

**Staircase end goal:**
1. Close the C11 / Linux 6.18 sweep to `0` fails (deterministic SHA-256 CI gate, full 64-bit ABI struct/union padding, real `extern` relocations).
2. Decoupled frontend &rarr; thin SSA IR &rarr; 64-bit backends (`arm64`, `x86_64`) + C++ Wave 2 (class layout, Itanium IA-64 mangling).
3. Target progression: **Microdroid** &rarr; **Pure AOSP GSI** &rarr; **LineageOS / GrapheneOS**.

---

## License

Licensed under the [Apache License 2.0](LICENSE).
