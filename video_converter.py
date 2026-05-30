#!/usr/bin/env python3
"""
Video Converter — Universal macOS Desktop App
Supports: MP4, MOV, AVI, MKV, WEBM, M4V
Requires: Python 3, ffmpeg
"""

import tkinter as tk
from tkinter import filedialog, messagebox
import subprocess, threading, os, sys, re, ssl, urllib.request, zipfile, shutil
from pathlib import Path

# ── ffmpeg ─────────────────────────────────────────────────────────────────
FFMPEG_DIR = Path.home() / ".videoconverter"
FFMPEG_BIN = FFMPEG_DIR / "ffmpeg"
FFMPEG_URL = "https://evermeet.cx/ffmpeg/getrelease/ffmpeg/zip"

def find_ffmpeg():
    if getattr(sys, "frozen", False):
        b = Path(sys.executable).parent / "ffmpeg"
        if b.exists(): return str(b)
    if FFMPEG_BIN.exists(): return str(FFMPEG_BIN)
    for c in ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", shutil.which("ffmpeg") or ""]:
        if c and Path(c).exists(): return c
    return None

def parse_duration(line):
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", line)
    if m: return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3))
    return None

def parse_time(line):
    m = re.search(r"time=(\d+):(\d+):(\d+\.?\d*)", line)
    if m: return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3))
    return None

# ── Palette ────────────────────────────────────────────────────────────────
BG       = "#0e0e14"
SIDEBAR  = "#13131b"
CARD     = "#191923"
CARD2    = "#1f1f2e"
BORDER   = "#272738"
ACCENT   = "#6c63ff"
ACCENT_H = "#857dff"
ACCENT_D = "#5249d6"
TEXT     = "#f0f0f8"
TEXT2    = "#a0a0c0"
MUTED    = "#555570"
SUCCESS  = "#34d86a"
ERROR    = "#ff5f5f"
WARN     = "#f5a623"
OVERLAY  = "#0e0e14cc"

F = "Helvetica"

FORMATS = ["MP4", "MOV", "AVI", "MKV", "WEBM", "M4V"]
FORMAT_ICONS = {"MP4":"▶","MOV":"🎞","AVI":"📼","MKV":"🎬","WEBM":"🌐","M4V":"📱"}

FORMAT_FLAGS = {
    "MP4":  ["-c:v","libx264","-crf","23","-preset","medium","-c:a","aac","-b:a","192k","-movflags","+faststart"],
    "MOV":  ["-c:v","libx264","-crf","23","-preset","medium","-c:a","aac","-b:a","192k"],
    "AVI":  ["-c:v","libxvid","-qscale:v","3","-c:a","mp3","-b:a","192k"],
    "MKV":  ["-c:v","libx264","-crf","23","-preset","medium","-c:a","aac","-b:a","192k"],
    "WEBM": ["-c:v","libvpx-vp9","-crf","30","-b:v","0","-c:a","libopus"],
    "M4V":  ["-c:v","libx264","-crf","23","-preset","medium","-c:a","aac","-b:a","192k","-movflags","+faststart"],
}
QUALITY_CRF = {"Original": None, "High": "18", "Medium": "23", "Low": "28"}

# ── State enum ─────────────────────────────────────────────────────────────
IDLE       = "idle"
CONVERTING = "converting"
DONE       = "done"
FAILED     = "failed"


# ── Helpers ────────────────────────────────────────────────────────────────
def flat_btn(parent, text, cmd, bg=CARD2, fg=TEXT2, hbg=BORDER, font=None, padx=14, pady=7):
    f = font or (F, 10)
    lbl = tk.Label(parent, text=text, font=f, bg=bg, fg=fg,
                   cursor="hand2", relief="flat", padx=padx, pady=pady)
    lbl._bg, lbl._hbg, lbl._cmd = bg, hbg, cmd
    lbl.bind("<Enter>",    lambda _: lbl.configure(bg=lbl._hbg))
    lbl.bind("<Leave>",    lambda _: lbl.configure(bg=lbl._bg))
    lbl.bind("<Button-1>", lambda _: lbl._cmd())
    return lbl

def divider(parent, bg=BG, pady=(0,0)):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=pady)


# ── Spinner ────────────────────────────────────────────────────────────────
SPINNER_FRAMES = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]

