#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
{
  echo "=== PATCH 1: screenOrientation must be -1 ==="
  grep -n -B2 'screenOrientation' "$RS"
  echo
  echo "=== PATCH 2: onFrontTaskChanged no-op ==="
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4"
  echo
  echo "=== PATCH 3: no modifySet field reference in floatWindow ==="
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  if echo "$FW" | grep -q 'RotationService;->modifySet'; then echo "  FAIL: modifySet field still referenced in floatWindow"; else echo "  OK: no modifySet field reference in floatWindow"; fi
  echo
  echo "=== user_rotation write preserved ==="
  if echo "$FW" | grep -q 'user_rotation'; then echo "  OK: user_rotation present"; else echo "  FAIL: missing"; fi
} | tee verify-report.txt
