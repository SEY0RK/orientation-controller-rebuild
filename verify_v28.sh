#!/usr/bin/env bash
set -u
FW1='verify_out/smali/com/tile/rotation2/ForeWatcher$1.smali'
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
{
  echo "=== v28 verify: both orientation callbacks forward ==="
  A=$(awk '/\.method public onActivityRequestedOrientationChanged/,/\.end method/' "$FW1")
  T=$(awk '/\.method public onTaskRequestedOrientationChanged/,/\.end method/' "$FW1")
  if echo "$A" | grep -q '@ORIENT@'; then echo "  OK: activity callback forwards"; else echo "  FAIL: activity callback"; fi
  if echo "$T" | grep -q '@ORIENT@'; then echo "  OK: task callback forwards"; else echo "  FAIL: task callback"; fi
  echo "  @ORIENT@ occurrences: $(grep -c '@ORIENT@' "$FW1")"
  echo "=== appRequesting / floatWindow ==="
  grep -q 'appRequesting' "$RS" && echo "  OK: appRequesting present" || echo "  FAIL"
  echo "=== version ==="
  grep -q 'versionCode' verify_out/apktool.yml && grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
