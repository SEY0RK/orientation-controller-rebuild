#!/usr/bin/env bash
set -euo pipefail
# Stage-1 candidate build. Env: TAG (a/b/c), VAL (11/6/0), VNAME (24-a/24-b/24-c)
BT="$ANDROID_SDK_ROOT/build-tools/34.0.0"
: "${TAG:?}" "${VAL:?}" "${VNAME:?}"

WORK="out/$TAG"
OUT="orientation-controller-$VNAME.apk"

echo "=== decompile ==="
java -jar apktool.jar d -f input/original-v23.apk -o "$WORK"

echo "=== patch (overlay value = $VAL) ==="
python3 patch_arb.py "$WORK/smali" "$VAL"

echo "=== version ==="
sed -i "s/versionCode: 23/versionCode: 24/" "$WORK/apktool.yml"
sed -i "s/versionName: 23/versionName: $VNAME/" "$WORK/apktool.yml"
grep -A2 versionInfo "$WORK/apktool.yml"

echo "=== build ==="
java -jar apktool.jar b "$WORK" -o "unsigned-$TAG.apk"

echo "=== sign ==="
printf '%s' "$KS_B64" | base64 -d > keystore.p12
printf '%s\n' "$KS_PWD" > .ks_pass
printf '%s\n' "$KS_PWD" > .key_pass
"$BT/zipalign" -p 4 "unsigned-$TAG.apk" "aligned-$TAG.apk"
"$BT/apksigner" sign \
  --ks keystore.p12 --ks-type PKCS12 \
  --ks-key-alias orientation-controller-release \
  --ks-pass file:.ks_pass --key-pass file:.key_pass \
  --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true \
  --out "$OUT" "aligned-$TAG.apk"

{
  echo "candidate value: $VAL  ($VNAME)"
  echo "=== apksigner verify ==="
  "$BT/apksigner" verify --verbose --print-certs "$OUT"
  echo "=== APK SHA-256 ==="
  sha256sum "$OUT"
  echo "=== Package / Version ==="
  "$BT/aapt" dump badging "$OUT" | grep -E "package:|sdkVersion:|targetSdkVersion:"
} | tee "verify-report-$TAG.txt"

EXPECT="E78BCCFEA045A9234A6781F059302D2C9EA9CF264AB185015866C9A238F918D0"
ACTUAL=$("$BT/apksigner" verify --print-certs "$OUT" | grep -i 'certificate SHA-256' | head -1 | sed 's/.*: //' | tr -d ':' | tr 'a-f' 'A-F')
if [ "$ACTUAL" != "$EXPECT" ]; then
  echo "SIGNATURE MISMATCH expected=$EXPECT actual=$ACTUAL"
  exit 1
fi
echo "SIGNATURE PIN VERIFIED"
