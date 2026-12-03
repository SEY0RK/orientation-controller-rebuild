#!/usr/bin/env python3
"""Clean rebuild on top of ORIGINAL v23 smali. versionCode stays 24.

Strategy (breaks the dependency on unreliable system orientation callbacks):
  A) The helper overlay is ALWAYS neutral (SCREEN_ORIENTATION_UNSPECIFIED).
     It never competes with a foreground app's requested orientation, so video
     fullscreen landscape works. Manual lock is carried by Settings.System
     user_rotation (Android honours it when auto-rotate is off).
  B) Lock-screen forced orientation is handled separately and precisely:
     on SCREEN_ON we ask KeyguardManager.isKeyguardLocked(). If the keyguard is
     up, we temporarily give the overlay the locked orientation (State) so the
     keyguard renders in that orientation; on USER_PRESENT (real unlock) we set
     it back to neutral. No dependency on TaskStackListener orientation events.
  C) Keep the accepted fixes: no State overwrite on foreground switch; sensor
     suggestion compares against the real locked State (not the pinned -1).
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")
RS = ROOT / "com/tile/rotation2/RotationService.smali"
RS1 = ROOT / "com/tile/rotation2/RotationService$1.smali"
RS3 = ROOT / "com/tile/rotation2/RotationService$3.smali"
RS4 = ROOT / "com/tile/rotation2/RotationService$4.smali"


def patch_float_window():
    text = RS.read_text(encoding="utf-8")

    # Field for KeyguardManager (instance field, no initializer).
    fa = ".field private wm:Landroid/view/WindowManager;\n"
    assert text.count(fa) == 1, "field anchor"
    text = text.replace(fa, fa + """.field private keyguardManager:Landroid/app/KeyguardManager;

.field private forcedByUser:Z

.field private landscapeForce:Z

.field private lastPkg:Ljava/lang/String;

.field private needRecover:Z

.field private recoverHandler:Landroid/os/Handler;

