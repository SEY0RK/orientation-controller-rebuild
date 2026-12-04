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

.field private needRecover:Z

.field private recoverHandler:Landroid/os/Handler;

.field private recoverRunnable:Ljava/lang/Runnable;
""", 1)

    # A1: overlay stays neutral (app requests always win). Reverted from kg5:
    # pinning the overlay to a fixed landscape value blocked apps that ask for
    # landscape-with-sensor and broke full-screen video.
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    # Portrait lock (1 / 9): stay neutral ONLY while no manual suggestion has
    # been tapped. This keeps the accepted pass-through for video fullscreen.
    # Once the user taps a rotation suggestion (forcedByUser == true), honour
    # the chosen orientation so the rotation and the bubble position take
    # effect. The internal poll clears forcedByUser on fullscreen exit.
    const/4 v1, 0x1

    if-eq p1, v1, :cond_manual_check

    const/16 v1, 0x9

    if-ne p1, v1, :cond_manual_check

    goto :cond_neutral

    :cond_manual_check
    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService;->forcedByUser:Z

    if-nez v1, :cond_neutral

    # manual override active: keep p1 (the suggested orientation)
    goto :cond_keep

    :cond_neutral
    const/4 p1, -0x1

    :cond_keep
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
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
    .locals 3
    invoke-super {p0, p1}, Landroid/accessibilityservice/AccessibilityService;->onConfigurationChanged(Landroid/content/res/Configuration;)V

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    if-nez v0, :cond_1

    return-void

    :cond_1
    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    const/16 v1, 0x63

    if-ne v0, v1, :cond_2

    return-void

    :cond_2
    const/16 v1, 0x8

    if-eq v0, v1, :cond_3

    if-nez v0, :cond_3

    const/4 v1, 0x1

    goto :cond_cmp

    :cond_3
    const/4 v1, 0x2

    :cond_cmp
    iget v2, p1, Landroid/content/res/Configuration;->orientation:I

    if-eq v1, v2, :cond_ret

    invoke-static {p0, v0}, Lcom/tile/rotation2/RotationService;->access$1200(Lcom/tile/rotation2/RotationService;I)V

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
    # USER_PRESENT pre-check at method entry -> clearLockOrientation.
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

    invoke-virtual {v1}, Lcom/tile/rotation2/RotationService;->clearLockOrientation()V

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


def patch_service_polling():
    """Supplement: detect 'left fullscreen' inside RotationService itself.

    The accepted 596f5e4 base is left untouched. The only addition: when the
    user has manually taken over orientation from the suggestion bubble
    (forcedByUser == true), poll the focused Activity's real
    requestedOrientation via Shizuku. A transition from a landscape request
    to a non-landscape request means the fullscreen app released, so clear the
    manual takeover and let 596f5e4's neutral overlay pass the next fullscreen
    through again.

    This avoids ForeWatcher's binder callback, which Android 16 blocks
    (Appop Denial on intent.Rotate.sendBinder, uid 2000).
    """
    text = RS.read_text(encoding="utf-8")

    # 1) new fields
    fa = ".field private forcedByUser:Z\n"
    assert text.count(fa) == 1, "forcedByUser field"
    text = text.replace(fa, fa + """
.field private lastLandscapeSeen:Z

.field private pollHandler:Landroid/os/Handler;

.field private pollRunnable:Ljava/lang/Runnable;
""", 1)

    # 2) start polling right after the existing recover runnable is created
    init_anchor = "    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->recoverRunnable:Ljava/lang/Runnable;\n"
    assert text.count(init_anchor) == 1, "recover runnable anchor"
    text = text.replace(init_anchor, init_anchor + """
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->startOrientationPolling()V
""", 1)

    # 3) helper methods before lambda$showSuggest$0
    helpers = """
.method public startOrientationPolling()V
    .locals 2
    new-instance v0, Landroid/os/Handler;

    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;

    move-result-object v1

    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->pollHandler:Landroid/os/Handler;

    new-instance v0, Lcom/tile/rotation2/RotationService$OrientationPoll;

    invoke-direct {v0, p0}, Lcom/tile/rotation2/RotationService$OrientationPoll;-><init>(Lcom/tile/rotation2/RotationService;)V

    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->pollRunnable:Ljava/lang/Runnable;

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->scheduleOrientationPoll(Ljava/lang/Runnable;)V

    return-void
.end method

.method public scheduleOrientationPoll(Ljava/lang/Runnable;)V
    .locals 4
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->pollHandler:Landroid/os/Handler;

    if-eqz v0, :cond_done

    const-wide/16 v2, 0x3e8

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->pollHandler:Landroid/os/Handler;

    invoke-virtual {v1, p1, v2, v3}, Landroid/os/Handler;->postDelayed(Ljava/lang/Runnable;J)Z

    :cond_done
    return-void
.end method

