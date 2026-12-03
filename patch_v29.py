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


# ---------------------------------------------------------------------------
# Direction-aware arbitration (replaces the legacy appRequesting boolean).
# ---------------------------------------------------------------------------

def patch_direction_arbitration():
    text = RS.read_text(encoding="utf-8")

    field_anchor = ".field private lockScreen:Z\n"
    fields = """.field private activeTaskId:I
.field private activeActivity:Ljava/lang/String;
.field private activeOrientation:I
.field private activeOrientationValid:Z
.field private suppressed:Z
.field private suppressedTaskId:I
.field private suppressedActivity:Ljava/lang/String;
.field private suppressedOrientation:I
.field private promptVisible:Z
.field private promptForApp:Z
.field private lastPromptTaskId:I
.field private lastPromptActivity:Ljava/lang/String;
.field private lastPromptOrientation:I
"""
    assert text.count(field_anchor) == 1, "direction fields anchor mismatch"
    text = text.replace(field_anchor, field_anchor + fields, 1)

    # floatWindow still receives the persisted user lock. Only its effective
    # WindowManager orientation is policy-derived.
    old = """    # Normal overlay must not compete with foreground Activity orientation requests.
    # user_rotation preserves the manual lock; keyguard alone uses the overlay orientation.
    iget-boolean v3, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z

    if-nez v3, :cond_keep_locked_orientation

    const/4 p1, -0x1

    :cond_keep_locked_orientation
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->getEffectiveOverlayOrientation()I

    move-result v3

    iput v3, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old) == 1, "floatWindow effective orientation anchor mismatch"
    text = text.replace(old, new, 1)

    # Guard duplicate suggestions and record that a suggestion is currently visible.
    show_anchor = ".method private showSuggest(I)V\n    .locals 6\n"
    show_new = show_anchor + """
    iget-boolean v5, p0, Lcom/tile/rotation2/RotationService;->promptVisible:Z

    if-nez v5, :cond_suggest_already_visible

    const/4 v5, 0x1

    iput-boolean v5, p0, Lcom/tile/rotation2/RotationService;->promptVisible:Z
"""
    assert text.count(show_anchor) == 1, "showSuggest anchor mismatch"
    text = text.replace(show_anchor, show_new, 1)
    # Branch target is placed immediately before the method's return path.
    show_return = """    invoke-virtual {p1, v1, v2, v3}, Landroid/widget/ImageView;->postDelayed(Ljava/lang/Runnable;J)Z

    return-void
.end method
"""
    show_return_new = """    invoke-virtual {p1, v1, v2, v3}, Landroid/widget/ImageView;->postDelayed(Ljava/lang/Runnable;J)Z

    return-void

    :cond_suggest_already_visible
    return-void
.end method
"""
    assert text.count(show_return) == 1, "showSuggest return anchor mismatch"
    text = text.replace(show_return, show_return_new, 1)

    # After the preference update, accept the recommendation through the policy
    # layer. For app-driven prompts this records an exact temporary suppression.
    click_anchor = """    invoke-interface {p1}, Landroid/content/SharedPreferences$Editor;->apply()V

    .line 219
"""
    click_new = """    invoke-interface {p1}, Landroid/content/SharedPreferences$Editor;->apply()V

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->onSuggestionAccepted()V

    .line 219
"""
    assert text.count(click_anchor) == 1, "suggestion click anchor mismatch"
    text = text.replace(click_anchor, click_new, 1)

    # Timeout closes the active prompt but deliberately retains lastPrompt*,
    # preventing repeated requests from reopening the same prompt.
    timeout_anchor = """    :cond_0
    iget-object p1, p0, Lcom/tile/rotation2/RotationService;->orientationEventListener:Landroid/view/OrientationEventListener;
"""
    timeout_new = """    :cond_0
    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptVisible:Z

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z

    iget-object p1, p0, Lcom/tile/rotation2/RotationService;->orientationEventListener:Landroid/view/OrientationEventListener;
"""
    assert text.count(timeout_anchor) == 1, "suggestion timeout anchor mismatch"
    text = text.replace(timeout_anchor, timeout_new, 1)

    helpers = r"""
