# -*- coding: utf-8 -*-
"""给菜单层抓图：正常尺寸 + 最小尺寸，检查排版有没有挤/断。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

here = Path(__file__).resolve().parent

for name, size in (("menu_980", (980, 620)), ("menu_720", (700, 430))):
    w = M.MenuWidget()
    w.resize(*size)
    w.sync_grid()
    w.index = 1                      # 选中第二项，顺便看反白效果
    img = w.render_to_image(*size)
    out = here / ("%s.png" % name)
    img.save(str(out))
    print("saved", out, img.width(), "x", img.height(), "cols/rows=", w.cols, w.rows)

# 菜单 + 记事本的真实主窗口截图（点击触发词之后的画面）
win = M.MainWindow()
win.resize(980, 660)
win.show()
for _ in range(8):
    app.processEvents()
win._open_menu()
for _ in range(12):
    app.processEvents()
shot = win.grab()
out = here / "menu_window.png"
shot.save(str(out))
print("saved", out, shot.width(), "x", shot.height())
win._abort_game()
win.close()