.method public readTopRequestedOrientation()Ljava/lang/String;
    .locals 8
    const/4 v0, 0x3

    new-array v0, v0, [Ljava/lang/String;

    const/4 v1, 0x0

    const-string v2, "sh"

    aput-object v2, v0, v1

    const/4 v1, 0x1

    const-string v2, "-c"

    aput-object v2, v0, v1

    const/4 v1, 0x2

    const-string v2, "dumpsys activity activities | /system/bin/grep -m1 requestedOrientation="

    aput-object v2, v0, v1

    const/4 v2, 0x0

    :try_start_0
    const/4 v1, 0x0

    invoke-static {v0, v1, v1}, Lrikka/shizuku/Shizuku;->newProcess([Ljava/lang/String;[Ljava/lang/String;Ljava/lang/String;)Lrikka/shizuku/ShizukuRemoteProcess;

    move-result-object v0

    invoke-virtual {v0}, Lrikka/shizuku/ShizukuRemoteProcess;->getInputStream()Ljava/io/InputStream;

    move-result-object v1

    new-instance v3, Ljava/io/BufferedReader;

    new-instance v4, Ljava/io/InputStreamReader;

    invoke-direct {v4, v1}, Ljava/io/InputStreamReader;-><init>(Ljava/io/InputStream;)V

    invoke-direct {v3, v4}, Ljava/io/BufferedReader;-><init>(Ljava/io/Reader;)V

    invoke-virtual {v3}, Ljava/io/BufferedReader;->readLine()Ljava/lang/String;

    move-result-object v2

    invoke-virtual {v0}, Lrikka/shizuku/ShizukuRemoteProcess;->waitFor()I
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :cond_null

    if-eqz v2, :cond_null

    const-string v3, "requestedOrientation="

    invoke-virtual {v2, v3}, Ljava/lang/String;->indexOf(Ljava/lang/String;)I

    move-result v3

    const/4 v4, -0x1

    if-eq v3, v4, :cond_null

    invoke-virtual {v2, v3}, Ljava/lang/String;->substring(I)Ljava/lang/String;

    move-result-object v2

    return-object v2

    :cond_null
    const/4 v2, 0x0

    return-object v2
.end method

.method public checkTopOrientation()V
    .locals 2
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->forcedByUser:Z

    if-nez v0, :cond_done

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->readTopRequestedOrientation()Ljava/lang/String;

    move-result-object v0

    if-eqz v0, :cond_done

    const-string v1, "LANDSCAPE"

    invoke-virtual {v0, v1}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z

    move-result v0

    if-eqz v0, :cond_release

    const/4 v0, 0x1

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscapeSeen:Z

    return-void

    :cond_release
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscapeSeen:Z

    if-nez v0, :cond_done

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscapeSeen:Z

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->maybeClearLockOrientation()V

    :cond_done
    return-void
.end method

"""
    anchor = ".method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V\n"
    assert text.count(anchor) == 1, "helper anchor"
    text = text.replace(anchor, helpers + anchor, 1)
    RS.write_text(text, encoding="utf-8")

    poll = """.class final Lcom/tile/rotation2/RotationService$OrientationPoll;
.super Ljava/lang/Object;
.source "RotationService.java"

# interfaces
.implements Ljava/lang/Runnable;


# instance fields
.field final synthetic this$0:Lcom/tile/rotation2/RotationService;


# direct methods
.method public constructor <init>(Lcom/tile/rotation2/RotationService;)V
    .locals 0

    iput-object p1, p0, Lcom/tile/rotation2/RotationService$OrientationPoll;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method


# virtual methods
.method public run()V
    .locals 1

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$OrientationPoll;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v0}, Lcom/tile/rotation2/RotationService;->checkTopOrientation()V

    iget-object v0, p0, Lcom/tile/rotation2/RotationService$OrientationPoll;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v0, p0}, Lcom/tile/rotation2/RotationService;->scheduleOrientationPoll(Ljava/lang/Runnable;)V

    return-void
.end method
"""
    with open(ROOT / "com/tile/rotation2/RotationService$OrientationPoll.smali", "w", encoding="utf-8", newline="\n") as f:
        f.write(poll)
    print("PATCH P OK: orientation-release polling inside RotationService")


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



def verify_no_private_virtual_call():
    """Guard: ART rejects the whole class if invoke-virtual targets a private
    method in the same class (VerifyError -> repeated service crashes)."""
    import re
    text = RS.read_text(encoding="utf-8")
    private = set(re.findall(r"^\.method private (\w+\([^)]*\)[^$]*)$", text, re.M))
    # normalise: name only
    private_names = {m.split("(")[0] for m in private}
    bad = []
    for line_no, line in enumerate(text.splitlines(), 1):
        m = re.search(r"invoke-(?:virtual|super|interface).*?RotationService;->(\w+)\(", line)
        if m and m.group(1) in private_names:
            bad.append((line_no, line.strip()))
    if bad:
        for n, l in bad:
            print("VERIFY FAIL line %d: %s" % (n, l))
        raise SystemExit("VerifyError guard: private method invoked as virtual")
    print("VERIFY OK: no private method called via invoke-virtual")


patch_float_window()
patch_front_task()
patch_sensor()
patch_receiver()
patch_click()
write_recover_runnable()
patch_service_polling()
verify_no_private_virtual_call()
print("KG7-596f5e4 base + orientation-release polling applied.")
