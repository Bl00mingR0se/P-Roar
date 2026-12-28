# Rust (rustc equivalent)

`proar_rust2inq` converts a small subset: fn, const, let, if, loops, printing.

A name translation table covers syntax only. Stages:

1. Parse, then expand macros (`macro_rules!`, derive)
2. Resolve names, infer types, solve traits; make a copy per generic use
3. Lower to Inquisition with explicit layouts, using the table
4. Compare with rustc: results, sizes, alignments, field offsets, C ABI

Leave the borrow checker to rustc in CI at first.

In rustc-1.91.1-src/compiler: rustc_lexer, rustc_parse, rustc_expand,
rustc_resolve, rustc_hir_typeck, rustc_trait_selection, rustc_monomorphize,
rustc_abi.

Kernel Rust to cover: rust/kernel 130 files (41k lines), rust/pin-init 15
(5k), rust/macros 9 (1.5k), Binder 18 (9k). See `../data/rust-features.txt`;
its counts include comments. Inline assembly is used through `asm!` wrappers
(rust/kernel/lib.rs, bug.rs, jump_label.rs), and neither side of ours emits it
yet.

First milestone: a `no_std` file with structs, enums, `match` and one generic
function giving the same results as rustc.
