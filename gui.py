#!/usr/bin/env python3
"""
Beginner-Friendly Graphical User Interface for the File Recovery System (RFS1).

Built purely with Python's standard library (tkinter / ttk) — zero external
dependencies required.
"""

import ctypes
import io
import os
import sys
import threading
import tkinter as tk
from contextlib import redirect_stdout
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import file_recovery_system as rfs


# ----------------------------------------------------------------------------
# Modern Soft-Contrast Palette
# ----------------------------------------------------------------------------
PALETTE = {
    "bg": "#0b1120",            # Deep Midnight Canvas
    "sidebar": "#111827",       # Slate 900 Sidebar
    "surface": "#162032",       # Elevated Card
    "surface_alt": "#1e293b",   # Secondary Surface / Hover
    "input": "#090f1c",         # Input / Monospace Well
    "border": "#273449",        # Subtle Divider
    "border_hi": "#3b82f6",     # Focus Border
    "text": "#f1f5f9",          # Primary Text
    "text_soft": "#cbd5e1",     # Body Copy
    "muted": "#8b9bb4",         # Caption / Muted
    "accent": "#38bdf8",        # Sky 400
    "accent_btn": "#0284c7",    # Sky 600
    "accent_hover": "#0369a1",  # Sky 700
    "green": "#22c55e",
    "green_soft": "#14532d",
    "green_fg": "#bbf7d0",
    "amber": "#f59e0b",
    "amber_soft": "#78350f",
    "amber_fg": "#fef3c7",
    "red": "#ef4444",
    "red_soft": "#7f1d1d",
    "red_fg": "#fecaca",
    "orange": "#f97316",
    "orange_soft": "#7c2d12",
    "orange_fg": "#ffedd5",
    "purple": "#a855f7",        # Superblock
    "indigo": "#6366f1",        # Inodes
    "violet": "#8b5cf6",        # Bitmap
    "empty": "#1f2b3f",         # Empty zeroed block
    "highlight": "#fde047",     # Selected file highlight
    "disabled_bg": "#1a2333",
    "disabled_fg": "#475569",
    "select_bg": "#1d4ed8",
}


def enable_windows_dpi_awareness():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def format_hex_dump(data: bytes, base_offset: int = 0, max_bytes: int = 512) -> str:
    """Format bytes as offset | hex | ASCII."""
    chunk = data[:max_bytes]
    lines = []
    for off in range(0, len(chunk), 16):
        row = chunk[off:off + 16]
        hex_left = " ".join(f"{b:02X}" for b in row[:8])
        hex_right = " ".join(f"{b:02X}" for b in row[8:])
        hex_part = f"{hex_left:<23}  {hex_right:<23}"
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        lines.append(f"{base_offset + off:06X}  {hex_part}  |{ascii_part}|")
    if len(data) > max_bytes:
        lines.append(f"... ({len(data) - max_bytes:,} more bytes omitted)")
    return "\n".join(lines) if lines else "(empty)"


def detect_magic_label(raw: bytes) -> str:
    """Identify known file signatures or superblock magic in raw block bytes."""
    if raw.startswith(rfs.MAGIC):
        return f"RFS2 Superblock Signature ({rfs.MAGIC.decode()!r})"
    for ext, header, _ in rfs.SIGNATURES:
        if raw.startswith(header):
            return f"{ext.upper()} File Header Detected ({header[:4].hex(' ').upper()})"
    if not any(raw):
        return "All Zeroes (Completely Empty / Securely Wiped)"
    return "Raw File Data / Text Bytes"


def fmt_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{num_bytes} B"


# ----------------------------------------------------------------------------
# Lightweight Reusable UI Primitives (Tooltip & Smooth Hover Button)
# ----------------------------------------------------------------------------
class Tooltip:
    """Clean, delayed floating tooltip that never gets stuck."""

    def __init__(self, widget, text: str, delay_ms: int = 450):
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._after_id = None
        self._tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None):
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self):
        if self._after_id:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        if self._tip or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_rootx() + 14
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self._tip = tk.Toplevel(self.widget)
        self._tip.wm_overrideredirect(True)
        self._tip.wm_geometry(f"+{x}+{y}")
        self._tip.configure(bg=PALETTE["border_hi"])
        lbl = tk.Label(
            self._tip,
            text=self.text,
            bg="#0f172a",
            fg=PALETTE["text"],
            justify="left",
            wraplength=280,
            font=("Segoe UI", 8),
            padx=9,
            pady=6,
        )
        lbl.pack(padx=1, pady=1)

    def _hide(self, _event=None):
        self._cancel()
        if self._tip:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class SmoothButton(tk.Button):
    """Flat modern button with smooth hover transitions and clear disabled state."""

    def __init__(
        self,
        parent,
        text,
        command,
        bg=None,
        hover_bg=None,
        fg=None,
        bold=False,
        padx=12,
        pady=6,
        tooltip=None,
        anchor="center",
        font_size=9,
    ):
        self._normal_bg = bg or PALETTE["surface_alt"]
        self._hover_bg = hover_bg or PALETTE["border"]
        self._normal_fg = fg or PALETTE["text"]
        self._is_enabled = True
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=self._normal_bg,
            fg=self._normal_fg,
            activebackground=self._hover_bg,
            activeforeground="white",
            disabledforeground=PALETTE["disabled_fg"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=padx,
            pady=pady,
            anchor=anchor,
            cursor="hand2",
            font=("Segoe UI", font_size, "bold" if bold else "normal"),
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        if tooltip:
            Tooltip(self, tooltip)

    def _on_enter(self, _e=None):
        if self._is_enabled:
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _e=None):
        if self._is_enabled:
            self.configure(bg=self._normal_bg)

    def set_enabled(self, enabled: bool):
        self._is_enabled = enabled
        if enabled:
            self.configure(
                state="normal",
                bg=self._normal_bg,
                fg=self._normal_fg,
                cursor="hand2",
            )
        else:
            self.configure(
                state="disabled",
                bg=PALETTE["disabled_bg"],
                fg=PALETTE["disabled_fg"],
                cursor="arrow",
            )


