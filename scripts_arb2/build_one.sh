#!/usr/bin/env bash
set -euo pipefail
BT="$ANDROID_SDK_ROOT/build-tools/34.0.0"
: "${TAG:?}" "${VAL:?}" "${VNAME:?}"

OUT="orientation-controller-$VNAME.apk"

java -jar apktool.jar b "out/$TAG" -o "unsigned-$TAG.apk"

printf '%s' "$KS_B64" | base64 -d > "keystore-$TAG.p12"
printf '%s\n' "$KS_PWD" > ".ks_pass-$TAG"
printf '%s\n' "$KS_PWD" > ".key_pass-$TAG"
echo "keystore bytes: $(stat -c%s "keystore-$TAG.p12")"

"$BT/zipalign" -v -p 4 "unsigned-$TAG.apk" "aligned-$TAG.apk"

"$BT/apksigner" sign \
  --ks "keystore-$TAG.p12" \
  --ks-type PKCS12 \
  --ks-key-alias orientation-controller-release \
  --ks-pass "file:.ks_pass-$TAG" \
  --key-pass "file:.key_pass-$TAG" \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out "$OUT" "aligned-$TAG.apk"

{
  echo "candidate: $TAG  landscape constant: $VAL  version: $VNAME"
  echo "=== apksigner verify (must show PASSED / Verified) ==="
  "$BT/apksigner" verify --verbose --print-certs "$OUT"
  echo "=== APK SHA-256 ==="
  sha256sum "$OUT"
  echo "=== Package / Version ==="
  "$BT/aapt" dump badging "$OUT" | grep -E "package:|sdkVersion:|targetSdkVersion:"
} | tee "verify-report-$TAG.txt"

EXPECT="E78BCCFEA045A9234A6781F059302D2C9EA9CF264AB185015866C9A238F918D0"
ACTUAL_RAW=$("$BT/apksigner" verify --print-certs "$OUT" | grep -i 'certificate SHA-256' | head -1 | sed 's/.*: //')
ACTUAL=$(echo "$ACTUAL_RAW" | tr -d ':' | tr 'a-f' 'A-F')
if [ "$ACTUAL" != "$EXPECT" ]; then
  echo "SIGNATURE MISMATCH! expected=$EXPECT actual=$ACTUAL (raw=$ACTUAL_RAW)"
  exit 1
fi
echo "SIGNATURE PIN VERIFIED: $ACTUAL"
