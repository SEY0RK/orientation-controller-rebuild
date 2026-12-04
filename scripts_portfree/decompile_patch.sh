#!/usr/bin/env bash
set -euo pipefail

java -jar apktool.jar d -f input/original-v23.apk -o out/smali

python3 patch_orig_portfree.py out/smali/smali

sed -i 's/versionCode: 23/versionCode: 24/' out/smali/apktool.yml
sed -i 's/versionName: 23/versionName: 24-portfree/' out/smali/apktool.yml
echo "=== versionInfo ==="
grep -A2 versionInfo out/smali/apktool.yml
