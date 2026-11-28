#!/usr/bin/env bash
set -euo pipefail
# GitHub ubuntu runners already have the Android SDK; install build-tools 34.
sdkmanager "build-tools;34.0.0" >/dev/null 2>&1 || true
echo "ANDROID_SDK_ROOT=$ANDROID_SDK_ROOT" >> "$GITHUB_ENV"
BT="$ANDROID_SDK_ROOT/build-tools/34.0.0"
test -x "$BT/apksigner" || { echo "apksigner missing"; exit 1; }
test -x "$BT/zipalign" || { echo "zipalign missing"; exit 1; }
test -x "$BT/aapt" || { echo "aapt missing"; exit 1; }
echo "build-tools ready: $BT"