.field private recoverRunnable:Ljava/lang/Runnable;
""", 1)

    # A1 (kg15): the overlay no longer carries a fixed orientation by itself.
    # It is always written neutral here, then enforceLock() decides:
    #   locked landscape + screen currently portrait -> SENSOR_LANDSCAPE (only
    #   portrait is rejected, landscape requests keep working)
    #   otherwise -> neutral
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    const/4 p1, -0x1

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->enforceLock()V
"""
    assert text.count(old) == 1, "screenOrientation block"
    text = text.replace(old, new, 1)

    # A2: user_rotation write unconditional (drop modifySet guard).
    guard = """    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->modifySet:Z

    const/16 v1, 0x8

    const/4 v2, 0x1

    if-eqz v0, :cond_2
"""
    unguarded = """    const/16 v1, 0x8

    const/4 v2, 0x1

    nop
"""
    assert text.count(guard) == 1, "modifySet guard"
    text = text.replace(guard, unguarded, 1)

    # A5/A6/A7: init keyguardManager + helper methods.
    # Init right after wm is stored in onServiceConnected.
    init_old = """    check-cast v0, Landroid/view/WindowManager;

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;
"""
    init_new = """    check-cast v0, Landroid/view/WindowManager;

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    const-string v0, "keyguard"

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;

    move-result-object v0

    check-cast v0, Landroid/app/KeyguardManager;

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->keyguardManager:Landroid/app/KeyguardManager;

    new-instance v0, Landroid/os/Handler;

    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;

    move-result-object v1

    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->recoverHandler:Landroid/os/Handler;

    new-instance v0, Lcom/tile/rotation2/RotationService$Recover;

    invoke-direct {v0, p0}, Lcom/tile/rotation2/RotationService$Recover;-><init>(Lcom/tile/rotation2/RotationService;)V

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->recoverRunnable:Ljava/lang/Runnable;
"""
    assert text.count(init_old) == 1, "keyguard init anchor"
    text = text.replace(init_old, init_new, 1)

    # IntentFilter: register USER_PRESENT.
    reg = """    .line 183
    const-string v1, "android.intent.action.SCREEN_ON"

    invoke-virtual {v0, v1}, Landroid/content/IntentFilter;->addAction(Ljava/lang/String;)V
"""
    reg_new = reg + """
    const-string v1, "android.intent.action.USER_PRESENT"

    invoke-virtual {v0, v1}, Landroid/content/IntentFilter;->addAction(Ljava/lang/String;)V
"""
    assert text.count(reg) == 1, "register anchor"
    text = text.replace(reg, reg_new, 1)

    # Helper methods before lambda$showSuggest$0.
    anchor = """    :goto_2
    return-void
.end method

.method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V
"""
    helpers = """    :goto_2
    return-void
.end method

.method public setLockOverlayOrientation(I)V
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->exist:Z

    if-eqz v0, :cond_0

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->view:Landroid/widget/ImageView;

    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    invoke-interface {v0, v1, v2}, Landroid/view/WindowManager;->updateViewLayout(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    :cond_0
    return-void
.end method

.method public applyLockOrientation()V
    .locals 3
    const/4 v0, 0x1

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->needRecover:Z

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    const/16 v1, 0x63

    if-ne v0, v1, :cond_apply

    const/4 v0, -0x1

    :cond_apply
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->setLockOverlayOrientation(I)V

    return-void
.end method

.method public clearLockOrientation()V
    .locals 5
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->recoverHandler:Landroid/os/Handler;

    if-eqz v0, :cond_ret

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->recoverRunnable:Ljava/lang/Runnable;

    if-eqz v1, :cond_ret

    invoke-virtual {v0, v1}, Landroid/os/Handler;->removeCallbacks(Ljava/lang/Runnable;)V

    const-wide/16 v2, 0x5dc

    invoke-virtual {v0, v1, v2, v3}, Landroid/os/Handler;->postDelayed(Ljava/lang/Runnable;J)Z

    :cond_ret
    return-void
.end method

.method public maybeClearLockOrientation()V
    .locals 1
    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->forcedByUser:Z

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->recoverOrientation()V

    return-void
.end method

.method public recoverOrientation()V
    .locals 3
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->keyguardManager:Landroid/app/KeyguardManager;

    if-eqz v0, :cond_do

    invoke-virtual {v0}, Landroid/app/KeyguardManager;->isKeyguardLocked()Z

    move-result v0

    if-eqz v0, :cond_do

    return-void

    :cond_do
    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->needRecover:Z

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V

    return-void
.end method

.method public tryRecoverOnSensor()V
    .locals 1
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->needRecover:Z

    if-eqz v0, :cond_ret

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->recoverOrientation()V

    :cond_ret
    return-void
.end method

.method public onConfigurationChanged(Landroid/content/res/Configuration;)V
    .locals 1

    invoke-super {p0, p1}, Landroid/accessibilityservice/AccessibilityService;->onConfigurationChanged(Landroid/content/res/Configuration;)V

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->enforceLock()V

    return-void
.end method

.method public enforceLock()V
    .locals 3

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    if-eqz v0, :cond_ret

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    if-eqz v0, :cond_ret

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    const/4 v2, -0x1

    const/16 v1, 0x8

    if-eq v0, v1, :cond_ls

    if-nez v0, :cond_ls

    const/4 v1, 0x0

    iput-boolean v1, p0, Lcom/tile/rotation2/RotationService;->landscapeForce:Z

    goto :do_set

    :cond_ls
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    invoke-interface {v1}, Landroid/view/WindowManager;->getDefaultDisplay()Landroid/view/Display;

    move-result-object v1

    invoke-virtual {v1}, Landroid/view/Display;->getRotation()I

    move-result v1

    and-int/lit8 v1, v1, 0x1

    if-eqz v1, :cond_land

    const/4 v1, 0x1

    iput-boolean v1, p0, Lcom/tile/rotation2/RotationService;->landscapeForce:Z

    :cond_land
    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService;->landscapeForce:Z

    if-eqz v1, :cond_noop

    const/16 v2, 0x6

    :cond_noop
    :do_set
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    if-eqz v0, :cond_ret

    iget v1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    if-ne v1, v2, :cond_ret

    invoke-virtual {p0, v2}, Lcom/tile/rotation2/RotationService;->setLockOverlayOrientation(I)V

    :cond_ret
    return-void
.end method

.method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V
"""
    assert text.count(anchor) == 1, "helper anchor"
    text = text.replace(anchor, helpers, 1)
    RS.write_text(text, encoding="utf-8")
    print("PATCH A OK: overlay always neutral; keyguard manager + helpers added")


