@echo off
chcp 65001 >nul
cd /d "%~dp0"
python "%~dp0一键汉化.py" 体检
echo.
pause
