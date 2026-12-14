@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist logs mkdir logs
".venv\Scripts\python.exe" "scripts\sync_from_mail.py" %* >> "logs\sync_console.log" 2>&1
exit /b %errorlevel%
