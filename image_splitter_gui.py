#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
图片无损分割工具（图形界面）

特点：
  * 纯像素裁剪，不缩放、不重采样，切割结果拼回去与原图逐像素一致
  * 输出 PNG / BMP / TIFF 均为无损（PNG 使用 compress_level=0，即不压缩体积）
  * 三种分割方式：
      - 等分：任意份数（2–50，默认 3 等分）
      - 按比例：如 1:2:1、3:5
      - 按位置：像素坐标 300,700 或百分比 30%,60%
  * 支持竖向（左右）与横向（上下）切割，切割线实时预览
  * 尺寸不能被整除时按四舍五入分配，保证不丢任何一列/一行像素

运行环境：Python 3.8+，依赖 Pillow（pip install pillow）与自带 tkinter
"""

import os
import re
import sys
import time
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from PIL import Image, ImageGrab, ImageTk
except ImportError:  # pragma: no cover
    sys.stderr.write("缺少 Pillow，请先安装：pip install pillow\n")
    try:
        import tkinter as _tk
        _root = _tk.Tk()
        _root.withdraw()
        messagebox.showerror("缺少依赖", "未检测到 Pillow 库。\n\n请先执行：\npip install pillow")
    except Exception:
        pass
    raise SystemExit(1)

# 拖拽支持（tkinterdnd2 可选；缺失时自动降级为「点击选择 / 粘贴」）
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND_AVAILABLE = True
except Exception:  # noqa: BLE001
    DND_FILES = None
    TkinterDnD = None
    DND_AVAILABLE = False

SUPPORTED_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif")

# 跨平台中文字体（Windows / macOS / Linux）
if sys.platform.startswith("win"):
    FAMILY = "Microsoft YaHei UI"
elif sys.platform == "darwin":
    FAMILY = "PingFang SC"
else:
    FAMILY = "Noto Sans CJK SC"


def FONT(size, bold=False):
    return (FAMILY, size, "bold") if bold else (FAMILY, size)


APP_TITLE = "图片无损分割"
BG = "#1c1d22"
CARD = "#26272e"
FG = "#e8e9ee"
MUTED = "#9a9ba6"
ACCENT = "#4f8cff"
ACCENT_DARK = "#3a6fd6"
CUT_LINE = "#ff5d73"
CUT_LINE_SHADOW = "#ffffff"

FORMAT_CHOICES = [
    ("PNG（无损·不压缩，推荐）", "PNG"),
    ("JPEG（质量 100% · 有损但体积小）", "JPEG"),
    ("BMP（无损·无压缩）", "BMP"),
    ("TIFF（无损·无压缩）", "TIFF"),
    ("保持原格式（PNG/BMP/TIFF 无损；JPEG 会被重新压缩）", "SAME"),
]

# JPEG 输出质量（1–100）；100 表示最高质量，仍属有损压缩
JPEG_QUALITY = 100

# 分割方式：显示名 -> 内部代码
MODE_CHOICES = [
    ("等分（N 等份）", "equal"),
    ("九宫格 / 网格（列×行）", "grid"),
    ("按比例（如 1:2:1）", "ratio"),
    ("按位置（像素或百分比）", "position"),
]

MODE_DEFAULT_PARAM = {"equal": "3", "grid": "3×3", "ratio": "1:1:1", "position": "33%,66%"}
MODE_PARAM_HINT = {
    "equal": "份数，2–50",
    "grid": "列×行，如 3×3（九宫格）、2×4",
    "ratio": "各段比例，用冒号分隔，如 1:2:1",
    "position": "切割位置，像素 300,700 或百分比 30%,60%",
}


# ----------------------------------------------------------------------------
# 核心逻辑：像素级精确分割
# ----------------------------------------------------------------------------
def _equal_cuts(total: int, n: int) -> list:
    return [int(round(i * total / n)) for i in range(n + 1)]


def parse_grid(param):
    """解析网格参数，如 3×3 / 3x3 / 3*3 / 3,3，返回 (列数, 行数)。"""
    tokens = [t for t in re.split(r"[x×*X,，:：;；\s]+", str(param).strip()) if t]
    if len(tokens) != 2:
        raise ValueError("网格参数应为「列×行」，例如 3×3")
    try:
        cols, rows = int(tokens[0]), int(tokens[1])
    except ValueError:
        raise ValueError(f"网格参数不是整数：{param}")
    if cols < 1 or rows < 1:
        raise ValueError("列数和行数都必须大于 0")
    if cols > 20 or rows > 20:
        raise ValueError("列数和行数上限均为 20")
    return cols, rows


def compute_layout(w: int, h: int, direction: str, mode: str, param):
    """返回 (xs, ys, cells)：xs/ys 为轴向切割边界，cells 为按行优先排列的矩形列表。"""
    if mode == "grid":
        cols, rows = parse_grid(param)
        xs = _equal_cuts(w, cols)
        ys = _equal_cuts(h, rows)
    else:
        total = w if direction == "vertical" else h
        cuts = compute_cuts(total, mode, param)
        if direction == "vertical":
            xs, ys = cuts, [0, h]
        else:
            xs, ys = [0, w], cuts

    for j in range(len(ys) - 1):
        if ys[j + 1] <= ys[j]:
            raise ValueError("存在高度为 0 的行，请减少行数或调整参数")
    for i in range(len(xs) - 1):
        if xs[i + 1] <= xs[i]:
            raise ValueError("存在宽度为 0 的列，请减少列数或调整参数")

    cells = []
    for j in range(len(ys) - 1):
        for i in range(len(xs) - 1):
            cells.append((xs[i], ys[j], xs[i + 1], ys[j + 1]))
    return xs, ys, cells


def compute_cuts(total: int, mode: str, param) -> list:
    """返回切割边界列表，形如 [0, a, b, total]，段数 = len(cuts)-1。"""
    if mode == "equal":
        try:
            n = int(str(param).strip())
        except (TypeError, ValueError):
            raise ValueError("等分数必须是整数，例如 3")
        if n < 2:
            raise ValueError("份数至少为 2")
        if n > 50:
            raise ValueError("份数上限为 50")
        cuts = _equal_cuts(total, n)
    elif mode == "ratio":
        cuts = _cuts_by_ratio(param, total)
    elif mode == "position":
        cuts = _cuts_by_position(param, total)
    else:
        raise ValueError("未知的分割方式")

    for i in range(len(cuts) - 1):
        if cuts[i + 1] <= cuts[i]:
            raise ValueError(f"第 {i + 1} 段为空（{cuts[i]}→{cuts[i + 1]}），请调整分割参数")
    return cuts


def _parse_positive_floats(text, sep_pattern):
    tokens = [t for t in re.split(sep_pattern, str(text).strip()) if t]
    if not tokens:
        raise ValueError("请输入比例或位置")
    vals = []
    for t in tokens:
        try:
            vals.append(float(t))
        except ValueError:
            raise ValueError(f"无法识别的数值：{t}")
    return vals


def _cuts_by_ratio(text, total):
    vals = _parse_positive_floats(text, r"[:：,，;；\s]+")
    if len(vals) < 2:
        raise ValueError("按比例分割至少需要两段，例如 1:2:1")
    if any(v <= 0 for v in vals):
        raise ValueError("比例中的每个数都必须大于 0")
    s = sum(vals)
    cuts, acc = [0], 0.0
    for v in vals[:-1]:
        acc += v
        cuts.append(int(round(acc / s * total)))
    cuts.append(total)
    return cuts


def _cuts_by_position(text, total):
    tokens = [t for t in re.split(r"[,，;；\s]+", str(text).strip()) if t]
    if not tokens:
        raise ValueError("请输入至少一个切割位置")
    positions = []
    for t in tokens:
        try:
            if t.endswith("%"):
                positions.append(int(round(float(t[:-1]) / 100.0 * total)))
            else:
                positions.append(int(round(float(t))))
        except ValueError:
            raise ValueError(f"无法识别的位置：{t}")
    inner = sorted({p for p in positions if 0 < p < total})
    if not inner:
        raise ValueError("切割位置需位于图片内部（大于 0 且小于总长度）")
    return [0] + inner + [total]


def split_image(src_path, direction="vertical", mode="equal", param=3):
    """读入图片并返回 (原图, [(片段, 说明), ...])。裁剪不做任何插值。"""
    im = Image.open(src_path)
    im.load()
    w, h = im.size
    _, _, cells = compute_layout(w, h, direction, mode, param)
    parts = []
    for i, (x0, y0, x1, y1) in enumerate(cells, 1):
        parts.append((im.crop((x0, y0, x1, y1)), f"第{i}份  {x1 - x0}×{y1 - y0} px"))
    return im, parts


def _save_ext(fmt, src_ext):
    if fmt == "SAME":
        return src_ext
    if fmt == "JPEG":
        return ".jpg"
    return "." + fmt.lower()


def save_part(part, path, fmt):
    """无损保存。PNG 关闭压缩（compress_level=0），TIFF 用 raw，BMP 本身无压缩。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".png":
        part.save(path, format="PNG", compress_level=0)
    elif ext == ".bmp":
        part.save(path, format="BMP")
    elif ext in (".tif", ".tiff"):
        part.save(path, format="TIFF", compression="raw")
    elif ext in (".jpg", ".jpeg"):
        # 质量 100% + 4:4:4 不做色度抽样，尽量贴近原图；JPEG 本身仍是有损格式
        if part.mode not in ("RGB", "L"):
            part = part.convert("RGB")  # JPEG 不支持透明通道/调色板
        part.save(path, format="JPEG", quality=JPEG_QUALITY, subsampling=0)
    elif ext == ".webp":
        part.save(path, format="WEBP", lossless=True, quality=100)
    elif ext == ".gif":
        part.save(path, format="GIF", optimize=False)
    else:
        part.save(path, format="PNG", compress_level=0)