def patch_front_task():
    text = RS4.read_text(encoding="utf-8")
    start = text.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    end = text.index(".end method", start) + len(".end method")
    new = """.method public onFrontTaskChanged(Ljava/lang/String;)V
    .locals 1

    .line 309
    iget-object v0, p0, Lcom/tile/rotation2/RotationService$4;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v0}, Lcom/tile/rotation2/RotationService;->maybeClearLockOrientation()V

    return-void
.end method"""
    RS4.write_text(text[:start] + new + text[end:], encoding="utf-8")
    print("PATCH C1 OK: onFrontTaskChanged clears stale lock orientation when unlocked")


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
    assert text.count(old) == 1, "sensor block"
    text = text.replace(old, new, 1)
    h = ".method public onOrientationChanged(I)V\n    .locals 2\n"
    assert text.count(h) == 1, "sensor locals"
    h_new = """.method public onOrientationChanged(I)V
    .locals 3
    iget-object v0, p0, Lcom/tile/rotation2/RotationService$3;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v0}, Lcom/tile/rotation2/RotationService;->tryRecoverOnSensor()V

"""
    text = text.replace(h, h_new, 1)
    RS3.write_text(text, encoding="utf-8")
    print("PATCH C2 OK: sensor compares against State")


def patch_receiver():
    text = RS1.read_text(encoding="utf-8")
    # USER_PRESENT pre-check at method entry -> maybeClearLockOrientation
    # (kg14: it must ALSO drop the manual force flag. clearLockOrientation goes
    # through floatWindow(), which keeps the fixed orientation while
    # forcedByUser is true -- so unlocking could never release a stuck force.)
    entry = """    .line 51
    invoke-virtual {p2}, Landroid/content/Intent;->getAction()Ljava/lang/String;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/String;->hashCode()I
"""
    entry_new = """    .line 51
    invoke-virtual {p2}, Landroid/content/Intent;->getAction()Ljava/lang/String;

    move-result-object v0

    const-string v1, "android.intent.action.USER_PRESENT"

    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v1

    if-nez v1, :cond_not_unlock

    iget-object v1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v1}, Lcom/tile/rotation2/RotationService;->maybeClearLockOrientation()V

    :cond_not_unlock
    invoke-virtual {v0}, Ljava/lang/String;->hashCode()I
"""
    assert text.count(entry) == 1, "receiver entry"
    text = text.replace(entry, entry_new, 1)

    # SCREEN_ON branch (pswitch_2) -> applyLockOrientation at its start.
    on = """    :pswitch_2
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$100(Lcom/tile/rotation2/RotationService;)Landroid/content/SharedPreferences;
"""
    on_new = """    :pswitch_2
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {p1}, Lcom/tile/rotation2/RotationService;->applyLockOrientation()V

    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$100(Lcom/tile/rotation2/RotationService;)Landroid/content/SharedPreferences;
"""
    assert text.count(on) == 1, "screen on branch"
    text = text.replace(on, on_new, 1)

    # SCREEN_OFF branch (pswitch_3): also apply the locked orientation, so the
    # overlay already carries it before the screen comes back on for keyguard.
    off = """    :pswitch_3
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$000(Lcom/tile/rotation2/RotationService;)Landroid/view/OrientationEventListener;

    move-result-object p1

    invoke-virtual {p1}, Landroid/view/OrientationEventListener;->disable()V
"""
    off_new = """    :pswitch_3
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$000(Lcom/tile/rotation2/RotationService;)Landroid/view/OrientationEventListener;

    move-result-object p1

    invoke-virtual {p1}, Landroid/view/OrientationEventListener;->disable()V

    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {p1}, Lcom/tile/rotation2/RotationService;->applyLockOrientation()V
"""
    assert text.count(off) == 1, "screen off branch"
    text = text.replace(off, off_new, 1)

    RS1.write_text(text, encoding="utf-8")
    print("PATCH B OK: SCREEN_OFF and SCREEN_ON both apply lock orientation; USER_PRESENT clears")


def patch_click():
    text = RS.read_text(encoding="utf-8")
    head = """.method synthetic lambda$showSuggest$1$com-tile-rotation2-RotationService([ZILandroid/view/View;)V
    .locals 2

    .line 0
    const/4 v0, 0x1
"""
    head_new = """.method synthetic lambda$showSuggest$1$com-tile-rotation2-RotationService([ZILandroid/view/View;)V
    .locals 3
    move v2, p2

    .line 0
    const/4 v0, 0x1
"""
    assert text.count(head) == 1, "click head"
    text = text.replace(head, head_new, 1)

    tail = """    :cond_0
    return-void
.end method

.method synthetic lambda$showSuggest$2$com-tile-rotation2-RotationService([Z)V
"""
    tail_new = """    :cond_0
    const/4 p1, 0x1

    iput-boolean p1, p0, Lcom/tile/rotation2/RotationService;->forcedByUser:Z

    invoke-virtual {p0, v2}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V

    return-void
.end method

.method synthetic lambda$showSuggest$2$com-tile-rotation2-RotationService([Z)V
"""
    assert text.count(tail) == 1, "click tail"
    text = text.replace(tail, tail_new, 1)
    RS.write_text(text, encoding="utf-8")
    print("PATCH D OK: clicking suggestion forces the orientation until next task switch")


