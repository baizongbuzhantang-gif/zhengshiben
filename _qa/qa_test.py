#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立验收脚本（QA / Edward）。

只读测试：不修改 main.py，也不修改项目目录里的 config.json
（把 main.CONFIG_PATH 指向临时目录，保证测试可重复、无副作用）。

运行：
    QT_QPA_PLATFORM=offscreen python _qa/qa_test.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QFocusEvent, QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import main as M  # noqa: E402

RESULTS = []
SHOTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name, ("  |  " + detail) if detail else ""))
    return bool(ok)


def pump(n=6):
    for _ in range(n):
        QApplication.processEvents()


# ---------------------------------------------------------------------------
# 环境：把配置路径重定向到临时目录，避免污染项目 config.json
# ---------------------------------------------------------------------------
TMP = Path(tempfile.mkdtemp(prefix="zsb_qa_"))
M.CONFIG_PATH = TMP / "config.json"
M.ensure_config()
APP = M.ensure_qapp()
APP.setApplicationDisplayName(M.APP_NAME)

print("== 环境 ==")
print("   Qt platform : %s" % APP.platformName())
print("   config 重定向: %s" % M.CONFIG_PATH)
print("   源码: %s" % (ROOT / "main.py"))
import hashlib  # noqa: E402
_src_bytes = (ROOT / "main.py").read_bytes()
SRC_MD5 = hashlib.md5(_src_bytes).hexdigest()
print("   main.py md5: %s  (%d bytes, %d 行)"
      % (SRC_MD5, len(_src_bytes), _src_bytes.count(b"\n") + 1))
_exe = ROOT / "dist" / "正事本.exe"
if _exe.exists():
    print("   exe mtime  : %s" % __import__("datetime").datetime.fromtimestamp(_exe.stat().st_mtime))
print()


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def new_editor(text="", w=1000, h=1500):
    edit = M.NotepadEdit()
    edit.resize(w, h)
    edit.show()
    pump()
    # NotepadEdit 构造时自带 DEFAULT_TEXT，这里必须无条件覆盖（含空串）
    edit.setPlainText(text)
    cur = edit.textCursor()
    cur.movePosition(QTextCursor.End)
    edit.setTextCursor(cur)
    pump(2)
    return edit


def type_trigger(edit, word):
    """在光标处输入触发词并按回车（回车走真实的 keyPressEvent 路径）。

    注：QTest.keyClicks 在本机 Qt 上输入非 ASCII 字符会硬崩（测试框架限制，
    与产品代码无关），因此文字用 insertPlainText 写入，回车仍用真实按键事件。
    """
    if word:
        edit.textCursor().insertText(word)
        pump(2)
    QTest.keyClick(edit, Qt.Key_Return)
    pump(2)


def block_click_point(edit, block_no):
    """返回第 block_no 块起始位置在 viewport 里的中心点。"""
    block = edit.document().findBlockByNumber(block_no)
    cur = QTextCursor(block)
    rect = edit.cursorRect(cur)
    return rect.center()


def click_at(edit, point):
    QTest.mouseClick(edit.viewport(), Qt.LeftButton, Qt.NoModifier, point)
    pump(2)


def click_pos(edit, doc_pos):
    """点击文档中的某个字符位置（落点按当前布局实时计算，不用写死的块序号）。"""
    cu = QTextCursor(edit.document())
    cu.setPosition(doc_pos)
    click_at(edit, edit.cursorRect(cu).center())


def count_triggers(edit):
    hits = []
    edit.game_requested.connect(lambda: hits.append(1))
    return hits


# ===========================================================================
# A. 隐形按钮的位置稳定性
# ===========================================================================
print("== A. 隐形按钮位置稳定性 ==")

# A1: 触发词在中间，前后各插入 100+ 字后仍能点中
try:
    edit = new_editor(M.DEFAULT_TEXT + "\n开始")
    n_blocks = edit.document().blockCount()
    trig_block = n_blocks - 1
    type_trigger(edit, "")  # 触发词已在文本里，只需按回车
    pump(3)
    tc = edit._trigger_cursor
    start0, end0 = (tc.selectionStart(), tc.selectionEnd()) if tc else (-1, -2)
    txt0 = edit.document().toPlainText()[start0:end0]

    # 文档开头插入 5 行 × 24 字 = 125 字符
    c = QTextCursor(edit.document())
    c.setPosition(0)
    c.insertText("A" * 24 + "\n" + "B" * 24 + "\n" + "C" * 24 + "\n"
                 + "D" * 24 + "\n" + "E" * 25 + "\n")
    # 文档结尾插入 130 字符
    c2 = QTextCursor(edit.document())
    c2.movePosition(QTextCursor.End)
    c2.insertText("\n" + "Z" * 130)
    pump(3)

    tc2 = edit._trigger_cursor
    start1, end1 = (tc2.selectionStart(), tc2.selectionEnd()) if tc2 else (-1, -2)
    doc_txt = edit.document().toPlainText()
    txt1 = doc_txt[start1:end1]
    blk_txt = edit.document().findBlock(start1).text()
    shift = start1 - start0

    hits = count_triggers(edit)
    pt = block_click_point(edit, edit.document().findBlock(start1).blockNumber())
    inside = edit.viewport().rect().contains(pt)
    click_at(edit, pt)

    ok = (txt0 == "开始" and txt1 == "开始" and blk_txt.strip() == "开始"
          and shift >= 100 and inside and len(hits) == 1)
    check("A1 前后各插入 100+ 字后，触发区仍准确命中", ok,
          "原选区=%r→现选区=%r(位移 %d 字) 块文本=%r 视口内=%s 触发次数=%d"
          % (txt0, txt1, shift, blk_txt, inside, len(hits)))
    edit.deleteLater()
except Exception:
    check("A1 前后各插入 100+ 字后，触发区仍准确命中", False, traceback.format_exc().splitlines()[-1])

