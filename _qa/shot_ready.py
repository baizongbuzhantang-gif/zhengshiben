# -*- coding: utf-8 -*-
"""抓两款游戏的 READY 画面，检查新增的 0/ESC 提示行有没有压到字符画标题。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402
import main as M  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
here = Path(__file__).resolve().parent

for name, cls, size in (("ready_jump", M.GameWidget, (980, 620)),
                        ("ready_typing", M.TypingWidget, (980, 620))):
    w = cls()
    img = w.render_to_image(*size)
    out = here / ("%s.png" % name)
    img.save(str(out))
    print("saved", out)
