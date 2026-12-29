@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 todo日程表.exe ...
python scripts/build_exe.py
pause
