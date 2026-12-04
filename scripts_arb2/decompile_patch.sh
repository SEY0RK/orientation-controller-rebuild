#!/usr/bin/env bash
set -euo pipefail
: "${TAG:?}" "${VAL:?}"

java -jar apktool.jar d -f input/original-v23.apk -o "out/$TAG"

python3 patch_arb2.py "out/$TAG/smali" "$VAL"

sed -i 's/versionCode: 23/versionCode: 24/' "out/$TAG/apktool.yml"
sed -i "s/versionName: 23/versionName: 24-arb2-$TAG/" "out/$TAG/apktool.yml"
echo "=== versionInfo $TAG ==="
grep -A2 versionInfo "out/$TAG/apktool.yml"
