#!/bin/sh
# Apache License 2.0 - Installs all 7 P-Roar ARM64 binaries into $PREFIX/bin
set -eu
SRC="${1:-$TMPDIR/proar_dl}"
for t in inq_imgbuild proar_pp proar_abi_a64 proar_cc proar_ld proar_sec proar_graph; do
  if [ -f "$SRC/${t}-arm64" ]; then
    cp -f "$SRC/${t}-arm64" "$PREFIX/bin/$t"
    chmod +x "$PREFIX/bin/$t"
    echo "Installed $t"
  fi
done
hash -r
