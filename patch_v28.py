#!/usr/bin/env python3
"""Route B: original-style lock-screen orientation + per-app request override.

Design
------
Restore the original always-on fixed screenOrientation request on the overlay
window (this is what forces the keyguard/lock screen to the locked rotation),
but add a fine-grained override: when the foreground Activity explicitly calls
setRequestedOrientation(), TaskStackListener.onActivityRequestedOrientationChanged
fires (observed via the Shizuku system-uid ForeWatcher process). We tunnel this
event through the existing onFrontTaskChanged(String) IPC using a "@ORIENT@"
prefix, so no AIDL/binder interface change is needed.

On an orientation request:
  - requestedOrientation is a real request (not -1 UNSPECIFIED / not 2 USER)
      -> set appRequesting = true and make the overlay UNSPECIFIED (-1),
         so the app's request wins.
  - requestedOrientation is -1 (UNSPECIFIED) or 2 (USER)
      -> the app released its request
      -> set appRequesting = false and restore the overlay to the locked
         direction (sp.State), which also re-applies to the lock screen.

Foreground task changes (ordinary package names) remain a no-op, so switching
apps never overwrites the user's manual State (v25 fix retained).

Patches applied to the PRISTINE v23 smali produced by apktool:
  P1: floatWindow - keep modified user_rotation write (unconditional), but
      make screenOrientation follow appRequesting: -1 while an app requests,
      otherwise the locked direction i (restores lock-screen behavior).
  P2: RotationService$4.onFrontTaskChanged - no-op for package names, but
      handle "@ORIENT@<int>" messages to drive appRequesting + overlay.
  P3: RotationService - add field appRequesting and public helpers
      setOverlayOrientation(I), setAppRequesting(Z).
  P4: ForeWatcher$1 - override onActivityRequestedOrientationChanged and
      onTaskRequestedOrientationChanged, tunnel value via onFrontTaskChanged.
  P5: RotationService$3 sensor compare against sp.State (v26 fix retained).
  P6: v25 patch3 (user_rotation unconditional) retained - done in P1.
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")
RS = ROOT / "com/tile/rotation2/RotationService.smali"
RS1 = ROOT / "com/tile/rotation2/RotationService$1.smali"
RS3 = ROOT / "com/tile/rotation2/RotationService$3.smali"
RS4 = ROOT / "com/tile/rotation2/RotationService$4.smali"
FW1 = ROOT / "com/tile/rotation2/ForeWatcher$1.smali"


def add_field(text, anchor, field):
    assert text.count(anchor) == 1, "field anchor count=%d" % text.count(anchor)
    return text.replace(anchor, anchor + field, 1)


def patch_rotation_service():
    text = RS.read_text(encoding="utf-8")

    # P3a: add appRequesting instance field (default false).
    fanchor = ".field private exist:Z\n"
    text = add_field(text, fanchor, ".field private appRequesting:Z\n")

    # P6/P1: floatWindow unconditional user_rotation (drop modifySet guard)
    guard = """    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->modifySet:Z

    const/16 v1, 0x8

    const/4 v2, 0x1

    if-eqz v0, :cond_2
"""
    unguarded = """    const/16 v1, 0x8

    const/4 v2, 0x1

    nop
"""
    assert text.count(guard) == 1, "floatWindow guard count=%d" % text.count(guard)
    text = text.replace(guard, unguarded, 1)

    # P1: screenOrientation = appRequesting ? -1 : i.
    # Original: iput p1, v0, ...screenOrientation:I
    old_orient = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new_orient = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iget-boolean v3, p0, Lcom/tile/rotation2/RotationService;->appRequesting:Z

    if-eqz v3, :cond_orient_locked

    const/4 p1, -0x1

    :cond_orient_locked
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old_orient) == 1, "screenOrientation block count=%d" % text.count(old_orient)
    text = text.replace(old_orient, new_orient, 1)
    # floatWindow uses v3 now -> widen locals 5 is already enough (v0..v4). OK.

    # P3b: add helpers after floatWindow (before lambda$showSuggest$0).
    anchor = """    :goto_2
    return-void
.end method

.method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V
"""
    helpers = """    :goto_2
    return-void
.end method

