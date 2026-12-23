#!/bin/sh
# Apache License 2.0 - Installs all 23 P-Roar ARM64 binaries into $PREFIX/bin
set -eu
SRC="${1:-$TMPDIR/proar_dl}"
for t in inq_imgbuild proar_pp proar_abi_a64 proar_cc proar_ld proar_sec proar_graph proar_mkparse proar_sepolicy_check proar_pcache proar_cxx proar_chunk proar_c_pp proar_c_types proar_c_data proar_c_cc proar_c_opt proar_c_sym proar_c_libc proar_c_obj proar_c_link proar_chain_link proar_chain_emit; do
  if [ -f "$SRC/${t}-arm64" ]; then
    cp -f "$SRC/${t}-arm64" "$PREFIX/bin/$t"
    chmod +x "$PREFIX/bin/$t"
    echo "Installed $t"
  fi
done
hash -r
