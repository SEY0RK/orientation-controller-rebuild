#!/usr/bin/env bash
set -u
D="verify_out/smali/com/tile/rotation2"
RS="$D/RotationService.smali"
RS1="$D/RotationService\$1.smali"
RS3="$D/RotationService\$3.smali"
RS4="$D/RotationService\$4.smali"
{
  echo "=== kg5: landscape keeps real orientation request ==="
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  echo "$FW" | grep -q 'if-eq p1, v1' && echo "  OK: compares against 0x8 (reverse landscape)" || echo "  FAIL"
  echo "$FW" | grep -q 'if-nez p1' && echo "  OK: compares against 0 (landscape)" || echo "  FAIL"
  echo "$FW" | grep -q 'const/4 p1, -0x1' && echo "  OK: still neutralizes portrait/unlocked" || echo "  FAIL"
  echo "  --- direction block ---"
  echo "$FW" | grep -A8 'line 294' | sed 's/^/    /'

  echo "=== retained: kg4 recovery paths ==="
  grep -q 'method public recoverOrientation' "$RS" && echo "  OK: recoverOrientation" || echo "  FAIL"
  grep -q 'method public tryRecoverOnSensor' "$RS" && echo "  OK: tryRecoverOnSensor" || echo "  FAIL"
  awk '/\.method public clearLockOrientation/,/\.end method/' "$RS" | grep -q 'postDelayed' && echo "  OK: delayed retry" || echo "  FAIL"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q 'tryRecoverOnSensor' && echo "  OK: sensor hook" || echo "  FAIL"
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'maybeClearLockOrientation' && echo "  OK: front task hook" || echo "  FAIL"
  [ -f "$D/RotationService\$Recover.smali" ] && echo "  OK: Recover runnable class" || echo "  FAIL: runnable class"

  echo "=== retained: sensor compares State ==="
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q '"State"' && echo "  OK" || echo "  FAIL"

  echo "=== retained: screen off/on apply lock ==="
  echo "  applyLockOrientation calls: $(grep -c 'applyLockOrientation' "$RS1")"

  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
