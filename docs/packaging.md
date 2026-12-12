# 打包与使用细节（Windows / macOS）

> 面向维护者：记录两平台的打包参数、验证方法与踩坑。快速上手请看仓库根目录的 README。

把一张图片按 **等分 / 九宫格（网格）/ 自定义比例 / 自定义位置** 切成多块，**图片可直接拖进窗口**（也支持 Ctrl+V 粘贴、拖到 exe 图标上打开），全程像素级裁剪：不缩放、不重采样，拼回去与原图逐像素一致；输出 PNG 使用 `compress_level=0`，**不压缩**。

## macOS 版

`ImageSplit.app` / `ImageSplit.dmg` —— 已在本机（Apple Silicon, macOS 27）实际打包并验证：

- 双击 `ImageSplit.app` 即可运行，或挂载 `ImageSplit.dmg` 把 app 拖进「应用程序」
- arm64 原生（含 Python 3.14 + Tk 8.6 运行时），约 42 MB；DMG 约 21 MB
- 已做 ad-hoc 签名；拷贝到其他 Mac 若被 Gatekeeper 拦截，右键 →「打开」，或执行
  `xattr -dr com.apple.quarantine /Applications/ImageSplit.app`
- 拖拽可用（包内已内置 `tkinterdnd2/tkdnd/osx-arm64/libtkdnd2.10.3.dylib`，运行时实测已加载）

重新打包：

```bash
./build_mac.sh          # 生成 ImageSplit.app + ImageSplit.dmg
# 或指定 Python：PY_BIN=/path/to/python3 ./build_mac.sh
```

关键参数：`--windowed --onedir --icon app.icns --osx-bundle-identifier com.ronin.imagesplit --collect-all tkinterdnd2`，
打包后再用 PlistBuddy 写入版本号/显示名，最后 `codesign --force --deep -s -` 做 ad-hoc 签名。

> 注意：`--icon` 要用**绝对路径**，否则 PyInstaller 会按 `--specpath` 目录解析而报「图标不存在」。
> 这个问题在三个地方都踩过：Windows 的 `build_exe.bat`、`winbuild/build.ps1`（已用 `$Icon` 绝对路径）、GitHub Actions 的 Windows 工作流（已改为 `"$PWD/app.ico"`）。

## Windows 版

`winbuild/dist/ImageSplit.exe` —— 已在 Windows 11（Parallels 虚拟机）中实际打包并验证：

- 单文件、x64（PE32+），Windows 10/11 x64 与 ARM64 版 Windows 均可运行（ARM64 走系统 x64 模拟）
- 双击即开，目标电脑**无需安装 Python**
- 体积约 19.7 MB，SHA256：`E2151D182ACBEF84B3515B5444F40F1132244169E0A01C0FC08BD5B473129EEA`
- 未做代码签名，首次运行可能触发 SmartScreen「更多信息 → 仍要运行」

## 功能

**分割方向**：竖向（左 → 右）/ 横向（上 → 下）

**三种分割方式**

| 方式 | 参数写法 | 示例（宽 1000） |
|------|----------|------------------|
| 等分 | 份数 2–50 | `3` → 333 / 334 / 333 |
| **九宫格 / 网格** | 列×行（1–20） | `3×3` → 9 块；`2×4` → 8 块 |
| 按比例 | 冒号分隔的正数 | `1:2:1` → 250 / 500 / 250 |
| 按位置 | 像素或百分比，逗号分隔 | `300,700`；`30%,60%` |

网格模式按「行优先」输出（左上→右→下一行），文件编号 `原名_1 … _N`；选择网格时方向选项自动禁用。

- 参数改动即时刷新预览：虚线位置、段号、每段尺寸、总段数
- 尺寸不能整除时按四舍五入分配，首尾相接，**不丢任何一行/一列像素**
- 输出格式：PNG（无损·不压缩，默认）/ **JPEG（质量 100%）** / BMP / TIFF / 保持原格式（JPEG 源会转 PNG，避免二次有损）
  - JPEG 固定 `quality=100` + `subsampling=0`（4:4:4，不做色度抽样），图标即最高质量；扩展名统一 `.jpg`
  - 含透明通道（RGBA）或调色板（P）的图片会自动转 RGB 再编码，灰度图保持 L 模式
  - JPEG 本质有损：随机噪声图实测平均通道误差 0.48/255、最大 4/255；照片类图像肉眼基本无差
- 输出目录留空时写回原图所在目录；同名文件存在会先确认再覆盖

## 载入图片的三种方式

1. **拖拽**：把图片从资源管理器直接拖进窗口，拖动时预览区会高亮并提示「松开鼠标即可载入图片」；一次拖多张时只取第一张并提示忽略数量；带空格、中文的路径都能正确解析（tkdnd 的 `{...}` 转义已处理）。
2. **粘贴**：`Ctrl+V`（macOS `⌘V`）——剪贴板是文件时直接载入；是位图时自动存为临时 PNG 再载入。
3. **选择文件**：点「选择图片…」；也可把图片拖到 `ImageSplit.exe` 图标上（命令行参数）直接打开。

## 文件清单