def planned_paths(src_path, out_dir, fmt, count):
    """预计算输出文件路径（与实际写出保持一致，用于覆盖确认）。"""
    stem, src_ext = os.path.splitext(os.path.basename(src_path))
    src_ext = src_ext.lower()
    if fmt == "SAME" and src_ext in (".jpg", ".jpeg", ".webp"):
        fmt = "PNG"
    ext = _save_ext(fmt, src_ext)
    return [os.path.join(out_dir, f"{stem}_{i}{ext}") for i in range(1, count + 1)]


def run_split(src_path, out_dir, direction, fmt, mode="equal", param=3):
    """执行分割并写出文件，返回 (原图, [(路径, 片段, 尺寸说明), ...])。"""
    im, parts = split_image(src_path, direction, mode, param)
    stem, src_ext = os.path.splitext(os.path.basename(src_path))
    if fmt == "SAME" and src_ext.lower() in (".jpg", ".jpeg", ".webp"):
        fmt = "PNG"  # 避免不必要的二次有损压缩
    ext = _save_ext(fmt, src_ext)
    os.makedirs(out_dir, exist_ok=True)

    results = []
    for i, (part, desc) in enumerate(parts, 1):
        path = os.path.join(out_dir, f"{stem}_{i}{ext}")
        save_part(part, path, fmt)
        results.append((path, part, desc))
    return im, results


