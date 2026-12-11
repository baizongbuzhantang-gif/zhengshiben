# -*- coding: utf-8 -*-
"""工程侧手感实测：机器人按"提前 8 帧起跳 / 看到空中翼龙提前下蹲"连跑三段速度。

只做两件事：数清过了多少障碍、死了就打印死亡瞬间的判定盒，用来交叉验证 D19 的窗口表。

运行：QT_QPA_PLATFORM=offscreen python _qa/eng_bot.py
"""

from __future__ import annotations

import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

APP = QApplication.instance() or QApplication(os.sys.argv)
V0 = M.JUMP_VELOCITY * M.PHYS_SCALE
G = M.GRAVITY * M.PHYS_SCALE
GH = G * M.HOLD_GRAVITY_FACTOR


def arc(h: int):
    """按住跳跃时：升到 h 格的帧、落回 h 格的帧。"""
    y, vy, t, up = 0.0, V0, 0, None
    while t < 200:
        vy -= GH
        y += vy
        t += 1
        if up is None and y >= h:
            up = t
        elif up is not None and y < h:
            return up, t
    return None, None


def jump_lead(h: int, w: int, speed: float) -> float:
    """按抛物线时序算起跳提前量（格）：入场时已够高、尾巴扫完还没落下来，取窗口中点。"""
    up, dn = arc(h)
    if up is None:
        return 99.0
    lo = up * speed - 3.0          # 障碍前沿到达恐龙盒右缘的那一帧
    hi = dn * speed - w - 4.0      # 障碍尾巴离开恐龙盒左缘的那一帧
    return max(0.4, (lo + hi) * 0.5)


def run(score_start: float, seconds: float, label: str):
    g = M.GameWidget()
    g.resize(1000, 560)
    g.sync_grid()
    g.reset_session()
    g.state = M.STATE_RUNNING
    g.score = float(score_start)
    g.ducking = False
    g._jump_held = False
    cleared = Counter()
    death = None
    i = 0
    for i in range(int(seconds * 60)):
        target = None
        for o in g.obstacles:
            dx = float(o["x"]) - (M.DINO_COL + 9)
            if dx > -16 and (target is None or dx < float(target["x"]) - (M.DINO_COL + 9)):
                target = o
        if target is not None:
            dx = float(target["x"]) - (M.DINO_COL + 9)
            kind = str(target["kind"])
            if kind.startswith("ptero") and int(target["alt"]) > 0:
                g.ducking = -14.0 < dx < 15.0      # 提前蹲，蹲着不亏
                g._jump_held = False
            else:
                g.ducking = False
                if g.dino_y <= 0.01 and dx > 0 and dx <= jump_lead(int(target["h"]), int(target["w"]), float(g.speed)):
                    g.dino_y = 1e-6
                    g.vy = -V0
                    g._jump_held = True
                # 够高就松键：不要一直吊在空中（吊着弧线 38 帧，落地太晚赶不上下一个障碍）
                if g._jump_held and g.dino_y >= int(target["h"]) + 0.8:
                    g._jump_held = False
        g._step()
        if g.state != M.STATE_RUNNING:
            db = g._dino_box()
            for o in g.obstacles:
                dd = float(o["x"]) - (M.DINO_COL + 9)
                if -20 < dd < 20:
                    ob = g._obstacle_box(o)
                    hit = M.aabb_overlap(db, ob)
                    death = ("%s alt=%d h=%d dx=%.1f 恐龙y=%.2f duck=%s 速度=%.2f 恐龙盒=%s 障碍盒=%s 相交=%s"
                             % (o["kind"], int(o["alt"]), int(o["h"]), dd, g.dino_y,
                                g.ducking, g.speed, tuple(round(v, 1) for v in db),
                                tuple(round(v, 1) for v in ob), hit))
            break
        for o in list(g.obstacles):
            if float(o["x"]) + int(o["w"]) < M.DINO_COL:
                cleared["%s/alt=%d" % (o["kind"], int(o["alt"]))] += 1
    print("%-4s score=%.0f 帧=%d 生还=%-2s 通过=%3d %s 速度=%.2f"
          % (label, g.score, i + 1, "是" if death is None else "否",
             sum(cleared.values()), dict(cleared), g.speed))
    if death:
        print("       死亡瞬间：", death)
    total = sum(cleared.values())
    g.deleteLater()
    return death is None, total, cleared


print("物理：起跳 %.3f 格/帧 重力 %.4f（按住 %.4f）→ 点按峰值 %.2f 格 / 按住峰值 %.2f 格"
      % (V0, G, GH, V0 * V0 / (2 * G), V0 * V0 / (2 * GH)))

survived, total, detail = [], 0, Counter()
for label, sc in [("低速", 0.0), ("中速", 500.0), ("高速", 1600.0)]:
    ok, n, c = run(sc, 40.0, label)
    survived.append(ok)
    total += n
    detail.update(c)
print("累计通过 %d 个障碍：%s" % (total, dict(detail)))
print("结论：", "三段速度 40 秒全程生还" if all(survived) else "有死亡（见上）")
