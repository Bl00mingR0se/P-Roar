#!/bin/sh
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Apache License 2.0 - Installs the P-Roar ARM64 binaries into $PREFIX/bin
set -eu
SRC="${1:-$TMPDIR/proar_dl}"
for t in inq_imgbuild proar proar_aapt proar_abi_a64 proar_aidl proar_apex proar_avb proar_c_cc proar_c_data proar_c_libc proar_c_link proar_c_obj proar_c_opt proar_c_pp proar_c_sym proar_c_types proar_cc proar_cc1 proar_blklink proar_chain_emit proar_chain_link proar_chunk proar_cxx proar_deb proar_dex proar_dyn proar_fetch proar_fs proar_graph proar_hidl proar_iso proar_java proar_jvm proar_kpack proar_kotlin proar_ld proar_merge proar_mkparse proar_mod proar_ninja proar_pcache proar_pe proar_pkg proar_pp proar_proto proar_rust proar_sec proar_secsign proar_secsuite proar_sepolicy_check proar_sign proar_soong proar_stage proar_strpool proar_tui proar_zip ptool_pack proar_rust2inq proar_cpp2inq proar_bootimg proar_unpack proar_ktc proar_ktgen proar_ktcheck proar_psembly proar_plinker proar_pmanifest proar_pkparse proar_pkconfig proar_pkbuild proar_gradle; do
  if [ -f "$SRC/${t}-arm64" ]; then
    cp -f "$SRC/${t}-arm64" "$PREFIX/bin/$t"
    chmod +x "$PREFIX/bin/$t"
    echo "Installed $t"
  fi
done
if [ -x "$PREFIX/bin/proar" ]; then
  ln -sf proar "$PREFIX/bin/P-Roar"
  echo "P-Roar is also a command"
fi
if [ -f "$SRC/android_public.tbl" ]; then
  cp -f "$SRC/android_public.tbl" "$PREFIX/bin/android_public.tbl"
  echo "Installed the Android attribute table for proar_aapt"
fi
for f in proar_pkbuild_dir.mk proar_gradle_export.gradle; do
  if [ -f "$SRC/$f" ]; then
    mkdir -p "$PREFIX/lib/proar"
    cp -f "$SRC/$f" "$PREFIX/lib/proar/$f"
    echo "Installed $f"
  fi
done
if [ -d "$SRC/include" ]; then
  mkdir -p "$PREFIX/lib/proar/include"
  cp -f "$SRC"/include/*.h "$PREFIX/lib/proar/include/"
  echo "Installed proar_cc1 headers"
fi
# floating point routines: proar_cc1 links them from lib/proar/psembly
if [ -d "$SRC/psembly" ] && [ -x "$PREFIX/bin/proar_psembly" ]; then
  mkdir -p "$PREFIX/lib/proar/psembly"
  for f in "$SRC"/psembly/*.s; do
    "$PREFIX/bin/proar_psembly" -o "$PREFIX/lib/proar/psembly/$(basename "$f" .s).o" "$f"
  done
  echo "Installed the psembly floating point routines"
fi
if [ -d "$SRC/plinker" ]; then
  mkdir -p "$PREFIX/lib/proar/plinker"
  cp -f "$SRC"/plinker/*.ld "$PREFIX/lib/proar/plinker/"
  echo "Installed the plinker scripts"
fi
hash -r
