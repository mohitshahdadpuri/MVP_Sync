#!/usr/bin/env bash
# Install each build of a demo app on the running emulator and screenshot it.
#   scripts/demo_screenshots.sh <folder with before.apk, bumped.apk, fixed.apk> <output folder>
# Other demo apps and variants: set PKG, ACTIVITY and VARIANTS, e.g.
#   VARIANTS="before ai-fixed" scripts/demo_screenshots.sh apks shots
# INSTALL_FLAGS is passed to adb install, e.g. "-g" to grant runtime permissions up front
# (a React Native debug build asks for nearby-device access to look for its dev server,
# and the prompt would cover the screen).
set -euo pipefail
apks="$1"
out="$2"
pkg="${PKG:-com.example.notes}"
activity="${ACTIVITY:-.MainActivity}"
variants="${VARIANTS:-before bumped fixed}"
mkdir -p "$out"

adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed | tr -d '\r')" = "1" ]; do sleep 2; done
adb shell input keyevent 82 || true   # wake and unlock

for v in $variants; do
  adb uninstall "$pkg" >/dev/null 2>&1 || true
  # shellcheck disable=SC2086
  adb install -r ${INSTALL_FLAGS:-} "$apks/$v.apk"
  adb shell am start -W -n "$pkg/$activity"
  sleep 5
  adb exec-out screencap -p > "$out/$v.png"
  adb shell am force-stop "$pkg"
done

{
  echo "api_level=$(adb shell getprop ro.build.version.sdk | tr -d '\r')"
  echo "device=$(adb shell getprop ro.product.model | tr -d '\r')"
  adb shell wm size | tr -d '\r'
  adb shell wm density | tr -d '\r'
} > "$out/device.txt"
cat "$out/device.txt"
