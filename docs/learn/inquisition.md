# Inquisition traps

- `&` and `|` evaluate **both sides**. Use `and` / `or` to guard a load:
  `(i < n) and (load8(p + i) != 0)`. With `&` the load still happens.
- v1.3.7 and the current compiler bind `& ^ |` differently. Always bracket
  them when mixed with comparisons (`check_precedence.py` enforces it).
- `cyc` is the loop. There is no `break`: put the exit in the condition or `return`.
- Older builds compile duplicate function names wrongly without an error
  (`check_names.py`).
- v1.3.7 accepts `mod` as a variable name and builds a broken program. Don't use it.
- A program needs a top-level `syscall(94, ...)` to exit.
- Memory is what you `mmap`. Check every index against a length before a load.
- Comments start with `#`.

Habits used in the newer tools: a struct is a block of memory with the offsets
written in a comment above; one `halt` function names the file and the reason;
write output only after all input has been accepted.
