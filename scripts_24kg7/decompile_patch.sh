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

echo "=== DUMP ForeWatcher listener ==="
sed -n '1,180p' 'out/smali/smali/com/tile/rotation2/ForeWatcher$1.smali'
echo "=== DUMP RotationService callback ==="
cat 'out/smali/smali/com/tile/rotation2/RotationService$4.smali'
echo "=== DUMP binder callback interface ==="
sed -n '1,100p' out/smali/smali/com/tile/rotation2/IFrontTaskCallback.smali
