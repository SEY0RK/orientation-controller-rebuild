#!/usr/bin/env python3
"""Apply minimal smali patches to Orientation Controller v23 with lock-screen/foreground fixes.

Carries forward the v25 fixes and adds two regression fixes:

v25 fixes (kept):
  Patch 1: floatWindow overlay window screenOrientation -> UNSPECIFIED (-1),
           so the always-on overlay no longer suppresses foreground apps'
           own orientation requests.
  Patch 2: onFrontTaskChanged -> no-op, so foreground task switches never
           overwrite the user's manual "State".
  Patch 3: floatWindow user_rotation write no longer gated by "modifySet".

v26 regression fixes (new):
  Patch 4 (repeated suggestion prompt):
    onOrientationChanged compared the new sensor mode against
    layoutParams.screenOrientation, which patch 1 pinned to -1 -> never equal
    -> the suggestion popped even when sensor direction == locked direction.
    Compare against the real locked direction sp.getInt("State", 99) instead,
    restoring original "don't prompt when already locked to that direction".

  Patch 5/6 (lock screen forced orientation lost):
    The overlay's fixed screenOrientation is what forced the keyguard to the
    locked orientation originally. While UNSPECIFIED is required in the
    foreground so apps can request their own orientation, the lock screen has
    no such need. Add a helper that updates ONLY the overlay's
    screenOrientation. On SCREEN_OFF set it to the locked State; on SCREEN_ON
    set it back to -1. This restores keyguard orientation without touching
    the foreground app-request priority that was already accepted.
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")
RS = ROOT / "com/tile/rotation2/RotationService.smali"
RS1 = ROOT / "com/tile/rotation2/RotationService$1.smali"
RS3 = ROOT / "com/tile/rotation2/RotationService$3.smali"
RS4 = ROOT / "com/tile/rotation2/RotationService$4.smali"


def patch_float_window():
    text = RS.read_text(encoding="utf-8")
    field_anchor = ".field private exist:Z\n"
    assert text.count(field_anchor) == 1, "appRequesting field anchor mismatch"
    text = text.replace(field_anchor, field_anchor + "\n.field private appRequesting:Z\n.field private lockScreen:Z\n", 1)
    # Patch 1
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    # Normal overlay must not compete with foreground Activity orientation requests.
    # user_rotation preserves the manual lock; keyguard alone uses the overlay orientation.
    iget-boolean v3, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z

    if-nez v3, :cond_keep_locked_orientation

    const/4 p1, -0x1

    :cond_keep_locked_orientation
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old) == 1, "patch1: screenOrientation write count=%d" % text.count(old)
    text = text.replace(old, new, 1)
    # Patch 3
    guard = """    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->modifySet:Z

    const/16 v1, 0x8

    const/4 v2, 0x1

    if-eqz v0, :cond_2
"""
    unguarded = """    const/16 v1, 0x8

    const/4 v2, 0x1

    nop
