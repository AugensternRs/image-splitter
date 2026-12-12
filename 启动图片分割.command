#!/bin/bash
# 双击启动「图片无损分割」图形界面（macOS）
# 优先使用自带 Pillow 的 Python；缺拖拽组件时会在 .venv-dnd 中安装，不影响系统环境
cd "$(dirname "$0")" || exit 1

BUNDLED="/Users/ronin/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/bin/python3"

if [ -x "$BUNDLED" ]; then
  PY="$BUNDLED"
elif command -v python3 >/dev/null 2>&1; then
  PY="$(command -v python3)"
else
  echo "未找到 Python 3，请先安装 Python 3。"
  read -r -p "按回车退出…" _
  exit 1
fi

if ! "$PY" -c "import PIL, tkinterdnd2" >/dev/null 2>&1; then
  VENV=".venv-dnd"
  if [ ! -x "$VENV/bin/python" ]; then
    echo "首次运行：创建拖拽组件环境…"
    "$PY" -m venv --system-site-packages "$VENV" >/dev/null 2>&1
    "$VENV/bin/python" -m pip install --quiet pillow tkinterdnd2 >/dev/null 2>&1
  fi
  if [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c "import PIL, tkinterdnd2" >/dev/null 2>&1; then
    PY="$VENV/bin/python"
  else
    echo "提示：拖拽组件不可用，将以「点击选择 / ⌘V 粘贴」运行。"
    "$PY" -m pip install --quiet pillow >/dev/null 2>&1
  fi
fi

exec "$PY" image_splitter_gui.py
