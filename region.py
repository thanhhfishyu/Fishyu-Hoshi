"""Cửa sổ mờ phủ toàn màn hình để kéo chọn vùng, và viền đỏ hiển thị vùng đã chọn."""
from __future__ import annotations

import tkinter as tk

import winutil


def select_region(root: tk.Tk, callback) -> None:
    """Mở lớp phủ; kéo chuột để chọn vùng. Gọi callback((left, top, w, h)) hoặc callback(None)."""
    vl, vt, vw, vh = winutil.virtual_screen()
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.geometry(f"{vw}x{vh}+{vl}+{vt}")
    top.attributes("-topmost", True)
    top.attributes("-alpha", 0.3)
    top.configure(bg="black", cursor="crosshair")
    canvas = tk.Canvas(top, bg="black", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    # canh giữa màn hình chính (màn hình chính luôn bắt đầu ở toạ độ 0,0)
    canvas.create_text(-vl + root.winfo_screenwidth() // 2, -vt + 40,
                       text="Kéo chuột để chọn vùng cửa sổ app học  •  Esc để huỷ",
                       fill="white", font=("Segoe UI", 16, "bold"))

    state = {"start": None, "rect": None, "done": False}

    def finish(result):
        if state["done"]:
            return
        state["done"] = True
        top.destroy()
        callback(result)

    def on_press(e):
        state["start"] = (e.x_root, e.y_root, e.x, e.y)
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y,
                                                outline="#ff3b30", width=3, fill="white")

    def on_drag(e):
        if state["start"]:
            _, _, sx, sy = state["start"]
            canvas.coords(state["rect"], sx, sy, e.x, e.y)

    def on_release(e):
        if not state["start"]:
            return
        x0, y0, _, _ = state["start"]
        left, topy = min(x0, e.x_root), min(y0, e.y_root)
        w, h = abs(e.x_root - x0), abs(e.y_root - y0)
        finish((left, topy, w, h) if w >= 80 and h >= 80 else None)

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    top.bind("<Escape>", lambda e: finish(None))
    top.focus_force()
    top.grab_set()


def flash_region(root: tk.Tk, region, ms: int = 1800, color: str = "#ff3b30") -> None:
    """Vẽ viền quanh vùng trong `ms` mili-giây (viền nằm NGOÀI vùng nên không lọt vào ảnh chụp)."""
    left, top, w, h = region
    t = 4
    bars = [(left - t, top - t, w + 2 * t, t), (left - t, top + h, w + 2 * t, t),
            (left - t, top, t, h), (left + w, top, t, h)]
    wins = []
    for x, y, bw, bh in bars:
        win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=color)
        win.geometry(f"{bw}x{bh}+{x}+{y}")
        wins.append(win)
    root.after(ms, lambda: [w_.destroy() for w_ in wins])
