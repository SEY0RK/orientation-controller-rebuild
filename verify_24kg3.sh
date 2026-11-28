#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS1='verify_out/smali/com/tile/rotation2/RotationService$1.smali'
RS3='verify_out/smali/com/tile/rotation2/RotationService$3.smali'
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
{
  echo "=== PATCH kg3-1: clearLockOrientation goes through floatWindow ==="
  C=$(awk '/\.method public clearLockOrientation/,/\.end method/' "$RS")
  if echo "$C" | grep -q 'floatWindow(I)V'; then echo "  OK: delegates to floatWindow"; else echo "  FAIL: does not call floatWindow"; fi
  if echo "$C" | grep -q '"State"'; then echo "  OK: reads State"; else echo "  FAIL: no State read"; fi

  echo "=== PATCH kg3-2: maybeClearLockOrientation ==="
  M=$(awk '/\.method public maybeClearLockOrientation/,/\.end method/' "$RS")
  if [ -n "$M" ]; then echo "  OK: method exists"; else echo "  FAIL: missing"; fi
  if echo "$M" | grep -q 'isKeyguardLocked'; then echo "  OK: keyguard check present"; else echo "  FAIL"; fi
  if echo "$M" | grep -q 'clearLockOrientation'; then echo "  OK: calls clear when unlocked"; else echo "  FAIL"; fi

  echo "=== PATCH kg3-3: onFrontTaskChanged invokes maybeClear ==="
  F=$(awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4")
  if echo "$F" | grep -q 'maybeClearLockOrientation'; then echo "  OK: hooked"; else echo "  FAIL"; fi

  echo "=== retained: overlay neutral ==="
  awk '/\.method public floatWindow/,/\.end method/' "$RS" | grep -q 'const/4 p1, -0x1' && echo "  OK" || echo "  FAIL"

  echo "=== retained: SCREEN_OFF/ON apply lock orientation ==="
  echo "  applyLockOrientation calls in receiver: $(grep -c 'applyLockOrientation' "$RS1")"
  grep -q 'USER_PRESENT' "$RS1" && echo "  OK: USER_PRESENT handled" || echo "  FAIL"

  echo "=== retained: sensor compares State ==="
  awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3" | grep -q '"State"' && echo "  OK" || echo "  FAIL"

  echo "=== retained: applyLockOrientation still keyguard-free ==="
  A=$(awk '/\.method public applyLockOrientation/,/\.end method/' "$RS")
  if echo "$A" | grep -q 'isKeyguardLocked'; then echo "  FAIL: keyguard check reappeared"; else echo "  OK: unconditional"; fi

  echo "=== version ==="
  grep -A2 versionInfo verify_out/apktool.yml
} | tee verify-report.txt
