#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工程自检截图（windows 原生平台，真实 Consolas 字体）。

产出：
  _qa/game_running.png   —— 真实跑逻辑帧后的游戏画面（恐龙 + 仙人掌 + 云 + 地面）
  _qa/game_duck.png      —— 蹲下躲中层翼龙
  _qa/dino_crop.png      —— 上面那张图里恐龙所在的区域，放大 3 倍（目检比例/头吻尾腿）

运行：python _qa/eng_shots.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

OUT = ROOT / "_qa"
TMP = Path(tempfile.mkdtemp(prefix="zsb_eng_shots_"))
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
    print("%s %s %dx%d" % ("[OK] " if ok else "[FAIL]", path, widget.width(), widget.height()))
    return ok


def obs(kind, x, alt=0):
    if kind == "ptero":
        sprite = M.PTERO_UP
    else:
        sprite = M.SPRITES[kind]
    return {"kind": kind, "x": float(x), "alt": int(alt),
            "w": len(sprite[0]), "h": len(sprite)}


win = M.MainWindow()
win.resize(980, 660)
win.show()
pump(12)
win._enter_game()
pump(6)
g = win.game

# ---- 1) 跑动帧：恐龙 + 近处仙人掌 + 云 -------------------------------------
g.reset_session()
g.state = M.STATE_RUNNING
g.score = 137.0
g.hi = 421
g.frame = 6          # RUN_A / RUN_B 交替中的一帧
g.dino_y = 0.0
g.ground_off = 21.0
g.spawn_wait = 99999
g.obstacles = [obs("cactus_med", M.DINO_COL + 13, 0),
               obs("cactus_small", M.DINO_COL + 26, 0),
               obs("cactus_group", M.DINO_COL + 40, 0)]
g.update()
pump(6)
save(win, "game_running.png")

# 恐龙所在区域放大 3 倍（真实渲染像素，不是拿矩阵重画）
from PySide6.QtCore import QPoint  # noqa: E402

shot = win.grab()
cw, ch = g.cell_w, g.cell_h
pos = g.mapTo(win, QPoint(0, 0))
x0 = pos.x() + M.DINO_COL * cw - 6
y0 = pos.y() + (g.base_row - 15) * ch
crop = shot.copy(QRect(max(0, x0), max(0, y0), int(34 * cw), int(28 * ch)))
if not crop.isNull():
    big = crop.scaled(crop.width() * 3, crop.height() * 3,
                      Qt.IgnoreAspectRatio, Qt.FastTransformation)
    path = OUT / "dino_crop.png"
    big.save(str(path), "PNG")
    print("[OK] %s %dx%d (source %dx%d)" % (path, big.width(), big.height(),
                                            crop.width(), crop.height()))

# ---- 2) 蹲下躲中层翼龙 ------------------------------------------------------
g.reset_session()
g.state = M.STATE_RUNNING
g.score = 402.0
g.hi = 421
g.frame = 9
g.dino_y = 0.0
g.ducking = True
g.ground_off = 8.0
g.spawn_wait = 99999
g.obstacles = [obs("ptero", M.DINO_COL + 7, 4)]
g.update()
pump(6)
save(win, "game_duck.png")
print("   duck box =", g._dino_box(), " ptero box =", g._obstacle_box(g.obstacles[0]))
g.ducking = False
print("   stand box =", g._dino_box())

win._abort_game()
pump(3)
win.close()
