#!/usr/bin/env python3
"""Apply minimal smali patches to Orientation Controller v23.

Patch 1 (RotationService.floatWindow):
  The helper overlay window requests a fixed orientation via
  LayoutParams.screenOrientation.  That persistent request suppresses
  foreground apps' own orientation requests (e.g. video fullscreen).
  Change it to SCREEN_ORIENTATION_UNSPECIFIED (-1) so the overlay is only
  the suggestion button carrier.  Orientation lock is then governed solely
  by Settings.System.user_rotation, which Android honours when auto-rotate
  is off: an app's explicit request temporarily wins, and the display
  returns to user_rotation when the app releases its request.

Patch 2 (RotationService$4.onFrontTaskChanged):
  The original code overwrites the user's manual "State" with GState /
  per-app values on every foreground task change, losing the manual lock.
  Make the callback a no-op: foreground switching never touches State.

Patch 3 (RotationService.floatWindow):
  The user_rotation write is currently gated behind the "modifySet" toggle,
  which defaults to false.  With patch 1 removing the overlay window's
  fixed orientation request, a user with modifySet=false would lose the
  manual lock entirely.  Make the user_rotation write unconditional so the
  suggestion button always establishes a real global lock.  WRITE_SETTINGS
  is granted by the bundled Shizuku starter.sh; if it is ever unavailable,
  the existing SecurityException catch keeps the app from crashing.

All three patches are minimal and preserve all other original functionality.
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")


def patch_float_window(path):
    text = path.read_text(encoding="utf-8")
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    const/4 p1, -0x1

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old) == 1, "floatWindow: expected exactly 1 screenOrientation write, found %d" % text.count(old)
    text = text.replace(old, new, 1)

    # Patch 3: make user_rotation write unconditional by dropping the
    # "if (modifySet) ..." guard. In smali this is the first `if-eqz v0, :cond_2`
    # in floatWindow, reached right after reading the modifySet field.
    guard = """    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->modifySet:Z

    const/16 v1, 0x8

    const/4 v2, 0x1

    if-eqz v0, :cond_2
"""
    unguarded = """    const/16 v1, 0x8

    const/4 v2, 0x1

    nop
"""
    assert text.count(guard) == 1, "floatWindow: expected exactly 1 modifySet guard, found %d" % text.count(guard)
    text = text.replace(guard, unguarded, 1)
    path.write_text(text, encoding="utf-8")
    print("PATCH 1 OK: floatWindow screenOrientation -> UNSPECIFIED (-1)")
    print("PATCH 3 OK: floatWindow user_rotation write no longer gated by modifySet")


def patch_front_task(path):
    text = path.read_text(encoding="utf-8")
    start = text.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    end = text.index(".end method", start) + len(".end method")
    new_method = """.method public onFrontTaskChanged(Ljava/lang/String;)V
    .locals 0

    .line 309
    return-void
.end method"""
    text = text[:start] + new_method + text[end:]
    path.write_text(text, encoding="utf-8")
    print("PATCH 2 OK: onFrontTaskChanged -> no-op")


patch_float_window(ROOT / "com/tile/rotation2/RotationService.smali")
patch_front_task(ROOT / "com/tile/rotation2/RotationService$4.smali")
print("All patches applied.")
