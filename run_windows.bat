@echo off
chcp 65001 >nul
setlocal
title 图片无损分割
cd /d "%~dp0"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [错误] 未找到 Python。请安装 Python 3.9+：https://www.python.org/downloads/
    echo        安装时勾选 "Add python.exe to PATH"。
    pause
    exit /b 1
)

%PY% -c "import PIL, tkinterdnd2" >nul 2>nul
if errorlevel 1 (
    echo 首次运行，正在安装 Pillow ...
    %PY% -m pip install --quiet pillow tkinterdnd2
    if errorlevel 1 (
        %PY% -m pip install --quiet -i https://pypi.tuna.tsinghua.edu.cn/simple pillow tkinterdnd2
    )
)

%PY% image_splitter_gui.py
if errorlevel 1 pause
