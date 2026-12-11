@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] 正在打包，请稍候（约 1~2 分钟）...
python -m PyInstaller --clean --noconfirm 正事本.spec
if errorlevel 1 goto fail
echo.
echo [2/2] 打包完成：%~dp0dist\正事本.exe
pause
exit /b 0
:fail
echo.
echo 打包失败，请查看上面的报错信息。
pause
exit /b 1
