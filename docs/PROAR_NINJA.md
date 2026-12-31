# `proar_ninja` — Pure Inquisition Build Executor for P-Roar

Pure Inquisition (`.inq`) 64-bit ARM replacement for the C++ Ninja orchestrator, with zero libc, zero heap-bloat runtime, and growing arenas.

## Attribution
Adapted in part from **Ninja** (`1.14.0.git`, Copyright Google Inc., Apache License 2.0) — license-compatible directly with `Bl00mingR0se/P-Roar` (Apache License 2.0).

## Usage
```text
proar_ninja build [FILE] [-f FILE] [-C dir] [-jN] [-kN] [-n] [-v] [targets...]
proar_ninja plan FILE
proar_ninja -t <clean|graph|compdb|targets|deps> FILE
proar_ninja -t query FILE TARGET
proar_ninja -t recompact [FILE]
proar_ninja <version|vercheck|dist|json|hash|mtime|uptodate|hcache-get> ...
```

## Supported Manifest Features
- `rule`, `build` (explicit, implicit, order-only inputs, validations), `pool`, `default`, `include`, `subninja`, `$` escapes, `phony`.
- Incremental staleness tracking via `newfstatat` (`79`), command log, `restat`, `generator`, `depfile` (`.d`), `rspfile`, and `dyndep`.
- Self-rebuilding manifest loop (re-reads manifest automatically after generator edge updates it).
- Parallel execution: defaults to `-j1` on 64-bit ARM; explicit `-jN` (up to `16`, `-j0` → `4`) runs jobs concurrently using pooled `wait4` reaping.
- CLI flags: `-f FILE`, `-C dir` (`chdir` syscall `49`), `-jN`, `-kN`, `-n` (dry-run without creating outputs/logs/locks), `-v` (verbose full command printing).

## Subtools (`-t`)
- `clean`, `graph`, `compdb`, `query <TARGET>`, `targets`, `deps`, `recompact`.
