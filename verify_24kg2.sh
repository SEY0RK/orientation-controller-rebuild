#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS1='verify_out/smali/com/tile/rotation2/RotationService$1.smali'
RS3='verify_out/smali/com/tile/rotation2/RotationService$3.smali'
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
{
  echo "=== overlay neutral in floatWindow ==="
  awk '/\.method public floatWindow/,/\.end method/' "$RS" | grep -q 'const/4 p1, -0x1' && echo "  OK" || echo "  FAIL"
  echo "=== applyLockOrientation exists and does NOT use isKeyguardLocked ==="
  if grep -q 'method public applyLockOrientation' "$RS"; then echo "  OK: method exists"; else echo "  FAIL: method missing"; fi
  A=$(awk '/\.method public applyLockOrientation/,/\.end method/' "$RS")
  if echo "$A" | grep -q 'isKeyguardLocked'; then echo "  FAIL: still uses keyguard check"; else echo "  OK: no keyguard check"; fi
  if echo "$A" | grep -q '"State"'; then echo "  OK: reads State"; else echo "  FAIL: no State read"; fi
  echo "=== receiver hooks (SCREEN_OFF + SCREEN_ON apply, USER_PRESENT clear) ==="
  echo "  applyLockOrientation calls: $(grep -c 'applyLockOrientation' "$RS1")"
  echo "  clearLockOrientation calls: $(grep -c 'clearLockOrientation' "$RS1")"
  grep -q 'USER_PRESENT' "$RS1" && echo "  OK: USER_PRESENT registered/handled" || echo "  FAIL"
  echo "=== retained fixes ==="
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'return-void' && echo "  OK: front task no-op" || echo "  FAIL"
  S=$(awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3")
  echo "$S" | grep -q '"State"' && echo "  OK: sensor uses State" || echo "  FAIL"
  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
