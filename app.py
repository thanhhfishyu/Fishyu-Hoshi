"""Fishyu — trợ lý kiêm đồng nghiệp AI: trò chuyện, nhận việc, tự làm trên màn hình, tự học."""
from __future__ import annotations

import copy
import datetime as dt
import os
import queue
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import messagebox, simpledialog, ttk

import winutil

winutil.enable_dpi_awareness()  # phải gọi trước khi tạo cửa sổ Tk

import capture  # noqa: E402
import chat as chatmod  # noqa: E402
import llm  # noqa: E402
import region as regionmod  # noqa: E402
from agent import Agent  # noqa: E402
from config import (APP_TITLE, APP_VERSION, GEMINI_MODELS, OPENAI_MODEL_HINTS,  # noqa: E402
                    OPENAI_PRESETS, Config, config_dir)
from notify import Notifier  # noqa: E402
from tasks import (FINAL, MODES, REGION_MODES, REPEATS, TIME_FMT, Task,  # noqa: E402
                   TaskStore, parse_schedule)
from theme import Theme, card  # noqa: E402
from widgets import HintText, ScrollFrame, labeled  # noqa: E402

PROVIDERS = {
    "Gemini (Google AI Studio)": "gemini",
    "Tương thích OpenAI (OpenRouter, Groq, OpenAI, CKEY…)": "openai",
}
PROVIDER_LABEL = {v: k for k, v in PROVIDERS.items()}
REASONING = {
    "Thấp — nhanh (khuyên dùng)": "low",
    "Tắt — nhanh nhất, dễ sai hơn": "off",
    "Mặc định của model — chậm, kỹ nhất": "default",
}
REASONING_LABEL = {v: k for k, v in REASONING.items()}
IMAGE_SIZES = ["1024", "1280", "1600"]

# chỉ dùng ký tự trong mặt phẳng cơ bản (BMP): Tk 8.6 trên Windows hiển thị emoji ngoài BMP không ổn định
PAGES = [
    ("chat", "✉", "Trò chuyện"),
    ("tasks", "☰", "Công việc"),
    ("study", "✎", "Tự học"),
    ("api", "⚡", "Kết nối AI"),
    ("settings", "⚙", "Cài đặt"),
    ("log", "≣", "Nhật ký"),
]

# ô cài đặt ↔ trường trong Config: (kiểu, giá trị nhỏ nhất, lớn nhất)
NUMERIC = {
    "wpm_min": (int, 5, 200), "wpm_max": (int, 5, 200), "min_interval": (float, 0, 120),
    "max_steps": (int, 10, 5000), "max_pages": (int, 1, 999), "max_restarts": (int, 1, 20),
    "start_delay": (int, 0, 30), "general_max_steps": (int, 5, 2000), "notify_seconds": (int, 2, 60),
}
BOOLS = ["fast_mode", "draw_grid", "auto_restart", "notify_enabled", "notify_progress",
         "notify_sound", "notify_chat"]
