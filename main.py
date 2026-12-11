#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""正事本 —— 伪装成 Windows 记事本的纯字符恐龙跳一跳。

程序结构（分区）：
    0. 常量、路径与配置读写
    1. 图标生成（Pillow）
    2. 字符资源：字符集、精灵、字符画工具
    3. 游戏核心 GameWidget
    4. 记事本编辑区 NotepadEdit（隐形触发器）
    5. 主窗口 MainWindow（真记事本外壳）
    6. 自测 run_selftest（--selftest）
    7. 入口 main

设计原则：全部为原生 PySide6 窗口与 QPainter 绘制，无任何网页/网络依赖。
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import tempfile
import time
import traceback
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSpinBox,
    QStackedLayout,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


# =============================================================================
# 0. 常量、路径与配置读写
# =============================================================================

APP_TITLE = "无标题 - 记事本"      # 原生标题栏文字，逐字对齐 Win11 记事本
APP_NAME = "记事本"                # 所有界面展示都用它
BUILD_NAME = "正事本"              # 仅用于构建产物名（spec/exe 文件名），禁止进入任何界面字符串
APP_VERSION = "1.0.0"

# ---- Win11 记事本配色 -------------------------------------------------------
C_BG = "#ffffff"
C_CHROME = "#f3f3f3"               # 标签栏 / 工具栏背景
C_CHROME_LINE = "#e5e5e5"          # 分隔线
C_HOVER = "#e8e8e8"                # 悬停背景
C_STATUS_BG = "#f0f0f0"
C_STATUS_LINE = "#d8d8d8"
C_STATUS_TEXT = "#444444"
C_INK = "#1b1b1b"

# 触发词 → 进哪款游戏。这些词混在正文里看不出来，界面上没有任何提示。
TRIGGER_KINDS = {
    "开始": "jump",
    "开始游戏": "jump",
    "打字": "type",
    "打字游戏": "type",
}
TRIGGER_WORDS: Tuple[str, ...] = tuple(TRIGGER_KINDS)

DEFAULT_TEXT = """周报草稿

1. 项目进度同步 —— 整体完成约 60%
2. 下周计划：需求评审（周二）、联调（周四）
3. 待办：补充接口文档 / 回归测试用例 / 整理会议纪要

备注：纪要整理好后同步到群里，记得抄送。"""

# ---- 游戏参数 --------------------------------------------------------------
GAME_PIXEL_SIZE = 18          # 游戏字符字号（格子 10 × 22 像素）
TICK_MS = 16                  # 主循环节拍
FIXED_DT = 1.0 / 60.0         # 固定步长（逻辑帧）
MAX_CATCHUP = 5               # 单次 tick 最多补算的帧数（防卡顿雪崩）

GRAVITY = 0.9                 # 重力（物理单位 / 帧²）
JUMP_VELOCITY = 15.5          # 起跳初速（物理单位 / 帧）
# 峰值 11.7 格、滞空 34 帧。原来的 13.0（峰值 8.26 格）导致轻点跳不过 7 行以上的
# 仙人掌：中等档只有 3 帧可过窗口、最高档直接无解，必须按住才过——玩家无从得知。
# 现在轻点对三档仙人掌分别有 31 / 11 / 11 帧的可过窗口，按住依然跳得更高（峰值 15.6 格）。
HOLD_GRAVITY_FACTOR = 0.75    # 按住跳跃键时重力系数（跳更高）
PHYS_SCALE = 0.088            # 1 物理单位 = PHYS_SCALE 个显示格

# 格子变小（18px 字号）以后，速度相应提高，保证"一屏横穿时间"与 22px 时代一致
BASE_SPEED = 0.50             # 初始横向速度（格 / 帧）
MAX_SPEED = 1.35              # 最大横向速度
SPEED_PER_POINT = 0.00045     # 分数带来的加速

SCORE_PER_FRAME = 0.1         # 每帧得分
DINO_COL = 5                  # 恐龙所在列
GROUND_ROWS = 2               # 地面占用的行数

NIGHT_START = 700             # 夜间模式起始分
NIGHT_LENGTH = 300            # 夜间持续分数
NIGHT_CYCLE = NIGHT_START + NIGHT_LENGTH   # 一个完整昼夜周期

PTERO_SCORE_GATE = 300        # 分数超过该值后出现翼龙

STATE_READY = "ready"
STATE_RUNNING = "running"
STATE_OVER = "over"

PAGE_NOTEPAD = 0      # QStackedLayout 第 0 页：记事本外壳
PAGE_GAME = 1         # QStackedLayout 第 1 页：恐龙跳一跳（铺满整个客户区）
PAGE_TYPE = 2         # QStackedLayout 第 2 页：打字练习
PAGE_MENU = 3         # QStackedLayout 第 3 页：游戏菜单（选游戏）
PAGE_SNAKE = 4        # QStackedLayout 第 4 页：贪吃蛇
PAGE_MINE = 5         # QStackedLayout 第 5 页：扫雷
PAGE_TETRIS = 6       # QStackedLayout 第 6 页：俄罗斯方块
GAME_PAGES = (PAGE_GAME, PAGE_TYPE, PAGE_SNAKE, PAGE_MINE, PAGE_TETRIS)   # 真正在玩的页
IN_GAME_PAGES = GAME_PAGES + (PAGE_MENU,)                                # 含菜单层

# ---- 游戏注册表 ------------------------------------------------------------
# 以后加新游戏：这里补一行（kind 对应一个 PAGE_*），菜单会自动多一项。
GAME_REGISTRY: Tuple[Dict[str, str], ...] = (
    {"kind": "jump", "name": "恐 龙 跳 一 跳", "hint": "空格 / 上 起跳，下 蹲下躲翼龙"},
    {"kind": "type", "name": "打 字 练 习", "hint": "敲首字母锁定，把整个词打完就消除"},
    {"kind": "snake", "name": "贪 吃 蛇", "hint": "方向键转向，吃 * 变长，撞墙撞自己结束"},
    {"kind": "mine", "name": "扫 雷", "hint": "方向键移动，空格翻开，F 插旗，别踩雷"},
    {"kind": "tetris", "name": "俄 罗 斯 方 块", "hint": "方向键移动旋转，空格落底，消行得分"},
)
GAME_KINDS: Tuple[str, ...] = tuple(item["kind"] for item in GAME_REGISTRY)

# ---- 难度档 ----------------------------------------------------------------
# 统一三档（扫雷例外：直接调雷数，见 MINE_* ）；每档只改"速度/密度"一个维度，
# 免得调难度时手感完全变样。开始画面里用左右键切换。
LEVEL_NAMES: Tuple[str, ...] = ("简单", "普通", "困难")
LEVEL_DEFAULT = 1

DINO_LEVELS: Tuple[Dict[str, object], ...] = (
    {"name": "简单", "speed": 0.85, "gap": 1.20},
    {"name": "普通", "speed": 1.00, "gap": 1.00},
    {"name": "困难", "speed": 1.18, "gap": 0.86},
)
TYPE_LEVELS: Tuple[Dict[str, object], ...] = (
    {"name": "简单", "speed": 0.70},
    {"name": "普通", "speed": 1.00},
    {"name": "困难", "speed": 1.35},
)
SNAKE_LEVELS: Tuple[Dict[str, object], ...] = (
    {"name": "简单", "step": 10, "accel": 0.20},
    {"name": "普通", "step": 8, "accel": 0.35},
    {"name": "困难", "step": 6, "accel": 0.50},
)
TETRIS_LEVELS: Tuple[Dict[str, object], ...] = (
    {"name": "简单", "drop": 24},
    {"name": "普通", "drop": 16},
    {"name": "困难", "drop": 11},
)
MINE_MIN, MINE_MAX = 5, 30            # 雷数可调范围（← → 每次 ±1）
MINE_DEFAULT = 15                     # 默认雷数（MINE_COUNT 见扫雷小节）

# 关于对话框文案（保留给自测扫描；Win11 记事本没有这个入口，界面上不可达）
ABOUT_HTML = (
    "<h3>%s</h3>"
    "<p>版本 %s</p>"
    "<p>纯文本编辑器。<br>"
    "支持自动换行、状态栏行列与字符数显示、撤销重做、缩放与字体设置。</p>"
) % (APP_NAME, APP_VERSION)


def app_dir() -> Path:
    """返回程序所在目录。

    打包成 onefile 后 ``sys.executable`` 才是 exe 的真实位置；开发态下使用
    本文件的目录。配置文件与图标都必须放在这里，才能在重启后保留。
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def resource_dir() -> Path:
    """返回只读资源目录（onefile 打包后为临时解包目录）。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base)
    return app_dir()


CONFIG_PATH = app_dir() / "config.json"
ICON_PATH = app_dir() / "icon.ico"

# ---- 配置文件：完全伪装成一份记事本设置 ------------------------------------
# 键名必须是记事本风格的，绝不能出现 hi / score / game / dino 之类的字眼。
# 最高分藏在 "scrollPos" 这个毫不起眼的数值键里。
CONFIG_FONT = "Consolas"
CONFIG_SIZE = 15
CONFIG_DEFAULTS: Dict[str, object] = {
    "font": CONFIG_FONT,
    "size": CONFIG_SIZE,
    "wrap": True,
    "scrollPos": 0,
}
_ALT_KEY = "scrollPos"          # 伪装键名 → 实际存最高分


def load_config(path: Optional[Path] = None) -> Dict[str, object]:
    """读取配置：只保留记事本风格的已知键，缺失或损坏时回落到默认值。"""
    target = Path(path) if path is not None else CONFIG_PATH
    data: Dict[str, object] = dict(CONFIG_DEFAULTS)
    try:
        with open(target, "r", encoding="utf-8") as fp:
            raw = json.load(fp)
    except (OSError, ValueError):
        return data
    if isinstance(raw, dict):
        for key in CONFIG_DEFAULTS:
            if key in raw:
                data[key] = raw[key]
    return data


def save_config(config: Dict[str, object], path: Optional[Path] = None) -> bool:
    """写出配置（严格只写已知键，保证文件看起来就是一份设置）。"""
    target = Path(path) if path is not None else CONFIG_PATH
    clean = {key: config.get(key, CONFIG_DEFAULTS[key]) for key in CONFIG_DEFAULTS}
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as fp:
            json.dump(clean, fp, ensure_ascii=False, indent=2)
        return True
    except OSError:
        return False