class Spinner(tk.Label):
    def __init__(self, parent, **kw):
        super().__init__(parent, text="", font=(F,14), bg=kw.pop("bg", CARD),
                         fg=ACCENT, **kw)
        self._running = False
        self._idx = 0

    def start(self):
        self._running = True
        self._tick()

    def stop(self):
        self._running = False
        self.configure(text="")

    def _tick(self):
        if not self._running: return
        self.configure(text=SPINNER_FRAMES[self._idx % len(SPINNER_FRAMES)])
        self._idx += 1
        self.after(80, self._tick)


# ── Progress bar ───────────────────────────────────────────────────────────
class ProgressBar(tk.Frame):
    def __init__(self, parent, height=6, **kw):
        super().__init__(parent, bg=kw.pop("bg", CARD2),
                         height=height, **kw)
        self._height = height
        self._pct    = 0.0
        self._color  = ACCENT
        self._canvas = tk.Canvas(self, height=height, bg=CARD2,
                                 bd=0, highlightthickness=0)
        self._canvas.pack(fill="both", expand=True)
        self._bar = self._canvas.create_rectangle(0,0,0,height, fill=ACCENT, width=0)
        self._canvas.bind("<Configure>", lambda _: self._redraw())

    def set(self, pct, color=None):
        self._pct = max(0, min(100, pct))
        if color: self._color = color
        self._canvas.itemconfig(self._bar, fill=self._color)
        self._redraw()

    def _redraw(self):
        w = self._canvas.winfo_width()
        self._canvas.coords(self._bar, 0, 0, w * self._pct / 100, self._height)


# ── File drop zone ─────────────────────────────────────────────────────────
class DropZone(tk.Frame):
    def __init__(self, parent, on_file, **kw):
        super().__init__(parent, bg=CARD, highlightthickness=2,
                         highlightbackground=BORDER, **kw)
        self._on_file = on_file
        self._path    = None
        self._enabled = True
        self._build()

        # Drag-and-drop (works if tkinterdnd2 is installed)
        try:
            self.drop_target_register("DND_Files")
            self.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

        self.bind("<Enter>", lambda _: self._hover(True))
        self.bind("<Leave>", lambda _: self._hover(False))

    def _build(self):
        self._inner = tk.Frame(self, bg=CARD, padx=24, pady=20)
        self._inner.pack(fill="both", expand=True)

        left = tk.Frame(self._inner, bg=CARD)
        left.pack(side="left", fill="x", expand=True)

        self._icon = tk.Label(left, text="🎬", font=(F,28), bg=CARD, fg=TEXT2)
        self._icon.pack(anchor="w")

        self._name_lbl = tk.Label(left, text="No file selected",
                                  font=(F,13,"bold"), bg=CARD, fg=TEXT, anchor="w")
        self._name_lbl.pack(anchor="w", pady=(6,2))

        self._meta_lbl = tk.Label(left, text="Click Select File or drop a video here",
                                  font=(F,10), bg=CARD, fg=TEXT2, anchor="w")
        self._meta_lbl.pack(anchor="w")

        self._browse_btn = flat_btn(self._inner, "Select File", self._browse,
                                    bg=ACCENT, fg="#ffffff", hbg=ACCENT_H,
                                    font=(F,11,"bold"), padx=18, pady=10)
        self._browse_btn.pack(side="right", padx=(16,0))

    def _hover(self, on):
        if not self._enabled: return
        color = ACCENT if on else BORDER
        self.configure(highlightbackground=color)

    def _browse(self):
        if not self._enabled: return
        path = filedialog.askopenfilename(
            title="Select video file",
            filetypes=[("Video files","*.mp4 *.mov *.avi *.mkv *.webm *.m4v *.MOV *.MP4"),
                       ("All files","*.*")])
        if path: self.set_file(path)

    def _on_drop(self, event):
        path = event.data.strip().strip("{}")
        if path and self._enabled: self.set_file(path)

    def set_file(self, path):
        self._path = path
        p = Path(path)
        size = p.stat().st_size / 1024 / 1024 if p.exists() else 0
        ext  = p.suffix.upper().lstrip(".")
        self._name_lbl.configure(text=p.name, fg=TEXT)
        self._meta_lbl.configure(
            text=f"{ext}  •  {size:.1f} MB  •  {p.parent}", fg=TEXT2)
        self._icon.configure(text=FORMAT_ICONS.get(ext, "🎬"))
        self.configure(highlightbackground=ACCENT)
        self._on_file(path)

    def set_enabled(self, enabled):
        self._enabled = enabled
        cursor = "hand2" if enabled else "arrow"
        fg_btn = "#ffffff" if enabled else MUTED
        bg_btn = ACCENT   if enabled else CARD2
        self._browse_btn.configure(cursor=cursor, fg=fg_btn, bg=bg_btn)
        self._browse_btn._bg  = bg_btn
        self._browse_btn._hbg = ACCENT_H if enabled else CARD2

    @property
    def path(self): return self._path


