"""Hộp thoại "xin phép": xem trước thay đổi (diff hoặc đoạn code) rồi mới cho trợ lý ghi file / chạy code."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from theme import card

KIND_ICON = {"write": "✎", "edit": "✎", "run": "▷"}


class ApprovalDialog:
    def __init__(self, app, agent, change, on_close=None):
        self.app, self.agent, self.change, self.on_close = app, agent, change, on_close
        th = app.theme
        c = th.c
        name = app.cfg.assistant_name or "Fishyu"
        self.win = win = tk.Toplevel(app.root)
        # không gắn transient: cửa sổ chính có thể đang thu nhỏ mà hộp thoại vẫn phải hiện
        win.title(f"{name} xin phép")
        win.configure(bg=c["bg"])
        win.minsize(620, 460)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = min(860, sw - 80), min(680, sh - 120)
        x, y = (sw - w) // 2, max(20, (sh - h) // 3)
        win.geometry(f"{w}x{h}+{x}+{y}")
        self.rect = self._home = (x, y, w, h)
        win.protocol("WM_DELETE_WINDOW", self.hide)   # đóng = để sau (thông báo vẫn còn nút Xem & duyệt)

        outer = ttk.Frame(win, padding=(20, 18, 20, 16))
        outer.pack(fill="both", expand=True)

        head = ttk.Frame(outer)
        head.pack(fill="x")
        tk.Label(head, image=app.gallery.avatar(44), bg=c["bg"], bd=0).pack(side="left", padx=(0, 12))
        titles = ttk.Frame(head)
        titles.pack(side="left", fill="x", expand=True)
        ttk.Label(titles, text=f"{KIND_ICON.get(change.kind, '•')}  {change.title}", style="H1.TLabel",
                  wraplength=w - 140, justify="left").pack(anchor="w")
        task = getattr(agent, "title", "")
        sub = f"{name} xin phép trong lúc làm “{task}”." if task else f"{name} xin phép."
        if change.why:
            sub += f"  Mục đích: {change.why}"
        ttk.Label(titles, text=sub, style="Muted.TLabel", wraplength=w - 140, justify="left").pack(anchor="w", pady=(2, 0))

        if change.warnings:
            box = tk.Frame(outer, bg=c["surface"], highlightthickness=1, highlightbackground=c["danger"])
            box.pack(fill="x", pady=(12, 0))
            tk.Label(box, text="Cần để ý:", bg=c["surface"], fg=c["danger"], font=th.fonts["bold"],
                     anchor="w").pack(fill="x", padx=12, pady=(8, 0))
            for wtxt in change.warnings:
                tk.Label(box, text=f"⚠  {wtxt}", bg=c["surface"], fg=c["text"], font=th.fonts["base"],
                         anchor="w", justify="left", wraplength=w - 80).pack(fill="x", padx=12)
            tk.Frame(box, height=8, bg=c["surface"]).pack()

        if change.backup_note:
            ttk.Label(outer, text="⛁  " + change.backup_note, style="Muted.TLabel", wraplength=w - 60,
                      justify="left").pack(anchor="w", pady=(10, 0))

        # ---- nút (đặt trước khung xem để không bị đẩy ra ngoài khi cửa sổ thấp)
        btns = ttk.Frame(outer)
        btns.pack(side="bottom", fill="x", pady=(12, 0))
        self.b_ok = ttk.Button(btns, text="✓  Cho phép", style="Accent.TButton", command=lambda: self.decide(True))
        self.b_ok.pack(side="right")
        ttk.Button(btns, text="Không cho phép", style="Danger.TButton", command=lambda: self.decide(False)
                   ).pack(side="right", padx=(0, 8))
        ttk.Button(btns, text="Để sau", style="Ghost.TButton", command=self.hide).pack(side="left")

        note = ttk.Frame(outer)
        note.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Label(note, text="Góp ý cho trợ lý (tuỳ chọn):").pack(side="left")
        self.v_note = tk.StringVar()
        e = ttk.Entry(note, textvariable=self.v_note)
        e.pack(side="left", fill="x", expand=True, padx=(8, 0))

        # ---- xem trước
        view = card(outer, th, padding=0)
        view.outer.pack(fill="both", expand=True, pady=(12, 0))
        kind = "Đoạn code sẽ chạy (thư mục hiện tại = thư mục làm việc):" if change.kind == "run" else \
            "Thay đổi (dòng + là thêm, dòng − là bỏ):"
        ttk.Label(view, text=kind, style="CardMuted.TLabel").pack(anchor="w", padx=12, pady=(8, 4))
        frame = ttk.Frame(view, style="Card.TFrame")
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.text = t = tk.Text(frame, wrap="none", font=th.fonts["mono"], height=16,
                                **{**th.text_opts("log"), "highlightthickness": 0})
        ys = ttk.Scrollbar(frame, orient="vertical", command=t.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=t.xview)
        t.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        t.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        t.tag_configure("add", foreground=c["success"])
        t.tag_configure("del", foreground=c["danger"])
        t.tag_configure("hunk", foreground=c["accent"])
        t.tag_configure("meta", foreground=c["muted"])
        t.tag_configure("comment", foreground=c["muted"])
        t.tag_configure("kw", foreground=c["accent"])
        self._fill(change)
        t.configure(state="disabled")

        win.bind("<Escape>", lambda _e: self.hide())
        if hasattr(app, "_guard_keys"):
            app._guard_keys(win)
        self.show()

    # ---------------------------------------------------------------- nội dung
    def _fill(self, change):
        t = self.text
        text = change.preview if len(change.preview) <= 200_000 else change.preview[:200_000] + "\n… (còn nữa)"
        if change.kind == "run":
            import keyword
            import re
            kw = re.compile(r"\b(" + "|".join(keyword.kwlist) + r")\b")
            for i, line in enumerate(text.split("\n"), 1):
                t.insert("end", f"{i:>4}  ", "meta")
                body = t.index("end-1c")
                t.insert("end", line + "\n")
                code = line if re.search(r"['\"].*#", line) else line.partition("#")[0]
                for m in kw.finditer(code):
                    t.tag_add("kw", f"{body}+{m.start()}c", f"{body}+{m.end()}c")
                if len(code) < len(line):
                    t.tag_add("comment", f"{body}+{len(code)}c", f"{body} lineend")
            return
        for line in text.split("\n"):
            tag = ()
            if line.startswith(("+++", "---")):
                tag = ("meta",)
            elif line.startswith("@@"):
                tag = ("hunk",)
            elif line.startswith("+"):
                tag = ("add",)
            elif line.startswith("-"):
                tag = ("del",)
            t.insert("end", line + "\n", tag)

    # ---------------------------------------------------------------- điều khiển
    def show(self):
        if not self.win.winfo_exists():
            return
        self.win.deiconify()
        try:
            mapped = self.win.winfo_ismapped()
            self.rect = (self.win.winfo_x(), self.win.winfo_y(), self.win.winfo_width(),
                         self.win.winfo_height()) if mapped else self._home
        except tk.TclError:
            self.rect = self._home
        self.win.attributes("-topmost", True)
        self.win.lift()
        try:
            self.win.focus_force()
        except tk.TclError:
            pass
        self.win.after(1500, lambda: self.win.winfo_exists() and self.win.attributes("-topmost", False))

    def hide(self):
        if self.win.winfo_exists():
            self.win.withdraw()
        self.rect = None

    def decide(self, ok: bool):
        self.agent.approve(ok, self.v_note.get())
        self.close()

    def close(self):
        if self.win.winfo_exists():
            self.win.destroy()
        if self.on_close:
            self.on_close(self)

    @property
    def alive(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False