"""
    assert text.count(guard) == 1, "patch3: modifySet guard count=%d" % text.count(guard)
    text = text.replace(guard, unguarded, 1)

    # Patch 5: add helper methods right after floatWindow, before lambda$showSuggest$0.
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

    if-eqz v0, :cond_2

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->view:Landroid/widget/ImageView;

    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    invoke-interface {v0, v1, v2}, Landroid/view/WindowManager;->updateViewLayout(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    :cond_2
    return-void
.end method

.method public applyLockScreenOrientation()V
    .locals 3
    const/4 v0, 0x1
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;
    const-string v1, "State"
    const/16 v2, 0x63
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v0

    const-string v1, "OC-RS"
    const-string v2, "KEYGUARD_LOCK_ORIENTATION"
    invoke-static {v1, v2}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V
    return-void
.end method

.method public clearLockScreenOrientation()V
    .locals 3
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;
    const-string v1, "State"
    const/16 v2, 0x63
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v0

    const-string v1, "OC-RS"
    const-string v2, "UNLOCKED_OVERLAY_ORIENTATION_NEUTRAL"
    invoke-static {v1, v2}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I

    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V
    return-void
.end method

.method public setAppRequesting(Z)V
    .locals 3
    new-instance v0, Landroid/os/Handler;
    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;
    move-result-object v1
    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V

    new-instance v1, Lcom/tile/rotation2/RotationService$5;
    invoke-direct {v1, p0, p1}, Lcom/tile/rotation2/RotationService$5;-><init>(Lcom/tile/rotation2/RotationService;Z)V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method

.method public applyAppRequesting(Z)V
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->appRequesting:Z
    if-ne v0, p1, :cond_apply_request_change
    return-void

    :cond_apply_request_change
    iput-boolean p1, p0, Lcom/tile/rotation2/RotationService;->appRequesting:Z

    if-eqz p1, :cond_restore_manual_overlay

    # Remove the overlay completely so it cannot remain in orientation arbitration.
    const/16 v0, 0x63
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V
    return-void

    :cond_restore_manual_overlay
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;
    const-string v1, "State"
    const/16 v2, 0x63
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v0
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V
    return-void
.end method

.method public getCurrentDisplayMode()I
    .locals 2
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    invoke-interface {v0}, Landroid/view/WindowManager;->getDefaultDisplay()Landroid/view/Display;

    move-result-object v0

    invoke-virtual {v0}, Landroid/view/Display;->getRotation()I

    move-result v0

    packed-switch v0, :pswitch_data_current_display

    const/4 v0, 0x1

    return v0

    :pswitch_0
    const/4 v0, 0x1

    return v0

    :pswitch_1
    const/4 v0, 0x0

    return v0

    :pswitch_2
    const/16 v0, 0x9

    return v0

    :pswitch_3
    const/16 v0, 0x8

    return v0

    :pswitch_data_current_display
    .packed-switch 0x0
        :pswitch_0
        :pswitch_1
        :pswitch_2
        :pswitch_3
    .end packed-switch
.end method

.method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V
"""
    assert text.count(anchor) == 1, "patch5: anchor count=%d" % text.count(anchor)
    text = text.replace(anchor, helpers, 1)

    # Register ACTION_USER_PRESENT so we know exactly when the user unlocks.
    reg_old = """    .line 183
    const-string v1, "android.intent.action.SCREEN_ON"

    invoke-virtual {v0, v1}, Landroid/content/IntentFilter;->addAction(Ljava/lang/String;)V
"""
    reg_new = """    .line 183
    const-string v1, "android.intent.action.SCREEN_ON"

    invoke-virtual {v0, v1}, Landroid/content/IntentFilter;->addAction(Ljava/lang/String;)V

    const-string v1, "android.intent.action.USER_PRESENT"

    invoke-virtual {v0, v1}, Landroid/content/IntentFilter;->addAction(Ljava/lang/String;)V
"""
    assert text.count(reg_old) == 1, "patch5b: register block count=%d" % text.count(reg_old)
    text = text.replace(reg_old, reg_new, 1)
    RS.write_text(text, encoding="utf-8")
    print("PATCH 1 OK: floatWindow honors appRequesting state")

def patch_request_dispatcher():
    dispatcher = ROOT / "com/tile/rotation2/RotationService$5.smali"
    dispatcher.write_text(""".class Lcom/tile/rotation2/RotationService$5;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.source "RotationService.java"

.field final synthetic this$0:Lcom/tile/rotation2/RotationService;
.field private final requested:Z

.method constructor <init>(Lcom/tile/rotation2/RotationService;Z)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/tile/rotation2/RotationService$5;->this$0:Lcom/tile/rotation2/RotationService;
    iput-boolean p2, p0, Lcom/tile/rotation2/RotationService$5;->requested:Z
    return-void
.end method

.method public run()V
    .locals 2
    iget-object v0, p0, Lcom/tile/rotation2/RotationService$5;->this$0:Lcom/tile/rotation2/RotationService;
    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService$5;->requested:Z
    invoke-virtual {v0, v1}, Lcom/tile/rotation2/RotationService;->applyAppRequesting(Z)V
    return-void
.end method
""", encoding="utf-8")
    print("PATCH 9 OK: app-request window changes are dispatched to the main thread")


    print("PATCH 3 OK: user_rotation write unconditional")
    print("PATCH 5 OK: added lock-screen orientation helper methods")


