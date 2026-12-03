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
  --out orientation-controller-24-kg16.apk \
  aligned.apk

{
  echo "=== apksigner verify (must show PASSED / Verified) ==="
  "$BT/apksigner" verify --verbose --print-certs orientation-controller-24-kg16.apk
  echo "=== APK SHA-256 ==="
  sha256sum orientation-controller-24-kg16.apk
  echo "=== Package / Version ==="
  "$BT/aapt" dump badging orientation-controller-24-kg16.apk | grep -E "package:|sdkVersion:|targetSdkVersion:"
} | tee verify-report.txt

# Fail the build if the signing certificate digest does not match the pinned value.
EXPECT="E78BCCFEA045A9234A6781F059302D2C9EA9CF264AB185015866C9A238F918D0"
ACTUAL_RAW=$("$BT/apksigner" verify --print-certs orientation-controller-24-kg16.apk | grep -i 'certificate SHA-256' | head -1 | sed 's/.*: //')
ACTUAL=$(echo "$ACTUAL_RAW" | tr -d ':' | tr 'a-f' 'A-F')
if [ "$ACTUAL" != "$EXPECT" ]; then
  echo "SIGNATURE MISMATCH! expected=$EXPECT actual=$ACTUAL (raw=$ACTUAL_RAW)"
  exit 1
fi
echo "SIGNATURE PIN VERIFIED: $ACTUAL"
