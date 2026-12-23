# `proar_ninja` — Zero-GC Streaming Ninja Runner for P-Roar

Pure Inquisition (`.inq`) AArch64 replacement for the heavy C++ Ninja orchestrator, running inside a single **64 KiB flat `mmap` arena** with zero libc, zero heap, and zero GC.

## Attribution
Phase 1 helpers (`parse_ver_pair`, `edit_distance`, `print_json_escaped`) are adapted from **Ninja** (`1.14.0.git`, Copyright Google Inc., Apache License 2.0) — license-compatible directly with `Bl00mingR0se/P-Roar` (Apache License 2.0).

## Phase 1 (Included in `tools/proar_ninja.inq`)
- `proar_ninja version` — reports `1.14.0-proar`
- `proar_ninja vercheck <major.minor>` — Ninja-compatible version check (`1.14` ceiling)
- `proar_ninja dist <a> <b>` — single-row Levenshtein DP (`edit_distance.cc` port, fixed 1,024-entry arena row)
- `proar_ninja json <text>` — streaming JSON string escaper (`json.cc` port, zero buffer allocation)
- `proar_ninja plan <build.ninja>` — streaming line-by-line scanner counting `rule`, `build`, `default`, and `subninja` directives in flat 64 KiB RAM (no in-memory dependency graph)

## Phase 2 (Next)
1. `newfstatat` (`79`) mtime checks to skip already-up-to-date targets.
2. Variable expansion (`$in`, `$out`, `$cflags`) per `rule`/`build` record.
3. On-disk `.proar_ninja_log` / `.proar_state` resume.
4. Sequential (`-j1`) command execution via `clone`/`execve`/`wait4`.
5. `depfile` (`.d`) header dependency parsing streamed straight to disk.