.method public setOverlayOrientation(I)V
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->exist:Z

    if-nez v0, :cond_0

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->view:Landroid/widget/ImageView;

    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    invoke-interface {v0, v1, v2}, Landroid/view/WindowManager;->updateViewLayout(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    :cond_0
    return-void
.end method

.method public setAppRequesting(Z)V
    .locals 3
    iput-boolean p1, p0, Lcom/tile/rotation2/RotationService;->appRequesting:Z

    if-eqz p1, :cond_0

    const/4 v0, -0x1

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->setOverlayOrientation(I)V

    return-void

    :cond_0
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    const/16 v1, 0x63

    if-ne v0, v1, :cond_1

    const/4 v0, -0x1

    :cond_1
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->setOverlayOrientation(I)V

    return-void
.end method

.method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V
"""
    assert text.count(anchor) == 1, "helper anchor count=%d" % text.count(anchor)
    text = text.replace(anchor, helpers, 1)
    RS.write_text(text, encoding="utf-8")
    print("P1/P3/P6 OK: floatWindow follows appRequesting; helpers added")


def patch_sensor():
    text = RS3.read_text(encoding="utf-8")
    old = """    iget-object p1, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$1000(Lcom/tile/rotation2/RotationService;)I

    move-result p1

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {v0}, Lcom/tile/rotation2/RotationService;->access$1100(Lcom/tile/rotation2/RotationService;)Landroid/view/WindowManager$LayoutParams;

    move-result-object v0

    iget v0, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    if-eq p1, v0, :cond_6
"""
    new = """    iget-object p1, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$1000(Lcom/tile/rotation2/RotationService;)I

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
    assert text.count(old) == 1, "sensor block count=%d" % text.count(old)
    text = text.replace(old, new, 1)
    h = ".method public onOrientationChanged(I)V\n    .locals 2\n"
    assert text.count(h) == 1, "sensor locals count=%d" % text.count(h)
    text = text.replace(h, ".method public onOrientationChanged(I)V\n    .locals 3\n", 1)
    RS3.write_text(text, encoding="utf-8")
    print("P5 OK: sensor compares against sp.State")


def patch_callback():
    text = RS4.read_text(encoding="utf-8")
    start = text.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    end = text.index(".end method", start) + len(".end method")
    # Logic:
    #   if (!msg.startsWith("@ORIENT@")) return;   // ordinary package changes ignored
    #   int val = parseInt(msg.substring(8));
    #   boolean requesting = (val != -1 && val != 2);  // UNSPECIFIED/USER => released
    #   this$0.setAppRequesting(requesting);
    new_method = """.method public onFrontTaskChanged(Ljava/lang/String;)V
    .locals 4

    const-string v0, "@ORIENT@"

    invoke-virtual {p1, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z

    move-result v0

    if-nez v0, :cond_msg

    return-void

    :cond_msg
    const/16 v0, 0x8

    invoke-virtual {p1, v0}, Ljava/lang/String;->substring(I)Ljava/lang/String;

    move-result-object p1

    :try_start_0
    invoke-static {p1}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I

    move-result p1

    const/16 v0, 0x2

    if-eq p1, v0, :cond_release

    const/4 v0, -0x1

    if-ne p1, v0, :cond_release

    :cond_request
    const/4 v0, 0x1

    goto :goto_0

    :cond_release
    const/4 v0, 0x0

    :goto_0
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$4;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {p1, v0}, Lcom/tile/rotation2/RotationService;->setAppRequesting(Z)V
    :try_end_0
    .catch Ljava/lang/NumberFormatException; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    return-void
.end method"""
    RS4.write_text(text[:start] + new_method + text[end:], encoding="utf-8")
    print("P2 OK: onFrontTaskChanged handles @ORIENT@ messages")


def patch_forewatcher():
    text = FW1.read_text(encoding="utf-8")
    # Insert two new overrides before the final return of the class (after
    # onTaskMovedToFront method). We append right before the last ".end method"
    # of the file, which is onTaskMovedToFront's end.
    idx = text.rfind(".end method")
    assert idx != -1, "no end method found"
    methods = """

.method public onActivityRequestedOrientationChanged(II)V
    .locals 3
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    if-eqz v0, :cond_0

    return-void

    :cond_0
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v0}, Lcom/tile/rotation2/IFrontTaskCallback;->asBinder()Landroid/os/IBinder;

    move-result-object v0

    invoke-interface {v0}, Landroid/os/IBinder;->pingBinder()Z

    move-result v0

    if-nez v0, :cond_1

    return-void

    :cond_1
    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    const-string v1, "@ORIENT@"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    :try_start_0
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v1, v0}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_0
    .catch Landroid/os/RemoteException; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    return-void
.end method

.method public onTaskRequestedOrientationChanged(II)V
    .locals 3
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    if-eqz v0, :cond_0

    return-void

    :cond_0
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v0}, Lcom/tile/rotation2/IFrontTaskCallback;->asBinder()Landroid/os/IBinder;

    move-result-object v0

    invoke-interface {v0}, Landroid/os/IBinder;->pingBinder()Z

    move-result v0

    if-nez v0, :cond_1

    return-void

    :cond_1
    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    const-string v1, "@ORIENT@"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    :try_start_0
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v1, v0}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_0
    .catch Landroid/os/RemoteException; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    return-void
.end method
"""
    text = text[:idx + len(".end method")] + methods + text[idx + len(".end method"):]
    FW1.write_text(text, encoding="utf-8")
    print("P4 OK: ForeWatcher orientation callbacks added")


patch_rotation_service()
patch_sensor()
patch_callback()
patch_forewatcher()
print("All v27 (route B) patches applied.")
