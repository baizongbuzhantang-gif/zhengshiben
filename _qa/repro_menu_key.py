# -*- coding: utf-8 -*-
"""复现「游戏里按 0 没回菜单，而是回记事本」：需要真实焦点，不能用 offscreen。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
import main as M  # noqa: E402

app = QApplication(sys.argv)


def pump(n=8):
    for _ in range(n):
        app.processEvents()


win = M.MainWindow()
win.resize(980, 660)
win.show()
pump(12)

for kind in M.GAME_KINDS:
    win._open_menu()
    pump()
    win._enter_game(kind)
    pump()
    page, widget = win._pages[kind]
    print("[%s] 进游戏 index=%d 焦点在游戏=%s" % (kind, win.stack.currentIndex(), widget.hasFocus()))

    # 关键：真人是玩了一会儿才按 0 的，早已过了 0.12 秒的进场宽限期
    import time as _t
    deadline = _t.perf_counter() + 0.35
    while _t.perf_counter() < deadline:
        app.processEvents()
        _t.sleep(0.01)

    QTest.keyClick(widget, M.Qt.Key_0)
    pump(10)
    print("      按 0 之后 index=%d (期望 %d) 焦点在记事本=%s 菜单定时器=%s"
          % (win.stack.currentIndex(), M.PAGE_MENU, win.editor.hasFocus(),
             win.menu._blink_timer.isActive()))

    # ESC 仍然要能整个退出（回到记事本），不能因为这次的宽限期修复而失灵
    QTest.keyClick(win.menu, M.Qt.Key_Return)
    pump(6)
    deadline = _t.perf_counter() + 0.35
    while _t.perf_counter() < deadline:
        app.processEvents()
        _t.sleep(0.01)
    QTest.keyClick(win._pages[kind][1], M.Qt.Key_Escape)
    pump(10)
    print("      再进一次后按 ESC index=%d (期望 %d) 焦点在记事本=%s"
          % (win.stack.currentIndex(), M.PAGE_NOTEPAD, win.editor.hasFocus()))
    win._abort_game()
    pump(4)

win.close()
print("done")
