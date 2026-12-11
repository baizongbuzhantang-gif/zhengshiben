import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
import main as M

app = QApplication([])
out = os.path.join(os.path.dirname(os.path.abspath(__file__)))

def snap(widget, name):
    path = os.path.join(out, name)
    widget.grab().save(path)
    print("saved", path, os.path.getsize(path), "bytes")

t = M.TypingWidget(); t.resize(980, 660); t.sync_grid()

# 开始界面
t.state = M.STATE_READY
snap(t, "typing_ready.png")

# 运行中：多个单词，其中一个打了一半（反白）
t.state = M.STATE_RUNNING
t.elapsed = 42.0; t.typed_ok = 96; t.typed_all = 103; t.kills = 11; t.lives = 2
t.words = [
    {"text": "deploy",  "x": 4,  "y": 2.0,  "typed": 3},
    {"text": "timeout", "x": 26, "y": 7.0,  "typed": 0},
    {"text": "schema",  "x": 52, "y": 4.0,  "typed": 0},
    {"text": "queue",   "x": 72, "y": 11.0, "typed": 5},
    {"text": "buffer",  "x": 14, "y": 14.0, "typed": 0},
]
t.target = t.words[0]
snap(t, "typing_run.png")

# 结束界面
t.state = M.STATE_OVER
t.kills = 37; t.typed_ok = 264; t.typed_all = 279; t.elapsed = 96.0; t.lives = 0
snap(t, "typing_over.png")