# A1b: 触发词位于文档最开头时，在位置 0 插入文字（边界模糊情形，单列观察）
try:
    edit = new_editor("开始")
    type_trigger(edit, "")
    tc = edit._trigger_cursor
    start0, end0 = tc.selectionStart(), tc.selectionEnd()
    c = QTextCursor(edit.document())
    c.setPosition(0)
    c.insertText("前置" * 60 + "\n")   # 在文档最开头插入一整段（含换行），共 121 字
    pump(3)
    tc2 = edit._trigger_cursor
    s1, e1 = tc2.selectionStart(), tc2.selectionEnd()
    txt1 = edit.document().toPlainText()[s1:e1]
    hits = count_triggers(edit)
    blk = edit.document().findBlock(s1)
    click_at(edit, block_click_point(edit, blk.blockNumber()))
    ok = (txt1 == "开始" and blk.text().strip() == "开始" and len(hits) == 1)
    check("A1b 触发词在文档首行时，位置 0 插入整段 121 字后仍命中", ok,
          "选区文本=%r(len=%d) 块文本=%r 触发次数=%d"
          % (txt1[:12], e1 - s1, blk.text(), len(hits)))
    edit.deleteLater()
except Exception:
    check("A1b 触发词在文档首行时，位置 0 插入 120 字后仍命中", False,
          traceback.format_exc().splitlines()[-1])

# A1c: 触发词所在「同一个块内」在位置 0 插入 120 字（不换行）
#      这是 _hit_trigger() 改成"判定选区内文字"的核心场景：
#      整行已不再是「开始」，但选区应自动平移到 [120,122] 且仍然可点。
try:
    e = new_editor("开始")
    type_trigger(e, "")
    pump(3)
    c = QTextCursor(e.document())
    c.setPosition(0)
    c.insertText("前置" * 60)          # 同一块内插入，不加换行
    pump(3)
    tc = e._trigger_cursor
    s, en = tc.selectionStart(), tc.selectionEnd()
    sel_txt = e.document().toPlainText()[s:en]
    alive = len(e._valid_triggers())
    blk_txt = e.document().findBlockByNumber(0).text()

    hits = count_triggers(e)
    on_word = []
    for pos in (s, s + 1):            # 触发词两个字符各点一次
        cu = QTextCursor(e.document())
        cu.setPosition(pos)
        before = len(hits)
        click_at(e, e.cursorRect(cu).center())
        on_word.append(len(hits) - before)
    # 边界：触发词紧后面、以及前面的普通文字，都不应触发
    cu = QTextCursor(e.document())
    cu.setPosition(en)
    before = len(hits)
    click_at(e, e.cursorRect(cu).center())
    after_word = len(hits) - before
    cu2 = QTextCursor(e.document())
    cu2.setPosition(5)
    before = len(hits)
    click_at(e, e.cursorRect(cu2).center())
    on_plain = len(hits) - before

    ok = (blk_txt != "开始" and s == 120 and en == 122 and sel_txt == "开始"
          and alive == 1 and on_word == [1, 1] and after_word == 0 and on_plain == 0)
    check("A1c 同一块内插入 120 字：选区自动平移、仍精准可点、不误触发", ok,
          "整行长度=%d(已非触发词) 选区=(%d,%d) 选区文字=%r 有效=%d "
          "点两字=%s 点词后=%d 点前文=%d"
          % (len(blk_txt), s, en, sel_txt, alive, on_word, after_word, on_plain))
    e.deleteLater()
except Exception:
    check("A1c 同一块内插入后仍可点", False, traceback.format_exc().splitlines()[-1])


# A2: 连续两次「开始」回车 → 两个可点区域
try:
    edit = new_editor("")
    type_trigger(edit, "开始")     # block0 = 开始, 光标到 block1
    type_trigger(edit, "开始")     # block1 = 开始, 光标到 block2
    pump(3)
    doc = edit.document()
    b0, b1 = doc.findBlockByNumber(0), doc.findBlockByNumber(1)
    hits = count_triggers(edit)
    click_at(edit, block_click_point(edit, 0))
    after_first = len(hits)
    click_at(edit, block_click_point(edit, 1))
    after_second = len(hits)
    ok = (b0.text().strip() == "开始" and b1.text().strip() == "开始"
          and after_first >= 1 and after_second >= 2)
    tc = edit._trigger_cursor
    span = (tc.selectionStart(), tc.selectionEnd()) if tc else (-1, -1)
    check("A2 两处「开始」都可点（各自独立触发）", ok,
          "block0=%r block1=%r 内存中唯一触发区=%s 点第一处后=%d 点第二处后=%d"
          % (b0.text(), b1.text(), span, after_first, after_second))
    edit.deleteLater()
except Exception:
    check("A2 两处「开始」都可点（各自独立触发）", False, traceback.format_exc().splitlines()[-1])

# A3: 整段删除触发词后再点原坐标 → 不进游戏、不抛异常
try:
    edit = new_editor(M.DEFAULT_TEXT + "\n开始")
    type_trigger(edit, "")
    pump(3)
    tc = edit._trigger_cursor
    s, e = tc.selectionStart(), tc.selectionEnd()
    pt = block_click_point(edit, edit.document().findBlock(s).blockNumber())
    # 整段选中删除（含换行）
    cur = edit.textCursor()
    cur.setPosition(s)
    cur.setPosition(min(e + 1, edit.document().characterCount() - 1), QTextCursor.KeepAnchor)
    cur.removeSelectedText()
    pump(3)
    hits = count_triggers(edit)
    err = None
    try:
        click_at(edit, pt)
    except Exception as exc:  # noqa: BLE001
        err = repr(exc)
    ok = (len(hits) == 0 and err is None)
    check("A3 删除触发词后点原坐标：不触发、无异常", ok,
          "触发次数=%d 异常=%s has_trigger残留=%s"
          % (len(hits), err or "无", edit.has_trigger()))
    edit.deleteLater()
except Exception:
    check("A3 删除触发词后点原坐标：不触发、无异常", False, traceback.format_exc().splitlines()[-1])

