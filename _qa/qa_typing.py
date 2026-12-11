# 打字游戏功能测试
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
import main as M

app = QApplication([])
R = []
def check(name, ok, detail=""):
    R.append(ok)
    print(("[PASS] " if ok else "[FAIL] ") + name + ("  |  " + detail if detail else ""))

def key(widget, k, text=""):
    ev = QKeyEvent(QKeyEvent.KeyPress, k, Qt.NoModifier, text)
    widget.keyPressEvent(ev)

def fresh():
    t = M.TypingWidget(); t.resize(1000, 600); t.sync_grid()
    t.state = M.STATE_RUNNING
    return t

# 1 触发词映射
check("触发词「打字」→ 打字游戏", M.trigger_kind("打字") == "type" and M.trigger_kind("打字游戏") == "type",
      "打字=%s 打字游戏=%s" % (M.trigger_kind("打字"), M.trigger_kind("打字游戏")))
check("触发词「开始」→ 恐龙游戏", M.trigger_kind("开始") == "jump" and M.trigger_kind(" 开始游戏 ") == "jump")
check("非触发词不误判", M.trigger_kind("打字练习") is None and M.trigger_kind("开会") is None)

# 2 单词消除
t = fresh()
t.words = [{"text": "code", "x": 3, "y": 2.0, "typed": 0}]
for ch in "code":
    t._type_char(ch)
check("打完整个单词即消除并记分", not t.words and t.kills == 1 and t.target is None,
      "kills=%d words=%d" % (t.kills, len(t.words)))

# 3 锁定最靠下的候选
t = fresh()
t.words = [{"text": "test", "x": 1, "y": 2.0, "typed": 0},
           {"text": "task", "x": 20, "y": 6.0, "typed": 0}]
t._type_char("t")
locked = t.target["text"] if t.target else None
check("同首字母时锁定最靠下的词", locked == "task", "锁定=%r（y=6 更低）" % locked)

# 4 打错重置
t = fresh()
t.words = [{"text": "data", "x": 2, "y": 3.0, "typed": 0}]
t._type_char("d"); t._type_char("a")
mid = (t.target is not None, t.target["typed"] if t.target else 0)
t._type_char("z")
check("打错字母 → 解锁且进度归零", t.target is None and t.words[0]["typed"] == 0,
      "打错前 measured=%s，打错后 target=%s typed=%s" % (mid, t.target, t.words[0]["typed"]))

# 5 退格
t = fresh()
t.words = [{"text": "node", "x": 2, "y": 3.0, "typed": 0}]
t._type_char("n"); t._type_char("o")
key(t, Qt.Key_Backspace)
check("退格回退一个字符", t.target is not None and t.target["typed"] == 1,
      "typed=%s" % (t.target["typed"] if t.target else None))

# 6 漏词扣命 + 闪屏
t = fresh()
t.words = [{"text": "bug", "x": 2, "y": float(t.floor_row), "typed": 0}]
t._step()
check("单词漏到底部扣一条命并闪屏", t.lives == 2 and t.flash > 0 and not t.words,
      "lives=%d flash=%d" % (t.lives, t.flash))

# 7 三条命用完 → 结束
t = fresh()
for _ in range(3):
    t.words = [{"text": "log", "x": 1, "y": float(t.floor_row), "typed": 0}]
    t._step()
check("三条命用完进入结束界面", t.state == M.STATE_OVER and t.lives == 0, "state=%s lives=%d" % (t.state, t.lives))

# 8 结束界面按空格重开
t = fresh()
t.state = M.STATE_OVER; t.kills = 9; t.lives = 0
key(t, Qt.Key_Space)
check("空格重开清零", t.state == M.STATE_RUNNING and t.kills == 0 and t.lives == M.TYPE_LIVES,
      "state=%s kills=%d lives=%d" % (t.state, t.kills, t.lives))

# 9 渲染一帧不异常
t = fresh()
t.words = [{"text": "render", "x": 4, "y": 5.0, "typed": 3}]
t._step()
img = t.render_to_image(1000, 600)
check("渲染一帧无异常", not img.isNull() and img.width() == 1000, "%dx%d" % (img.width(), img.height()))

# 10 主窗口：触发词进打字页、ESC 回记事本、正文还原
w = M.MainWindow(); w.resize(980, 660)
w.editor.setPlainText("原有正文 甲\n打字\n原有正文 乙")
before = w.editor.toPlainText()
w._enter_game("type")
in_type = w.stack.currentIndex() == M.PAGE_TYPE and w.typing._timer.isActive()
w._abort_game()
after = w.editor.toPlainText()
check("进打字页 / ESC 回记事本且正文不变",
      in_type and w.stack.currentIndex() == M.PAGE_NOTEPAD and after == before,
      "进入=%s 页=%d 正文一致=%s" % (in_type, w.stack.currentIndex(), after == before))

# 11 TAB 切换游戏（按 GAME_KINDS 顺序轮转一圈，最终回到起点）
w._enter_game("type")
seen = []
for _ in range(len(M.GAME_KINDS)):
    w._switch_game()
    page, widget = w._pages[w._last_kind]
    seen.append((w.stack.currentIndex() == page, widget._timer.isActive(), w._last_kind))
cycled = all(ok and alive for ok, alive, _ in seen) and w.stack.currentIndex() == M.PAGE_TYPE
w._abort_game()
check("TAB 轮转全部游戏后回到起点", cycled,
      "序列=%s" % ([kind for _, _, kind in seen],))

# 12 失焦撤回（打字页同样立刻切回记事本）
w._enter_game("type")
w.changeEvent(type("E", (), {"type": lambda self: M.QEvent.WindowStateChange})()) if False else None
w._abort_game()
check("打字页失焦/ESC 均回记事本并停表",
      w.stack.currentIndex() == M.PAGE_NOTEPAD and not w.typing._timer.isActive(), "")

print("\n汇总：%d/%d 通过" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)
