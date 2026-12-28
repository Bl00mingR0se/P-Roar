# Finishing P-Roar's modules: start here

Written 2026-12-28 against T2 and `Evlc-android` 76607f8f.

Read in order:

1. [workflow.md](workflow.md): GitHub from Termux, step by step
2. [inquisition.md](inquisition.md): traps in the language
3. [testing.md](testing.md): how to know a module is right
4. [licences.md](licences.md): what may and may not be copied
5. One file in [modules/](modules/) for what you are building

## Suggested order

| # | Task | Size | Why here |
|---|---|---|---|
| 1 | Put the DEX reader test in CI ([dex.md](modules/dex.md)) | small | learns the whole loop on working code |
| 2 | Fix the kotlin-stdlib checksum step ([gradle.md](modules/gradle.md)) | small | real red job, a few lines |
| 3 | One missing dependency group in proar_gradle | medium | an exact list says when you are done |
| 4 | AIDL to Java ([aidl.md](modules/aidl.md)) | medium | only 3 files to satisfy |
| 5 | Full C preprocessor ([kernel.md](modules/kernel.md)) | large | the kernel plan depends on it |
| 6 | Parcelize, Room, Hilt, Moshi, data binding ([generators.md](modules/generators.md)) | large | |
| 7 | Rust front end ([rust.md](modules/rust.md)) | very large | |

Sizes are a judgement, not measurements.