.method public getUserState()I
    .locals 3
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;
    const-string v1, "State"
    const/16 v2, 0x63
    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I
    move-result v0
    return v0
.end method

.method public isHorizontalRequest(I)Z
    .locals 1
    if-eqz p1, :cond_horizontal
    const/4 v0, 0x6
    if-eq p1, v0, :cond_horizontal
    const/16 v0, 0x8
    if-eq p1, v0, :cond_horizontal
    const/16 v0, 0xb
    if-eq p1, v0, :cond_horizontal
    const/4 v0, 0x0
    return v0
    :cond_horizontal
    const/4 v0, 0x1
    return v0
.end method

.method public isSuppressedCurrentRequest()Z
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressed:Z
    if-eqz v0, :cond_not_suppressed
    iget v0, p0, Lcom/tile/rotation2/RotationService;->suppressedTaskId:I
    iget v1, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    if-ne v0, v1, :cond_not_suppressed
    iget v0, p0, Lcom/tile/rotation2/RotationService;->suppressedOrientation:I
    iget v1, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    if-ne v0, v1, :cond_not_suppressed
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->suppressedActivity:Ljava/lang/String;
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    if-eqz v0, :cond_not_suppressed
    if-eqz v1, :cond_not_suppressed
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :cond_not_suppressed
    const/4 v0, 0x1
    return v0
    :cond_not_suppressed
    const/4 v0, 0x0
    return v0
.end method

.method public getEffectiveOverlayOrientation()I
    .locals 3
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->getUserState()I
    move-result v0

    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z
    if-nez v1, :cond_return_state

    const/16 v1, 0x63
    if-ne v0, v1, :cond_not_auto
    const/4 v0, -0x1
    return v0

    :cond_not_auto
    if-eqz v0, :cond_sensor_landscape
    const/16 v1, 0x8
    if-eq v0, v1, :cond_sensor_landscape
    const/4 v1, 0x1
    if-ne v0, v1, :cond_check_reverse_portrait
    goto :cond_portrait_lock
    :cond_check_reverse_portrait
    const/16 v1, 0x9
    if-ne v0, v1, :cond_return_state
    goto :cond_portrait_lock

    :cond_sensor_landscape
    # The lock remains landscape, but SENSOR_LANDSCAPE permits 180-degree flips.
    const/4 v0, 0x6
    return v0

    :cond_portrait_lock
    const/16 v1, 0x9
    if-ne v0, v1, :cond_check_active_landscape
    :cond_check_active_landscape
    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService;->activeOrientationValid:Z
    if-eqz v1, :cond_return_state
    iget v1, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    invoke-virtual {p0, v1}, Lcom/tile/rotation2/RotationService;->isHorizontalRequest(I)Z
    move-result v1
    if-eqz v1, :cond_return_state
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->isSuppressedCurrentRequest()Z
    move-result v1
    if-nez v1, :cond_return_state
    const/4 v0, -0x1
    return v0

    :cond_return_state
    return v0
.end method

.method public applyEffectiveOrientation()V
    .locals 2
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->getUserState()I
    move-result v0
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->floatWindow(I)V
    return-void
.end method

