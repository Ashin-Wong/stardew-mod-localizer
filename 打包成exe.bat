@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo  打包成 exe（只在你自己机器上做一次，产物给别人用就不用装 Python）
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [x] 没找到 python。先装 Python 3.10+ 并勾上 Add to PATH，再双击本文件。
    pause
    exit /b 1
)

echo [1/2] 安装 / 更新 PyInstaller ...
python -m pip install --disable-pip-version-check -q --upgrade pyinstaller
if errorlevel 1 (
    echo [x] 装不上 PyInstaller，检查网络或换成国内镜像重试。
    pause
    exit /b 1
)

echo [2/2] 开始打包，大约 1 分钟 ...
python -m PyInstaller --onefile --console --noconfirm --clean ^
    --name "星露谷Mod汉化" ^
    --add-data "%~dp0汉化流水线.py;." ^
    --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0" ^
    "%~dp0一键汉化.py"

if errorlevel 1 (
    echo [x] 打包失败，把上面的报错贴出来。
    pause
    exit /b 1
)

echo.
echo [ok] 产物：%~dp0dist\星露谷Mod汉化.exe
echo      把它发给别人，对方双击即可，不用装 Python。
pause
