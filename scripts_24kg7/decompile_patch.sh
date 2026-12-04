#!/usr/bin/env bash
set -euo pipefail
java -jar apktool.jar d -f input/original-v23.apk -o out/smali
python3 patch_v24kg7.py out/smali/smali
sed -i 's/versionCode: 23/versionCode: 24/' out/smali/apktool.yml
sed -i 's/versionName: 23/versionName: 24-kg7/' out/smali/apktool.yml
echo "=== versionInfo ==="
grep -A2 versionInfo out/smali/apktool.yml

echo "=== DEBUG orientation watcher classes ==="
grep -RIlE 'ForeWatcher|TaskStackListener|onFrontTaskChanged|registerTaskStackListener' out/smali/smali | while read -r f; do
  echo "--- $f"
  grep -nE 'ForeWatcher|TaskStackListener|onFrontTaskChanged|onActivityRequestedOrientationChanged|onTaskRequestedOrientationChanged|registerTaskStackListener|onTaskStackChanged' "$f" | head -100
done