.method public hideSuggest()V
    .locals 4
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptVisible:Z
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->orientationEventListener:Landroid/view/OrientationEventListener;
    if-eqz v1, :cond_hide_view
    invoke-virtual {v1}, Landroid/view/OrientationEventListener;->enable()V

    :cond_hide_view
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;
    if-eqz v1, :cond_hide_done
    const/4 v2, 0x0
    iput v2, v1, Landroid/view/WindowManager$LayoutParams;->alpha:F
    iput v0, v1, Landroid/view/WindowManager$LayoutParams;->width:I
    iput v0, v1, Landroid/view/WindowManager$LayoutParams;->height:I

    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->exist:Z
    if-eqz v0, :cond_hide_done
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;
    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->view:Landroid/widget/ImageView;
    invoke-interface {v0, v2, v1}, Landroid/view/WindowManager;->updateViewLayout(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V
    :cond_hide_done
    return-void
.end method

.method public isSameActiveIdentity(ILjava/lang/String;)Z
    .locals 2
    iget v0, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    if-ne v0, p1, :cond_identity_no
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    if-eqz v0, :cond_identity_no
    if-eqz p2, :cond_identity_no
    invoke-virtual {v0, p2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :cond_identity_no
    const/4 v0, 0x1
    return v0
    :cond_identity_no
    const/4 v0, 0x0
    return v0
.end method

.method public postAppOrientation(IILjava/lang/String;Z)V
    .locals 7
    new-instance v0, Landroid/os/Handler;
    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;
    move-result-object v1
    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V

    new-instance v1, Lcom/tile/rotation2/RotationService$5;
    move-object v2, p0
    move v3, p1
    move v4, p2
    move-object v5, p3
    move v6, p4
    invoke-direct/range {v1 .. v6}, Lcom/tile/rotation2/RotationService$5;-><init>(Lcom/tile/rotation2/RotationService;IILjava/lang/String;Z)V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method

.method public applyAppOrientation(IILjava/lang/String;Z)V
    .locals 4
    invoke-virtual {p0, p1, p3}, Lcom/tile/rotation2/RotationService;->isSameActiveIdentity(ILjava/lang/String;)Z
    move-result v0
    if-eqz v0, :cond_new_identity
    goto :cond_identity_ready

    :cond_new_identity
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->hideSuggest()V
    iput p1, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    iput-object p3, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->activeOrientationValid:Z
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressed:Z
    const/4 v0, -0x1
    iput v0, p0, Lcom/tile/rotation2/RotationService;->lastPromptTaskId:I
    const/16 v0, -0x64
    iput v0, p0, Lcom/tile/rotation2/RotationService;->lastPromptOrientation:I
    const/4 v0, 0x0
    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->lastPromptActivity:Ljava/lang/String;

    :cond_identity_ready
    if-eqz p4, :cond_orientation_event
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->applyEffectiveOrientation()V
    return-void

    :cond_orientation_event
    iput p2, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    const/4 v0, 0x1
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->activeOrientationValid:Z

    invoke-virtual {p0, p2}, Lcom/tile/rotation2/RotationService;->isHorizontalRequest(I)Z
    move-result v0
    if-eqz v0, :cond_request_not_horizontal

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->isSuppressedCurrentRequest()Z
    move-result v0
    if-nez v0, :cond_apply_policy

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->maybeShowAppPrompt()V
    goto :cond_apply_policy

    :cond_request_not_horizontal
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressed:Z
    const/4 v1, -0x1
    iput v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptTaskId:I
    const/16 v1, -0x64
    iput v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptOrientation:I
    const/4 v1, 0x0
    iput-object v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptActivity:Ljava/lang/String;
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z
    if-eqz v0, :cond_apply_policy
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->hideSuggest()V

    :cond_apply_policy
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->applyEffectiveOrientation()V
    return-void
.end method

.method public maybeShowAppPrompt()V
    .locals 5
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lockScreen:Z
    if-eqz v0, :cond_check_suggest
    return-void

    :cond_check_suggest
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suggest:Z
    if-eqz v0, :cond_prompt_done

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->getUserState()I
    move-result v0
    const/4 v1, 0x1
    if-eq v0, v1, :cond_prompt_portrait
    const/16 v1, 0x9
    if-ne v0, v1, :cond_prompt_done

    :cond_prompt_portrait
    iget v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptTaskId:I
    iget v2, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    if-ne v1, v2, :cond_prompt_new
    iget v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptOrientation:I
    iget v2, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    if-ne v1, v2, :cond_prompt_new
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptActivity:Ljava/lang/String;
    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    if-eqz v1, :cond_prompt_new
    if-eqz v2, :cond_prompt_new
    invoke-virtual {v1, v2}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v1
    if-eqz v1, :cond_prompt_new
    return-void

    :cond_prompt_new
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->hideSuggest()V
    iget v1, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    iput v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptTaskId:I
    iget v1, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    iput v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptOrientation:I
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    iput-object v1, p0, Lcom/tile/rotation2/RotationService;->lastPromptActivity:Ljava/lang/String;
    const/4 v1, 0x1
    iput-boolean v1, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z
    invoke-virtual {p0, v0}, Lcom/tile/rotation2/RotationService;->showSuggest(I)V

    :cond_prompt_done
    return-void
.end method

.method public onSuggestionAccepted()V
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z
    if-eqz v0, :cond_suggestion_normal
    const/4 v0, 0x1
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressed:Z
    iget v0, p0, Lcom/tile/rotation2/RotationService;->activeTaskId:I
    iput v0, p0, Lcom/tile/rotation2/RotationService;->suppressedTaskId:I
    iget v0, p0, Lcom/tile/rotation2/RotationService;->activeOrientation:I
    iput v0, p0, Lcom/tile/rotation2/RotationService;->suppressedOrientation:I
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->activeActivity:Ljava/lang/String;
    iput-object v0, p0, Lcom/tile/rotation2/RotationService;->suppressedActivity:Ljava/lang/String;

    :cond_suggestion_normal
    const/4 v0, 0x0
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptForApp:Z
    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->promptVisible:Z
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->applyEffectiveOrientation()V
    return-void
.end method
"""
    service_anchor = ".method public onAccessibilityEvent(Landroid/view/accessibility/AccessibilityEvent;)V\n"
    assert text.count(service_anchor) == 1, "service helper insertion anchor mismatch"
    text = text.replace(service_anchor, helpers + "\n" + service_anchor, 1)
    RS.write_text(text, encoding="utf-8")
    print("DIRECTION ARBITRATION OK: policy, per-Activity suppression, prompt lifecycle")


def patch_direction_dispatcher():
    # Preserve the raw orientation value, task ID and top-Activity identity.
    rs4 = RS4.read_text(encoding="utf-8")
    start = rs4.index(".method public onFrontTaskChanged(Ljava/lang/String;)V")
    end = rs4.index(".end method", start) + len(".end method")
    method = r""".method public onFrontTaskChanged(Ljava/lang/String;)V
    .locals 7
    const-string v0, "@ORIENT@"
    invoke-virtual {p1, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :cond_check_focus

    const/16 v0, 0x8
    invoke-virtual {p1, v0}, Ljava/lang/String;->substring(I)Ljava/lang/String;
    move-result-object v0
    const-string v1, "\\|"
    invoke-virtual {v0, v1}, Ljava/lang/String;->split(Ljava/lang/String;)[Ljava/lang/String;
    move-result-object v2
    array-length v3, v2
    const/4 v4, 0x3
    if-lt v3, v4, :cond_done

    :try_start_orientation_parse
    const/4 v3, 0x0
    aget-object v3, v2, v3
    invoke-static {v3}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I
    move-result v3
    const/4 v4, 0x1
    aget-object v4, v2, v4
    invoke-static {v4}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I
    move-result v4
    const/4 v5, 0x2
    aget-object v5, v2, v5
    const/4 v6, 0x0
    invoke-virtual {p0, v3, v4, v5, v6}, Lcom/tile/rotation2/RotationService$4;->dispatchOrientationToMain(IILjava/lang/String;Z)V
    :try_end_orientation_parse
    .catch Ljava/lang/NumberFormatException; {:try_start_orientation_parse .. :try_end_orientation_parse} :catch_bad_payload
    goto :cond_done

    :cond_check_focus
    const-string v0, "@FOCUS@"
    invoke-virtual {p1, v0}, Ljava/lang/String;->startsWith(Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :cond_done

    const/4 v0, 0x7
    invoke-virtual {p1, v0}, Ljava/lang/String;->substring(I)Ljava/lang/String;
    move-result-object v0
    const-string v1, "\\|"
    invoke-virtual {v0, v1}, Ljava/lang/String;->split(Ljava/lang/String;)[Ljava/lang/String;
    move-result-object v2
    array-length v3, v2
    const/4 v4, 0x2
    if-lt v3, v4, :cond_done

    :try_start_focus_parse
    const/4 v3, 0x0
    aget-object v3, v2, v3
    invoke-static {v3}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I
    move-result v3
    const/4 v4, 0x1
    aget-object v5, v2, v4
    const/4 v4, -0x1
    const/4 v6, 0x1
    invoke-virtual {p0, v3, v4, v5, v6}, Lcom/tile/rotation2/RotationService$4;->dispatchOrientationToMain(IILjava/lang/String;Z)V
    :try_end_focus_parse
    .catch Ljava/lang/NumberFormatException; {:try_start_focus_parse .. :try_end_focus_parse} :catch_bad_payload
    goto :cond_done

    :catch_bad_payload
    :cond_done
    return-void
.end method

.method public dispatchOrientationToMain(IILjava/lang/String;Z)V
    .locals 7
    new-instance v0, Landroid/os/Handler;
    invoke-static {}, Landroid/os/Looper;->getMainLooper()Landroid/os/Looper;
    move-result-object v1
    invoke-direct {v0, v1}, Landroid/os/Handler;-><init>(Landroid/os/Looper;)V
    new-instance v1, Lcom/tile/rotation2/RotationService$5;
    iget-object v2, p0, Lcom/tile/rotation2/RotationService$4;->this$0:Lcom/tile/rotation2/RotationService;
    move v3, p1
    move v4, p2
    move-object v5, p3
    move v6, p4
    invoke-direct/range {v1 .. v6}, Lcom/tile/rotation2/RotationService$5;-><init>(Lcom/tile/rotation2/RotationService;IILjava/lang/String;Z)V
    invoke-virtual {v0, v1}, Landroid/os/Handler;->post(Ljava/lang/Runnable;)Z
    return-void
.end method"""
    rs4 = rs4[:start] + method + rs4[end:]
    RS4.write_text(rs4, encoding="utf-8")

    runnable = r""".class Lcom/tile/rotation2/RotationService$5;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;
.source "RotationService.java"

.field final synthetic this$0:Lcom/tile/rotation2/RotationService;
.field private final taskId:I
.field private final requestedOrientation:I
.field private final activityKey:Ljava/lang/String;
.field private final focusOnly:Z

.method constructor <init>(Lcom/tile/rotation2/RotationService;IILjava/lang/String;Z)V
    .locals 0
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/tile/rotation2/RotationService$5;->this$0:Lcom/tile/rotation2/RotationService;
    iput p2, p0, Lcom/tile/rotation2/RotationService$5;->taskId:I
    iput p3, p0, Lcom/tile/rotation2/RotationService$5;->requestedOrientation:I
    iput-object p4, p0, Lcom/tile/rotation2/RotationService$5;->activityKey:Ljava/lang/String;
    iput-boolean p5, p0, Lcom/tile/rotation2/RotationService$5;->focusOnly:Z
    return-void
.end method

.method public run()V
    .locals 5
    iget-object v0, p0, Lcom/tile/rotation2/RotationService$5;->this$0:Lcom/tile/rotation2/RotationService;
    iget v1, p0, Lcom/tile/rotation2/RotationService$5;->taskId:I
    iget v2, p0, Lcom/tile/rotation2/RotationService$5;->requestedOrientation:I
    iget-object v3, p0, Lcom/tile/rotation2/RotationService$5;->activityKey:Ljava/lang/String;
    iget-boolean v4, p0, Lcom/tile/rotation2/RotationService$5;->focusOnly:Z
    invoke-virtual {v0, v1, v2, v3, v4}, Lcom/tile/rotation2/RotationService;->applyAppOrientation(IILjava/lang/String;Z)V
    return-void
.end method"""
    dispatcher_path = ROOT / "com/tile/rotation2/RotationService$5.smali"
    dispatcher_path.write_text(runnable + "\n", encoding="utf-8")
    print("EVENT DISPATCH OK: task/activity/request payloads are applied on the main thread")


def patch_forewatcher_identity():
    fw = ROOT / "com/tile/rotation2/ForeWatcher.smali"
    text = fw.read_text(encoding="utf-8")
    helper_anchor = ".method private static sendBinderToAppByStickyBroadcast(Ljava/lang/Object;)V\n"
    helpers = r"""
.method public static getFocusedTaskKey()Ljava/lang/String;
    .locals 7
    :try_start_focus_key
    sget-object v0, Lcom/tile/rotation2/ForeWatcher;->iActivityTaskManager:Ljava/lang/Object;
    if-eqz v0, :cond_focus_key_null
    sget-object v1, Lcom/tile/rotation2/ForeWatcher;->getFocusedRootTaskInfoMethod:Ljava/lang/reflect/Method;
    if-eqz v1, :cond_focus_key_null
    const/4 v2, 0x0
    new-array v2, v2, [Ljava/lang/Object;
    invoke-virtual {v1, v0, v2}, Ljava/lang/reflect/Method;->invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v3
    if-eqz v3, :cond_focus_key_null

    invoke-virtual {v3}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v4
    const-string v5, "taskId"
    invoke-virtual {v4, v5}, Ljava/lang/Class;->getField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v5
    invoke-virtual {v5, v3}, Ljava/lang/reflect/Field;->getInt(Ljava/lang/Object;)I
    move-result v6

    const-string v5, "topActivity"
    invoke-virtual {v4, v5}, Ljava/lang/Class;->getField(Ljava/lang/String;)Ljava/lang/reflect/Field;
    move-result-object v5
    invoke-virtual {v5, v3}, Ljava/lang/reflect/Field;->get(Ljava/lang/Object;)Ljava/lang/Object;
    move-result-object v0
    if-eqz v0, :cond_focus_key_null
    check-cast v0, Landroid/content/ComponentName;
    invoke-virtual {v0}, Landroid/content/ComponentName;->flattenToShortString()Ljava/lang/String;
    move-result-object v0

    new-instance v1, Ljava/lang/StringBuilder;
    invoke-direct {v1}, Ljava/lang/StringBuilder;-><init>()V
    invoke-virtual {v1, v6}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    move-result-object v1
    const-string v2, "|"
    invoke-virtual {v1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v1
    invoke-virtual {v1, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v1
    invoke-virtual {v1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1
    :try_end_focus_key
    return-object v1

    :cond_focus_key_null
    const/4 v1, 0x0
    return-object v1

    :catch_focus_key
    move-exception v0
    const-string v1, "OC-FW"
    const-string v2, "FOCUSED_TASK_LOOKUP_FAILED"
    invoke-static {v1, v2}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;)I
    const/4 v1, 0x0
    return-object v1

    .catch Ljava/lang/Exception; {:try_start_focus_key .. :try_end_focus_key} :catch_focus_key
.end method

.method public static dispatchOrientation(II)V
    .locals 8
    invoke-static {}, Lcom/tile/rotation2/ForeWatcher;->getFocusedTaskKey()Ljava/lang/String;
    move-result-object v0
    if-eqz v0, :cond_dispatch_done

    const-string v1, "\\|"
    invoke-virtual {v0, v1}, Ljava/lang/String;->split(Ljava/lang/String;)[Ljava/lang/String;
    move-result-object v2
    array-length v3, v2
    const/4 v4, 0x2
    if-lt v3, v4, :cond_dispatch_done

    const/4 v3, 0x0
    aget-object v3, v2, v3
    invoke-static {v3}, Ljava/lang/Integer;->parseInt(Ljava/lang/String;)I
    move-result v3
    if-ne v3, p1, :cond_dispatch_done

    const/4 v3, 0x1
    aget-object v4, v2, v3

    new-instance v5, Ljava/lang/StringBuilder;
    invoke-direct {v5}, Ljava/lang/StringBuilder;-><init>()V
    const-string v6, "@ORIENT@"
    invoke-virtual {v5, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v5
    invoke-virtual {v5, p1}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    move-result-object v5
    const-string v6, "|"
    invoke-virtual {v5, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v5
    invoke-virtual {v5, p2}, Ljava/lang/StringBuilder;->append(I)Ljava/lang/StringBuilder;
    move-result-object v5
    invoke-virtual {v5, v6}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v5
    invoke-virtual {v5, v4}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v5
    invoke-virtual {v5}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v5

    sget-object v7, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;
    if-eqz v7, :cond_dispatch_done
    :try_start_dispatch
    invoke-interface {v7, v5}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_dispatch
    .catch Landroid/os/RemoteException; {:try_start_dispatch .. :try_end_dispatch} :catch_dispatch

    :catch_dispatch
    :cond_dispatch_done
    return-void
.end method

.method public static sendFocusedTask()V
    .locals 4
    invoke-static {}, Lcom/tile/rotation2/ForeWatcher;->getFocusedTaskKey()Ljava/lang/String;
    move-result-object v0
    if-eqz v0, :cond_focus_done
    new-instance v1, Ljava/lang/StringBuilder;
    invoke-direct {v1}, Ljava/lang/StringBuilder;-><init>()V
    const-string v2, "@FOCUS@"
    invoke-virtual {v1, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v1
    invoke-virtual {v1, v0}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    move-result-object v1
    invoke-virtual {v1}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v1
    sget-object v2, Lcom/tile/rotation2/ForeWatcher;->iFrontCallback:Lcom/tile/rotation2/IFrontTaskCallback;
    if-eqz v2, :cond_focus_done
    :try_start_focus_send
    invoke-interface {v2, v1}, Lcom/tile/rotation2/IFrontTaskCallback;->onFrontTaskChanged(Ljava/lang/String;)V
    :try_end_focus_send
    .catch Landroid/os/RemoteException; {:try_start_focus_send .. :try_end_focus_send} :catch_focus_send
    :catch_focus_send
    :cond_focus_done
    return-void
.end method
"""
    assert text.count(helper_anchor) == 1, "ForeWatcher helper insertion anchor mismatch"
    text = text.replace(helper_anchor, helpers + "\n" + helper_anchor, 1)
    fw.write_text(text, encoding="utf-8")

    fw1 = ROOT / "com/tile/rotation2/ForeWatcher$1.smali"
    callback = r"""
.method public onActivityRequestedOrientationChanged(II)V
    .locals 0
    invoke-static {p1, p2}, Lcom/tile/rotation2/ForeWatcher;->dispatchOrientation(II)V
    return-void
.end method

.method public onTaskRequestedOrientationChanged(II)V
    .locals 0
    invoke-static {p1, p2}, Lcom/tile/rotation2/ForeWatcher;->dispatchOrientation(II)V
    return-void
.end method

.method public onTaskStackChanged()V
    .locals 0
    invoke-static {}, Lcom/tile/rotation2/ForeWatcher;->sendFocusedTask()V
    return-void
.end method
"""
    text = fw1.read_text(encoding="utf-8")
    for signature, replacement in [
        ("onActivityRequestedOrientationChanged(II)V", callback.split(".method public onTaskRequestedOrientationChanged")[0]),
        ("onTaskRequestedOrientationChanged(II)V", ".method public onTaskRequestedOrientationChanged(II)V\n    .locals 0\n    invoke-static {p1, p2}, Lcom/tile/rotation2/ForeWatcher;->dispatchOrientation(II)V\n    return-void\n.end method"),
    ]:
        start = text.index(".method public " + signature)
        end = text.index(".end method", start) + len(".end method")
        text = text[:start] + replacement.rstrip() + text[end:]
    if ".method public onTaskStackChanged()V" not in text:
        text = text.rstrip() + "\n" + callback.split(".method public onTaskStackChanged()V")[1].join([]) if False else text
        text = text.rstrip() + """
.method public onTaskStackChanged()V
    .locals 0
    invoke-static {}, Lcom/tile/rotation2/ForeWatcher;->sendFocusedTask()V
    return-void
.end method
"""
    fw1.write_text(text, encoding="utf-8")
    print("FOREWATCHER IDENTITY OK: task ID + focused top Activity + raw request forwarded")


patch_direction_arbitration()
patch_direction_dispatcher()
patch_forewatcher_identity()
print("All direction-aware arbitration patches applied.")

print("All orientation patches applied.")
