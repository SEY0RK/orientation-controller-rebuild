#!/usr/bin/env python3
"""Original v23 + exactly one rule: portrait locks release the overlay.

Locked portrait (State 1 / 9) leaves the helper window UNSPECIFIED, so an app's
landscape request (video fullscreen) can win. Locked landscape keeps the
original fixed overlay behaviour. Everything else stays original:
  - user_rotation write keeps its original modifySet switch
  - foreground switch keeps original behaviour
  - lock screen / unlock keep original behaviour
  - suggestion bubble comparison follows the stored State so it does not spam
    now that the overlay no longer carries the portrait value.

Usage: patch_orig_portfree.py <smali-dir>
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")
RS = ROOT / "com/tile/rotation2/RotationService.smali"
RS3 = ROOT / "com/tile/rotation2/RotationService$3.smali"


def patch_overlay():
    text = RS.read_text(encoding="utf-8")
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    const/4 v3, 0x1

    const/16 v4, 0x9

    if-eq p1, v3, :portfree_keep

    if-eq p1, v4, :portfree_keep

    const/4 p1, -0x1

    :portfree_keep
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old) == 1, "screenOrientation anchor count=%d" % text.count(old)
    RS.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("PORTFREE OK: State 1/9 overlay -> -1; State 0/8 unchanged")


def patch_sensor_compare():
    text = RS3.read_text(encoding="utf-8")
    old = """    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$1000(Lcom/tile/rotation2/RotationService;)I

    move-result p1

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {v0}, Lcom/tile/rotation2/RotationService;->access$1100(Lcom/tile/rotation2/RotationService;)Landroid/view/WindowManager$LayoutParams;

    move-result-object v0

    iget v0, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    if-eq p1, v0, :cond_6
"""
    new = """    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$1000(Lcom/tile/rotation2/RotationService;)I

    move-result p1

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {v0}, Lcom/tile/rotation2/RotationService;->access$100(Lcom/tile/rotation2/RotationService;)Landroid/content/SharedPreferences;

    move-result-object v0

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    if-eq p1, v0, :cond_6
"""
    assert text.count(old) == 1, "sensor compare anchor count=%d" % text.count(old)
    text = text.replace(old, new, 1)
    h = ".method public onOrientationChanged(I)V\n    .locals 2\n"
    assert text.count(h) == 1, "sensor locals anchor"
    text = text.replace(h, ".method public onOrientationChanged(I)V\n    .locals 3\n", 1)
    RS3.write_text(text, encoding="utf-8")
    print("PORTFREE OK: suggestion compares stored State, not the released overlay")


if __name__ == "__main__":
    patch_overlay()
    patch_sensor_compare()