# ----------------------------------------------------------------------------
# Beginner-Friendly Create File Dialog
# ----------------------------------------------------------------------------
class CreateFileDialog(tk.Toplevel):
    """Modal dialog with 1-click presets, live block calculator, and 3 creation modes."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Create a New File")
        self.configure(bg=PALETTE["bg"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.result = None

        self.mode_var = tk.StringVar(value="text")
        self.name_var = tk.StringVar(value="notes.txt")
        self.host_path_var = tk.StringVar()
        self.synth_type_var = tk.StringVar(value="jpg")
        self.synth_size_var = tk.IntVar(value=12288)

        self._build_ui()
        self._on_mode_change()
        self._center(parent)

    def _center(self, parent):
        self.update_idletasks()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        w, h = self.winfo_width(), self.winfo_height()
        self.geometry(f"+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")

    def _build_ui(self):
        # Header
        head = tk.Frame(self, bg=PALETTE["sidebar"], highlightbackground=PALETTE["border"], highlightthickness=1)
        head.pack(fill="x")
        tk.Label(
            head,
            text="Create File on Virtual Disk",
            font=("Segoe UI", 12, "bold"),
            bg=PALETTE["sidebar"],
            fg=PALETTE["text"],
        ).pack(anchor="w", padx=16, pady=(12, 2))
        max_file_str = fmt_size(rfs.MAX_PTRS * rfs.BLOCK_SIZE)
        tk.Label(
            head,
            text=f"Write plain text, import a file from your PC, or generate a sample JPEG/PNG/PDF (max {max_file_str}).",
            font=("Segoe UI", 8),
            bg=PALETTE["sidebar"],
            fg=PALETTE["muted"],
        ).pack(anchor="w", padx=16, pady=(0, 10))

        body = tk.Frame(self, bg=PALETTE["bg"])
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # Quick Presets for Beginners
        preset_row = tk.Frame(body, bg=PALETTE["bg"])
        preset_row.pack(fill="x", pady=(0, 10))
        tk.Label(preset_row, text="Quick Presets:", bg=PALETTE["bg"], fg=PALETTE["muted"], font=("Segoe UI", 8, "bold")).pack(
            side="left", padx=(0, 8)
        )
        for label, mode, name, stype, sz in [
            ("Text Note", "text", "my_note.txt", "txt", 4096),
            ("Sample JPEG (12 KB)", "synth", "vacation.jpg", "jpg", 12000),
            ("Sample PDF (16 KB)", "synth", "assignment.pdf", "pdf", 16384),
            ("Sample PNG (8 KB)", "synth", "logo.png", "png", 8192),
        ]:
            SmoothButton(
                preset_row,
                label,
                lambda m=mode, n=name, t=stype, s=sz: self._apply_preset(m, n, t, s),
                bg=PALETTE["surface"],
                hover_bg=PALETTE["surface_alt"],
                fg=PALETTE["accent"],
                padx=8,
                pady=3,
                font_size=8,
            ).pack(side="left", padx=3)

        # Source mode selector
        mode_card = tk.Frame(body, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        mode_card.pack(fill="x", pady=(0, 10))
        for val, label in [
            ("text", "Plain Text"),
            ("host", "Import From Computer"),
            ("synth", "Synthetic File (Best for Carving)"),
        ]:
            tk.Radiobutton(
                mode_card,
                text=label,
                variable=self.mode_var,
                value=val,
                command=self._on_mode_change,
                bg=PALETTE["surface"],
                fg=PALETTE["text"],
                selectcolor=PALETTE["bg"],
                activebackground=PALETTE["surface"],
                activeforeground=PALETTE["accent"],
                font=("Segoe UI", 9),
            ).pack(side="left", padx=12, pady=8)

        # Filename field
        tk.Label(body, text="Filename on Virtual Disk (1–31 characters):", bg=PALETTE["bg"], fg=PALETTE["text_soft"], font=("Segoe UI", 9)).pack(
            anchor="w"
        )
        tk.Entry(
            body,
            textvariable=self.name_var,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Consolas", 10),
        ).pack(fill="x", pady=(4, 10), ipady=6)

        # Dynamic panel
        self.mode_container = tk.Frame(body, bg=PALETTE["bg"])
        self.mode_container.pack(fill="both", expand=True)

        # 1. Text panel
        self.text_box = tk.Frame(self.mode_container, bg=PALETTE["bg"])
        tk.Label(self.text_box, text="File Content:", bg=PALETTE["bg"], fg=PALETTE["text_soft"], font=("Segoe UI", 9)).pack(
            anchor="w"
        )
        self.text_widget = tk.Text(
            self.text_box,
            width=58,
            height=7,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Consolas", 10),
            padx=8,
            pady=6,
        )
        self.text_widget.insert("1.0", "Hello! This is a test file stored on the RFS1 virtual disk.\nDelete me and watch my data survive in the block map!\n")
        self.text_widget.pack(fill="both", expand=True, pady=(4, 0))
        self.text_widget.bind("<KeyRelease>", lambda _e: self._update_size_hint())

        # 2. Host panel
        self.host_box = tk.Frame(self.mode_container, bg=PALETTE["bg"])
        tk.Label(
            self.host_box,
            text=f"Pick any file from your PC (up to {fmt_size(rfs.MAX_PTRS * rfs.BLOCK_SIZE)} / {rfs.MAX_PTRS * rfs.BLOCK_SIZE:,} bytes):",
            bg=PALETTE["bg"],
            fg=PALETTE["text_soft"],
            font=("Segoe UI", 9),
        ).pack(anchor="w")
        hrow = tk.Frame(self.host_box, bg=PALETTE["bg"])
        hrow.pack(fill="x", pady=(6, 0))
        tk.Entry(
            hrow,
            textvariable=self.host_path_var,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Consolas", 9),
        ).pack(side="left", fill="x", expand=True, ipady=6)
        SmoothButton(hrow, "Browse...", self._browse_host, bg=PALETTE["surface_alt"]).pack(side="left", padx=(8, 0))

        # 3. Synthetic panel
        self.synth_box = tk.Frame(self.mode_container, bg=PALETTE["bg"])
        tk.Label(
            self.synth_box,
            text="Generates a realistic file with valid Magic Header & Footer bytes:",
            bg=PALETTE["bg"],
            fg=PALETTE["text_soft"],
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 8))
        srow = tk.Frame(self.synth_box, bg=PALETTE["bg"])
        srow.pack(fill="x")
        for t, desc in [("jpg", "JPEG (FF D8 FF)"), ("png", "PNG (89 50 4E)"), ("pdf", "PDF (%PDF)"), ("txt", "Plain Text")]:
            tk.Radiobutton(
                srow,
                text=desc,
                variable=self.synth_type_var,
                value=t,
                command=self._on_synth_type,
                bg=PALETTE["bg"],
                fg=PALETTE["text"],
                selectcolor=PALETTE["surface"],
                activebackground=PALETTE["bg"],
                activeforeground=PALETTE["accent"],
                font=("Segoe UI", 9),
            ).pack(side="left", padx=(0, 10))
        szrow = tk.Frame(self.synth_box, bg=PALETTE["bg"])
        szrow.pack(fill="x", pady=(10, 0))
        tk.Label(szrow, text="Size (bytes):", bg=PALETTE["bg"], fg=PALETTE["text_soft"], font=("Segoe UI", 9)).pack(side="left")
        tk.Spinbox(
            szrow,
            from_=64,
            to=rfs.MAX_PTRS * rfs.BLOCK_SIZE,
            increment=rfs.BLOCK_SIZE,
            textvariable=self.synth_size_var,
            command=self._update_size_hint,
            width=10,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            buttonbackground=PALETTE["surface_alt"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Consolas", 10),
        ).pack(side="left", padx=8)
        tk.Label(
            szrow,
            text=f"({fmt_size(rfs.BLOCK_SIZE)} = 1 block, max {fmt_size(rfs.MAX_PTRS * rfs.BLOCK_SIZE)} = {rfs.MAX_PTRS} blocks)",
            bg=PALETTE["bg"],
            fg=PALETTE["muted"],
            font=("Segoe UI", 8),
        ).pack(side="left")

        # Size hint + Footer buttons
        self.size_hint = tk.Label(body, text="", bg=PALETTE["bg"], fg=PALETTE["accent"], font=("Consolas", 8))
        self.size_hint.pack(anchor="w", pady=(10, 6))

        btn_row = tk.Frame(body, bg=PALETTE["bg"])
        btn_row.pack(fill="x", pady=(4, 0))
        SmoothButton(btn_row, "Cancel", self.destroy, bg=PALETTE["surface"], padx=16).pack(side="right")
        SmoothButton(
            btn_row,
            "Create File",
            self._submit,
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=20,
        ).pack(side="right", padx=(0, 8))

    def _apply_preset(self, mode, name, stype, size):
        self.mode_var.set(mode)
        self.name_var.set(name)
        self.synth_type_var.set(stype)
        self.synth_size_var.set(size)
        self._on_mode_change()

    def _on_mode_change(self):
        for box in (self.text_box, self.host_box, self.synth_box):
            box.pack_forget()
        mode = self.mode_var.get()
        if mode == "text":
            self.text_box.pack(fill="both", expand=True)
        elif mode == "host":
            self.host_box.pack(fill="both", expand=True)
        else:
            self.synth_box.pack(fill="both", expand=True)
        self._update_size_hint()

    def _on_synth_type(self):
        ext = self.synth_type_var.get()
        base = os.path.splitext(self.name_var.get().strip())[0] or "sample"
        self.name_var.set(f"{base}.{ext}")
        self._update_size_hint()

    def _browse_host(self):
        path = filedialog.askopenfilename(title=f"Select file to import (max {fmt_size(rfs.MAX_PTRS * rfs.BLOCK_SIZE)})")
        if path:
            self.host_path_var.set(path)
            self.name_var.set(os.path.basename(path)[:31])
            self._update_size_hint()

    def _update_size_hint(self):
        mode = self.mode_var.get()
        size = None
        if mode == "text":
            size = len(self.text_widget.get("1.0", "end-1c").encode("utf-8"))
        elif mode == "host":
            p = self.host_path_var.get().strip()
            if p and os.path.isfile(p):
                size = os.path.getsize(p)
        else:
            try:
                size = int(self.synth_size_var.get())
            except Exception:
                size = 0
        if size is not None:
            blocks = max(1, rfs.ceil_div(size, rfs.BLOCK_SIZE))
            status = "OK" if blocks <= rfs.MAX_PTRS else f"TOO LARGE (max {rfs.MAX_PTRS} blocks)"
            self.size_hint.configure(
                text=f"Estimated storage: {size:,} bytes ({fmt_size(size)}) -> {blocks} block(s) of {fmt_size(rfs.BLOCK_SIZE)}  [{status}]",
                fg=PALETTE["accent"] if blocks <= rfs.MAX_PTRS else PALETTE["red"],
            )
        else:
            self.size_hint.configure(text="Select a file to see block allocation estimate.", fg=PALETTE["muted"])

    def _submit(self):
        name = self.name_var.get().strip()
        if not name or len(name.encode()) > 31:
            messagebox.showerror("Invalid Name", "Filename must be 1–31 UTF-8 bytes.", parent=self)
            return
        mode = self.mode_var.get()
        try:
            if mode == "text":
                content = self.text_widget.get("1.0", "end-1c").encode("utf-8")
            elif mode == "host":
                path = self.host_path_var.get().strip()
                if not path or not os.path.isfile(path):
                    messagebox.showerror("Missing File", "Please pick a valid file from your computer.", parent=self)
                    return
                with open(path, "rb") as f:
                    content = f.read()
            else:
                size = int(self.synth_size_var.get())
                if size < 32 or size > rfs.MAX_PTRS * rfs.BLOCK_SIZE:
                    raise ValueError(f"Size must be 32 – {rfs.MAX_PTRS * rfs.BLOCK_SIZE} bytes.")
                seed = int(datetime.now().timestamp() * 1000) & 0xFFFF
                t = self.synth_type_var.get()
                if t == "jpg":
                    content = rfs.make_jpeg(size, seed)
                elif t == "png":
                    content = rfs.make_png(size, seed)
                elif t == "pdf":
                    content = rfs.make_pdf(size, seed)
                else:
                    content = rfs.make_text(size, seed)
        except Exception as exc:
            messagebox.showerror("Error", str(exc), parent=self)
            return

        if len(content) > rfs.MAX_PTRS * rfs.BLOCK_SIZE:
            messagebox.showerror(
                "File Too Large",
                f"File is {len(content):,} bytes (limit is {rfs.MAX_PTRS * rfs.BLOCK_SIZE:,} bytes).",
                parent=self,
            )
            return
        self.result = (name, content)
        self.destroy()


# ----------------------------------------------------------------------------
# File Inspector Popup
# ----------------------------------------------------------------------------
class FileInspectorDialog(tk.Toplevel):
    """Clean dialog to inspect file metadata, readable text preview, and hex dump."""

    def __init__(self, parent, title: str, meta_text: str, raw: bytes):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=PALETTE["bg"])
        self.geometry("760x540")
        self.transient(parent)

        top = tk.Frame(self, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        top.pack(fill="x", padx=14, pady=(14, 10))
        tk.Label(
            top,
            text=meta_text,
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            justify="left",
            font=("Consolas", 9),
            padx=12,
            pady=10,
        ).pack(anchor="w")

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        for tab_title, content, color, wrap in [
            ("Readable Text Preview", raw.decode("utf-8", errors="replace"), PALETTE["text"], "word"),
            ("Raw Hex & ASCII Dump (first 4 KB)", format_hex_dump(raw, max_bytes=4096), "#7dd3fc", "none"),
        ]:
            frame = tk.Frame(nb, bg=PALETTE["input"])
            nb.add(frame, text=f"  {tab_title}  ")
            txt = tk.Text(
                frame,
                bg=PALETTE["input"],
                fg=color,
                font=("Consolas", 9),
                relief="flat",
                wrap=wrap,
                padx=8,
                pady=8,
            )
            txt.insert("1.0", content)
            txt.configure(state="disabled")
            sc = ttk.Scrollbar(frame, command=txt.yview)
            txt.configure(yscrollcommand=sc.set)
            sc.pack(side="right", fill="y")
            txt.pack(fill="both", expand=True)


# ----------------------------------------------------------------------------
# Main Application Window
# ----------------------------------------------------------------------------
class FileRecoveryGUI(tk.Tk):
    """Modern, beginner-friendly GUI for the RFS1 File Recovery System."""

    GRID_COLS = 32
    GRID_ROWS = 16  # 512 blocks

    def __init__(self, initial_image: str = "disk.img"):
        super().__init__()
        self.title("RFS1 Studio — File Recovery System Simulator")
        self.geometry("1360x840")
        self.minsize(1140, 720)
        self.configure(bg=PALETTE["bg"])

        self.disk_path = os.path.abspath(initial_image)
        self.disk = None
        self.selected_inode_idx = None
        self.selected_block_idx = 0
        self.hovered_block_idx = None
        self.block_rects = {}
        self.block_to_rect = {}
        self.block_owner_map = {}

        self.filter_var = tk.StringVar(value="ALL")
        self.search_var = tk.StringVar()
        self.inspector_mode = tk.StringVar(value="simple")
        self.carve_outdir_var = tk.StringVar(value=os.path.abspath("carved"))
        self.demo_workdir_var = tk.StringVar(value=os.path.abspath("demo_output"))

        self.carve_results = []
        self.last_demo_bars = []
        self._toast_after_id = None
        self.active_page = None
        self.nav_buttons = {}
        self.pages = {}
        self.ctx_buttons = {}

        self._configure_styles()
        self._build_layout()
        self._bind_shortcuts()

        self._load_or_init_disk(self.disk_path, silent=True)
        self.show_page("learn")

    # ------------------------------------------------------------------------
    # Styles & Shortcuts
    # ------------------------------------------------------------------------
    def _configure_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("TNotebook", background=PALETTE["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=PALETTE["surface"],
            foreground=PALETTE["muted"],
            padding=[12, 6],
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PALETTE["accent_btn"])],
            foreground=[("selected", "white")],
        )

        style.configure(
            "Treeview",
            background=PALETTE["input"],
            foreground=PALETTE["text"],
            fieldbackground=PALETTE["input"],
            rowheight=28,
            borderwidth=0,
            font=("Consolas", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=PALETTE["surface"],
            foreground=PALETTE["accent"],
            relief="flat",
            padding=[6, 6],
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", PALETTE["select_bg"])],
            foreground=[("selected", "white")],
        )
        style.configure(
            "Usage.Horizontal.TProgressbar",
            troughcolor=PALETTE["input"],
            background=PALETTE["accent"],
            borderwidth=0,
            thickness=7,
        )

    def _bind_shortcuts(self):
        self.bind("<Control-n>", lambda _e: self.action_create_file())
        self.bind("<Control-o>", lambda _e: self.action_open_disk())
        self.bind("<F5>", lambda _e: self.refresh_all())

    # ------------------------------------------------------------------------
    # App Shell: Left Sidebar + Right Main Content + Toast Banner
    # ------------------------------------------------------------------------
    def _build_layout(self):
        # Left Sidebar Navigation (wide enough for 125%-150% Windows DPI scaling)
        sidebar = tk.Frame(self, width=252, bg=PALETTE["sidebar"], highlightbackground=PALETTE["border"], highlightthickness=1)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # Brand Header
        brand = tk.Frame(sidebar, bg=PALETTE["sidebar"])
        brand.pack(fill="x", padx=14, pady=(14, 10))
        badge = tk.Label(
            brand,
            text="RFS2",
            bg=PALETTE["accent_btn"],
            fg="white",
            font=("Consolas", 9, "bold"),
            padx=6,
            pady=2,
        )
        badge.pack(side="left")
        tk.Label(
            brand,
            text="Recovery Studio",
            bg=PALETTE["sidebar"],
            fg=PALETTE["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left", padx=(8, 0))

        tk.Label(
            sidebar,
            text="VIRTUAL OS FILE SYSTEM LAB",
            bg=PALETTE["sidebar"],
            fg=PALETTE["muted"],
            font=("Segoe UI", 7, "bold"),
        ).pack(anchor="w", padx=14, pady=(0, 8))

        # Navigation Items
        nav_items = [
            ("learn", "  Quick Start & Labs", "Interactive step-by-step demos for beginners"),
            ("explorer", "  Disk Explorer", "Create, delete, recover files & inspect all 512 blocks"),
            ("carve", "  File Carving Lab", "Recover JPEG, PNG & PDF without an inode table"),
            ("demo", "  5-Scenario Report", "Run all 5 OS experiments & view success-rate chart"),
        ]
        for key, title, tip in nav_items:
            btn = SmoothButton(
                sidebar,
                title,
                lambda k=key: self.show_page(k),
                bg=PALETTE["sidebar"],
                hover_bg=PALETTE["surface_alt"],
                fg=PALETTE["text_soft"],
                anchor="w",
                padx=12,
                pady=8,
                font_size=9,
                tooltip=tip,
            )
            btn.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[key] = btn

        # Spacer
        tk.Frame(sidebar, bg=PALETTE["sidebar"]).pack(fill="both", expand=True)

        # Disk Status Widget pinned at bottom of sidebar
        disk_box = tk.Frame(sidebar, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        disk_box.pack(fill="x", padx=12, pady=(8, 12))

        tk.Label(
            disk_box, text="ACTIVE VIRTUAL DISK", bg=PALETTE["surface"], fg=PALETTE["muted"], font=("Segoe UI", 7, "bold")
        ).pack(anchor="w", padx=10, pady=(8, 2))
        self.sidebar_disk_name = tk.Label(
            disk_box, text="disk.img", bg=PALETTE["surface"], fg=PALETTE["accent"], font=("Consolas", 9, "bold")
        )
        self.sidebar_disk_name.pack(anchor="w", padx=10)
        self.sidebar_usage_lbl = tk.Label(
            disk_box, text="0 / 494 data blocks used", bg=PALETTE["surface"], fg=PALETTE["text_soft"], font=("Segoe UI", 8)
        )
        self.sidebar_usage_lbl.pack(anchor="w", padx=10, pady=(2, 4))
        self.sidebar_usage_bar = ttk.Progressbar(disk_box, style="Usage.Horizontal.TProgressbar", mode="determinate")
        self.sidebar_usage_bar.pack(fill="x", padx=10, pady=(0, 8))

        qrow = tk.Frame(disk_box, bg=PALETTE["surface"])
        qrow.pack(fill="x", padx=8, pady=(0, 8))
        SmoothButton(
            qrow,
            "New Disk",
            self.action_format_new,
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=8,
            pady=4,
            font_size=8,
            tooltip="Format a fresh empty 2 MB RFS2 virtual disk image",
        ).pack(side="left", fill="x", expand=True, padx=2)
        SmoothButton(
            qrow,
            "Open .img",
            self.action_open_disk,
            bg=PALETTE["surface_alt"],
            padx=8,
            pady=4,
            font_size=8,
            tooltip="Open an existing .img virtual disk (Ctrl+O)",
        ).pack(side="left", fill="x", expand=True, padx=2)

        SmoothButton(
            disk_box,
            "Load 5 Sample Files",
            self.action_load_samples,
            bg="#0f766e",
            hover_bg="#115e59",
            fg="white",
            padx=8,
            pady=5,
            font_size=8,
            tooltip="Quickly populate this disk with 5 sample files (JPEG, PNG, PDF, TXT)",
        ).pack(fill="x", padx=10, pady=(0, 10))

        # Main Content Area
        self.main_area = tk.Frame(self, bg=PALETTE["bg"])
        self.main_area.pack(side="left", fill="both", expand=True)

        # Non-blocking Toast Banner (hidden until needed)
        self.toast_frame = tk.Frame(self.main_area, bg=PALETTE["accent_btn"])
        self.toast_label = tk.Label(
            self.toast_frame,
            text="",
            bg=PALETTE["accent_btn"],
            fg="white",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=14,
            pady=7,
        )
        self.toast_label.pack(side="left", fill="x", expand=True)
        self.toast_close = tk.Button(
            self.toast_frame,
            text="✕",
            command=self._hide_toast,
            bg=PALETTE["accent_btn"],
            fg="white",
            activebackground=PALETTE["accent_hover"],
            activeforeground="white",
            relief="flat",
            bd=0,
            padx=10,
            cursor="hand2",
        )
        self.toast_close.pack(side="right")

        # Page container
        self.page_container = tk.Frame(self.main_area, bg=PALETTE["bg"])
        self.page_container.pack(fill="both", expand=True, padx=16, pady=12)

        self._build_learn_page()
        self._build_explorer_page()
        self._build_carve_page()
        self._build_demo_page()

    def show_toast(self, message: str, kind: str = "info", duration_ms: int = 4500):
        colors = {
            "info": (PALETTE["accent_btn"], "white"),
            "success": ("#15803d", "white"),
            "warn": ("#b45309", "white"),
            "error": ("#b91c1c", "white"),
        }
        bg, fg = colors.get(kind, colors["info"])
        self.toast_frame.configure(bg=bg)
        self.toast_label.configure(text=message, bg=bg, fg=fg)
        self.toast_close.configure(bg=bg, fg=fg, activebackground=bg)
        self.toast_frame.pack(fill="x", before=self.page_container)
        if self._toast_after_id:
            self.after_cancel(self._toast_after_id)
        if duration_ms > 0:
            self._toast_after_id = self.after(duration_ms, self._hide_toast)

    def _hide_toast(self):
        self.toast_frame.pack_forget()
        self._toast_after_id = None

    def show_page(self, key: str):
        if self.active_page == key:
            return
        for k, frame in self.pages.items():
            frame.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        self.active_page = key

        for k, btn in self.nav_buttons.items():
            if k == key:
                btn._normal_bg = PALETTE["accent_btn"]
                btn._hover_bg = PALETTE["accent_hover"]
                btn._normal_fg = "white"
                btn.configure(bg=PALETTE["accent_btn"], fg="white", font=("Segoe UI", 9, "bold"))
            else:
                btn._normal_bg = PALETTE["sidebar"]
                btn._hover_bg = PALETTE["surface_alt"]
                btn._normal_fg = PALETTE["text_soft"]
                btn.configure(bg=PALETTE["sidebar"], fg=PALETTE["text_soft"], font=("Segoe UI", 9, "normal"))

        if key == "explorer":
            self.after(20, self._draw_block_map)

    # ------------------------------------------------------------------------
    # PAGE 1: Quick Start & Interactive Guided Labs (Beginner Friendly!)
    # ------------------------------------------------------------------------
    def _build_learn_page(self):
        page = tk.Frame(self.page_container, bg=PALETTE["bg"])
        self.pages["learn"] = page

        # Hero Card
        hero = tk.Frame(page, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        hero.pack(fill="x", pady=(0, 12))
        hero_inner = tk.Frame(hero, bg=PALETTE["surface"])
        hero_inner.pack(fill="x", padx=20, pady=16)

        left = tk.Frame(hero_inner, bg=PALETTE["surface"])
        left.pack(side="left", fill="x", expand=True)
        tk.Label(
            left,
            text="Welcome to RFS1 File Recovery Studio",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left,
            text=(
                "See how operating systems actually store, delete, overwrite, and recover files on a 2 MB virtual disk.\n"
                "Pick any guided lab below to try a real recovery scenario in one click — or jump straight into Disk Explorer."
            ),
            bg=PALETTE["surface"],
            fg=PALETTE["text_soft"],
            justify="left",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(6, 0))

        SmoothButton(
            hero_inner,
            "Open Disk Explorer  →",
            lambda: self.show_page("explorer"),
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=16,
            pady=10,
            font_size=10,
        ).pack(side="right", padx=(16, 0))

        # Visual Disk Anatomy Strip
        anat = tk.Frame(page, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        anat.pack(fill="x", pady=(0, 12))
        tk.Label(
            anat,
            text="How the 2 MB Virtual Disk (512 Blocks × 4 KB) Is Organized",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", padx=16, pady=(12, 8))

        seg_row = tk.Frame(anat, bg=PALETTE["surface"])
        seg_row.pack(fill="x", padx=16, pady=(0, 14))
        segments = [
            ("Block 0", "Superblock", "Disk ID card ('RFS2')", PALETTE["purple"], 1),
            ("Blocks 1–16", "Inode Table", "Directory for up to 32 files (name, size, block list)", PALETTE["indigo"], 2),
            ("Block 17", "Allocation Bitmap", "Checklist: 1 = used block, 0 = free block", PALETTE["violet"], 2),
            ("Blocks 18–511", "Data Blocks (494 × 4 KB)", "Actual file content (up to 1.93 MB per file!)", PALETTE["green"], 3),
        ]
        for blk, title, desc, color, weight in segments:
            box = tk.Frame(seg_row, bg=PALETTE["input"], highlightbackground=color, highlightthickness=1)
            box.pack(side="left", fill="both", expand=True, padx=4)
            tk.Frame(box, bg=color, height=4).pack(fill="x")
            tk.Label(box, text=blk, bg=PALETTE["input"], fg=color, font=("Consolas", 8, "bold")).pack(anchor="w", padx=10, pady=(6, 0))
            tk.Label(box, text=title, bg=PALETTE["input"], fg=PALETTE["text"], font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
            tk.Label(box, text=desc, bg=PALETTE["input"], fg=PALETTE["muted"], font=("Segoe UI", 8), wraplength=220, justify="left").pack(
                anchor="w", padx=10, pady=(2, 8)
            )

        # Guided Mini-Labs Grid
        tk.Label(
            page,
            text="Interactive Beginner Labs — Click Any Card to Try It Live",
            bg=PALETTE["bg"],
            fg=PALETTE["text"],
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(2, 8))

        grid = tk.Frame(page, bg=PALETTE["bg"])
        grid.pack(fill="both", expand=True)
        for c in range(3):
            grid.columnconfigure(c, weight=1, uniform="lab")
        for r in range(2):
            grid.rowconfigure(r, weight=1)

        labs = [
            (
                "1. Why Deleted Files Can Be Recovered",
                "Normal Delete frees the bitmap but leaves raw data intact in orange blocks. Recover it with 1 click!",
                PALETTE["accent"],
                "Try Normal Delete Lab  →",
                self.lab_normal_delete,
            ),
            (
                "2. How Recycle Bin Protects Data",
                "Trashed files keep their blocks locked (yellow) so new files cannot overwrite them. 100% safe restore!",
                PALETTE["amber"],
                "Try Recycle Bin Lab  →",
                self.lab_recycle_bin,
            ),
            (
                "3. Overwrite — When Recovery Fails",
                "Once a new file reuses freed blocks, old data is permanently lost. See partial recovery in action.",
                PALETTE["orange"],
                "Try Overwrite Lab  →",
                self.lab_overwrite,
            ),
            (
                "4. File Carving (No Inode Table!)",
                "Even if the entire file table is wiped, we scan raw blocks for JPEG, PNG & PDF magic headers.",
                PALETTE["green"],
                "Try File Carving Lab  →",
                self.lab_file_carving,
            ),
            (
                "5. Secure Erase (Zeroing Data)",
                "Overwrites every byte with 0x00 and clears the inode. Inspect the block to confirm nothing remains.",
                PALETTE["red"],
                "Try Secure Erase Lab  →",
                self.lab_secure_erase,
            ),
            (
                "6. Full 5-Scenario OS Benchmark",
                "Run all 5 automated experiments (including fragmented files) with SHA-256 verification & bar chart.",
                PALETTE["purple"],
                "Open Benchmark Report  →",
                lambda: (self.show_page("demo"), self.action_run_demo()),
            ),
        ]

        for idx, (title, desc, accent, btn_text, cmd) in enumerate(labs):
            r, c = divmod(idx, 3)
            card = tk.Frame(grid, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
            card.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)
            tk.Frame(card, bg=accent, height=3).pack(fill="x")
            tk.Label(card, text=title, bg=PALETTE["surface"], fg=PALETTE["text"], font=("Segoe UI", 10, "bold"), anchor="w").pack(
                fill="x", padx=14, pady=(12, 4)
            )
            tk.Label(
                card,
                text=desc,
                bg=PALETTE["surface"],
                fg=PALETTE["text_soft"],
                font=("Segoe UI", 9),
                justify="left",
                wraplength=310,
                anchor="nw",
            ).pack(fill="both", expand=True, padx=14, pady=(0, 10))
            SmoothButton(
                card,
                btn_text,
                cmd,
                bg=PALETTE["surface_alt"],
                hover_bg=PALETTE["border"],
                fg=accent,
                bold=True,
                padx=12,
                pady=7,
                font_size=9,
            ).pack(fill="x", padx=14, pady=(0, 12))

    # ------------------------------------------------------------------------
    # PAGE 2: Disk Explorer & Visual Block Map
    # ------------------------------------------------------------------------
    def _build_explorer_page(self):
        page = tk.Frame(self.page_container, bg=PALETTE["bg"])
        self.pages["explorer"] = page

        # Guided Lab Hint Banner (shown when user runs an interactive lab)
        self.guide_banner = tk.Frame(page, bg="#172554", highlightbackground=PALETTE["border_hi"], highlightthickness=1)
        self.guide_banner_lbl = tk.Label(
            self.guide_banner,
            text="",
            bg="#172554",
            fg="#dbeafe",
            font=("Segoe UI", 9),
            justify="left",
            anchor="w",
            padx=12,
            pady=7,
        )
        self.guide_banner_lbl.pack(side="left", fill="x", expand=True)
        tk.Button(
            self.guide_banner,
            text="Dismiss",
            command=lambda: self.guide_banner.pack_forget(),
            bg="#1e3a8a",
            fg="white",
            relief="flat",
            padx=10,
            pady=3,
            font=("Segoe UI", 8),
            cursor="hand2",
        ).pack(side="right", padx=8, pady=5)

        # Stats Row
        self.explorer_stats_frame = tk.Frame(page, bg=PALETTE["bg"])
        self.explorer_stats_frame.pack(fill="x", pady=(0, 8))
        stats = self.explorer_stats_frame
        self.stat_labels = {}
        for key, label, color in [
            ("active", "Active Files", PALETTE["green"]),
            ("trash", "In Recycle Bin", PALETTE["amber"]),
            ("deleted", "Deleted (Inodes)", PALETTE["accent"]),
            ("stale", "Stale Free Blocks", PALETTE["orange"]),
            ("usage", "Disk Usage", PALETTE["text"]),
        ]:
            card = tk.Frame(stats, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
            card.pack(side="left", fill="x", expand=True, padx=4)
            tk.Label(card, text=label, bg=PALETTE["surface"], fg=PALETTE["muted"], font=("Segoe UI", 8)).pack(
                anchor="w", padx=10, pady=(6, 0)
            )
            lbl = tk.Label(card, text="0", bg=PALETTE["surface"], fg=color, font=("Segoe UI", 13, "bold"))
            lbl.pack(anchor="w", padx=10, pady=(0, 6))
            self.stat_labels[key] = lbl

        # Split Pane: Left (Files & Actions) | Right (Block Map & Inspector)
        pane = tk.PanedWindow(page, orient="horizontal", bg=PALETTE["bg"], sashwidth=6, sashrelief="flat")
        pane.pack(fill="both", expand=True)

        # --- LEFT: Files & Context-Aware Actions ---
        left = tk.Frame(pane, bg=PALETTE["bg"])
        pane.add(left, minsize=520, stretch="always")

        # Action Bar Card
        act_card = tk.Frame(left, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        act_card.pack(fill="x", pady=(0, 8))

        row1 = tk.Frame(act_card, bg=PALETTE["surface"])
        row1.pack(fill="x", padx=6, pady=(7, 4))
        self.ctx_buttons["create"] = SmoothButton(
            row1,
            "+ Create",
            self.action_create_file,
            bg=PALETTE["green_soft"],
            hover_bg="#166534",
            fg=PALETTE["green_fg"],
            bold=True,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Create a new text, imported (up to 1.93 MB), or synthetic file (Ctrl+N)",
        )
        self.ctx_buttons["create"].pack(side="left", padx=2)

        self.ctx_buttons["inspect"] = SmoothButton(
            row1,
            "Preview",
            self.action_inspect_file,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Open readable text & raw hex preview of the selected file (even if deleted!)",
        )
        self.ctx_buttons["inspect"].pack(side="left", padx=2)

        self.ctx_buttons["export"] = SmoothButton(
            row1,
            "Export",
            self.action_export_file,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Save the selected Active or Trash file onto your computer",
        )
        self.ctx_buttons["export"].pack(side="left", padx=2)

        tk.Frame(row1, bg=PALETTE["border"], width=1).pack(side="left", fill="y", padx=5, pady=2)

        self.ctx_buttons["del_normal"] = SmoothButton(
            row1,
            "Delete",
            lambda: self.action_delete("normal"),
            bg=PALETTE["orange_soft"],
            hover_bg="#9a3412",
            fg=PALETTE["orange_fg"],
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Normal Delete: marks blocks free in bitmap, but leaves raw data on disk (recoverable)",
        )
        self.ctx_buttons["del_normal"].pack(side="left", padx=2)

        self.ctx_buttons["del_trash"] = SmoothButton(
            row1,
            "Trash",
            lambda: self.action_delete("trash"),
            bg=PALETTE["amber_soft"],
            hover_bg="#92400e",
            fg=PALETTE["amber_fg"],
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Recycle Bin: hides file but keeps its blocks locked so nothing overwrites them",
        )
        self.ctx_buttons["del_trash"].pack(side="left", padx=2)

        self.ctx_buttons["del_secure"] = SmoothButton(
            row1,
            "Secure Erase",
            lambda: self.action_delete("secure"),
            bg=PALETTE["red_soft"],
            hover_bg="#991b1b",
            fg=PALETTE["red_fg"],
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Permanent wipe: fills every data block with zeroes (0x00) and erases the inode",
        )
        self.ctx_buttons["del_secure"].pack(side="left", padx=2)

        row2 = tk.Frame(act_card, bg=PALETTE["surface"])
        row2.pack(fill="x", padx=6, pady=(0, 7))
        self.ctx_buttons["recover_one"] = SmoothButton(
            row2,
            "Recover",
            lambda: self.action_recover(selected_only=True),
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Metadata Recovery: restore the selected DELETED file if its blocks are still free",
        )
        self.ctx_buttons["recover_one"].pack(side="left", padx=2)

        self.ctx_buttons["recover_all"] = SmoothButton(
            row2,
            "Recover All",
            lambda: self.action_recover(selected_only=False),
            bg="#0369a1",
            hover_bg="#075985",
            fg="white",
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Attempt metadata recovery on every DELETED inode",
        )
        self.ctx_buttons["recover_all"].pack(side="left", padx=2)

        self.ctx_buttons["restore"] = SmoothButton(
            row2,
            "Restore Trash",
            self.action_restore,
            bg="#15803d",
            hover_bg="#166534",
            fg="white",
            bold=True,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Move the selected TRASH file back to ACTIVE (100% intact)",
        )
        self.ctx_buttons["restore"].pack(side="left", padx=2)

        self.ctx_buttons["empty_trash"] = SmoothButton(
            row2,
            "Empty Trash",
            self.action_empty_trash,
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Convert all TRASH files to DELETED and release their blocks",
        )
        self.ctx_buttons["empty_trash"].pack(side="left", padx=2)

        self.ctx_buttons["wipe_meta"] = SmoothButton(
            row2,
            "Wipe Table",
            self.action_wipe_metadata,
            bg="#450a0a",
            hover_bg="#7f1d1d",
            fg=PALETTE["red_fg"],
            padx=9,
            pady=5,
            font_size=8,
            tooltip="Simulate a quick-format / corrupted inode table so you can practice File Carving",
        )
        self.ctx_buttons["wipe_meta"].pack(side="right", padx=2)

        # Search + Filter Row
        sf = tk.Frame(left, bg=PALETTE["bg"])
        sf.pack(fill="x", pady=(0, 6))
        tk.Label(sf, text="Search:", bg=PALETTE["bg"], fg=PALETTE["muted"], font=("Segoe UI", 8)).pack(side="left", padx=(0, 4))
        search_entry = tk.Entry(
            sf,
            textvariable=self.search_var,
            width=18,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Segoe UI", 9),
        )
        search_entry.pack(side="left", ipady=3)
        self.search_var.trace_add("write", lambda *_: self.refresh_file_table())

        for val, lbl in [("DELETED", "Deleted"), ("TRASH", "Trash"), ("ACTIVE", "Active"), ("ALL", "All Files")]:
            tk.Radiobutton(
                sf,
                text=lbl,
                variable=self.filter_var,
                value=val,
                command=self.refresh_file_table,
                bg=PALETTE["bg"],
                fg=PALETTE["text_soft"],
                selectcolor=PALETTE["surface"],
                activebackground=PALETTE["bg"],
                activeforeground=PALETTE["accent"],
                font=("Segoe UI", 8),
            ).pack(side="right", padx=4)

        # File Table
        tree_card = tk.Frame(left, bg=PALETTE["border"], padx=1, pady=1)
        tree_card.pack(fill="both", expand=True)

        cols = ("ino", "name", "status", "size", "blocks", "note")
        self.tree = ttk.Treeview(tree_card, columns=cols, show="headings", selectmode="browse")
        for col, text, w, anchor in [
            ("ino", "#", 42, "center"),
            ("name", "Filename", 145, "w"),
            ("status", "Status", 76, "center"),
            ("size", "Size (B)", 74, "e"),
            ("blocks", "Blocks", 118, "w"),
            ("note", "Recovery Status", 155, "w"),
        ]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anchor, minwidth=40)

        self.tree.tag_configure("ACTIVE", foreground="#86efac")
        self.tree.tag_configure("TRASH", foreground="#fcd34d")
        self.tree.tag_configure("DELETED_OK", foreground="#7dd3fc")
        self.tree.tag_configure("DELETED_BAD", foreground="#fca5a5")

        tscroll = ttk.Scrollbar(tree_card, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tscroll.set)
        tscroll.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        self.tree.bind("<<TreeviewSelect>>", self._on_file_select)
        self.tree.bind("<Double-1>", lambda _e: self.action_inspect_file())
        self.tree.bind("<Button-3>", self._show_tree_context_menu)

        # Right-click context menu
        self.tree_menu = tk.Menu(
            self, tearoff=0, bg=PALETTE["surface"], fg=PALETTE["text"], activebackground=PALETTE["accent_btn"], activeforeground="white"
        )

        # --- RIGHT: Visual Block Map + Simple/Hex Block Inspector ---
        right = tk.Frame(pane, bg=PALETTE["bg"])
        pane.add(right, minsize=490, stretch="always")

        map_card = tk.Frame(right, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        map_card.pack(fill="x", pady=(0, 8))

        mhead = tk.Frame(map_card, bg=PALETTE["surface"])
        mhead.pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(
            mhead,
            text="Visual Disk Block Map (512 Blocks × 4 KB = 2 MB)",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        self.selection_summary_lbl = tk.Label(
            map_card,
            text="Click any file or block to highlight",
            bg=PALETTE["surface"],
            fg=PALETTE["highlight"],
            font=("Consolas", 8),
            anchor="w",
        )
        self.selection_summary_lbl.pack(fill="x", padx=12, pady=(0, 4))

        # Compact Color Legend
        leg = tk.Frame(map_card, bg=PALETTE["surface"])
        leg.pack(fill="x", padx=12, pady=(0, 6))
        for color, lbl in [
            (PALETTE["purple"], "Superblock"),
            (PALETTE["indigo"], "Inodes"),
            (PALETTE["violet"], "Bitmap"),
            (PALETTE["green"], "Active"),
            (PALETTE["amber"], "Trash"),
            (PALETTE["orange"], "Deleted Data"),
            (PALETTE["empty"], "Empty"),
            (PALETTE["highlight"], "Selected"),
        ]:
            dot = tk.Canvas(leg, width=9, height=9, bg=PALETTE["surface"], highlightthickness=0)
            dot.create_rectangle(1, 1, 8, 8, fill=color, outline=color)
            dot.pack(side="left", padx=(0, 3))
            tk.Label(leg, text=lbl, bg=PALETTE["surface"], fg=PALETTE["muted"], font=("Segoe UI", 8)).pack(side="left", padx=(0, 8))

        self.map_canvas = tk.Canvas(map_card, width=540, height=256, bg=PALETTE["input"], highlightthickness=0)
        self.map_canvas.pack(fill="x", padx=12, pady=(0, 6))
        self.map_canvas.bind("<Configure>", lambda _e: self._draw_block_map())
        self.map_canvas.bind("<Motion>", self._on_block_hover)
        self.map_canvas.bind("<Leave>", self._on_block_leave)
        self.map_canvas.bind("<Button-1>", self._on_block_click)

        self.hover_info_label = tk.Label(
            map_card,
            text="Hover over any square to see what's inside • Click a square to inspect its 4 KB block below",
            bg=PALETTE["surface"],
            fg=PALETTE["accent"],
            font=("Consolas", 8),
            anchor="w",
        )
        self.hover_info_label.pack(fill="x", padx=12, pady=(0, 8))

        # Block Inspector Card (Simple View vs Hex View)
        insp = tk.Frame(right, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        insp.pack(fill="both", expand=True)

        ihead = tk.Frame(insp, bg=PALETTE["surface"])
        ihead.pack(fill="x", padx=12, pady=(10, 6))

        # Pack toggle buttons FIRST so long titles never push them off-screen
        self.btn_mode_hex = SmoothButton(
            ihead,
            "Hex Dump",
            lambda: self._set_inspector_mode("hex"),
            bg=PALETTE["surface_alt"],
            padx=9,
            pady=3,
            font_size=8,
            tooltip="Raw Hexadecimal & ASCII dump of the selected block",
        )
        self.btn_mode_hex.pack(side="right", padx=(4, 0))
        self.btn_mode_simple = SmoothButton(
            ihead,
            "Simple View",
            lambda: self._set_inspector_mode("simple"),
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=9,
            pady=3,
            font_size=8,
            tooltip="Beginner-friendly explanation of what this block holds",
        )
        self.btn_mode_simple.pack(side="right")

        self.hex_title = tk.Label(
            ihead, text="Block #0 Inspector", bg=PALETTE["surface"], fg=PALETTE["text"], font=("Segoe UI", 9, "bold"), anchor="w"
        )
        self.hex_title.pack(side="left", fill="x", expand=True, padx=(0, 8))

        insp_body = tk.Frame(insp, bg=PALETTE["input"])
        insp_body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.block_inspector_text = tk.Text(
            insp_body,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            font=("Consolas", 9),
            relief="flat",
            wrap="word",
            padx=10,
            pady=8,
        )
        iscroll = ttk.Scrollbar(insp_body, orient="vertical", command=self.block_inspector_text.yview)
        self.block_inspector_text.configure(yscrollcommand=iscroll.set)
        iscroll.pack(side="right", fill="y")
        self.block_inspector_text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------------
    # PAGE 3: File Carving Lab
    # ------------------------------------------------------------------------
    def _build_carve_page(self):
        page = tk.Frame(self.page_container, bg=PALETTE["bg"])
        self.pages["carve"] = page

        top = tk.Frame(page, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        top.pack(fill="x", pady=(0, 10))

        tk.Label(
            top,
            text="File Carving Lab — Recover Files Without Any Metadata",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", padx=16, pady=(12, 4))
        tk.Label(
            top,
            text=(
                "Even if the entire Inode Table is destroyed, File Carving scans every FREE block looking for file signatures (Magic Numbers):\n"
                "  • JPEG: starts with FF D8 FF, ends with FF D9    • PNG: starts with 89 50 4E 47, ends with IEND    • PDF: starts with %PDF, ends with %%EOF"
            ),
            bg=PALETTE["surface"],
            fg=PALETTE["text_soft"],
            justify="left",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=16, pady=(0, 10))

        ctrl = tk.Frame(top, bg=PALETTE["surface"])
        ctrl.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(ctrl, text="Save Carved Files To:", bg=PALETTE["surface"], fg=PALETTE["muted"], font=("Segoe UI", 9)).pack(side="left")
        tk.Entry(
            ctrl,
            textvariable=self.carve_outdir_var,
            bg=PALETTE["input"],
            fg=PALETTE["text"],
            insertbackground=PALETTE["text"],
            relief="flat",
            highlightbackground=PALETTE["border"],
            highlightthickness=1,
            font=("Consolas", 9),
        ).pack(side="left", fill="x", expand=True, padx=10, ipady=5)
        SmoothButton(ctrl, "Browse...", self._browse_carve_dir).pack(side="left", padx=4)
        SmoothButton(
            ctrl,
            "Run File Carving",
            self.action_run_carve,
            bg=PALETTE["accent_btn"],
            hover_bg=PALETTE["accent_hover"],
            fg="white",
            bold=True,
            padx=16,
        ).pack(side="left", padx=4)
        SmoothButton(ctrl, "Open Folder", self._open_carve_dir).pack(side="left", padx=4)

        wrap = tk.Frame(page, bg=PALETTE["border"], padx=1, pady=1)
        wrap.pack(fill="both", expand=True)

        cols = ("block", "ext", "state", "size", "file", "sha")
        self.carve_tree = ttk.Treeview(wrap, columns=cols, show="headings")
        for col, text, w, anchor in [
            ("block", "Start Block", 90, "center"),
            ("ext", "File Type", 80, "center"),
            ("state", "Result", 110, "center"),
            ("size", "Size (B)", 90, "e"),
            ("file", "Recovered File Path", 340, "w"),
            ("sha", "SHA-256 Hash", 260, "w"),
        ]:
            self.carve_tree.heading(col, text=text)
            self.carve_tree.column(col, width=w, anchor=anchor)

        self.carve_tree.tag_configure("carved", foreground="#86efac")
        self.carve_tree.tag_configure("incomplete", foreground="#fca5a5")

        csc = ttk.Scrollbar(wrap, orient="vertical", command=self.carve_tree.yview)
        self.carve_tree.configure(yscrollcommand=csc.set)
        csc.pack(side="right", fill="y")
        self.carve_tree.pack(fill="both", expand=True)
        self.carve_tree.bind("<Double-1>", self._inspect_carved_item)

        tk.Label(
            page,
            text="Tip: Double-click any carved row to preview its contents and SHA-256 digest.",
            bg=PALETTE["bg"],
            fg=PALETTE["muted"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------------------
    # PAGE 4: 5-Scenario Demo & Analysis
    # ------------------------------------------------------------------------
    def _build_demo_page(self):
        page = tk.Frame(self.page_container, bg=PALETTE["bg"])
        self.pages["demo"] = page

        top = tk.Frame(page, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        top.pack(fill="x", pady=(0, 10))

        row = tk.Frame(top, bg=PALETTE["surface"])
        row.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(
            row,
            text="5-Scenario OS Recovery Benchmark",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")
        self.run_demo_btn = SmoothButton(
            row,
            "Run All 5 Scenarios",
            self.action_run_demo,
            bg="#15803d",
            hover_bg="#166534",
            fg="white",
            bold=True,
            padx=16,
            pady=7,
        )
        self.run_demo_btn.pack(side="right")

        img_bar = tk.Frame(top, bg=PALETTE["surface"])
        img_bar.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(
            img_bar,
            text="Open generated disk image in Explorer:",
            bg=PALETTE["surface"],
            fg=PALETTE["muted"],
            font=("Segoe UI", 8),
        ).pack(side="left", padx=(0, 8))
        for tag, desc in [
            ("s1", "S1: Normal Delete"),
            ("s2", "S2: Overwrite"),
            ("s3", "S3: Recycle Bin"),
            ("s4", "S4: File Carving"),
            ("s5", "S5: Fragmented"),
        ]:
            SmoothButton(
                img_bar, desc, lambda t=tag: self._open_demo_image(t), bg=PALETTE["surface_alt"], padx=9, pady=4, font_size=8
            ).pack(side="left", padx=3)

        body = tk.PanedWindow(page, orient="horizontal", bg=PALETTE["bg"], sashwidth=6)
        body.pack(fill="both", expand=True)

        chart_card = tk.Frame(body, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        body.add(chart_card, minsize=430, stretch="always")
        tk.Label(
            chart_card,
            text="Recovery Success-Rate Chart",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 6))
        self.chart_canvas = tk.Canvas(chart_card, bg=PALETTE["input"], highlightthickness=0)
        self.chart_canvas.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.chart_canvas.bind("<Configure>", lambda _e: self._draw_demo_chart(self.last_demo_bars))

        log_card = tk.Frame(body, bg=PALETTE["surface"], highlightbackground=PALETTE["border"], highlightthickness=1)
        body.add(log_card, minsize=460, stretch="always")
        tk.Label(
            log_card,
            text="Detailed Experiment Log",
            bg=PALETTE["surface"],
            fg=PALETTE["text"],
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 6))
        lwrap = tk.Frame(log_card, bg=PALETTE["input"])
        lwrap.pack(fill="both", expand=True, padx=14, pady=(0, 14))
        self.demo_output = tk.Text(
            lwrap, bg=PALETTE["input"], fg=PALETTE["text_soft"], font=("Consolas", 9), relief="flat", wrap="none", padx=8, pady=8
        )
        dsc = ttk.Scrollbar(lwrap, orient="vertical", command=self.demo_output.yview)
        self.demo_output.configure(yscrollcommand=dsc.set)
        dsc.pack(side="right", fill="y")
        self.demo_output.pack(fill="both", expand=True)
        self.demo_output.insert("1.0", "Click 'Run All 5 Scenarios' to run the full OS benchmark and plot results.\n")
        self.demo_output.configure(state="disabled")

    # ------------------------------------------------------------------------
    # Guided Interactive Labs (1-Click Learning Flows!)
    # ------------------------------------------------------------------------
    def _prepare_lab_disk(self, lab_name: str, with_samples: bool = True):
        lab_dir = os.path.abspath("lab_workspace")
        os.makedirs(lab_dir, exist_ok=True)
        path = os.path.join(lab_dir, f"{lab_name}.img")
        self.disk = rfs.Disk.format(path)
        self.disk_path = path
        if with_samples:
            self.disk.create("notes.txt", b"Operating Systems Lab: Deleted data survives until overwritten!\n")
            self.disk.create("photo1.jpg", rfs.make_jpeg(12000, 10))
            self.disk.create("report.pdf", rfs.make_pdf(16384, 20))
            self.disk.create("logo.png", rfs.make_png(8192, 30))
        self.selected_inode_idx = None
        self.selected_block_idx = rfs.DATA_START

    def _show_guide_banner(self, text: str):
        self.guide_banner_lbl.configure(text=text)
        self.guide_banner.pack(fill="x", pady=(0, 8), before=self.explorer_stats_frame)

    def lab_normal_delete(self):
        self._prepare_lab_disk("lab1_normal_delete")
        self.disk.delete("notes.txt", mode="normal")
        idx, ino = self.disk.find("notes.txt", (rfs.DELETED,))
        self.selected_inode_idx = idx
        self.selected_block_idx = ino.blocks[0]
        self.filter_var.set("ALL")
        self.show_page("explorer")
        self.refresh_all()
        self._show_guide_banner(
            "Lab 1 (Normal Delete): 'notes.txt' was deleted! Notice Block #18 turned ORANGE (marked FREE, but its text is still visible below).\n"
            "Next Step: Click 'Recover' in the toolbar to bring 'notes.txt' back intact!"
        )
        self.show_toast("Lab 1 ready — inspect Block #18, then click 'Recover'!", "info")

    def lab_recycle_bin(self):
        self._prepare_lab_disk("lab2_recycle_bin")
        self.disk.delete("logo.png", mode="trash")
        self.disk.create("new_file.txt", b"This brand new file was written AFTER logo.png went to Trash.\n" * 20)
        idx, ino = self.disk.find("logo.png", (rfs.TRASH,))
        self.selected_inode_idx = idx
        self.selected_block_idx = ino.blocks[0]
        self.filter_var.set("ALL")
        self.show_page("explorer")
        self.refresh_all()
        self._show_guide_banner(
            "Lab 2 (Recycle Bin): 'logo.png' is in TRASH (yellow blocks). Even though 'new_file.txt' was created afterward, it skipped over the yellow blocks!\n"
            "Next Step: Click 'Restore Trash' to restore 'logo.png' 100% intact."
        )
        self.show_toast("Lab 2 ready — click 'Restore Trash' to restore logo.png!", "info")

    def lab_overwrite(self):
        self._prepare_lab_disk("lab3_overwrite")
        self.disk.delete("report.pdf", mode="normal")
        self.disk.create("overwrite.bin", b"NEW DATA OVERWRITING OLD FREED BLOCKS! " * 160)
        idx, ino = self.disk.find("report.pdf", (rfs.DELETED,))
        self.selected_inode_idx = idx
        self.selected_block_idx = ino.blocks[0]
        self.filter_var.set("ALL")
        self.show_page("explorer")
        self.refresh_all()
        self._show_guide_banner(
            "Lab 3 (Overwrite Limitation): 'report.pdf' (4 blocks) was deleted, and 'overwrite.bin' reused its first 2 freed blocks (now GREEN!).\n"
            "Next Step: Click 'Recover' in the toolbar to see partial recovery (2/4 blocks intact)."
        )
        self.show_toast("Lab 3 ready — notice report.pdf's blocks were partially reused!", "warn")

    def lab_file_carving(self):
        self._prepare_lab_disk("lab4_carving")
        self.disk.wipe_metadata()
        self.refresh_all()
        self.show_page("carve")
        self.carve_outdir_var.set(os.path.abspath(os.path.join("lab_workspace", "carved_lab4")))
        self.show_toast("Lab 4: Entire Inode Table was wiped! Click 'Run File Carving' to recover JPEG, PNG & PDF.", "warn", 6500)

    def lab_secure_erase(self):
        self._prepare_lab_disk("lab5_secure_erase")
        self.disk.delete("notes.txt", mode="secure")
        self.selected_inode_idx = None
        self.selected_block_idx = rfs.DATA_START
        self._set_inspector_mode("hex")
        self.filter_var.set("ALL")
        self.show_page("explorer")
        self.refresh_all()
        self._show_guide_banner(
            "Lab 5 (Secure Erase): 'notes.txt' was securely wiped! Block #18 is now dark EMPTY (.) and the Hex Dump shows all 00 00 00.\n"
            "Result: Both metadata recovery and file carving are impossible because the data itself was destroyed."
        )
        self.show_toast("Lab 5 ready — look at Block #18 filled completely with 00 zeroes!", "error")

    # ------------------------------------------------------------------------
    # Disk Loading, Stats & Table Refresh
    # ------------------------------------------------------------------------
    def _load_or_init_disk(self, path: str, silent: bool = False):
        try:
            if os.path.exists(path):
                try:
                    self.disk = rfs.Disk(path)
                    msg = f"Opened virtual disk: {os.path.basename(path)}"
                except rfs.FSError as exc:
                    if silent and "Legacy 256 KB RFS1" in str(exc):
                        self.disk = rfs.Disk.format(path)
                        msg = f"Upgraded disk to 2 MB RFS2 format: {os.path.basename(path)}"
                    else:
                        raise
            else:
                self.disk = rfs.Disk.format(path)
                msg = f"Created fresh 2 MB disk: {os.path.basename(path)}"
            self.disk_path = os.path.abspath(path)
            self.selected_inode_idx = None
            self.selected_block_idx = 0
            self.refresh_all()
            if not silent:
                self.show_toast(msg, "info")
        except Exception as exc:
            messagebox.showerror("Disk Error", str(exc))

    def refresh_all(self):
        if self.disk is None:
            return
        self._rebuild_block_owners()
        self.refresh_stats()
        self.refresh_file_table()
        self._update_context_buttons()
        self._draw_block_map()
        self._inspect_block(self.selected_block_idx)

    def _rebuild_block_owners(self):
        self.block_owner_map = {}
        for i, ino in self.disk.inodes():
            if ino.status == rfs.FREE:
                continue
            for b in ino.blocks:
                self.block_owner_map.setdefault(b, []).append((ino.status, ino.name, i))

    def refresh_stats(self):
        total_data = rfs.TOTAL_BLOCKS - rfs.DATA_START
        used = sum(1 for b in range(rfs.DATA_START, rfs.TOTAL_BLOCKS) if self.disk.is_allocated(b))
        stale = sum(
            1 for b in range(rfs.DATA_START, rfs.TOTAL_BLOCKS) if not self.disk.is_allocated(b) and any(self.disk.read_block(b))
        )
        inodes = [ino for _, ino in self.disk.inodes()]
        active_n = sum(1 for ino in inodes if ino.status == rfs.ACTIVE)
        trash_n = sum(1 for ino in inodes if ino.status == rfs.TRASH)
        del_n = sum(1 for ino in inodes if ino.status == rfs.DELETED)
        pct = used * 100 // total_data

        self.stat_labels["active"].configure(text=str(active_n))
        self.stat_labels["trash"].configure(text=str(trash_n))
        self.stat_labels["deleted"].configure(text=str(del_n))
        self.stat_labels["stale"].configure(text=str(stale))
        self.stat_labels["usage"].configure(text=f"{pct}% ({used}/{total_data})")

        self.sidebar_disk_name.configure(text=os.path.basename(self.disk_path))
        self.sidebar_usage_lbl.configure(text=f"{used} / {total_data} data blocks ({pct}%)")
        self.sidebar_usage_bar["value"] = used * 100 / total_data

    def refresh_file_table(self):
        prev_sel = self.selected_inode_idx
        self.tree.delete(*self.tree.get_children())
        flt = self.filter_var.get()
        query = self.search_var.get().strip().lower()

        for ino_idx, name, status, size, blk_ranges, note in self.disk.listing():
            if flt != "ALL" and status != flt:
                continue
            if query and query not in name.lower():
                continue

            if status == "ACTIVE":
                tag = "ACTIVE"
                friendly_note = "Safe & active"
            elif status == "TRASH":
                tag = "TRASH"
                friendly_note = "Protected in Trash"
            elif note == "data intact":
                tag = "DELETED_OK"
                friendly_note = "100% Recoverable"
            else:
                tag = "DELETED_BAD"
                friendly_note = note

            iid = str(ino_idx)
            self.tree.insert("", "end", iid=iid, values=(ino_idx, name, status, f"{size:,}", blk_ranges, friendly_note), tags=(tag,))
            if prev_sel == ino_idx:
                self.tree.selection_set(iid)
        self._update_context_buttons()

    def _update_context_buttons(self):
        if self.disk is None or not self.ctx_buttons:
            return
        _, ino = self._get_selected_inode()
        inodes = [n for _, n in self.disk.inodes()]
        has_deleted = any(n.status == rfs.DELETED for n in inodes)
        has_trash = any(n.status == rfs.TRASH for n in inodes)

        is_sel = ino is not None and ino.status != rfs.FREE
        is_active = is_sel and ino.status == rfs.ACTIVE
        is_trash = is_sel and ino.status == rfs.TRASH
        is_deleted = is_sel and ino.status == rfs.DELETED

        self.ctx_buttons["inspect"].set_enabled(is_sel)
        self.ctx_buttons["export"].set_enabled(is_active or is_trash)
        self.ctx_buttons["del_normal"].set_enabled(is_active)
        self.ctx_buttons["del_trash"].set_enabled(is_active)
        self.ctx_buttons["del_secure"].set_enabled(is_active)
        self.ctx_buttons["recover_one"].set_enabled(is_deleted)
        self.ctx_buttons["recover_all"].set_enabled(has_deleted)
        self.ctx_buttons["restore"].set_enabled(is_trash)
        self.ctx_buttons["empty_trash"].set_enabled(has_trash)

        if is_sel and ino.blocks:
            frag = "," in rfs.ranges(ino.blocks)
            layout = "Fragmented" if frag else "Contiguous"
            self.selection_summary_lbl.configure(
                text=f"Selected: {ino.name} • {len(ino.blocks)} blk(s) [{rfs.ranges(ino.blocks)}] • {layout}"
            )
        else:
            self.selection_summary_lbl.configure(text="Click any file or block to highlight")

    def _show_tree_context_menu(self, event):
        row_id = self.tree.identify_row(event.y)
        if not row_id:
            return
        self.tree.selection_set(row_id)
        self._on_file_select()
        _, ino = self._get_selected_inode()
        if not ino:
            return

        self.tree_menu.delete(0, "end")
        self.tree_menu.add_command(label="Preview / Hex Dump", command=self.action_inspect_file)
        if ino.status == rfs.ACTIVE:
            self.tree_menu.add_command(label="Export to Computer...", command=self.action_export_file)
            self.tree_menu.add_separator()
            self.tree_menu.add_command(label="Normal Delete (Recoverable)", command=lambda: self.action_delete("normal"))
            self.tree_menu.add_command(label="Move to Trash (Safe)", command=lambda: self.action_delete("trash"))
            self.tree_menu.add_command(label="Secure Erase (Permanent)", command=lambda: self.action_delete("secure"))
        elif ino.status == rfs.TRASH:
            self.tree_menu.add_command(label="Restore from Trash", command=self.action_restore)
            self.tree_menu.add_command(label="Export to Computer...", command=self.action_export_file)
        elif ino.status == rfs.DELETED:
            self.tree_menu.add_command(label="Recover File (Metadata)", command=lambda: self.action_recover(selected_only=True))
        self.tree_menu.tk_popup(event.x_root, event.y_root)

    # ------------------------------------------------------------------------
    # Smooth Visual Block Map (O(1) Hover Updates!)
    # ------------------------------------------------------------------------
    def _block_color(self, b: int) -> str:
        if b == 0:
            return PALETTE["purple"]
        if rfs.INODE_START <= b < rfs.BITMAP_BLOCK:
            return PALETTE["indigo"]
        if b == rfs.BITMAP_BLOCK:
            return PALETTE["violet"]
        if self.disk.is_allocated(b):
            owners = self.block_owner_map.get(b, [])
            if any(st == rfs.TRASH for st, _, _ in owners) and not any(st == rfs.ACTIVE for st, _, _ in owners):
                return PALETTE["amber"]
            return PALETTE["green"]
        if any(self.disk.read_block(b)):
            return PALETTE["orange"]
        return PALETTE["empty"]

    def _highlighted_blocks(self):
        if self.selected_inode_idx is None or self.disk is None:
            return set()
        ino = self.disk.read_inode(self.selected_inode_idx)
        return set(ino.blocks) if ino.status != rfs.FREE else set()

    def _draw_block_map(self):
        if self.disk is None:
            return
        c = self.map_canvas
        c.delete("all")
        self.block_rects.clear()
        self.block_to_rect.clear()

        w = max(c.winfo_width(), 520)
        h = max(c.winfo_height(), 240)
        pad_x, pad_y, gap = 8, 8, 2
        cell_w = max(8, (w - 2 * pad_x - (self.GRID_COLS - 1) * gap) / self.GRID_COLS)
        cell_h = max(8, (h - 2 * pad_y - (self.GRID_ROWS - 1) * gap) / self.GRID_ROWS)

        hi = self._highlighted_blocks()
        for b in range(rfs.TOTAL_BLOCKS):
            r, col = divmod(b, self.GRID_COLS)
            x1 = pad_x + col * (cell_w + gap)
            y1 = pad_y + r * (cell_h + gap)
            outline, width = self._block_border(b, hi)
            rect = c.create_rectangle(x1, y1, x1 + cell_w, y1 + cell_h, fill=self._block_color(b), outline=outline, width=width)
            self.block_rects[rect] = b
            self.block_to_rect[b] = rect

    def _block_border(self, b: int, hi_set=None):
        if hi_set is None:
            hi_set = self._highlighted_blocks()
        if b == self.selected_block_idx:
            return "#ffffff", 2
        if b in hi_set:
            return PALETTE["highlight"], 2
        if b == self.hovered_block_idx:
            return PALETTE["accent"], 2
        return PALETTE["bg"], 1

    def _update_single_block_style(self, b: int):
        rect = self.block_to_rect.get(b)
        if rect is not None:
            outline, width = self._block_border(b)
            self.map_canvas.itemconfig(rect, outline=outline, width=width)

    def _block_at_event(self, event):
        items = self.map_canvas.find_overlapping(event.x, event.y, event.x, event.y)
        for item in reversed(items):
            if item in self.block_rects:
                return self.block_rects[item]
        return None

    def _describe_block_short(self, b: int) -> str:
        if b == 0:
            return f"Block #0 • Superblock (Magic: {self.disk.read_block(0)[:4]!r})"
        if rfs.INODE_START <= b < rfs.BITMAP_BLOCK:
            i0 = (b - rfs.INODE_START) * 2
            return f"Block #{b} • Inode Table (File slots #{i0} & #{i0 + 1})"
        if b == rfs.BITMAP_BLOCK:
            return f"Block #{b} • Allocation Bitmap (tracks free vs. used blocks)"

        alloc = self.disk.is_allocated(b)
        has_data = any(self.disk.read_block(b))
        owners = self.block_owner_map.get(b, [])
        if alloc:
            state = "ALLOCATED"
        elif has_data:
            state = "FREE (still holds deleted data!)"
        else:
            state = "EMPTY (all zeroes)"
        owner_str = ", ".join(f"{name} ({rfs.STATUS_NAME[st]})" for st, name, _ in owners) if owners else "none"
        return f"Block #{b} • {state} • Linked File: {owner_str}"

    def _on_block_hover(self, event):
        b = self._block_at_event(event)
        if b == self.hovered_block_idx or self.disk is None:
            return
        old = self.hovered_block_idx
        self.hovered_block_idx = b
        if old is not None:
            self._update_single_block_style(old)
        if b is not None:
            self._update_single_block_style(b)
            self.hover_info_label.configure(text=self._describe_block_short(b))

    def _on_block_leave(self, _event=None):
        old = self.hovered_block_idx
        self.hovered_block_idx = None
        if old is not None:
            self._update_single_block_style(old)

    def _on_block_click(self, event):
        b = self._block_at_event(event)
        if b is not None and self.disk is not None:
            old = self.selected_block_idx
            self.selected_block_idx = b
            self._update_single_block_style(old)
            self._update_single_block_style(b)
            self._inspect_block(b)

    # ------------------------------------------------------------------------
    # Simple / Hex Block Inspector
    # ------------------------------------------------------------------------
    def _set_inspector_mode(self, mode: str):
        self.inspector_mode.set(mode)
        if mode == "simple":
            self.btn_mode_simple._normal_bg = PALETTE["accent_btn"]
            self.btn_mode_simple.configure(bg=PALETTE["accent_btn"], fg="white", font=("Segoe UI", 8, "bold"))
            self.btn_mode_hex._normal_bg = PALETTE["surface_alt"]
            self.btn_mode_hex.configure(bg=PALETTE["surface_alt"], fg=PALETTE["text"], font=("Segoe UI", 8, "normal"))
        else:
            self.btn_mode_hex._normal_bg = PALETTE["accent_btn"]
            self.btn_mode_hex.configure(bg=PALETTE["accent_btn"], fg="white", font=("Segoe UI", 8, "bold"))
            self.btn_mode_simple._normal_bg = PALETTE["surface_alt"]
            self.btn_mode_simple.configure(bg=PALETTE["surface_alt"], fg=PALETTE["text"], font=("Segoe UI", 8, "normal"))
        self._inspect_block(self.selected_block_idx)

    def _inspect_block(self, b: int):
        if self.disk is None:
            return
        self.hex_title.configure(text=self._describe_block_short(b))
        raw = self.disk.read_block(b)

        self.block_inspector_text.configure(state="normal")
        self.block_inspector_text.delete("1.0", "end")

        if self.inspector_mode.get() == "hex":
            self.block_inspector_text.configure(wrap="none", fg="#7dd3fc", font=("Consolas", 8))
            self.block_inspector_text.insert("1.0", format_hex_dump(raw, base_offset=b * rfs.BLOCK_SIZE, max_bytes=rfs.BLOCK_SIZE))
        else:
            self.block_inspector_text.configure(wrap="word", fg=PALETTE["text"], font=("Segoe UI", 9))
            lines = self._build_simple_block_explanation(b, raw)
            self.block_inspector_text.insert("1.0", lines)
        self.block_inspector_text.configure(state="disabled")

    def _build_simple_block_explanation(self, b: int, raw: bytes) -> str:
        sig = detect_magic_label(raw)
        if b == 0:
            return (
                f"Region: Superblock (Block #0)\n"
                f"Signature: {sig}\n\n"
                "What this block does:\n"
                "Think of Block #0 as the disk's ID card. It stores the magic header 'RFS2' so the operating system "
                "recognizes this 2 MB file as a valid RFS2 virtual disk."
            )
        if rfs.INODE_START <= b < rfs.BITMAP_BLOCK:
            i0 = (b - rfs.INODE_START) * 2
            ino_a = self.disk.read_inode(i0)
            ino_b = self.disk.read_inode(i0 + 1)
            return (
                f"Region: Inode Table (Block #{b})\n"
                f"Stores metadata for 2 file slots (2,048 bytes each):\n"
                f"  • Slot #{i0}: {ino_a.name or '(empty)'} [{rfs.STATUS_NAME[ino_a.status]}] ({ino_a.size:,} B)\n"
                f"  • Slot #{i0 + 1}: {ino_b.name or '(empty)'} [{rfs.STATUS_NAME[ino_b.status]}] ({ino_b.size:,} B)\n\n"
                "What this block does:\n"
                "Each inode remembers a file's name, size, status, and which data blocks belong to it — even after Normal Delete!"
            )
        if b == rfs.BITMAP_BLOCK:
            used = sum(1 for x in range(rfs.DATA_START, rfs.TOTAL_BLOCKS) if self.disk.is_allocated(x))
            return (
                f"Region: Allocation Bitmap (Block #{b})\n"
                f"Currently marked USED: {used} of {rfs.TOTAL_BLOCKS - rfs.DATA_START} data blocks.\n\n"
                "What this block does:\n"
                "Stores 1 byte per block (1 = in use, 0 = free). During Normal Delete, the OS flips these bytes from 1 to 0 "
                "without actually erasing the file's data blocks."
            )

        alloc = self.disk.is_allocated(b)
        has_data = any(raw)
        owners = self.block_owner_map.get(b, [])
        owner_desc = ", ".join(f"{name} ({rfs.STATUS_NAME[st]})" for st, name, _ in owners) if owners else "None"

        if alloc:
            meaning = "This block is IN USE (bitmap = 1). New files will NOT overwrite it."
        elif has_data:
            meaning = (
                "This block is marked FREE (bitmap = 0), BUT old deleted bytes are STILL sitting here! "
                "That's why Metadata Recovery or File Carving can rescue the file — until a new file overwrites this block."
            )
        else:
            meaning = f"This block is completely empty (all {rfs.BLOCK_SIZE:,} bytes are 0x00) — either never used or securely erased."

        preview = raw.rstrip(b"\x00").decode("utf-8", errors="replace")[:260]
        if not preview:
            preview = "(no readable text — all zero bytes)"
        return (
            f"Block #{b}  |  Offset: 0x{b * rfs.BLOCK_SIZE:06X}\n"
            f"Detected Content: {sig}\n"
            f"Referenced By: {owner_desc}\n\n"
            f"In Plain English:\n{meaning}\n\n"
            f"Readable Preview:\n{preview}"
        )

    def _on_file_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            self.selected_inode_idx = None
        else:
            self.selected_inode_idx = int(sel[0])
            ino = self.disk.read_inode(self.selected_inode_idx)
            if ino.blocks:
                self.selected_block_idx = ino.blocks[0]
                self._inspect_block(self.selected_block_idx)
        self._update_context_buttons()
        self._draw_block_map()

    def _get_selected_inode(self):
        sel = self.tree.selection()
        if not sel or self.disk is None:
            return None, None
        idx = int(sel[0])
        return idx, self.disk.read_inode(idx)

    # ------------------------------------------------------------------------
    # Disk & File Actions
    # ------------------------------------------------------------------------
    def action_format_new(self):
        path = filedialog.asksaveasfilename(
            title="Create / Format New Virtual Disk",
            defaultextension=".img",
            initialfile="disk.img",
            filetypes=[("RFS1 Disk Image", "*.img"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            self.disk = rfs.Disk.format(path)
            self.disk_path = os.path.abspath(path)
            self.selected_inode_idx = None
            self.selected_block_idx = 0
            self.refresh_all()
            self.show_toast(f"Formatted fresh 2 MB disk: {os.path.basename(path)}", "success")
        except Exception as exc:
            messagebox.showerror("Format Error", str(exc))

    def action_open_disk(self):
        path = filedialog.askopenfilename(
            title="Open RFS1 Disk Image",
            filetypes=[("RFS1 Disk Image", "*.img"), ("All Files", "*.*")],
        )
        if path:
            self._load_or_init_disk(path)
            self.show_page("explorer")

    def action_load_samples(self):
        if self.disk is None:
            return
        samples = [
            ("photo1.jpg", rfs.make_jpeg(12000, 1)),
            ("photo2.jpg", rfs.make_jpeg(8000, 2)),
            ("report.pdf", rfs.make_pdf(16384, 3)),
            ("logo.png", rfs.make_png(8192, 4)),
            ("notes.txt", rfs.make_text(4000, 5)),
        ]
        added = 0
        for name, data in samples:
            try:
                self.disk.create(name, data)
                added += 1
            except rfs.FSError:
                pass
        self.refresh_all()
        if added:
            self.show_toast(f"Loaded {added} sample file(s) onto {os.path.basename(self.disk_path)}!", "success")
        else:
            self.show_toast("All 5 sample files are already on this disk (or disk is full).", "warn")

    def action_create_file(self):
        if self.disk is None:
            return
        dlg = CreateFileDialog(self)
        self.wait_window(dlg)
        if dlg.result is None:
            return
        name, content = dlg.result
        try:
            slot = self.disk.create(name, content)
            self.selected_inode_idx = slot
            ino = self.disk.read_inode(slot)
            if ino.blocks:
                self.selected_block_idx = ino.blocks[0]
            self.refresh_all()
            self.show_page("explorer")
            self.show_toast(f"Created '{name}' ({len(content):,} bytes) using blocks {rfs.ranges(ino.blocks)}.", "success")
        except rfs.FSError as exc:
            messagebox.showerror("Create Failed", str(exc))

    def action_inspect_file(self):
        idx, ino = self._get_selected_inode()
        if ino is None or ino.status == rfs.FREE:
            return
        raw = b"".join(self.disk.read_block(b) for b in ino.blocks)[:ino.size]
        meta = (
            f"Inode: #{idx}   |   Name: {ino.name}   |   Status: {rfs.STATUS_NAME[ino.status]}\n"
            f"Size: {ino.size:,} bytes   |   Blocks ({len(ino.blocks)}): {rfs.ranges(ino.blocks)}\n"
            f"SHA-256: {rfs.sha(raw)}"
        )
        if ino.status == rfs.DELETED:
            bad = sum(1 for b in ino.blocks if self.disk.is_allocated(b))
            meta += f"\nDeleted File Preview: {len(ino.blocks) - bad}/{len(ino.blocks)} blocks are still unallocated."
        FileInspectorDialog(self, f"Inspect File — {ino.name}", meta, raw)

    def action_export_file(self):
        _, ino = self._get_selected_inode()
        if ino is None or ino.status not in (rfs.ACTIVE, rfs.TRASH):
            return
        save_path = filedialog.asksaveasfilename(title=f"Export {ino.name}", initialfile=ino.name)
        if not save_path:
            return
        try:
            data = self.disk.read(ino.name)
            with open(save_path, "wb") as f:
                f.write(data)
            self.show_toast(f"Exported '{ino.name}' ({len(data):,} bytes) successfully.", "success")
        except Exception as exc:
            messagebox.showerror("Export Failed", str(exc))

    def action_delete(self, mode: str):
        _, ino = self._get_selected_inode()
        if ino is None or ino.status != rfs.ACTIVE:
            return
        if mode == "secure":
            ok = messagebox.askyesno(
                "Confirm Permanent Secure Erase",
                f"Secure Erase will overwrite every block of '{ino.name}' with 0x00 zeroes and wipe its inode.\n\n"
                "It will be IMPOSSIBLE to recover. Continue?",
            )
            if not ok:
                return
        try:
            first_block = ino.blocks[0] if ino.blocks else self.selected_block_idx
            self.disk.delete(ino.name, mode=mode)
            if mode == "secure":
                self.selected_inode_idx = None
                self.selected_block_idx = first_block
            self.refresh_all()
            if mode == "normal":
                self.show_toast(
                    f"Deleted '{ino.name}' (Normal) — blocks turned ORANGE (free, but raw data is still recoverable!).",
                    "warn",
                )
            elif mode == "trash":
                self.show_toast(
                    f"Moved '{ino.name}' to Trash — blocks turned YELLOW (protected from overwrite).",
                    "info",
                )
            else:
                self.show_toast(
                    f"Securely erased '{ino.name}' — all data blocks zeroed (recovery impossible).",
                    "error",
                )
        except rfs.FSError as exc:
            messagebox.showerror("Delete Error", str(exc))

    def action_restore(self):
        _, ino = self._get_selected_inode()
        if ino is None or ino.status != rfs.TRASH:
            return
        try:
            self.disk.restore(ino.name)
            self.refresh_all()
            self.show_toast(f"Restored '{ino.name}' from Recycle Bin (100% intact)!", "success")
        except rfs.FSError as exc:
            messagebox.showerror("Restore Error", str(exc))

    def action_empty_trash(self):
        n = self.disk.empty_trash()
        self.refresh_all()
        self.show_toast(f"Emptied Recycle Bin: {n} file(s) moved to DELETED and blocks released.", "warn")

    def action_recover(self, selected_only: bool):
        names = None
        if selected_only:
            _, ino = self._get_selected_inode()
            if ino is None or ino.status != rfs.DELETED:
                return
            names = [ino.name]

        partial_dir = os.path.join(os.path.dirname(self.disk_path), "partial_recovered")
        results = self.disk.recover_deleted(partial_dir=partial_dir, names=names)
        self.refresh_all()
        if not results:
            self.show_toast("No DELETED files available to recover.", "warn")
            return

        rec = [r for r in results if r["state"] == "recovered"]
        part = [r for r in results if r["state"] == "partial"]
        lost = [r for r in results if r["state"] == "lost"]

        if rec and not part and not lost:
            names_str = ", ".join(r["name"] for r in rec)
            self.show_toast(f"Recovered {len(rec)} file(s) 100% intact: {names_str}", "success")
        else:
            parts = []
            if rec:
                parts.append(f"{len(rec)} fully recovered")
            if part:
                parts.append(f"{len(part)} partial (saved .partial to {os.path.basename(partial_dir)}/)")
            if lost:
                parts.append(f"{len(lost)} completely overwritten")
            self.show_toast("Metadata Recovery: " + " • ".join(parts), "warn", 6000)

    def action_wipe_metadata(self):
        ok = messagebox.askyesno(
            "Simulate Corrupted Inode Table",
            "This clears the entire Inode Table (Blocks 1–16) and Allocation Bitmap (Block 17), "
            "leaving raw file bytes inside the Data Blocks.\n\n"
            "Great for testing File Carving! Proceed?",
        )
        if not ok:
            return
        self.disk.wipe_metadata()
        self.selected_inode_idx = None
        self.refresh_all()
        self.show_toast("Inode Table wiped! Go to 'File Carving Lab' to recover JPEG, PNG & PDF files.", "warn", 6000)

    # ------------------------------------------------------------------------
    # File Carving Actions
    # ------------------------------------------------------------------------
    def _browse_carve_dir(self):
        d = filedialog.askdirectory(title="Select output folder for carved files")
        if d:
            self.carve_outdir_var.set(d)

    def _open_carve_dir(self):
        outdir = self.carve_outdir_var.get().strip()
        if os.path.isdir(outdir) and sys.platform == "win32":
            os.startfile(outdir)
        else:
            self.show_toast("Output folder does not exist yet — run File Carving first.", "warn")

    def action_run_carve(self):
        if self.disk is None:
            return
        outdir = self.carve_outdir_var.get().strip() or os.path.abspath("carved")
        try:
            results = self.disk.carve(outdir)
        except Exception as exc:
            messagebox.showerror("Carving Error", str(exc))
            return

        self.carve_results = results
        self.carve_tree.delete(*self.carve_tree.get_children())
        carved_n = 0
        for idx, item in enumerate(results):
            if item["state"] == "carved":
                carved_n += 1
                self.carve_tree.insert(
                    "",
                    "end",
                    iid=str(idx),
                    values=(item["start"], item["ext"].upper(), "CARVED", f"{item['size']:,}", item["file"], item["sha"][:32] + "..."),
                    tags=("carved",),
                )
            else:
                self.carve_tree.insert(
                    "",
                    "end",
                    iid=str(idx),
                    values=(item["start"], item["ext"].upper(), "INCOMPLETE", "-", "(footer missing)", "-"),
                    tags=("incomplete",),
                )

        if carved_n:
            self.show_toast(f"File Carving rescued {carved_n} intact file(s) into {outdir}!", "success")
        else:
            self.show_toast(
                "No JPEG/PNG/PDF signatures found in unallocated blocks. Try Normal Delete or Wipe Inode Table first.",
                "warn",
                6000,
            )

    def _inspect_carved_item(self, _event=None):
        sel = self.carve_tree.selection()
        if not sel:
            return
        item = self.carve_results[int(sel[0])]
        if item["state"] != "carved" or not item.get("file") or not os.path.isfile(item["file"]):
            return
        with open(item["file"], "rb") as f:
            raw = f.read()
        meta = (
            f"Carved File: {item['file']}\n"
            f"Start Block: #{item['start']}   |   Type: {item['ext'].upper()}   |   Size: {item['size']:,} bytes\n"
            f"SHA-256: {item['sha']}"
        )
        FileInspectorDialog(self, f"Carved File — {os.path.basename(item['file'])}", meta, raw)

    # ------------------------------------------------------------------------
    # 5-Scenario Demo Runner & Chart
    # ------------------------------------------------------------------------
    def action_run_demo(self):
        self.run_demo_btn.set_enabled(False)
        self.run_demo_btn.configure(text="Running Scenarios...")
        workdir = self.demo_workdir_var.get()

        def worker():
            buf = io.StringIO()
            err = None
            try:
                with redirect_stdout(buf):
                    rfs.demo(workdir)
            except Exception as exc:
                err = str(exc)
            self.after(0, lambda: self._on_demo_done(buf.getvalue(), err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_demo_done(self, output: str, err):
        self.run_demo_btn.set_enabled(True)
        self.run_demo_btn.configure(text="Run All 5 Scenarios")
        if err:
            messagebox.showerror("Demo Error", err)
            return

        self.demo_output.configure(state="normal")
        self.demo_output.delete("1.0", "end")
        self.demo_output.insert("1.0", output)
        self.demo_output.configure(state="disabled")

        bars = []
        in_table = False
        for line in output.splitlines():
            if line.startswith("Scenario") and "Rate" in line:
                in_table = True
                continue
            if in_table:
                if not line.strip() or line.startswith("Conclusions:"):
                    break
                parts = line.rsplit(None, 3)
                if len(parts) == 4 and parts[3].endswith("%"):
                    try:
                        bars.append((parts[0].strip(), int(parts[2]), int(parts[1]), int(parts[3][:-1])))
                    except ValueError:
                        pass
        self._draw_demo_chart(bars)
        self.show_toast("5-Scenario OS Benchmark completed! Click S1–S5 above to inspect any disk image.", "success")

    def _draw_demo_chart(self, bars):
        self.last_demo_bars = bars
        c = self.chart_canvas
        c.delete("all")
        c.update_idletasks()
        w = max(c.winfo_width(), 400)
        h = max(c.winfo_height(), 300)

        if not bars:
            c.create_text(
                w // 2,
                h // 2,
                text="Click 'Run All 5 Scenarios' above\nto visualize recovery success rates.",
                fill=PALETTE["muted"],
                font=("Segoe UI", 10),
                justify="center",
            )
            return

        top_pad = 22
        row_h = min(60, max(42, (h - top_pad - 20) // max(1, len(bars))))
        left_pad, right_pad = 16, 68
        bar_w = max(120, w - left_pad - right_pad)

        for idx, (label, ok, tried, pct) in enumerate(bars):
            y = top_pad + idx * row_h
            c.create_text(left_pad, y, text=f"{label}  ({ok}/{tried})", anchor="nw", fill=PALETTE["text"], font=("Segoe UI", 9))
            by1, by2 = y + 21, y + 36
            c.create_rectangle(left_pad, by1, left_pad + bar_w, by2, fill=PALETTE["surface"], outline=PALETTE["border"])
            fill_color = PALETTE["green"] if pct >= 80 else (PALETTE["amber"] if pct > 0 else PALETTE["red"])
            fill_w = max(4 if pct > 0 else 0, int(bar_w * pct / 100))
            if fill_w > 0:
                c.create_rectangle(left_pad, by1, left_pad + fill_w, by2, fill=fill_color, outline="")
            c.create_text(
                left_pad + bar_w + 10, (by1 + by2) // 2, text=f"{pct}%", anchor="w", fill=fill_color, font=("Consolas", 9, "bold")
            )

    def _open_demo_image(self, tag: str):
        path = os.path.join(self.demo_workdir_var.get(), f"{tag}.img")
        if not os.path.isfile(path):
            self.show_toast("Run 'Run All 5 Scenarios' first to generate s1.img – s5.img.", "warn")
            return
        self._load_or_init_disk(path)
        self.show_page("explorer")


def launch_gui(image_path: str = "disk.img"):
    enable_windows_dpi_awareness()
    app = FileRecoveryGUI(initial_image=image_path)
    app.mainloop()


if __name__ == "__main__":
    img = sys.argv[1] if len(sys.argv) > 1 else "disk.img"
    launch_gui(img)