# A4: 触发后 Ctrl+Z 撤销 → 不崩溃，再点不报错
try:
    edit = new_editor(M.DEFAULT_TEXT + "\n开始")
    type_trigger(edit, "")
    pump(3)
    hits = count_triggers(edit)
    tc = edit._trigger_cursor
    s = tc.selectionStart()
    click_at(edit, block_click_point(edit, edit.document().findBlock(s).blockNumber()))
    first = len(hits)
    err = None
    try:
        edit.undo()
        pump(2)
        edit.undo()
        pump(2)
        tc2 = edit._trigger_cursor
        if tc2 is not None:
            blk = edit.document().findBlock(tc2.selectionStart())
            if blk.isValid():
                click_at(edit, block_click_point(edit, blk.blockNumber()))
        else:
            click_at(edit, QPoint(40, 40))
    except Exception as exc:  # noqa: BLE001
        err = repr(exc)
    ok = (first == 1 and err is None)
    check("A4 触发后 Ctrl+Z 撤销：不崩溃、再点无异常", ok,
          "首次触发=%d 撤销后异常=%s" % (first, err or "无"))
    edit.deleteLater()
except Exception:
    check("A4 触发后 Ctrl+Z 撤销：不崩溃、再点无异常", False, traceback.format_exc().splitlines()[-1])

# A5: 触发词变体
try:
    should_hit = ["开始", "开始游戏", " 开始 ", "  开始游戏  ", "\t开始\t"]
    should_miss = ["开始。", "开会", "重新开始", "开始 游戏", "开始游戏！", "开始!", "开始开始"]
    hit_detail = []
    miss_detail = []
    ok_hit = True
    ok_miss = True
    for word in should_hit:
        edit = new_editor("")
        type_trigger(edit, word)
        pump(2)
        hits = count_triggers(edit)
        doc = edit.document()
        blk_no = doc.blockCount() - 2
        if blk_no >= 0:
            click_at(edit, block_click_point(edit, blk_no))
        got = len(hits) > 0
        if not got:
            ok_hit = False
            hit_detail.append("%r未命中" % word)
        edit.deleteLater()
    for word in should_miss:
        edit = new_editor("")
        type_trigger(edit, word)
        pump(2)
        hits = count_triggers(edit)
        doc = edit.document()
        blk_no = doc.blockCount() - 2
        if blk_no >= 0:
            click_at(edit, block_click_point(edit, blk_no))
        got = len(hits) > 0
        if got:
            ok_miss = False
            miss_detail.append("%r误命中" % word)
        edit.deleteLater()
    check("A5 触发词变体：应命中 %d 个 / 应不命中 %d 个" % (len(should_hit), len(should_miss)),
          ok_hit and ok_miss,
          "应命中失败:%s 应不命中误判:%s" % (hit_detail or "无", miss_detail or "无"))
except Exception:
    check("A5 触发词变体", False, traceback.format_exc().splitlines()[-1])


# A6: 端到端集成（真实用户路径）：MainWindow 里点隐形按钮 → 进游戏页
try:
    win = M.MainWindow()
    win.resize(980, 660)
    win.show()
    pump(8)
    ed = win.editor
    ed.setPlainText("")
    cur = ed.textCursor()
    cur.movePosition(QTextCursor.End)
    ed.setTextCursor(cur)
    pump(2)
    ed.textCursor().insertText("开始")
    pump(2)
    QTest.keyClick(ed, Qt.Key_Return)
    pump(3)
    blk = ed.document().findBlockByNumber(0)
    pt = ed.cursorRect(QTextCursor(blk)).center()
    QTest.mouseClick(ed.viewport(), Qt.LeftButton, Qt.NoModifier, pt)
    pump(4)
    # 新流程：点击隐形按钮 → 先进游戏菜单层
    in_menu = win.stack.currentIndex() == M.PAGE_MENU
    QTest.keyClick(win.menu, Qt.Key_Return)      # 菜单里回车 → 开第一款（恐龙）
    pump(4)
    in_game = win.stack.currentIndex() == M.PAGE_GAME
    timer_on = win.game._timer.isActive()
    # ESC 回来，正文与触发词仍在
    win.game._grace_until = 0.0
    QTest.keyClick(win.game, Qt.Key_Escape)
    pump(4)
    back = win.stack.currentIndex() == M.PAGE_NOTEPAD
    text_kept = "开始" in ed.toPlainText()
    # 再点一次仍能进（按钮没被 ESC 破坏）
    pt2 = ed.cursorRect(QTextCursor(ed.document().findBlockByNumber(0))).center()
    QTest.mouseClick(ed.viewport(), Qt.LeftButton, Qt.NoModifier, pt2)
    pump(4)
    again_menu = win.stack.currentIndex() == M.PAGE_MENU
    QTest.keyClick(win.menu, Qt.Key_Return)
    pump(4)
    again = win.stack.currentIndex() == M.PAGE_GAME
    check("A6 端到端：点隐形按钮→菜单层→回车进游戏→ESC→正文保留→可再次进入",
          in_menu and in_game and timer_on and back and text_kept and again_menu and again,
          "进菜单=%s 进游戏=%s timer=%s 返回=%s 正文保留=%s 再次进菜单=%s 再次进入=%s"
          % (in_menu, in_game, timer_on, back, text_kept, again_menu, again))
    win._abort_game()
    pump(2)
    win.deleteLater()
except Exception:
    check("A6 端到端集成", False, traceback.format_exc().splitlines()[-1])


# A7: 多触发词回归 —— 删掉第一个后，第二个仍可用
try:
    e = new_editor("")
    type_trigger(e, "开始")
    type_trigger(e, "开始")
    pump(3)
    n_before = len(e._triggers)
    cur = e.textCursor()
    cur.setPosition(0)
    cur.setPosition(2, QTextCursor.KeepAnchor)
    cur.removeSelectedText()
    pump(3)
    alive = len(e._valid_triggers())
    hits = count_triggers(e)
    blk1 = e.document().findBlockByNumber(1)
    click_at(e, block_click_point(e, 1))
    ok = (n_before == 2 and alive == 1 and blk1.text().strip() == "开始" and len(hits) == 1)
    check("A7 删掉第一个触发词后，第二个仍可点（无悬空 cursor）", ok,
          "触发区 %d→有效 %d，点剩余那个→%d 次" % (n_before, alive, len(hits)))
    e.deleteLater()
except Exception:
    check("A7 多触发词回归", False, traceback.format_exc().splitlines()[-1])