STRINGS = ["user_name", "assistant_name"]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = Config.load()
        self.theme = Theme(root, self.cfg.theme)
        self.q: queue.Queue = queue.Queue()
        self.log_path = os.path.join(config_dir(), "log.txt")
        self.log_lines: deque[str] = deque(maxlen=3000)
        self.tasks = TaskStore()
        self.chat = chatmod.ChatStore()
        self.input_busy = threading.Event()
        self.agent: Agent | None = None
        self.current: Task | None = None
        self.countdown: dict | None = None
        self.queue_running = False
        self.chat_busy = False
        self.page = "chat"
        self.vars: dict[str, tk.Variable] = {}
        self._save_after = None
        self.log_box = None

        self.notifier = Notifier(root, self.theme, lambda: self.cfg, self._avoid_rects,
                                 self.input_busy, self._bring_to_front)

        root.title(f"{APP_TITLE} — trợ lý & đồng nghiệp AI")
        root.geometry("1100x740")
        root.minsize(940, 640)
        self._build()
        self._start_hotkey()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._drain)
        root.after(1000, self._tick)
        root.after(600, self._startup_checks)

    # ================================================================ khung chính
    def _build(self):
        c = self.theme.c
        self.shell = tk.Frame(self.root, bg=c["bg"])
        self.shell.pack(fill="both", expand=True)
        self.shell.columnconfigure(1, weight=1)
        self.shell.rowconfigure(0, weight=1)

        # ---- thanh bên
        side_outer = tk.Frame(self.shell, bg=c["border"])
        side_outer.grid(row=0, column=0, sticky="nsw")
        side = ttk.Frame(side_outer, style="Sidebar.TFrame", padding=(14, 18, 14, 14), width=220)
        side.pack(fill="both", expand=True, padx=(0, 1))
        side.pack_propagate(False)
        brand = ttk.Frame(side, style="Sidebar.TFrame")
        brand.pack(fill="x", padx=6, pady=(0, 20))
        tk.Label(brand, text="F", bg=c["accent"], fg=c["on_accent"], font=self.theme.fonts["brand"],
                 width=2).pack(side="left", padx=(0, 10))
        names = ttk.Frame(brand, style="Sidebar.TFrame")
        names.pack(side="left")
        ttk.Label(names, text=APP_TITLE, style="Brand.TLabel").pack(anchor="w")
        ttk.Label(names, text=f"Phiên bản {APP_VERSION}",
                  style="SidebarMuted.TLabel").pack(anchor="w")
        self.nav = {}
        for key, icon, label in PAGES:
            b = ttk.Button(side, text=f"{icon}   {label}", style="Nav.TButton",
                           command=lambda k=key: self.show_page(k))
            b.pack(fill="x", pady=1)
            self.nav[key] = b

        bottom = ttk.Frame(side, style="Sidebar.TFrame")
        bottom.pack(side="bottom", fill="x")
        ttk.Separator(bottom).pack(fill="x", pady=(0, 10))
        self.btn_theme = ttk.Button(bottom, style="Nav.TButton", command=self._toggle_theme,
                                    text="☀   Giao diện sáng" if self.theme.name == "dark"
                                    else "☾   Giao diện tối")
        self.btn_theme.pack(fill="x")

        # ---- nội dung
        content = ttk.Frame(self.shell)
        content.grid(row=0, column=1, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(0, weight=1)
        self.pages_host = ttk.Frame(content, padding=(26, 20, 26, 12))
        self.pages_host.grid(row=0, column=0, sticky="nsew")
        self.pages_host.columnconfigure(0, weight=1)
        self.pages_host.rowconfigure(0, weight=1)

        self._build_statusbar(content)

        self.pages = {}
        builders = {"chat": self._page_chat, "tasks": self._page_tasks, "study": self._page_study,
                    "api": self._page_api, "settings": self._page_settings, "log": self._page_log}
        for key, *_ in PAGES:
            frame = ttk.Frame(self.pages_host)
            frame.grid(row=0, column=0, sticky="nsew")
            builders[key](frame)
            self.pages[key] = frame
        self._load_into_ui()
        self.show_page(self.page)
        self._refresh_tasks()
        self._render_chat()
        self._refresh_status()

    def _build_statusbar(self, parent):
        c = self.theme.c
        bar_outer = tk.Frame(parent, bg=c["border"])
        bar_outer.grid(row=1, column=0, sticky="ew")
        bar = ttk.Frame(bar_outer, style="Card.TFrame", padding=(26, 10))
        bar.pack(fill="x", pady=(1, 0))
        self.btn_stop = ttk.Button(bar, text="■  Dừng (F8)", style="Danger.TButton", command=self._stop_all)
        self.btn_stop.pack(side="right")
        self.btn_queue = ttk.Button(bar, text="▶  Chạy hàng đợi", width=20, command=self._toggle_queue)
        self.btn_queue.pack(side="right", padx=(0, 8))
        self.status_dot = tk.Label(bar, text="●", bg=c["surface"], fg=c["faint"], font=self.theme.fonts["base"])
        self.status_dot.pack(side="left")
        self.lbl_status = ttk.Label(bar, text="", style="Card.TLabel")
        self.lbl_status.pack(side="left", padx=(8, 12), fill="x", expand=True)

    def show_page(self, key: str):
        self.page = key
        self.pages[key].tkraise()
        for k, b in self.nav.items():
            b.configure(style="NavActive.TButton" if k == key else "Nav.TButton")
        if key == "chat":
            self.root.after(50, lambda: self.chat_input.focus_set())
        if key == "tasks":
            self._refresh_tasks()

    def _header(self, parent, title: str, subtitle: str = "", right=None) -> ttk.Frame:
        h = ttk.Frame(parent)
        h.pack(fill="x", pady=(0, 14))
        if right:
            right(h)  # nút bên phải đặt trước để chữ dài không đẩy nút ra ngoài
        left = ttk.Frame(h)
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text=title, style="H1.TLabel").pack(anchor="w")
        if subtitle:
            sub = ttk.Label(left, text=subtitle, style="Muted.TLabel", justify="left")
            sub.pack(anchor="w", pady=(2, 0), fill="x")
            sub.bind("<Configure>", lambda e: sub.configure(wraplength=max(200, e.width - 8)))
        return h

    def _toggle_theme(self):
        self._read_from_ui(silent=True)
        self.cfg.theme = "light" if self.theme.name == "dark" else "dark"
        self.cfg.save()
        self.theme.set(self.cfg.theme)
        self.shell.destroy()
        self.vars.clear()
        self._build()

    # ================================================================ trang Trò chuyện
    def _page_chat(self, page):
        def right(h):
            ttk.Button(h, text="Xoá trò chuyện", style="Ghost.TButton", command=self._clear_chat
                       ).pack(side="right")
        name = self.cfg.assistant_name or APP_TITLE
        self._header(page, "Trò chuyện", f"Tâm sự, hỏi han, hay nhờ {name} làm việc giúp — "
                     "cứ nói như với một người bạn.", right)

        # ô soạn tin đặt trước (side=bottom) để luôn hiện dù cửa sổ thấp
        comp = card(page, self.theme, padding=(12, 10))
        comp.outer.pack(side="bottom", fill="x", pady=(12, 0))
        comp.columnconfigure(0, weight=1)
        self.chat_input = HintText(comp, self.theme, height=3,
                                   hint="Nhắn gì đó… (Enter để gửi, Shift+Enter xuống dòng). "
                                        "Ví dụ: \"9h sáng mai trả lời hết tin nhắn chưa đọc giúp mình\"",
                                   highlightthickness=0, padx=4, pady=4)
        self.chat_input.grid(row=0, column=0, columnspan=3, sticky="ew")
        self.chat_input.bind("<Return>", self._chat_enter)
        self.chat_input.bind("<KP_Enter>", self._chat_enter)
        self.v_chat_img = tk.BooleanVar(value=False)
        ttk.Checkbutton(comp, text="Gửi kèm ảnh vùng làm việc để bạn ấy nhìn thấy màn hình",
                        variable=self.v_chat_img, style="Card.TCheckbutton"
                        ).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.btn_send = ttk.Button(comp, text="Gửi  ➤", style="Accent.TButton", command=self._send_chat)
        self.btn_send.grid(row=1, column=2, sticky="e", pady=(8, 0))

        box = card(page, self.theme, padding=0)
        box.outer.pack(fill="both", expand=True)
        self.chat_view = tk.Text(box, wrap="word", state="disabled", cursor="arrow", width=40, height=10,
                                 **{**self.theme.text_opts("chat"), "highlightthickness": 0,
                                    "padx": 16, "pady": 12})
        sb = ttk.Scrollbar(box, orient="vertical", command=self.chat_view.yview)
        self.chat_view.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.chat_view.pack(side="left", fill="both", expand=True)
        self.chat_view.tag_configure("gap", spacing1=6)
        self._chat_width = 0
        self.chat_view.bind("<Configure>", self._chat_resized)

    def _chat_resized(self, e):
        # vẽ lại bong bóng khi đổi độ rộng đáng kể (bong bóng có độ rộng theo khung)
        if abs(e.width - self._chat_width) > 24:
            self._chat_width = e.width
            if getattr(self, "_chat_rerender", None):
                self.root.after_cancel(self._chat_rerender)
            self._chat_rerender = self.root.after(120, self._render_chat)

    def _chat_enter(self, e):
        if e.state & 0x0001:  # Shift → xuống dòng
            return None
        self._send_chat()
        return "break"

    def _bubble(self, text: str, me: bool, meta: str = "", extra=None, kind: str = "msg"):
        """Một tin nhắn: dòng tên/giờ nhỏ + bong bóng bo màu, canh phải (bạn) hoặc trái (trợ lý)."""
        cv, c, f = self.chat_view, self.theme.c, self.theme.fonts
        width = max(320, (self._chat_width or cv.winfo_width()) - 40)
        holder = tk.Frame(cv, bg=c["surface"])
        holder.columnconfigure(0, weight=1)
        tk.Frame(holder, bg=c["surface"], width=width, height=1).grid(row=0, column=0)
        side = "e" if me else "w"
        if kind == "center":
            tk.Label(holder, text=text, bg=c["surface"], fg=c["faint"], font=f["small"]
                     ).grid(row=1, column=0, pady=(4, 2))
        else:
            if meta:
                tk.Label(holder, text=meta, bg=c["surface"], fg=c["faint"], font=f["small"]
                         ).grid(row=1, column=0, sticky=side, padx=4)
            bg = c["bubble_me"] if me else c["bubble_ai"]
            fg = c["bubble_me_text"] if me else c["bubble_ai_text"]
            if kind == "typing":
                bg, fg = c["surface2"], c["muted"]
            lbl = tk.Label(holder, text=text, bg=bg, fg=fg, font=f["base"], justify="left", anchor="w",
                           wraplength=int(width * 0.72), padx=14, pady=9)
            lbl.grid(row=2, column=0, sticky=side, pady=(2, 0))
            lbl.bind("<Button-3>", lambda e, t=text: self._copy_menu(e, t))
            if extra:
                extra(holder).grid(row=3, column=0, sticky=side, pady=(6, 0))
        cv.window_create("end", window=holder)
        cv.insert("end", "\n", "gap")

    def _copy_menu(self, e, text: str):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Sao chép", command=lambda: (self.root.clipboard_clear(),
                                                          self.root.clipboard_append(text)))
        m.tk_popup(e.x_root, e.y_root)

    def _render_chat(self):
        cv = self.chat_view
        if not cv.winfo_exists():
            return
        cv.configure(state="normal")
        for w in cv.winfo_children():
            w.destroy()
        cv.delete("1.0", "end")
        name = self.cfg.assistant_name or APP_TITLE
        if not self.chat.messages:
            who = f", {self.cfg.user_name}" if self.cfg.user_name else ""
            self._bubble(f"Chào{who}! Mình là {name} — vừa là bạn tâm sự, vừa là đồng nghiệp làm việc "
                         "trên máy giúp bạn. Bạn muốn trò chuyện chuyện gì, hay có việc gì cần mình làm hộ?",
                         me=False, meta=name)
            if not self.cfg.api_key:
                self._bubble("Chưa có API key — vào mục Kết nối AI để kết nối trước nhé.", False, kind="center")
        last_day = None
        for i, m in enumerate(self.chat.messages[-120:], start=max(0, len(self.chat.messages) - 120)):
            day = m.get("time", "")[:10]
            if day and day != last_day:
                try:
                    d = dt.datetime.strptime(day, "%Y-%m-%d").strftime("%d/%m/%Y")
                except ValueError:
                    d = day
                self._bubble(f"— {d} —", False, kind="center")
                last_day = day
            self._render_msg(m, i)
        if self.chat_busy:
            self._bubble(f"{name} đang trả lời…", False, kind="typing")
        cv.configure(state="disabled")
        cv.update_idletasks()
        cv.see("end")

    def _render_msg(self, m: dict, idx: int):
        c, f = self.theme.c, self.theme.fonts
        me = m["role"] == "user"
        who = (self.cfg.user_name or "Bạn") if me else (self.cfg.assistant_name or APP_TITLE)
        meta = f"{who} · {m.get('time', '')[11:16]}" + ("  · kèm ảnh màn hình" if m.get("image") else "")
        t = m.get("task")
        extra = None
        if t and not me:
            def extra(parent, t=t, idx=idx):
                box = tk.Frame(parent, bg=c["accent_soft"], padx=14, pady=10,
                               highlightthickness=1, highlightbackground=c["border"])
                tk.Label(box, text="☰  Đề xuất công việc", bg=c["accent_soft"], fg=c["accent"],
                         font=f["small"]).pack(anchor="w")
                tk.Label(box, text=t.get("title", ""), bg=c["accent_soft"], fg=c["text"], font=f["bold"],
                         wraplength=420, justify="left").pack(anchor="w", pady=(2, 0))
                info = MODES.get(t.get("mode", "general"), "")
                if t.get("schedule"):
                    info += f" · hẹn {t['schedule']}"
                tk.Label(box, text=info, bg=c["accent_soft"], fg=c["muted"], font=f["small"]).pack(anchor="w")
                row = tk.Frame(box, bg=c["accent_soft"])
                row.pack(anchor="w", pady=(8, 0))
                if t.get("assigned"):
                    tk.Label(row, text="✓ Đã giao việc", bg=c["accent_soft"], fg=c["success"],
                             font=f["bold"]).pack(side="left")
                else:
                    ttk.Button(row, text="Giao việc này", style="Accent.TButton",
                               command=lambda: self._assign_from_chat(idx, edit=False)).pack(side="left")
                    ttk.Button(row, text="Xem & sửa trước",
                               command=lambda: self._assign_from_chat(idx, edit=True)).pack(side="left", padx=(6, 0))
                return box
        self._bubble(m["text"], me, meta, extra)

    def _send_chat(self):
        text = self.chat_input.value()
        if not text or self.chat_busy:
            return
        if not self.cfg.api_key:
            self.show_page("api")
            messagebox.showinfo("Kết nối AI", "Hãy nhập API key trước khi trò chuyện.")
            return
        self._read_from_ui(silent=True)
        with_img = bool(self.v_chat_img.get())
        if with_img and not self.cfg.region:
            messagebox.showinfo("Ảnh màn hình", "Chưa chọn vùng làm việc — vào mục Tự học hoặc "
                                "khi giao việc để chọn vùng.")
            with_img = False
        self.chat_input.set_value("")
        self.chat.add("user", text, image=with_img)
        self.chat_busy = True
        self.btn_send.configure(state="disabled")
        self._render_chat()
        cfg = copy.deepcopy(self.cfg)
        system, user_text = chatmod.build_request(self.chat, cfg, self.tasks.summary())
        region = tuple(cfg.region) if with_img and cfg.region else None

        def work():
            try:
                jpeg = None
                if region:
                    jpeg = capture.prepare(capture.grab(region), cfg.image_max_width)
                client = llm.make_client(cfg)
                raw = llm.complete_with_retry(client, system, user_text, jpeg, threading.Event(),
                                              self.log, max_retries=3)
                reply, task = chatmod.parse_reply(raw)
                self.ui(lambda: self._chat_reply(reply, task))
            except Exception as e:  # noqa: BLE001
                err = str(e)
                self.ui(lambda: self._chat_reply(f"(Mình chưa trả lời được: {err})", None, error=True))
        threading.Thread(target=work, daemon=True).start()

    def _chat_reply(self, reply: str, task: dict | None, error: bool = False):
        self.chat_busy = False
        self.btn_send.configure(state="normal")
        self.chat.add("assistant", reply, task=task)
        self._render_chat()
        if self.cfg.notify_chat and not winutil.app_is_foreground(self.root):
            actions = [("Mở trò chuyện", lambda: (self._bring_to_front(), self.show_page("chat")))]
            if task:
                idx = len(self.chat.messages) - 1
                actions.insert(0, ("Giao việc này", lambda: self._assign_from_chat(idx, edit=False)))
            self.notifier.notify("error" if error else "chat", self.cfg.assistant_name or APP_TITLE,
                                 reply[:220] + ("…" if len(reply) > 220 else ""), actions=actions,
                                 key="chat")

    def _assign_from_chat(self, idx: int, edit: bool):
        try:
            m = self.chat.messages[idx]
        except IndexError:
            return
        t = m.get("task") or {}
        if t.get("assigned"):
            return
        sched = ""
        try:
            when = parse_schedule(t.get("schedule", ""))
            sched = when.strftime(TIME_FMT) if when else ""
        except ValueError:
            pass
        task = Task(title=t.get("title", "Việc mới"), instruction=t.get("instruction", ""),
                    mode=t.get("mode", "general"), schedule=sched)

        def done(saved: Task | None):
            if saved:
                t["assigned"] = saved.id
                self.chat.save()
                self._render_chat()

        if edit:
            TaskDialog(self, task, on_save=done, is_new=True)
        else:
            self.tasks.add(task)
            self._after_new_task(task, start=True)
            done(task)

    def _clear_chat(self):
        if self.chat.messages and messagebox.askyesno("Xoá trò chuyện", "Xoá toàn bộ lịch sử trò chuyện?"):
            self.chat.clear()
            self._render_chat()

    # ================================================================ trang Công việc
    def _page_tasks(self, page):
        def right(h):
            ttk.Button(h, text="+  Giao việc mới", style="Accent.TButton",
                       command=lambda: TaskDialog(self, None)).pack(side="right")
            ttk.Button(h, text="Dọn việc đã xong", style="Ghost.TButton", command=self._clear_finished
                       ).pack(side="right", padx=(0, 8))
        self._header(page, "Công việc", "Giao việc như cho một đồng nghiệp: mô tả bằng lời, hẹn giờ nếu muốn. "
                     "Việc làm lần lượt theo thứ tự trong danh sách.", right)

        reg = card(page, self.theme, padding=(16, 10))
        reg.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(reg, text="Vùng làm việc mặc định:", style="CardBold.TLabel").pack(side="left")
        self.lbl_region_tasks = ttk.Label(reg, text="", style="Card.TLabel")
        self.lbl_region_tasks.pack(side="left", padx=(8, 0))
        ttk.Button(reg, text="Hiện vùng", style="Ghost.TButton", command=self._show_region).pack(side="right")
        ttk.Button(reg, text="Chọn vùng", command=self._pick_region).pack(side="right", padx=(0, 6))

        body = ttk.Frame(page)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="taskcols")
        body.columnconfigure(1, weight=2, uniform="taskcols")
        body.rowconfigure(0, weight=1)

        lst = card(body, self.theme, padding=0)
        lst.outer.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        cols = ("mode", "when", "status")
        self.tree = ttk.Treeview(lst, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="  Việc", anchor="w")
        self.tree.heading("mode", text="Chế độ", anchor="w")
        self.tree.heading("when", text="Hẹn giờ", anchor="w")
        self.tree.heading("status", text="Trạng thái", anchor="w")
        self.tree.column("#0", width=200, minwidth=140, stretch=True)
        self.tree.column("mode", width=86, minwidth=70, stretch=False)
        self.tree.column("when", width=104, minwidth=80, stretch=False)
        self.tree.column("status", width=104, minwidth=80, stretch=False)
        c = self.theme.c
        for st, color in (("done", c["success"]), ("failed", c["danger"]), ("blocked", c["warning"]),
                          ("running", c["accent"]), ("waiting", c["accent"]), ("stopped", c["muted"])):
            self.tree.tag_configure(st, foreground=color)
        tsb = ttk.Scrollbar(lst, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_task_detail())
        self.tree.bind("<Double-1>", lambda e: self._edit_selected())
        self.tasks_empty = ttk.Label(lst, style="CardMuted.TLabel", justify="center",
                                     text="Chưa có việc nào.\nBấm \"+ Giao việc mới\", hoặc nhờ trong "
                                          "mục Trò chuyện.")

        det = card(body, self.theme)
        det.outer.grid(row=0, column=1, sticky="nsew")
        det.columnconfigure(0, weight=1)
        self.d_title = ttk.Label(det, text="", style="CardH2.TLabel", wraplength=300, justify="left")
        self.d_title.grid(row=0, column=0, sticky="w")
        self.d_meta = ttk.Label(det, text="", style="CardMuted.TLabel", wraplength=300, justify="left")
        self.d_meta.grid(row=1, column=0, sticky="w", pady=(2, 8))
        det.bind("<Configure>", lambda e: [w.configure(wraplength=max(160, e.width - 40))
                                           for w in (self.d_title, self.d_meta)])
        self.d_text = tk.Text(det, height=8, width=30, wrap="word", state="disabled",
                              **{**self.theme.text_opts("log"), "highlightthickness": 0})
        self.d_text.grid(row=2, column=0, sticky="nsew")
        det.rowconfigure(2, weight=1)
        self.d_btns = ttk.Frame(det, style="Card.TFrame")
        self.d_btns.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.b_run = ttk.Button(self.d_btns, text="▶ Làm ngay", style="Accent.TButton", command=self._run_selected)
        self.b_answer = ttk.Button(self.d_btns, text="↩ Trả lời câu hỏi", style="Accent.TButton",
                                   command=self._answer_dialog)
        self.b_edit = ttk.Button(self.d_btns, text="Sửa", command=self._edit_selected)
        self.b_retry = ttk.Button(self.d_btns, text="Làm lại", command=self._retry_selected)
        self.d_moves = moves = ttk.Frame(det, style="Card.TFrame")
        moves.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(moves, text="↑", width=3, style="Ghost.TButton", command=lambda: self._move_selected(-1)
                   ).pack(side="left")
        ttk.Button(moves, text="↓", width=3, style="Ghost.TButton", command=lambda: self._move_selected(1)
                   ).pack(side="left")
        ttk.Label(moves, text="thứ tự làm", style="CardMuted.TLabel").pack(side="left", padx=(4, 0))
        self.b_del = ttk.Button(moves, text="Xoá", style="Ghost.TButton", command=self._delete_selected)

    def _selected_task(self) -> Task | None:
        sel = self.tree.selection() if hasattr(self, "tree") else ()
        return self.tasks.get(sel[0]) if sel else None

    def _refresh_tasks(self):
        if not hasattr(self, "tree"):
            return
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for t in self.tasks.items:
            icon = {"done": "✓", "failed": "✕", "blocked": "!", "running": "▶", "waiting": "?",
                    "stopped": "■"}.get(t.status, "•")
            self.tree.insert("", "end", iid=t.id, text=f"  {icon}  {t.title}",
                             values=(MODES.get(t.mode, t.mode), t.display_when(), t.display_status()),
                             tags=(t.status,))
        if not self.tasks.items:
            self.tasks_empty.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.tasks_empty.place_forget()
        keep = [k for k in keep if self.tasks.get(k)]
        if keep:
            self.tree.selection_set(keep)
        elif self.tasks.items:
            self.tree.selection_set(self.tasks.items[-1].id)
        self._show_task_detail()
        self._update_region_label()

    def _show_task_detail(self):
        t = self._selected_task()
        for b in (self.b_run, self.b_answer, self.b_edit, self.b_retry, self.b_del):
            b.pack_forget()
        self.d_text.configure(state="normal")
        self.d_text.delete("1.0", "end")
        if not t:
            self.d_title.configure(text="Chọn một việc để xem chi tiết")
            self.d_meta.configure(text="")
            self.d_text.configure(state="disabled")
            return
        self.d_title.configure(text=t.title)
        meta = [MODES.get(t.mode, t.mode), t.display_status(), REGION_MODES.get(t.region_mode, "")]
        if t.when():
            meta.append("hẹn " + t.display_when())
        if t.repeat != "none":
            meta.append(REPEATS.get(t.repeat, ""))
        if t.finished:
            meta.append("xong lúc " + t.finished[11:])
        self.d_meta.configure(text=" · ".join(m for m in meta if m))
        if t.question:
            self.d_text.insert("end", "? Đang hỏi bạn:\n" + t.question + "\n\n")
        if t.result:
            self.d_text.insert("end", "✎ Báo cáo:\n" + t.result + "\n\n")
        self.d_text.insert("end", "Yêu cầu:\n" + (t.instruction or t.title))
        self.d_text.configure(state="disabled")
        running = self.current is not None and self.current.id == t.id
        if t.status == "waiting" and running:
            self.b_answer.pack(side="left")
        elif t.status == "pending":
            self.b_run.pack(side="left")
        if t.status in FINAL:
            self.b_retry.pack(side="left", padx=(6, 0))
        if not running:
            self.b_edit.pack(side="left", padx=(6, 0))
            self.b_del.pack(side="right")  # nằm ở hàng dưới, cạnh nút đổi thứ tự

    def _run_selected(self):
        t = self._selected_task()
        if t and t.status == "pending":
            t.schedule = ""
            self.tasks.save()
            self._start_task(t)

    def _retry_selected(self):
        t = self._selected_task()
        if not t or (self.current and self.current.id == t.id):
            return
        t.status, t.result, t.question, t.finished = "pending", "", "", ""
        self.tasks.save()
        self._after_new_task(t, start=True)

    def _edit_selected(self):
        t = self._selected_task()
        if t and not (self.current and self.current.id == t.id):
            TaskDialog(self, t)

    def _delete_selected(self):
        t = self._selected_task()
        if t and not (self.current and self.current.id == t.id):
            if messagebox.askyesno("Xoá việc", f"Xoá \"{t.title}\"?"):
                self.tasks.remove(t.id)
                self._refresh_tasks()

    def _move_selected(self, d: int):
        t = self._selected_task()
        if t:
            self.tasks.move(t.id, d)
            self._refresh_tasks()

    def _clear_finished(self):
        n = self.tasks.clear_finished()
        self._refresh_tasks()
        if n:
            self.log(f"Đã dọn {n} việc đã xong / đã dừng.")

    def _answer_dialog(self):
        if not (self.agent and self.agent.is_alive() and self.agent.waiting_question):
            return
        ans = simpledialog.askstring(self.cfg.assistant_name or APP_TITLE, self.agent.waiting_question,
                                     parent=self.root)
        if ans and ans.strip():
            self.agent.answer(ans)

    def _after_new_task(self, task: Task, start: bool):
        """Vừa thêm/sửa một việc: cập nhật danh sách và (nếu muốn) cho hàng đợi chạy."""
        self._refresh_tasks()
        if self.tree.exists(task.id):
            self.tree.selection_set(task.id)
            self.tree.see(task.id)
        if start:
            if not self.queue_running:
                self.queue_running = True
            if task.when() and task.when() > dt.datetime.now():
                self.notifier.notify("info", "Đã nhận việc", f"\"{task.title}\" — mình sẽ làm lúc "
                                     f"{task.display_when()}.", key="assigned")
        self._refresh_status()

    # ================================================================ trang Tự học
    def _page_study(self, page):
        self._header(page, "Tự học", "Chế độ AutoStudy quen thuộc: AI xem bài trong vùng đã chọn, bấm video, "
                     "trả lời câu hỏi, viết bài rồi sang trang mới.")
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body
        body.columnconfigure(0, weight=1)

        reg = card(body, self.theme)
        reg.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(reg, text="1. Vùng bài học", style="CardH2.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(reg, text="Kéo một khung bao phần nội dung bài học. AI chỉ thấy và chỉ click được bên trong khung này.",
                  style="CardMuted.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 10))
        ttk.Button(reg, text="Chọn vùng (kéo chuột)", command=self._pick_region).grid(row=2, column=0, sticky="w")
        ttk.Button(reg, text="Hiện vùng", style="Ghost.TButton", command=self._show_region
                   ).grid(row=2, column=1, sticky="w", padx=6)
        self.lbl_region = ttk.Label(reg, text="", style="Card.TLabel")
        self.lbl_region.grid(row=2, column=2, sticky="w", padx=(6, 0))

        st = card(body, self.theme)
        st.outer.pack(fill="x", pady=(0, 12))
        st.columnconfigure(1, weight=1)
        ttk.Label(st, text="2. Cách làm bài", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self._spin(st, 1, 0, "Số trang tối đa", "max_pages", 1, 999)
        self._spin(st, 2, 0, "Số bước tối đa", "max_steps", 10, 5000, 10)
        self._check(st, 3, "Tự khởi động lại khi bị kẹt (xoá trí nhớ, nhìn lại từ đầu)", "auto_restart")
        self._spin(st, 4, 0, "  ↳ tối đa (lần mỗi trang)", "max_restarts", 1, 20)
        ttk.Label(st, text="Ghi chú thêm cho AI (tuỳ chọn)", style="Card.TLabel").grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(10, 2))
        self.t_extra = HintText(st, self.theme, height=3,
                                hint='Ví dụ: Nút sang bài mới tên là "Bài tiếp theo" ở góc dưới phải')
        self.t_extra.grid(row=6, column=0, columnspan=4, sticky="ew")

        go = card(body, self.theme)
        go.outer.pack(fill="x")
        ttk.Button(go, text="▶  Bắt đầu tự học", style="Accent.TButton", command=self._start_study
                   ).pack(side="left")
        ttk.Label(go, text="⚠ Nhớ tắt Unikey/EVKey (chuyển sang E) trước khi chạy. Dừng bất cứ lúc nào bằng F8.",
                  style="CardMuted.TLabel").pack(side="left", padx=12)

    def _start_study(self):
        if not self._read_from_ui():
            return
        if self.agent and self.agent.is_alive():
            messagebox.showinfo("Đang bận", "Đang có việc chạy. Dừng việc đó trước (F8) hoặc thêm vào hàng đợi.")
            return
        t = Task(title="Tự học — " + dt.datetime.now().strftime("%d/%m %H:%M"), mode="study",
                 instruction="")
        self.tasks.add(t)
        self._refresh_tasks()
        self._start_task(t)

    # ================================================================ trang Kết nối AI
    def _page_api(self, page):
        self._header(page, "Kết nối AI", "Chọn nhà cung cấp và model có thị giác (đọc được ảnh). "
                     "Key được lưu trên máy bạn.")
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body

        api = card(body, self.theme)
        api.outer.pack(fill="x", pady=(0, 12))
        api.columnconfigure(1, weight=1)
        self.v_provider = tk.StringVar()
        cb = ttk.Combobox(api, textvariable=self.v_provider, state="readonly", values=list(PROVIDERS))
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_provider())
        labeled(api, "Nhà cung cấp", 0, cb, "Gemini: key miễn phí tại aistudio.google.com/apikey. "
                "CKEY.VN / OpenRouter / Groq / OpenAI: chọn \"Tương thích OpenAI\".", span=2)

        keyrow = ttk.Frame(api, style="Card.TFrame")
        keyrow.columnconfigure(0, weight=1)
        self.v_key = tk.StringVar()
        self.e_key = ttk.Entry(keyrow, textvariable=self.v_key, show="•")
        self.e_key.grid(row=0, column=0, sticky="ew")
        self.v_show = tk.BooleanVar(value=False)
        ttk.Checkbutton(keyrow, text="Hiện", variable=self.v_show, style="Card.TCheckbutton",
                        command=lambda: self.e_key.config(show="" if self.v_show.get() else "•")
                        ).grid(row=0, column=1, padx=(8, 0))
        labeled(api, "API key", 2, keyrow, span=2)

        modelrow = ttk.Frame(api, style="Card.TFrame")
        modelrow.columnconfigure(0, weight=1)
        self.v_model = tk.StringVar()
        self.cb_model = ttk.Combobox(modelrow, textvariable=self.v_model)
        self.cb_model.grid(row=0, column=0, sticky="ew")
        ttk.Button(modelrow, text="Tải danh sách", command=self._fetch_models).grid(row=0, column=1, padx=(8, 0))
        labeled(api, "Model", 4, modelrow, "Model phải đọc được ảnh (vision). Gemini mặc định "
                "gemini-flash-latest; hay bị giới hạn tốc độ thì thử gemini-flash-lite-latest.", span=2)

        self.lbl_base = ttk.Label(api, text="Base URL", style="Card.TLabel")
        self.lbl_base.grid(row=6, column=0, sticky="nw", padx=(0, 14), pady=(6, 0))
        self.v_base = tk.StringVar()
        self.cb_base = ttk.Combobox(api, textvariable=self.v_base, values=list(OPENAI_PRESETS.values()))
        self.cb_base.grid(row=6, column=1, columnspan=2, sticky="ew", pady=(4, 0))
        self.cb_base.bind("<<ComboboxSelected>>", lambda e: self._apply_model_hints(True))
        self.lbl_base_hint = ttk.Label(api, style="CardMuted.TLabel",
                                       text="CKEY.VN: https://api.xah.io/v1 · OpenRouter: https://openrouter.ai/api/v1")
        self.lbl_base_hint.grid(row=7, column=1, columnspan=2, sticky="w", pady=(2, 4))

        btns = ttk.Frame(api, style="Card.TFrame")
        btns.grid(row=8, column=1, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Button(btns, text="Kiểm tra key", style="Accent.TButton", command=self._test_key).pack(side="left")
        ttk.Button(btns, text="Kiểm tra hạn mức", command=self._check_quota).pack(side="left", padx=6)
        self.lbl_api_result = ttk.Label(api, text="", style="CardMuted.TLabel", wraplength=600, justify="left")
        self.lbl_api_result.grid(row=9, column=1, columnspan=2, sticky="w", pady=(8, 0))

        perf = card(body, self.theme)
        perf.outer.pack(fill="x")
        perf.columnconfigure(1, weight=1)
        ttk.Label(perf, text="Tốc độ & chất lượng", style="CardH2.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        self.v_reason = tk.StringVar()
        labeled(perf, "Mức suy nghĩ của AI",
                1, ttk.Combobox(perf, textvariable=self.v_reason, values=list(REASONING), state="readonly"),
                "\"Thấp\" nhanh hơn nhiều so với để model tự suy nghĩ; \"Tắt\" nhanh nhất nhưng dễ sai câu khó.")
        self.v_imgw = tk.StringVar()
        labeled(perf, "Ảnh gửi AI rộng (px)", 3,
                ttk.Combobox(perf, textvariable=self.v_imgw, values=IMAGE_SIZES, width=8),
                "1024 nhanh hơn, 1600 đọc chữ nhỏ tốt hơn.")
        self._spin(perf, 5, 0, "Giãn cách gọi API (giây)", "min_interval", 0, 60, 0.5,
                   hint="Mặc định 4,5 giây ≈ 13 lần/phút, vừa quota miễn phí của Gemini Flash.")

    # ================================================================ trang Cài đặt
    def _page_settings(self, page):
        self._header(page, "Cài đặt", "Mọi thay đổi được lưu tự động.")
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body

        me = card(body, self.theme)
        me.outer.pack(fill="x", pady=(0, 12))
        me.columnconfigure(1, weight=1)
        ttk.Label(me, text="Người bạn của bạn", style="CardH2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        self._entry(me, 1, "Tên của bạn", "user_name", "Trợ lý sẽ gọi bạn bằng tên này.")
        self._entry(me, 3, "Tên trợ lý", "assistant_name")
        ttk.Label(me, text="Tính cách / cách nói chuyện", style="Card.TLabel").grid(
            row=5, column=0, sticky="nw", padx=(0, 14), pady=(8, 0))
        self.t_persona = HintText(me, self.theme, height=3,
                                  hint="Ví dụ: xưng \"tớ - cậu\", hài hước, hay động viên; nhắc mình uống nước khi làm khuya")
        self.t_persona.grid(row=5, column=1, sticky="ew", pady=(6, 0))

        act = card(body, self.theme)
        act.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(act, text="Khi làm việc", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self._spin(act, 1, 0, "Tốc độ gõ (từ/phút) từ", "wpm_min", 5, 200)
        self._spin(act, 1, 2, "đến", "wpm_max", 5, 200)
        self._spin(act, 2, 0, "Đếm ngược trước khi bắt đầu (giây)", "start_delay", 0, 30)
        self._spin(act, 3, 0, "Số bước tối đa cho Việc chung", "general_max_steps", 5, 2000, 5)
        self._check(act, 4, "Chế độ nhanh (rút ngắn thời gian chờ giữa các thao tác)", "fast_mode")
        self._check(act, 5, "Vẽ lưới toạ độ lên ảnh (giúp model yếu click chuẩn hơn)", "draw_grid")
        self._check(act, 6, "Tự khởi động lại khi bị kẹt", "auto_restart")

        nt = card(body, self.theme)
        nt.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(nt, text="Thông báo nổi", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(nt, text="Hiện ngay trên màn hình, ở chỗ trống không che vùng làm việc — không cần mở lại app.",
                  style="CardMuted.TLabel").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 6))
        self._check(nt, 2, "Bật thông báo nổi", "notify_enabled")
        self._spin(nt, 3, 0, "Tự ẩn sau (giây)", "notify_seconds", 2, 60)
        self._check(nt, 4, "Báo cả tiến độ (sang trang mới, tự khởi động lại)", "notify_progress")
        self._check(nt, 5, "Báo khi trợ lý trả lời tin nhắn lúc bạn ở cửa sổ khác", "notify_chat")
        self._check(nt, 6, "Phát âm báo", "notify_sound")
        ttk.Button(nt, text="Thử thông báo", command=self._test_notify).grid(row=7, column=0, sticky="w", pady=(8, 0))

        data = card(body, self.theme)
        data.outer.pack(fill="x")
        ttk.Label(data, text="Dữ liệu", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(data, text=f"Cấu hình, công việc, trò chuyện và nhật ký lưu ở {config_dir()}",
                  style="CardMuted.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(2, 8))
        ttk.Button(data, text="Mở thư mục dữ liệu", command=self._open_data_dir).pack(anchor="w")

    # ---- tiện ích dựng ô cài đặt (gắn với Config, tự lưu khi đổi)
    def _bind(self, name: str, var: tk.Variable) -> tk.Variable:
        self.vars[name] = var
        var.trace_add("write", lambda *_: self._schedule_save())
        return var

    def _spin(self, parent, row, col, label, name, lo, hi, inc=1.0, hint=""):
        kind = NUMERIC[name][0]
        var = self.vars.get(name) or self._bind(name, tk.DoubleVar() if kind is float else tk.IntVar())
        ttk.Label(parent, text=label, style="Card.TLabel").grid(row=row, column=col, sticky="w",
                                                                padx=(0, 10), pady=(8, 0))
        ttk.Spinbox(parent, textvariable=var, from_=lo, to=hi, increment=inc, width=8
                    ).grid(row=row, column=col + 1, sticky="w", padx=(0, 18), pady=(8, 0))
        if hint:
            ttk.Label(parent, text=hint, style="CardMuted.TLabel").grid(
                row=row + 1, column=col + 1, columnspan=3, sticky="w", pady=(2, 0))

    def _check(self, parent, row, label, name):
        var = self.vars.get(name) or self._bind(name, tk.BooleanVar())
        ttk.Checkbutton(parent, text=label, variable=var, style="Card.TCheckbutton").grid(
            row=row, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def _entry(self, parent, row, label, name, hint=""):
        var = self.vars.get(name) or self._bind(name, tk.StringVar())
        labeled(parent, label, row, ttk.Entry(parent, textvariable=var), hint)

    def _schedule_save(self):
        if self._save_after:
            self.root.after_cancel(self._save_after)
        self._save_after = self.root.after(700, lambda: self._read_from_ui(silent=True))

    # ================================================================ trang Nhật ký
    def _page_log(self, page):
        def right(h):
            ttk.Button(h, text="Xoá màn hình", style="Ghost.TButton", command=self._clear_log).pack(side="right")
            ttk.Button(h, text="Mở thư mục dữ liệu", command=self._open_data_dir).pack(side="right", padx=6)
        self._header(page, "Nhật ký", "Từng bước AI nhìn thấy và làm gì. Lưu thêm vào log.txt.", right)
        box = card(page, self.theme, padding=0)
        box.outer.pack(fill="both", expand=True)
        self.log_box = tk.Text(box, wrap="word", state="disabled", font=self.theme.fonts["mono"],
                               **{**self.theme.text_opts("log"), "highlightthickness": 0})
        sb = ttk.Scrollbar(box, orient="vertical", command=self.log_box.yview)
        self.log_box.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log_box.pack(side="left", fill="both", expand=True)
        c = self.theme.c
        self.log_box.tag_configure("err", foreground=c["danger"])
        self.log_box.tag_configure("ok", foreground=c["success"])
        self.log_box.tag_configure("head", foreground=c["accent"])
        self.log_box.configure(state="normal")
        for line in self.log_lines:
            self._log_insert(line)
        self.log_box.configure(state="disabled")
        self.log_box.see("end")

    def _log_insert(self, line: str):
        tag = ()
        if "✗" in line or "■ Dừng: lỗi" in line or "⚠" in line:
            tag = ("err",)
        elif "✓" in line or "➜" in line:
            tag = ("ok",)
        elif "▶" in line or "❓" in line:
            tag = ("head",)
        self.log_box.insert("end", line + "\n", tag)

    def _clear_log(self):
        self.log_lines.clear()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _open_data_dir(self):
        try:
            os.startfile(config_dir())  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            messagebox.showinfo("Thư mục dữ liệu", config_dir())

    # ================================================================ cấu hình ↔ giao diện
    def _load_into_ui(self):
        c = self.cfg
        self.v_provider.set(PROVIDER_LABEL.get(c.provider, list(PROVIDERS)[0]))
        self.v_key.set(c.api_key)
        self.v_model.set(c.model)
        self.v_base.set(c.base_url)
        self.v_reason.set(REASONING_LABEL.get(c.reasoning, list(REASONING)[0]))
        self.v_imgw.set(str(c.image_max_width))
        for name, var in self.vars.items():
            var.set(getattr(c, name))
        self.t_extra.set_value(c.extra_instructions)
        self.t_persona.set_value(c.persona)
        for v in (self.v_provider, self.v_key, self.v_model, self.v_base, self.v_reason, self.v_imgw):
            v.trace_add("write", lambda *_: self._schedule_save())
        for t in (self.t_extra, self.t_persona):
            t.bind("<FocusOut>", lambda e: self._schedule_save(), add="+")
        self._on_provider(initial=True)
        self._update_region_label()

    def _read_from_ui(self, silent: bool = False) -> bool:
        c = self.cfg
        try:
            c.provider = PROVIDERS.get(self.v_provider.get(), c.provider)
            c.api_key = self.v_key.get().strip()
            c.model = self.v_model.get().strip()
            c.base_url = self.v_base.get().strip()
            c.reasoning = REASONING.get(self.v_reason.get(), "low")
            c.image_max_width = max(640, min(2560, int(self.v_imgw.get())))
            for name, (kind, lo, hi) in NUMERIC.items():
                if name in self.vars:
                    setattr(c, name, max(lo, min(hi, kind(self.vars[name].get()))))
            for name in BOOLS:
                if name in self.vars:
                    setattr(c, name, bool(self.vars[name].get()))
            for name in STRINGS:
                if name in self.vars:
                    setattr(c, name, str(self.vars[name].get()).strip())
            c.assistant_name = c.assistant_name or APP_TITLE
            c.extra_instructions = self.t_extra.value()
            c.persona = self.t_persona.value()
        except (tk.TclError, ValueError, KeyError):
            if not silent:
                messagebox.showerror("Cài đặt", "Có ô cài đặt nhập sai định dạng số.")
            return False
        c.save()
        return True

    def _on_provider(self, initial=False):
        is_gemini = PROVIDERS.get(self.v_provider.get()) == "gemini"
        if is_gemini:
            for w in (self.lbl_base, self.cb_base, self.lbl_base_hint):
                w.grid_remove()
            self.cb_model.config(values=GEMINI_MODELS)
            if not initial or not self.v_model.get():
                self.v_model.set(GEMINI_MODELS[0])
        else:
            for w in (self.lbl_base, self.cb_base, self.lbl_base_hint):
                w.grid()
            if not initial:
                self.v_model.set("")
            self._apply_model_hints(not initial)

    def _apply_model_hints(self, set_default: bool):
        hints = OPENAI_MODEL_HINTS.get(self.v_base.get().strip().rstrip("/"), [])
        self.cb_model.config(values=hints)
        if hints and (set_default or not self.v_model.get()):
            self.v_model.set(hints[0])

    # ================================================================ log / luồng
    def log(self, msg: str):
        """An toàn khi gọi từ thread khác."""
        self.q.put(time.strftime("%H:%M:%S ") + msg)

    def ui(self, fn):
        self.q.put(fn)

    def _drain(self):
        lines = []
        try:
            while True:
                item = self.q.get_nowait()
                if callable(item):
                    try:
                        item()
                    except Exception as e:  # noqa: BLE001
                        lines.append(time.strftime("%H:%M:%S ") + f"⚠ Lỗi giao diện: {e}")
                    continue
                lines.append(item)
        except queue.Empty:
            pass
        if lines:
            self.log_lines.extend(lines)
            if self.log_box is not None and self.log_box.winfo_exists():
                self.log_box.configure(state="normal")
                for line in lines:
                    self._log_insert(line)
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
            try:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
        self.root.after(100, self._drain)

    def _start_hotkey(self):
        try:
            from pynput import keyboard
            self.hotkey = keyboard.GlobalHotKeys({"<f8>": lambda: self.ui(self._stop_all)})
            self.hotkey.daemon = True
            self.hotkey.start()
        except Exception as e:  # noqa: BLE001
            self.hotkey = None
            self.log(f"Không bật được phím tắt F8: {e}")

    # ================================================================ kết nối AI
    def _client(self):
        if not self._read_from_ui():
            return None
        if not self.cfg.api_key:
            messagebox.showwarning("API", "Bạn chưa nhập API key.")
            return None
        return llm.make_client(self.cfg)

    def _api_result(self, text: str):
        self.ui(lambda: self.lbl_api_result.configure(text=text))
        self.log(text)

    def _fetch_models(self):
        client = self._client()
        if not client:
            return

        def work():
            try:
                models = client.list_models()
                self.ui(lambda: self.cb_model.config(values=models))
                self._api_result(f"Đã tải {len(models)} model. Bấm vào ô Model để chọn.")
            except Exception as e:  # noqa: BLE001
                self._api_result(f"✗ Không tải được danh sách model: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _test_key(self):
        client = self._client()
        if not client:
            return
        self.lbl_api_result.configure(text="Đang kiểm tra key…")
        model = self.cfg.model

        def work():
            # Gửi 1 ảnh màu đỏ để kiểm tra cả key lẫn khả năng đọc ảnh của model
            import io
            from PIL import Image
            buf = io.BytesIO()
            Image.new("RGB", (160, 100), (220, 30, 30)).save(buf, "JPEG")
            try:
                out = llm.complete_with_retry(
                    client, 'Reply ONLY with JSON: {"color": "<english color name>"}',
                    "What is the main color of the attached image?", buf.getvalue(),
                    threading.Event(), self.log, max_retries=3)
                color = str(llm.extract_json(out).get("color", "")).lower()
                if "red" in color:
                    self._api_result(f"✓ Key hoạt động, model {model} đọc được ảnh — sẵn sàng.")
                else:
                    self._api_result(f"⚠ Key hoạt động nhưng model trả lời màu '{color}' (đáp án đúng là đỏ) — "
                                     "có thể model này không đọc được ảnh, nên chọn model khác.")
            except Exception as e:  # noqa: BLE001
                self._api_result(f"✗ {e}")
        threading.Thread(target=work, daemon=True).start()

    def _check_quota(self):
        if not self._read_from_ui():
            return
        if not self.cfg.api_key:
            messagebox.showwarning("API", "Bạn chưa nhập API key.")
            return
        self.lbl_api_result.configure(text="Đang kiểm tra hạn mức…")
        cfg = copy.deepcopy(self.cfg)

        def work():
            try:
                self._api_result(llm.check_quota(cfg))
            except Exception as e:  # noqa: BLE001
                self._api_result(f"✗ {e}")
        threading.Thread(target=work, daemon=True).start()

    # ================================================================ vùng làm việc
    def _region_text(self, r) -> str:
        if not r:
            return "chưa chọn"
        cx, cy = r[0] + r[2] // 2, r[1] + r[3] // 2
        title = winutil.window_title_at(cx, cy)
        txt = f"{r[2]}×{r[3]} tại ({r[0]}, {r[1]})"
        if title:
            txt += f" — {title[:40]}"
        return txt

    def _update_region_label(self):
        r = self.cfg.region
        c = self.theme.c
        for lbl in (getattr(self, "lbl_region", None), getattr(self, "lbl_region_tasks", None)):
            if lbl is not None and lbl.winfo_exists():
                lbl.configure(text=self._region_text(r) if r else "Chưa chọn vùng",
                              foreground=c["success"] if r else c["danger"])

    def _pick_region(self, callback=None):
        """Chọn vùng mặc định (callback=None) hoặc trả vùng cho ai gọi (vd. hộp thoại giao việc)."""
        self.root.withdraw()

        def done(r):
            self.root.deiconify()
            if r and callback is None:
                self.cfg.region = list(r)
                self.cfg.save()
                self._update_region_label()
                self.log(f"Đã chọn vùng {r}")
            if r:
                regionmod.flash_region(self.root, r)
            if callback:
                callback(list(r) if r else None)
        self.root.after(250, lambda: regionmod.select_region(self.root, done))

    def _show_region(self):
        if self.cfg.region:
            regionmod.flash_region(self.root, self.cfg.region)

    def _resolve_region(self, task: Task):
        if task.region_mode == "fullscreen":
            return list(winutil.primary_screen())
        if task.region_mode == "custom" and task.region:
            return list(task.region)
        return list(self.cfg.region) if self.cfg.region else None

    def _avoid_rects(self):
        """Những chỗ thông báo không được che: vùng AI đang làm (cứng) và cửa sổ app (mềm)."""
        hard, soft = [], []
        r = None
        if self.agent and self.agent.is_alive():
            r = self.agent.region
        elif self.countdown:
            r = self.countdown.get("region")
        if r:
            hard.append(tuple(int(v) for v in r))
        elif self.cfg.region:
            soft.append(tuple(self.cfg.region))
        try:
            if self.root.state() == "normal":
                soft.append((self.root.winfo_rootx(), self.root.winfo_rooty(),
                             self.root.winfo_width(), self.root.winfo_height()))
        except tk.TclError:
            pass
        return hard, soft

    def _overlaps(self, r) -> bool:
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        return not (x + w <= r[0] or r[0] + r[2] <= x or y + h <= r[1] or r[1] + r[3] <= y)

    # ================================================================ chạy việc
    def _start_task(self, task: Task):
        if (self.agent and self.agent.is_alive()) or self.countdown:
            return False
        problem = None
        if not self._read_from_ui(silent=True):
            problem = ("Có ô cài đặt nhập sai", "Kiểm tra lại các ô số trong Cài đặt.", "settings")
        if problem:
            pass
        elif not self.cfg.api_key:
            problem = ("Chưa có API key", "Vào mục Kết nối AI để nhập key.", "api")
        elif not self.cfg.model:
            problem = ("Chưa chọn model", "Vào mục Kết nối AI để chọn model.", "api")
        region = self._resolve_region(task)
        if not problem and not region:
            problem = ("Chưa chọn vùng làm việc", "Chọn vùng mặc định ở mục Công việc hoặc Tự học.", "tasks")
        if problem:
            self.queue_running = False
            self.notifier.notify("warning", f"Chưa làm được: {task.title}", f"{problem[0]}. {problem[1]}",
                                 actions=[("Mở cài đặt", lambda p=problem[2]: (self._bring_to_front(),
                                                                               self.show_page(p)))],
                                 force=True)
            self._refresh_status()
            return False

        delay = int(self.cfg.start_delay)
        self.countdown = {"task": task, "region": region, "left": delay}
        if delay <= 0:
            self._launch()
            return True
        self.notifier.notify("info", f"Sắp bắt đầu: {task.title}",
                             f"Bắt đầu sau {delay} giây. Đừng dùng chuột/bàn phím trong vùng làm việc; "
                             "bấm F8 để dừng bất cứ lúc nào.",
                             actions=[("Bắt đầu luôn", self._launch), ("Huỷ", self._cancel_countdown)],
                             timeout=None, key="countdown", force=True)
        self.countdown["after"] = self.root.after(delay * 1000, self._launch)
        self._refresh_status()
        return True

    def _cancel_countdown(self):
        cd = self.countdown
        if not cd:
            return
        if cd.get("after"):
            self.root.after_cancel(cd["after"])
        self.countdown = None
        self.queue_running = False
        self.notifier.dismiss("countdown")
        self.log(f"Đã huỷ: {cd['task'].title} (hàng đợi tạm dừng)")
        self._refresh_status()

    def _launch(self):
        cd = self.countdown
        if not cd or (self.agent and self.agent.is_alive()):
            return
        if cd.get("after"):
            try:
                self.root.after_cancel(cd["after"])
            except tk.TclError:
                pass
        self.countdown = None
        self.notifier.dismiss("countdown")
        task, region = cd["task"], cd["region"]
        task.status, task.result, task.question = "running", "", ""
        task.started = dt.datetime.now().strftime(TIME_FMT)
        task.runs += 1
        self.tasks.save()
        self.current = task
        if task.region_mode == "fullscreen" or self._overlaps(region):
            self.root.iconify()  # tránh để chính app lọt vào ảnh chụp
        self.agent = Agent(copy.deepcopy(self.cfg), self.log, on_finish=None, task=copy.deepcopy(task),
                           region=region, input_busy=self.input_busy,
                           on_event=lambda kind, ag, msg, **kw: self.ui(
                               lambda: self._on_agent_event(kind, ag, msg, **kw)))
        self.agent.start()
        self._refresh_tasks()
        self._refresh_status()

    def _on_agent_event(self, kind: str, ag: Agent, msg: str, **kw):
        task = self.tasks.get(ag.task.id) if ag.task else None
        name = self.cfg.assistant_name or APP_TITLE
        if kind == "question" and task:
            task.status, task.question = "waiting", msg
            self.tasks.save()
            self.notifier.notify("question", f"{name} hỏi bạn · {task.title}", msg, ask=ag.answer,
                                 key=f"q-{task.id}", force=True)
        elif kind == "answered" and task:
            task.status, task.question = "running", ""
            self.tasks.save()
            self.notifier.dismiss(f"q-{task.id}")
        elif kind in ("progress", "restart") and self.cfg.notify_progress:
            title = "Tiến độ" if kind == "progress" else "Tự khởi động lại"
            self.notifier.notify("info" if kind == "progress" else "warning", f"{title} · {ag.title}", msg,
                                 key="progress", sound=False)
        elif kind == "finished":
            self._on_finished(ag, kw.get("status", "stopped"), msg)
            return
        self._refresh_tasks()
        self._refresh_status()

    def _on_finished(self, ag: Agent, status: str, reason: str):
        task = self.tasks.get(ag.task.id) if ag.task else None
        follow = None
        if task:
            follow = self.tasks.finish(task, status, reason)
            self.notifier.dismiss(f"q-{task.id}")
        self.current = None
        self.agent = None
        title = task.title if task else ag.title
        name = self.cfg.assistant_name or APP_TITLE
        kind, head = {
            "done": ("success", f"Xong việc: {title}"),
            "blocked": ("warning", f"Bị kẹt: {title}"),
            "failed": ("error", f"Có lỗi: {title}"),
        }.get(status, ("info", f"Đã dừng: {title}"))
        msg = reason
        if follow:
            msg += f"\n↻ Lần tới: {follow.display_when()}"
        actions = [("Xem chi tiết", lambda tid=(task.id if task else None): self._open_task(tid))]
        self.notifier.notify(kind, head, msg[:400], actions=actions, key="finished",
                             timeout=None if status in ("blocked", "failed") else -1)
        if status in ("blocked", "failed") and task:
            self.chat.add("assistant", f"Mình gặp trục trặc với việc \"{title}\": {reason[:300]}")
            self._render_chat()
        elif status == "done" and task and task.mode == "general":
            self.chat.add("assistant", f"Xong việc \"{title}\" rồi nhé! {reason[:500]}")
            self._render_chat()
        if status in ("failed",) and "hạn mức" in reason:
            self.queue_running = False
        if not (self.queue_running and self.tasks.next_due()):
            self.root.deiconify()
            if status != "done" or not self.queue_running:
                self.root.lift()
        self.log(f"{name}: {head}")
        self._refresh_tasks()
        self._refresh_status()

    def _open_task(self, task_id):
        self._bring_to_front()
        self.show_page("tasks")
        if task_id and self.tree.exists(task_id):
            self.tree.selection_set(task_id)
            self.tree.see(task_id)

    def _stop_all(self):
        """F8 / nút Dừng: dừng việc đang làm và tạm dừng hàng đợi."""
        if self.countdown:
            self._cancel_countdown()
        if self.agent and self.agent.is_alive():
            self.agent.stop()
            self.log("Đang dừng...")
        if self.queue_running:
            self.queue_running = False
            self.log("Hàng đợi đã tạm dừng.")
        self._refresh_status()

    def _toggle_queue(self):
        self.queue_running = not self.queue_running
        self.log("▶ Hàng đợi chạy." if self.queue_running else "Hàng đợi tạm dừng.")
        self._refresh_status()

    def _tick(self):
        """Mỗi giây: khởi động việc kế tiếp tới giờ, cập nhật thanh trạng thái."""
        try:
            idle = not (self.agent and self.agent.is_alive()) and not self.countdown
            if idle and self.queue_running:
                nxt = self.tasks.next_due()
                if nxt:
                    self._start_task(nxt)
            self._refresh_status()
        finally:
            self.root.after(1000, self._tick)

    def _refresh_status(self):
        if not hasattr(self, "lbl_status") or not self.lbl_status.winfo_exists():
            return
        c = self.theme.c
        ag = self.agent
        pend = self.tasks.pending_count()
        busy = bool(ag and ag.is_alive())
        if busy and ag.waiting_question:
            text, dot = f"Đang chờ bạn trả lời · {ag.title}", c["warning"]
        elif busy:
            step = getattr(ag, "step", 0)
            extra = f" · trang {ag.page}" if ag.mode == "study" and hasattr(ag, "page") else ""
            text, dot = f"Đang làm: {ag.title}{extra} · bước {step}", c["accent"]
        elif self.countdown:
            text, dot = f"Sắp bắt đầu: {self.countdown['task'].title}", c["accent"]
        else:
            nxt = self.tasks.next_scheduled()
            text = "Rảnh rỗi"
            if pend:
                text += f" · {pend} việc trong hàng đợi"
            if nxt:
                text += f" · tiếp theo {nxt.display_when()}: {nxt.title[:40]}"
            dot = c["success"] if self.queue_running else c["faint"]
        self.lbl_status.configure(text=text)
        self.status_dot.configure(fg=dot)
        self.btn_queue.configure(text="⏸  Tạm dừng hàng đợi" if self.queue_running else "▶  Chạy hàng đợi")
        self.btn_stop.configure(state="normal" if (busy or self.countdown) else "disabled")

    # ================================================================ khác
    def _bring_to_front(self):
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def _test_notify(self):
        self._read_from_ui(silent=True)
        name = self.cfg.assistant_name or APP_TITLE
        self.notifier.notify("success", "Thông báo hoạt động rồi!",
                             f"{name} sẽ báo ở chỗ trống trên màn hình như thế này.", force=True)
        self.notifier.notify("question", f"{name} hỏi bạn", "Đây là câu hỏi thử — gõ gì đó rồi bấm Gửi.",
                             ask=lambda a: self.log(f"Thử thông báo — bạn trả lời: {a}"), force=True)

    def _startup_checks(self):
        due = [t for t in self.tasks.items if t.is_due()]
        future = self.tasks.next_scheduled()
        if due:
            self.queue_running = False
            self.notifier.notify("info", f"Có {len(due)} việc đang chờ",
                                 "Từ lần trước còn việc chưa làm. Bấm Bắt đầu khi bạn sẵn sàng.",
                                 actions=[("Bắt đầu", lambda: (setattr(self, "queue_running", True),
                                                               self._refresh_status())),
                                          ("Xem", lambda: self._open_task(due[0].id))], timeout=None)
        elif future:
            self.queue_running = True  # để việc hẹn giờ tự chạy đúng giờ
        if not self.cfg.api_key:
            self.show_page("api")
        self._refresh_status()

    def _on_close(self):
        if self.agent and self.agent.is_alive():
            if not messagebox.askyesno("Thoát", "Đang có việc chạy. Dừng và thoát?"):
                return
            self.agent.stop()
        self._read_from_ui(silent=True)
        self.tasks.save()
        self.notifier.clear()
        self.root.destroy()


# ==================================================================== hộp thoại giao việc
class TaskDialog:
    def __init__(self, app: App, task: Task | None, on_save=None, is_new: bool | None = None):
        self.app, self.on_save = app, on_save
        self.is_new = task is None if is_new is None else is_new
        self.task = task or Task(title="")
        self.custom_region = list(self.task.region) if self.task.region else None
        th = app.theme
        c = th.c
        self.win = win = tk.Toplevel(app.root)
        win.title("Giao việc mới" if self.is_new else "Sửa việc")
        win.configure(bg=c["bg"])
        win.transient(app.root)
        win.minsize(620, 560)
        win.geometry("680x640")

        outer = ttk.Frame(win, padding=20)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Giao việc mới" if self.is_new else "Sửa việc", style="H1.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Mô tả như nhờ một đồng nghiệp: làm gì, ở đâu, xong thì thế nào là đạt.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 12))

        body = card(outer, th)
        body.outer.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)

        self.v_title = tk.StringVar(value=self.task.title)
        labeled(body, "Tên việc", 0, ttk.Entry(body, textvariable=self.v_title))

        ttk.Label(body, text="Yêu cầu chi tiết", style="Card.TLabel").grid(row=2, column=0, sticky="nw",
                                                                          padx=(0, 14), pady=(10, 0))
        self.t_instr = HintText(body, th, height=6,
                                hint="Ví dụ: Mở file Excel đang mở trong vùng, điền cột 'Thành tiền' = Số lượng × "
                                     "Đơn giá cho tất cả các dòng, rồi Ctrl+S. Hỏi mình nếu có dòng trống.")
        self.t_instr.grid(row=2, column=1, columnspan=2, sticky="nsew", pady=(8, 0))
        body.rowconfigure(2, weight=1)
        self.t_instr.set_value(self.task.instruction)

        ttk.Label(body, text="Chế độ", style="Card.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 14), pady=(12, 0))
        modes = ttk.Frame(body, style="Card.TFrame")
        modes.grid(row=3, column=1, columnspan=2, sticky="w", pady=(12, 0))
        self.v_mode = tk.StringVar(value=self.task.mode)
        ttk.Radiobutton(modes, text="Việc chung — văn phòng, tin nhắn, nhập liệu, soạn thảo…", value="general",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Tự học — bài học, bài kiểm tra trực tuyến", value="study",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")

        ttk.Label(body, text="Vùng làm việc", style="Card.TLabel").grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(10, 0))
        regf = ttk.Frame(body, style="Card.TFrame")
        regf.grid(row=4, column=1, columnspan=2, sticky="w", pady=(10, 0))
        self.v_region = tk.StringVar(value=self.task.region_mode)
        ttk.Radiobutton(regf, text=f"Mặc định ({app._region_text(app.cfg.region)})", value="default",
                        variable=self.v_region, style="Card.TRadiobutton").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(regf, text="Vùng riêng cho việc này", value="custom", variable=self.v_region,
                        style="Card.TRadiobutton").grid(row=1, column=0, sticky="w")
        ttk.Button(regf, text="Chọn…", style="Ghost.TButton", command=self._pick).grid(row=1, column=1, sticky="w", padx=6)
        self.lbl_custom = ttk.Label(regf, text=app._region_text(self.custom_region) if self.custom_region else "",
                                    style="CardMuted.TLabel")
        self.lbl_custom.grid(row=1, column=2, sticky="w")
        ttk.Radiobutton(regf, text="Toàn màn hình chính (AI thấy cả màn hình — chỉ dùng khi cần)",
                        value="fullscreen", variable=self.v_region, style="Card.TRadiobutton"
                        ).grid(row=2, column=0, columnspan=3, sticky="w")

        ttk.Label(body, text="Hẹn giờ", style="Card.TLabel").grid(row=5, column=0, sticky="w", padx=(0, 14), pady=(12, 0))
        sch = ttk.Frame(body, style="Card.TFrame")
        sch.grid(row=5, column=1, columnspan=2, sticky="w", pady=(12, 0))
        w = self.task.when()
        self.v_sched = tk.StringVar(value=w.strftime("%d/%m %H:%M") if w else "")
        ttk.Entry(sch, textvariable=self.v_sched, width=16).pack(side="left")
        self.v_repeat = tk.StringVar(value=REPEATS.get(self.task.repeat, REPEATS["none"]))
        ttk.Combobox(sch, textvariable=self.v_repeat, values=list(REPEATS.values()), state="readonly",
                     width=14).pack(side="left", padx=(8, 0))
        ttk.Label(body, text="Để trống = làm ngay khi tới lượt. Ví dụ: 14:30, 9h, 28/10 08:00",
                  style="CardMuted.TLabel").grid(row=6, column=1, columnspan=2, sticky="w", pady=(2, 0))

        self.v_steps = tk.IntVar(value=self.task.max_steps)
        ttk.Label(body, text="Số bước tối đa", style="Card.TLabel").grid(row=7, column=0, sticky="w",
                                                                        padx=(0, 14), pady=(12, 0))
        stepf = ttk.Frame(body, style="Card.TFrame")
        stepf.grid(row=7, column=1, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Spinbox(stepf, textvariable=self.v_steps, from_=0, to=5000, increment=10, width=8).pack(side="left")
        ttk.Label(stepf, text="0 = theo cài đặt chung", style="CardMuted.TLabel").pack(side="left", padx=8)

        btns = ttk.Frame(outer)
        btns.pack(fill="x", pady=(14, 0))
        if self.is_new:
            ttk.Button(btns, text="Giao việc  ➤", style="Accent.TButton", command=lambda: self._save(start=True)
                       ).pack(side="right")
            ttk.Button(btns, text="Chỉ thêm vào danh sách", command=lambda: self._save(start=False)
                       ).pack(side="right", padx=8)
        else:
            ttk.Button(btns, text="Lưu", style="Accent.TButton", command=lambda: self._save(start=False)
                       ).pack(side="right", padx=(0, 8))
        ttk.Button(btns, text="Huỷ", style="Ghost.TButton", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        win.after(50, lambda: (win.grab_set(), win.focus_force()))

    def _pick(self):
        self.win.withdraw()

        def got(r):
            self.win.deiconify()
            if r:
                self.custom_region = r
                self.v_region.set("custom")
                self.lbl_custom.configure(text=self.app._region_text(r))
        self.app._pick_region(callback=got)

    def _save(self, start: bool):
        title = self.v_title.get().strip()
        instr = self.t_instr.value()
        if not title and instr:
            title = instr.splitlines()[0][:60]
        if not title:
            messagebox.showwarning("Giao việc", "Hãy đặt tên hoặc mô tả việc cần làm.", parent=self.win)
            return
        try:
            when = parse_schedule(self.v_sched.get())
        except ValueError as e:
            messagebox.showwarning("Hẹn giờ", str(e), parent=self.win)
            return
        if self.v_region.get() == "custom" and not self.custom_region:
            messagebox.showwarning("Vùng làm việc", "Bấm \"Chọn…\" để chọn vùng riêng.", parent=self.win)
            return
        try:
            steps = max(0, int(self.v_steps.get()))
        except (tk.TclError, ValueError):
            steps = 0
        t = self.task
        t.title, t.instruction, t.mode = title, instr, self.v_mode.get()
        t.region_mode = self.v_region.get()
        t.region = self.custom_region if t.region_mode == "custom" else None
        t.schedule = when.strftime(TIME_FMT) if when else ""
        t.repeat = next((k for k, v in REPEATS.items() if v == self.v_repeat.get()), "none")
        t.max_steps = steps
        if t.status in FINAL and not self.is_new:
            pass  # sửa việc đã xong không tự chạy lại; dùng nút "Làm lại"
        if self.is_new:
            self.app.tasks.add(t)
        else:
            self.app.tasks.save()
        self.win.destroy()
        self.app._after_new_task(t, start=start)
        if self.on_save:
            self.on_save(t)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