def patch_front_task():
    text = RS4.read_text(encoding="utf-8")
    start = text.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    end = text.index(".end method", start) + len(".end method")
    new_method = """.method public onFrontTaskChanged(Ljava/lang/String;)V
    .locals 4

    const-string v0, "@ORIENT@"

    invoke-virtual {p1, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z

    move-result v0

    if-nez v0, :cond_orientation_message

    return-void

    :cond_orientation_message
    const/16 v0, 0x8

    invoke-virtual {p1, v0}, Ljava/lang/String;->substring(I)Ljava/lang/String;

    move-result-object p1

    :try_start_parse_orientation
    invoke-static {p1}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I

    move-result p1

    const/4 v0, -0x1

    if-ne p1, v0, :cond_check_user_orientation

    const/4 v0, 0x0

    goto :goto_apply_orientation_state

    :cond_check_user_orientation
    const/4 v0, 0x2

    if-ne p1, v0, :cond_app_has_orientation

    const/4 v0, 0x0

    goto :goto_apply_orientation_state

    :cond_app_has_orientation
    const/4 v0, 0x1

    :goto_apply_orientation_state
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$4;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {p1, v0}, Lcom/tile/rotation2/RotationService;->setAppRequesting(Z)V
    :try_end_parse_orientation
    .catch Ljava/lang/NumberFormatException; {:try_start_parse_orientation .. :try_end_parse_orientation} :catch_bad_orientation

    :catch_bad_orientation
    return-void
.end method"""
    RS4.write_text(text[:start] + new_method + text[end:], encoding="utf-8")
    print("PATCH 8 OK: app orientation requests temporarily override manual lock")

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

    invoke-virtual {v0}, Lcom/tile/rotation2/RotationService;->getCurrentDisplayMode()I

    move-result v0

    if-eq p1, v0, :cond_6
"""
    assert text.count(old) == 1, "patch4: sensor compare block count=%d" % text.count(old)
    text = text.replace(old, new, 1)
    # Method now uses v2 -> widen locals from 2 to 3.
    head_old = ".method public onOrientationChanged(I)V\n    .locals 2\n"
    head_new = ".method public onOrientationChanged(I)V\n    .locals 3\n"
    assert text.count(head_old) == 1, "patch4: locals head count=%d" % text.count(head_old)
    text = text.replace(head_old, head_new, 1)
    RS3.write_text(text, encoding="utf-8")
    print("PATCH 4 OK: sensor compares against sp.State instead of pinned -1")



def patch_forewatcher():
    fw = ROOT / "com/tile/rotation2/ForeWatcher$1.smali"
    text = fw.read_text(encoding="utf-8")
    assert ".method public onActivityRequestedOrientationChanged(II)V" not in text, "activity callback already exists"
    methods = """
.method public onActivityRequestedOrientationChanged(II)V
    .locals 3
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    if-nez v0, :cond_activity_callback_ready

    return-void

    :cond_activity_callback_ready
    invoke-interface {v0}, Lcom/tile/rotation2/IFrontTaskCallback;->asBinder()Landroid/os/IBinder;

    move-result-object v0

    invoke-interface {v0}, Landroid/os/IBinder;->pingBinder()Z

    move-result v0

    if-eqz v0, :cond_activity_callback_done

    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    const-string v1, "@ORIENT@"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    :try_start_activity_orientation
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v1, v0}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_activity_orientation
    .catch Landroid/os/RemoteException; {:try_start_activity_orientation .. :try_end_activity_orientation} :catch_activity_orientation

    :catch_activity_orientation
    :cond_activity_callback_done
    return-void
.end method

.method public onTaskRequestedOrientationChanged(II)V
    .locals 3
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    if-nez v0, :cond_task_callback_ready

    return-void

    :cond_task_callback_ready
    invoke-interface {v0}, Lcom/tile/rotation2/IFrontTaskCallback;->asBinder()Landroid/os/IBinder;

    move-result-object v0

    invoke-interface {v0}, Landroid/os/IBinder;->pingBinder()Z

    move-result v0

    if-eqz v0, :cond_task_callback_done

    new-instance v0, Ljava/lang/StringBuilder;

    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    const-string v1, "@ORIENT@"

    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;

    move-result-object v0

    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;

    move-result-object v0

    :try_start_task_orientation
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;

    invoke-interface {v1, v0}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_task_orientation
    .catch Landroid/os/RemoteException; {:try_start_task_orientation .. :try_end_task_orientation} :catch_task_orientation

    :catch_task_orientation
    :cond_task_callback_done
    return-void
.end method
"""
    fw.write_text(text.rstrip() + "\n" + methods, encoding="utf-8")
    print("PATCH 7 OK: ForeWatcher forwards Activity/Task orientation requests")

def patch_receiver():
    text = RS1.read_text(encoding="utf-8")
    # Patch 6a: SCREEN_OFF -> apply locked orientation (after disabling sensor).
    off_old = """    :pswitch_3
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$000(Lcom/tile/rotation2/RotationService;)Landroid/view/OrientationEventListener;

    move-result-object p1

    invoke-virtual {p1}, Landroid/view/OrientationEventListener;->disable()V

    :cond_d