# ----------------------------------------------------------------------------
# 图形界面
# ----------------------------------------------------------------------------
BaseTk = TkinterDnD.Tk if DND_AVAILABLE else tk.Tk


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1000x800")
        self.minsize(860, 720)
        self.configure(bg=BG)

        self.src_path = None
        self.src_image = None
        self.preview_photo = None
        self.busy = False
        self._last_out = None

        self._build_style()
        self._build_ui()

    # ---------------- 样式 ----------------
    def _build_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=BG, foreground=FG, font=FONT(12))
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=FG)
        style.configure("Card.TLabel", background=CARD, foreground=FG)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONT(11))
        style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=FONT(11))
        style.configure("Title.TLabel", background=BG, foreground=FG, font=FONT(18, True))
        style.configure("TButton", background=CARD, foreground=FG, borderwidth=0, padding=(14, 8))
        style.map("TButton",
                  background=[("active", "#33343c"), ("disabled", "#2b2c33")],
                  foreground=[("disabled", MUTED)])
        style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", font=FONT(13, True))
        style.map("Accent.TButton",
                  background=[("active", ACCENT_DARK), ("disabled", "#3b4a66")],
                  foreground=[("disabled", "#c9d3e6")])
        style.configure("TRadiobutton", background=BG, foreground=FG)
        style.map("TRadiobutton", background=[("active", BG)])
        style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=FG,
                        arrowsize=16, padding=6)
        style.configure("TEntry", fieldbackground=CARD, foreground=FG, insertcolor=FG,
                        bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, padding=8)
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=CARD,
                        bordercolor=CARD, lightcolor=ACCENT, darkcolor=ACCENT)

    # ---------------- 布局 ----------------
    def _build_ui(self):
        root = ttk.Frame(self, padding=18)
        root.pack(fill="both", expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)

        # 标题栏
        head = ttk.Frame(root)
        head.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        head.columnconfigure(0, weight=1)
        ttk.Label(head, text=APP_TITLE, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(head, text="像素级裁剪 · 不重采样 · 不压缩", style="Muted.TLabel") \
            .grid(row=0, column=1, sticky="e")

        # 选择图片
        pick = ttk.Frame(root, style="Card.TFrame", padding=12)
        pick.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        pick.columnconfigure(1, weight=1)
        ttk.Label(pick, text="图片", style="CardMuted.TLabel").grid(row=0, column=0, padx=(4, 10))
        self.path_var = tk.StringVar(value="尚未选择图片（可直接把图片拖进窗口）")
        self.path_label = ttk.Label(pick, textvariable=self.path_var, style="Card.TLabel",
                                    anchor="w", width=1)
        self.path_label.grid(row=0, column=1, sticky="ew")
        ttk.Button(pick, text="选择图片…", command=self.choose_file).grid(row=0, column=2, padx=(10, 4))
        self.info_var = tk.StringVar(value=" ")
        ttk.Label(pick, textvariable=self.info_var, style="CardMuted.TLabel") \
            .grid(row=1, column=0, columnspan=3, sticky="w", padx=4, pady=(6, 0))

        # 预览区
        card = ttk.Frame(root, style="Card.TFrame", padding=12)
        card.grid(row=2, column=0, sticky="nsew", pady=(0, 12))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(card, bg="#141519", highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", lambda e: self.render_preview())

        # 选项
        opts = ttk.Frame(root, style="Card.TFrame", padding=12)
        opts.grid(row=3, column=0, sticky="ew", pady=(0, 12))
        opts.columnconfigure(1, weight=1)
        opts.columnconfigure(3, weight=1)

        # 行 0：方向 + 分割方式
        ttk.Label(opts, text="分割方向", style="CardMuted.TLabel") \
            .grid(row=0, column=0, sticky="w", padx=(4, 8))
        self.dir_var = tk.StringVar(value="vertical")
        dirbox = ttk.Frame(opts, style="Card.TFrame")
        dirbox.grid(row=0, column=1, sticky="w")
        self.vert_radio = ttk.Radiobutton(dirbox, text="竖向（左 → 右）", value="vertical",
                                          variable=self.dir_var, command=self.on_option_change)
        self.vert_radio.pack(side="left", padx=(0, 12))
        self.horiz_radio = ttk.Radiobutton(dirbox, text="横向（上 → 下）", value="horizontal",
                                           variable=self.dir_var, command=self.on_option_change)
        self.horiz_radio.pack(side="left")

        ttk.Label(opts, text="分割方式", style="CardMuted.TLabel") \
            .grid(row=0, column=2, sticky="w", padx=(16, 8))
        self.mode_var = tk.StringVar(value=MODE_CHOICES[0][0])
        self.mode_box = ttk.Combobox(opts, textvariable=self.mode_var, state="readonly",
                                     values=[c[0] for c in MODE_CHOICES], width=26)
        self.mode_box.grid(row=0, column=3, sticky="w")
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.on_mode_change())

        # 行 1：分割参数
        self.param_label = ttk.Label(opts, text="份数", style="CardMuted.TLabel")
        self.param_label.grid(row=1, column=0, sticky="w", padx=(4, 8), pady=(10, 0))
        self.param_var = tk.StringVar(value=MODE_DEFAULT_PARAM["equal"])
        self.param_entry = ttk.Entry(opts, textvariable=self.param_var)
        self.param_entry.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        self.param_var.trace_add("write", lambda *a: self.on_option_change())
        self.param_entry.bind("<FocusOut>", lambda e: self.on_option_change())
        self.param_entry.bind("<Return>", lambda e: self.on_option_change())
        self.hint_var = tk.StringVar(value=MODE_PARAM_HINT["equal"])
        ttk.Label(opts, textvariable=self.hint_var, style="CardMuted.TLabel") \
            .grid(row=1, column=3, sticky="w", padx=(8, 0), pady=(10, 0))

        # 行 2：输出格式
        ttk.Label(opts, text="输出格式", style="CardMuted.TLabel") \
            .grid(row=2, column=0, sticky="w", padx=(4, 8), pady=(10, 0))
        self.fmt_var = tk.StringVar(value=FORMAT_CHOICES[0][0])
        fmt_box = ttk.Combobox(opts, textvariable=self.fmt_var, state="readonly",
                               values=[c[0] for c in FORMAT_CHOICES], width=64)
        fmt_box.grid(row=2, column=1, columnspan=3, sticky="w", pady=(10, 0))

        # 行 3：输出目录
        ttk.Label(opts, text="输出目录", style="CardMuted.TLabel") \
            .grid(row=3, column=0, sticky="w", padx=(4, 8), pady=(10, 0))
        self.out_var = tk.StringVar(value="")
        ttk.Entry(opts, textvariable=self.out_var).grid(row=3, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(opts, text="浏览…", command=self.choose_outdir) \
            .grid(row=3, column=3, sticky="w", padx=(8, 0), pady=(10, 0))

        # 计划信息
        self.plan_var = tk.StringVar(value=" ")
        ttk.Label(opts, textvariable=self.plan_var, style="CardMuted.TLabel") \
            .grid(row=4, column=0, columnspan=4, sticky="w", padx=4, pady=(8, 0))

        # 操作按钮
        actions = ttk.Frame(root)
        actions.grid(row=4, column=0, sticky="ew")
        actions.columnconfigure(0, weight=1)
        self.run_btn = ttk.Button(actions, text="开始分割", style="Accent.TButton",
                                  command=self.start_split, state="disabled")
        self.run_btn.grid(row=0, column=0, sticky="w")
        self.open_btn = ttk.Button(actions, text="打开输出文件夹",
                                   command=self.open_outdir, state="disabled")
        self.open_btn.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.status_var = tk.StringVar(value="提示：输出目录留空时，结果保存在原图所在文件夹。")
        ttk.Label(actions, textvariable=self.status_var, style="Muted.TLabel") \
            .grid(row=0, column=2, sticky="e")
        self.progress = ttk.Progressbar(root, mode="determinate", maximum=100)
        self.progress.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        self.progress.grid_remove()

        self._setup_dnd()

    # ---------------- 选项联动 ----------------
    def current_mode(self):
        label = self.mode_var.get()
        for text, code in MODE_CHOICES:
            if text == label:
                return code
        return "equal"

    def on_mode_change(self):
        mode = self.current_mode()
        self.param_var.set(MODE_DEFAULT_PARAM[mode])
        self.hint_var.set(MODE_PARAM_HINT[mode])
        self.param_label.configure(
            text={"equal": "份数", "grid": "网格", "ratio": "比例", "position": "位置"}[mode])
        state = "disabled" if mode == "grid" else "normal"
        self.vert_radio.configure(state=state)
        self.horiz_radio.configure(state=state)
        self.render_preview()

    def on_option_change(self):
        self.render_preview()

    def current_plan(self):
        """返回 (xs, ys, cells, 每段尺寸描述)；参数不合法时抛出 ValueError。"""
        if self.src_image is None:
            return None, None, [], []
        w, h = self.src_image.size
        xs, ys, cells = compute_layout(w, h, self.dir_var.get(),
                                       self.current_mode(), self.param_var.get())
        sizes = [f"{x1 - x0}×{y1 - y0}" for (x0, y0, x1, y1) in cells]
        return xs, ys, cells, sizes

    # ---------------- 事件 ----------------
    def choose_file(self):
        path = filedialog.askopenfilename(
            title="选择要分割的图片",
            filetypes=[("图片文件", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp *.gif"),
                       ("所有文件", "*.*")])
        if path:
            self.load_image(path)

    def load_image(self, path, extra_files=0):
        """载入图片并刷新界面；extra_files 用于提示拖入多张时只取了第一张。"""
        try:
            im = Image.open(path)
            im.load()
            self.src_image = im
            self.src_path = path
            w, h = im.size
            size_kb = os.path.getsize(path) / 1024
            size_txt = f"{size_kb / 1024:.1f} MB" if size_kb > 1024 else f"{size_kb:.0f} KB"
            self.path_var.set(path)
            self.info_var.set(f"{w} × {h} px   ·   {im.format or '未知格式'}   ·   {size_txt}   ·   {im.mode} 模式")
            if not self.out_var.get().strip():
                self.out_var.set(os.path.dirname(path))
            self.run_btn.configure(state="normal")
            self.open_btn.configure(state="normal")
            tip = "已载入图片，确认预览切割线后点击「开始分割」。"
            if extra_files:
                tip = f"已载入第一张图片（另外 {extra_files} 张已忽略）。" + tip
            self.status_var.set(tip)
            self.render_preview()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法打开图片", f"{exc}")
            self.src_path = None
            self.src_image = None
            self.run_btn.configure(state="disabled")
            self.status_var.set("图片载入失败。")

    # ---------------- 拖拽 / 粘贴 ----------------
    def _setup_dnd(self):
        if DND_AVAILABLE:
            for w in (self, self.canvas, self.path_label):
                try:
                    w.drop_target_register(DND_FILES)
                    w.dnd_bind("<<Drop>>", self.on_drop)
                    w.dnd_bind("<<DropEnter>>", self.on_drag_enter)
                    w.dnd_bind("<<DropLeave>>", self.on_drag_leave)
                except Exception:
                    pass
        self.bind_all("<Control-v>", self.paste_clipboard)
        self.bind_all("<Command-v>", self.paste_clipboard)

    def on_drag_enter(self, event=None):
        self.canvas.configure(bg="#1e2733")
        self.status_var.set("松开鼠标即可载入图片…")

    def on_drag_leave(self, event=None):
        self.canvas.configure(bg="#141519")
        if self.src_image is None:
            self.status_var.set("提示：可直接把图片拖进窗口；输出目录留空时结果保存在原图所在文件夹。")

    def on_drop(self, event):
        self.canvas.configure(bg="#141519")
        try:
            items = list(self.tk.splitlist(event.data or ""))
        except Exception:
            items = [str(getattr(event, "data", "") or "")]
        paths = [p for p in items if os.path.isfile(p) and p.lower().endswith(SUPPORTED_EXTS)]
        if not paths:
            messagebox.showwarning("无法识别",
                                   "请拖入图片文件（png / jpg / bmp / tif / webp / gif）。")
            self.status_var.set("拖入的内容不是可识别的图片。")
            return
        self.load_image(paths[0], extra_files=len(paths) - 1)

    def paste_clipboard(self, event=None):
        widget = self.focus_get()
        if isinstance(widget, (ttk.Entry, ttk.Combobox)):
            return  # 输入框内的粘贴交给控件自己处理
        try:
            data = ImageGrab.grabclipboard()
        except Exception as exc:  # noqa: BLE001
            self.status_var.set(f"剪贴板读取失败：{exc}")
            return
        if isinstance(data, list):
            paths = [p for p in data if isinstance(p, str) and p.lower().endswith(SUPPORTED_EXTS)]
            if paths:
                self.load_image(paths[0], extra_files=len(paths) - 1)
            else:
                messagebox.showinfo("剪贴板", "剪贴板里没有图片文件。")
        elif isinstance(data, Image.Image):
            tmpdir = tempfile.mkdtemp(prefix="imgsplit_")
            path = os.path.join(tmpdir, time.strftime("clipboard_%Y%m%d_%H%M%S.png"))
            data.save(path)
            self.load_image(path)
            pictures = os.path.expanduser("~/Pictures")
            self.out_var.set(pictures if os.path.isdir(pictures) else tmpdir)
            self.status_var.set("已从剪贴板载入位图，请确认输出目录后开始分割。")
        else:
            messagebox.showinfo("剪贴板", "剪贴板内容不是图片。")

    def choose_outdir(self):
        path = filedialog.askdirectory(title="选择输出目录")
        if path:
            self.out_var.set(path)

    def render_preview(self):
        c = self.canvas
        c.delete("all")
        self.plan_var.set(" ")
        if self.src_image is None:
            c.create_text(c.winfo_width() // 2 or 400, c.winfo_height() // 2 or 250,
                          text="选择图片后在此预览切割线",
                          fill=MUTED, font=FONT(13))
            return

        cw, ch = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        iw, ih = self.src_image.size
        pad = 16
        scale = min((cw - pad * 2) / iw, (ch - pad * 2) / ih)
        scale = min(scale, 1.0)  # 小图不放大
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))
        ox, oy = (cw - dw) // 2, (ch - dh) // 2

        thumb = self.src_image.copy()
        if scale < 1.0:
            thumb = thumb.resize((dw, dh), Image.LANCZOS)
        if thumb.mode not in ("RGB", "RGBA"):
            thumb = thumb.convert("RGBA")
        self.preview_photo = ImageTk.PhotoImage(thumb)
        c.create_image(ox, oy, image=self.preview_photo, anchor="nw")
        c.create_rectangle(ox, oy, ox + dw, oy + dh, outline="#3a3b45")

        try:
            xs, ys, cells, sizes = self.current_plan()
        except ValueError as exc:
            self.plan_var.set(f"参数有误：{exc}")
            c.create_text(cw // 2, oy + dh + 22, text=f"参数有误：{exc}",
                          fill=CUT_LINE, font=FONT(11))
            return

        n = len(cells)
        self.plan_var.set(f"将生成 {n} 段：" + "  |  ".join(sizes[:8]) + ("  …" if n > 8 else ""))
        show_labels = n <= 12

        for x in xs[1:-1]:
            px = ox + int(round(x * scale))
            c.create_line(px, oy, px, oy + dh, fill=CUT_LINE_SHADOW, width=3)
            c.create_line(px, oy, px, oy + dh, fill=CUT_LINE, width=1.5, dash=(6, 4))
        for y in ys[1:-1]:
            py = oy + int(round(y * scale))
            c.create_line(ox, py, ox + dw, py, fill=CUT_LINE_SHADOW, width=3)
            c.create_line(ox, py, ox + dw, py, fill=CUT_LINE, width=1.5, dash=(6, 4))

        if show_labels:
            for i, (x0, y0, x1, y1) in enumerate(cells, 1):
                cx = ox + int(round((x0 + x1) / 2 * scale))
                cy = oy + int(round((y0 + y1) / 2 * scale))
                c.create_text(cx + 1, cy + 1, text=str(i), fill="#15161a", font=FONT(12, True))
                c.create_text(cx, cy, text=str(i), fill="#ffffff", font=FONT(12, True))

    # ---------------- 执行 ----------------
    def start_split(self):
        if self.busy or not self.src_path:
            return
        out_dir = self.out_var.get().strip() or os.path.dirname(self.src_path)
        fmt = self.current_fmt()
        direction = self.dir_var.get()
        mode = self.current_mode()
        param = self.param_var.get()

        try:
            xs, ys, cells, sizes = self.current_plan()
        except ValueError as exc:
            messagebox.showerror("分割参数有误", str(exc))
            self.status_var.set("参数有误，请检查分割方式与参数。")
            return
        count = len(cells)

        existing = [p for p in planned_paths(self.src_path, out_dir, fmt, count) if os.path.exists(p)]
        if existing and not messagebox.askyesno(
                "文件已存在",
                "以下文件已存在，继续将覆盖它们：\n\n"
                + "\n".join(os.path.basename(p) for p in existing[:10])
                + ("\n…" if len(existing) > 10 else "")
                + "\n\n是否继续？"):
            return

        self.busy = True
        self.run_btn.configure(state="disabled")
        self.status_var.set("正在切割…")
        self.progress.grid()
        self.progress["value"] = 0
        self.update_idletasks()
        try:
            t0 = time.time()
            im, results = run_split(self.src_path, out_dir, direction, fmt, mode, param)
            self.progress["value"] = 100
            names = "\n".join(f"  · {os.path.basename(p)}   {desc}" for p, _, desc in results[:12])
            if len(results) > 12:
                names += f"\n  … 共 {len(results)} 个文件"
            self.status_var.set(f"完成，用时 {time.time() - t0:.2f}s → {out_dir}")
            self.open_btn.configure(state="normal")
            self._last_out = out_dir
            ext = os.path.splitext(results[0][0])[1].lower()
            tips = {
                ".png": "PNG 以 compress_level=0 保存，不做体积压缩，逐像素无损。",
                ".bmp": "BMP 本身无压缩，逐像素无损。",
                ".tif": "TIFF 使用 raw 压缩，逐像素无损。",
                ".tiff": "TIFF 使用 raw 压缩，逐像素无损。",
                ".jpg": "JPEG 已按质量 100%、4:4:4（无色度抽样）保存；JPEG 本质有损，与原图会有极轻微差异。",
                ".jpeg": "JPEG 已按质量 100%、4:4:4（无色度抽样）保存；JPEG 本质有损，与原图会有极轻微差异。",
            }.get(ext, "已按无损参数保存。")
            lossy = ext in (".jpg", ".jpeg")
            headline = "JPEG 质量 100%，有损" if lossy else "逐像素无损"
            messagebox.showinfo("分割完成",
                                f"已生成 {len(results)} 个文件（{headline}）：\n\n{names}\n\n输出目录：\n{out_dir}\n\n{tips}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("切割失败", str(exc))
            self.status_var.set("切割失败，请检查参数、文件权限与磁盘空间。")
        finally:
            self.busy = False
            self.run_btn.configure(state="normal")
            self.after(1200, self.progress.grid_remove)

    def current_fmt(self):
        label = self.fmt_var.get()
        for text, code in FORMAT_CHOICES:
            if text == label:
                return code
        return "PNG"

    def open_outdir(self):
        path = self._last_out or self.out_var.get().strip() or (
            os.path.dirname(self.src_path) if self.src_path else "")
        if path and os.path.isdir(path):
            import subprocess
            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            elif sys.platform.startswith("win"):
                os.startfile(path)  # noqa: S606
            else:
                subprocess.Popen(["xdg-open", path])


def main():
    app = App()
    files = [a for a in sys.argv[1:] if os.path.isfile(a) and a.lower().endswith(SUPPORTED_EXTS)]
    if files:
        app.after(120, lambda: app.load_image(files[0], extra_files=len(files) - 1))
    app.mainloop()


if __name__ == "__main__":
    main()
