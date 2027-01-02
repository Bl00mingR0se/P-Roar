#!/data/data/com.termux/files/usr/bin/sh
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# fetch_java.sh DIR: put Termux's Android build of OpenJDK 25 under DIR, check
# every package's SHA-256 against apt's signed index, cut it to the compiler,
# write DIR/javac-run, then remove the full JDK and the downloaded packages.
# Nothing is installed system-wide. Used by: proar_jc --build ... --fetch
set -eu
[ $# -eq 1 ] || { echo "usage: fetch_java.sh DIR" >&2; exit 2; }
PREFIX=${PREFIX:-/data/data/com.termux/files/usr}
mkdir -p "$1"
core=$(cd "$1" && pwd)
debs=$(mktemp -d "$core/debs.XXXXXX")
root=$(mktemp -d "$core/root.XXXXXX")
pkgs="openjdk-25 libandroid-shmem libandroid-spawn libiconv libjpeg-turbo zlib littlecms"
cd "$debs"
apt-get download $pkgs
for p in $pkgs; do
  want=$(apt-cache show --no-all-versions "$p" | sed -n 's/^SHA256: //p')
  set -- "$p"_*.deb
  got=$(sha256sum "$1" | cut -d' ' -f1)
  if [ -z "$want" ] || [ "$want" != "$got" ]; then
    echo "HASH MISMATCH for $p: want '$want' got '$got'" >&2
    exit 1
  fi
  echo "hash ok: $1"
  dpkg-deb -x "$1" "$root"
done
cd "$core"
lib="$root$PREFIX/lib"
jh="$lib/jvm/java-25-openjdk"
[ -x "$jh/bin/java" ] || { echo "no bin/java at $jh" >&2; exit 1; }
use="$jh"
if [ -x "$jh/bin/jlink" ] && [ -d "$jh/jmods" ]; then
  if LD_LIBRARY_PATH="$lib" "$jh/bin/jlink" --module-path "$jh/jmods" \
      --add-modules jdk.compiler --strip-debug --no-header-files \
      --no-man-pages --compress=zip-9 --output "$root/cut"; then
    use="$root/cut"
  else
    echo "CUT FAILED: using the full Java" >&2
  fi
else
  echo "no jlink or jmods in this package: using the full Java" >&2
fi
printf '#!%s/bin/sh\nLD_LIBRARY_PATH="%s" exec "%s/bin/java" "$@"\n' "$PREFIX" "$lib" "$use" > "$core/javac-run.tmp"
chmod +x "$core/javac-run.tmp"
# it must compile something before anything is trusted or removed
check=$(mktemp -d "$core/check.XXXXXX")
printf 'public class Probe {}\n' > "$check/Probe.java"
"$core/javac-run.tmp" -m jdk.compiler/com.sun.tools.javac.Main -d "$check" "$check/Probe.java"
[ -s "$check/Probe.class" ] || { echo "the fetched Java did not compile" >&2; exit 1; }
rm -r "$check"
mv "$core/javac-run.tmp" "$core/javac-run"
rm -r "$debs"
if [ "$use" != "$jh" ]; then
  rm -r "$jh"
fi
du -sh "$core"