# ── Status banner ──────────────────────────────────────────────────────────
STATE_COLORS = {
    IDLE:       (TEXT2,  "●  Ready"),
    CONVERTING: (ACCENT, "◎  Converting…"),
    DONE:       (SUCCESS,"✓  Completed"),
    FAILED:     (ERROR,  "✕  Error"),
}

class StatusBanner(tk.Frame):
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=CARD, **kw)
        inner = tk.Frame(self, bg=CARD, padx=20, pady=16)
        inner.pack(fill="both", expand=True)

        # Top row: spinner + state label + pct
        top = tk.Frame(inner, bg=CARD)
        top.pack(fill="x")

        self._spinner = Spinner(top, bg=CARD)
        self._spinner.pack(side="left", padx=(0,8))

        self._state_lbl = tk.Label(top, text="●  Ready", font=(F,13,"bold"),
                                   bg=CARD, fg=TEXT2, anchor="w")
        self._state_lbl.pack(side="left", fill="x", expand=True)

        self._pct_lbl = tk.Label(top, text="", font=(F,13,"bold"),
                                 bg=CARD, fg=ACCENT)
        self._pct_lbl.pack(side="right")

        # Progress bar
        self._bar = ProgressBar(inner, height=5)
        self._bar.pack(fill="x", pady=(12,8))

        # Detail text
        self._detail_lbl = tk.Label(inner, text="", font=(F,10),
                                    bg=CARD, fg=TEXT2, anchor="w")
        self._detail_lbl.pack(anchor="w")

    def update(self, state, pct=0, detail=""):
        color, label = STATE_COLORS.get(state, (TEXT2, state))
        self._state_lbl.configure(text=label, fg=color)
        self._pct_lbl.configure(text=f"{pct:.0f}%" if pct > 0 else "", fg=color)
        self._detail_lbl.configure(text=detail)

        bar_color = {IDLE: MUTED, CONVERTING: ACCENT, DONE: SUCCESS, FAILED: ERROR}.get(state, ACCENT)
        self._bar.set(pct, color=bar_color)

        if state == CONVERTING:
            self._spinner.start()
        else:
            self._spinner.stop()