def read_high_score(path: Optional[Path] = None) -> int:
    """从伪装键里取出最高分。"""
    try:
        return max(0, int(load_config(path).get(_ALT_KEY, 0)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0


def write_high_score(value: int, path: Optional[Path] = None) -> bool:
    """把最高分写回伪装键，其余设置保持不变。"""
    config = load_config(path)
    config[_ALT_KEY] = max(0, int(value))
    return save_config(config, path)


def ensure_config(path: Optional[Path] = None) -> bool:
    """首次运行时生成一份"记事本设置"（不覆盖已有文件）。"""
    target = Path(path) if path is not None else CONFIG_PATH
    if target.exists():
        return True
    return save_config(dict(CONFIG_DEFAULTS), target)


# =============================================================================
# 1. 图标生成（Pillow）
# =============================================================================

def _draw_notepad(size: int):
    """按 Win11 记事本图标重绘：天蓝纸身 + 深蓝螺旋环/横线 + 橙棕装订条。

    每个尺寸都在原生画布上单独绘制（不是缩放 256），小尺寸会主动减笔画：
    16×16 只画 2 条横线 + 底部橙条 + 3 个环，保证缩小后仍一眼是记事本。
    """
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    paper = (79, 195, 247, 255)     # #4FC3F7 天蓝纸身
    ink = (21, 101, 192, 255)       # #1565C0 深蓝环 / 横线
    band = (193, 68, 14, 255)       # #C1440E 橙棕装订条

    edge = max(1, round(size * 0.04))            # 四周 1px 级透明边
    band_h = max(2, round(size * 0.10))          # 装订条约占 10%
    radius = max(1, round(size * 0.10))

    left, right = edge, size - edge - 1
    body_top = edge + max(1, round(size * 0.06))
    body_bottom = size - edge - band_h // 2

    # 纸身
    draw.rounded_rectangle([left, body_top, right, body_bottom], radius=radius, fill=paper)

    # 顶部螺旋环（16px 画 3 个，其余 4 个）
    ring_count = 3 if size <= 20 else 4
    ring_r = max(1.2, size * 0.075)
    ring_thick = max(1, round(size * 0.035))
    span = (right - left) - 2 * round(size * 0.16)
    for index in range(ring_count):
        cx = left + round(size * 0.16) + (span * (index + 0.5) / ring_count)
        cy = body_top + ring_r * 0.15
        box = [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r]
        if size < 32:
            draw.ellipse(box, fill=ink)
        else:
            draw.ellipse(box, outline=ink, width=ring_thick)

    # 中部横线（16px 画 2 条，其余 3 条）
    line_count = 2 if size <= 20 else 3
    line_h = max(1, round(size * 0.08))
    gap = max(2, round(size * 0.10))
    lx0 = left + max(1, round(size * 0.16))
    lx1 = right - max(1, round(size * 0.14))
    total_h = line_count * line_h + (line_count - 1) * gap
    y = body_top + (body_bottom - body_top - total_h) // 2 + round(size * 0.04)
    for _ in range(line_count):
        draw.rounded_rectangle([lx0, y, lx1, y + line_h - 1], radius=max(1, line_h // 2), fill=ink)
        y += line_h + gap

    # 底部橙棕装订条（略微超出纸身左右）
    overhang = max(1, round(size * 0.03))
    draw.rounded_rectangle(
        [left - overhang, body_bottom - band_h // 2, right + overhang, body_bottom - band_h // 2 + band_h],
        radius=max(1, round(size * 0.03)),
        fill=band,
    )
    return img


def ensure_icon(path: Path = ICON_PATH, overwrite: bool = False) -> bool:
    """若图标不存在则用 Pillow 生成 Win11 记事本风格图标（六个尺寸各自原生绘制）。"""
    if path.exists() and not overwrite:
        return True
    try:
        from PIL import Image  # noqa: F401  （确认 Pillow 可用）
    except Exception:
        return False

    try:
        sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        images = [_draw_notepad(w) for w, _ in sizes]
        path.parent.mkdir(parents=True, exist_ok=True)
        images[-1].save(
            str(path),
            format="ICO",
            sizes=sizes,
            append_images=images[:-1],
        )
        return True
    except Exception:  # noqa: BLE001 生成失败不应影响程序启动
        return False


def load_app_icon() -> QIcon:
    """加载窗口图标：优先程序目录，其次打包时的解包目录。"""
    for base in (app_dir(), resource_dir()):
        candidate = base / "icon.ico"
        if candidate.exists():
            return QIcon(str(candidate))
    return QIcon()


def configure_application(app: QApplication) -> None:
    """统一设置应用级元信息。

    display name 必须干净（不能是 python.exe 派生的名字）；而窗口标题本身已
    以「记事本」结尾，所以 Qt 不会再追加任何后缀。
    """
    app.setApplicationDisplayName(APP_NAME)
    app.setWindowIcon(load_app_icon())


def ensure_qapp() -> QApplication:
    """自测用：拿到（必要时创建）已配置好的 QApplication。"""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        configure_application(app)
    return app


# =============================================================================
# 2. 字符资源
# =============================================================================

# 全局字符集（≥ 30 种），全部为普通 ASCII 字符，不含 █ ▓ ░ 之类方块字符
CHARSET: List[str] = list("#@%&8B0OoQ.,:;'\"|/\\_-=+*~^<>()[]{}!?")

# 地面纹理：白天用地平线碎土（_ . '），夜里换成星点和碎石（* . '），
# 两者密度一致 —— 大约每 2~3 格一个字符，太密会糊成一条脏边。
GROUND_PATTERN_DAY = "  __    .    '   ___    .    '   _    .   '    __  "
GROUND_PATTERN_NIGHT = "  **    .    '   ***    .    '   *    .   '    **  "

# 说明：一个字符格是 10 × 22 像素（Consolas 18px），格子本身"竖高横窄"，
# 所以同样的行数在屏幕上会比"看起来很宽"。恐龙必须压到 6 行：
# 6 行 × 13 列 = 130 × 132 px，宽高比 0.98；若是 10 行就是 130 × 220，被拉成竖条。

# ---- 恐龙站立（13 × 6，朝右）：0~2 行头（右端到第 12 列 = 吻部，o 在第 8 列 = 眼）
#      3 行 = 身体整条（最左 4 格为尾巴）+ 4~5 行两条腿
DINO_STAND: List[str] = [
    "      #####  ",
    "     #@@o@@@#",
    "     #@%8@@# ",
    "#@@%%@@@@@@# ",
    "  #@@#  #@@# ",
    "  ##     ##  ",
]

# ---- 恐龙奔跑两帧（第 4~5 行两腿前后交替） ----------------------------------
DINO_RUN_A: List[str] = [
    "      #####  ",
    "     #@@o@@@#",
    "     #@%8@@# ",
    "#@@%%@@@@@@# ",
    "  #@@#   #@# ",
    "  ##      ## ",
]

DINO_RUN_B: List[str] = [
    "      #####  ",
    "     #@@o@@@#",
    "     #@%8@@# ",
    "#@@%%@@@@@@# ",
    "   #@#  #@@# ",
    "   ##   ##   ",
]

# ---- 恐龙蹲下（15 × 4）：又矮又长，头在右、尾巴在左 --------------------------
DINO_DUCK: List[str] = [
    "    #########  ",
    "   #@@o@@@@@@# ",
    "#@@%%8@@@@@@@@#",
    "  #@@#   #@@#  ",
]

# ---- 仙人掌三档：主干（#）+ 手臂（| 竖、_ 横）+ 花果（8） --------------------
# 手臂故意左右不等高（左高右低），这样才像"主干 + 两只手"，
# 而不是左右对称的网格 —— 对称的 #|#|# 排布放大后会像梯子/栅栏。
CACTUS_SMALL: List[str] = [
    "..8..",
    "|.#..",
    "|_#..",
    "..#.|",
    "..#_|",
    "..#..",
]

CACTUS_MED: List[str] = [
    "...8...",
    "|..#...",
    "|__#...",
    "...#.|.",
    "...#_|.",
    "...#...",
    "...#...",
]

# 一宽一窄拼成一组：右边一株高而不分枝（窄），左边一株矮但带左臂（宽）。
# 7 列 × 7 行，字符种类 . 8 # | _ 共 5 种。
# 原来是 8×8，横穿恐龙的时间太长，配合旧跳跃参数轻点必死（实测可过窗口为 0 帧）；
# 降到 8×7 之后配合新的 JUMP_VELOCITY，轻点有 11 帧窗口，不用按住也能过。
CACTUS_GROUP: List[str] = [
    "......8",
    "......#",
    "..8...#",
    "..#...#",
    "|.#...#",
    "|_#...#",
    "..#...#",
]

# ---- 翼龙两帧（10 × 5，尖喙朝左，翅膀上下扇动） -----------------------------
PTERO_UP: List[str] = [
    "   _____  ",
    "  /     \\ ",
    "<   o     ",
    "  \\__  __ ",
    "     \\/   ",
]

PTERO_DOWN: List[str] = [
    "      /\\  ",
    "  ___/  \\_",
    "<   o     ",
    "  \\_____  ",
    "  \\___/   ",
]

# ---- 云（10 × 3，圆润蓬松，不用横竖线画框） ---------------------------------
CLOUD: List[str] = [
    "  .oOOo.  ",
    " oO0000Oo ",
    "  'oOOo'  ",
]

SPRITES: Dict[str, List[str]] = {
    "dino_stand": DINO_STAND,
    "dino_run_a": DINO_RUN_A,
    "dino_run_b": DINO_RUN_B,
    "dino_duck": DINO_DUCK,
    "cactus_small": CACTUS_SMALL,
    "cactus_med": CACTUS_MED,
    "cactus_group": CACTUS_GROUP,
    "ptero_up": PTERO_UP,
    "ptero_down": PTERO_DOWN,
    "cloud": CLOUD,
}

# 字符画缓存：文本 → 行列表，避免每帧重算
_ART_CACHE: Dict[Tuple[str, int, int], List[str]] = {}
_ART_RAMP = " .:o08B&%@#"   # 由浅到深


def _art_font(text: str, width: int, height: int) -> QFont:
    """挑选一个刚好放得进 width × height 像素框的最大字号。"""
    families = ["SimSun", "宋体", "Microsoft YaHei", "Consolas"]
    for px in range(height, 3, -1):
        font = QFont()
        font.setFamilies(families)
        font.setPixelSize(px)
        fm = QFontMetrics(font)
        if fm.horizontalAdvance(text) <= width and fm.height() <= height + 1:
            return font
    font = QFont()
    font.setFamilies(families)
    font.setPixelSize(4)
    return font


def make_text_art(text: str, width: int, height: int) -> List[str]:
    """把任意文本（含中文）栅格化成 width × height 的字符画。

    实现方式：先用 QPainter 把文字画到一张很小的灰度 QImage 上，再按亮度阈值
    替换成字符。这样任何文字都能转成"字符画"，且结果完全由字符组成。
    """
    key = (text, int(width), int(height))
    cached = _ART_CACHE.get(key)
    if cached is not None:
        return cached

    width = max(6, int(width))
    height = max(5, int(height))
    img = QImage(width, height, QImage.Format_Grayscale8)
    img.fill(255)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.TextAntialiasing, True)
    painter.setFont(_art_font(text, width, height))
    painter.setPen(QColor(0, 0, 0))
    painter.drawText(QRect(0, 0, width, height), Qt.AlignCenter, text)
    painter.end()

    ramp = _ART_RAMP
    last = len(ramp) - 1
    art: List[str] = []
    for y in range(height):
        chars: List[str] = []
        for x in range(width):
            value = img.pixelColor(x, y).value()
            index = int((255 - value) / 255.0 * last + 0.5)
            chars.append(ramp[max(0, min(last, index))])
        art.append("".join(chars))
    _ART_CACHE[key] = art
    return art


# 手工点阵字体（5 行），用于大标题；手绘比"栅格化再阈值"清晰得多
GLYPH5: Dict[str, List[str]] = {
    " ": ["     ", "     ", "     ", "     ", "     "],
    "!": ["  #  ", "  #  ", "  #  ", "     ", "  #  "],
    "-": ["     ", "     ", "#####", "     ", "     "],
    ".": ["     ", "     ", "     ", "     ", "  #  "],
    "/": ["    #", "   # ", "  #  ", " #   ", "#    "],
    "0": [" ### ", "#  ##", "# # #", "##  #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "   # ", "  #  ", "#####"],
    "3": ["#####", "   # ", "  ## ", "#   #", " ### "],
    "4": ["#   #", "#   #", "#####", "    #", "    #"],
    "5": ["#####", "#    ", "#### ", "    #", "#### "],
    "6": [" ### ", "#    ", "#### ", "#   #", " ### "],
    "7": ["#####", "   # ", "  #  ", "  #  ", "  #  "],
    "8": [" ### ", "#   #", " ### ", "#   #", " ### "],
    "9": [" ### ", "#   #", " ####", "    #", " ### "],
    "A": [" ### ", "#   #", "#####", "#   #", "#   #"],
    "B": ["#### ", "#   #", "#### ", "#   #", "#### "],
    "C": [" ####", "#    ", "#    ", "#    ", " ####"],
    "D": ["#### ", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#### ", "#    ", "#####"],
    "F": ["#####", "#    ", "#### ", "#    ", "#    "],
    "G": [" ####", "#    ", "#  ##", "#   #", " ####"],
    "H": ["#   #", "#   #", "#####", "#   #", "#   #"],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "#####"],
    "J": ["  ###", "   # ", "   # ", "#  # ", " ##  "],
    "K": ["#   #", "#  # ", "###  ", "#  # ", "#   #"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#####"],
    "M": ["#   #", "## ##", "# # #", "#   #", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#### ", "#    ", "#    "],
    "Q": [" ### ", "#   #", "# # #", "#  # ", " ## #"],
    "R": ["#### ", "#   #", "#### ", "#  # ", "#   #"],
    "S": [" ####", "#    ", " ### ", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  "],
    "U": ["#   #", "#   #", "#   #", "#   #", " ### "],
    "V": ["#   #", "#   #", "#   #", " # # ", "  #  "],
    "W": ["#   #", "#   #", "# # #", "## ##", "#   #"],
    "X": ["#   #", " # # ", "  #  ", " # # ", "#   #"],
    "Y": ["#   #", " # # ", "  #  ", "  #  ", "  #  "],
    "Z": ["#####", "   # ", "  #  ", " #   ", "#####"],
}


def bitmap_text_width(text: str, gap: int = 1) -> int:
    """计算点阵文本的字符宽（未知字符按空格处理）。"""
    if not text:
        return 0
    return len(text) * 5 + max(0, len(text) - 1) * gap


def make_bitmap_text(text: str, gap: int = 1) -> List[str]:
    """用 5×5 手工点阵渲染一行大字（无法识别的字符退化为空格）。"""
    text = text.upper()
    blank = GLYPH5[" "]
    lines = ["", "", "", "", ""]
    for index, ch in enumerate(text):
        glyph = GLYPH5.get(ch, blank)
        for row in range(5):
            lines[row] += glyph[row]
            if index != len(text) - 1:
                lines[row] += " " * gap
    return lines


def aabb_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    """轴对齐包围盒相交判定，矩形格式为 (x0, y0, x1, y1)。"""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def trigger_kind(line: str) -> Optional[str]:
    """触发词 → 游戏类型；不是触发词返回 None。忽略首尾空白。"""
    return TRIGGER_KINDS.get(line.strip())


def is_trigger_text(line: str) -> bool:
    """判断一行文本是否为隐形触发词（忽略首尾空白）。"""
    return trigger_kind(line) is not None


def _repeat_slice(pattern: str, offset: int, length: int) -> str:
    """从无限循环的 pattern 中取 offset 起、长度为 length 的一段。"""
    if not pattern or length <= 0:
        return " " * max(0, length)
    need = offset + length
    reps = need // len(pattern) + 1
    return (pattern * reps)[offset:need]


# =============================================================================
# 3. 游戏核心
# =============================================================================

class GameWidget(QWidget):
    """纯字符渲染的恐龙跳一跳。

    整个画面被切成 cols × rows 的字符网格，每帧把精灵按网格坐标"刻"进
    二维字符数组，最后逐行一次 drawText 画出来（每帧只有 rows 次绘制）。
    """

    closed = Signal()            # 请求返回记事本（ESC）
    abort_requested = Signal()   # 窗口失活 → 立刻伪装回记事本
    switch_requested = Signal()  # TAB → 换到另一款游戏
    menu_requested = Signal()    # 0 → 退回游戏菜单层

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._font = QFont("Consolas")
        self._font.setPixelSize(GAME_PIXEL_SIZE)
        self._font.setStyleHint(QFont.Monospace)
        self._fm = QFontMetrics(self._font)
        self.cell_w: int = max(1, self._fm.horizontalAdvance("M"))
        self.cell_h: int = max(1, self._fm.height())
        self._ascent: int = self._fm.ascent()
        self.cols: int = 1
        self.rows: int = 1

        self.state: str = STATE_READY
        self.score: float = 0.0
        self.hi: int = 0
        self.speed: float = BASE_SPEED
        self.frame: int = 0
        self.dino_y: float = 0.0          # 离地高度（格）
        self.vy: float = 0.0              # 竖直速度（格 / 帧）
        self.ducking: bool = False
        self.ground_off: float = 0.0
        self.obstacles: List[Dict[str, object]] = []
        self.clouds: List[Dict[str, float]] = []
        self.spawn_wait: int = 60
        self._jump_held: bool = False
        self.level: int = LEVEL_DEFAULT     # 难度档（跨局保留）

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._last_tick: float = 0.0
        self._acc: float = 0.0
        self._grace_until: float = 0.0     # 刚进来的 0.12 秒内忽略焦点抖动

        self.reset_session()

    # ---- 会话生命周期 ------------------------------------------------------
    @property
    def level_conf(self) -> Dict[str, object]:
        return DINO_LEVELS[max(0, min(len(DINO_LEVELS) - 1, self.level))]

    @property
    def speed_factor(self) -> float:
        return float(self.level_conf["speed"])

    def reset_session(self) -> None:
        """重置一局的状态（保留最高分与难度档）。"""
        self.hi = read_high_score()
        self.score = 0.0
        self.speed = BASE_SPEED * self.speed_factor
        self.frame = 0
        self.dino_y = 0.0
        self.vy = 0.0
        self.ducking = False
        self.ground_off = 0.0
        self.obstacles = []
        self.clouds = [
            {"x": float(random.randint(4, 20)), "y": 3, "v": 0.18},
            {"x": float(random.randint(24, 40)), "y": 8, "v": 0.13},
        ]
        self.spawn_wait = 70
        self._jump_held = False
        self.state = STATE_READY

    def start_session(self) -> None:
        """进入游戏（显示时调用）。"""
        self.reset_session()
        self._grace_until = time.perf_counter() + 0.12
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)
        self._last_tick = 0.0
        self._acc = 0.0
        self._timer.start()
        self.update()

    def stop_session(self) -> None:
        """退出游戏：立刻停表（不刷新、不弹任何画面）。

        注意：clearFocus() 会同步触发 focusOutEvent，被当成"窗口失焦"而立刻
        撤回记事本 —— 那是退出动作本身造成的假失焦。先把宽限期往后推，
        把这次焦点变化吃掉，否则按 0 回菜单会直接跳回记事本。
        """
        self._grace_until = time.perf_counter() + 0.2
        self._timer.stop()
        self._last_tick = 0.0
        self._acc = 0.0
        self.clearFocus()

    def _start_loop(self) -> None:
        self._last_tick = 0.0
        self._acc = 0.0
        if not self._timer.isActive():
            self._timer.start()

    # ---- 网格 --------------------------------------------------------------
    def sync_grid(self) -> None:
        """根据当前窗口尺寸重算行列数。"""
        self.cols = max(8, self.width() // self.cell_w)
        self.rows = max(8, self.height() // self.cell_h)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        super().resizeEvent(event)
        self.sync_grid()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)

    # ---- 主循环 ------------------------------------------------------------
    def _on_tick(self) -> None:
        now = time.perf_counter()
        if self._last_tick <= 0.0:
            self._last_tick = now
        self._acc += now - self._last_tick
        self._last_tick = now

        steps = 0
        while self._acc >= FIXED_DT and steps < MAX_CATCHUP:
            self._step()
            self._acc -= FIXED_DT
            steps += 1
        if self._acc > FIXED_DT * MAX_CATCHUP:
            self._acc = 0.0
        if steps:
            self.update()

    def _step(self) -> None:
        """推进一个逻辑帧。"""
        self.frame += 1
        if self.state != STATE_RUNNING:
            return

        # ---- 分数与速度 ----
        self.score += SCORE_PER_FRAME
        factor = self.speed_factor
        self.speed = min(MAX_SPEED * factor, BASE_SPEED * factor + self.score * SPEED_PER_POINT * factor)
        self.ground_off += self.speed

        # ---- 恐龙物理 ----
        if self.dino_y > 0.0 or self.vy < 0.0:
            gravity = GRAVITY
            if self._jump_held and self.vy < 0.0:
                gravity *= HOLD_GRAVITY_FACTOR
            self.vy += gravity * PHYS_SCALE
            self.dino_y -= self.vy
            if self.dino_y <= 0.0:
                self.dino_y = 0.0
                self.vy = 0.0

        # ---- 云 ----
        for cloud in self.clouds:
            cloud["x"] = float(cloud["x"]) - float(cloud["v"]) - self.speed * 0.05
            if cloud["x"] < -10.0:
                cloud["x"] = float(self.cols + random.randint(2, 16))
                cloud["y"] = float(random.randint(1, max(2, self.rows // 3)))

        # ---- 障碍物 ----
        for obs in self.obstacles:
            obs["x"] = float(obs["x"]) - self.speed
        self.obstacles = [o for o in self.obstacles if float(o["x"]) + int(o["w"]) > -3]

        self.spawn_wait -= 1
        if self.spawn_wait <= 0:
            self._spawn_obstacle()

        # ---- 碰撞 ----
        dino_box = self._dino_box()
        for obs in self.obstacles:
            if aabb_overlap(dino_box, self._obstacle_box(obs)):
                self._game_over()
                return

    def _spawn_obstacle(self) -> None:
        """生成一个障碍物并安排下一次生成间隔。"""
        use_ptero = self.score > PTERO_SCORE_GATE and random.random() < 0.35
        if use_ptero:
            kind = "ptero"
            alt = random.choice((0, 4))       # 0 贴地要跳，4 中空要蹲
            width = len(PTERO_UP[0])
            height = len(PTERO_UP)
        else:
            kind = random.choice(("cactus_small", "cactus_med", "cactus_group"))
            alt = 0
            sprite = SPRITES[kind]
            width = len(sprite[0])
            height = len(sprite)

        self.obstacles.append(
            {
                "kind": kind,
                "x": float(self.cols + 2),
                "alt": alt,
                "w": width,
                "h": height,
            }
        )

        base_wait = int(random.randint(55, 95) * float(self.level_conf["gap"]))
        # 速度越快，间隔略微变短（但只缩 1/4，主要难度来自横向速度本身）
        scaled = int(base_wait * (0.75 + 0.25 * BASE_SPEED / max(0.01, self.speed)))
        # 保证最小安全距离（不出现无法通过的组合）
        min_gap = int((width + 16) / max(0.05, self.speed))
        # 一次跳跃滞空约 34 帧（2 * JUMP_VELOCITY / GRAVITY）。间隔下限必须明显大于它，
        # 否则会出现"还没落地下一个障碍就来了"。原来的硬下限是 18 帧，比滞空还短，
        # 那就是玩家说的"来不及跳下一次"。现在下限 52 帧，落地后至少还有 ~18 帧反应时间。
        self.spawn_wait = max(52, scaled, min_gap)

    def _game_over(self) -> None:
        """结束一局：必要时写最高分（写进 config.json 的伪装键）。"""
        self.state = STATE_OVER
        self.ducking = False
        self._jump_held = False
        if int(self.score) > self.hi:
            self.hi = int(self.score)
            write_high_score(self.hi)
        self.update()

    # ---- 几何 --------------------------------------------------------------
    @property
    def ground_top(self) -> int:
        return self.rows - GROUND_ROWS

    @property
    def base_row(self) -> int:
        """恐龙/仙人掌站立时的"脚底"行号。"""
        return self.rows - GROUND_ROWS - 1

    def is_night(self) -> bool:
        pos = int(self.score) % NIGHT_CYCLE
        return NIGHT_START <= pos < NIGHT_CYCLE

    def _dino_sprite(self) -> List[str]:
        if self.ducking and self.dino_y <= 0.5:
            return DINO_DUCK
        if self.state == STATE_RUNNING and self.dino_y <= 0.5:
            return DINO_RUN_A if (self.frame // 6) % 2 == 0 else DINO_RUN_B
        return DINO_STAND

    def _dino_box(self) -> Tuple[float, float, float, float]:
        """恐龙判定盒：只取躯干中间 4 列，翅膀/尾巴/吻尖不算碰撞。

        13 列宽的字符画里躯干大约在第 8~11 列，判定盒比图形小一圈，玩家看着
        "擦身而过"也算活下来，手感不会冤枉人；同时保证每种障碍都有可跳窗口。
        """
        sprite = self._dino_sprite()
        h = len(sprite)
        x0 = DINO_COL + 4
        x1 = DINO_COL + 7
        bottom = self.base_row - self.dino_y
        y0 = bottom - (h - 1) + 1
        y1 = bottom - 1
        return (x0, y0, x1, y1)

    def _obstacle_box(self, obs: Dict[str, object]) -> Tuple[float, float, float, float]:
        w = int(obs["w"])
        h = int(obs["h"])
        x = float(obs["x"])
        alt = int(obs["alt"])
        bottom = self.base_row - alt
        inset_x = 1
        inset_y = 1
        y1 = bottom - inset_y
        # 注意：真实生成的障碍 kind 是 "ptero"，测试/回放里可能是 "ptero_up"、"ptero_down"，
        # 所以按前缀判断，别用 == "ptero"。
        if str(obs.get("kind")).startswith("ptero"):
            # 恐龙压到 6 行、蹲下只有 4 行之后，站立盒顶是 B-4、蹲下盒顶是 B-2，
            # 中层翼龙（alt=4，盒底 B-4）正好和站立盒顶"贴边"，
            # aabb 用严格不等号会把贴边判成不碰撞 → 站着白穿过去。
            # 这里让空中翼龙的盒底往下多占 1 行：站立必撞、蹲下（盒顶 B-2）仍差 1 行安全。
            if alt > 0:
                y1 = bottom + 1
        return (x + inset_x, bottom - (h - 1) + inset_y, x + w - inset_x, y1)

    # ---- 输入 --------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self.stop_session()
            self.closed.emit()
            event.accept()
            return

        if key == Qt.Key_Tab:
            self.switch_requested.emit()
            event.accept()
            return

        if key == Qt.Key_0:
            self.stop_session()
            self.menu_requested.emit()
            event.accept()
            return

        jump_keys = (Qt.Key_Space, Qt.Key_Up, Qt.Key_W)
        duck_keys = (Qt.Key_Down, Qt.Key_S)

        # 开始/结算画面：左右键调难度
        if self.state in (STATE_READY, STATE_OVER) and key in (
            Qt.Key_Left, Qt.Key_Right, Qt.Key_A, Qt.Key_D
        ):
            delta = 1 if key in (Qt.Key_Right, Qt.Key_D) else -1
            self.level = (self.level + delta) % len(DINO_LEVELS)
            self.speed = BASE_SPEED * self.speed_factor
            self.update()
            event.accept()
            return

        if self.state == STATE_READY:
            if key in jump_keys:
                self._begin_run()
                event.accept()
                return
        elif self.state == STATE_OVER:
            if key in jump_keys:
                self.reset_session()
                self._begin_run()
                event.accept()
                return
        elif self.state == STATE_RUNNING:
            if key in jump_keys:
                self._jump_held = True
                if self.dino_y <= 0.0 and self.vy == 0.0:
                    self.vy = -JUMP_VELOCITY * PHYS_SCALE
                event.accept()
                return
            if key in duck_keys:
                self.ducking = True
                event.accept()
                return

        super().keyPressEvent(event)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key in (Qt.Key_Space, Qt.Key_Up, Qt.Key_W):
            self._jump_held = False
            event.accept()
            return
        if key in (Qt.Key_Down, Qt.Key_S):
            self.ducking = False
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _begin_run(self) -> None:
        self.state = STATE_RUNNING
        self._jump_held = False
        self._start_loop()
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        """失焦 = 立刻请求伪装回记事本（不留在游戏页，也不暂停等回来）。

        这样 Alt+Tab 缩略图、任务栏预览、Win+Tab 里看到的永远是记事本正文。
        """
        super().focusOutEvent(event)
        if time.perf_counter() < self._grace_until:
            return          # 刚进入游戏的一瞬间，忽略焦点抖动
        self.abort_requested.emit()

    def changeEvent(self, event) -> None:  # noqa: N802
        # 顶层窗口被激活切换 / 最小化时也要立刻撤（某些平台不派发 focusOut）
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            if time.perf_counter() >= self._grace_until and not self.window().isActiveWindow():
                self.abort_requested.emit()
        super().changeEvent(event)

    # ---- 绘制 --------------------------------------------------------------
    def _blit(self, grid: List[List[str]], sprite: Sequence[str], x: int, y: int) -> None:
        """把精灵刻进字符网格（空格视为透明）。"""
        for r, line in enumerate(sprite):
            row_index = y + r
            if row_index < 0 or row_index >= self.rows:
                continue
            grid_row = grid[row_index]
            for c, ch in enumerate(line):
                if ch == " ":
                    continue
                col_index = x + c
                if 0 <= col_index < self.cols:
                    grid_row[col_index] = ch

    def _blit_lines(self, grid: List[List[str]], lines: Sequence[str], x: int, y: int) -> None:
        self._blit(grid, lines, x, y)

    def _blit_text(self, grid: List[List[str]], text: str, x: int, y: int) -> None:
        """把一行文本刻进网格（空格也照写，用于覆盖式 UI 文本）。"""
        if y < 0 or y >= self.rows:
            return
        grid_row = grid[y]
        for i, ch in enumerate(text):
            col_index = x + i
            if 0 <= col_index < self.cols:
                grid_row[col_index] = ch

    def _draw_ground(self, grid: List[List[str]], night: bool) -> None:
        pattern = GROUND_PATTERN_NIGHT if night else GROUND_PATTERN_DAY
        offset = int(self.ground_off)
        top = self.rows - GROUND_ROWS
        for r in range(GROUND_ROWS):
            line = _repeat_slice(pattern, offset + r * 7, self.cols)
            grid[top + r] = list(line)

    def _draw_clouds(self, grid: List[List[str]]) -> None:
        # 只在游戏中画云：开始/结束界面的标题区域要保持干净
        if self.state != STATE_RUNNING:
            return
        for cloud in self.clouds:
            self._blit(grid, CLOUD, int(cloud["x"]), int(cloud["y"]))

    def _draw_obstacles(self, grid: List[List[str]]) -> None:
        for obs in self.obstacles:
            kind = str(obs["kind"])
            alt = int(obs["alt"])
            x = int(round(float(obs["x"])))
            if kind == "ptero":
                sprite = PTERO_UP if (self.frame // 8) % 2 == 0 else PTERO_DOWN
            else:
                sprite = SPRITES[kind]
            h = len(sprite)
            bottom = self.base_row - alt
            top = bottom - (h - 1)
            self._blit(grid, sprite, x, top)

    def _draw_dino(self, grid: List[List[str]]) -> None:
        sprite = self._dino_sprite()
        h = len(sprite)
        bottom = int(round(self.base_row - self.dino_y))
        top = bottom - (h - 1)
        self._blit(grid, sprite, DINO_COL, top)

    def _draw_hud(self, grid: List[List[str]]) -> None:
        text = "HI %05d   %05d" % (self.hi, int(self.score))
        x = self.cols - len(text) - 1
        if x >= 0:
            self._blit_text(grid, text, x, 0)

    def _draw_overlay(self, grid: List[List[str]]) -> None:
        if self.state == STATE_RUNNING:
            return

        if self.state == STATE_READY:
            art_h = max(9, min(14, self.rows - 10))
            art_w = min(max(16, self.cols - 10), 46)
            art = make_text_art("跳一跳", art_w, art_h)
            ox = max(0, (self.cols - art_w) // 2)
            oy = max(2, (self.rows - art_h - 4) // 3)
            self._blit_lines(grid, art, ox, oy)
            caption = "按 空格 开始"
            self._blit_text(grid, caption, max(0, (self.cols - len(caption)) // 2), oy + art_h + 2)
            level_line = "难度 %s    ← → 调整" % self.level_conf["name"]
            if oy + art_h + 3 < self.rows:
                self._blit_text(grid, level_line,
                                max(0, (self.cols - len(level_line)) // 2), oy + art_h + 3)
            hint = "0 换游戏    ESC 退出"
            if oy + art_h + 5 < self.rows:
                self._blit_text(grid, hint, max(0, (self.cols - len(hint)) // 2), oy + art_h + 5)
            return

        if self.state == STATE_OVER:
            title = "GAME OVER"
            gap = 1 if self.cols >= bitmap_text_width(title, 1) + 2 else 0
            art = make_bitmap_text(title, gap)
            ox = max(0, (self.cols - bitmap_text_width(title, gap)) // 2)
            oy = max(1, self.rows // 4)
            self._blit_lines(grid, art, ox, oy)
            line1 = "本次分数 %d   最高分 %d" % (int(self.score), self.hi)
            self._blit_text(grid, line1, max(0, (self.cols - len(line1)) // 2), oy + 7)
            line2 = "空格 重开 / 0 换游戏 / ESC 返回记事本"
            self._blit_text(grid, line2, max(0, (self.cols - len(line2)) // 2), oy + 9)
            line3 = "难度 %s    ← → 调整" % self.level_conf["name"]
            if oy + 11 < self.rows:
                self._blit_text(grid, line3, max(0, (self.cols - len(line3)) // 2), oy + 11)
            return

    def paintEvent(self, event) -> None:  # noqa: N802
        self.sync_grid()
        night = self.is_night()
        bg = QColor(17, 17, 17) if night else QColor(255, 255, 255)
        fg = QColor(242, 242, 242) if night else QColor(17, 17, 17)

        grid: List[List[str]] = [[" "] * self.cols for _ in range(self.rows)]
        self._draw_ground(grid, night)
        self._draw_clouds(grid)
        self._draw_obstacles(grid)
        self._draw_dino(grid)
        self._draw_hud(grid)
        self._draw_overlay(grid)

        painter = QPainter(self)
        painter.fillRect(self.rect(), bg)
        painter.setFont(self._font)
        painter.setPen(fg)
        for r in range(self.rows):
            line = "".join(grid[r])
            if not line.strip():
                continue
            painter.drawText(QPointF(0.0, float(r * self.cell_h + self._ascent)), line)
        painter.end()

    def render_to_image(self, width: int, height: int) -> QImage:
        """把当前一帧渲染到 QImage（自测使用，不依赖屏幕）。"""
        self.resize(width, height)
        self.sync_grid()
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        self.render(image)
        return image


# =============================================================================
# 3b. 第二款游戏：打字练习
# =============================================================================
# 伪装思路：整个画面就是"一份正在敲的文档"。掉下来的单词像文档里待录入的
# 文本，已经打出的前缀反白显示 —— 和记事本里选中文字的样子完全一致，
# 所以从旁边看过去，这就是个正在专心打字的人。
TYPE_WORDS: Tuple[str, ...] = (
    "api", "bug", "fix", "log", "map", "run", "tag", "job", "key", "row",
    "data", "file", "test", "task", "code", "node", "link", "user", "page", "form",
    "cache", "merge", "build", "patch", "queue", "stack", "token", "index", "batch", "debug",
    "deploy", "render", "schema", "commit", "branch", "buffer", "binary", "parser", "module",
    "compile", "release", "refactor", "endpoint", "database", "timeout", "session", "payload", "process", "handler",
    "checkout", "template", "pipeline", "iterator", "operator", "protocol", "registry", "validator",
)

TYPE_BASE_SPEED = 0.030       # 单词下落速度（行 / 帧）
TYPE_MAX_SPEED = 0.075
TYPE_ACCEL = 0.00030          # 每消灭一个单词加快一点
TYPE_LIVES = 3
TYPE_SPAWN_MIN = 55           # 出词间隔（帧）
TYPE_SPAWN_MAX = 95


class TypingWidget(QWidget):
    """纯字符渲染的打字游戏：单词从上方落下，敲对字母消除，漏到底部扣一条命。"""

    closed = Signal()             # ESC：回记事本
    abort_requested = Signal()    # 窗口失活：立刻撤回记事本
    switch_requested = Signal()   # TAB：切换到另一款游戏
    menu_requested = Signal()     # 0：退回游戏菜单层

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._font = QFont("Consolas")
        self._font.setPixelSize(GAME_PIXEL_SIZE)
        self._font.setStyleHint(QFont.Monospace)
        self._fm = QFontMetrics(self._font)
        self.cell_w: int = max(1, self._fm.horizontalAdvance("M"))
        self.cell_h: int = max(1, self._fm.height())
        self._ascent: int = self._fm.ascent()
        self.cols: int = 1
        self.rows: int = 1

        self.state: str = STATE_READY
        self.words: List[Dict[str, object]] = []
        self.bursts: List[Dict[str, object]] = []
        self.target: Optional[Dict[str, object]] = None
        self.lives: int = TYPE_LIVES
        self.kills: int = 0
        self.typed_ok: int = 0
        self.typed_all: int = 0
        self.flash: int = 0
        self.spawn_wait: int = 45
        self.frame: int = 0
        self.elapsed: float = 0.0
        self.speed: float = TYPE_BASE_SPEED
        self.level: int = LEVEL_DEFAULT     # 难度档（跨局保留）

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._last_tick: float = 0.0
        self._acc: float = 0.0
        self._grace_until: float = 0.0

        self.reset_session()

    # ---- 生命周期 ----------------------------------------------------------
    @property
    def level_conf(self) -> Dict[str, object]:
        return TYPE_LEVELS[max(0, min(len(TYPE_LEVELS) - 1, self.level))]

    def reset_session(self) -> None:
        self.state = STATE_READY
        self.words = []
        self.bursts = []
        self.target = None
        self.lives = TYPE_LIVES
        self.kills = 0
        self.typed_ok = 0
        self.typed_all = 0
        self.flash = 0
        self.spawn_wait = 45
        self.frame = 0
        self.elapsed = 0.0
        self.speed = TYPE_BASE_SPEED * self.level_conf["speed"]

    def start_session(self) -> None:
        self.reset_session()
        self._grace_until = time.perf_counter() + 0.12
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)
        self._last_tick = 0.0
        self._acc = 0.0
        self._timer.start()
        self.update()

    def stop_session(self) -> None:
        self._grace_until = time.perf_counter() + 0.2   # 吃掉 clearFocus 造成的假失焦
        self._timer.stop()
        self._last_tick = 0.0
        self._acc = 0.0
        self.clearFocus()

    # ---- 网格与循环 --------------------------------------------------------
    def sync_grid(self) -> None:
        self.cols = max(20, self.width() // self.cell_w)
        self.rows = max(10, self.height() // self.cell_h)

    @property
    def floor_row(self) -> int:
        return max(3, self.rows - 2)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.sync_grid()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            if not self.isActiveWindow() or self.isMinimized():
                if time.perf_counter() >= self._grace_until:
                    self.abort_requested.emit()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if time.perf_counter() >= self._grace_until:
            self.abort_requested.emit()

    def _on_tick(self) -> None:
        now = time.perf_counter()
        if self._last_tick <= 0.0:
            self._last_tick = now
        self._acc += now - self._last_tick
        self._last_tick = now
        steps = 0
        while self._acc >= FIXED_DT and steps < MAX_CATCHUP:
            self._step()
            self._acc -= FIXED_DT
            steps += 1
        if self._acc > FIXED_DT * MAX_CATCHUP:
            self._acc = 0.0
        if steps:
            self.update()

    def _step(self) -> None:
        self.frame += 1
        if self.state != STATE_RUNNING:
            return
        self.elapsed += FIXED_DT
        factor = float(self.level_conf["speed"])
        self.speed = min(TYPE_MAX_SPEED * factor,
                         (TYPE_BASE_SPEED + self.kills * TYPE_ACCEL) * factor)

        for word in self.words:
            word["y"] = float(word["y"]) + self.speed

        for word in list(self.words):
            if float(word["y"]) >= self.floor_row - 1:
                self.words.remove(word)
                if word is self.target:
                    self.target = None
                self.lives -= 1
                self.flash = 8
                self.typed_all += 1
                if self.lives <= 0:
                    self.state = STATE_OVER
                    return

        self.spawn_wait -= 1
        if self.spawn_wait <= 0:
            self._spawn_word()

        for burst in list(self.bursts):
            burst["life"] = int(burst["life"]) - 1
            if int(burst["life"]) <= 0:
                self.bursts.remove(burst)

        if self.flash > 0:
            self.flash -= 1

    def _spawn_word(self) -> None:
        text = random.choice(TYPE_WORDS)
        width = len(text)
        limit = max(1, self.cols - width - 2)
        x = random.randint(1, limit)
        self.words.append({"text": text, "x": x, "y": 0.0, "typed": 0})
        self.spawn_wait = random.randint(TYPE_SPAWN_MIN, TYPE_SPAWN_MAX)

    # ---- 输入 --------------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self.stop_session()
            self.closed.emit()
            event.accept()
            return
        if key == Qt.Key_Tab:
            self.switch_requested.emit()
            event.accept()
            return
        if key == Qt.Key_0:
            self.stop_session()
            self.menu_requested.emit()
            event.accept()
            return

        # 开始/结算画面：左右键调下滑速度（只认方向键，A/D 是打字键）
        if self.state in (STATE_READY, STATE_OVER) and key in (Qt.Key_Left, Qt.Key_Right):
            delta = 1 if key == Qt.Key_Right else -1
            self.level = (self.level + delta) % len(TYPE_LEVELS)
            self.speed = TYPE_BASE_SPEED * float(self.level_conf["speed"])
            self.update()
            event.accept()
            return

        if self.state == STATE_READY:
            if key == Qt.Key_Space:
                self.reset_session()
                self.state = STATE_RUNNING
                self._grace_until = time.perf_counter() + 0.12
                event.accept()
                return
            event.ignore()
            return

        if self.state == STATE_OVER:
            if key == Qt.Key_Space:
                self.reset_session()
                self.state = STATE_RUNNING
                event.accept()
                return
            event.ignore()
            return

        if key == Qt.Key_Backspace:
            if self.target is not None and int(self.target["typed"]) > 0:
                self.target["typed"] = int(self.target["typed"]) - 1
                if int(self.target["typed"]) == 0:
                    self.target = None
            event.accept()
            return

        text = event.text()
        if len(text) == 1 and text.isprintable() and not text.isspace():
            self._type_char(text.lower())
            event.accept()
            return
        event.ignore()

    def _type_char(self, ch: str) -> None:
        """敲一个字符：没锁定就找最靠下、以该字符开头的词；已锁定就往后对。"""
        self.typed_all += 1
        if self.target is not None and self.target in self.words:
            word = self.target
            text = str(word["text"])
            index = int(word["typed"])
            if index < len(text) and text[index] == ch:
                index += 1
                word["typed"] = index
                self.typed_ok += 1
                if index >= len(text):
                    self._destroy_word(word)
                return
            self.target = None
            word["typed"] = 0
            return

        candidates = [w for w in self.words if str(w["text"]).startswith(ch)]
        if not candidates:
            return
        word = max(candidates, key=lambda w: float(w["y"]))
        word["typed"] = 1
        self.target = word
        self.typed_ok += 1
        if int(word["typed"]) >= len(str(word["text"])):
            self._destroy_word(word)

    def _destroy_word(self, word: Dict[str, object]) -> None:
        if word in self.words:
            self.words.remove(word)
        self.target = None
        self.kills += 1
        self.bursts.append(
            {
                "x": int(word["x"]),
                "y": int(float(word["y"])),
                "life": 7,
                "chars": ("*", "+", "x", "o", "'", ".", "%"),
            }
        )

    # ---- 绘制 --------------------------------------------------------------
    def _hud_text(self) -> str:
        minutes = max(self.elapsed / 60.0, 1e-6)
        wpm = int((self.typed_ok / 5.0) / minutes) if self.typed_ok else 0
        acc = int(round(100.0 * self.typed_ok / max(1, self.typed_all)))
        lives = "#" * max(0, self.lives) + "." * max(0, TYPE_LIVES - self.lives)
        return "WPM %03d  ACC %3d%%  %s" % (wpm, acc, lives)

    def _draw_floor(self, grid: List[List[str]]) -> None:
        row = self.floor_row
        if row >= self.rows:
            return
        line = ("_.- " * (self.cols // 4 + 2))[: self.cols]
        for i, ch in enumerate(line):
            grid[row][i] = ch

    def _draw_words(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        if self.state != STATE_RUNNING:      # 结算画面要干净，不留残词
            return
        for word in self.words:
            text = str(word["text"])
            x = int(word["x"])
            y = int(round(float(word["y"])))
            typed = int(word["typed"])
            if y < 0 or y >= self.rows:
                continue
            for i, ch in enumerate(text):
                col = x + i
                if 0 <= col < self.cols:
                    grid[y][col] = ch
                    if i < typed:
                        inv[y][col] = True

    def _draw_bursts(self, grid: List[List[str]]) -> None:
        if self.state != STATE_RUNNING:
            return
        for burst in self.bursts:
            y = int(burst["y"])
            if y < 0 or y >= self.rows:
                continue
            chars = burst["chars"]
            life = int(burst["life"])
            for i in range(len(str(burst.get("text", ""))) or 4):
                col = int(burst["x"]) + i
                if 0 <= col < self.cols:
                    grid[y][col] = chars[(i + life) % len(chars)]

    @staticmethod
    def _disp_width(text: str) -> int:
        """一行文字占多少个字符格（汉字算 2 格）。"""
        return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)

    def _center_text(self, grid: List[List[str]], text: str, y: int) -> None:
        self._blit_text(grid, text, max(0, (self.cols - self._disp_width(text)) // 2), y)

    def _draw_overlay(self, grid: List[List[str]]) -> None:
        if self.state == STATE_RUNNING:
            return
        if self.state == STATE_READY:
            top = max(2, self.rows // 4)
            title = "打 字 练 习"
            self._center_text(grid, title, top)
            rule = "-" * self._disp_width(title)
            self._blit_text(grid, rule, max(0, (self.cols - len(rule)) // 2), top + 1)
            lines = (
                "",
                "按 空格 开始",
                "难度 %s    ← → 调整" % self.level_conf["name"],
                "敲单词的首字母锁定，把整个词打完就消除",
                "漏到底部扣一条命，三条命用完结束",
                "",
                "0 返回菜单     ESC 退出游戏",
            )
            for i, text in enumerate(lines):
                if text:
                    self._center_text(grid, text, top + 3 + i)
            return

        minutes = max(self.elapsed / 60.0, 1e-6)
        wpm = int((self.typed_ok / 5.0) / minutes) if self.typed_ok else 0
        acc = int(round(100.0 * self.typed_ok / max(1, self.typed_all)))
        top = max(2, self.rows // 4)
        title = "练 习 结 束"
        self._center_text(grid, title, top)
        rule = "-" * self._disp_width(title)
        self._blit_text(grid, rule, max(0, (self.cols - len(rule)) // 2), top + 1)
        lines = (
            "速度 %d WPM    正确率 %d%%" % (wpm, acc),
            "本次消灭 %d 个单词" % self.kills,
            "空格 重开 / 0 换游戏 / ESC 返回记事本",
            "难度 %s    ← → 调整" % self.level_conf["name"],
        )
        for i, text in enumerate(lines):
            self._center_text(grid, text, top + 4 + i * 2)

    def _blit_lines(self, grid: List[List[str]], lines: Sequence[str], x: int, y: int) -> None:
        for r, line in enumerate(lines):
            row = y + r
            if row < 0 or row >= self.rows:
                continue
            for c, ch in enumerate(line):
                if ch == " ":
                    continue
                col = x + c
                if 0 <= col < self.cols:
                    grid[row][col] = ch

    def _blit_text(self, grid: List[List[str]], text: str, x: int, y: int) -> None:
        if y < 0 or y >= self.rows:
            return
        for i, ch in enumerate(text):
            col = x + i
            if 0 <= col < self.cols:
                grid[y][col] = ch

    def paintEvent(self, event) -> None:  # noqa: N802
        self.sync_grid()
        invert_all = self.flash > 0
        bg = QColor(17, 17, 17) if invert_all else QColor(255, 255, 255)
        fg = QColor(242, 242, 242) if invert_all else QColor(17, 17, 17)

        grid: List[List[str]] = [[" "] * self.cols for _ in range(self.rows)]
        inv: List[List[bool]] = [[False] * self.cols for _ in range(self.rows)]
        self._draw_floor(grid)
        self._draw_words(grid, inv)
        self._draw_bursts(grid)
        if self.state == STATE_RUNNING:
            self._blit_text(grid, self._hud_text(), 1, 0)
        self._draw_overlay(grid)

        painter = QPainter(self)
        painter.fillRect(self.rect(), bg)
        painter.setFont(self._font)
        painter.setPen(fg)
        for r in range(self.rows):
            line = "".join(grid[r])
            if line.strip():
                painter.drawText(QPointF(0.0, float(r * self.cell_h + self._ascent)), line)

        # 已打出的前缀：填一块底色 + 反白文字，跟记事本里选中文字一样
        for r in range(self.rows):
            c = 0
            while c < self.cols:
                if not inv[r][c]:
                    c += 1
                    continue
                start = c
                while c < self.cols and inv[r][c]:
                    c += 1
                x = float(start * self.cell_w)
                width = float((c - start) * self.cell_w)
                painter.fillRect(QRectF(x, float(r * self.cell_h), width, float(self.cell_h)), fg)
                painter.setPen(bg)
                painter.drawText(
                    QPointF(x, float(r * self.cell_h + self._ascent)), "".join(grid[r][start:c])
                )
                painter.setPen(fg)
        painter.end()

    def render_to_image(self, width: int, height: int) -> QImage:
        self.resize(width, height)
        self.sync_grid()
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        self.render(image)
        return image


# =============================================================================
# 3c. 游戏菜单层：全字符画，鼠标点 / 上下键选中 + 回车
# =============================================================================
# 伪装依然成立：整屏还是一份"白底黑字的文本"，即使被人瞄到，也只是
# 一堆字符组成的列表，不像游戏启动器。
class MenuWidget(QWidget):
    """游戏菜单：列出 GAME_REGISTRY 里的游戏，选中后回车/点击进入。"""

    closed = Signal()              # ESC：整个退出游戏，回记事本
    abort_requested = Signal()     # 窗口失活：立刻撤回记事本
    pick_requested = Signal(str)   # 选中某款游戏（kind）

    ITEM_GAP = 3                   # 每个条目占 3 行（名称 / 说明 / 空行）

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)

        self._font = QFont("Consolas")
        self._font.setPixelSize(GAME_PIXEL_SIZE)
        self._font.setStyleHint(QFont.Monospace)
        self._fm = QFontMetrics(self._font)
        self.cell_w: int = max(1, self._fm.horizontalAdvance("M"))
        self.cell_h: int = max(1, self._fm.height())
        self._ascent: int = self._fm.ascent()
        self.cols: int = 1
        self.rows: int = 1

        self.index: int = 0
        self._blink: int = 1
        self._hit: List[QRect] = []          # 每个条目的点击热区（像素）
        self._grace_until: float = 0.0

        # 光标方块的呼吸感：只闪选中标记，不整屏刷新
        self._blink_timer = QTimer(self)
        self._blink_timer.setInterval(480)
        self._blink_timer.timeout.connect(self._on_blink)

        self.reset_session()

    # ---- 生命周期 ----------------------------------------------------------
    def reset_session(self) -> None:
        self.index = 0
        self._blink = 1

    def start_session(self, kind: str = "") -> None:
        self.reset_session()
        for i, item in enumerate(GAME_REGISTRY):
            if item["kind"] == kind:
                self.index = i
                break
        self._grace_until = time.perf_counter() + 0.12
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)
        self._blink_timer.start()
        self.update()

    def stop_session(self) -> None:
        self._grace_until = time.perf_counter() + 0.2   # 吃掉 clearFocus 造成的假失焦
        self._blink_timer.stop()
        self.clearFocus()

    def current_kind(self) -> str:
        if 0 <= self.index < len(GAME_REGISTRY):
            return GAME_REGISTRY[self.index]["kind"]
        return GAME_KINDS[0] if GAME_KINDS else ""

    # ---- 网格 --------------------------------------------------------------
    def sync_grid(self) -> None:
        self.cols = max(24, self.width() // self.cell_w)
        self.rows = max(10, self.height() // self.cell_h)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.sync_grid()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)

    def _on_blink(self) -> None:
        self._blink ^= 1
        self.update()

    # ---- 隐蔽性 ------------------------------------------------------------
    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            if not self.isActiveWindow() or self.isMinimized():
                if time.perf_counter() >= self._grace_until:
                    self.abort_requested.emit()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if time.perf_counter() >= self._grace_until:
            self.abort_requested.emit()

    # ---- 选择 --------------------------------------------------------------
    def _move(self, delta: int) -> None:
        count = len(GAME_REGISTRY)
        if count <= 0:
            return
        self.index = (self.index + delta) % count
        self._blink = 1
        self.update()

    def _pick(self, index: int) -> None:
        if 0 <= index < len(GAME_REGISTRY):
            self.index = index
            self.pick_requested.emit(GAME_REGISTRY[index]["kind"])

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self.stop_session()
            self.closed.emit()
            event.accept()
            return
        if key in (Qt.Key_Up, Qt.Key_W):
            self._move(-1)
            event.accept()
            return
        if key in (Qt.Key_Down, Qt.Key_S, Qt.Key_Tab):
            self._move(1)
            event.accept()
            return
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._pick(self.index)
            event.accept()
            return
        if Qt.Key_1 <= key <= Qt.Key_9:          # 数字键直选
            self._pick(key - Qt.Key_1)
            event.accept()
            return
        super().keyPressEvent(event)

    # ---- 鼠标 --------------------------------------------------------------
    def _index_at(self, pos) -> int:
        for i, rect in enumerate(self._hit):
            if rect.contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        hit = self._index_at(event.position().toPoint())
        if hit >= 0 and hit != self.index:
            self.index = hit
            self._blink = 1
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            hit = self._index_at(event.position().toPoint())
            if hit >= 0:
                self._pick(hit)
                event.accept()
                return
        super().mousePressEvent(event)

    # ---- 绘制 --------------------------------------------------------------
    @staticmethod
    def _disp_width(text: str) -> int:
        return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)

    def _blit_text(self, grid: List[List[str]], text: str, x: int, y: int) -> None:
        """按显示宽度写入：汉字占 2 格（第 2 格留白），与 paint_cells 的绘制方式一致。"""
        if y < 0 or y >= self.rows:
            return
        cursor = x
        for ch in text:
            if 0 <= cursor < self.cols:
                grid[y][cursor] = ch
            cursor += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1

    def _center(self, grid: List[List[str]], text: str, y: int) -> None:
        self._blit_text(grid, text, max(0, (self.cols - self._disp_width(text)) // 2), y)

    def _layout(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        """把标题、条目、帮助排进字符网格，顺便记下每个条目的点击热区。"""
        self._hit = []
        title = "选 择 游 戏"
        top = max(2, self.rows // 6)
        self._center(grid, title, top)
        rule_w = max(20, min(self.cols - 4, self._disp_width(title) + 24))
        rule = "-" * rule_w
        left = max(0, (self.cols - rule_w) // 2)
        self._blit_text(grid, rule, left, top + 1)

        # 底部帮助（先算好位置，条目在剩下的空间里垂直居中）
        help_lines = (
            "上 下 键 选择    回车 开始    数字键 直选",
            "鼠标 点击进入    0 返回菜单    ESC 退出游戏",
        )
        base = self.rows - 3
        if base - 2 > top + 3:
            self._blit_text(grid, rule, left, base - 2)
        for i, text in enumerate(help_lines):
            self._center(grid, text, base + i)

        # 条目区：在 [top+3, base-3] 之间垂直居中；窗口矮就压缩条目间距
        count = len(GAME_REGISTRY)
        avail_top = top + 3
        avail_bottom = max(avail_top, base - 3)
        step = self.ITEM_GAP
        if count * step > avail_bottom - avail_top + 1:
            step = 2
        block_h = count * step
        y = avail_top + max(0, (avail_bottom - avail_top + 1 - block_h) // 2)

        name_col = left + 3
        for i, item in enumerate(GAME_REGISTRY):
            if y + 1 > avail_bottom:         # 窗口太矮，放不下的条目就不画了
                break
            name = "%d. %s" % (i + 1, str(item["name"]))
            hint = str(item.get("hint", ""))
            selected = i == self.index
            mark_col = left + 1
            if selected and self._blink:
                self._blit_text(grid, ">", mark_col, y)
            self._blit_text(grid, name, name_col, y)
            if selected:
                start = max(0, mark_col - 1)
                end = min(self.cols, name_col + self._disp_width(name) + 3)
                for c in range(start, end):
                    inv[y][c] = True
            if hint:
                self._blit_text(grid, hint, name_col, y + 1)
            self._hit.append(
                QRect(
                    mark_col * self.cell_w,
                    y * self.cell_h,
                    max(1, self.cols - mark_col) * self.cell_w,
                    min(step, 2) * self.cell_h,
                )
            )
            y += step

    def paintEvent(self, event) -> None:  # noqa: N802
        self.sync_grid()
        bg = QColor(255, 255, 255)
        fg = QColor(17, 17, 17)

        grid: List[List[str]] = [[" "] * self.cols for _ in range(self.rows)]
        inv: List[List[bool]] = [[False] * self.cols for _ in range(self.rows)]
        self._layout(grid, inv)

        painter = QPainter(self)
        painter.fillRect(self.rect(), bg)
        painter.setFont(self._font)
        painter.setPen(fg)
        for r in range(self.rows):
            if any(ch != " " for ch in grid[r]):
                paint_cells(painter, grid[r], float(r * self.cell_h + self._ascent),
                            float(self.cell_w))

        # 选中行反白：跟记事本里选中一行文字完全一样
        for r in range(self.rows):
            c = 0
            while c < self.cols:
                if not inv[r][c]:
                    c += 1
                    continue
                start = c
                while c < self.cols and inv[r][c]:
                    c += 1
                x = float(start * self.cell_w)
                width = float((c - start) * self.cell_w)
                y = float(r * self.cell_h + self._ascent)
                painter.fillRect(QRectF(x, float(r * self.cell_h), width, float(self.cell_h)), fg)
                painter.setPen(bg)
                paint_cells(painter, grid[r], y, float(self.cell_w), start, c)
                painter.setPen(fg)
        painter.end()

    def render_to_image(self, width: int, height: int) -> QImage:
        self.resize(width, height)
        self.sync_grid()
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        self.render(image)
        return image

# =============================================================================
# 3d. 字符画游戏骨架（贪吃蛇 / 扫雷共用）
# =============================================================================

def paint_cells(painter: QPainter, row: Sequence[str], y: float, cell_w: float,
                first: int = 0, last: Optional[int] = None) -> None:
    """按字符格绘制一行。

    不能把整行拼成一个字符串一次 drawText —— 汉字字形比格子宽，会让后面
    所有字符整体右移，边框和反白块就全歪了。这里 ASCII 连段一次画，汉字
    单独按格画并跳过它后面留白的那一格。
    """
    n = len(row) if last is None else min(len(row), last)
    c = max(0, first)
    while c < n:
        ch = row[c]
        if ch == " ":
            c += 1
            continue
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            painter.drawText(QPointF(c * cell_w, y), ch)
            c += 2
            continue
        start = c
        while c < n and row[c] != " " and unicodedata.east_asian_width(row[c]) not in ("W", "F"):
            c += 1
        painter.drawText(QPointF(start * cell_w, y), "".join(row[start:c]))


class CharGame(QWidget):
    """字符网格 + 固定步长主循环 + ESC/0 通用按键的骨架。

    子类只实现 ``_step`` 和 ``_draw``；网格、字体、失焦撤回、停表、反白渲染
    都在这里，避免每个小游戏再抄一遍。
    """

    closed = Signal()             # ESC：回记事本
    abort_requested = Signal()    # 窗口失活：立刻撤回记事本
    switch_requested = Signal()   # TAB：换一款
    menu_requested = Signal()     # 0：回菜单层

    MIN_COLS = 30
    MIN_ROWS = 12
    level: int = LEVEL_DEFAULT      # 难度档：类属性兜底，子类构造时 reset_session 就能读到

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)

        self._font = QFont("Consolas")
        self._font.setPixelSize(GAME_PIXEL_SIZE)
        self._font.setStyleHint(QFont.Monospace)
        self._fm = QFontMetrics(self._font)
        self.cell_w: int = max(1, self._fm.horizontalAdvance("M"))
        self.cell_h: int = max(1, self._fm.height())
        self._ascent: int = self._fm.ascent()
        self.cols: int = 1
        self.rows: int = 1

        self.state: str = STATE_READY
        self.frame: int = 0

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._last_tick: float = 0.0
        self._acc: float = 0.0
        self._grace_until: float = 0.0

        self.reset_session()

    # ---- 生命周期 ----------------------------------------------------------
    def reset_session(self) -> None:
        self.state = STATE_READY
        self.frame = 0

    def start_session(self) -> None:
        self.reset_session()
        self._grace_until = time.perf_counter() + 0.12
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)
        self._last_tick = 0.0
        self._acc = 0.0
        self._timer.start()
        self.update()

    def stop_session(self) -> None:
        self._grace_until = time.perf_counter() + 0.2   # 吃掉 clearFocus 造成的假失焦
        self._timer.stop()
        self._last_tick = 0.0
        self._acc = 0.0
        self.clearFocus()

    # ---- 网格与循环 --------------------------------------------------------
    def sync_grid(self) -> None:
        self.cols = max(self.MIN_COLS, self.width() // self.cell_w)
        self.rows = max(self.MIN_ROWS, self.height() // self.cell_h)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.sync_grid()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.sync_grid()
        self.setFocus(Qt.OtherFocusReason)

    def _on_tick(self) -> None:
        now = time.perf_counter()
        if self._last_tick <= 0.0:
            self._last_tick = now
        self._acc += now - self._last_tick
        self._last_tick = now
        steps = 0
        while self._acc >= FIXED_DT and steps < MAX_CATCHUP:
            self._step()
            self._acc -= FIXED_DT
            steps += 1
        if self._acc > FIXED_DT * MAX_CATCHUP:
            self._acc = 0.0
        if steps:
            self.update()

    def _step(self) -> None:
        self.frame += 1

    # ---- 隐蔽性 ------------------------------------------------------------
    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            if not self.isActiveWindow() or self.isMinimized():
                if time.perf_counter() >= self._grace_until:
                    self.abort_requested.emit()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        if time.perf_counter() >= self._grace_until:
            self.abort_requested.emit()

    # ---- 输入 --------------------------------------------------------------
    def handle_key(self, event) -> bool:
        """子类处理自己的按键；返回 True 表示已消费。"""
        return False

    def keyPressEvent(self, event) -> None:  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self.stop_session()
            self.closed.emit()
            event.accept()
            return
        if key == Qt.Key_0:
            self.stop_session()
            self.menu_requested.emit()
            event.accept()
            return
        if key == Qt.Key_Tab:
            self.switch_requested.emit()
            event.accept()
            return
        if self.handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    # ---- 绘制工具 ----------------------------------------------------------
    @staticmethod
    def _disp_width(text: str) -> int:
        return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)

    def _blit_text(self, grid: List[List[str]], text: str, x: int, y: int) -> None:
        if y < 0 or y >= self.rows:
            return
        for i, ch in enumerate(text):
            col = x + i
            if 0 <= col < self.cols:
                grid[y][col] = ch

    def _put(self, grid: List[List[str]], ch: str, x: int, y: int) -> None:
        if 0 <= y < self.rows and 0 <= x < self.cols:
            grid[y][x] = ch

    def _blit_wide(self, grid: List[List[str]], text: str, x: int, y: int) -> None:
        """按显示宽度排版：汉字占 2 格，写在第 1 格、第 2 格留白。

        面板/边框要严格对齐，必须这样写；否则汉字会压掉右侧的框线。
        """
        if y < 0 or y >= self.rows:
            return
        cursor = x
        for ch in text:
            if 0 <= cursor < self.cols:
                grid[y][cursor] = ch
            cursor += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1

    def _center(self, grid: List[List[str]], text: str, y: int) -> None:
        self._blit_text(grid, text, max(0, (self.cols - self._disp_width(text)) // 2), y)

    def _center_wide(self, grid: List[List[str]], text: str, y: int) -> None:
        self._blit_wide(grid, text, max(0, (self.cols - self._disp_width(text)) // 2), y)

    def _box(self, grid: List[List[str]], x0: int, y0: int, w: int, h: int) -> None:
        """画一个 +-| 边框；越界就整块不画（小窗口时宁缺勿乱）。"""
        x1, y1 = x0 + w - 1, y0 + h - 1
        if x0 < 0 or y0 < 0 or x1 >= self.cols or y1 >= self.rows or w < 3 or h < 3:
            return
        for x in range(x0 + 1, x1):
            self._put(grid, "-", x, y0)
            self._put(grid, "-", x, y1)
        for y in range(y0 + 1, y1):
            self._put(grid, "|", x0, y)
            self._put(grid, "|", x1, y)
        for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            self._put(grid, "+", cx, cy)

    def _panel(self, grid: List[List[str]], lines: Sequence[str],
               top: Optional[int] = None, x0: Optional[int] = None) -> None:
        """盖一块干净的文本面板（先把底下的内容擦白，再写字）。

        结算画面直接往棋盘上写字会糊成一团，所以先清空这块区域再画边框和文字。
        x0 给了就按它定位，否则整屏居中。
        """
        inner = max([self._disp_width(ln) for ln in lines] + [12])
        w = inner + 4
        h = len(lines) + 2
        if w > self.cols or h > self.rows:
            return
        if x0 is None:
            x0 = (self.cols - w) // 2
        x0 = max(0, min(self.cols - w, x0))
        y0 = (self.rows - h) // 2 if top is None else top
        y0 = max(0, min(self.rows - h, y0))
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                grid[y][x] = " "
        self._box(grid, x0, y0, w, h)
        for i, ln in enumerate(lines):
            pad = max(0, (inner - self._disp_width(ln)) // 2)
            self._blit_wide(grid, ln, x0 + 2 + pad, y0 + 1 + i)

    def _draw(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        """子类实现：把画面刻进字符网格。"""

    def paintEvent(self, event) -> None:  # noqa: N802
        self.sync_grid()
        grid: List[List[str]] = [[" "] * self.cols for _ in range(self.rows)]
        inv: List[List[bool]] = [[False] * self.cols for _ in range(self.rows)]
        self._draw(grid, inv)

        bg = QColor(255, 255, 255)
        fg = QColor(17, 17, 17)
        painter = QPainter(self)
        painter.fillRect(self.rect(), bg)
        painter.setFont(self._font)
        painter.setPen(fg)
        for r in range(self.rows):
            if not any(ch != " " for ch in grid[r]):
                continue
            paint_cells(painter, grid[r], float(r * self.cell_h + self._ascent),
                        float(self.cell_w))

        for r in range(self.rows):
            c = 0
            while c < self.cols:
                if not inv[r][c]:
                    c += 1
                    continue
                start = c
                while c < self.cols and inv[r][c]:
                    c += 1
                x = float(start * self.cell_w)
                width = float((c - start) * self.cell_w)
                y = float(r * self.cell_h + self._ascent)
                painter.fillRect(QRectF(x, float(r * self.cell_h), width, float(self.cell_h)), fg)
                painter.setPen(bg)
                paint_cells(painter, grid[r], y, float(self.cell_w), start, c)
                painter.setPen(fg)
        painter.end()

    def render_to_image(self, width: int, height: int) -> QImage:
        self.resize(width, height)
        self.sync_grid()
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(0xFFFFFFFF)
        self.render(image)
        return image


# =============================================================================
# 3e. 第三款游戏：贪吃蛇
# =============================================================================
# 画面还是一屏字符：边框 + - |、蛇身 #、蛇头 @、食物 *。
SNAKE_STEP_FRAMES = 8          # 普通难度：每 8 帧走一格（60fps ≈ 7.5 格/秒）
SNAKE_MIN_STEP = 4
SNAKE_ACCEL = 0.35             # 普通难度：每吃一个食物少 0.35 帧
SNAKE_START_LEN = 4
SNAKE_FOOD_SCORE = 10
SNAKE_MAX_BOARD_W = 60         # 太宽的窗口蛇太容易，横向限制一下
SNAKE_MAX_BOARD_H = 18


class SnakeWidget(CharGame):
    """字符画贪吃蛇：方向键 / WASD 转向，吃到 * 变长，撞墙或撞自己结束。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.cells: List[List[int]] = []
        self.food: Tuple[int, int] = (0, 0)
        self.dir: Tuple[int, int] = (1, 0)
        self.pending: List[Tuple[int, int]] = []
        self.score: int = 0
        self.eaten: int = 0
        self.tick: int = 0
        self.step_frames: float = float(SNAKE_STEP_FRAMES)
        self.level: int = LEVEL_DEFAULT     # 难度档（跨局保留）

    # ---- 难度 --------------------------------------------------------------
    @property
    def level_conf(self) -> Dict[str, object]:
        return SNAKE_LEVELS[max(0, min(len(SNAKE_LEVELS) - 1, self.level))]

    def _base_step(self) -> float:
        return float(self.level_conf["step"])

    # ---- 场地 --------------------------------------------------------------
    @property
    def board_w(self) -> int:
        return max(8, min(SNAKE_MAX_BOARD_W, self.cols - 6))

    @property
    def board_h(self) -> int:
        return max(6, min(SNAKE_MAX_BOARD_H, self.rows - 9))

    @property
    def board_left(self) -> int:
        return max(1, (self.cols - self.board_w) // 2)

    @property
    def board_top(self) -> int:
        return max(4, (self.rows - self.board_h) // 2)

    # ---- 生命周期 ----------------------------------------------------------
    def reset_session(self) -> None:
        super().reset_session()
        self.cells = []
        self.food = (0, 0)
        self.dir = (1, 0)
        self.pending = []
        self.score = 0
        self.eaten = 0
        self.tick = 0
        self.step_frames = self._base_step()

    def start_session(self) -> None:
        super().start_session()      # 里面已经 sync_grid 过了
        self._new_game()

    def _new_game(self) -> None:
        cy = self.board_h // 2
        self.cells = [[SNAKE_START_LEN - 1 - i, cy] for i in range(SNAKE_START_LEN)]
        self.dir = (1, 0)
        self.pending = []
        self.score = 0
        self.eaten = 0
        self.tick = 0
        self.step_frames = self._base_step()
        self.state = STATE_READY
        self._place_food()

    def _place_food(self) -> None:
        taken = {(int(x), int(y)) for x, y in self.cells}
        free = [(x, y)
                for y in range(self.board_h)
                for x in range(self.board_w)
                if (x, y) not in taken]
        if not free:
            self.state = STATE_OVER        # 蛇塞满，算通关
            return
        self.food = random.choice(free)

    # ---- 主循环 ------------------------------------------------------------
    def _step(self) -> None:
        self.frame += 1
        if self.state != STATE_RUNNING:
            return
        self.tick += 1
        if self.tick < int(round(self.step_frames)):
            return
        self.tick = 0
        self._advance()

    def _advance(self) -> None:
        if self.pending:
            want = self.pending.pop(0)
            if want != (-self.dir[0], -self.dir[1]):
                self.dir = want
        hx, hy = int(self.cells[0][0]), int(self.cells[0][1])
        nx, ny = hx + self.dir[0], hy + self.dir[1]
        if not (0 <= nx < self.board_w and 0 <= ny < self.board_h):
            self.state = STATE_OVER
            return
        eating = (nx, ny) == self.food
        body = self.cells if eating else self.cells[:-1]
        if [nx, ny] in body:
            self.state = STATE_OVER
            return
        self.cells.insert(0, [nx, ny])
        if eating:
            self.score += SNAKE_FOOD_SCORE
            self.eaten += 1
            self.step_frames = max(SNAKE_MIN_STEP,
                                   self._base_step() - self.eaten * float(self.level_conf["accel"]))
            self._place_food()
        else:
            self.cells.pop()

    def _begin(self) -> None:
        """开始 / 重开。"""
        if not self.cells:
            self._new_game()
        self.state = STATE_RUNNING
        self.tick = 0
        self._grace_until = time.perf_counter() + 0.12

    # ---- 输入 --------------------------------------------------------------
    def handle_key(self, event) -> bool:
        key = event.key()
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if self.state in (STATE_READY, STATE_OVER):
                self._begin()
                return True
            return False

        # 开始/结算画面：左右键调难度（游戏里左右键是转向，不能占）
        if self.state in (STATE_READY, STATE_OVER) and key in (Qt.Key_Left, Qt.Key_Right):
            delta = 1 if key == Qt.Key_Right else -1
            self.level = (self.level + delta) % len(SNAKE_LEVELS)
            self.step_frames = self._base_step()
            return True

        dirs = {
            Qt.Key_Left: (-1, 0), Qt.Key_A: (-1, 0),
            Qt.Key_Right: (1, 0), Qt.Key_D: (1, 0),
            Qt.Key_Up: (0, -1), Qt.Key_W: (0, -1),
            Qt.Key_Down: (0, 1), Qt.Key_S: (0, 1),
        }
        want = dirs.get(key)
        if want is None:
            return False
        if self.state == STATE_READY:      # 开局前按上下，先记下起跑方向
            if not self.pending and want != self.dir:
                self.pending.append(want)
            return True
        if self.state == STATE_OVER:
            return True
        if len(self.pending) < 2 and want != self.dir:
            self.pending.append(want)
        return True

    # ---- 绘制 --------------------------------------------------------------
    def _draw(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        left, top = self.board_left, self.board_top
        w, h = self.board_w, self.board_h
        self._box(grid, left - 1, top - 1, w + 2, h + 2)

        hud = "分数 %04d    长度 %02d" % (self.score, len(self.cells))
        self._blit_wide(grid, hud, max(0, left - 1), max(0, top - 2))

        fx, fy = self.food
        if 0 <= fx < w and 0 <= fy < h:
            self._put(grid, "*", left + fx, top + fy)
        for i, (x, y) in enumerate(self.cells):
            if 0 <= int(x) < w and 0 <= int(y) < h:
                self._put(grid, "@" if i == 0 else "#", left + int(x), top + int(y))

        hint_row = top + h + 1
        if hint_row < self.rows:
            self._center_wide(grid, "方向键 / WASD 转向    0 返回菜单    ESC 退出", hint_row)

        if self.state == STATE_READY:
            self._panel(grid, [
                "贪吃蛇",
                "",
                "按 空格 开始",
                "难度 %s    ← → 调整" % self.level_conf["name"],
                "吃 * 变长，别撞墙、别咬到自己",
                "0 返回菜单    ESC 退出",
            ])
        elif self.state == STATE_OVER:
            self._panel(grid, [
                "结束",
                "",
                "分数 %d    长度 %d" % (self.score, len(self.cells)),
                "难度 %s    ← → 调整" % self.level_conf["name"],
                "空格 重开 / 0 换游戏 / ESC 返回记事本",
            ])


# =============================================================================
# 3f. 第四款游戏：扫雷
# =============================================================================
# 一屏字符组成的雷区：[ ] 未翻开、 3  数字、 .  空白、[F] 旗子、[*] 雷。
MINE_W = 10
MINE_H = 10
MINE_COUNT = MINE_DEFAULT      # 默认雷数（可在开始画面用 ← → 改）
MINE_CELL = 3                  # 每格 3 个字符宽


class MineWidget(CharGame):
    """字符画扫雷：方向键移动光标，空格翻开，F 插旗，鼠标左右键也行。"""

    MIN_COLS = 40
    MIN_ROWS = 16

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.board: List[List[Dict[str, object]]] = []
        self.cx: int = MINE_W // 2
        self.cy: int = MINE_H // 2
        self.placed: bool = False
        self.flags: int = 0
        self.opened: int = 0
        self.won: bool = False
        self.elapsed: int = 0
        self.mines: int = MINE_DEFAULT      # 雷数可自定义（跨局保留）
        self.setMouseTracking(True)
        self.setCursor(Qt.ArrowCursor)
        self.reset_session()

    # ---- 场地 --------------------------------------------------------------
    @property
    def board_left(self) -> int:
        return max(1, (self.cols - MINE_W * MINE_CELL) // 2)

    @property
    def board_top(self) -> int:
        return max(4, (self.rows - MINE_H) // 2)

    def _blank_board(self) -> List[List[Dict[str, object]]]:
        return [
            [{"mine": False, "open": False, "flag": False, "n": 0, "boom": False}
             for _ in range(MINE_W)]
            for _ in range(MINE_H)
        ]

    def reset_session(self) -> None:
        super().reset_session()
        self.board = self._blank_board()
        self.cx = MINE_W // 2
        self.cy = MINE_H // 2
        self.placed = False
        self.flags = 0
        self.opened = 0
        self.won = False
        self.elapsed = 0

    # ---- 规则 --------------------------------------------------------------
    @staticmethod
    def _neighbors(x: int, y: int):
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if 0 <= nx < MINE_W and 0 <= ny < MINE_H:
                    yield nx, ny

    def _place_mines(self, sx: int, sy: int) -> None:
        """第一次翻开的位置及其周围保证无雷：避免开局秒死。"""
        safe = {(sx + dx, sy + dy)
                for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                if 0 <= sx + dx < MINE_W and 0 <= sy + dy < MINE_H}
        if MINE_W * MINE_H - len(safe) < self.mines:
            safe = {(sx, sy)}
        pool = [(x, y) for y in range(MINE_H) for x in range(MINE_W) if (x, y) not in safe]
        random.shuffle(pool)
        for x, y in pool[:self.mines]:
            self.board[y][x]["mine"] = True
        for y in range(MINE_H):
            for x in range(MINE_W):
                cell = self.board[y][x]
                if cell["mine"]:
                    continue
                cell["n"] = sum(1 for nx, ny in self._neighbors(x, y) if self.board[ny][nx]["mine"])
        self.placed = True

    def _reveal(self, x: int, y: int) -> None:
        if not (0 <= x < MINE_W and 0 <= y < MINE_H) or self.state != STATE_RUNNING:
            return
        cell = self.board[y][x]
        if cell["open"] or cell["flag"]:
            return
        if not self.placed:
            self._place_mines(x, y)
        if cell["mine"]:
            cell["open"] = True
            cell["boom"] = True
            self._finish(False)
            return
        stack = [(x, y)]
        while stack:
            px, py = stack.pop()
            cur = self.board[py][px]
            if cur["open"] or cur["flag"]:
                continue
            cur["open"] = True
            if not cur["mine"]:
                self.opened += 1
            if int(cur["n"]) == 0 and not cur["mine"]:
                for nx, ny in self._neighbors(px, py):
                    if not self.board[ny][nx]["open"]:
                        stack.append((nx, ny))
        if self.opened >= MINE_W * MINE_H - self.mines:
            self._finish(True)

    def _finish(self, won: bool) -> None:
        self.won = won
        self.state = STATE_OVER
        for row in self.board:
            for cell in row:
                if cell["mine"] and not cell["flag"]:
                    cell["open"] = True

    def _toggle_flag(self, x: int, y: int) -> None:
        if not (0 <= x < MINE_W and 0 <= y < MINE_H) or self.state != STATE_RUNNING:
            return
        cell = self.board[y][x]
        if cell["open"]:
            return
        cell["flag"] = not cell["flag"]
        self.flags += 1 if cell["flag"] else -1

    # ---- 主循环 ------------------------------------------------------------
    def _step(self) -> None:
        self.frame += 1
        if self.state != STATE_RUNNING:
            return
        if self.frame % 60 == 0:
            self.elapsed += 1

    def _begin(self) -> None:
        if self.state == STATE_OVER:
            self.reset_session()
        self.state = STATE_RUNNING
        self._grace_until = time.perf_counter() + 0.12

    # ---- 输入 --------------------------------------------------------------
    def handle_key(self, event) -> bool:
        key = event.key()
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if self.state in (STATE_READY, STATE_OVER):
                self._begin()
                return True
            self._reveal(self.cx, self.cy)
            return True
        if key == Qt.Key_R:
            self.reset_session()
            self.state = STATE_RUNNING
            return True
        if key == Qt.Key_F:
            self._toggle_flag(self.cx, self.cy)
            return True
        # 开始/结算画面：左右键调雷数（自定义难度）
        if self.state in (STATE_READY, STATE_OVER) and key in (Qt.Key_Left, Qt.Key_Right):
            delta = 1 if key == Qt.Key_Right else -1
            self.mines = max(MINE_MIN, min(MINE_MAX, self.mines + delta))
            return True
        moves = {
            Qt.Key_Left: (-1, 0), Qt.Key_A: (-1, 0),
            Qt.Key_Right: (1, 0), Qt.Key_D: (1, 0),
            Qt.Key_Up: (0, -1), Qt.Key_W: (0, -1),
            Qt.Key_Down: (0, 1), Qt.Key_S: (0, 1),
        }
        move = moves.get(key)
        if move is None:
            return False
        if self.state == STATE_READY:
            self._begin()
        self.cx = max(0, min(MINE_W - 1, self.cx + move[0]))
        self.cy = max(0, min(MINE_H - 1, self.cy + move[1]))
        return True

    def _cell_at(self, pos) -> Optional[Tuple[int, int]]:
        px = pos.x() - self.board_left * self.cell_w
        py = pos.y() - self.board_top * self.cell_h
        if px < 0 or py < 0:
            return None
        x = int(px // (MINE_CELL * self.cell_w))
        y = int(py // self.cell_h)
        if 0 <= x < MINE_W and 0 <= y < MINE_H:
            return x, y
        return None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self.state == STATE_RUNNING:
            cell = self._cell_at(event.position().toPoint())
            if cell is not None:
                self.cx, self.cy = cell
                if event.button() == Qt.LeftButton:
                    self._reveal(*cell)
                elif event.button() == Qt.RightButton:
                    self._toggle_flag(*cell)
                self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    # ---- 绘制 --------------------------------------------------------------
    def _cell_text(self, x: int, y: int) -> str:
        cell = self.board[y][x]
        if cell["flag"]:
            return "[F]"
        if not cell["open"]:
            return "[ ]"
        if cell["mine"]:
            return "[X]" if cell["boom"] else "[*]"
        n = int(cell["n"])
        return (" %d " % n) if n else " . "

    def _draw(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        left, top = self.board_left, self.board_top
        bw, bh = MINE_W * MINE_CELL, MINE_H
        self._box(grid, left - 1, top - 1, bw + 2, bh + 2)

        left_mines = max(0, self.mines - self.flags)
        hud = "雷 %02d    已开 %02d/%02d    时间 %03ds" % (
            left_mines, self.opened, MINE_W * MINE_H - self.mines, self.elapsed)
        self._blit_wide(grid, hud, max(0, left - 1), max(0, top - 2))

        for y in range(MINE_H):
            for x in range(MINE_W):
                self._blit_text(grid, self._cell_text(x, y), left + x * MINE_CELL, top + y)

        if self.state == STATE_RUNNING:
            row = top + self.cy
            col = left + self.cx * MINE_CELL
            for i in range(MINE_CELL):
                if 0 <= col + i < self.cols and 0 <= row < self.rows:
                    inv[row][col + i] = True

        hint_row = top + bh + 1
        if hint_row < self.rows:
            self._center_wide(grid, "方向键 移动    空格 翻开    F 插旗    R 重开", hint_row)
        if hint_row + 1 < self.rows:
            self._center_wide(grid, "鼠标 左键翻开 / 右键插旗    0 返回菜单    ESC 退出游戏", hint_row + 1)

        oy = top + max(2, bh // 3)
        if self.state == STATE_READY:
            self._panel(grid, [
                "扫雷",
                "",
                "按 空格 开始",
                "雷数 %d    ← → 调整" % self.mines,
                "翻开所有非雷格，别踩雷",
                "方向键 移动   空格 翻开   F 插旗",
            ], top=max(2, oy - 1))
        elif self.state == STATE_OVER:
            self._panel(grid, [
                "扫雷成功" if self.won else "踩雷了",
                "",
                "用时 %d 秒    翻开 %d 格" % (self.elapsed, self.opened),
                "雷数 %d    ← → 调整" % self.mines,
                "空格 重开 / 0 换游戏 / ESC 返回记事本",
            ], top=max(2, oy - 1))


# =============================================================================
# 3g. 第五款游戏：俄罗斯方块（字符块带立体感）
# =============================================================================
# 立体感怎么来的：格子是 10×22 的竖长格，所以一块方块用 2 个字符宽（20×22 接近正方）。
# 画的时候看上下邻居——没有上邻居的那一格用「▄▄」（上半留白，像台阶的顶面），
# 没有下邻居的用「▀▀」（下半留白，像底面），左右贴边的用「▓█ / █▓」做出侧面明暗。
# 再叠一个落点影子（░），一眼就能看出方块往哪儿掉。
TETRIS_W = 10
TETRIS_H = 20
TETRIS_CELL = 3                # 每格 3 个字符宽（30×22 接近正方，够放"砖缝"）
TETRIS_MIN_ROWS = 24

_TETRIS_BASE: Dict[str, Tuple[str, ...]] = {
    "I": ("####", "....", "....", "...."),
    "O": ("##..", "##..", "....", "...."),
    "T": (".#..", "###.", "....", "...."),
    "S": (".##.", "##..", "....", "...."),
    "Z": ("##..", ".##.", "....", "...."),
    "J": ("#...", "###.", "....", "...."),
    "L": ("..#.", "###.", "....", "...."),
}


def _norm_cells(cells: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """把一组格子挪到左上角对齐，方便按外接框算宽度。"""
    mx = min(x for x, _ in cells)
    my = min(y for _, y in cells)
    return sorted((x - mx, y - my) for x, y in cells)


def _tetris_rotations(base: Sequence[str]) -> List[List[Tuple[int, int]]]:
    """从 4×4 点阵生成 4 个朝向（去重），每个朝向都已左上对齐。"""
    cur = _norm_cells([(x, y) for y, row in enumerate(base) for x, ch in enumerate(row) if ch != "."])
    states: List[List[Tuple[int, int]]] = []
    for _ in range(4):
        if cur not in states:
            states.append(cur)
        cur = _norm_cells([(3 - y, x) for x, y in cur])      # 顺时针 90°
    return states


TETRIS_SHAPES: Dict[str, List[List[Tuple[int, int]]]] = {
    name: _tetris_rotations(base) for name, base in _TETRIS_BASE.items()
}
TETRIS_PIECES: Tuple[str, ...] = tuple(TETRIS_SHAPES)


class TetrisWidget(CharGame):
    """字符画俄罗斯方块：方向键移动/旋转，空格直接落底，消行得分。"""

    MIN_COLS = 46
    MIN_ROWS = TETRIS_MIN_ROWS

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.board: List[List[bool]] = []
        self.piece: str = ""
        self.next_piece: str = ""
        self.rot: int = 0
        self.px: int = 0
        self.py: int = 0
        self.drop_wait: int = 0
        self.score: int = 0
        self.lines: int = 0
        self.reset_session()        # 覆盖上面这些占位值：构造完必须能立刻绘制

    # ---- 难度 --------------------------------------------------------------
    @property
    def level_conf(self) -> Dict[str, object]:
        return TETRIS_LEVELS[max(0, min(len(TETRIS_LEVELS) - 1, self.level))]

    def drop_interval(self) -> int:
        """下落一格的帧数：档位基础值，每消 10 行再快 2 帧（最低 4）。"""
        base = int(self.level_conf["drop"])
        return max(4, base - (self.lines // 10) * 2)

    # ---- 场地 --------------------------------------------------------------
    @property
    def board_w(self) -> int:
        return TETRIS_W * TETRIS_CELL

    @property
    def board_left(self) -> int:
        reserve = 18                     # 右侧留一块地方放分数/下一个
        return max(2, (self.cols - self.board_w - reserve) // 2)

    @property
    def board_top(self) -> int:
        return max(3, (self.rows - TETRIS_H) // 2)

    # ---- 生命周期 ----------------------------------------------------------
    def reset_session(self) -> None:
        super().reset_session()
        self.board = [[False] * TETRIS_W for _ in range(TETRIS_H)]
        self.piece = ""
        self.next_piece = random.choice(TETRIS_PIECES)
        self.rot = 0
        self.px = 0
        self.py = 0
        self.drop_wait = 0
        self.score = 0
        self.lines = 0

    def start_session(self) -> None:
        super().start_session()
        self._new_game()

    def _new_game(self) -> None:
        self.board = [[False] * TETRIS_W for _ in range(TETRIS_H)]
        self.piece = ""
        self.next_piece = random.choice(TETRIS_PIECES)
        self.rot = 0
        self.px = 0
        self.py = 0
        self.drop_wait = 0
        self.score = 0
        self.lines = 0
        self.state = STATE_READY

    def _begin(self) -> None:
        if self.state == STATE_OVER or not self.piece:
            self._new_game()
        self.state = STATE_RUNNING
        self._grace_until = time.perf_counter() + 0.12
        self.drop_wait = 0
        if not self.piece:
            self._spawn()

    # ---- 方块 --------------------------------------------------------------
    def _offsets(self, piece: str, rot: int) -> List[Tuple[int, int]]:
        states = TETRIS_SHAPES[piece]
        return states[rot % len(states)]

    def _piece_cells(self) -> List[Tuple[int, int]]:
        if not self.piece:
            return []
        return [(self.px + x, self.py + y) for x, y in self._offsets(self.piece, self.rot)]

    def _spawn(self) -> None:
        self.piece = self.next_piece
        self.next_piece = random.choice(TETRIS_PIECES)
        self.rot = 0
        cells = self._offsets(self.piece, 0)
        width = max(x for x, _ in cells) + 1
        self.px = max(0, (TETRIS_W - width) // 2)
        self.py = 0
        self.drop_wait = 0
        if self._collides(self.px, self.py, self.rot):
            self.state = STATE_OVER

    def _collides(self, px: int, py: int, rot: int) -> bool:
        if not self.piece:
            return False
        for x, y in self._offsets(self.piece, rot):
            bx, by = px + x, py + y
            if bx < 0 or bx >= TETRIS_W or by >= TETRIS_H:
                return True
            if by >= 0 and self.board[by][bx]:
                return True
        return False

    # ---- 主循环 ------------------------------------------------------------
    def _step(self) -> None:
        self.frame += 1
        if self.state != STATE_RUNNING:
            return
        self.drop_wait += 1
        if self.drop_wait >= self.drop_interval():
            self.drop_wait = 0
            self._soft_drop()

    def _soft_drop(self) -> None:
        if self._collides(self.px, self.py + 1, self.rot):
            self._lock()
        else:
            self.py += 1

    def _lock(self) -> None:
        for x, y in self._piece_cells():
            if 0 <= y < TETRIS_H and 0 <= x < TETRIS_W:
                self.board[y][x] = True
        self._clear_lines()
        self._spawn()

    def _clear_lines(self) -> None:
        keep = [row for row in self.board if not all(row)]
        cleared = TETRIS_H - len(keep)
        if not cleared:
            return
        self.board = [[False] * TETRIS_W for _ in range(cleared)] + keep
        self.lines += cleared
        self.score += (0, 100, 300, 500, 800)[min(4, cleared)] * (self.level + 1)

    def _hard_drop(self) -> None:
        while not self._collides(self.px, self.py + 1, self.rot):
            self.py += 1
        self._lock()

    def _ghost_py(self) -> int:
        py = self.py
        while not self._collides(self.px, py + 1, self.rot):
            py += 1
        return py

    def _rotate(self) -> None:
        states = TETRIS_SHAPES[self.piece]
        new_rot = (self.rot + 1) % len(states)
        for kick in (0, -1, 1, -2, 2):       # 贴墙时左右挪一点再试
            if not self._collides(self.px + kick, self.py, new_rot):
                self.px += kick
                self.rot = new_rot
                return

    def _move(self, dx: int) -> None:
        if not self._collides(self.px + dx, self.py, self.rot):
            self.px += dx

    # ---- 输入 --------------------------------------------------------------
    def handle_key(self, event) -> bool:
        key = event.key()
        if key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if self.state in (STATE_READY, STATE_OVER):
                self._begin()
                return True
            self._hard_drop()
            return True

        if self.state in (STATE_READY, STATE_OVER) and key in (Qt.Key_Left, Qt.Key_Right):
            delta = 1 if key == Qt.Key_Right else -1
            self.level = (self.level + delta) % len(TETRIS_LEVELS)
            return True

        if self.state in (STATE_READY, STATE_OVER):
            return key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_A, Qt.Key_D, Qt.Key_W, Qt.Key_S)

        if key in (Qt.Key_Left, Qt.Key_A):
            self._move(-1)
            return True
        if key in (Qt.Key_Right, Qt.Key_D):
            self._move(1)
            return True
        if key in (Qt.Key_Up, Qt.Key_W):
            self._rotate()
            return True
        if key in (Qt.Key_Down, Qt.Key_S):
            self._soft_drop()
            return True
        if key == Qt.Key_R:
            self._new_game()
            self._begin()
            return True
        return False

    # ---- 绘制 --------------------------------------------------------------
    def _occupancy(self) -> List[List[int]]:
        """0 空 / 1 已落定 / 2 当前方块。"""
        if len(self.board) != TETRIS_H:
            self.board = [[False] * TETRIS_W for _ in range(TETRIS_H)]
        occ = [[1 if self.board[y][x] else 0 for x in range(TETRIS_W)] for y in range(TETRIS_H)]
        if self.piece and self.state != STATE_OVER:
            for x, y in self._piece_cells():
                if 0 <= y < TETRIS_H and 0 <= x < TETRIS_W:
                    occ[y][x] = 2
        return occ

    @staticmethod
    def _glyph(up: bool, down: bool, left: bool, right: bool) -> str:
        """每格 3 个字符，三个位置分别判断，做出"砖缝 + 上下切面"。

        左右贴空 → 该侧用 ▐ / ▌ 收窄 5px；上下贴空 → 中格用 ▄ / ▀ 做出
        顶面/底面台阶。三个方向叠在一起，每块方块就都有了明显的边，
        堆起来像砌好的砖墙。
        """
        mid = "█"
        if not up:
            mid = "▄"
        elif not down:
            mid = "▀"
        left_ch = "▐" if not left else "█"
        right_ch = "▌" if not right else "█"
        return left_ch + mid + right_ch

    def _draw(self, grid: List[List[str]], inv: List[List[bool]]) -> None:
        left, top = self.board_left, self.board_top
        self._box(grid, left - 1, top - 1, self.board_w + 2, TETRIS_H + 2)

        occ = self._occupancy()

        # 落点影子（只有当前方块在场时才画）
        if self.piece and self.state == STATE_RUNNING:
            ghost = self._ghost_py()
            if ghost != self.py:
                for x, y in self._offsets(self.piece, self.rot):
                    bx, by = self.px + x, ghost + y
                    if 0 <= by < TETRIS_H and 0 <= bx < TETRIS_W and not occ[by][bx]:
                        self._blit_text(grid, "░░░", left + bx * TETRIS_CELL, top + by)

        for y in range(TETRIS_H):
            for x in range(TETRIS_W):
                if not occ[y][x]:
                    continue
                glyph = self._glyph(
                    up=bool(occ[y - 1][x]) if y > 0 else False,
                    # 落到最底一行当作"贴着地面"，不再画底面缺口
                    down=bool(occ[y + 1][x]) if y < TETRIS_H - 1 else True,
                    left=bool(occ[y][x - 1]) if x > 0 else False,
                    right=bool(occ[y][x + 1]) if x < TETRIS_W - 1 else False,
                )
                self._blit_text(grid, glyph, left + x * TETRIS_CELL, top + y)

        # ---- 右侧信息板 ----
        hud_x = left + self.board_w + 3
        rows = (
            (0, "分数"),
            (1, str(self.score)),
            (3, "消行"),
            (4, str(self.lines)),
            (6, "难度"),
            (7, "%s" % self.level_conf["name"]),
        )
        for dy, text in rows:
            if top + dy < self.rows:
                self._blit_wide(grid, text, hud_x, top + dy)

        if top + 9 < self.rows:
            self._blit_wide(grid, "下一个", hud_x, top + 9)
        if self.next_piece:
            cells = self._offsets(self.next_piece, 0)
            w = max(x for x, _ in cells) + 1
            h = max(y for _, y in cells) + 1
            ox = hud_x + max(0, (12 - w * TETRIS_CELL) // 2)
            for y in range(h):
                for x in range(w):
                    if (x, y) in cells and top + 10 + y < self.rows:
                        self._blit_text(grid, "▐█▌", ox + x * TETRIS_CELL, top + 10 + y)

        hint_row = top + TETRIS_H + 1
        if hint_row < self.rows:
            self._center_wide(grid, "← → 移动    ↑ 旋转    ↓ 下落    空格 直接落底", hint_row)
        if hint_row + 1 < self.rows:
            self._center_wide(grid, "R 重开    0 返回菜单    ESC 退出游戏", hint_row + 1)

        # 面板只压在棋盘里（右侧信息板留出来），所以定位按棋盘居中、每行写短一点
        panel_top = top + max(1, (TETRIS_H - 10) // 2)
        if self.state == STATE_READY:
            lines = [
                "俄罗斯方块",
                "",
                "空格 开始",
                "难度 %s" % self.level_conf["name"],
                "",
                "← → 调难度 / 移动",
                "↑ 旋转   ↓ 下落",
                "",
                "0 菜单   ESC 退出",
            ]
        elif self.state == STATE_OVER:
            lines = [
                "结束",
                "",
                "分数 %d" % self.score,
                "消行 %d" % self.lines,
                "难度 %s" % self.level_conf["name"],
                "",
                "空格 重开",
                "0 换游戏   ESC 退出",
            ]
        else:
            lines = []
        if lines:
            inner = max(self._disp_width(ln) for ln in lines)
            pw = inner + 4
            self._panel(grid, lines, top=panel_top,
                        x0=left + max(0, (self.board_w - pw) // 2))


# =============================================================================
# 4. 记事本编辑区（隐形触发器）
# =============================================================================

class NotepadEdit(QTextEdit):
    """致命伪装：与普通 QTextEdit 完全一致的纯文本编辑区。

    唯一的秘密：在单独一行输入「开始」/「开始游戏」并回车，该行会被记为一个
    隐形的触发选区；之后点击这几个字（外形毫无变化）即进入游戏。
    """

    game_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self.document().setDocumentMargin(8)

        font = QFont()
        font.setFamilies(["Consolas", "宋体", "SimSun"])
        font.setPixelSize(15)
        self.setFont(font)

        self.setStyleSheet(
            "QTextEdit {"
            "  background: #ffffff;"
            "  color: #111111;"
            "  border: none;"
            "  selection-background-color: #3399ff;"
            "  selection-color: #ffffff;"
            "}"
        )
        # 保持标准 I 形光标：任何箭头/手形都会让人看出破绽
        self.viewport().setCursor(Qt.IBeamCursor)

        self._triggers: List[QTextCursor] = []
        self._trigger_cursor: Optional[QTextCursor] = None
        self.setPlainText(DEFAULT_TEXT)
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.Start)
        self.setTextCursor(cursor)

    # ---- 触发词识别 --------------------------------------------------------
    def setPlainText(self, text: str) -> None:  # noqa: N802
        """整篇替换文本时，旧文档里的隐形按钮全部作废。"""
        self._triggers = []
        self._trigger_cursor = None
        super().setPlainText(text)

    def _set_trigger_block(self, block_number: int) -> None:
        """把"第 block_number 块"整行记录为隐形按钮选区。

        使用 QTextCursor 而非绝对偏移：文档任何位置的增删，Qt 都会自动调整
        该 cursor 的位置，所以按钮永远不会错位。多行都写过触发词时，每个
        触发词各自保留一个选区，互不影响。
        """
        block = self.document().findBlockByNumber(block_number)
        if not block.isValid():
            self._trigger_cursor = None
            return
        # 同一行反复回车只保留一个选区，列表长度保持有界。
        # 注意用 block.position() 而不是 blockNumber()：insertBlock() 会把已记录的
        # cursor 选区撑到下一块，blockNumber() 随之变化，键就对不上了。
        for existing in self._triggers:
            if existing.selectionStart() == block.position():
                existing.setPosition(block.position())
                existing.setPosition(block.position() + len(block.text()),
                                    QTextCursor.KeepAnchor)
                self._trigger_cursor = existing
                return
        cursor = QTextCursor(block)
        cursor.setPosition(block.position() + len(block.text()), QTextCursor.KeepAnchor)
        self._triggers.append(cursor)
        self._trigger_cursor = cursor

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            cursor = self.textCursor()
            block = cursor.block()
            if is_trigger_text(block.text()):
                block_number = block.blockNumber()
                # 回车照常插入新行（用户可继续打字），但先记录隐形选区
                cursor.movePosition(QTextCursor.EndOfBlock)
                cursor.insertBlock()
                self.setTextCursor(cursor)
                self._set_trigger_block(block_number)
                event.accept()
                return
        super().keyPressEvent(event)

    def _valid_triggers(self) -> List[QTextCursor]:
        """筛掉已经被删空/改写的隐形按钮，返回仍然有效的选区列表。"""
        alive: List[QTextCursor] = []
        doc_len = self.document().characterCount() - 1
        for cursor in self._triggers:
            start = min(cursor.selectionStart(), doc_len)
            end = min(cursor.selectionEnd(), doc_len)
            if start >= end:
                continue  # 文字被删光：按钮自然消失
            probe = QTextCursor(self.document())
            probe.setPosition(start)
            probe.setPosition(end, QTextCursor.KeepAnchor)
            if not is_trigger_text(probe.selectedText()):
                continue  # 触发词被改写：按钮同样消失
            alive.append(cursor)
        if len(alive) != len(self._triggers):
            self._triggers = alive
            self._trigger_cursor = alive[-1] if alive else None
        return alive

    def _hit_trigger(self, position: int) -> bool:
        """判断字符位置是否落在某个隐形按钮上。"""
        for cursor in self._valid_triggers():
            if cursor.selectionStart() <= position < cursor.selectionEnd():
                return True
        return False

    def _kind_at(self, position: int) -> str:
        """点击位置对应的游戏类型（触发词决定进哪款）。"""
        for cursor in self._valid_triggers():
            if cursor.selectionStart() <= position < cursor.selectionEnd():
                return trigger_kind(cursor.selectedText()) or "jump"
        return "jump"

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self._triggers:
            position = self.cursorForPosition(event.position().toPoint()).position()
            # 用"选区内的文字"判定：触发词前后被追加内容时，隐形按钮仍然
            # 牢牢贴着触发词本身，既不会错位，也不会误吞别的段落。
            if self._hit_trigger(position):
                # 吞掉这次点击：光标不动、无选区，肉眼看不到任何反应
                event.accept()
                self.game_requested.emit(self._kind_at(position))
                return
        super().mousePressEvent(event)

    def has_trigger(self) -> bool:
        """当前是否存在可用的隐形按钮（自测用）。"""
        return bool(self._valid_triggers())


# =============================================================================
# 5. Win11 记事本外壳（标签栏 / 工具栏 / 状态栏 / 设置对话框）
# =============================================================================

def _glyph(kind: str, size: int = 16, color: Optional[QColor] = None) -> QIcon:
    """现画工具栏小图标（全部矢量绘制，不引用任何外部图片文件）。"""
    ink = QColor(color or C_INK)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(ink)
    pen.setWidthF(max(1.2, size / 11.0))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    s = float(size)

    if kind == "bullet":
        for index in range(3):
            y = s * (0.28 + index * 0.22)
            painter.setPen(Qt.NoPen)
            painter.setBrush(ink)
            painter.drawEllipse(QPointF(s * 0.14, y), s * 0.055, s * 0.055)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(QPointF(s * 0.30, y), QPointF(s * 0.86, y))
    elif kind == "link":
        painter.drawArc(QRectF(s * 0.08, s * 0.30, s * 0.48, s * 0.40), 45 * 16, 270 * 16)
        painter.drawArc(QRectF(s * 0.44, s * 0.30, s * 0.48, s * 0.40), 225 * 16, 270 * 16)
    elif kind == "more":
        painter.setPen(Qt.NoPen)
        painter.setBrush(ink)
        for index in range(3):
            painter.drawEllipse(QPointF(s * (0.24 + index * 0.26), s * 0.5), s * 0.055, s * 0.055)
    elif kind == "pen":
        painter.drawLine(QPointF(s * 0.24, s * 0.76), QPointF(s * 0.68, s * 0.32))
        painter.drawLine(QPointF(s * 0.68, s * 0.32), QPointF(s * 0.80, s * 0.44))
        painter.drawLine(QPointF(s * 0.80, s * 0.44), QPointF(s * 0.36, s * 0.88))
        painter.drawLine(QPointF(s * 0.36, s * 0.88), QPointF(s * 0.20, s * 0.92))
        painter.drawLine(QPointF(s * 0.20, s * 0.92), QPointF(s * 0.24, s * 0.76))
    elif kind == "gear":
        # 锯齿状外轮廓 + 中心孔，16px 下也能一眼看出是"设置齿轮"而非太阳
        path = QPainterPath()
        teeth = 8
        half = math.pi / teeth            # 半个齿对应的角度
        r_out, r_in = s * 0.44, s * 0.32
        for index in range(teeth * 2):
            radius = r_out if index % 2 == 0 else r_in
            angle = index * half - math.pi / 2
            point = QPointF(s / 2 + radius * math.cos(angle),
                            s / 2 + radius * math.sin(angle))
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawEllipse(QPointF(s / 2, s / 2), s * 0.11, s * 0.11)
    elif kind == "plus":
        painter.drawLine(QPointF(s * 0.5, s * 0.22), QPointF(s * 0.5, s * 0.78))
        painter.drawLine(QPointF(s * 0.22, s * 0.5), QPointF(s * 0.78, s * 0.5))
    elif kind == "close":
        painter.drawLine(QPointF(s * 0.30, s * 0.30), QPointF(s * 0.70, s * 0.70))
        painter.drawLine(QPointF(s * 0.70, s * 0.30), QPointF(s * 0.30, s * 0.70))
    elif kind == "h1":
        font = QFont("Segoe UI")
        font.setPixelSize(max(7, int(size * 0.70)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(ink)
        painter.drawText(QRectF(-s * 0.06, -s * 0.02, s * 0.76, s * 1.02), Qt.AlignCenter, "H1")
        painter.setPen(pen)
        painter.drawLine(QPointF(s * 0.78, s * 0.42), QPointF(s * 0.90, s * 0.58))
        painter.drawLine(QPointF(s * 0.90, s * 0.58), QPointF(s * 0.78, s * 0.74))
    painter.end()
    return QIcon(pixmap)


class TabStrip(QWidget):
    """标签栏：高 36、背景 #f3f3f3、底部 1px 分隔线。"""

    close_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(36)

        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(8)

        icon_label = QLabel(self)
        icon_label.setFixedSize(16, 16)
        icon_label.setPixmap(load_app_icon().pixmap(QSize(16, 16)))
        row.addWidget(icon_label, 0, Qt.AlignVCenter)

        self.tab = QFrame(self)
        self.tab.setObjectName("NotepadTab")
        self.tab.setFixedSize(180, 28)
        self.tab.setStyleSheet("#NotepadTab { background:#ffffff; border-radius:6px; }")
        tab_row = QHBoxLayout(self.tab)
        tab_row.setContentsMargins(10, 0, 4, 0)
        tab_row.setSpacing(2)

        self.title = QLabel("无标题", self.tab)
        self.title.setStyleSheet("color:%s; font-size:12px; background:transparent;" % C_INK)
        tab_row.addWidget(self.title, 1)

        self.close_button = QToolButton(self.tab)
        self.close_button.setIcon(_glyph("close", 12))
        self.close_button.setIconSize(QSize(12, 12))
        self.close_button.setFixedSize(20, 20)
        self.close_button.setCursor(Qt.ArrowCursor)
        self.close_button.setStyleSheet(
            "QToolButton{border:none;border-radius:4px;background:transparent;}"
            "QToolButton:hover{background:#e0e0e0;}"
        )
        self.close_button.clicked.connect(self.close_requested.emit)
        tab_row.addWidget(self.close_button, 0, Qt.AlignVCenter)

        row.addWidget(self.tab, 0, Qt.AlignVCenter)

        self.plus_button = QToolButton(self)
        self.plus_button.setIcon(_glyph("plus", 14))
        self.plus_button.setIconSize(QSize(14, 14))
        self.plus_button.setFixedSize(24, 24)
        self.plus_button.setCursor(Qt.ArrowCursor)
        self.plus_button.setStyleSheet(
            "QToolButton{border:none;border-radius:4px;background:transparent;}"
            "QToolButton:hover{background:#e8e8e8;}"
        )
        self.plus_button.clicked.connect(lambda: None)
        row.addWidget(self.plus_button, 0, Qt.AlignVCenter)

        row.addStretch(1)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(C_CHROME))
        painter.setPen(QColor(C_CHROME_LINE))
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        painter.end()


class ToolStrip(QWidget):
    """工具栏行：高 34，菜单按钮与工具按钮同一行。"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(34)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(8, 0, 8, 0)
        self._row.setSpacing(4)
        self.menus: List[Tuple[QToolButton, "QMenu"]] = []

    # ---- 构建 --------------------------------------------------------------
    def add_menu_button(self, text: str, menu: "QMenu") -> QToolButton:
        button = QToolButton(self)
        button.setText(text)
        button.setMenu(menu)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setCursor(Qt.ArrowCursor)
        button.setFixedHeight(26)
        button.setStyleSheet(
            "QToolButton{border:none;border-radius:4px;background:transparent;"
            "color:%s;padding:0 10px;font-size:13px;}"
            "QToolButton:hover{background:%s;}"
            "QToolButton:pressed{background:#dedede;}"
            "QToolButton::menu-indicator{image:none;}" % (C_INK, C_HOVER)
        )
        self._row.addWidget(button, 0, Qt.AlignVCenter)
        self.menus.append((button, menu))
        return button

    def add_gap(self, width: int = 12) -> None:
        spacer = QWidget(self)
        spacer.setFixedWidth(width)
        self._row.addWidget(spacer, 0, Qt.AlignVCenter)

    def add_stretch(self) -> None:
        self._row.addStretch(1)

    def add_glyph_button(self, kind: str, tooltip: str, size: int = 28,
                         icon_size: int = 16) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(_glyph(kind, icon_size))
        button.setIconSize(QSize(icon_size, icon_size))
        button.setFixedSize(size, size)
        button.setCursor(Qt.ArrowCursor)
        button.setToolTip(tooltip)
        button.setStyleSheet(
            "QToolButton{border:none;border-radius:4px;background:transparent;}"
            "QToolButton:hover{background:%s;}"
            "QToolButton:pressed{background:#dedede;}"
            "QToolButton::menu-indicator{image:none;}" % C_HOVER
        )
        self._row.addWidget(button, 0, Qt.AlignVCenter)
        return button

    def add_text_button(self, text: str, tooltip: str, font: QFont) -> QToolButton:
        button = QToolButton(self)
        button.setText(text)
        button.setFont(font)
        button.setFixedSize(28, 28)
        button.setCursor(Qt.ArrowCursor)
        button.setToolTip(tooltip)
        button.setStyleSheet(
            "QToolButton{border:none;border-radius:4px;background:transparent;color:%s;}"
            "QToolButton:hover{background:%s;}"
            "QToolButton:pressed{background:#dedede;}" % (C_INK, C_HOVER)
        )
        self._row.addWidget(button, 0, Qt.AlignVCenter)
        return button

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(C_CHROME))
        painter.setPen(QColor(C_CHROME_LINE))
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        painter.end()


class StatusStrip(QWidget):
    """状态栏：高 26、六段、段间 1px 竖分隔线。"""

    SEGMENTS = ("行 1，列 1", "0 个字符", "纯文本", "100%", "Windows (CRLF)", "UTF-8")

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(26)
        self.setStyleSheet("background:transparent;")

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 8, 0)
        row.setSpacing(10)

        self.labels: List[QLabel] = []
        for index, text in enumerate(self.SEGMENTS):
            if index:
                line = QFrame(self)
                line.setFixedSize(1, 14)
                line.setStyleSheet("background:%s;" % C_STATUS_LINE)
                row.addWidget(line, 0, Qt.AlignVCenter)
            label = QLabel(text, self)
            label.setStyleSheet("color:%s; font-size:12px; background:transparent;" % C_STATUS_TEXT)
            row.addWidget(label, 0, Qt.AlignVCenter)
            self.labels.append(label)
        row.addStretch(1)

    def set_segment(self, index: int, text: str) -> None:
        if 0 <= index < len(self.labels):
            self.labels[index].setText(text)

    def texts(self) -> List[str]:
        return [label.text() for label in self.labels]

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(C_STATUS_BG))
        painter.setPen(QColor(C_CHROME_LINE))
        painter.drawLine(0, 0, self.width(), 0)
        painter.end()


class SettingsDialog(QDialog):
    """齿轮按钮弹出的"设置"小对话框：只放字体、字号、自动换行、主题。"""

    def __init__(self, window_font: QFont, wrap: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setModal(True)
        self.setMinimumWidth(300)

        form = QFormLayout(self)

        self.font_box = QComboBox(self)
        self.font_box.addItems(["Consolas", "宋体", "微软雅黑", "Courier New"])
        for index in range(self.font_box.count()):
            if self.font_box.itemText(index) == window_font.family():
                self.font_box.setCurrentIndex(index)
        form.addRow("字体", self.font_box)

        self.size_box = QSpinBox(self)
        self.size_box.setRange(8, 48)
        self.size_box.setValue(max(8, min(48, window_font.pixelSize())))
        form.addRow("字号", self.size_box)

        self.wrap_box = QCheckBox("自动换行", self)
        self.wrap_box.setChecked(wrap)
        form.addRow("", self.wrap_box)

        self.theme_box = QComboBox(self)
        self.theme_box.addItems(["浅色", "深色"])
        form.addRow("主题", self.theme_box)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        # Win11 中文版是「确定 / 取消」，Qt 默认给的是 OK / Cancel
        buttons.button(QDialogButtonBox.Ok).setText("确定")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


# =============================================================================
# 5b. 主窗口
# =============================================================================

class MainWindow(QMainWindow):
    """Win11 记事本外壳；游戏作为页面栈的第 1 页铺满整个客户区。"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)          # 固定「无标题 - 记事本」，不随正文变化
        self.setWindowIcon(load_app_icon())
        self.resize(980, 660)
        self.setMinimumSize(720, 460)
        # 保留原生窗口边框：拖动 / 双击最大化 / 贴边分屏 / 缩放全部正常
        self.setStyleSheet("QMainWindow { background: %s; }" % C_BG)

        self.central = QWidget(self)
        self.setCentralWidget(self.central)

        self.editor = NotepadEdit()
        self._zoom_steps: int = 0
        self._current_path: Optional[Path] = None

        # 进入游戏前的记事本状态快照（退出时原样还原）
        self._saved_cursor: Optional[QTextCursor] = None
        self._saved_scroll: int = 0
        self._grace_until: float = 0.0

        self._build_menus()                     # 菜单先建，工具栏要挂上去
        self._build_chrome()                    # 标签栏 + 工具栏 + 编辑区 + 状态栏

        # 页面栈：第 0 页记事本外壳，第 1 页游戏（铺满客户区，覆盖标签栏/工具栏/状态栏）
        self.stack = QStackedLayout(self.central)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.setSpacing(0)
        self.stack.addWidget(self.page)
        self.game = GameWidget(self.central)
        self.stack.addWidget(self.game)                     # PAGE_GAME
        self.typing = TypingWidget(self.central)
        self.stack.addWidget(self.typing)                   # PAGE_TYPE
        self.menu = MenuWidget(self.central)
        self.stack.addWidget(self.menu)                     # PAGE_MENU
        self.snake = SnakeWidget(self.central)
        self.stack.addWidget(self.snake)                    # PAGE_SNAKE
        self.mine = MineWidget(self.central)
        self.stack.addWidget(self.mine)                     # PAGE_MINE
        self.tetris = TetrisWidget(self.central)
        self.stack.addWidget(self.tetris)                   # PAGE_TETRIS
        self.stack.setCurrentIndex(PAGE_NOTEPAD)

        # kind → (页面号, 控件)：加新游戏只要在 GAME_REGISTRY 和这里各补一行
        self._pages: Dict[str, Tuple[int, QWidget]] = {
            "jump": (PAGE_GAME, self.game),
            "type": (PAGE_TYPE, self.typing),
            "snake": (PAGE_SNAKE, self.snake),
            "mine": (PAGE_MINE, self.mine),
            "tetris": (PAGE_TETRIS, self.tetris),
        }

        self._last_kind = "jump"
        self.editor.game_requested.connect(self._open_menu)      # 「开始」→ 先到菜单层
        self.menu.pick_requested.connect(self._enter_game)       # 菜单里选中 → 开一局
        self.menu.closed.connect(self._abort_game)               # ESC → 回记事本
        self.menu.abort_requested.connect(self._abort_game)      # 失焦 → 立刻撤回记事本
        for widget in self._pages.values():
            widget[1].closed.connect(self._abort_game)           # ESC
            widget[1].abort_requested.connect(self._abort_game)  # 失焦 → 立刻撤回记事本
            widget[1].menu_requested.connect(self._back_to_menu)  # 0 → 退回菜单
            widget[1].switch_requested.connect(self._switch_game)  # TAB → 换一款
        self.editor.cursorPositionChanged.connect(self._update_status)
        self.editor.textChanged.connect(self._update_status)

        # Ctrl+Alt+M = 切换：记事本里按下进入，游戏中按下退回
        shortcut = QShortcut(QKeySequence("Ctrl+Alt+M"), self)
        shortcut.activated.connect(self._toggle_game)

        # 配置只用于"记事本设置"外观（自动换行）
        config = load_config()
        wrap = bool(config.get("wrap", True))
        self.wrap_action.setChecked(wrap)
        self._apply_wrap(wrap)

        self._update_status()
        self.editor.setFocus()

    # ---- 外壳组装 ----------------------------------------------------------
    def _build_chrome(self) -> None:
        self.tabs = TabStrip()
        self.tabs.close_requested.connect(self._on_close_tab)
        self.tools = ToolStrip()
        self.status = StatusStrip()
        self._build_toolbar()

        self.page = QWidget()
        column = QVBoxLayout(self.page)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.tabs)
        column.addWidget(self.tools)
        column.addWidget(self.editor, 1)
        column.addWidget(self.status)

    # ---- 菜单 --------------------------------------------------------------
    def _act(self, menu: "QMenu", text: str, slot, shortcut=None) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        menu.addAction(action)
        return action

    def _noop(self) -> None:
        """Win11 里有、但这里不实现的菜单项：点了没反应，但菜单照常弹出。"""

    def _build_menus(self) -> None:
        self.menu_file = QMenu("文件", self)
        self._act(self.menu_file, "新建标签页", self._new_file, QKeySequence("Ctrl+N"))
        self._act(self.menu_file, "新建窗口", self._noop, QKeySequence("Ctrl+Shift+N"))
        self._act(self.menu_file, "打开…", self._open_file, QKeySequence("Ctrl+O"))
        self._act(self.menu_file, "保存", self._save_file, QKeySequence("Ctrl+S"))
        self._act(self.menu_file, "另存为…", self._save_file_as, QKeySequence("Ctrl+Shift+S"))
        self.menu_file.addSeparator()
        self._act(self.menu_file, "页面设置…", self._noop)
        self._act(self.menu_file, "打印…", self._noop, QKeySequence("Ctrl+P"))
        self.menu_file.addSeparator()
        self._act(self.menu_file, "退出", self.close, QKeySequence("Ctrl+Q"))

        self.menu_edit = QMenu("编辑", self)
        self._act(self.menu_edit, "撤销", self.editor.undo, QKeySequence("Ctrl+Z"))
        self._act(self.menu_edit, "重做", self.editor.redo, QKeySequence("Ctrl+Y"))
        self.menu_edit.addSeparator()
        self._act(self.menu_edit, "剪切", self.editor.cut, QKeySequence("Ctrl+X"))
        self._act(self.menu_edit, "复制", self.editor.copy, QKeySequence("Ctrl+C"))
        self._act(self.menu_edit, "粘贴", self.editor.paste, QKeySequence("Ctrl+V"))
        self._act(self.menu_edit, "删除", self._delete_selection, QKeySequence("Del"))
        self.menu_edit.addSeparator()
        self._act(self.menu_edit, "查找…", self._noop, QKeySequence("Ctrl+F"))
        self._act(self.menu_edit, "全选", self.editor.selectAll, QKeySequence("Ctrl+A"))
        self._act(self.menu_edit, "时间/日期", self._insert_datetime, QKeySequence("F5"))

        self.menu_view = QMenu("查看", self)
        self._act(self.menu_view, "放大", lambda: self._zoom(1),
                  QKeySequence(QKeySequence.ZoomIn))
        self._act(self.menu_view, "缩小", lambda: self._zoom(-1),
                  QKeySequence(QKeySequence.ZoomOut))
        self._act(self.menu_view, "恢复默认缩放", self._zoom_reset, QKeySequence("Ctrl+0"))
        self.menu_view.addSeparator()
        self.wrap_action = QAction("自动换行", self)
        self.wrap_action.setCheckable(True)
        self.wrap_action.setChecked(True)
        self.wrap_action.triggered.connect(self._toggle_wrap)
        self.menu_view.addAction(self.wrap_action)
        self.status_action = QAction("状态栏", self)
        self.status_action.setCheckable(True)
        self.status_action.setChecked(True)
        self.status_action.triggered.connect(self._toggle_statusbar)
        self.menu_view.addAction(self.status_action)

    # ---- 工具栏 ------------------------------------------------------------
    def _build_toolbar(self) -> None:
        for text, menu in (
            ("文件", self.menu_file),
            ("编辑", self.menu_edit),
            ("查看", self.menu_view),
        ):
            self.tools.add_menu_button(text, menu)

        self.tools.add_gap(12)

        # 段落样式（H1 ▾）
        style_button = self.tools.add_glyph_button("h1", "段落样式", size=34, icon_size=24)
        style_button.setPopupMode(QToolButton.InstantPopup)
        style_menu = QMenu(style_button)
        for name in ("正文", "标题 1", "标题 2", "标题 3"):
            action = style_menu.addAction(name)
            action.triggered.connect(lambda _checked=False, n=name: self._apply_style(n))
        style_button.setMenu(style_menu)

        self.tools.add_glyph_button("bullet", "项目符号")

        bold_font = QFont("Segoe UI")
        bold_font.setPixelSize(14)
        bold_font.setBold(True)
        italic_font = QFont("Segoe UI")
        italic_font.setPixelSize(14)
        italic_font.setItalic(True)
        strike_font = QFont("Segoe UI")
        strike_font.setPixelSize(14)
        strike_font.setStrikeOut(True)

        self.tools.add_text_button("B", "加粗", bold_font).clicked.connect(self._toggle_bold)
        self.tools.add_text_button("I", "斜体", italic_font).clicked.connect(self._toggle_italic)
        self.tools.add_text_button("S", "删除线", strike_font).clicked.connect(self._toggle_strike)

        self.tools.add_glyph_button("link", "插入链接")
        self.tools.add_glyph_button("more", "更多")

        self.tools.add_stretch()

        self.tools.add_glyph_button("pen", "绘图")
        gear = self.tools.add_glyph_button("gear", "设置")
        gear.clicked.connect(self._open_settings)

    # ---- 状态栏 ------------------------------------------------------------
    def _update_status(self) -> None:
        cursor = self.editor.textCursor()
        line = cursor.blockNumber() + 1
        column = cursor.positionInBlock() + 1
        body = self.editor.toPlainText().replace("\r", "").replace("\n", "")
        self.status.set_segment(0, "行 %d，列 %d" % (line, column))
        self.status.set_segment(1, "%d 个字符" % len(body))
        self.status.set_segment(2, "纯文本")
        self.status.set_segment(3, "%d%%" % (100 + self._zoom_steps * 10))
        self.status.set_segment(4, "Windows (CRLF)")
        self.status.set_segment(5, "UTF-8")

    # ---- 菜单槽 ------------------------------------------------------------
    def _new_file(self) -> None:
        self.editor.clear()
        self._update_status()

    def _open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "打开", "", "文本文档 (*.txt);;所有文件 (*.*)"
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fp:
                self.editor.setPlainText(fp.read())
        except OSError as exc:
            QMessageBox.warning(self, "打开失败", str(exc))

    def _save_file(self) -> None:
        if self._current_path is None:
            self._save_file_as()
            return
        self._write_to(self._current_path)

    def _save_file_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "另存为", "无标题.txt", "文本文档 (*.txt);;所有文件 (*.*)"
        )
        if not path:
            return
        self._current_path = Path(path)
        self._write_to(self._current_path)

    def _write_to(self, path: Path) -> None:
        try:
            with open(path, "w", encoding="utf-8") as fp:
                fp.write(self.editor.toPlainText())
        except OSError as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def _delete_selection(self) -> None:
        cursor = self.editor.textCursor()
        if cursor.hasSelection():
            cursor.removeSelectedText()
        else:
            cursor.deleteChar()          # 无选区时删除光标后一个字符（同记事本）
        self.editor.setTextCursor(cursor)

    def _insert_datetime(self) -> None:
        self.editor.insertPlainText(time.strftime("%H:%M %Y-%m-%d"))

    def _toggle_wrap(self, checked: bool) -> None:
        self._apply_wrap(checked)
        config = load_config()
        config["wrap"] = bool(checked)
        save_config(config)

    def _apply_wrap(self, checked: bool) -> None:
        self.editor.setLineWrapMode(QTextEdit.WidgetWidth if checked else QTextEdit.NoWrap)

    def _toggle_statusbar(self, checked: bool) -> None:
        self.status.setVisible(checked)

    # ---- 缩放 / 富文本格式 ------------------------------------------------
    def _zoom(self, delta: int) -> None:
        self._zoom_steps = max(-7, min(30, self._zoom_steps + delta))
        self._apply_zoom()

    def _zoom_reset(self) -> None:
        self._zoom_steps = 0
        self._apply_zoom()

    def _apply_zoom(self) -> None:
        """缩放 = 改文档基准字号，已有文字一起重排（和记事本一致）。"""
        pixel_size = max(6, int(round(15 * (100 + self._zoom_steps * 10) / 100.0)))
        font = self.editor.font()
        font.setPixelSize(pixel_size)
        self.editor.setFont(font)
        self.editor.document().setDefaultFont(font)
        self._update_status()

    def _merge_format(self, char_format: QTextCharFormat) -> None:
        """把格式合并到当前选区（无选区则作用于光标后续输入）。"""
        self.editor.mergeCurrentCharFormat(char_format)
        self.editor.setFocus(Qt.OtherFocusReason)

    def _toggle_bold(self) -> None:
        fmt = QTextCharFormat()
        bold = self.editor.fontWeight() > QFont.Normal
        fmt.setFontWeight(QFont.Normal if bold else QFont.Bold)
        self._merge_format(fmt)

    def _toggle_italic(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontItalic(not self.editor.fontItalic())
        self._merge_format(fmt)

    def _toggle_strike(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontStrikeOut(not self.editor.currentCharFormat().fontStrikeOut())
        self._merge_format(fmt)

    def _apply_style(self, name: str) -> None:
        """H1 菜单：正文 / 标题 1 / 标题 2 / 标题 3，改变字号（标题同时加粗）。"""
        sizes = {"正文": 15, "标题 1": 26, "标题 2": 21, "标题 3": 17}
        fmt = QTextCharFormat()
        # QTextCharFormat 没有 setFontPixelSize：像素字号必须走 FontPixelSize 属性。
        # 之前直接调 setFontPixelSize 会抛 AttributeError，H1/H2/H3 点了没反应。
        fmt.setProperty(QTextFormat.Property.FontPixelSize, sizes.get(name, 15))
        fmt.setFontWeight(QFont.Bold if name != "正文" else QFont.Normal)
        self._merge_format(fmt)

    # ---- 标签 / 设置 -------------------------------------------------------
    def _on_close_tab(self) -> None:
        """点标签页的 ✕：弹"是否保存"风格的询问，但绝不真的关掉标签页。"""
        box = QMessageBox(self)
        box.setWindowTitle("记事本")
        box.setIcon(QMessageBox.Question)
        box.setText("是否要将更改保存到 无标题？")
        save_btn = box.addButton("保存", QMessageBox.AcceptRole)
        box.addButton("不保存", QMessageBox.RejectRole)
        box.addButton("取消", QMessageBox.DestructiveRole)
        box.exec()
        if box.clickedButton() is save_btn:
            self._save_file()

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.editor.font(), self.wrap_action.isChecked(), self)
        if dialog.exec() != QDialog.Accepted:
            return
        font = self.editor.font()
        font.setFamily(dialog.font_box.currentText())
        font.setPixelSize(int(dialog.size_box.value()))
        self.editor.setFont(font)
        self.editor.document().setDefaultFont(font)
        self._zoom_steps = max(-7, min(30, int(round((int(dialog.size_box.value()) / 15.0 - 1.0) * 10))))
        wrap = bool(dialog.wrap_box.isChecked())
        self.wrap_action.setChecked(wrap)
        self._apply_wrap(wrap)
        if dialog.theme_box.currentText() == "深色":
            self.editor.setStyleSheet(
                "QTextEdit{background:#1e1e1e;color:#f0f0f0;border:none;"
                "selection-background-color:#264f78;selection-color:#ffffff;}"
            )
        else:
            self.editor.setStyleSheet(
                "QTextEdit{background:#ffffff;color:#111111;border:none;"
                "selection-background-color:#3399ff;selection-color:#ffffff;}"
            )
        self._update_status()

    # ---- 游戏进出 ----------------------------------------------------------
    def _toggle_game(self) -> None:
        """Ctrl+Alt+M：记事本里按下进菜单，游戏中按下立刻退回记事本。"""
        if self._active_page() is not None:
            self._abort_game()
        else:
            self._open_menu(self._last_kind)

    def _active_page(self) -> Optional[QWidget]:
        """当前显示的游戏层页面（任意游戏 / 菜单）；在记事本时返回 None。"""
        index = self.stack.currentIndex()
        for page, widget in self._pages.values():
            if index == page:
                return widget
        if index == PAGE_MENU:
            return self.menu
        return None

    def _active_game(self) -> Optional[QWidget]:
        """兼容旧名字：游戏层的当前页面。"""
        return self._active_page()

    def _snapshot_notepad(self) -> None:
        """进游戏层前给记事本拍快照：退出时一字不差地还原。"""
        self._saved_cursor = self.editor.textCursor()
        self._saved_scroll = self.editor.verticalScrollBar().value()
        self._grace_until = time.perf_counter() + 0.12

    def _open_menu(self, kind: str = "jump") -> None:
        """「开始」触发词 → 先到菜单层（快照只拍这一次）。"""
        if self.stack.currentIndex() not in IN_GAME_PAGES:
            self._snapshot_notepad()
        self._last_kind = kind if kind in GAME_KINDS else GAME_KINDS[0]
        self.stack.setCurrentIndex(PAGE_MENU)
        self.menu.start_session(self._last_kind)

    def _launch(self, kind: str) -> None:
        """按 kind 切到对应游戏页并开始一局（页面映射见 self._pages）。"""
        page, widget = self._pages[kind]
        self.stack.setCurrentIndex(page)
        widget.start_session()

    def _enter_game(self, kind: str = "jump") -> None:
        """菜单里选中（或外部直接调用）→ 直接开一局。"""
        index = self.stack.currentIndex()
        if index in GAME_PAGES:
            return                          # 已经在玩，重复调用直接忽略
        if index == PAGE_NOTEPAD:
            self._snapshot_notepad()
        self._last_kind = kind if kind in GAME_KINDS else GAME_KINDS[0]
        self._grace_until = time.perf_counter() + 0.12
        self.menu.stop_session()
        self._launch(self._last_kind)

    def _back_to_menu(self) -> None:
        """游戏里按 0 → 停表、清场，退回菜单层（记事本快照保留）。"""
        if self.stack.currentIndex() not in GAME_PAGES:
            return
        widget = self._active_page()
        if widget is not None:
            widget.stop_session()
            widget.reset_session()
        self._grace_until = time.perf_counter() + 0.12
        self.stack.setCurrentIndex(PAGE_MENU)
        self.menu.start_session(self._last_kind)

    def _switch_game(self) -> None:
        """游戏内按 TAB：在几款游戏之间直接换一圈（不经过菜单）。"""
        if self.stack.currentIndex() not in GAME_PAGES:
            return
        old = self._active_page()
        if old is not None:
            old.stop_session()
            old.reset_session()
        try:
            nxt = (GAME_KINDS.index(self._last_kind) + 1) % len(GAME_KINDS)
        except ValueError:
            nxt = 0
        self._last_kind = GAME_KINDS[nxt]
        self._grace_until = time.perf_counter() + 0.12
        self._launch(self._last_kind)

    def _abort_game(self) -> None:
        """立刻撤掉游戏层（≤100ms、无动画）：停表 → 状态回 READY → 切回记事本 → 还原现场。"""
        widget = self._active_page()
        if widget is None:
            return
        widget.stop_session()
        widget.reset_session()             # 清障碍 / 分数 / 夜间标记，仅保留最高分
        self.stack.setCurrentIndex(PAGE_NOTEPAD)

        if self._saved_cursor is not None:
            self.editor.setTextCursor(self._saved_cursor)
            self._saved_cursor = None
        self.editor.verticalScrollBar().setValue(self._saved_scroll)
        self.editor.setFocus(Qt.OtherFocusReason)

    # 兼容旧名字（ESC 路径与外部调用）
    def _leave_game(self) -> None:
        self._abort_game()

    def changeEvent(self, event) -> None:  # noqa: N802
        """窗口失活 / 最小化 → 立刻伪装回记事本（可能早于 focusOut 派发）。"""
        super().changeEvent(event)
        if event.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            if self.stack.currentIndex() in IN_GAME_PAGES and time.perf_counter() >= self._grace_until:
                if not self.isActiveWindow() or self.isMinimized():
                    self._abort_game()


# =============================================================================
# 6. 自测
# =============================================================================

def widget_texts(root: QWidget) -> List[str]:
    """递归收集一个窗口里所有可见文案（QWidget / QAction / QMenu），供零泄露自测使用。"""
    texts: List[str] = []

    for widget in [root] + root.findChildren(QWidget):
        for getter in ("windowTitle", "toolTip", "accessibleName", "accessibleDescription"):
            try:
                value = getattr(widget, getter)()
            except Exception:  # noqa: BLE001 个别控件没有该接口
                continue
            if value:
                texts.append(value)
        if isinstance(widget, (QToolButton, QLabel)):
            if widget.text():
                texts.append(widget.text())

    for action in root.findChildren(QAction):
        if action.text():
            texts.append(action.text())
        if action.toolTip():
            texts.append(action.toolTip())

    for menu in root.findChildren(QMenu):
        if menu.title():
            texts.append(menu.title())
        for action in menu.actions():
            if action.text():
                texts.append(action.text())
            if action.toolTip():
                texts.append(action.toolTip())
    return texts


def _check(results: List[Tuple[str, bool]], name: str, ok: bool) -> None:
    results.append((name, bool(ok)))
    print("[%s] %s" % ("PASS" if ok else "FAIL", name))


def run_selftest() -> int:
    """不显示窗口的纯逻辑自检，全部通过返回 0。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    results: List[Tuple[str, bool]] = []

    # 1. 触发词识别
    cases = [("开始", True), ("开始游戏", True), (" 开始 ", True), ("开会", False)]
    ok = all(is_trigger_text(text) == expect for text, expect in cases)
    _check(results, "触发词识别（开始/开始游戏/ 开始 /开会）", ok)

    # 2. 精灵数据合法性
    ok = True
    detail = []
    for name, sprite in SPRITES.items():
        if not sprite:
            ok = False
            detail.append(name + ":empty")
            continue
        widths = {len(row) for row in sprite}
        if len(widths) != 1:
            ok = False
            detail.append(name + ":ragged")
        if any(len(row.strip()) == 0 for row in sprite):
            ok = False
            detail.append(name + ":blankrow")
        kinds = {ch for row in sprite for ch in row if ch != " "}
        if len(kinds) < 5:
            ok = False
            detail.append("%s:kinds%d" % (name, len(kinds)))
    _check(results, "精灵数据合法（等长/非空/字符种类≥5）%s" % (" ".join(detail)), ok)

    # 3. 全局字符集
    _check(results, "全局字符集种类数 ≥ 30（实际 %d）" % len(set(CHARSET)), len(set(CHARSET)) >= 30)

    # 4. 碰撞检测
    a = (0.0, 0.0, 10.0, 10.0)
    b = (5.0, 5.0, 15.0, 15.0)
    c = (20.0, 20.0, 30.0, 30.0)
    d = (10.0, 0.0, 20.0, 10.0)   # 仅边界相接，不算相交
    ok = aabb_overlap(a, b) and not aabb_overlap(a, c) and not aabb_overlap(a, d)
    _check(results, "AABB 碰撞检测", ok)

    # 5. 网格渲染（offscreen）
    ok = False
    try:
        app = ensure_qapp()
        widget = GameWidget()
        widget.resize(800, 600)
        widget.sync_grid()
        widget.state = STATE_RUNNING
        for _ in range(6):
            widget._step()
        image = widget.render_to_image(800, 600)
        ok = (not image.isNull()) and widget.cols > 10 and widget.rows > 5
        widget.deleteLater()
    except Exception as exc:  # noqa: BLE001 自测需要兜底
        print("    渲染异常：%r" % (exc,))
        ok = False
    _check(results, "网格渲染一帧无异常（800×600 offscreen）", ok)

    # 6. 配置读写 + 键名伪装（C 条）：只用 {"scrollPos": 123} 往返
    ok = False
    tmp_dir = None
    try:
        tmp_dir = Path(tempfile.mkdtemp())
        tmp = tmp_dir / "config.json"
        ensure_config(tmp)
        save_config({"scrollPos": 123}, tmp)
        back = load_config(tmp)
        keys = set(back.keys())
        banned = ("hi", "score", "game", "dino", "jump", "run")
        no_leak = all(word not in key.lower() for key in keys for word in banned)
        ok = (
            read_high_score(tmp) == 123
            and keys == set(CONFIG_DEFAULTS)
            and no_leak
            and back.get("font") == CONFIG_FONT
            and int(back.get("size", 0)) == CONFIG_SIZE
            and isinstance(back.get("wrap"), bool)
        )
        write_high_score(123, tmp)
        ok = ok and read_high_score(tmp) == 123
    except Exception as exc:  # noqa: BLE001
        print("    配置读写异常：%r" % (exc,))
        ok = False
    _check(results, "配置读写：scrollPos=123 往返、落盘键集=={%s}" % ",".join(sorted(CONFIG_DEFAULTS)), ok)

    # 7. 隐形触发器建立（B 条：选区正确 + 零格式痕迹）
    ok = False
    try:
        app = ensure_qapp()
        edit = NotepadEdit()
        edit.setPlainText(DEFAULT_TEXT + "\n开始")
        last = edit.document().blockCount() - 1
        edit._set_trigger_block(last)
        tcur = edit._trigger_cursor
        start = tcur.selectionStart() if tcur is not None else -1
        end = tcur.selectionEnd() if tcur is not None else -2

        def char_format_at(pos: int, length: int = 1):
            cur = QTextCursor(edit.document())
            cur.setPosition(pos)
            cur.setPosition(pos + length, QTextCursor.KeepAnchor)
            return cur.charFormat()

        fmt_trigger = char_format_at(start, end - start)
        fmt_normal = char_format_at(0, 1)      # 普通正文的文字格式
        ok = (
            edit.has_trigger()
            and end - start == len("开始")
            and fmt_trigger.properties() == fmt_normal.properties()
            and not fmt_trigger.isAnchor()
            and fmt_trigger.anchorHref() == ""
            and not fmt_trigger.fontUnderline()
            and fmt_trigger.underlineStyle() == fmt_normal.underlineStyle()
            and edit.viewport().cursor().shape() == Qt.IBeamCursor
            and edit.toolTip() == ""
            and not edit.accessibleName()
            and not edit.accessibleDescription()
        )
        edit.deleteLater()
    except Exception as exc:  # noqa: BLE001
        print("    触发器异常：%r" % (exc,))
        ok = False
    _check(results, "隐形触发选区正确且零格式痕迹（无 charFormat/锚点/tooltip/手形光标）", ok)

    # 7b. 隐形按钮稳定性：多个触发词各自独立；触发词前后被追加内容时按钮贴住触发词
    ok = False
    try:
        from PySide6.QtTest import QTest

        app = ensure_qapp()
        edit = NotepadEdit()
        edit.resize(900, 400)
        edit.show()
        edit.setPlainText("")
        cursor = edit.textCursor()
        cursor.movePosition(QTextCursor.End)
        edit.setTextCursor(cursor)
        for _ in range(2):
            edit.textCursor().insertText("开始")
            QTest.keyClick(edit, Qt.Key_Return)
            app.processEvents()
        double_hit = edit._hit_trigger(0) and edit._hit_trigger(3) and len(edit._valid_triggers()) == 2

        # 文档最开头插入 60 字：两处触发词整体右移，按钮必须跟着走
        lead = QTextCursor(edit.document())
        lead.setPosition(0)
        lead.insertText("前置" * 30)
        app.processEvents()
        moved = edit._hit_trigger(60) and not edit._hit_trigger(0)

        # 在触发词所在行的行首追加内容：按钮继续贴在触发词上，既不失效也不漂移
        inside = QTextCursor(edit.document())
        inside.setPosition(60)
        inside.insertText("批注")
        app.processEvents()
        line_hit = edit._hit_trigger(62) and not edit._hit_trigger(60)

        ok = double_hit and moved and line_hit
        edit.deleteLater()
    except Exception as exc:  # noqa: BLE001
        print("    隐形按钮稳定性异常：%r" % (exc,))
        ok = False
    _check(results, "隐形按钮稳定性（双触发词独立 + 前后追加内容后仍精准命中）", ok)

    # 8. A 条：失焦必须请求"立刻撤回记事本"（而不是留在游戏页）
    ok = False
    try:
        from PySide6.QtGui import QFocusEvent

        widget = GameWidget()
        widget.resize(600, 400)
        fired: List[int] = []
        widget.abort_requested.connect(lambda: fired.append(1))
        widget._grace_until = 0.0            # 跳过刚进入时的宽限期
        widget.focusOutEvent(QFocusEvent(QEvent.FocusOut))
        ok = len(fired) == 1
        widget.deleteLater()
    except Exception as exc:  # noqa: BLE001
        print("    失焦撤回异常：%r" % (exc,))
        ok = False
    _check(results, "失焦即请求撤回记事本（abort_requested 信号）", ok)

    # 9. 零泄露：标题精确匹配 + 全窗口文案黑名单 + 标题不随正文变化
    hits: List[str] = []
    scanned = [0]
    ok = False
    try:
        app = ensure_qapp()
        window = MainWindow()
        window.resize(900, 640)
        window.show()
        for _ in range(6):
            app.processEvents()

        ban = ("正事", "摸鱼", "恐龙", "跳一跳", "dino", "game", BUILD_NAME)
        title = window.windowTitle()
        if title != APP_TITLE:
            hits.append("windowTitle=%r" % title)

        display_name = QApplication.applicationDisplayName() or ""
        if display_name not in ("", APP_NAME):
            hits.append("applicationDisplayName=%r" % display_name)

        texts: List[str] = [title, display_name, ABOUT_HTML]
        texts.extend(widget_texts(window))        # 递归 QWidget + QAction + QMenu
        texts.extend(window.status.texts())
        scanned[0] = len(texts)

        for text in texts:
            lowered = text.lower()
            for word in ban:
                if word.lower() in lowered:
                    hits.append("%s<- %r" % (word, text[:40]))

        # 标题不得由正文推导
        window.editor.setPlainText("内容甲\n内容乙：换掉正文看看标题会不会跟着变")
        app.processEvents()
        if window.windowTitle() != APP_TITLE:
            hits.append("title-follows-text=%r" % window.windowTitle())

        ok = not hits
        window.game.deleteLater()
        window.editor.deleteLater()
        window.deleteLater()
    except Exception as exc:  # noqa: BLE001
        print("    零泄露检查异常：%r" % (exc,))
        hits.append(repr(exc))
        ok = False
    _check(
        results,
        "零泄露（windowTitle==%r，%d 个界面字符串过黑名单%s）"
        % (APP_TITLE, scanned[0], "" if ok else "，命中：" + " / ".join(hits[:4])),
        ok,
    )

    # 10. G 条 + A 条：_abort_game 后回到记事本页、停表、状态回 READY、现场还原
    ok = False
    try:
        app = ensure_qapp()
        window = MainWindow()
        window.resize(900, 640)
        window.show()
        for _ in range(5):
            app.processEvents()
        editor = window.editor
        cursor = editor.textCursor()
        cursor.setPosition(18)               # 任意一个非 0 位置
        editor.setTextCursor(cursor)
        text_before = editor.toPlainText()
        pos_before = editor.textCursor().position()
        scroll_before = editor.verticalScrollBar().value()

        window._open_menu()
        for _ in range(5):
            app.processEvents()
        in_menu = window.stack.currentIndex() == PAGE_MENU and window.menu._blink_timer.isActive()

        window._enter_game("jump")           # 相当于在菜单里选中第一款
        for _ in range(5):
            app.processEvents()
        in_game = window.stack.currentIndex() == PAGE_GAME and window.game._timer.isActive()

        window._back_to_menu()               # 游戏里按 0
        for _ in range(5):
            app.processEvents()
        back_menu = window.stack.currentIndex() == PAGE_MENU and not window.game._timer.isActive()

        window._abort_game()
        for _ in range(5):
            app.processEvents()

        ok = (
            in_menu
            and in_game
            and back_menu
            and window.stack.currentIndex() == PAGE_NOTEPAD
            and not window.game._timer.isActive()
            and not window.menu._blink_timer.isActive()
            and window.game.state == STATE_READY
            and window.game.score == 0.0
            and editor.toPlainText() == text_before
            and editor.textCursor().position() == pos_before
            and editor.verticalScrollBar().value() == scroll_before
            and editor.hasFocus()
        )
        window.game.deleteLater()
        window.editor.deleteLater()
        window.deleteLater()
    except Exception as exc:  # noqa: BLE001
        print("    失效中止/还原异常：%r" % (exc,))
        ok = False
    _check(results, "失焦中止：stackIndex 回 0、timer 停、状态回 READY、正文/光标/滚动还原", ok)

    # 11. 菜单层：↑↓ 选择（可循环）、回车开局、0 回菜单、点击热区、ESC 退出
    ok = False
    try:
        from PySide6.QtTest import QTest

        app = ensure_qapp()
        window = MainWindow()
        window.resize(900, 640)
        window.show()
        for _ in range(5):
            app.processEvents()

        window._open_menu()
        for _ in range(5):
            app.processEvents()
        menu = window.menu
        picked: List[str] = []
        menu.pick_requested.connect(picked.append)

        opened = window.stack.currentIndex() == PAGE_MENU and menu.index == 0

        QTest.keyClick(menu, Qt.Key_Down)
        down1 = menu.index == 1
        for _ in range(len(GAME_REGISTRY) - 1):     # 继续按到底，再一下应循环回第一项
            QTest.keyClick(menu, Qt.Key_Down)
        wrapped = menu.index == 0
        QTest.keyClick(menu, Qt.Key_Up)             # 顶上再按 ↑ → 循环到最后一项
        up_wrap = menu.index == len(GAME_REGISTRY) - 1

        first_page, first_widget = window._pages[GAME_KINDS[menu.index]]
        QTest.keyClick(menu, Qt.Key_Return)        # 回车确认 → 进对应游戏
        for _ in range(5):
            app.processEvents()
        entered = window.stack.currentIndex() == first_page and first_widget._timer.isActive()

        # 关键回归：真人是玩了一会儿才按 0 的，进场宽限期早已过去。
        # stop_session() 里的 clearFocus 会造成"假失焦"，必须被吃掉，否则直接跳回记事本。
        first_widget._grace_until = 0.0
        QTest.keyClick(first_widget, Qt.Key_0)     # 游戏里按 0 → 回菜单
        for _ in range(5):
            app.processEvents()
        back = (
            window.stack.currentIndex() == PAGE_MENU
            and not first_widget._timer.isActive()
            and menu.index == len(GAME_REGISTRY) - 1
        )

        menu.render_to_image(900, 640)              # 触发一次排版，生成点击热区
        hit_ok = menu._index_at(menu._hit[0].center()) == 0 and len(menu._hit) == len(GAME_REGISTRY)

        target = menu._hit[len(GAME_REGISTRY) - 1].center()
        QTest.mouseClick(menu, Qt.LeftButton, Qt.NoModifier, target)   # 鼠标点最后一项
        for _ in range(5):
            app.processEvents()
        want_kind = GAME_KINDS[-1]
        want_page, want_widget = window._pages[want_kind]
        clicked = picked[-1] == want_kind and window.stack.currentIndex() == want_page

        QTest.keyClick(want_widget, Qt.Key_0)
        for _ in range(5):
            app.processEvents()
        QTest.keyClick(window.menu, Qt.Key_Escape)  # ESC → 整个退出游戏
        for _ in range(5):
            app.processEvents()
        exited = (
            window.stack.currentIndex() == PAGE_NOTEPAD
            and not window.menu._blink_timer.isActive()
            and window.editor.hasFocus()
        )

        ok = opened and down1 and wrapped and up_wrap and entered and back and hit_ok and clicked and exited
        if not ok:
            print(
                "    菜单层明细：open=%s down=%s wrap=%s up_wrap=%s enter=%s back=%s hit=%s click=%s esc=%s"
                % (opened, down1, wrapped, up_wrap, entered, back, hit_ok, clicked, exited)
            )
        window.game.deleteLater()
        window.editor.deleteLater()
        window.deleteLater()
    except Exception:  # noqa: BLE001
        print("    菜单层异常：%s" % traceback.format_exc().splitlines()[-1])
        ok = False
    _check(results, "菜单层：↑↓ 循环选择 / 回车进游戏 / 0 回菜单 / 点击热区 / ESC 退出", ok)

    # 12. 贪吃蛇 / 扫雷 规则
    ok = False
    try:
        app = ensure_qapp()

        # --- 贪吃蛇：吃食物变长、撞墙结束 ---
        snake = SnakeWidget()
        snake.resize(900, 640)
        snake.sync_grid()
        snake.start_session()
        snake._begin()
        len_before = len(snake.cells)
        hx, hy = int(snake.cells[0][0]), int(snake.cells[0][1])
        snake.food = (hx + 1, hy)               # 食物摆在蛇头正前方
        snake._advance()
        grew = len(snake.cells) == len_before + 1 and snake.score == SNAKE_FOOD_SCORE
        snake.dir = (0, 1)                       # 一路向下撞墙
        for _ in range(snake.board_h + 2):
            snake.pending = []
            snake._advance()
        wall_dead = snake.state == STATE_OVER
        snake.stop_session()
        snake.deleteLater()

        # --- 扫雷：首点安全、插旗、踩雷、翻完获胜 ---
        mine = MineWidget()
        mine.resize(900, 640)
        mine.sync_grid()
        mine.start_session()
        mine._begin()
        mine._reveal(5, 5)
        first_safe = (mine.board[5][5]["open"] and not mine.board[5][5]["mine"]
                      and mine.opened > 0
                      and sum(1 for row in mine.board for c in row if c["mine"]) == MINE_COUNT)
        flag_x, flag_y = next((x, y) for y in range(MINE_H) for x in range(MINE_W)
                              if not mine.board[y][x]["open"])
        mine._toggle_flag(flag_x, flag_y)
        flag_ok = mine.flags == 1 and bool(mine.board[flag_y][flag_x]["flag"])

        mine.reset_session()
        mine.state = STATE_RUNNING
        mine._place_mines(0, 0)
        boom_x, boom_y = next((x, y) for y in range(MINE_H) for x in range(MINE_W)
                              if mine.board[y][x]["mine"])
        mine._reveal(boom_x, boom_y)
        boom_ok = mine.state == STATE_OVER and not mine.won and bool(mine.board[boom_y][boom_x]["boom"])

        mine.reset_session()
        mine.state = STATE_RUNNING
        mine._place_mines(0, 0)
        for y in range(MINE_H):
            for x in range(MINE_W):
                if not mine.board[y][x]["mine"]:
                    mine._reveal(x, y)
        win_ok = (mine.state == STATE_OVER and mine.won
                  and mine.opened == MINE_W * MINE_H - MINE_COUNT)

        mine.stop_session()
        mine.deleteLater()

        ok = grew and wall_dead and first_safe and flag_ok and boom_ok and win_ok
        if not ok:
            print("    新游戏明细：蛇吃=%s 撞墙=%s 首点安全=%s 插旗=%s 踩雷=%s 通关=%s"
                  % (grew, wall_dead, first_safe, flag_ok, boom_ok, win_ok))
    except Exception:  # noqa: BLE001
        print("    新游戏异常：%s" % traceback.format_exc().splitlines()[-1])
        ok = False
    _check(results, "贪吃蛇（吃食物变长 / 撞墙结束）与扫雷（首点安全 / 插旗 / 踩雷 / 通关）", ok)

    # 13. 俄罗斯方块：构造即能画 / 硬降 / 消行计分 / 贴墙旋转 / 立体字形
    ok = False
    try:
        app = ensure_qapp()

        tet = TetrisWidget()
        tet.resize(900, 640)
        tet.sync_grid()
        grid = [[" "] * tet.cols for _ in range(tet.rows)]
        inv = [[False] * tet.cols for _ in range(tet.rows)]
        tet._draw(grid, inv)                     # READY 画面必须不炸（曾经 IndexError）
        ready_paint = any(ch != " " for row in grid for ch in row)

        tet.start_session()
        tet._begin()
        tet._hard_drop()
        dropped = sum(1 for row in tet.board for c in row if c) >= 4 and tet.state == STATE_RUNNING

        # 贴左墙旋转不越界（踢墙）
        tet.piece, tet.rot, tet.px, tet.py = "I", 0, 0, 0
        tet._rotate()
        cells = tet._piece_cells()
        kick_ok = all(0 <= x < TETRIS_W and 0 <= y < TETRIS_H for x, y in cells)

        # 消行计分：底行只缺两格，落一个 O 补齐 → 消 1 行，分数 = 100 × (档位+1)
        tet.level = 1
        tet._new_game()
        tet.state = STATE_RUNNING
        for x in range(TETRIS_W):
            tet.board[TETRIS_H - 1][x] = x not in (0, 1)
        tet.piece, tet.rot, tet.px, tet.py = "O", 0, 0, TETRIS_H - 2
        before_score = tet.score
        tet._lock()
        clear_ok = (tet.lines == 1 and tet.score - before_score == 100 * (tet.level + 1)
                    and not any(all(row) for row in tet.board))

        # 立体字形：内部实心、上下切面、左右收窄
        glyph_ok = (
            tet._glyph(True, True, True, True) == "███"
            and tet._glyph(False, True, True, True) == "█▄█"
            and tet._glyph(True, False, True, True) == "█▀█"
            and tet._glyph(True, True, False, True) == "▐██"
            and tet._glyph(True, True, True, False) == "██▌"
        )

        # 画一帧运行中的画面，确认方块与信息板都刻进网格了
        grid = [[" "] * tet.cols for _ in range(tet.rows)]
        inv = [[False] * tet.cols for _ in range(tet.rows)]
        tet.piece, tet.rot, tet.px, tet.py = "T", 0, 3, 2
        tet._draw(grid, inv)
        text = "".join("".join(row) for row in grid).replace(" ", "")
        run_paint = "分数" in text and "下一个" in text and any(ch in text for ch in "▐▌▄▀")

        tet.stop_session()
        tet.deleteLater()

        ok = ready_paint and dropped and kick_ok and clear_ok and glyph_ok and run_paint
        if not ok:
            print("    方块明细：READY绘制=%s 硬降=%s 踢墙=%s 消行计分=%s 字形=%s 运行绘制=%s"
                  % (ready_paint, dropped, kick_ok, clear_ok, glyph_ok, run_paint))
    except Exception:  # noqa: BLE001
        print("    方块异常：%s" % traceback.format_exc().splitlines()[-1])
        ok = False
    _check(results, "俄罗斯方块（构造即绘 / 硬降 / 消行计分 / 贴墙旋转 / 立体字形）", ok)

    if tmp_dir is not None:
        try:
            for leftover in tmp_dir.iterdir():
                leftover.unlink()
            tmp_dir.rmdir()
        except OSError:
            pass

    failed = [name for name, flag in results if not flag]
    total = len(results)
    print("---- 自测结果：%d/%d 通过 ----" % (total - len(failed), total))
    if failed:
        print("失败项：%s" % "；".join(failed))
        return 1
    return 0


# =============================================================================
# 7. 入口
# =============================================================================

def _set_app_user_model_id() -> None:
    """让 Windows 任务栏使用本程序图标，而不是 python.exe 的图标。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ZhengShiBen.Notepad.1"
        )
    except Exception:  # noqa: BLE001 纯锦上添花，失败不影响运行
        pass


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv if argv is None else argv)
    if "--selftest" in args:
        return run_selftest()

    _set_app_user_model_id()
    ensure_icon()
    ensure_config()      # 首次运行生成一份"记事本设置"外观的 config.json

    app = QApplication(args)
    configure_application(app)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
