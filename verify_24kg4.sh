#!/usr/bin/env bash
set -u
D="verify_out/smali/com/tile/rotation2"
RS="$D/RotationService.smali"
RS1="$D/RotationService\$1.smali"
RS3="$D/RotationService\$3.smali"
RS4="$D/RotationService\$4.smali"
RC="$D/RotationService\$Recover.smali"
{
  echo "=== kg4-1: Recover runnable class exists ==="
  if [ -f "$RC" ]; then echo "  OK: class present"; grep -q 'recoverOrientation' "$RC" && echo "  OK: run() calls recoverOrientation" || echo "  FAIL"; else echo "  FAIL: class missing"; fi

  echo "=== kg4-2: new fields ==="
  for F in needRecover recoverHandler recoverRunnable; do
    grep -q "field private $F" "$RS" && echo "  OK: $F" || echo "  FAIL: $F"
  done

  echo "=== kg4-3: recoverOrientation ==="
  R=$(awk '/\.method public recoverOrientation/,/\.end method/' "$RS")
  echo "$R" | grep -q 'isKeyguardLocked' && echo "  OK: keyguard guard" || echo "  FAIL"
  echo "$R" | grep -q 'floatWindow' && echo "  OK: calls floatWindow" || echo "  FAIL"
  echo "$R" | grep -q 'needRecover' && echo "  OK: clears needRecover" || echo "  FAIL"

  echo "=== kg4-4: clear schedules delayed retry ==="
  C=$(awk '/\.method public clearLockOrientation/,/\.end method/' "$RS")
  echo "$C" | grep -q 'postDelayed' && echo "  OK: postDelayed present" || echo "  FAIL"
  echo "$C" | grep -q 'removeCallbacks' && echo "  OK: dedup via removeCallbacks" || echo "  FAIL"

  echo "=== kg4-5: sensor trigger ==="
  grep -q 'method public tryRecoverOnSensor' "$RS" && echo "  OK: method exists" || echo "  FAIL"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q 'tryRecoverOnSensor' && echo "  OK: hooked in sensor callback" || echo "  FAIL"

  echo "=== kg4-6: front task trigger ==="
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4" | grep -q 'maybeClearLockOrientation' && echo "  OK: hooked" || echo "  FAIL"

  echo "=== kg4-7: applyLockOrientation sets needRecover, still keyguard-free ==="
  A=$(awk '/\.method public applyLockOrientation/,/\.end method/' "$RS")
  echo "$A" | grep -q 'needRecover' && echo "  OK: sets flag" || echo "  FAIL"
  if echo "$A" | grep -q 'isKeyguardLocked'; then echo "  FAIL: keyguard check inside apply"; else echo "  OK: unconditional"; fi

  echo "=== retained fixes ==="
  awk '/\.method public floatWindow/,/\.end method/' "$RS" | grep -q 'const/4 p1, -0x1' && echo "  OK: overlay neutral" || echo "  FAIL"
  echo "  applyLockOrientation calls in receiver: $(grep -c 'applyLockOrientation' "$RS1")"
  grep -q 'USER_PRESENT' "$RS1" && echo "  OK: USER_PRESENT handled" || echo "  FAIL"
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q '"State"' && echo "  OK: sensor compares State" || echo "  FAIL"

  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
