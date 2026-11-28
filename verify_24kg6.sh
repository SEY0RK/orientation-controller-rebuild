#!/usr/bin/env bash
set -u
D="verify_out/smali/com/tile/rotation2"
RS="$D/RotationService.smali"
RS1="$D/RotationService\$1.smali"
RS3="$D/RotationService\$3.smali"
RS4="$D/RotationService\$4.smali"
{
  echo "=== kg6-1: direction write block at .line 294 ==="
  awk '/\.method public floatWindow/,/\.end method/' "$RS" | grep -A10 '\.line 294' | sed 's/^/    /'

  echo "=== kg6-2: onConfigurationChanged ==="
  awk '/\.method public onConfigurationChanged/,/\.end method/' "$RS" | sed 's/^/    /'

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