# A8: 同一行反复回车后，点击行为必须仍然正确
#     —— 注意：不能用写死的 block 序号当落点。3 次回车后文档是
#        "开始\n\n\n\n开始\n"，block1 已经是空行，不是触发词。
#        落点必须从 _valid_triggers() 动态取，同时验证空行不可点。
try:
    e = new_editor("")
    type_trigger(e, "开始")
    type_trigger(e, "开始")
    pump(3)
    n_before = len(e._triggers)
    for _ in range(3):
        c = e.textCursor()
        c.setPosition(0)
        e.setTextCursor(c)
        QTest.keyClick(e, Qt.Key_Return)
        pump(2)
    n_after = len(e._triggers)
    spans = sorted((t.selectionStart(), t.selectionEnd()) for t in e._valid_triggers())
    hits = count_triggers(e)

    seq = []
    for (s, _en) in spans:                 # 每个有效触发区各点一次
        before = len(hits)
        click_pos(e, s)
        seq.append(len(hits) - before)
    # 空行不应是按钮：点第 1 块（空行）行首
    empty_pos = e.document().findBlockByNumber(1).position()
    before = len(hits)
    click_pos(e, empty_pos)
    on_empty = len(hits) - before

    ok = (n_after == n_before == 2 and len(spans) == 2
          and seq == [1, 1] and on_empty == 0)
    check("A8 同一行反复回车后：两个触发区各点一次各触发 1 次、空行不可点", ok,
          "触发区 %d→%d 有效=%s 逐区点击=%s 点空行=%d"
          % (n_before, n_after, spans, seq, on_empty))
    e.deleteLater()
except Exception:
    check("A8 重复登记回归", False, traceback.format_exc().splitlines()[-1])


# A9: 同一行反复回车 —— 触发区列表必须保持有界（去重是否真的生效）
try:
    e = new_editor("")
    type_trigger(e, "开始")
    type_trigger(e, "开始")
    pump(3)
    n0 = len(e._triggers)
    for _ in range(5):
        c = e.textCursor()
        c.setPosition(0)
        e.setTextCursor(c)
        QTest.keyClick(e, Qt.Key_Return)
        pump(2)
    n1 = len(e._triggers)
    blocks = e.document().blockCount()
    spans = sorted((t.selectionStart(), t.selectionEnd()) for t in e._valid_triggers())
    ok_bounded = (n1 == n0)          # 期望去重生效，列表长度不变
    check("A9 同一行反复回车 5 次：触发区列表应有界（去重生效）", ok_bounded,
          "列表 %d→%d（期望恒 %d）块数=%d 有效选区=%s"
          % (n0, n1, n0, blocks, spans))
    e.deleteLater()
except Exception:
    check("A9 去重", False, traceback.format_exc().splitlines()[-1])


# ===========================================================================
# B. 失焦撤回的彻底性
# ===========================================================================
print()
print("== B. 失焦撤回彻底性 ==")


def new_window():
    win = M.MainWindow()
    win.resize(980, 660)
    win.show()
    pump(6)
    return win


# B6: _abort_game 全面复位
try:
    win = new_window()
    M.write_high_score(4321)
    win.game.reset_session()
    win.game.hi = 4321
    win._enter_game()
    pump(3)
    # 人为造出"玩到一半"的状态
    win.game.state = M.STATE_RUNNING
    win.game.score = 137.0
    win.game.obstacles = [{"kind": "cactus_small", "x": 30.0, "alt": 0, "w": 3, "h": 7}]
    win.game.spawn_wait = 5
    timer_running = win.game._timer.isActive()

    win._abort_game()
    pump(4)
    g = win.game
    ok = (timer_running
          and win.stack.currentIndex() == M.PAGE_NOTEPAD
          and not g._timer.isActive()
          and g.state == M.STATE_READY
          and g.obstacles == []
          and g.score == 0.0
          and g.hi == 4321)
    check("B6 _abort_game：回记事本/停表/READY/障碍清空/分数归零/最高分保留", ok,
          "进游戏时timer=%s → 退出后 index=%d timer=%s state=%s obstacles=%d score=%s hi=%s"
          % (timer_running, win.stack.currentIndex(), g._timer.isActive(),
             g.state, len(g.obstacles), g.score, g.hi))
    win.deleteLater()
except Exception:
    check("B6 _abort_game 全面复位", False, traceback.format_exc().splitlines()[-1])

# B7: 连续 3 次 进游戏→撤回，分数每次从 0 起
try:
    win = new_window()
    M.write_high_score(999)
    win.game.reset_session()
    win.game.hi = 999
    rounds = []
    err = None
    try:
        for _ in range(3):
            win._enter_game()
            pump(2)
            start_score = win.game.score
            # 推进若干逻辑帧累积分数
            win.game.state = M.STATE_RUNNING
            for _i in range(30):
                win.game._step()
            mid_score = win.game.score
            win.game.obstacles = [{"kind": "cactus_med", "x": 40.0, "alt": 0, "w": 5, "h": 9}]
            win._abort_game()
            pump(2)
            rounds.append((start_score, mid_score, win.game.score,
                           len(win.game.obstacles), win.game.hi))
    except Exception as exc:  # noqa: BLE001
        err = repr(exc)
    ok = (err is None
          and all(r[0] == 0.0 for r in rounds)
          and all(r[1] > 0.0 for r in rounds)
          and all(r[2] == 0.0 for r in rounds)
          and all(r[3] == 0 for r in rounds)
          and all(r[4] == 999 for r in rounds))
    check("B7 3 次 进游戏→撤回：每局分数从 0 起、无残留累加", ok,
          "各轮(起始/玩中/撤回后/障碍/最高)=%s 异常=%s" % (rounds, err or "无"))
    win.deleteLater()
except Exception:
    check("B7 3 次进出无残留", False, traceback.format_exc().splitlines()[-1])

