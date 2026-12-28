# DEX (replacing d8)

`tools/proar_dex.inq` has a DEX 035 writer (`dex_w_*`) and a first-stage
`.class` reader (`jr_*`), used with `proar_dex --own --output DIR A.class`.
Without `--own` it still runs D8.

Handled: static int/void methods with int parameters, int arithmetic, locals,
branches, loops, calls among the input classes, the default constructor.
Everything else halts.

State: `check_dex_reader.py` passed with 600 seeds (602 classes matching the
JVM, 15 halts, 600 damaged files) using an ARM64 build under qemu. It has
**not** run on ART and is **not in CI**.

## Task 1: put it in CI

The `kotlin` job shows how ARM64 tools run on an x86_64 runner through qemu.
In a job like that, with JDK 21 and `dexdump`:

    python3 tests/core/check_dex_reader.py proar-arm64/proar_dex-arm64 --keep dex-own \
      --d8 "$(ls $ANDROID_HOME/build-tools/*/d8 | sort -V | tail -1)" \
      --android-jar "$(ls $ANDROID_HOME/platforms/*/android.jar | sort -V | tail -1)"

Then upload `dex-own` and have `dex-on-android` download it and run
`python3 tests/core/run_dex_on_android.py dex-own`. These lines are untried.

## After that, one at a time

switch, then long, then fields and `<clinit>`, then objects and arrays with
instance methods, then exceptions. Objects need register type tracking, which
the reader does not have. For each: add a halt-free case to the test, see it
fail, implement, and keep D8 as the default.
