# -*- coding: utf-8 -*-
"""俄罗斯方块 + 各游戏难度界面截图。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402
import main as M  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
here = Path(__file__).resolve().parent


def save(widget, name, size=(980, 640)):
    img = widget.render_to_image(*size)
    out = here / ("%s.png" % name)
    img.save(str(out))
    print("saved", out, "cols/rows=", widget.cols, widget.rows)


# 俄罗斯方块：READY
t = M.TetrisWidget()
t.resize(980, 640)
t.sync_grid()
t.start_session()
save(t, "tetris_ready")

# 玩起来：落几块、留几行不满，看立体感和影子
t._begin()
for _ in range(9):
    t._hard_drop()
# 手动堆几行，制造"接近消行"的画面
for y in range(M.TETRIS_H - 4, M.TETRIS_H):
    for x in range(M.TETRIS_W):
        if x not in (3, 6):
            t.board[y][x] = True
t._spawn()
save(t, "tetris_run")
print("state:", t.state, "score:", t.score, "lines:", t.lines, "piece:", t.piece)

# 四款游戏的难度界面
menu = M.MenuWidget()
menu.resize(980, 640)
menu.sync_grid()
menu.index = 4
save(menu, "menu5")

snake = M.SnakeWidget()
snake.resize(980, 640)
snake.sync_grid()
snake.start_session()
save(snake, "snake_ready2")

mine = M.MineWidget()
mine.resize(980, 640)
mine.sync_grid()
mine.start_session()
save(mine, "mine_ready2")