# B8: 失焦 / 最小化 → 真的切回记事本页
# 注：offscreen 平台下 isActiveWindow() 恒为 True，无法模拟"窗口被别的窗口夺走激活"，
#     因此 Alt+Tab 分支只能在真机验证；这里用 focusOutEvent 与 showMinimized 两条
#     真实可触发的路径证明撤回逻辑本身是对的。
try:
    win = new_window()
    win._enter_game()
    pump(2)
    win._grace_until = 0.0
    win.game._grace_until = 0.0
    win.game.focusOutEvent(QFocusEvent(QEvent.FocusOut))
    pump(3)
    after_focusout = win.stack.currentIndex()

    win._enter_game()
    pump(2)
    win._grace_until = 0.0
    win.game._grace_until = 0.0
    win.showMinimized()
    pump(5)
    after_minimize = win.stack.currentIndex()
    minimized_flag = win.isMinimized()
    win.showNormal()
    pump(4)

    ok = (after_focusout == M.PAGE_NOTEPAD and after_minimize == M.PAGE_NOTEPAD
          and not win.game._timer.isActive())
    check("B8 失焦/最小化 → 立刻回到记事本页（不是留在游戏页暂停）", ok,
          "focusOut后 index=%d, showMinimized后 index=%d(最小化=%s), timer=%s；"
          "offscreen 下 isActiveWindow() 恒 True，Alt+Tab 分支需真机确认"
          % (after_focusout, after_minimize, minimized_flag, win.game._timer.isActive()))
    win.deleteLater()
except Exception:
    check("B8 失焦 → 立刻回到记事本页", False, traceback.format_exc().splitlines()[-1])

# B9: ESC 关闭信号路径 + 现场还原（正文/光标/滚动）
try:
    win = new_window()
    ed = win.editor
    ed.setPlainText("\n".join("第 %d 行内容" % i for i in range(120)))
    pump(3)
    cur = ed.textCursor()
    cur.setPosition(200)
    ed.setTextCursor(cur)
    ed.verticalScrollBar().setValue(15)
    pump(3)
    text_before = ed.toPlainText()
    pos_before = ed.textCursor().position()
    scroll_before = ed.verticalScrollBar().value()

    win._enter_game()
    pump(3)
    win.game._grace_until = 0.0
    QTest.keyClick(win.game, Qt.Key_Escape)
    pump(4)
    ok = (win.stack.currentIndex() == M.PAGE_NOTEPAD
          and ed.toPlainText() == text_before
          and ed.textCursor().position() == pos_before
          and ed.verticalScrollBar().value() == scroll_before
          and ed.hasFocus())
    check("B9 ESC 返回：正文/光标/滚动位置原样还原", ok,
          "index=%d 正文一致=%s 光标=%d(原 %d) 滚动=%d(原 %d) 焦点=%s"
          % (win.stack.currentIndex(), ed.toPlainText() == text_before,
             ed.textCursor().position(), pos_before,
             ed.verticalScrollBar().value(), scroll_before, ed.hasFocus()))
    win.deleteLater()
except Exception:
    check("B9 ESC 返回现场还原", False, traceback.format_exc().splitlines()[-1])


# ===========================================================================
# C. 隐蔽性静态 / 运行时审计
# ===========================================================================
print()
print("== C. 隐蔽性审计 ==")

# C8: 记事本外壳可见字符串黑名单（运行时真实抓取，排除游戏页）
try:
    win = new_window()
    pump(4)
    shell_texts = []
    shell_texts.append(win.windowTitle())
    shell_texts.append(QApplication.applicationDisplayName() or "")
    shell_texts.extend(M.widget_texts(win))
    shell_texts.extend(win.status.texts())
    # 标签栏、工具栏、菜单、状态栏单独再抓一遍，确保覆盖
    for w in (win.tabs, win.tools, win.status):
        shell_texts.extend(M.widget_texts(w))
    # 设置对话框 / 关闭确认框的文案（静态常量）
    shell_texts.extend(["设置", "字体", "字号", "自动换行", "主题", "浅色", "深色",
                        "是否要将更改保存到 无标题？", "保存", "不保存", "取消",
                        "打开", "另存为", "打开失败", "保存失败", "记事本"])
    shell_texts.extend(M.ABOUT_HTML.split("\n"))

    ban = ["正事", "摸鱼", "恐龙", "跳一跳", "dino", "game", "闯关", "得分"]
    hits = []
    for text in shell_texts:
        low = str(text).lower()
        for word in ban:
            if word.lower() in low:
                hits.append("%s <- %r" % (word, str(text)[:40]))
    uniq = len(set(shell_texts))
    check("C8 记事本外壳可见字符串零泄露（%d 条去重文案 × %d 个禁词）" % (uniq, len(ban)),
          not hits, "命中: %s" % (hits[:6] or "无"))
    win.deleteLater()
except Exception:
    check("C8 外壳零泄露", False, traceback.format_exc().splitlines()[-1])

# C9: 无网络调用（源码级）
try:
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    net_tokens = ["urllib", "requests", "socket", "http://", "https://", "webbrowser",
                  "aiohttp", "ftplib", "smtplib", "telnetlib"]
    found = [t for t in net_tokens if t in src]
    check("C9 无任何网络调用痕迹", not found, "命中: %s" % (found or "无"))
except Exception:
    check("C9 无网络调用", False, traceback.format_exc().splitlines()[-1])

# C10: 无网页残留 / 无 tkinter
try:
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    bad = []
    for token in ('type="module"', "type='module'", "import tkinter", "from tkinter",
                  "Tkinter", "QWebEngine", "QWebView", "import electron"):
        if token in src:
            bad.append(token)
    check("C10 无网页残留 / 无 tkinter / 无 WebEngine", not bad, "命中: %s" % (bad or "无"))
except Exception:
    check("C10 无网页残留", False, traceback.format_exc().splitlines()[-1])

# C11: config.json 键集 + save_config 白名单
try:
    disk_cfg = ROOT / "config.json"
    import json as _json
    disk_keys = set(_json.loads(disk_cfg.read_text(encoding="utf-8")).keys()) if disk_cfg.exists() else set()
    expect = {"font", "size", "wrap", "scrollPos"}
    # save_config 必须丢弃未知键
    p = TMP / "probe.json"
    M.save_config({"font": "Consolas", "size": 15, "wrap": True, "scrollPos": 7,
                   "hi": 999, "score": 1, "game": "x", "dino": 1}, p)
    probe_keys = set(_json.loads(p.read_text(encoding="utf-8")).keys())
    ok = (disk_keys == expect and probe_keys == expect and M.read_high_score(p) == 7)
    check("C11 config.json 键集恰为 {font,size,wrap,scrollPos}；save_config 只写白名单", ok,
          "磁盘键集=%s 白名单过滤后=%s 伪装最高分回读=%s"
          % (sorted(disk_keys), sorted(probe_keys), M.read_high_score(p)))
