#!/bin/bash
# 在 macOS 上打包 ImageSplit.app
# 用法：./build_mac.sh            （生成 dist/ImageSplit.app 与 ImageSplit.dmg）
set -euo pipefail
cd "$(dirname "$0")"

PY_BIN="${PY_BIN:-/Library/Frameworks/Python.framework/Versions/3.14/bin/python3}"
VENV=".venv-mac"
BUILD="/tmp/imagesplit-macbuild"

if [ ! -x "$PY_BIN" ]; then
  echo "未找到 $PY_BIN，可通过 PY_BIN=/path/to/python3 ./build_mac.sh 指定"
  exit 1
fi

echo "[1/4] 准备构建环境…"
[ -x "$VENV/bin/python" ] || "$PY_BIN" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet pillow pyinstaller tkinterdnd2

echo "[2/4] 生成图标 app.icns…"
if [ ! -f app.icns ] && [ -f app.ico ]; then
  rm -rf /tmp/ImageSplit.iconset && mkdir -p /tmp/ImageSplit.iconset
  "$VENV/bin/python" - <<'PY'
from PIL import Image
src = Image.open('app.ico')
src = src.convert('RGBA')
sizes = [(16,'16x16'),(32,'16x16@2x'),(32,'32x32'),(64,'32x32@2x'),(128,'128x128'),
         (256,'128x128@2x'),(256,'256x256'),(512,'256x256@2x'),(512,'512x512'),(1024,'512x512@2x')]
for s, n in sizes:
    src.resize((s, s), Image.LANCZOS).save(f'/tmp/ImageSplit.iconset/icon_{n}.png')
PY
  iconutil -c icns /tmp/ImageSplit.iconset -o app.icns
fi

echo "[3/4] PyInstaller 打包…"
rm -rf "$BUILD/dist" "$BUILD/build"
PYINSTALLER_CONFIG_DIR="$BUILD/cache" \
"$VENV/bin/python" -m PyInstaller --noconfirm --clean --windowed --onedir \
  --name ImageSplit --icon "$PWD/app.icns" \
  --osx-bundle-identifier com.ronin.imagesplit \
  --collect-all tkinterdnd2 \
  --workpath "$BUILD/build" --distpath "$BUILD/dist" --specpath "$BUILD" \
  image_splitter_gui.py

APP="$BUILD/dist/ImageSplit.app"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString 1.0.0" "$APP/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :CFBundleDisplayName string 图片无损分割" "$APP/Contents/Info.plist" 2>/dev/null || true
codesign --force --deep --sign - "$APP"

echo "[4/4] 输出到当前目录…"
rm -rf ImageSplit.app ImageSplit.dmg
cp -R "$APP" ImageSplit.app
hdiutil create -volname "图片无损分割" -srcfolder ImageSplit.app -ov -format UDZO ImageSplit.dmg >/dev/null
echo "完成：$(pwd)/ImageSplit.app"
echo "      $(pwd)/ImageSplit.dmg"
