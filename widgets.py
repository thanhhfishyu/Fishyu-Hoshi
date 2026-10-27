"""Vài widget dựng sẵn cho giao diện: khung cuộn, ô văn bản có chữ gợi ý."""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from theme import Theme


class ScrollFrame(ttk.Frame):
    """Khung cuộn dọc. Đặt nội dung vào `.body`. Lăn chuột khi con trỏ nằm trong khung."""

    def __init__(self, parent, theme: Theme, **kw):
        super().__init__(parent, **kw)
        self.canvas = tk.Canvas(self, bg=theme.c["bg"], highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.body = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns", padx=(6, 0))
        self.body.bind("<Configure>", self._on_body)
        self.canvas.bind("<Configure>", self._on_canvas)
        for w in (self.canvas, self.body):
            w.bind("<Enter>", self._bind_wheel)
            w.bind("<Leave>", self._unbind_wheel)

    def _on_body(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._toggle_bar()

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._win, width=e.width)
        self._toggle_bar()

    def _toggle_bar(self):
        need = self.body.winfo_reqheight() > self.canvas.winfo_height() + 2
        if need and not self.vsb.winfo_ismapped():
            self.vsb.grid()
        elif not need and self.vsb.winfo_ismapped():
            self.vsb.grid_remove()
            self.canvas.yview_moveto(0)

    def _bind_wheel(self, _e=None):
        self.bind_all("<MouseWheel>", self._wheel)
        self.bind_all("<Button-4>", self._wheel)
        self.bind_all("<Button-5>", self._wheel)

    def _unbind_wheel(self, _e=None):
        self.unbind_all("<MouseWheel>")
        self.unbind_all("<Button-4>")
        self.unbind_all("<Button-5>")

    def _wheel(self, e):
        if not self.vsb.winfo_ismapped():
            return
        if getattr(e, "num", None) in (4, 5):
            delta = -1 if e.num == 4 else 1
        else:
            delta = -1 * int(e.delta / 120) if sys.platform == "win32" else -1 * int(e.delta)
        # đừng cướp lăn chuột của ô văn bản / danh sách nằm bên trong
        w = e.widget
        if isinstance(w, (tk.Text, tk.Listbox, ttk.Treeview)):
            return
        self.canvas.yview_scroll(delta, "units")


class HintText(tk.Text):
    """Ô văn bản nhiều dòng có chữ gợi ý mờ khi trống."""

    def __init__(self, parent, theme: Theme, hint: str = "", **kw):
        opts = theme.text_opts("field")
        opts.update(kw)
        super().__init__(parent, wrap="word", undo=True, **opts)
        self.hint, self._fg, self._hint_fg = hint, theme.c["text"], theme.c["faint"]
        self._showing = False
        self.bind("<FocusIn>", self._hide_hint)
        self.bind("<FocusOut>", self._show_hint)
        self._show_hint()

    def _show_hint(self, _e=None):
        if self.hint and not super().get("1.0", "end-1c").strip():
            super().delete("1.0", "end")
            super().insert("1.0", self.hint)
            self.configure(fg=self._hint_fg)
            self._showing = True

    def _hide_hint(self, _e=None):
        if self._showing:
            super().delete("1.0", "end")
            self.configure(fg=self._fg)
            self._showing = False

    def value(self) -> str:
        return "" if self._showing else super().get("1.0", "end-1c").strip()

    def set_value(self, text: str) -> None:
        self._hide_hint()
        super().delete("1.0", "end")
        if text:
            super().insert("1.0", text)
        if self.focus_get() is not self:
            self._show_hint()


def labeled(parent, text: str, row: int, widget, hint: str = "", col: int = 0, span: int = 1,
            style_prefix: str = "Card"):
    """Một hàng: nhãn bên trái, ô nhập bên phải, chữ hướng dẫn nhỏ phía dưới (tuỳ chọn)."""
    ttk.Label(parent, text=text, style=f"{style_prefix}.TLabel").grid(
        row=row, column=col, sticky="nw", padx=(0, 14), pady=(6, 0))
    widget.grid(row=row, column=col + 1, columnspan=span, sticky="ew", pady=(4, 0))
    if hint:
        ttk.Label(parent, text=hint, style=f"{style_prefix}Muted.TLabel", wraplength=520,
                  justify="left").grid(row=row + 1, column=col + 1, columnspan=span, sticky="w",
                                       pady=(2, 4))
