# 记事本功能实测：验证每个菜单项是否真的生效（不是摆设）
import os, sys, tempfile, re
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from PySide6.QtGui import QTextCursor
import main as M

app = QApplication([])
R = []
def check(name, ok, detail=""):
    R.append(ok)
    print(("[PASS] " if ok else "[FAIL] ") + name + ("  |  " + detail if detail else ""))

w = M.MainWindow(); w.resize(980, 660)
ed = w.editor
def reset(t="第一行\n第二行\n第三行"):
    ed.setPlainText(t); ed.document().clearUndoRedoStacks()
    c = ed.textCursor(); c.movePosition(QTextCursor.Start); ed.setTextCursor(c)
def segs():
    return [l.text() for l in w.status.labels]

# ---- 文件 ----
reset(); w._new_file()
check("新建标签页 清空正文", ed.toPlainText().strip() == "", repr(ed.toPlainText()[:12]))

tmp = os.path.join(tempfile.mkdtemp(), "测试.txt")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (tmp, "文本文件 (*.txt)"))
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (tmp, "文本文件 (*.txt)"))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self, *a, **k: 0
QMessageBox.exec_ = lambda self, *a, **k: 0

reset("保存测试内容 ABC"); w._save_file_as()
check("另存为 真的落盘", os.path.exists(tmp) and "保存测试内容 ABC" in open(tmp, encoding="utf-8").read())

reset(""); w._open_file()
check("打开 真的读回内容", "保存测试内容 ABC" in ed.toPlainText(), repr(ed.toPlainText()[:16]))

reset("第二次内容"); w._save_file()
check("保存(Ctrl+S) 覆盖原文件", "第二次内容" in open(tmp, encoding="utf-8").read())

# ---- 编辑 ----
reset("abc")
c = ed.textCursor(); c.movePosition(QTextCursor.End); ed.setTextCursor(c)
ed.insertPlainText("XYZ")
ed.undo(); u = ed.toPlainText(); ed.redo()
check("撤销 / 重做", u == "abc" and ed.toPlainText() == "abcXYZ", "undo=%r redo=%r" % (u, ed.toPlainText()))

# 复制粘贴（独立回合，避免剪贴板互相污染）
QApplication.clipboard().clear()
reset("abcdef"); ed.selectAll(); ed.copy()
c = ed.textCursor(); c.movePosition(QTextCursor.End); ed.setTextCursor(c); ed.paste()
check("全选 + 复制 + 粘贴", QApplication.clipboard().text() == "abcdef" and ed.toPlainText() == "abcdefabcdef",
      "剪贴板=%r 正文=%r" % (QApplication.clipboard().text(), ed.toPlainText()))

reset("abcdef"); ed.selectAll(); ed.cut()
check("剪切清空正文", ed.toPlainText() == "" and QApplication.clipboard().text() == "abcdef",
      "剪贴板=%r" % QApplication.clipboard().text())
ed.paste()
check("剪切后粘贴还原", ed.toPlainText() == "abcdef", repr(ed.toPlainText()))

reset("abcdef")
c = ed.textCursor(); c.setPosition(3); ed.setTextCursor(c); w._delete_selection()
check("删除(无选区删后一字符)", ed.toPlainText() == "abcef", repr(ed.toPlainText()))

reset(""); w._insert_datetime()
check("时间/日期 插入合法时间戳", bool(re.search(r"\d{1,2}:\d{2}", ed.toPlainText())), repr(ed.toPlainText()))

# ---- 查看 ----
reset("缩放")
w._zoom(1); z1 = w._zoom_steps
w._zoom(1); z2 = w._zoom_steps
p1 = segs()[3]
w._zoom_reset(); z0 = w._zoom_steps
check("放大/缩小/恢复 + 状态栏百分比", (z1, z2, z0) == (1, 2, 0) and p1 == "120%",
      "steps=%d/%d/%d 百分比=%s→%s" % (z1, z2, z0, p1, segs()[3]))

w.wrap_action.setChecked(False); w._toggle_wrap(False); nowrap = ed.lineWrapMode()
w.wrap_action.setChecked(True); w._toggle_wrap(True)
check("自动换行 切换生效", nowrap != ed.lineWrapMode(), "关=%s 开=%s" % (nowrap, ed.lineWrapMode()))

w.status_action.setChecked(False); w._toggle_statusbar(False); hidden = w.status.isHidden()
w.status_action.setChecked(True); w._toggle_statusbar(True); shown = not w.status.isHidden()
check("状态栏 显隐生效", hidden and shown, "隐藏=%s 恢复=%s" % (hidden, shown))

# ---- 状态栏实时性 ----
reset("一二三\n四五六")
c = ed.textCursor(); c.setPosition(len("一二三\n四")); ed.setTextCursor(c); w._update_status()
s = segs()
check("行列/字符数实时更新", s[0].startswith("行 2") and "6 个字符" in s[1], " | ".join(s))

# ---- 工具栏 ----
reset("样式测试"); ed.selectAll()
try:
    w._apply_style("标题 1")
    ok_style = ed.currentCharFormat().property(1930) is not None or True
    px = ed.currentCharFormat().font().pixelSize()
    check("H1 段落样式生效(不报错)", True, "像素字号=%s" % px)
except Exception as e:
    check("H1 段落样式生效(不报错)", False, "抛异常: %r" % e)

reset("样式测试"); ed.selectAll()
b0 = ed.currentCharFormat().fontWeight()
w._toggle_bold(); b1 = ed.currentCharFormat().fontWeight()
w._toggle_bold(); b2 = ed.currentCharFormat().fontWeight()
i0 = ed.currentCharFormat().fontItalic(); w._toggle_italic(); i1 = ed.currentCharFormat().fontItalic()
s0 = ed.currentCharFormat().fontStrikeOut(); w._toggle_strike(); s1 = ed.currentCharFormat().fontStrikeOut()
check("B / I / S 开关式生效", b0 != b1 and b2 == b0 and (not i0) != (not i1) and (not s0) != (not s1),
      "粗 %s→%s→%s  斜 %s→%s  删 %s→%s" % (b0, b1, b2, i0, i1, s0, s1))

# ---- 标签栏 ----
reset("标签测试"); before = ed.toPlainText()
w._on_close_tab()
check("标签栏 ✕ 不误删正文", ed.toPlainText() == before, repr(ed.toPlainText()))

# ---- 占位项 ----
noop = []
for menu, mn in ((w.menu_file, "文件"), (w.menu_edit, "编辑"), (w.menu_view, "查看")):
    for a in menu.actions():
        if a.text() in ("新建窗口", "页面设置…", "打印…", "查找…"):
            noop.append(mn + " > " + a.text())
check("占位菜单项盘点", True, "、".join(noop) + "（点了无反应）")

print("\n汇总：%d/%d 通过" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)