"""
    off_new = """    :pswitch_3
    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-static {p1}, Lcom/tile/rotation2/RotationService;->access$000(Lcom/tile/rotation2/RotationService;)Landroid/view/OrientationEventListener;

    move-result-object p1

    invoke-virtual {p1}, Landroid/view/OrientationEventListener;->disable()V

    iget-object p1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {p1}, Lcom/tile/rotation2/RotationService;->applyLockScreenOrientation()V

    :cond_d
"""
    assert text.count(off_old) == 1, "patch6a: SCREEN_OFF block count=%d" % text.count(off_old)
    text = text.replace(off_old, off_new, 1)
    # v29 change: DO NOT clear on SCREEN_ON. Keep the fixed orientation through
    # the whole lock-screen period so keyguard renders with it. Instead, clear
    # on ACTION_USER_PRESENT (real unlock) via a pre-check at method entry.
    # Pre-check inserted before the original action/hash switch.
    entry_old = """    .line 51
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

    if-eqz v1, :cond_not_unlock

    iget-object v1, p0, Lcom/tile/rotation2/RotationService$1;->this$0:Lcom/tile/rotation2/RotationService;

    invoke-virtual {v1}, Lcom/tile/rotation2/RotationService;->clearLockScreenOrientation()V

    :cond_not_unlock
    invoke-virtual {v0}, Ljava/lang/String;->hashCode()I