except Exception:
    check("C11 config 键集", False, traceback.format_exc().splitlines()[-1])

# C12: 无暂停态死代码
try:
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    dead = [t for t in ("STATE_PAUSED", "_pause", "_resume", "paused") if t in src]
    check("C12 无 STATE_PAUSED / _pause / _resume 死代码", not dead, "命中: %s" % (dead or "无"))
except Exception:
    check("C12 无暂停死代码", False, traceback.format_exc().splitlines()[-1])

# C13: 隐藏入口不可见于菜单（Win11 记事本无"关于"，也没有任何游戏入口）
try:
    win = new_window()
    pump(3)
    all_action_texts = [a.text() for a in win.findChildren(type(win.wrap_action))]
    suspicious = [t for t in all_action_texts if any(k in t for k in ("游戏", "开始", "玩"))]
    # 触发词"开始"不应出现在任何菜单项里
    ok = not suspicious
    check("C13 菜单/动作里没有任何游戏入口（共 %d 项）" % len(all_action_texts), ok,
          "可疑项: %s" % (suspicious or "无"))
    win.deleteLater()
except Exception:
    check("C13 菜单无游戏入口", False, traceback.format_exc().splitlines()[-1])


# ===========================================================================
# D. 健壮性
# ===========================================================================
print()
print("== D. 健壮性 ==")

# ---- 障碍物构造助手：尺寸一律取自精灵，避免写死行列数 ----
def obs_of(kind, x, alt=0):
    sprite = M.SPRITES[kind]
    return {"kind": kind, "x": float(x), "alt": int(alt),
            "w": len(sprite[0]), "h": len(sprite)}


# D13: 极端尺寸下渲染不越界 / 不抛异常
try:
    sizes = [(640, 420), (720, 460), (1920, 1080), (2560, 1440), (320, 200), (120, 90)]
    errs = []
    for (w, h) in sizes:
        for state in (M.STATE_READY, M.STATE_RUNNING, M.STATE_OVER):
            try:
                gw = M.GameWidget()
                gw.resize(w, h)
                gw.sync_grid()
                gw.state = state
                gw.score = 760.0
                gw.obstacles = [obs_of("cactus_group", 3.0, 0), obs_of("ptero_up", 6.0, 4)]
                img = gw.render_to_image(w, h)
                if img.isNull():
                    errs.append("%dx%d/%s:null" % (w, h, state))
                gw.deleteLater()
            except Exception as exc:  # noqa: BLE001
                errs.append("%dx%d/%s:%r" % (w, h, state, exc))
    check("D13 极端尺寸 × 三种状态渲染（%d 组）不越界不抛异常" % (len(sizes) * 3),
          not errs, "异常: %s" % (errs[:4] or "无"))
except Exception:
    check("D13 极端尺寸渲染", False, traceback.format_exc().splitlines()[-1])

# D13b: MainWindow 最小尺寸与最大化下抓帧
try:
    win = new_window()
    errs = []
    for (w, h) in ((720, 460), (2560, 1440)):
        try:
            win.resize(w, h)
            pump(4)
            win._enter_game()
            pump(3)
            win.game.state = M.STATE_RUNNING
            for _i in range(20):
                win.game._step()
            pm = win.grab()
            if pm.isNull():
                errs.append("%dx%d:null" % (w, h))
            win._abort_game()
            pump(3)
        except Exception as exc:  # noqa: BLE001
            errs.append("%dx%d:%r" % (w, h, exc))
    check("D13b MainWindow 最小(720×460)/最大(2560×1440) 进游戏抓帧无异常",
          not errs, "异常: %s" % (errs or "无"))
    win.deleteLater()
except Exception:
    check("D13b MainWindow 尺寸抓帧", False, traceback.format_exc().splitlines()[-1])

# D14: 精灵矩阵合法性
try:
    detail = []
    ok = True
    for name, sprite in M.SPRITES.items():
        if not sprite:
            ok = False
            detail.append(name + ":empty")
            continue
        widths = {len(r) for r in sprite}
        if len(widths) != 1:
            ok = False
            detail.append("%s:ragged%s" % (name, sorted(widths)))
        if any(len(r.strip()) == 0 for r in sprite):
            ok = False
            detail.append(name + ":blankrow")
        kinds = {ch for r in sprite for ch in r if ch != " "}
        if len(kinds) < 5:
            ok = False
            detail.append("%s:kinds=%d" % (name, len(kinds)))
    global_chars = set()
    for sprite in M.SPRITES.values():
        for r in sprite:
            global_chars |= set(r)
    global_chars |= set(M.CHARSET)
    ok = ok and len(global_chars) >= 30
    check("D14 精灵矩阵：等长/无空行/单精灵字符≥5；全局字符集去重 %d 种(≥30)"
          % len(global_chars), ok, "问题: %s" % (detail or "无"))
except Exception:
    check("D14 精灵矩阵", False, traceback.format_exc().splitlines()[-1])

# D15: AABB 三组矩形
try:
    a = (0.0, 0.0, 10.0, 10.0)
    intersect = (5.0, 5.0, 15.0, 15.0)
    separate = (20.0, 20.0, 30.0, 30.0)
    touching = (10.0, 0.0, 20.0, 10.0)     # 仅边界相接
    contained = (2.0, 2.0, 4.0, 4.0)
    res = (M.aabb_overlap(a, intersect), M.aabb_overlap(a, separate),
           M.aabb_overlap(a, touching), M.aabb_overlap(a, contained),
           M.aabb_overlap(a, a))
    ok = res == (True, False, False, True, True)
    check("D15 AABB：相交=True 相离=False 贴边=False 包含=True 自身=True", ok,
          "实际=%s" % (res,))
except Exception:
    check("D15 AABB", False, traceback.format_exc().splitlines()[-1])

