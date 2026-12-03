#!/usr/bin/env python3
"""Stage-1 experiment: hold a "landscape only" request on the overlay whenever the
user locked landscape, and stay neutral otherwise.

Nothing else is changed -- this build exists purely to find out which
ActivityInfo constant Samsung's WindowManager actually honours for an
ACCESSIBILITY_OVERLAY window:

    11 = SCREEN_ORIENTATION_USER_LANDSCAPE    (landscape, may flip 90/270)
     6 = SCREEN_ORIENTATION_SENSOR_LANDSCAPE  (landscape, may flip)
     0 = SCREEN_ORIENTATION_LANDSCAPE         (pinned 90, no flip)

Usage: patch_arb.py <smali-dir> <value>
"""
import sys
from pathlib import Path

smali_dir = Path(sys.argv[1])
value = int(sys.argv[2], 0)
assert 0 <= value <= 11, "unexpected candidate value"

RS = smali_dir / "com/tile/rotation2/RotationService.smali"
text = RS.read_text(encoding="utf-8")

OLD = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""

# p1 is dead after this point (re-loaded by `iget-boolean p1, exist` two lines
# below), so it is safe to reuse it as the value register.
NEW = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    const/16 v1, 0x8

    if-eq p1, v1, :arb_landscape

    if-nez p1, :arb_landscape

    const/4 p1, -0x1

    goto :arb_write

    :arb_landscape
    const/16 p1, 0x%02x

    :arb_write
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
""" % value

assert text.count(OLD) == 1, "screenOrientation anchor count=%d" % text.count(OLD)
text = text.replace(OLD, NEW, 1)
RS.write_text(text, encoding="utf-8")
print("ARB PATCH OK: State 0/8 -> overlay %d, otherwise neutral (-1)" % value)
