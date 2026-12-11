# -*- coding: utf-8 -*-
"""工程侧复核：同一行反复回车 7 次，触发区列表恒为 1（组长点名要的实测）。"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import main as M

APP = QApplication.instance() or QApplication(sys.argv)


def pump(n=4):
    for _ in range(n):
        APP.processEvents()


e = M.NotepadEdit()
e.resize(1000, 900)
e.show()
pump()
e.setPlainText("")
pump(2)

e.textCursor().insertText("开始")
pump(2)
QTest.keyClick(e, Qt.Key_Return)     # 第一次回车：登记隐形按钮
pump(2)
print("起始 len(_triggers) =", len(e._triggers))

for k in range(1, 8):
    c = e.textCursor()
    c.setPosition(0)                 # 光标移回「开始」那一行的行首
    e.setTextCursor(c)
    QTest.keyClick(e, Qt.Key_Return)
    pump(2)
    print("第 %d 次回车：len(_triggers)=%d 块数=%d 选区=%s 文档=%r"
          % (k, len(e._triggers), e.document().blockCount(),
             [(c.selectionStart(), c.selectionEnd()) for c in e._triggers],
             e.toPlainText()))

# 点一下「开始」那一行，确认还能触发
hits = []
e.game_requested.connect(lambda: hits.append(1))
rect = e.cursorRect(QTextCursor(e.document().findBlockByNumber(0)))
QTest.mouseClick(e.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
pump(2)
print("点「开始」行 → 触发 %d 次" % len(hits))
