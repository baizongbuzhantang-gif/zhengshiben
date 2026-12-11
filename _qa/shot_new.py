# -*- coding: utf-8 -*-
"""给贪吃蛇 / 扫雷 / 四项菜单抓图，检查排版与画面。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402
import main as M  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
here = Path(__file__).resolve().parent


def save(widget, name, size=(980, 620)):
    img = widget.render_to_image(*size)
    out = here / ("%s.png" % name)
    img.save(str(out))
    print("saved", out, img.width(), "x", img.height(), "cols/rows=", widget.cols, widget.rows)


# 菜单（四项）
menu = M.MenuWidget()
menu.resize(980, 620)
menu.sync_grid()
menu.index = 2
save(menu, "menu4")

menu_small = M.MenuWidget()
menu_small.resize(720, 460)
menu_small.sync_grid()
menu_small.index = 3
save(menu_small, "menu4_small", (700, 430))

# 贪吃蛇：READY 与 RUNNING
snake = M.SnakeWidget()
snake.resize(980, 620)
snake.sync_grid()
snake.start_session()
save(snake, "snake_ready")
snake._begin()
for _ in range(30):
    snake._advance()
    if snake.state != M.STATE_RUNNING:
        snake.state = M.STATE_RUNNING
save(snake, "snake_run")
print("snake state:", snake.state, "len:", len(snake.cells), "food:", snake.food)

# 扫雷：READY / 翻开一片 / 踩雷
mine = M.MineWidget()
mine.resize(980, 620)
mine.sync_grid()
mine.start_session()
save(mine, "mine_ready")
mine._begin()
mine._reveal(4, 4)
save(mine, "mine_run")
print("mine opened:", mine.opened, "placed:", mine.placed)

mine2 = M.MineWidget()
mine2.resize(980, 620)
mine2.sync_grid()
mine2.start_session()
mine2._begin()
mine2._place_mines(0, 0)
for y in range(M.MINE_H):
    for x in range(M.MINE_W):
        if not mine2.board[y][x]["mine"]:
            mine2._reveal(x, y)
save(mine2, "mine_win")
print("mine2 state:", mine2.state, "won:", mine2.won)
