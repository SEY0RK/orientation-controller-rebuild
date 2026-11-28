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

Both patches are minimal and preserve all other original functionality.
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
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("PATCH 1 OK: floatWindow screenOrientation -> UNSPECIFIED (-1)")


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
