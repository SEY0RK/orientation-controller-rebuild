#!/usr/bin/env bash
set -u
RS="verify_out/smali/com/tile/rotation2/RotationService.smali"
RS3='verify_out/smali/com/tile/rotation2/RotationService$3.smali'
RS4='verify_out/smali/com/tile/rotation2/RotationService$4.smali'
FW1='verify_out/smali/com/tile/rotation2/ForeWatcher$1.smali'
{
  echo "=== Route B verification ==="
  echo "--- appRequesting field ---"
  grep -n 'appRequesting' "$RS" | head -5
  echo "--- floatWindow: screenOrientation follows appRequesting ---"
  FW=$(awk '/\.method public floatWindow/,/\.end method/' "$RS")
  if echo "$FW" | grep -q 'appRequesting'; then echo "  OK: floatWindow reads appRequesting"; else echo "  FAIL"; fi
  if echo "$FW" | grep -q 'const/4 p1, -0x1'; then echo "  OK: can set -1 for app request"; else echo "  FAIL"; fi
  echo "--- helpers ---"
  for M in setOverlayOrientation setAppRequesting; do
    if grep -q "method public $M" "$RS"; then echo "  OK: $M"; else echo "  FAIL: $M"; fi
  done
  echo "--- sensor compares State ---"
  S=$(awk '/\.method public onOrientationChanged/,/\.end method/' "$RS3")
  if echo "$S" | grep -q '"State"' && ! echo "$S" | grep -q 'access\$1100'; then echo "  OK: uses State, not layoutParams"; else echo "  FAIL"; fi
  echo "--- callback handles @ORIENT@ ---"
  C=$(awk '/\.method public onFrontTaskChanged/,/\.end method/' "$RS4")
  if echo "$C" | grep -q '@ORIENT@' && echo "$C" | grep -q 'setAppRequesting'; then echo "  OK"; else echo "  FAIL"; fi
  echo "--- ForeWatcher orientation callbacks ---"
  if grep -q 'onActivityRequestedOrientationChanged' "$FW1"; then echo "  OK: onActivityRequestedOrientationChanged"; else echo "  FAIL"; fi
  if grep -q '@ORIENT@' "$FW1"; then echo "  OK: tunnels via @ORIENT@"; else echo "  FAIL"; fi
} | tee verify-report.txt
