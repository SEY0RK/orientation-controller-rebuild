#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS1='verify_out/smali/com/tile/rotation2/RotationService$1.smali'
RS3='verify_out/smali/com/tile/rotation2/RotationService$3.smali'
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
{
  echo "=== v25 fixes retained ==="
  echo "--- P1 screenOrientation = -1 ---"
  grep -n -B2 'screenOrientation' "$RS" | head -6
  echo "--- P2 onFrontTaskChanged no-op ---"
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4"
  echo "--- P3 no modifySet gate in floatWindow ---"
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  if echo "$FW" | grep -q 'RotationService;->modifySet'; then echo "  FAIL: gate present"; else echo "  OK: no gate"; fi
  echo
  echo "=== v26 regression fixes ==="
  echo "--- P4 sensor compares against State (not layoutParams) ---"
  S=$(awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3")
  if echo "$S" | grep -q 'access\$1100'; then echo "  FAIL: still reads layoutParams"; else echo "  OK: no layoutParams read"; fi
  if echo "$S" | grep -q '"State"'; then echo "  OK: reads State"; else echo "  FAIL: no State read"; fi
  echo "  locals: $(echo "$S" | grep -m1 '\.locals')"
  echo "--- P5 helper methods present ---"
  for M in setLockOverlayOrientation applyLockScreenOrientation clearLockScreenOrientation; do
    if grep -q "method public $M" "$RS"; then echo "  OK: $M"; else echo "  FAIL: $M missing"; fi
  done
  echo "--- P6 receiver hooks ---"
  R=$(awk '/\.method public onReceive/,/\.end method/' "$RS1")
  if echo "$R" | grep -q 'applyLockScreenOrientation'; then echo "  OK: SCREEN_OFF hook"; else echo "  FAIL: SCREEN_OFF hook missing"; fi
  if echo "$R" | grep -q 'clearLockScreenOrientation'; then echo "  OK: SCREEN_ON hook"; else echo "  FAIL: SCREEN_ON hook missing"; fi
} | tee verify-report.txt
