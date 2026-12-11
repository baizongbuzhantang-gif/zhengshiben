"""难度系统回归：四款游戏在开始/结算画面用 ← → 调档，且档位跨局保留。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import Qt                            # noqa: E402
from PySide6.QtGui import QKeyEvent                      # noqa: E402

import main as M                                         # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((name, ok))
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name, ("  " + detail) if detail and not ok else ""))


def press(widget, key):
    event = QKeyEvent(QKeyEvent.KeyPress, key, Qt.NoModifier)
    if hasattr(widget, "handle_key"):
        widget.handle_key(event)
    else:
        widget.keyPressEvent(event)          # 打字页走原生 keyPressEvent


def cycle(widget, keys=(Qt.Key_Right, Qt.Key_Left)):
    """按 → 再按 ← ，档位应当回到原位（说明两个方向都生效）。"""
    start = widget.level
    press(widget, keys[0])
    moved = widget.level
    press(widget, keys[1])
    return moved, widget.level == start and moved != start


def main() -> int:
    app = M.ensure_qapp()

    # ---- 贪吃蛇：档位越高，起跑间隔越短、加速越猛 ----
    snake = M.SnakeWidget()
    snake.resize(900, 640)
    snake.sync_grid()
    snake.start_session()
    moved, back = cycle(snake)
    snake.level = 0
    slow = snake._base_step()
    snake.level = 2
    fast = snake._base_step()
    snake.level = 1
    snake._begin()
    base = snake.step_frames
    for _ in range(3):                        # 连吃三个，间隔应当逐步缩短
        hx, hy = int(snake.cells[0][0]), int(snake.cells[0][1])
        snake.food = (hx + snake.dir[0], hy + snake.dir[1])
        snake.pending = []
        snake._advance()
    after = snake.step_frames
    check("贪吃蛇：吃 3 个后间隔变短（%.1f → %.1f）" % (base, after), after < base)
    snake.stop_session()
    snake.deleteLater()
    check("贪吃蛇：← → 调档并可来回", back, "→ 后 level=%d" % moved)
    check("贪吃蛇：简单比困难慢（step %d > %d）" % (slow, fast), slow > fast)

    # ---- 扫雷：← → 调雷数、跨局保留、边界夹紧 ----
    mine = M.MineWidget()
    mine.resize(900, 640)
    mine.sync_grid()
    mine.start_session()
    before = mine.mines
    press(mine, Qt.Key_Right)
    up = mine.mines
    press(mine, Qt.Key_Left)
    down = mine.mines
    mine.mines = M.MINE_MAX + 5
    mine.handle_key(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
    capped = mine.mines <= M.MINE_MAX
    mine.mines = M.MINE_MAX
    mine.start_session()
    mine._begin()
    mine._place_mines(7, 9)                   # 雷在首点之后才铺
    placed = sum(1 for row in mine.board for c in row if c["mine"])
    mine.stop_session()
    mine.deleteLater()
    check("扫雷：← → 调雷数（%d → %d → %d）" % (before, up, down), up == before + 1 and down == before)
    check("扫雷：雷数上限夹紧到 %d" % M.MINE_MAX, capped)
    check("扫雷：按设定雷数布雷（%d 颗）" % placed, placed == M.MINE_MAX)

    # ---- 打字练习：档位越高下落越快 ----
    typ = M.TypingWidget()
    typ.resize(900, 640)
    typ.sync_grid()
    typ.start_session()
    moved, back = cycle(typ)
    typ.level = 0
    slow = M.TYPE_BASE_SPEED * float(typ.level_conf["speed"])
    typ.level = 2
    fast = M.TYPE_BASE_SPEED * float(typ.level_conf["speed"])
    typ.level = 1
    typ.stop_session()
    typ.deleteLater()
    check("打字练习：← → 调档并可来回", back, "→ 后 level=%d" % moved)
    check("打字练习：简单比困难慢（%.2f < %.2f）" % (slow, fast), slow < fast)

    # ---- 恐龙跳一跳：档位越高障碍越快、间隔越密 ----
    jump = M.GameWidget()
    jump.resize(900, 640)
    jump.sync_grid()
    jump.start_session()
    moved, back = cycle(jump)
    jump.level = 0
    easy = (jump.speed_factor, jump.level_conf["gap"])
    jump.level = 2
    hard = (jump.speed_factor, jump.level_conf["gap"])
    jump.level = 1
    jump.stop_session()
    jump.deleteLater()
    check("跳一跳：← → 调档并可来回", back, "→ 后 level=%d" % moved)
    check("跳一跳：困难更快更密（%.2f/%.2f vs %.2f/%.2f）" % (hard + easy),
          hard[0] > easy[0] and hard[1] < easy[1])

    # ---- 俄罗斯方块：档位越高下落越快；档位跨局保留 ----
    tet = M.TetrisWidget()
    tet.resize(900, 640)
    tet.sync_grid()
    tet.start_session()
    moved, back = cycle(tet)
    tet.level = 0
    slow = tet.drop_interval()
    tet.level = 2
    fast = tet.drop_interval()
    tet.level = 1
    kept = tet.level
    tet._begin()
    tet._hard_drop()
    after_new = tet.level
    tet.stop_session()
    tet.deleteLater()
    check("俄罗斯方块：← → 调档并可来回", back, "→ 后 level=%d" % moved)
    check("俄罗斯方块：简单比困难慢（%d > %d 帧）" % (slow, fast), slow > fast)
    check("俄罗斯方块：档位跨局保留（%d == %d）" % (kept, after_new), kept == after_new)

    failed = [n for n, ok in results if not ok]
    print("=" * 70)
    print("汇总：%d/%d 通过" % (len(results) - len(failed), len(results)))
    if failed:
        print("失败：%s" % "；".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