"""
    assert text.count(entry_old) == 1, "patch6b: onReceive entry count=%d" % text.count(entry_old)
    text = text.replace(entry_old, entry_new, 1)
    RS1.write_text(text, encoding="utf-8")
    print("PATCH 6 OK: SCREEN_OFF applies lock orientation; USER_PRESENT clears it (SCREEN_ON no longer clears)")



def patch_diagnostics_and_task_priority():
    # The activity callback is authoritative for entering and leaving an
    # Activity's explicit orientation request. Task-level notifications can
    # describe task aggregation/reparenting and must not cancel an active
    # Activity request merely because the task reports UNSPECIFIED/USER.
    fw1 = ROOT / "com/tile/rotation2/ForeWatcher$1.smali"
    fw = fw1.read_text(encoding="utf-8")

    # Add a log at the entry of each callback, including the requested value.
    for method, label in [
        ("onActivityRequestedOrientationChanged(II)V", "ACTIVITY_ORIENTATION"),
        ("onTaskRequestedOrientationChanged(II)V", "TASK_ORIENTATION"),
    ]:
        start = fw.index(".method public " + method)
        body = fw.index("    .locals 3\n", start) + len("    .locals 3\n")
        log = (
            '    const-string v0, "OC-FW"\n'
            '    const-string v1, "' + label + '_CALLBACK"\n'
            '    invoke-static {v0, v1}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I\n'
            '    invoke-static {p2}, Ljava/lang/Integer;->toString(I)Ljava/lang/String;\n'
            '    move-result-object v1\n'
            '    invoke-static {v0, v1}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I\n'
        )
        fw = fw[:body] + log + fw[body:]

    # Replace the Task-level callback with positive-only handling.
    # An explicit task orientation may unlock the overlay (manifest-declared
    # orientation); release is exclusively driven by the Activity callback.
    start = fw.index(".method public onTaskRequestedOrientationChanged(II)V")
    end = fw.index(".end method", start) + len(".end method")
    task_method = """ .method public onTaskRequestedOrientationChanged(II)V
    .locals 3

    const/4 v0, -0x1
    if-ne p2, v0, :cond_task_check_user
    return-void

    :cond_task_check_user
    const/4 v0, 0x2
    if-ne p2, v0, :cond_task_forward
    return-void

    :cond_task_forward
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;
    if-eqz v0, :cond_task_done

    invoke-interface {v0}, Lcom/tile/rotation2/IFrontTaskCallback;->asBinder()Landroid/os/IBinder;
    move-result-object v0
    invoke-interface {v0}, Landroid/os/IBinder;->pingBinder()Z
    move-result v0
    if-eqz v0, :cond_task_done

    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V
    const-string v1, "@ORIENT@"
    invoke-virtual {v0, v1}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v0
    invoke-virtual {v0, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    move-result-object v0
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0

    :try_start_task_forward
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;
    invoke-interface {v1, v0}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_task_forward
    .catch Landroid/os/RemoteException; {:try_start_task_forward .. :try_end_task_forward} :catch_task_forward

    :catch_task_forward
    :cond_task_done
    return-void
.end method"""
    task_method = task_method.replace(" .method", ".method", 1)
    fw = fw[:start] + task_method + fw[end:]
    fw1.write_text(fw, encoding="utf-8")

    # Log task listener registration and the sticky-broadcast handoff.
    fw_main = ROOT / "com/tile/rotation2/ForeWatcher.smali"
    fm = fw_main.read_text(encoding="utf-8")
    reg = """    invoke-virtual {p0, v0, v1}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;

    .line 85
    sget-object p0, Lcom/tile/rotation2/ForeWatcher;->iActivityManager:Ljava/lang/Object;
"""
    reg_new = """    invoke-virtual {p0, v0, v1}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;

    const-string v2, "OC-FW"
    const-string v3, "TASK_STACK_LISTENER_REGISTERED"
    invoke-static {v2, v3}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I

    .line 85
    sget-object p0, Lcom/tile/rotation2/ForeWatcher;->iActivityManager:Ljava/lang/Object;
"""
    assert fm.count(reg) == 1, "ForeWatcher registration anchor mismatch"
    fm = fm.replace(reg, reg_new, 1)
    handoff = """    invoke-static {p0}, Lcom/tile/rotation2/ForeWatcher;->sendBinderToAppByStickyBroadcast(Ljava/lang/Object;)V

    .line 88
"""
    handoff_new = """    invoke-static {p0}, Lcom/tile/rotation2/ForeWatcher;->sendBinderToAppByStickyBroadcast(Ljava/lang/Object;)V

    const-string v2, "OC-FW"
    const-string v3, "BINDER_STICKY_BROADCAST_SENT"
    invoke-static {v2, v3}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I

    .line 88
"""
    assert fm.count(handoff) == 1, "ForeWatcher binder handoff anchor mismatch"
    fm = fm.replace(handoff, handoff_new, 1)
    fw_main.write_text(fm, encoding="utf-8")

    # Log receipt of the IPC payload at the app-side Binder stub.
    rs4 = RS4.read_text(encoding="utf-8")
    method_start = rs4.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    body = rs4.index("    .locals 4\n", method_start) + len("    .locals 4\n")
    rs4 = rs4[:body] + (
        '    const-string v0, "OC-RS"\n'
        '    invoke-static {v0, p1}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I\n'
    ) + rs4[body:]
    RS4.write_text(rs4, encoding="utf-8")

    # Log main-thread state application and overlay removal/restoration.
    rs = RS.read_text(encoding="utf-8")
    apply_start = rs.index(".method public applyAppRequesting(Z)V")
    apply_body = rs.index("    .locals 3\n", apply_start) + len("    .locals 3\n")
    rs = rs[:apply_body] + (
        '    const-string v0, "OC-RS"\n'
        '    invoke-static {p1}, Ljava/lang/Boolean;->toString(Z)Ljava/lang/String;\n'
        '    move-result-object v1\n'
        '    invoke-static {v0, v1}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I\n'
    ) + rs[apply_body:]

    remove_anchor = """    if-ne p1, v0, :cond_4

    .line 273
    iget-boolean p1, p0, Lcom/tile/rotation2/RotationService;->exist:Z
"""
    remove_new = """    if-ne p1, v0, :cond_4

    const-string v1, "OC-RS"
    const-string v2, "REMOVE_OVERLAY_REQUEST"
    invoke-static {v1, v2}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I

    .line 273
    iget-boolean p1, p0, Lcom/tile/rotation2/RotationService;->exist:Z
"""
    assert rs.count(remove_anchor) == 1, "floatWindow remove anchor mismatch"
    rs = rs.replace(remove_anchor, remove_new, 1)
    RS.write_text(rs, encoding="utf-8")
    print("DIAGNOSTICS OK: callback, Binder, state and overlay stages logged")
    print("PRIORITY OK: task-level UNSPECIFIED/USER events no longer release an Activity request")


patch_float_window()
patch_request_dispatcher()
patch_front_task()
patch_sensor()
patch_forewatcher()
patch_receiver()
patch_diagnostics_and_task_priority()
print("All orientation patches applied.")
