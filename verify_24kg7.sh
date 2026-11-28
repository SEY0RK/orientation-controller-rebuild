#!/usr/bin/env bash
set -u
D="verify_out/smali/com/tile/rotation2"
RS="$D/RotationService.smali"
RS1="$D/RotationService\$1.smali"
RS3="$D/RotationService\$3.smali"
RS4="$D/RotationService\$4.smali"
{
  echo "=== kg7-1: floatWindow honors forcedByUser ==="
  awk '/\.method public floatWindow/,/\.end method/' "$RS" | grep -A10 '\.line 294' | sed 's/^/    /'

  echo "=== kg7-2: click handler forces orientation ==="
  CLICK=$(awk '/\.method synthetic lambda\$showSuggest\$1/,/\.end method/' "$RS")
  echo "$CLICK" | grep -q 'forcedByUser' && echo "  OK: sets forcedByUser" || echo "  FAIL"
  echo "$CLICK" | grep -q 'floatWindow' && echo "  OK: calls floatWindow" || echo "  FAIL"
  echo "$CLICK" | head -4 | sed 's/^/    /'

  echo "=== kg7-3: onConfigurationChanged shows suggestion (not force) ==="
  OC=$(awk '/\.method public onConfigurationChanged/,/\.end method/' "$RS")
  if echo "$OC" | grep -q 'setLockOverlayOrientation'; then echo "  FAIL: still force-sets orientation"; else echo "  OK: no direct force"; fi
  echo "$OC" | grep -q 'access\$1200' && echo "  OK: calls showSuggest via accessor" || echo "  FAIL"

  echo "=== kg7-4: task switch clears forced flag ==="
  MB=$(awk '/\.method public maybeClearLockOrientation/,/\.end method/' "$RS")
  echo "$MB" | grep -q 'forcedByUser' && echo "  OK: clears forcedByUser" || echo "  FAIL"
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'maybeClearLockOrientation' && echo "  OK: front hook" || echo "  FAIL"

  echo "=== retained: kg4 recovery + lockscreen ==="
  grep -q 'method public recoverOrientation' "$RS" && echo "  OK: recoverOrientation" || echo "  FAIL"
  awk '/\.method public clearLockOrientation/,/\.end method/' "$RS" | grep -q 'postDelayed' && echo "  OK: delayed retry" || echo "  FAIL"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q 'tryRecoverOnSensor' && echo "  OK: sensor hook" || echo "  FAIL"
  [ -f "$D/RotationService\$Recover.smali" ] && echo "  OK: Recover class" || echo "  FAIL"
  echo "  applyLockOrientation calls: $(grep -c 'applyLockOrientation' "$RS1")"

  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
