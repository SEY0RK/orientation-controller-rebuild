#!/usr/bin/env python3
"""R9: original v23 + one narrow pass-through rule.

Original behaviour is untouched except:
  * While a PORTRAIT lock (State 1 / 9) is active, a temporary pass-through
    flag makes the helper window UNSPECIFIED so an app's landscape request
    (video fullscreen) can win.
  * The flag is raised as soon as the focused Activity asks for LANDSCAPE and
    cleared as soon as that request goes away, restoring the portrait lock.
  * If the user taps a rotation suggestion while fullscreen, pass-through is
    suppressed until that landscape request ends. The next fullscreen entry
    is passed through again.

Detection uses Shizuku inside the app process (Android 16 blocks the
ForeWatcher binder broadcast). No other original logic is changed.
"""
import sys, pathlib

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "out/smali/smali")
RS = ROOT / "com/tile/rotation2/RotationService.smali"


def add_fields():
    text = RS.read_text(encoding="utf-8")
    anchor = ".field private wm:Landroid/view/WindowManager;\n"
    assert text.count(anchor) == 1, "wm field anchor"
    text = text.replace(anchor, anchor + """
.field private autoPass:Z

.field private lastLandscape:Z

.field private suppressPass:Z

.field private pollHandler:Landroid/os/Handler;

.field private pollRunnable:Ljava/lang/Runnable;
""", 1)
    RS.write_text(text, encoding="utf-8")
    print("R9-1 fields added")


def patch_float_window():
    text = RS.read_text(encoding="utf-8")
    old = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    new = """    .line 294
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    # R9: only a portrait lock may be temporarily released.
    const/4 v3, 0x1

    const/16 v4, 0x9

    if-eq p1, v3, :r9_keep

    if-eq p1, v4, :r9_keep

    goto :r9_write

    :r9_keep
    iget-boolean v3, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    if-nez v3, :r9_write

    const/4 p1, -0x1

    :r9_write
    iput p1, v0, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I
"""
    assert text.count(old) == 1, "screenOrientation anchor"
    RS.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("R9-2 floatWindow pass-through added")


def add_helpers():
    text = RS.read_text(encoding="utf-8")
    anchor = ".method synthetic lambda$showSuggest$0$com-tile-rotation2-RotationService()V\n"
    assert text.count(anchor) == 1, "helper anchor"
    helpers = """.method public refreshOverlay()V
    .locals 3
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->exist:Z

    if-eqz v0, :cond_ret

    const/4 v0, -0x1

    iget-boolean v1, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    if-eqz v1, :cond_set

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    :cond_set
    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    iput v0, v1, Landroid/view/WindowManager$LayoutParams;->screenOrientation:I

    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->wm:Landroid/view/WindowManager;

    iget-object v1, p0, Lcom/tile/rotation2/RotationService;->view:Landroid/widget/ImageView;

    iget-object v2, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;

    invoke-interface {v0, v1, v2}, Landroid/view/WindowManager;->updateViewLayout(Landroid/view/View;Landroid/view/ViewGroup$LayoutParams;)V

    :cond_ret
    return-void
.end method

.method public onSuggestChosen()V
    .locals 1
    const/4 v0, 0x1

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressPass:Z

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscape:Z

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->refreshOverlay()V

    return-void
.end method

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

.method private readTopRequestedOrientation()Ljava/lang/String;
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
    .locals 4
    iget-object v0, p0, Lcom/tile/rotation2/RotationService;->sp:Landroid/content/SharedPreferences;

    if-eqz v0, :cond_done

    const-string v1, "State"

    const/16 v2, 0x63

    invoke-interface {v0, v1, v2}, Landroid/content/SharedPreferences;->getInt(Ljava/lang/String;I)I

    move-result v0

    const/4 v1, 0x1

    if-eq v0, v1, :cond_check

    const/16 v1, 0x9

    if-ne v0, v1, :cond_done

    :cond_check
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->readTopRequestedOrientation()Ljava/lang/String;

    move-result-object v0

    if-eqz v0, :cond_done

    const-string v1, "LANDSCAPE"

    invoke-virtual {v0, v1}, Ljava/lang/String;->contains(Ljava/lang/CharSequence;)Z

    move-result v0

    if-eqz v0, :cond_left_landscape

    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscape:Z

    if-eqz v0, :cond_done

    const/4 v0, 0x1

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscape:Z

    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressPass:Z

    if-eqz v0, :cond_done

    const/4 v0, 0x1

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->refreshOverlay()V

    return-void

    :cond_left_landscape
    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscape:Z

    if-nez v0, :cond_done

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->lastLandscape:Z

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->suppressPass:Z

    iget-boolean v0, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    if-nez v0, :cond_done

    const/4 v0, 0x0

    iput-boolean v0, p0, Lcom/tile/rotation2/RotationService;->autoPass:Z

    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->refreshOverlay()V

    :cond_done
    return-void
.end method

"""
    RS.write_text(text.replace(anchor, helpers + anchor, 1), encoding="utf-8")
    print("R9-3 helpers added")


def hook_suggest_click():
    text = RS.read_text(encoding="utf-8")
    anchor = """    .line 219
    iget-object p1, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;
"""
    new = """    .line 219
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->onSuggestChosen()V

    iget-object p1, p0, Lcom/tile/rotation2/RotationService;->layoutParams:Landroid/view/WindowManager$LayoutParams;
"""
    assert text.count(anchor) == 1, "suggest click anchor"
    RS.write_text(text.replace(anchor, new, 1), encoding="utf-8")
    print("R9-4 suggestion click hooked")


def hook_service_start():
    text = RS.read_text(encoding="utf-8")
    anchor = """    .line 179
    new-instance v0, Landroid/content/IntentFilter;
"""
    new = """    .line 179
    invoke-virtual {p0}, Lcom/tile/rotation2/RotationService;->startOrientationPolling()V

    new-instance v0, Landroid/content/IntentFilter;
"""
    assert text.count(anchor) == 1, "service start anchor"
    RS.write_text(text.replace(anchor, new, 1), encoding="utf-8")
    print("R9-5 polling started in service")


def write_poll_class():
    src = """.class final Lcom/tile/rotation2/RotationService$OrientationPoll;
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
    p = ROOT / "com/tile/rotation2/RotationService$OrientationPoll.smali"
    p.write_text(src, encoding="utf-8", newline="\n")
    print("R9-6 poll class added")


add_fields()
patch_float_window()
add_helpers()
hook_suggest_click()
hook_service_start()
write_poll_class()
print("All R9 patches applied on ORIGINAL v23.")