def patch_accessibility_event():
    """Use the accessibility window-state event as a RELIABLE "app switched"
    signal. The original onAccessibilityEvent is an empty stub, and the service
    config never asked for any event types, so it was never called. The system
    callback (onFrontTaskChanged) that was supposed to release the forced
    orientation never fires on this device, which left forcedByUser stuck at
    true forever -> overlay kept a fixed orientation -> video fullscreen blocked.

    On every foreground-app change: clear the manual force and go neutral.
    """
    text = RS.read_text(encoding="utf-8")
    old = """.method public onAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V
    .locals 0

    return-void
.end method
"""
    new = """.method public onAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V
    .locals 4

    invoke-virtual {p1}, Landroid/view/accessibility/AccessibilityEvent;->getEventType()I

    move-result v0

    const/16 v1, 0x20

    and-int/2addr v0, v1

    if-nez v0, :cond_type_ok

    return-void

    :cond_type_ok
    invoke-virtual {p1}, Landroid/view/accessibility/AccessibilityEvent;->getPackageName()Ljava/lang/CharSequence;

    move-result-object v0

    if-nez v0, :cond_pkg

    return-void

    :cond_pkg
    invoke-interface {v0}, Ljava/lang/CharSequence;->toString()Ljava/lang/String;

    move-result-object v0

    const-string v1, "com.tile.rotation2"

    invoke-virtual {v0, v1}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z

    move-result v1

    if-eqz v1, :cond_notself

    return-void

    :cond_notself
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->lastPkg:Ljava/lang/String;

    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z

    move-result v1

    if-eqz v1, :cond_newapp

    return-void

    :cond_newapp
    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->lastPkg:Ljava/lang/String;

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->maybeClearLockOrientation()V

    return-void
.end method
"""
    assert text.count(old) == 1, "onAccessibilityEvent stub count=%d" % text.count(old)
    text = text.replace(old, new, 1)
    RS.write_text(text, encoding="utf-8")
    print("PATCH E OK: app switch (accessibility window event) releases forced orientation")


def patch_service_config():
    """Ask the accessibility service to receive TYPE_WINDOW_STATE_CHANGED.
    Without this the event callback is never invoked at all."""
    res = RS.parents[4] / "res" / "xml" / "a.xml"
    if not res.exists():
        print("WARN: service config not found at %s" % res)
        return
    text = res.read_text(encoding="utf-8")
    if "accessibilityEventTypes" in text:
        print("service config already declares event types")
        return
    anchor = 'android:accessibilityFlags='
    assert text.count(anchor) == 1, "service config anchor"
    text = text.replace(anchor, 'android:accessibilityEventTypes="typeWindowStateChanged" ' + anchor, 1)
    res.write_text(text, encoding="utf-8", newline="\n")
    print("PATCH F OK: service config now receives typeWindowStateChanged")


def write_recover_runnable():
    src = """.class final Lcom/tile/rotation2/RotationService$Recover;
.super Ljava/lang/Object;
.source "RotationService.java"

# interfaces
.implements Ljava/lang/Runnable;


# instance fields
.field final synthetic this$0:Lcom/tile/rotation2/RotationService;


# direct methods
.method constructor <init>(Lcom/tile/rotation2/RotationService;)V
    .locals 0

    iput-object p1, p0, Lcom/tile/rotation2/RotationService$Recover;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public run()V
    .locals 1

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$Recover;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v0}, Lcom/tile/rotation2/RotationService;->recoverOrientation()V

    return-void
.end method
"""
    p = ROOT / "com/tile/rotation2/RotationService$Recover.smali"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(src)
    print("NEW CLASS OK: RotationService$Recover runnable")


patch_float_window()
patch_front_task()
patch_sensor()
patch_receiver()
# patch_click() intentionally NOT applied in kg15: no latched force
patch_accessibility_event()
patch_service_config()
write_recover_runnable()
print("All fresh v24 patches applied.")
