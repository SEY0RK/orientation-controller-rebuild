#!/usr/bin/env bash
set -euo pipefail
BT="$ANDROID_SDK_ROOT/build-tools/34.0.0"

java -jar apktool.jar b out/smali -o unsigned.apk

printf '%s' "$KS_B64" | base64 -d > keystore.p12
# apksigner's file: password reader consumes the file; use two separate files.
printf '%s\n' "$KS_PWD" > .ks_pass
printf '%s\n' "$KS_PWD" > .key_pass
echo "keystore bytes: $(stat -c%s keystore.p12)"

"$BT/zipalign" -v -p 4 unsigned.apk aligned.apk

"$BT/apksigner" sign \
  --ks keystore.p12 \
  --ks-type PKCS12 \
  --ks-key-alias orientation-controller-release \
  --ks-pass file:.ks_pass \
  --key-pass file:.key_pass \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out orientation-controller-v25.apk \
  aligned.apk

{
  echo "=== apksigner verify (must show PASSED / Verified) ==="
  "$BT/apksigner" verify --verbose --print-certs orientation-controller-v25.apk
  echo "=== APK SHA-256 ==="
  sha256sum orientation-controller-v25.apk
  echo "=== Package / Version ==="
  "$BT/aapt" dump badging orientation-controller-v25.apk | grep -E "package:|sdkVersion:|targetSdkVersion:"
} | tee verify-report.txt

# Fail the build if the signing certificate digest does not match the pinned value.
EXPECT="E7:8B:CC:FE:A0:45:A9:23:4A:67:81:F0:59:30:2D:2C:9E:A9:CF:26:4A:B1:85:01:58:66:C9:A2:38:F9:18:D0"
ACTUAL=$("$BT/apksigner" verify --print-certs orientation-controller-v25.apk | grep -i 'SHA-256' | head -1 | sed 's/.*: //')
if [ "$ACTUAL" != "$EXPECT" ]; then
  echo "SIGNATURE MISMATCH! expected=$EXPECT actual=$ACTUAL"
  exit 1
fi
echo "SIGNATURE PIN VERIFIED"
