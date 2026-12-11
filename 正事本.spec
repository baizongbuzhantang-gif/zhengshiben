# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置 —— 单文件、无控制台窗口。

进程层伪装：文件名沿用「正事本.exe」（用户自己起的名字），但 exe 的版本资源
（任务管理器「描述」列）写的是「记事本」，见 version.txt。
"""

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    # icon.ico 一并打包，onefile 运行时可从 _MEIPASS 取到
    datas=[('icon.ico', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'unittest', 'pydoc', 'doctest'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='正事本',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # 无控制台黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='icon.ico',        # 可执行文件图标
    version='version.txt',  # 版本资源：FileDescription/ProductName = 记事本
)
