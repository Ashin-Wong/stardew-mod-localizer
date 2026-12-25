@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   星露谷 Mod 汉化 - 第 1 步：扫描 + 生成清单
echo ============================================
echo.
if "%~1"=="" (
    python "%~dp0一键汉化.py" 准备
) else (
    python "%~dp0一键汉化.py" 准备 "%~1"
)
echo.
pause