# ── Main App ───────────────────────────────────────────────────────────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Video Converter")
        self.configure(bg=BG)
        self.resizable(True, True)

        self._ffmpeg    = find_ffmpeg()
        self._state     = IDLE
        self._process   = None
        self._jobs      = []
        self._job_idx   = 0
        self._outdir    = None

        # Collect all lockable controls
        self._lockable  = []

        self._build()
        self.after(150, self._check_ffmpeg)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ww, wh = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"{max(ww,780)}x{max(wh,600)}+{(sw-max(ww,780))//2}+{(sh-max(wh,600))//2}")
        self.minsize(700, 560)

    # ── Build ──────────────────────────────────────────────────────────────
    def _build(self):
        # Sidebar — fixed width, full height
        sb = tk.Frame(self, bg=SIDEBAR, width=210)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        self._build_sidebar(sb)

        # Main — scrollable canvas so content never gets cut off vertically
        main_outer = tk.Frame(self, bg=BG)
        main_outer.pack(side="left", fill="both", expand=True)

        self._canvas = tk.Canvas(main_outer, bg=BG, highlightthickness=0)
        self._scrollbar = tk.Scrollbar(main_outer, orient="vertical",
                                       command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=self._scrollbar.set)

        self._scrollbar.pack(side="right", fill="y")
        self._canvas.pack(side="left", fill="both", expand=True)

        # Inner frame inside canvas
        self._inner_frame = tk.Frame(self._canvas, bg=BG)
        self._canvas_window = self._canvas.create_window(
            (0, 0), window=self._inner_frame, anchor="nw")

        # Resize inner frame width when canvas resizes
        self._canvas.bind("<Configure>", self._on_canvas_resize)
        self._inner_frame.bind("<Configure>", self._on_inner_resize)

        # Mouse wheel scrolling
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind_all("<Button-4>",   self._on_mousewheel)
        self._canvas.bind_all("<Button-5>",   self._on_mousewheel)

        self._build_main(self._inner_frame)

    def _on_canvas_resize(self, event):
        # Make inner frame match canvas width
        self._canvas.itemconfig(self._canvas_window, width=event.width)

    def _on_inner_resize(self, event):
        # Update scroll region when content changes size
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        # Hide scrollbar if content fits
        content_h = event.height
        canvas_h  = self._canvas.winfo_height()
        if content_h <= canvas_h:
            self._scrollbar.pack_forget()
        else:
            self._scrollbar.pack(side="right", fill="y")

    def _build_sidebar(self, sb):
        # Logo
        logo = tk.Frame(sb, bg=SIDEBAR, pady=28)
        logo.pack(fill="x")
        tk.Label(logo, text="▶", font=(F,24,"bold"), bg=SIDEBAR,
                 fg=ACCENT).pack()
        tk.Label(logo, text="Video\nConverter", font=(F,12,"bold"),
                 bg=SIDEBAR, fg=TEXT, justify="center").pack(pady=(6,0))
        tk.Label(logo, text="v3.0", font=(F,9),
                 bg=SIDEBAR, fg=MUTED).pack(pady=(2,0))

        divider(sb, bg=SIDEBAR, pady=(0,0))

        # Format selector
        tk.Label(sb, text="OUTPUT FORMAT", font=(F,8,"bold"),
                 bg=SIDEBAR, fg=MUTED).pack(anchor="w", padx=20, pady=(18,8))

        self._fmt_var = tk.StringVar(value="MP4")
        self._fmt_btns = {}
        for fmt in FORMATS:
            row = tk.Frame(sb, bg=SIDEBAR, cursor="hand2")
            row.pack(fill="x", padx=10, pady=2)

            icon_lbl = tk.Label(row, text=FORMAT_ICONS[fmt], font=(F,12),
                                bg=SIDEBAR, fg=MUTED, width=3)
            icon_lbl.pack(side="left", padx=(6,0))

            name_lbl = tk.Label(row, text=fmt, font=(F,11), bg=SIDEBAR,
                                fg=MUTED, anchor="w")
            name_lbl.pack(side="left", fill="x", expand=True, pady=7)

            for w in (row, icon_lbl, name_lbl):
                w.bind("<Button-1>", lambda e, f=fmt: self._set_format(f))
                w.bind("<Enter>",    lambda e, r=row, i=icon_lbl, n=name_lbl:
                       self._fmt_hover(r, i, n, True))
                w.bind("<Leave>",    lambda e, r=row, i=icon_lbl, n=name_lbl:
                       self._fmt_hover(r, i, n, False))

            row._icon, row._name = icon_lbl, name_lbl
            self._fmt_btns[fmt] = row
            self._lockable.append(row)

        self._set_format("MP4")

        divider(sb, bg=SIDEBAR, pady=(14,0))

        # Quality
        tk.Label(sb, text="QUALITY", font=(F,8,"bold"),
                 bg=SIDEBAR, fg=MUTED).pack(anchor="w", padx=20, pady=(14,8))

        self._qual_var = tk.StringVar(value="Medium")
        self._qual_btns = {}
        for q in QUALITY_CRF:
            b = flat_btn(sb, q, lambda qv=q: self._set_quality(qv),
                         bg=SIDEBAR, fg=MUTED, hbg=CARD, font=(F,10), padx=20, pady=6)
            b.pack(fill="x", padx=10, pady=1)
            self._qual_btns[q] = b
            self._lockable.append(b)
        self._set_quality("Medium")

        divider(sb, bg=SIDEBAR, pady=(14,0))

        # Batch toggle
        batch_row = tk.Frame(sb, bg=SIDEBAR)
        batch_row.pack(fill="x", padx=20, pady=(14,0))
        tk.Label(batch_row, text="BATCH MODE", font=(F,8,"bold"),
                 bg=SIDEBAR, fg=MUTED).pack(side="left")
        self._batch_mode = tk.BooleanVar(value=False)
        self._batch_chk = tk.Checkbutton(
            batch_row, variable=self._batch_mode,
            bg=SIDEBAR, activebackground=SIDEBAR,
            fg=ACCENT, selectcolor=SIDEBAR,
            command=self._toggle_batch, cursor="hand2")
        self._batch_chk.pack(side="right")
        self._lockable.append(self._batch_chk)

        # ffmpeg status (bottom)
        self._ffmpeg_lbl = tk.Label(sb, text="Checking ffmpeg…", font=(F,8),
                                    bg=SIDEBAR, fg=MUTED, wraplength=170, justify="center")
        self._ffmpeg_lbl.pack(side="bottom", pady=16, padx=10)

    def _build_main(self, main):
        content = tk.Frame(main, bg=BG)
        content.pack(fill="both", expand=True, padx=28, pady=28)

        # Drop zone
        self._drop = DropZone(content, on_file=self._on_file)
        self._drop.pack(fill="x")
        self._lockable.append(self._drop)

        # Batch list (hidden initially)
        self._batch_list_frame = tk.Frame(content, bg=CARD,
                                          highlightthickness=1,
                                          highlightbackground=BORDER)
        self._batch_lbox = tk.Listbox(self._batch_list_frame,
                                      bg=CARD2, fg=TEXT, font=(F,10),
                                      selectbackground=ACCENT, activestyle="none",
                                      bd=0, highlightthickness=0, relief="flat", height=4)
        self._batch_files = []

        blbl_row = tk.Frame(self._batch_list_frame, bg=CARD, padx=14, pady=8)
        blbl_row.pack(fill="x")
        tk.Label(blbl_row, text="BATCH QUEUE", font=(F,8,"bold"),
                 bg=CARD, fg=MUTED).pack(side="left")

        add_btn = flat_btn(blbl_row, "+ Add", self._batch_add,
                           bg=CARD2, fg=TEXT2, hbg=BORDER, font=(F,9), padx=10, pady=4)
        add_btn.pack(side="right", padx=(6,0))
        rm_btn = flat_btn(blbl_row, "Remove", self._batch_remove,
                          bg=CARD2, fg=TEXT2, hbg=BORDER, font=(F,9), padx=10, pady=4)
        rm_btn.pack(side="right")

        self._batch_lbox.pack(fill="x", padx=14, pady=(0,10))

        # Output folder
        self._gap(content, 14)
        sec = self._section(content, "OUTPUT FOLDER")
        self._outdir_var = tk.StringVar(value="Same folder as input file")
        inner = tk.Frame(sec, bg=CARD, padx=16, pady=12)
        inner.pack(fill="x")
        tk.Label(inner, textvariable=self._outdir_var, font=(F,10),
                 bg=CARD, fg=TEXT, anchor="w").pack(side="left", fill="x", expand=True)
        self._outdir_btn = flat_btn(inner, "Change", self._pick_outdir,
                                    bg=CARD2, fg=TEXT2, hbg=BORDER,
                                    font=(F,9,"bold"), padx=12, pady=5)
        self._outdir_btn.pack(side="right")
        self._lockable.append(self._outdir_btn)

        # Output filename
        self._gap(content, 10)
        sec2 = self._section(content, "OUTPUT FILENAME  (leave blank to keep original name)")
        inner2 = tk.Frame(sec2, bg=CARD, padx=16, pady=10)
        inner2.pack(fill="x")
        self._name_var = tk.StringVar()
        self._name_entry = tk.Entry(inner2, textvariable=self._name_var, font=(F,11),
                                    bg=CARD2, fg=TEXT, insertbackground=ACCENT,
                                    relief="flat", bd=0)
        self._name_entry.pack(fill="x", ipady=4)
        self._lockable.append(self._name_entry)

        # Status banner
        self._gap(content, 14)
        self._status = StatusBanner(content)
        self._status.pack(fill="x")

        # Action buttons
        self._gap(content, 18)
        btn_row = tk.Frame(content, bg=BG)
        btn_row.pack(fill="x")

        self._convert_btn = flat_btn(btn_row, "  Convert  ",
                                     self._start_or_cancel,
                                     bg=ACCENT, fg="#ffffff", hbg=ACCENT_H,
                                     font=(F,13,"bold"), padx=24, pady=14)
        self._convert_btn.pack(side="left")

        self._folder_btn = flat_btn(btn_row, "  Open Folder  ",
                                    self._open_folder,
                                    bg=CARD, fg=TEXT2, hbg=CARD2,
                                    font=(F,11), padx=18, pady=14)
        self._folder_btn.pack(side="left", padx=(10,0))

    def _on_mousewheel(self, event):
        # Cross-platform scroll
        if event.num == 4:
            self._canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self._canvas.yview_scroll(1, "units")
        else:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ── UI helpers ─────────────────────────────────────────────────────────
    def _gap(self, parent, h):
        tk.Frame(parent, bg=BG, height=h).pack(fill="x")

    def _section(self, parent, label):
        tk.Label(parent, text=label, font=(F,8,"bold"),
                 bg=BG, fg=MUTED).pack(anchor="w", pady=(0,5))
        frame = tk.Frame(parent, bg=CARD, highlightthickness=1,
                         highlightbackground=BORDER)
        frame.pack(fill="x")
        return frame

    # ── Format selector ────────────────────────────────────────────────────
    def _set_format(self, fmt):
        if self._state == CONVERTING: return
        self._fmt_var.set(fmt)
        for f, row in self._fmt_btns.items():
            active = f == fmt
            row.configure(bg=CARD if active else SIDEBAR)
            row._icon.configure(fg=ACCENT if active else MUTED,
                                bg=CARD if active else SIDEBAR)
            row._name.configure(fg=TEXT if active else MUTED,
                                font=(F,11,"bold") if active else (F,11),
                                bg=CARD if active else SIDEBAR)

    def _fmt_hover(self, row, icon, name, on):
        if self._state == CONVERTING: return
        active = self._fmt_var.get() == name.cget("text")
        if not active:
            c = CARD2 if on else SIDEBAR
            row.configure(bg=c)
            icon.configure(bg=c)
            name.configure(bg=c)

    def _set_quality(self, q):
        if self._state == CONVERTING: return
        self._qual_var.set(q)
        for qk, btn in self._qual_btns.items():
            active = qk == q
            btn.configure(fg=TEXT if active else MUTED,
                          font=(F,10,"bold") if active else (F,10),
                          bg=CARD if active else SIDEBAR)
            btn._bg  = CARD  if active else SIDEBAR
            btn._hbg = CARD2 if active else CARD

    # ── Batch ──────────────────────────────────────────────────────────────
    def _toggle_batch(self):
        if self._batch_mode.get():
            self._batch_list_frame.pack(fill="x", pady=(14,0),
                                        after=self._drop)
        else:
            self._batch_list_frame.pack_forget()

    def _batch_add(self):
        paths = filedialog.askopenfilenames(
            title="Add files",
            filetypes=[("Video files","*.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                       ("All files","*.*")])
        for p in paths:
            if p not in self._batch_files:
                self._batch_files.append(p)
                self._batch_lbox.insert("end", f"  {Path(p).name}")

    def _batch_remove(self):
        for i in reversed(self._batch_lbox.curselection()):
            self._batch_lbox.delete(i)
            self._batch_files.pop(i)

    # ── File selected ──────────────────────────────────────────────────────
    def _on_file(self, path):
        self._status.update(IDLE, 0, f"Ready to convert  ·  {Path(path).name}")
        stem = Path(path).stem
        self._name_var.set(stem)

    # ── Output folder ──────────────────────────────────────────────────────
    def _pick_outdir(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self._outdir = d
            short = d if len(d) < 50 else "…" + d[-47:]
            self._outdir_var.set(short)

    def _open_folder(self):
        folder = self._outdir
        if not folder and self._drop.path:
            folder = str(Path(self._drop.path).parent)
        if folder and Path(folder).exists():
            subprocess.run(["open", folder])

    # ── Lock / unlock all controls ─────────────────────────────────────────
    def _set_controls_enabled(self, enabled):
        cursor = "" if enabled else "arrow"
        for w in self._lockable:
            try:
                if isinstance(w, tk.Entry):
                    w.configure(state="normal" if enabled else "disabled")
                elif isinstance(w, tk.Checkbutton):
                    w.configure(state="normal" if enabled else "disabled",
                                cursor="hand2" if enabled else "arrow")
                elif isinstance(w, tk.Frame):
                    # Format / quality rows
                    w.configure(cursor="hand2" if enabled else "arrow")
                    for child in w.winfo_children():
                        try: child.configure(cursor="hand2" if enabled else "arrow")
                        except: pass
                else:
                    w.configure(cursor="hand2" if enabled else "arrow")
            except Exception:
                pass
        # Drop zone
        self._drop.set_enabled(enabled)
        # Output dir button
        self._outdir_btn.configure(cursor="hand2" if enabled else "arrow")

    # ── ffmpeg ─────────────────────────────────────────────────────────────
    def _check_ffmpeg(self):
        if self._ffmpeg:
            self._ffmpeg_lbl.configure(text="✓ ffmpeg ready", fg=SUCCESS)
        else:
            self._ffmpeg_lbl.configure(text="⚠ ffmpeg missing", fg=WARN)
            self.after(200, self._prompt_download)

    def _prompt_download(self):
        if messagebox.askyesno(
            "ffmpeg required",
            "ffmpeg is needed to convert videos.\n\n"
            "Download it automatically? (~90 MB, one-time)\n"
            "It will be saved to ~/.videoconverter/ffmpeg"):
            self._download_ffmpeg()
        else:
            self._ffmpeg_lbl.configure(text="⚠ ffmpeg missing", fg=ERROR)

    def _download_ffmpeg(self):
        self._status.update(CONVERTING, 0, "Downloading ffmpeg — one-time setup…")

        def run():
            try:
                FFMPEG_DIR.mkdir(parents=True, exist_ok=True)
                zip_path = FFMPEG_DIR / "ffmpeg.zip"
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode   = ssl.CERT_NONE
                req = urllib.request.Request(FFMPEG_URL, headers={"User-Agent":"Mozilla/5.0"})
                with urllib.request.urlopen(req, context=ctx) as resp, \
                     open(zip_path, "wb") as f:
                    total = int(resp.headers.get("Content-Length", 0))
                    done  = 0
                    while chunk := resp.read(65536):
                        f.write(chunk); done += len(chunk)
                        if total:
                            pct = done / total * 100
                            self.after(0, self._status.update, CONVERTING, pct,
                                       f"Downloading… {done/1024/1024:.1f} / {total/1024/1024:.1f} MB")
                with zipfile.ZipFile(zip_path,"r") as z: z.extractall(FFMPEG_DIR)
                zip_path.unlink(missing_ok=True)
                for f in FFMPEG_DIR.iterdir():
                    if f.is_file() and f.suffix == "" and f != FFMPEG_BIN:
                        f.rename(FFMPEG_BIN); break
                FFMPEG_BIN.chmod(0o755)
                subprocess.run(["xattr","-d","com.apple.quarantine",str(FFMPEG_BIN)],
                               capture_output=True)
                self._ffmpeg = str(FFMPEG_BIN)
                self.after(0, self._status.update, DONE, 100, "ffmpeg ready! Select a file to begin.")
                self.after(0, self._ffmpeg_lbl.configure, {"text":"✓ ffmpeg ready","fg":SUCCESS})
            except Exception as e:
                self.after(0, self._status.update, FAILED, 0, f"Download failed: {e}")
                self.after(0, self._ffmpeg_lbl.configure, {"text":"✗ ffmpeg missing","fg":ERROR})

        threading.Thread(target=run, daemon=True).start()

    # ── Conversion ─────────────────────────────────────────────────────────
    def _start_or_cancel(self):
        if self._state == CONVERTING:
            self._cancel()
        else:
            self._start()

    def _build_jobs(self):
        fmt   = self._fmt_var.get().lower()
        files = list(self._batch_files) if self._batch_mode.get() else []
        if not files and self._drop.path:
            files = [self._drop.path]
        if not files:
            messagebox.showwarning("No file selected", "Please select a video file first.")
            return []
        jobs = []
        for inp in files:
            p    = Path(inp)
            name = self._name_var.get().strip() if len(files)==1 and self._name_var.get().strip() else p.stem
            odir = Path(self._outdir) if self._outdir else p.parent
            out  = odir / f"{name}.{fmt}"
            if out.resolve() == p.resolve():
                out = odir / f"{name}_converted.{fmt}"
            jobs.append((str(inp), str(out)))
        return jobs

    def _start(self):
        if not self._ffmpeg:
            self._prompt_download(); return

        jobs = self._build_jobs()
        if not jobs: return

        existing = [o for _, o in jobs if Path(o).exists()]
        if existing:
            names = "\n".join(f"  • {Path(e).name}" for e in existing[:4])
            if len(existing) > 4: names += f"\n  …and {len(existing)-4} more"
            if not messagebox.askyesno("File already exists",
                                       f"These files will be overwritten:\n\n{names}\n\nContinue?"):
                return

        self._jobs    = jobs
        self._job_idx = 0
        self._state   = CONVERTING

        self._convert_btn.configure(text="  Cancel  ", bg=ERROR, fg="#ffffff")
        self._convert_btn._bg  = ERROR
        self._convert_btn._hbg = "#cc4444"
        self._set_controls_enabled(False)
        self._run_next()

    def _run_next(self):
        if self._job_idx >= len(self._jobs):
            self._on_all_done(); return

        inp, out = self._jobs[self._job_idx]
        n, total = self._job_idx + 1, len(self._jobs)
        prefix   = f"[{n}/{total}]  " if total > 1 else ""

        fmt   = self._fmt_var.get()
        qual  = self._qual_var.get()
        flags = list(FORMAT_FLAGS[fmt])
        crf   = QUALITY_CRF.get(qual)
        if crf:
            if "-crf" in flags:
                flags[flags.index("-crf")+1] = crf
            elif "-qscale:v" in flags:
                flags[flags.index("-qscale:v")+1] = {"18":"1","23":"3","28":"5"}.get(crf,"3")

        cmd = [self._ffmpeg, "-i", inp] + flags + ["-progress","pipe:2","-y", out]

        self._status.update(CONVERTING, 0,
                            f"{prefix}{Path(inp).name}  →  {Path(out).name}")
        threading.Thread(target=self._run_ffmpeg,
                         args=(cmd, prefix), daemon=True).start()

    def _run_ffmpeg(self, cmd, prefix):
        try:
            self._process = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                text=True, bufsize=1)
            dur = None
            for line in self._process.stderr:
                line = line.strip()
                if dur is None: dur = parse_duration(line)
                t = parse_time(line)
                if t and dur:
                    pct = min(99, t / dur * 100)
                    rem = max(0, int(dur - t))
                    inp_name = Path(self._jobs[self._job_idx][0]).name
                    out_name = Path(self._jobs[self._job_idx][1]).name
                    detail   = (f"{prefix}{inp_name}  →  {out_name}"
                                f"    {int(t)}s / {int(dur)}s  ·  ~{rem}s left")
                    self.after(0, self._status.update, CONVERTING, pct, detail)
            self._process.wait()
            rc = self._process.returncode
        except Exception as e:
            self.after(0, self._on_error, str(e)); return

        if rc == 0:
            self.after(0, self._on_job_ok)
        elif self._state == CONVERTING:
            self.after(0, self._on_error, f"ffmpeg exited with code {rc}")

    def _on_job_ok(self):
        self._job_idx += 1
        self._run_next()

    def _on_all_done(self):
        self._state = DONE
        n  = len(self._jobs)
        mb = sum(Path(o).stat().st_size/1024/1024
                 for _, o in self._jobs if Path(o).exists())
        self._status.update(DONE, 100,
                            f"{n} file{'s' if n>1 else ''} converted  ·  {mb:.1f} MB total output")
        self._reset_btn()
        self._set_controls_enabled(True)

        # Success dialog
        out_path = self._jobs[-1][1] if self._jobs else ""
        msg = (f"Successfully converted {n} file{'s' if n>1 else ''}!\n\n"
               f"Saved to:\n{Path(out_path).parent}")
        messagebox.showinfo("Conversion complete ✓", msg)

    def _on_error(self, msg):
        self._state = FAILED
        self._status.update(FAILED, 0, msg)
        self._reset_btn()
        self._set_controls_enabled(True)
        messagebox.showerror("Conversion failed", f"An error occurred:\n\n{msg}")

    def _cancel(self):
        self._state = IDLE
        if self._process and self._process.poll() is None:
            self._process.terminate()
        self._status.update(IDLE, 0, "Conversion cancelled.")
        self._reset_btn()
        self._set_controls_enabled(True)

    def _reset_btn(self):
        self._convert_btn.configure(text="  Convert  ", bg=ACCENT, fg="#ffffff")
        self._convert_btn._bg  = ACCENT
        self._convert_btn._hbg = ACCENT_H

    def _on_close(self):
        if self._state == CONVERTING:
            if messagebox.askokcancel("Quit", "Conversion in progress.\nQuit and cancel?"):
                self._cancel(); self.destroy()
        else:
            self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()
