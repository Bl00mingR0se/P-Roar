# Testing

A module is done when all of these hold.

1. **Differential test.** The real tool (javac and java, aapt2, kotlinc,
   rustc, ld.lld) says what is right. Compare with it. Don't write expected
   values by hand.
2. **The program started and ended cleanly.** Assert the exit status and that
   output exists, so a missing tool can never look like a pass. Only an
   intentional crash test is exempt.
3. **Refusals.** Every unsupported input halts, names the problem, leaves no output.
4. **Damaged input.** Cut and altered files must halt, never crash.
5. **Generated cases** with a seed, so a failure can be repeated.
6. **A check that the test can fail.** Break the code once on purpose.

Never skip, stub or loosen a check to get green.

`tests/core/check_dex_reader.py` shows all of 1 to 5.

Emulating or parsing is not the platform: DEX is only proven when ART runs it,
a kernel only when it boots.
