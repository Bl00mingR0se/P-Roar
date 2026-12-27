#!/usr/bin/env bash
# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Installs and starts the sample apps on the running emulator. Each app must print
# its exact line, stay running and leave nothing in the crash log.
# usage: run_apps.sh APKDIR
set -euo pipefail
dir="$1"
adb wait-for-device
abis="$(adb shell getprop ro.product.cpu.abilist | tr -d '\r')"
echo "emulator ABIs: $abis"
case ",$abis," in *,arm64-v8a,*) ;; *) echo "this image cannot run arm64 apps"; exit 1 ;; esac

check() { # name component package expected-line
  local name="$1" component="$2" package="$3" want="$4"
  echo "=== $name"
  adb install -r "$dir/$name.apk"
  adb logcat -c
  adb shell am start -W -n "$component" | tr -d '\r' | tee "$dir/$name.start.txt"
  grep -q '^Status: ok' "$dir/$name.start.txt"
  local i
  for i in $(seq 1 60); do
    adb logcat -d > "$dir/$name.logcat.txt"
    if grep -qF "$want" "$dir/$name.logcat.txt"; then break; fi
    sleep 2
  done
  sleep 5
  adb logcat -d > "$dir/$name.logcat.txt"
  adb logcat -d -b crash > "$dir/$name.crash.txt"
  if ! grep -qF "$want" "$dir/$name.logcat.txt"; then
    echo "$name never printed: $want"
    tail -n 200 "$dir/$name.logcat.txt"
    return 1
  fi
  if grep -qF "$package" "$dir/$name.crash.txt"; then
    echo "$name crashed:"
    cat "$dir/$name.crash.txt"
    return 1
  fi
  adb shell pidof "$package" > /dev/null || { echo "$name is not running any more"; return 1; }
  echo "$name: installed, started, printed its line and is still running"
}

check native org.proar.hello/android.app.NativeActivity org.proar.hello "PROAR_NATIVE_OK"
check demo org.proar.demo/.Main org.proar.demo "PROAR_OK sum=5 text=Hello from P-Roar kt=A+B"