| 文件 | 用途 |
|------|------|
| `ImageSplit.app` / `ImageSplit.dmg` | **macOS 应用程序**（arm64） |
| `build_mac.sh` / `app.icns` | macOS 打包脚本与图标 |
| `winbuild/dist/ImageSplit.exe` | **打包好的 Windows 程序** |
| `image_splitter_gui.py` | 源码（macOS/Windows/Linux 通用，Tkinter + Pillow） |
| `app.ico` | 程序图标（16–256 多尺寸） |
| `build_exe.bat` | 在任意 Windows 上双击重新打包 |
| `run_windows.bat` | 不打包、直接运行源码（排查问题） |
| `winbuild/build.ps1` | 本次在 Parallels 虚拟机中使用的自动打包脚本 |
| `winbuild/build_log.txt` | 本次打包日志（含版本、大小、SHA256） |
| `.github/workflows/build-windows-exe.yml` | 无 Windows 机器时用 GitHub Actions 云端打包 |

## 重新打包

**方式一：Windows 本机**（安装 Python 3.9+，勾选 Add to PATH）

```bat
build_exe.bat
```

产物：`dist\ImageSplit.exe`。等价命令：

```bat
py -m pip install pillow pyinstaller tkinterdnd2
py -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name ImageSplit --icon app.ico --collect-all tkinterdnd2 ^
    --workpath build --distpath dist --specpath build image_splitter_gui.py
```

> 拖拽依赖 `tkinterdnd2`（内含 win-x64 的 `libtkdnd2.10.3.dll`），必须加 `--collect-all tkinterdnd2`，否则打包后拖拽静默失效。未安装该库时程序会自动降级：仅保留点击选择与粘贴。

**方式二：Parallels Windows 虚拟机**（本次采用）

```bash
prlctl start "Windows 11"
prlctl exec "Windows 11" --current-user powershell -NoProfile -ExecutionPolicy Bypass \
  -File "\\\\Mac\\Home\\Documents\\deepseek-harness\\default-workspace\\winbuild\\build.ps1"
```

脚本会：下载 Python 3.12.10 (x64) → 静默安装到 `C:\winbuild\py` → 安装 Pillow/PyInstaller → 复制源码 → 打包 → 把 exe 和日志写回 `winbuild/`。

> 注意：`build.ps1` 必须保存为 **UTF-8 with BOM**，否则 PowerShell 5.1 会按 GBK 解析导致中文报错。

**方式三：GitHub Actions** —— 推送仓库后在 Actions 运行 `build-windows-exe`，下载 Artifact。

## 验证记录

在虚拟机内用同一套源码执行的分割测试（逐像素比对，`ImageChops.difference().getbbox() is None`）：

```
grid      3x3             n=9  exact=True   首块 333×200
grid      2x4             n=8  exact=True   首块 500×150
grid      1x3             n=3  exact=True   首块 1000×200
equal     3               n=3  exact=True   333/334/333
equal     5               n=5  exact=True
ratio     1:2:1           n=3  exact=True   250/500/250
ratio     2:3             n=2  exact=True   400/600
position  300,700         n=3  exact=True   300/400/300
position  30%,60%         n=3  exact=True   300/300/400
equal     4 (horizontal)  n=4  exact=True
ratio     1:2:1 (horiz.)  n=3  exact=True
```

exe 冒烟测试：PyInstaller 单文件模式会派生 parent+child 两个同名进程，启动 10 秒后均 `Responding=True`；运行时已加载 `_MEI...\tkinterdnd2\tkdnd\win-x64\libtkdnd2.10.3.dll`（证明拖拽组件在 exe 中生效）；归档内已包含 `_tcl_data`、`tk86t.dll`、`PIL\_imaging.cp312-win_amd64.pyd` 等运行所需文件。

## 常见问题

| 现象 | 处理 |
|------|------|
| SmartScreen 拦截 | 「更多信息」→「仍要运行」；属未签名新程序的常规提示 |
| 杀毒软件误报 | PyInstaller 单文件包的常见误报，可加白名单；或改用 `--onedir` |
| 首次启动 2–5 秒 | 单文件模式每次启动需解压到临时目录；`--onedir` 可消除 |
| 想改图标 | 替换 `app.ico` 后重新打包 |
| 参数报错 | 界面会直接提示原因（如"第 3 段为空""切割位置需位于图片内部"） |
| 要 JPEG 又不想损失 | 选 PNG；JPEG 质量 100% 仍是有损压缩，只是误差极小 |
| JPEG 想改质量 | 修改源码里的 `JPEG_QUALITY`（默认 100）后重新打包 |
| 拖拽没反应 | 从网盘客户端、远程桌面、虚拟机共享目录直接拖可能不触发系统拖放；改用「选择图片…」或 Ctrl+V |
| macOS 下拖拽失效 | 用 `.app` 版本即可；源码运行时双击 `启动图片分割.command`，首次会自动在 `.venv-dnd` 安装 tkinterdnd2 |
| macOS 提示「无法验证开发者」 | 右键 app →「打开」；或 `xattr -dr com.apple.quarantine ImageSplit.app` |
