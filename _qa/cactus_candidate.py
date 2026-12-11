# -*- coding: utf-8 -*-
"""候选方案对比（不改 main.py）：现行"钩状手臂"仙人掌 vs 实心剪影仙人掌，按真实格子 6x 渲染。

运行：python _qa/cactus_candidate.py
产出：_qa/cactus_candidate.png
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

CELL_W, CELL_H = 10, 22
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cactus_candidate.png")

# 候选：实心剪影（主干单列实心，手臂是 2~3 格实心横条，不用 | / _ 细线）
S_SOLID = [
    "..8..",
    "#@#..",
    "..@..",
    "..#..",
    "..#@#",
    "..%..",
]
M_SOLID = [
    "...8...",
    "...#...",
    "#@@#...",
    "...#...",
    "...#@@%",
    "...#...",
    "...@...",
]
G_SOLID = [
    ".....#8.",
    ".....#..",
    "..#8....",
    "..#.....",
    "#@#..#..",
    "..#..#..",
    "..#..%..",
    "..#..#..",
]


def draw(p, art, x, y):
    for r, row in enumerate(art):
        for c, ch in enumerate(row):
            if ch == " ":
                continue
            p.drawText(QRect(x + c * CELL_W, y + r * CELL_H, CELL_W, CELL_H),
                       int(Qt.AlignHCenter | Qt.AlignVCenter), ch)


def sheet(font, rows, zoom, name):
    pad = 2
    w_cells = max(sum(len(a[0]) + pad for a in line) + pad for line in rows)
    h_cells = sum(max(len(a) for a in line) + 2 for line in rows)
    img = QImage(w_cells * CELL_W, h_cells * CELL_H, QImage.Format_RGB32)
    img.fill(QColor(252, 252, 252))
    p = QPainter(img)
    p.setFont(font)
    p.setPen(QColor(24, 24, 24))
    y = 0
    for line in rows:
        x = pad
        for art in line:
            draw(p, art, x * CELL_W, y * CELL_H)
            x += len(art[0]) + pad
        y += max(len(a) for a in line) + 2
    p.end()
    big = img.scaled(img.width() * zoom, img.height() * zoom,
                     Qt.IgnoreAspectRatio, Qt.FastTransformation)
    big.save(OUT, "PNG")
    print("saved", name, big.width(), big.height())


app = QApplication(sys.argv)
font = QFont("Consolas")
font.setPixelSize(18)
font.setStyleHint(QFont.Monospace)

print("第一行 = 现在线上用的（钩状手臂）  %s" % [(len(a[0]), len(a)) for a in (M.CACTUS_SMALL, M.CACTUS_MED, M.CACTUS_GROUP)])
print("第二行 = 候选实心剪影            %s" % [(len(a[0]), len(a)) for a in (S_SOLID, M_SOLID, G_SOLID)])
for name, art in (("solid_small", S_SOLID), ("solid_med", M_SOLID), ("solid_group", G_SOLID)):
    print("  %-12s %d×%d 等长=%s 字符种类=%d"
          % (name, len(art[0]), len(art), len({len(r) for r in art}) == 1,
             len(set("".join(art)) - {" "})))

sheet(font, [[M.CACTUS_SMALL, M.CACTUS_MED, M.CACTUS_GROUP],
             [S_SOLID, M_SOLID, G_SOLID]], 6, OUT)
