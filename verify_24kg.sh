#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS1='verify_out/smali/com/tile/rotation2/RotationService$1.smali'
RS3='verify_out/smali/com/tile/rotation2/RotationService$3.smali'
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
{
  echo "=== overlay always neutral ==="
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  echo "$FW" | grep -q 'const/4 p1, -0x1' && echo "  OK: floatWindow writes -1" || echo "  FAIL"
  echo "=== keyguard manager ==="
  grep -q 'keyguardManager:Landroid/app/KeyguardManager;' "$RS" && echo "  OK: field" || echo "  FAIL: field"
  grep -q 'isKeyguardLocked' "$RS" && echo "  OK: isKeyguardLocked used" || echo "  FAIL"
  echo "=== helpers ==="
  for M in setLockOverlayOrientation applyScreenOnOrientation clearLockOrientation; do
    grep -q "method public $M" "$RS" && echo "  OK: $M" || echo "  FAIL: $M"
  done
  echo "=== receiver hooks ==="
  grep -q 'USER_PRESENT' "$RS1" && echo "  OK: USER_PRESENT" || echo "  FAIL"
  grep -q 'applyScreenOnOrientation' "$RS1" && echo "  OK: SCREEN_ON hook" || echo "  FAIL"
  grep -q 'clearLockOrientation' "$RS1" && echo "  OK: unlock hook" || echo "  FAIL"
  echo "=== State fixes ==="
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'return-void' && echo "  OK: front task no-op" || echo "  FAIL"
  S=$(awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3")
  echo "$S" | grep -q '"State"' && ! echo "$S" | grep -q 'access\$1100' && echo "  OK: sensor uses State" || echo "  FAIL"
  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
