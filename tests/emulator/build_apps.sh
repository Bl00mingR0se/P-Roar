#!/usr/bin/env bash
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Builds the two sample apps with proar --apk, then checks each APK with Google's
# tools: alignment, signature, manifest, and apksigner signing the same unsigned
# APK with the same key must give the same bytes. usage: build_apps.sh OUTDIR
# Needs proar, zipalign, apksigner, aapt2 and openssl on PATH, ANDROID_JAR and an NDK.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$1"
rm -rf "$out/native" "$out/demo"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
cd "$out" # proar works in Compile/ and writes to out/, where it is run
ndk="${ANDROID_NDK_LATEST_HOME:-${ANDROID_NDK_HOME:?set ANDROID_NDK_HOME}}"
cc="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang"
cflags=(-shared -fPIC -O2 -Wall -Wextra -Werror -Wl,-z,max-page-size=16384)

cp -r "$here/native" "$here/demo" "$out/"
mkdir -p "$out/native/lib/arm64-v8a" "$out/demo/lib/arm64-v8a"
"$cc" "${cflags[@]}" -o "$out/native/lib/arm64-v8a/libproarhello.so" "$here/hello.c" -llog -landroid
"$cc" "${cflags[@]}" -o "$out/demo/lib/arm64-v8a/libproardemo.so" "$here/jni.c"

for app in native demo; do
  echo "=== $app"
  if [ "$app" = native ]; then
    # --module: must name every module the build uses, and say which are missing
    if proar --module:"manifest, zip" "$out/$app" > "$out/$app.missing.txt" 2>&1; then
      echo "a build without the sign module must stop"; exit 1
    fi
    grep -q 'needs these modules: sign' "$out/$app.missing.txt" || { cat "$out/$app.missing.txt"; exit 1; }
    # --keep-work: the unsigned APK is compared with apksigner's below
    proar --module:"manifest, zip, sign" "$out/$app" --keep-work
    apk="$out/out/org.proar.hello-1.0-debug.apk"
  else
    proar --apk "$out/$app" --keep-work
    apk="$out/out/org.proar.demo-1.0-debug.apk"
  fi
  zipalign -c -P 16 -v 4 "$apk" > "$out/$app.zipalign.txt" || { cat "$out/$app.zipalign.txt"; exit 1; }
  apksigner verify --min-sdk-version 24 --print-certs "$apk"
  aapt2 dump badging "$apk" > "$out/$app.badging.txt"
  cat "$out/$app.badging.txt"
  openssl pkcs8 -topk8 -nocrypt -inform PEM -outform DER -in "$HOME/.proar/debug-key.pem" -out "$out/key.pk8"
  openssl x509 -in "$HOME/.proar/debug-cert.pem" -outform DER -out "$out/cert.der"
  apksigner sign --alignment-preserved true --min-sdk-version 24 \
    --v1-signing-enabled false --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --key "$out/key.pk8" --cert "$out/cert.der" --out "$out/$app.ref.apk" "$out/Compile/artifacts/unsigned.apk"
  cmp "$out/$app.ref.apk" "$apk"
  echo "$app: identical to apksigner's own signature"
  cp "$apk" "$out/$app.apk"
done
rm -f "$out/key.pk8"

# the jvm module (kotlinc in packets) must give the same DEX as kotlinc at once
rm -rf "$out/demo-jvm"
cp -r "$here/demo" "$out/demo-jvm"
mkdir -p "$out/demo-jvm/lib/arm64-v8a"
cp "$out/demo/lib/arm64-v8a/libproardemo.so" "$out/demo-jvm/lib/arm64-v8a/"
PROAR_PACKET_KB=1 proar --module:"res, jvm, java, dex, zip, sign" "$out/demo-jvm" | tee "$out/demo-jvm.log"
grep -q "compiling Kotlin in packets" "$out/demo-jvm.log"
unzip -p "$out/demo.apk" classes.dex > "$out/demo.dex"
unzip -p "$out/out/org.proar.demo-1.0-debug.apk" classes.dex > "$out/demo-jvm.dex"
cmp "$out/demo.dex" "$out/demo-jvm.dex"
echo "demo-jvm: same classes.dex as the all-at-once build"
grep -q "package: name='org.proar.hello'" "$out/native.badging.txt"
grep -q "package: name='org.proar.demo'" "$out/demo.badging.txt"