# D16: 真实碰撞链路（不跳必死、跳过则活）
try:
    gw = M.GameWidget()
    gw.resize(900, 500)
    gw.sync_grid()
    gw.state = M.STATE_RUNNING
    gw.score = 10.0
    # 把仙人掌摆到恐龙躯干上（x 相对 DINO_COL，尺寸取自精灵）
    gw.obstacles = [obs_of("cactus_med", M.DINO_COL + 1, 0)]
    gw.spawn_wait = 99999
    gw._step()
    dead_when_overlap = (gw.state == M.STATE_OVER)
    # 重置后让恐龙飞得足够高（高度按障碍行数推导，不写死），同样的障碍不应判死
    clear_y = float(len(M.SPRITES["cactus_med"]) + 6)
    gw.reset_session()
    gw.state = M.STATE_RUNNING
    gw.score = 10.0
    gw.dino_y = clear_y
    gw.vy = 0.0
    gw.obstacles = [obs_of("cactus_med", M.DINO_COL + 1, 0)]
    gw.spawn_wait = 99999
    gw._step()
    alive_when_airborne = (gw.state == M.STATE_RUNNING)
    check("D16 碰撞链路：重叠即死 / 高空越过不死", dead_when_overlap and alive_when_airborne,
          "重叠→%s 高空(dino_y=%.0f)→%s"
          % ("OVER" if dead_when_overlap else gw.state, clear_y,
             "RUNNING" if alive_when_airborne else gw.state))
    gw.deleteLater()
except Exception:
    check("D16 碰撞链路", False, traceback.format_exc().splitlines()[-1])

# D17: 夜间模式边界
try:
    gw = M.GameWidget()
    gw.resize(900, 500)
    cases = {0: False, 699: False, 700: True, 850: True, 999: True, 1000: False, 1700: True}
    bad = []
    for score, expect in cases.items():
        gw.score = float(score)
        if gw.is_night() != expect:
            bad.append("score=%d expect=%s got=%s" % (score, expect, gw.is_night()))
    check("D17 夜间模式区间 [700,1000) 判定正确", not bad, "异常: %s" % (bad or "无"))
    gw.deleteLater()
except Exception:
    check("D17 夜间模式", False, traceback.format_exc().splitlines()[-1])

# D18: 分数/最高分持久化只落 scrollPos
try:
    p = TMP / "hs.json"
    M.ensure_config(p)
    M.write_high_score(258, p)
    import json as _json
    data = _json.loads(p.read_text(encoding="utf-8"))
    ok = (data.get("scrollPos") == 258 and set(data.keys()) == {"font", "size", "wrap", "scrollPos"}
          and M.read_high_score(p) == 258)
    check("D18 最高分写入落在 scrollPos，文件键集不变", ok, "落盘=%s" % data)
except Exception:
    check("D18 最高分持久化", False, traceback.format_exc().splitlines()[-1])


# D19: 可玩性 —— 每种障碍都必须存在可过窗口，且时间窗口不能窄到不可玩
#      做法：把障碍放在离恐龙 d 格处，立刻执行该障碍对应的正确操作，
#      模拟到障碍完全掠过，统计"能活下来"的 d 区间。
#      断言只看结构性质（有窗口、窗口够宽），不写死调参数字，避免下次调参误报。
try:
    def _survive(kind, alt, action, d, score):
        g = M.GameWidget()
        g.resize(1000, 560)
        g.sync_grid()
        g.state = M.STATE_RUNNING
        g.score = score
        g.obstacles = [obs_of(kind, M.DINO_COL + d, alt)]
        g.spawn_wait = 10 ** 9
        if action == "tap":
            g.vy = -M.JUMP_VELOCITY * M.PHYS_SCALE
            g._jump_held = False
        elif action == "hold":
            g.vy = -M.JUMP_VELOCITY * M.PHYS_SCALE
            g._jump_held = True
        elif action == "duck":
            g.ducking = True
        for _i in range(600):
            g._step()
            if g.state != M.STATE_RUNNING:
                g.deleteLater()
                return False
            if (not g.obstacles
                    or all(float(o["x"]) + int(o["w"]) < M.DINO_COL - 3 for o in g.obstacles)):
                g.deleteLater()
                return True
        g.deleteLater()
        return True

    def _window(kind, alt, action, score):
        alive = []
        d = 0.5
        while d <= 40.0:
            if _survive(kind, alt, action, d, score):
                alive.append(d)
            d += 0.5
        return alive

    def _speed(score):
        return min(M.MAX_SPEED, M.BASE_SPEED + score * M.SPEED_PER_POINT)

    # 每种障碍的"正确操作"
    cases = [("cactus_small", 0, "tap"), ("cactus_small", 0, "hold"),
             ("cactus_med", 0, "hold"), ("cactus_group", 0, "hold"),
             ("ptero_up", 0, "hold"), ("ptero_up", 4, "duck")]
    MIN_FRAMES = 5.0          # 最小可玩时间窗口（帧）——实测最窄 8 帧，留足余量
    problems = []
    report_rows = []
    for kind, alt, act in cases:
        for score, tag in ((0.0, "低速"), (2000.0, "高速")):
            w = _window(kind, alt, act, score)
            if not w:
                problems.append("%s/%s/%s %s 无可过窗口" % (kind, alt, act, tag))
                report_rows.append("%s/%s/%s %s=空" % (kind, alt, act, tag))
                continue
            frames = len(w) * 0.5 / _speed(score)
            if frames < MIN_FRAMES:
                problems.append("%s/%s/%s %s 窗口仅 %.1f 帧" % (kind, alt, act, tag, frames))
            report_rows.append("%s/%s/%s %s=%.1f~%.1f(%.1f帧)"
                               % (kind, alt, act, tag, w[0], w[-1], frames))
    check("D19 可玩性：6 类障碍在低速/高速下都有可过窗口且时间窗口≥%.0f 帧" % MIN_FRAMES,
          not problems,
          "；".join(report_rows) if not problems else "问题: %s" % problems)
except Exception:
    check("D19 可玩性窗口", False, traceback.format_exc().splitlines()[-1])

