@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 todo日程表 ...
start "" http://127.0.0.1:5000
python app.py
pause
