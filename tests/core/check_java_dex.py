#!/usr/bin/env python3
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
"""Run the functions of proar_java and proar_dex that their command lines do not reach yet.
usage: check_java_dex.py INQ [--runner CMD]
INQ is a command that compiles IN.inq to OUT (given as: INQ IN.inq OUT).
The tool's own source is compiled with a main that calls the functions."""
import os, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def quoted(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def build(inq, runner, tool, extra, scratch):
    source = open(os.path.join(ROOT, "tools", tool + ".inq"), encoding="utf-8").read()
    source = source[:source.index("# ---- command line")] + extra
    src, out = os.path.join(scratch, tool + ".inq"), os.path.join(scratch, tool)
    open(src, "w", encoding="utf-8").write(source)
    subprocess.run(inq + [src, out], check=True, capture_output=True)
    os.chmod(out, 0o755)
    got = subprocess.run(runner + [out], capture_output=True, timeout=60)
    if got.returncode:
        sys.exit(f"{tool} harness ended with {got.returncode}: {got.stderr!r}")
    return got.stdout


def mutf8(text):
    """what a DEX string_data_item holds: UTF-16 units, each in modified UTF-8"""
    raw = text.encode("utf-16-be")
    units = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)]
    body = b"".join(chr(u).encode("utf-8", "surrogatepass") for u in units)
    length, out = len(units), bytearray()
    while True:
        out.append((length & 127) | (128 if length > 127 else 0))
        length >>= 7
        if not length:
            break
    return bytes(out) + body + b"\0"


def main():
    args = sys.argv[1:]
    runner = []
    if "--runner" in args:
        at = args.index("--runner")
        runner = args[at + 1].split()
        del args[at:at + 2]
    inq = args[0].split()
    # (source, the number of tokens in it)
    java = [("char q = 'a'; int x = 1;", 10),
            ("char q = '\"'; int x = 1;", 10),
            ("char q = '\\''; int x = 1;", 10),
            ('s = """\n  say "hi" \n  """; x = 1;', 8),
            ('s = ""; x = 1;', 8),
            ("// a ' b\nx = 1; /* \" */", 4)]
    strings = ["", "a", "h\u00e9", "\u20ac5", "x\U0001F600y", "q" * 200]
    with tempfile.TemporaryDirectory() as scratch:
        body = "fun main():\n   b = syscall(222, 0, 65536, 3, 34, 0 - 1, 0)\n"
        for text, _ in java:
            body += (f"   n = count_java_tokens({quoted(text)}, {len(text.encode())})\n"
                     "   store8(b, n)\n   syscall(64, 1, b, 1)\n")
        got = build(inq, runner, "proar_java", body + "   return 0\n\nsyscall(94, main())\n", scratch)
        want = bytes(n for _, n in java)
        if got != want:
            sys.exit(f"proar_java token counts: want {list(want)}, got {list(got)}")
        body = "fun main():\n   b = syscall(222, 0, 65536, 3, 34, 0 - 1, 0)\n"
        for text in strings:
            body += f"   n = dex_write_string_data(b, 65536, 0, {quoted(text)})\n   syscall(64, 1, b, n)\n"
        body += ("   c = jvm_to_dex_op(2)\n   store8(b, c)\n   syscall(64, 1, b, 1)\n")
        got = build(inq, runner, "proar_dex", body + "   return 0\n\nsyscall(94, main())\n", scratch)
        want = b"".join(mutf8(s) for s in strings) + bytes([0x12])
        if got != want:
            sys.exit(f"proar_dex strings: want {want!r}\ngot {got!r}")
    print(f"proar_java: {len(java)} token cases right; proar_dex: {len(strings)} strings right")


if __name__ == "__main__":
    main()
