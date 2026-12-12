@echo off
chcp 65001 >nul
setlocal
title 图片无损分割 - 打包为 Windows EXE
cd /d "%~dp0"

echo ============================================
echo    图片无损分割  -  Windows EXE 打包工具
echo ============================================
echo.

rem ---------- 1. 定位 Python ----------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [错误] 未找到 Python。
    echo        请先安装 Python 3.9+  https://www.python.org/downloads/
    echo        安装时务必勾选 "Add python.exe to PATH"。
    echo.
    pause
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
if errorlevel 1 (
    echo [错误] Python 版本过低，需要 3.9 或更高版本。
    pause
    exit /b 1
)

rem ---------- 2. 安装依赖 ----------
echo [1/3] 安装依赖：Pillow ^& PyInstaller ^& tkinterdnd2 ...
%PY% -m pip install --upgrade --quiet pillow pyinstaller tkinterdnd2
if errorlevel 1 (
    echo [提示] 默认源安装失败，改用清华镜像重试 ...
    %PY% -m pip install --upgrade --quiet -i https://pypi.tuna.tsinghua.edu.cn/simple pillow pyinstaller tkinterdnd2
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请检查网络后重试。
        pause
        exit /b 1
    )
)

rem ---------- 3. 打包 ----------
echo [2/3] 开始打包（首次约 1-3 分钟，请勿关闭窗口）...
if not exist "build" mkdir "build"
if not exist "dist" mkdir "dist"
set "ICON_ARG="
if exist "app.ico" set ICON_ARG=--icon "%CD%\app.ico"

%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name ImageSplit %ICON_ARG% ^
    --collect-all tkinterdnd2 ^
    --workpath build --distpath dist --specpath build ^
    image_splitter_gui.py
if errorlevel 1 (
    echo.
    echo [错误] 打包失败，请把上方报错信息截图反馈。
    pause
    exit /b 1
)

echo [3/3] 打包完成！
echo.
echo   可执行文件：%CD%\dist\ImageSplit.exe
echo   双击即可运行，电脑无需安装 Python。
echo.
if exist "dist\ImageSplit.exe" start "" "dist"
pause