# D20: 蹲下判定 —— 中层翼龙蹲下必活、不蹲必死（含蹲下判定盒确实变矮）
try:
    g = M.GameWidget()
    g.resize(1000, 560)
    g.sync_grid()
    g.state = M.STATE_RUNNING
    g.score = 400.0
    g.obstacles = [obs_of("ptero_up", M.DINO_COL + 6, 4)]
    g.spawn_wait = 10 ** 9
    g.ducking = True
    for _i in range(120):
        g._step()
        if g.state != M.STATE_RUNNING:
            break
    duck_ok = (g.state == M.STATE_RUNNING)

    g.reset_session()
    g.state = M.STATE_RUNNING
    g.score = 400.0
    g.ducking = False
    g.obstacles = [obs_of("ptero_up", M.DINO_COL + 6, 4)]
    g.spawn_wait = 10 ** 9
    for _i in range(120):
        g._step()
        if g.state != M.STATE_RUNNING:
            break
    stand_dead = (g.state == M.STATE_OVER)
    check("D20 中层翼龙：蹲下必活 / 站立必死", duck_ok and stand_dead,
          "蹲下→%s 站立→%s" % ("RUNNING" if duck_ok else "OVER",
                              "OVER" if stand_dead else "RUNNING"))
    g.deleteLater()
except Exception:
    check("D20 蹲下判定", False, traceback.format_exc().splitlines()[-1])


# D21: 连续障碍可行性 —— 最高速 + 最小生成间距（最坏情况）下，是否"必死"
#      只断言"存在可活时机"（>0），不断言具体比例：比例属难度调参，不该锁死。
#      背景：spawn 的硬下限是 18 帧，最高速下 = 24.3 格；而按住跳滞空 36 帧
#            = 48.6 格。即"一次跳跃能横跨两个最小间距"，几何上存在被夹死的风险。
try:
    SP_MAX = M.MAX_SPEED
    gap_min = 18 * SP_MAX          # 最小间距换算成格
    _WIN = {"cactus_small": (0.5, 33.5, "tap"), "cactus_med": (11.5, 41.0, "hold"),
            "cactus_group": (13.0, 38.5, "hold"), "ptero": (7.5, 40.5, "hold")}

    def _two_obstacle(kind_a, kind_b, gap_cells, d_a, first_action):
        g = M.GameWidget()
        g.resize(1000, 560)
        g.sync_grid()
        g.state = M.STATE_RUNNING
        g.score = 2000.0
        g.obstacles = [obs_of(kind_a, M.DINO_COL + d_a, 0),
                       obs_of(kind_b, M.DINO_COL + d_a + gap_cells, 0)]
        g.spawn_wait = 10 ** 9
        g.vy = -M.JUMP_VELOCITY * M.PHYS_SCALE
        g._jump_held = (first_action == "hold")
        landed = False
        for _i in range(400):
            if landed:                      # 落地后按窗口续跳
                ahead = [o for o in g.obstacles
                         if float(o["x"]) + int(o["w"]) > M.DINO_COL - 1]
                if ahead:
                    o = min(ahead, key=lambda o: float(o["x"]))
                    d = float(o["x"]) - M.DINO_COL
                    lo, hi, act = _WIN[str(o["kind"])]
                    if lo <= d <= hi:
                        g.vy = -M.JUMP_VELOCITY * M.PHYS_SCALE
                        g._jump_held = (act == "hold")
            g._step()
            if g.dino_y == 0.0 and g.vy == 0.0:
                landed = True
            if g.state != M.STATE_RUNNING:
                g.deleteLater()
                return False
            if (not g.obstacles
                    or all(float(o["x"]) + int(o["w"]) < M.DINO_COL - 3 for o in g.obstacles)):
                g.deleteLater()
                return True
        g.deleteLater()
        return True

    def _feasible(kind_a, kind_b, gap_cells):
        total = alive = 0
        d = 13.0
        while d <= 38.5:
            for fa in ("tap", "hold"):
                total += 1
                if _two_obstacle(kind_a, kind_b, gap_cells, d, fa):
                    alive += 1
            d += 1.0
        return alive, total

    pairs = [("cactus_group", "cactus_group"), ("cactus_small", "cactus_group")]
    rows = []
    ok = True
    for (a, b) in pairs:
        at_min, total = _feasible(a, b, gap_min)
        at_wide, _t2 = _feasible(a, b, 48.0)
        rows.append("%s+%s 最小间距 %.1f格=%d/%d，48格=%d/%d"
                    % (a[7:], b[7:], gap_min, at_min, total, at_wide, _t2))
        if at_min == 0:
            ok = False
    check("D21 最高速+最小间距下连续障碍仍存在可活时机（非必死）", ok, "；".join(rows))
except Exception:
    check("D21 连续障碍可行性", False, traceback.format_exc().splitlines()[-1])


# ===========================================================================
# E. 视觉证据
# ===========================================================================
# 注意：本机 offscreen 平台没有任何字体（所有字形都渲染成 tofu □ 方块），
# 在这里抓图毫无证据价值，且会覆盖掉真实截图。
# 视觉证据统一由 _qa/qa_shots.py 在 **windows 原生平台** 下产出：
#   notepad.png / game_start.png / game_running.png / night.png（附 game_over.png、settings.png）
print()
print("== E. 截图 ==")
print("   跳过：offscreen 无字体，改由 _qa/qa_shots.py（windows 原生平台）产出真实截图")
for _name in ("notepad.png", "game_start.png", "game_running.png", "night.png"):
    _p = ROOT / "_qa" / _name
    _ok = _p.exists() and _p.stat().st_size > 3000
    SHOTS.append((_name, str(_p), _ok, 0, 0))
    print("   %s %s (%d bytes)" % ("[OK]" if _ok else "[!!]", _p,
                                   _p.stat().st_size if _p.exists() else 0))


# ===========================================================================
# 汇总
# ===========================================================================
print()
print("=" * 74)
total = len(RESULTS)
passed = sum(1 for _n, ok, _d in RESULTS if ok)
failed = [(n, d) for n, ok, d in RESULTS if not ok]
print("汇总：%d/%d 通过" % (passed, total))
if failed:
    print("失败项：")
    for n, d in failed:
        print("  - %s  |  %s" % (n, d))
print("截图：")
for name, path, ok, w, h in SHOTS:
    print("  %s %s (%dx%d) %s" % ("[OK]" if ok else "[FAIL]", path, w, h, "" if ok else "导出失败"))
print("=" * 74)

try:
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
except Exception:  # noqa: BLE001
    pass

sys.exit(0 if not failed else 1)
