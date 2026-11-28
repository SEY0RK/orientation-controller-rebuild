#!/usr/bin/env bash
set -u
D="verify_out/smali/com/tile/rotation2"
RS="$D/RotationService.smali"
RS1="$D/RotationService\$1.smali"
RS3="$D/RotationService\$3.smali"
RS4="$D/RotationService\$4.smali"
{
  echo "=== kg6-1: overlay neutral again (kg5 pinning removed) ==="
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  if echo "$FW" | grep -q 'if-eq p1, v1'; then echo "  FAIL: kg5 conditional still present"; else echo "  OK: no 0/8 conditional"; fi
  echo "$FW" | grep -A4 'line 294' | grep -q 'const/4 p1, -0x1' && echo "  OK: neutral -1 restored" || echo "  FAIL"

  echo "=== kg6-2: onConfigurationChanged corrects portrait only for landscape lock ==="
  OC=$(awk '/\.method public onConfigurationChanged/,/\.end method/' "$RS")
  if [ -n "$OC" ]; then echo "  OK: method exists"; else echo "  FAIL: missing"; fi
  echo "$OC" | grep -q 'invoke-super' && echo "  OK: calls super" || echo "  FAIL: no super"
  echo "$OC" | grep -q '"State"' && echo "  OK: reads State" || echo "  FAIL"
  echo "$OC" | grep -q 'Configuration;->orientation:I' && echo "  OK: checks real orientation" || echo "  FAIL"
  echo "$OC" | grep -q 'setLockOverlayOrientation' && echo "  OK: enforces lock when mismatched" || echo "  FAIL"

  echo "=== retained: kg4 recovery ==="
  grep -q 'method public recoverOrientation' "$RS" && echo "  OK: recoverOrientation" || echo "  FAIL"
  awk '/\.method public clearLockOrientation/,/\.end method/' "$RS" | grep -q 'postDelayed' && echo "  OK: delayed retry" || echo "  FAIL"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q 'tryRecoverOnSensor' && echo "  OK: sensor hook" || echo "  FAIL"
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'maybeClearLockOrientation' && echo "  OK: front hook" || echo "  FAIL"
  [ -f "$D/RotationService\$Recover.smali" ] && echo "  OK: Recover class" || echo "  FAIL"

  echo "=== retained: lock screen + sensor ==="
  echo "  applyLockOrientation calls: $(grep -c 'applyLockOrientation' "$RS1")"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q '"State"' && echo "  OK: sensor compares State" || echo "  FAIL"

  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
