#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视觉证据截图（原生 Windows 平台，真实字体）。

offscreen 平台在本机没有任何字体（全部渲染成 tofu 方块），
因此视觉证据必须在 windows 平台下抓取。

运行：python _qa/qa_shots.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

OUT = ROOT / "_qa"

TMP = Path(tempfile.mkdtemp(prefix="zsb_shots_"))
M.CONFIG_PATH = TMP / "config.json"

APP = QApplication([])
M.configure_application(APP)
M.ensure_config()

print("platform =", APP.platformName())


def pump(n=8):
    for _ in range(n):
        QApplication.processEvents()


def save(widget, name):
    path = OUT / name
    ok = widget.grab().save(str(path), "PNG")
    print("%s %s  %dx%d" % ("[OK] " if ok else "[FAIL]", path, widget.width(), widget.height()))
    return ok


win = M.MainWindow()
win.resize(980, 660)
win.show()
pump(12)

# 1) 记事本外壳（带默认周报正文，最像真实使用场景）
save(win, "notepad.png")

# 2) 游戏开始界面（READY）
win._enter_game()
pump(6)
win.game.state = M.STATE_READY
win.game.score = 0.0
win.game.update()
pump(6)
save(win, "game_start.png")

# 3) 跑起来若干帧：真实跑逻辑帧（恐龙在地面奔跑 + 自然生成的障碍逼近 + 云）
g = win.game
g.reset_session()
g.state = M.STATE_RUNNING
g.score = 137.0
g.hi = 421
g.spawn_wait = 1
g._spawn_obstacle()          # 自然生成障碍（x = cols + 2）
for _i in range(30):         # 真实推进 30 个逻辑帧，障碍向左移动约 13 格
    g._step()
    if g.state != M.STATE_RUNNING:
        break
if g.state == M.STATE_RUNNING:
    g._spawn_obstacle()      # 再补一个，形成前后两处障碍
    for _i in range(18):
        g._step()
        if g.state != M.STATE_RUNNING:
            break
g.spawn_wait = 99999
g.update()
pump(6)
save(win, "game_running.png")
print("   game_running: state=%s score=%.1f cols=%d rows=%d cell=%dx%d "
      "obstacles=%s dino_y=%.1f"
      % (g.state, g.score, g.cols, g.rows, g.cell_w, g.cell_h,
         [(o["kind"], round(float(o["x"]), 1)) for o in g.obstacles], g.dino_y))

def obs(kind, x, alt=0):
    """按精灵真实尺寸构造障碍，避免写死行列数。"""
    if kind == "ptero":
        sprite = M.PTERO_UP
    else:
        sprite = M.SPRITES[kind]
    return {"kind": kind, "x": float(x), "alt": int(alt),
            "w": len(sprite[0]), "h": len(sprite)}


# 4) 夜间模式（分数落在 [700,1000) 区间）
g.reset_session()
g.state = M.STATE_RUNNING
g.score = 752.0
g.hi = 421
g.frame = 9
g.dino_y = 0.0
g.ground_off = 63.0
g.clouds = []
g.obstacles = [obs("ptero", M.DINO_COL + 16, 4), obs("cactus_med", M.DINO_COL + 38, 0)]
g.spawn_wait = 99999
g.update()
pump(6)
save(win, "night.png")
print("   night: is_night()=%s score=%s" % (g.is_night(), g.score))

# 5) 附赠：GAME OVER 界面（便于人工核对结束态）
g.reset_session()
g.state = M.STATE_OVER
g.score = 421.0
g.hi = 421
g.update()
pump(6)
save(win, "game_over.png")

# 6) 附赠：设置对话框
dlg = M.SettingsDialog(win.editor.font(), True, win)
dlg.show()
pump(6)
save(dlg, "settings.png")
dlg.close()

win._abort_game()
pump(3)
win.close()

print("title=%r  displayName=%r" % (win.windowTitle(), QApplication.applicationDisplayName()))
print("status=%s" % (win.status.texts(),))
