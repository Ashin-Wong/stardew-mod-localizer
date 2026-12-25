@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   星露谷 Mod 汉化 - 第 2 步：装进游戏
echo ============================================
echo.
if "%~1"=="" (
    python "%~dp0一键汉化.py" 安装
) else (
    python "%~dp0一键汉化.py" 安装 "%~1"
)
echo.
pause
