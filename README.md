# 图片无损分割（ImageSplit）

[![build-windows-exe](https://github.com/AugensternRs/image-splitter/actions/workflows/build-windows-exe.yml/badge.svg)](https://github.com/AugensternRs/image-splitter/actions/workflows/build-windows-exe.yml)
[![build-macos-app](https://github.com/AugensternRs/image-splitter/actions/workflows/build-macos-app.yml/badge.svg)](https://github.com/AugensternRs/image-splitter/actions/workflows/build-macos-app.yml)
[![Release](https://img.shields.io/github/v/release/AugensternRs/image-splitter)](https://github.com/AugensternRs/image-splitter/releases/latest)

一个跨平台的图片切分小工具：把一张图按 **等分 / 九宫格 / 自定义比例 / 自定义位置** 切成多块，全程像素级裁剪——不缩放、不重采样，拼回去与原图逐像素一致。输出支持无损 PNG（不压缩）与质量 100% 的 JPEG。

- **Windows**：单文件 `ImageSplit.exe`，双击即用，无需安装 Python
- **macOS**：`ImageSplit.app`（Apple Silicon），DMG 安装
- 界面基于 Tkinter，图片处理基于 Pillow

## 功能

| 能力 | 说明 |
|------|------|
| 分割方向 | 竖向（左→右）/ 横向（上→下） |
| 等分 | 任意份数 2–50，默认 3 等分 |
| 九宫格 / 网格 | 列×行，如 `3×3`、`2×4`，行优先编号 |
| 自定义比例 | 如 `1:2:1`、`2:3` |
| 自定义位置 | 像素 `300,700` 或百分比 `30%,60%` |
| 拖拽载入 | 图片直接拖进窗口；拖动时预览区高亮 |
| 粘贴载入 | `Ctrl+V` / `⌘V`，支持文件与位图 |
| 命令行载入 | 拖到 exe 图标上，或 `ImageSplit.exe 图片.png` |
| 实时预览 | 切割线、格子编号、每块尺寸、总块数 |

### 输出格式

| 格式 | 说明 |
|------|------|
| PNG（默认） | 无损，`compress_level=0`，不做体积压缩 |
| JPEG | 质量 100% + 4:4:4（无色度抽样），体积小；本质有损 |
| BMP / TIFF | 无损、无压缩 / raw |
| 保持原格式 | PNG/BMP/TIFF 无损；JPEG 源转 PNG 避免二次有损 |

### 无损的边界

- 裁剪使用 `Image.crop()`，不做任何插值；
- 尺寸不能整除时按四舍五入分配，首尾相接，不丢任何一行/一列像素；
- 可由三/九/任意块拼回并逐像素比对，`diff == 0`；
- 含透明通道（RGBA）或调色板（P）的图片输出 JPEG 时自动转 RGB，灰度图保持 L。

## 下载

到 [Releases](../../releases) 下载：

- `ImageSplit.exe`（Windows x64）
- `ImageSplit.dmg`（macOS arm64）

## 从源码运行

需要 Python 3.9+、Pillow；拖拽功能需 `tkinterdnd2`（缺失时自动降级为点击选择 + 粘贴）。

```bash
python3 -m pip install pillow tkinterdnd2
python3 image_splitter_gui.py
```

macOS 可双击 `启动图片分割.command`，首次会自动在 `.venv-dnd` 中装好依赖。

## 打包

### Windows

```bat
build_exe.bat
```

或手动：

```bat
py -m pip install pillow pyinstaller tkinterdnd2
py -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name ImageSplit --icon app.ico --collect-all tkinterdnd2 ^
    --workpath build --distpath dist --specpath build image_splitter_gui.py
```

### macOS

```bash
./build_mac.sh     # 生成 ImageSplit.app 与 ImageSplit.dmg
```

### CI

`.github/workflows/build-windows-exe.yml` 可在 GitHub Actions 上自动构建 Windows 产物。

详细参数、验证记录与踩坑（绝对路径图标、onefile 进程锁、PowerShell BOM 等）见 [docs/packaging.md](docs/packaging.md)。

## 项目结构

```
image_splitter_gui.py     主程序（Tkinter + Pillow）
build_exe.bat             Windows 一键打包
run_windows.bat           Windows 直接运行源码
build_mac.sh              macOS 一键打包
app.ico / app.icns        图标
winbuild/build.ps1        在 Windows 虚拟机内自动打包（本次产物即由此生成）
docs/packaging.md         打包与验证细节
.github/workflows/        CI 构建
```

## 已知限制

- macOS 产物为 arm64；Intel Mac 需自行用 Intel Python 重新打包
- exe / app 均未做正式签名：Windows 会提示 SmartScreen，macOS 首次需右键「打开」或去掉 quarantine 属性
- JPEG 质量 100% 仍是有损压缩，只是误差极小（随机噪声图实测平均通道误差约 0.48/255）

## License

[MIT](LICENSE)
