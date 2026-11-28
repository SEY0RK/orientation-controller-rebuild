#!/usr/bin/env bash
set -uo pipefail
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS4="verify_out/smali/com/tile/rotation2/RotationService\$4.smali"

{
  echo "=== PATCH 1: floatWindow screenOrientation must be -1 (0xffffffff) ==="
  grep -n -A4 -B2 'screenOrientation' "$RS"
  echo
  echo "  Expect: const/4 p1, -0x1  immediately before the iput to screenOrientation"
  echo
  echo "=== PATCH 2: onFrontTaskChanged must be a no-op ==="
  awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4"
  echo
  echo "  Expect: only .locals 0 and return-void, no SharedPreferences writes"
  echo
  echo "=== Confirm old GState overwrite is GONE from onFrontTaskChanged ==="
  if grep -A20 '\.method public onFrontTaskChanged' "$RS4" | grep -q 'GState'; then
    echo "  FAIL: GState overwrite still present!"
  else
    echo "  OK: no GState write in onFrontTaskChanged"
  fi
  echo
  echo "=== Confirm user_rotation write is PRESERVED in floatWindow ==="
  if grep -A50 '\.method public floatWindow' "$RS" | grep -q 'user_rotation'; then
    echo "  OK: user_rotation write preserved"
  else
    echo "  FAIL: user_rotation write missing!"
  fi
  echo
  echo "=== Confirm user_rotation write is NOT gated by modifySet ==="
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  if echo "$FW" | grep -q 'iget-boolean.*modifySet'; then
    echo "  FAIL: modifySet gate still present in floatWindow"
  else
    echo "  OK: no modifySet gate in floatWindow"
  fi
} | tee verify-report.txt
