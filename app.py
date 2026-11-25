"""Fishyu — trợ lý kiêm đồng nghiệp AI: trò chuyện, nhận việc, tự làm trên màn hình, tự học."""
from __future__ import annotations

import copy
import datetime as dt
import os
import queue
import sys
import threading
import time

if len(sys.argv) > 2 and sys.argv[1] == "--run-script":
    # FishyuHoshi.exe --run-script <file.py> <output.txt>: chạy đoạn code trợ lý viết (đã được bạn duyệt), không mở giao diện
    import script_runner
    sys.exit(script_runner.main(sys.argv[2:]))

import tkinter as tk  # noqa: E402
from collections import deque  # noqa: E402
from tkinter import filedialog, messagebox, simpledialog, ttk  # noqa: E402

import winutil  # noqa: E402

winutil.enable_dpi_awareness()  # phải gọi trước khi tạo cửa sổ Tk

import capture  # noqa: E402
import chat as chatmod  # noqa: E402
import llm  # noqa: E402
import region as regionmod  # noqa: E402
import skins  # noqa: E402
import updates  # noqa: E402
from agent import Agent  # noqa: E402
from approve import ApprovalDialog  # noqa: E402
from companion_page import CompanionMixin  # noqa: E402
from browser_ui import BrowserMixin  # noqa: E402
from calibrate_ui import CalibrateMixin  # noqa: E402
from games_ui import GamesMixin  # noqa: E402
from journal_ui import JournalMixin  # noqa: E402
from voice_ui import VoiceMixin  # noqa: E402
from look import LookMixin  # noqa: E402
from memory import MemoryStore  # noqa: E402
from panel import LivePanel  # noqa: E402
from pet import DesktopPet  # noqa: E402
from sprite import Gallery, Sprite  # noqa: E402
from config import (APP_TITLE, APP_VERSION, ASSISTANT_DEFAULT, GEMINI_MODELS, OPENAI_MODEL_HINTS,  # noqa: E402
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
    ("companion", "♥", "Đồng hành"),
    ("tasks", "☰", "Công việc"),
    ("study", "✎", "Tự học"),
    ("look", "✿", "Giao diện"),
    ("api", "⚡", "Kết nối AI"),
    ("settings", "⚙", "Cài đặt"),
    ("log", "≣", "Nhật ký"),
]

# ô cài đặt ↔ trường trong Config: (kiểu, giá trị nhỏ nhất, lớn nhất)
NUMERIC = {
    "wpm_min": (int, 5, 200), "wpm_max": (int, 5, 200), "min_interval": (float, 0, 120),
    "max_steps": (int, 10, 5000), "max_pages": (int, 1, 999), "max_restarts": (int, 1, 20),
    "start_delay": (int, 0, 30), "general_max_steps": (int, 5, 2000), "notify_seconds": (int, 2, 60),
    "pet_size": (int, 60, 400), "break_every": (int, 15, 240), "focus_minutes": (int, 5, 120),
    "short_break_minutes": (int, 1, 30), "long_break_minutes": (int, 5, 60), "voice_rate": (int, -50, 50),
    "listen_max_seconds": (int, 10, 600), "browser_idle_minutes": (int, 5, 240),
}
BOOLS = ["fast_mode", "draw_grid", "auto_restart", "notify_enabled", "notify_progress",
         "notify_sound", "notify_chat", "memory_enabled", "allow_apps", "fit_windows",
         "share_window_list", "show_panel", "check_updates", "pet_enabled", "pet_follow", "pet_climb",
         "pet_watch_keys", "companion_enabled", "activity_enabled", "activity_share_titles", "remind_break",
         "remind_water", "remind_sleep", "focus_auto_break", "use_uia", "voice_enabled", "voice_nudges",
         "voice_autosend", "memory_compact", "listen_enabled", "mark_clicks", "mark_elements", "verify_drops",
         "browser_mute"]
STRINGS = ["user_name", "assistant_name", "assistant_pronouns", "stt_model"]
# ô văn bản nhiều dòng ↔ trường Config
TEXTS = ["extra_instructions", "persona", "assistant_likes", "assistant_strengths", "assistant_bio",
         "user_about"]


class App(LookMixin, CompanionMixin, VoiceMixin, JournalMixin, GamesMixin, CalibrateMixin, BrowserMixin):
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = Config.load()
        self.skin = skins.get(self.cfg.skin)
        self.theme = Theme(root, self.cfg.theme, self.skin.theme)
        self.gallery = Gallery(root, self.skin)
        self.memory = MemoryStore()
        self.texts: dict[str, HintText] = {}
        self.sprites: list[Sprite] = []
        self.last_activity = time.time()
        self.q: queue.Queue = queue.Queue()
        self.log_path = os.path.join(config_dir(), "log.txt")
        self.log_lines: deque[str] = deque(maxlen=3000)
        self.tasks = TaskStore()
        self.chat = chatmod.ChatStore()
        self.input_busy = threading.Event()
        self.agent: Agent | None = None
        self.approval: ApprovalDialog | None = None
        self.current: Task | None = None
        self.countdown: dict | None = None
        self.queue_running = False
        self.chat_busy = False
        self.page = "chat"
        self.vars: dict[str, tk.Variable] = {}
        self._save_after = None
        self.log_box = None

        self.notifier = Notifier(root, self.theme, lambda: self.cfg, self._avoid_rects,
                                 self.input_busy, self._bring_to_front,
                                 get_avatar=lambda: self.gallery.avatar(34))
        self.panel = LivePanel(self)
        self.pet = DesktopPet(self)
        self.notifier.capture_active = lambda: bool(self.agent and self.agent.is_alive())
        self._init_games()
        self._init_companion()
        self._init_voice()
        self._init_journal()
        self._init_browser()

        root.title(f"{APP_TITLE} — trợ lý & đồng nghiệp AI")
        root.geometry("1100x740")
        root.minsize(940, 640)
        self._build()
        self._apply_icon()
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
        av = tk.Label(brand, image=self.gallery.avatar(40), bg=c["sidebar"], bd=0)
        av.pack(side="left", padx=(0, 10))
        names = ttk.Frame(brand, style="Sidebar.TFrame")
        names.pack(side="left")
        ttk.Label(names, text=self.cfg.assistant_name or ASSISTANT_DEFAULT, style="Brand.TLabel").pack(anchor="w")
        ttk.Label(names, text=f"{APP_TITLE} · {APP_VERSION}",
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
        ttk.Label(bottom, text="CHẾ ĐỘ", style="SidebarMuted.TLabel").pack(anchor="w", padx=6, pady=(0, 2))
        self.mode_btns = {}
        for mode, label in (("chill", "☕   Chill"), ("work", "▣   Làm việc")):
            b = ttk.Button(bottom, text=label, style="Nav.TButton", command=lambda m=mode: self._set_mode(m))
            b.pack(fill="x", pady=1)
            self.mode_btns[mode] = b
        ttk.Separator(bottom).pack(fill="x", pady=(8, 10))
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
        builders = {"chat": self._page_chat, "companion": self._page_companion, "tasks": self._page_tasks,
                    "study": self._page_study,
                    "look": self._page_look, "api": self._page_api, "settings": self._page_settings,
                    "log": self._page_log}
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
        self._set_base_mood()
        self._show_mode()

    # ================================================================ chế độ Chill / Làm việc
    def _busy(self) -> bool:
        return bool((self.agent and self.agent.is_alive()) or self.countdown)

    def _screen_busy(self) -> bool:
        """Đang (sắp) dùng chuột / bàn phím trên màn hình — chế độ Làm với file thì không."""
        if self.countdown:
            return True
        return bool(self.agent and self.agent.is_alive() and self.agent.mode not in ("tools", "browser"))

    def _show_mode(self):
        for m, b in getattr(self, "mode_btns", {}).items():
            if b.winfo_exists():
                b.configure(style="NavActive.TButton" if m == self.cfg.pet_mode else "Nav.TButton")

    def _set_mode(self, mode: str):
        """Chill: nhân vật nổi trên màn hình chơi cùng bạn. Làm việc: ẩn nhân vật, ưu tiên công việc."""
        self.cfg.pet_mode = mode
        if mode == "chill" and not self.cfg.pet_enabled:
            self.cfg.pet_enabled = True
            if "pet_enabled" in self.vars:
                self.vars["pet_enabled"].set(True)
        self.cfg.save()
        self._show_mode()
        self._sync_pet()

    def _set_pet_size(self, px: int):
        self.cfg.pet_size = px
        if "pet_size" in self.vars:
            self.vars["pet_size"].set(px)
        self.cfg.save()
        self.pet.reload()

    def _sync_pet(self):
        """Hiện nhân vật nổi khi ở chế độ Chill và Fishyu không bận làm việc."""
        want = self.cfg.pet_enabled and self.cfg.pet_mode == "chill" and not self._screen_busy()
        if want and not self.pet.visible:
            self.pet.show()
        elif not want and self.pet.visible:
            self.pet.hide()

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
        if hasattr(self, "last_activity"):
            self._touch()
        self.pages[key].tkraise()
        for k, b in self.nav.items():
            b.configure(style="NavActive.TButton" if k == key else "Nav.TButton")
        if key == "chat":
            self.root.after(50, lambda: self.chat_input.focus_set())
        if key == "tasks":
            self._refresh_tasks()
        if key == "companion":
            self._refresh_companion(full=True)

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
        self._rebuild()

    def _rebuild(self):
        """Dựng lại toàn bộ giao diện (đổi sáng/tối hoặc đổi gói giao diện)."""
        self.shell.destroy()
        self.vars.clear()
        self.texts.clear()
        self.sprites.clear()
        self.gallery.set_skin(self.skin)
        self._build()
        self._apply_icon()
        self.pet.reload()
        self.panel.destroy()
        if self.agent and self.agent.is_alive():
            self.panel.start(self.agent, self.agent.title)

    def _mood(self, state: str, hold: float | None = 3.5):
        """Cho nhân vật ở trang Trò chuyện biểu lộ cảm xúc."""
        for sp in self.sprites:
            sp.play(state, hold)

    def _set_base_mood(self):
        busy = bool(self.agent and self.agent.is_alive())
        base = "work" if busy else ("sleep" if time.time() - self.last_activity > 600 else "idle")
        for sp in self.sprites:
            sp.set_base(base)
        if hasattr(self, "lbl_char_status") and self.lbl_char_status.winfo_exists():
            name = self.cfg.assistant_name or ASSISTANT_DEFAULT
            text = {"work": f"Đang làm: {self.agent.title if busy else ''}", "sleep": f"{name} đang ngủ gật… zZ",
                    "idle": "Sẵn sàng trò chuyện và làm việc"}[base]
            if self.chat_busy:
                text = "Đang nghĩ…"
            self.lbl_char_status.configure(text=text)

    # ================================================================ trang Trò chuyện
    def _page_chat(self, page):
        def right(h):
            ttk.Button(h, text="Xoá trò chuyện", style="Ghost.TButton", command=self._clear_chat
                       ).pack(side="right")
        name = self.cfg.assistant_name or ASSISTANT_DEFAULT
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
        self.btn_mic = ttk.Button(comp, text="●  Nói", style="Ghost.TButton", command=self._toggle_mic)
        self.btn_mic.grid(row=1, column=1, sticky="e", pady=(8, 0), padx=(0, 8))
        self.btn_send = ttk.Button(comp, text="Gửi  ➤", style="Accent.TButton", command=self._send_chat)
        self.btn_send.grid(row=1, column=2, sticky="e", pady=(8, 0))

        # nhân vật đứng cạnh khung chat
        side = card(page, self.theme, padding=(14, 16))
        side.outer.pack(side="right", fill="y", padx=(12, 0))
        c = self.theme.c
        sp = Sprite(side, self.gallery, 200, c["surface"])
        sp.label.pack(pady=(6, 8))
        sp.label.bind("<Button-1>", lambda e: (self._touch(), sp.play("happy", 2.0)))
        self.sprites.append(sp)
        ttk.Label(side, text=self.cfg.assistant_name or ASSISTANT_DEFAULT, style="CardH2.TLabel").pack()
        self.lbl_char_status = ttk.Label(side, text="", style="CardMuted.TLabel", wraplength=200,
                                         justify="center")
        self.lbl_char_status.pack(pady=(2, 10))
        info = [v for v in (self.cfg.assistant_pronouns, self.cfg.assistant_likes) if v]
        if info:
            ttk.Label(side, text="\n".join(f"· {v[:70]}" for v in info), style="CardMuted.TLabel",
                      wraplength=200, justify="left").pack(fill="x")
        ttk.Button(side, text="Đổi nhân vật", style="Ghost.TButton",
                   command=lambda: self.show_page("look")).pack(side="bottom", fill="x")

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
                ml = tk.Label(holder, text=("  " + meta) if not me else meta, bg=c["surface"], fg=c["faint"],
                              font=f["small"])
                if not me:
                    ml.configure(image=self.gallery.avatar(24), compound="left")
                ml.grid(row=1, column=0, sticky=side, padx=4)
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
        name = self.cfg.assistant_name or ASSISTANT_DEFAULT
        if not self.chat.messages:
            who = f", {self.cfg.user_name}" if self.cfg.user_name else ""
            greet = self.skin.persona.get("greeting") or (
                f"Chào{who}! Mình là {name} — vừa là bạn tâm sự, vừa là đồng nghiệp làm việc "
                "trên máy giúp bạn. Bạn muốn trò chuyện chuyện gì, hay có việc gì cần mình làm hộ?")
            self._bubble(greet, me=False, meta=name)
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
        if m["role"] == "note":  # ghi chú nhỏ, vd "đã ghi nhớ…"
            self._bubble(m["text"], False, kind="center")
            return
        me = m["role"] == "user"
        who = (self.cfg.user_name or "Bạn") if me else (self.cfg.assistant_name or ASSISTANT_DEFAULT)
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
        self.last_chat_at = time.time()
        self.stats.on_chat()
        self.chat_busy = True
        self._touch()
        self._mood("think", hold=None)
        self.btn_send.configure(state="disabled")
        self._render_chat()
        cfg = copy.deepcopy(self.cfg)
        mem = self.memory.text() if cfg.memory_enabled else ""
        system, user_text = chatmod.build_request(self.chat, cfg, self.tasks.summary(), mem,
                                                  status=self._companion_status(),
                                                  journal=self.journal.text() if cfg.memory_enabled else "")
        region = tuple(cfg.region) if with_img and cfg.region else None

        def work():
            try:
                jpeg = None
                if region:
                    jpeg = capture.prepare(capture.grab(region), cfg.image_max_width)
                client = llm.make_client(cfg)
                raw = llm.complete_with_retry(client, system, user_text, jpeg, threading.Event(),
                                              self.log, max_retries=3)
                d = chatmod.parse_reply_full(raw)
                self.ui(lambda: self._chat_reply(d["reply"], d["task"], remember=d["remember"], mood=d["mood"]))
            except Exception as e:  # noqa: BLE001
                err = str(e)
                self.ui(lambda: self._chat_reply(f"(Mình chưa trả lời được: {err})", None, error=True))
        threading.Thread(target=work, daemon=True).start()

    def _chat_reply(self, reply: str, task: dict | None, error: bool = False, remember=(), mood="talk"):
        self.chat_busy = False
        self.btn_send.configure(state="normal")
        self.chat.add("assistant", reply, task=task)
        if remember and self.cfg.memory_enabled:
            added = self.memory.add_many(remember)
            if added:
                self.chat.add("note", "✎ Đã ghi nhớ: " + "; ".join(added))
        self._render_chat()
        self._mood("sad" if error else (mood if mood in ("happy", "sad", "wave", "think") else "talk"),
                   hold=4.0)
        if self.pet.visible and not winutil.app_is_foreground(self.root):
            self.pet.say(reply)
        if not error:
            self._speak(reply)
        self._set_base_mood()
        if self.cfg.notify_chat and not winutil.app_is_foreground(self.root):
            actions = [("Mở trò chuyện", lambda: (self._bring_to_front(), self.show_page("chat")))]
            if task:
                idx = len(self.chat.messages) - 1
                actions.insert(0, ("Giao việc này", lambda: self._assign_from_chat(idx, edit=False)))
            self.notifier.notify("error" if error else "chat", self.cfg.assistant_name or ASSISTANT_DEFAULT,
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
                    mode=t.get("mode", "general"), schedule=sched, url=t.get("url", ""))
        if task.mode == "tools":
            edit = True   # cần bạn chọn thư mục làm việc trước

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
        self.d_restore = ttk.Frame(det, style="Card.TFrame")
        self.d_restore.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        self.b_restore = ttk.Button(self.d_restore, text="↶ Khôi phục file như trước khi làm", style="Ghost.TButton",
                                    command=self._restore_selected)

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
        for b in (self.b_run, self.b_answer, self.b_edit, self.b_retry, self.b_restore, self.b_del):
            b.pack_forget()
        self.d_text.configure(state="normal")
        self.d_text.delete("1.0", "end")
        if not t:
            self.d_title.configure(text="Chọn một việc để xem chi tiết")
            self.d_meta.configure(text="")
            self.d_text.configure(state="disabled")
            return
        self.d_title.configure(text=t.title)
        if t.mode == "tools":
            where = os.path.basename(t.workspace.rstrip("\\/")) or t.workspace
        elif t.mode == "browser":
            where = "làm ngầm, không đụng chuột"
        else:
            where = REGION_MODES.get(t.region_mode, "")
        meta = [MODES.get(t.mode, t.mode), t.display_status(), where]
        if t.when():
            meta.append("hẹn " + t.display_when())
        if t.repeat != "none":
            meta.append(REPEATS.get(t.repeat, ""))
        if t.finished:
            meta.append("xong lúc " + t.finished[11:])
        self.d_meta.configure(text=" · ".join(m for m in meta if m))
        if t.mode == "tools" and t.workspace:
            self.d_text.insert("end", "Thư mục: " + t.workspace + "\n\n")
        if t.mode == "browser" and t.url:
            self.d_text.insert("end", "Trang bắt đầu: " + t.url + "\n\n")
        if t.question:
            self.d_text.insert("end", "? Đang hỏi bạn:\n" + t.question + "\n\n")
        if t.result:
            self.d_text.insert("end", "✎ Báo cáo:\n" + t.result + "\n\n")
        self.d_text.insert("end", "Yêu cầu:\n" + (t.instruction or t.title))
        self.d_text.configure(state="disabled")
        running = self.current is not None and self.current.id == t.id
        if t.status == "waiting" and running:
            self.b_answer.configure(text="✓ Xem & duyệt" if t.question.startswith("Xin duyệt") else
                                    "↩ Trả lời câu hỏi")
            self.b_answer.pack(side="left")
        elif t.status == "pending":
            self.b_run.pack(side="left")
        if t.status in FINAL:
            self.b_retry.pack(side="left", padx=(6, 0))
            if t.mode == "tools" and t.backup and os.path.isdir(t.backup):
                self.b_restore.pack(side="left")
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

    def _open_approval(self, ag: Agent, change):
        if change is None:
            return
        if self.approval is not None:
            self.approval.close()

        def closed(dlg):
            if self.approval is dlg:
                self.approval = None
        self.approval = ApprovalDialog(self, ag, change, on_close=closed)

    def _show_approval(self):
        ag = self.agent
        if self.approval is not None and self.approval.alive:
            self.approval.show()
        elif ag and ag.is_alive() and ag.waiting_change is not None:
            self._open_approval(ag, ag.waiting_change)

    def _restore_selected(self):
        t = self._selected_task()
        if not t or not t.backup or (self.current and self.current.id == t.id):
            return
        import filetools
        info = filetools.backup_info(t.backup)
        if not info:
            messagebox.showwarning("Khôi phục", "Không tìm thấy bản sao lưu của việc này (có thể đã bị xoá).")
            return
        n = len(info.get("created_files", []))
        if not messagebox.askyesno(
                "Khôi phục thư mục",
                f"Đưa các file trong\n{info['source']}\nvề như trước khi làm \"{t.title}\"?\n\n"
                f"File trợ lý tạo ra ({n}) sẽ được bỏ đi. Trạng thái hiện tại vẫn được sao lưu thêm một bản, "
                "đổi ý vẫn lấy lại được."):
            return

        def work():
            try:
                msg = filetools.restore(t.backup, self.log)
                kind, head = "success", "Đã khôi phục thư mục"
            except Exception as e:  # noqa: BLE001
                msg, kind, head = str(e), "error", "Không khôi phục được"
            self.log(f"{head}: {msg}")
            self.ui(lambda: self.notifier.notify(kind, head, msg[:300], force=True))
        threading.Thread(target=work, daemon=True).start()

    def _answer_dialog(self):
        if self.agent and self.agent.is_alive() and self.agent.waiting_change is not None:
            self._show_approval()
            return
        if not (self.agent and self.agent.is_alive() and self.agent.waiting_question):
            return
        ans = simpledialog.askstring(self.cfg.assistant_name or ASSISTANT_DEFAULT, self.agent.waiting_question,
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
        self._text(st, "extra_instructions", 3,
                   'Ví dụ: Nút sang bài mới tên là "Bài tiếp theo" ở góc dưới phải'
                   ).grid(row=6, column=0, columnspan=4, sticky="ew")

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
        calrow = ttk.Frame(perf, style="Card.TFrame")
        calrow.grid(row=7, column=0, columnspan=3, sticky="w", pady=(12, 0))
        ttk.Button(calrow, text="Kiểm tra AI bấm có chuẩn không", command=self._open_calibration).pack(side="left")
        ttk.Label(calrow, text="AI hay bấm lệch? Bấm để đo: lỗi do máy hay do model, model có viết toạ độ kiểu "
                  "khác không (tự chỉnh).", style="CardMuted.TLabel", wraplength=430, justify="left"
                  ).pack(side="left", padx=(10, 0))
        self.lbl_coord = ttk.Label(perf, text="", style="CardMuted.TLabel")
        self.lbl_coord.grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self._coord_status()

    # ================================================================ trang Cài đặt
    def _page_settings(self, page):
        self._header(page, "Cài đặt", "Mọi thay đổi được lưu tự động.")
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body

        # ---- nhân vật
        ch = card(body, self.theme)
        ch.outer.pack(fill="x", pady=(0, 12))
        ch.columnconfigure(1, weight=1)
        ttk.Label(ch, text="Nhân vật trợ lý", style="CardH2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(ch, text="Càng chi tiết, trợ lý càng có \"hồn\". Gói giao diện có thể điền sẵn phần này.",
                  style="CardMuted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 4))
        self._entry(ch, 2, "Tên", "assistant_name")
        self._entry(ch, 4, "Xưng hô", "assistant_pronouns", "Ví dụ: \"em - anh\", \"tớ - cậu\", \"mình - bạn\"")
        rows = [("persona", "Tính cách, cách nói chuyện",
                 "Ví dụ: dịu dàng nhưng hơi lém lỉnh, hay động viên, nhắc mình uống nước khi làm khuya"),
                ("assistant_likes", "Sở thích", "Thích ăn gì, thích làm gì — ví dụ: mê trà sữa, thích nghe nhạc lofi"),
                ("assistant_strengths", "Sở trường", "Ví dụ: giỏi Excel, viết email khéo, nhớ lịch giỏi"),
                ("assistant_bio", "Tiểu sử / chi tiết khác", "Quê ở đâu, tuổi, câu cửa miệng, điều không thích…")]
        for i, (name, label, hint) in enumerate(rows):
            r = 6 + i
            ttk.Label(ch, text=label, style="Card.TLabel").grid(row=r, column=0, sticky="nw", padx=(0, 14), pady=(8, 0))
            self._text(ch, name, 2, hint).grid(row=r, column=1, sticky="ew", pady=(6, 0))

        # ---- về bạn & trí nhớ
        me = card(body, self.theme)
        me.outer.pack(fill="x", pady=(0, 12))
        me.columnconfigure(1, weight=1)
        ttk.Label(me, text="Về bạn", style="CardH2.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        self._entry(me, 1, "Tên của bạn", "user_name", "Trợ lý sẽ gọi bạn bằng tên này.")
        ttk.Label(me, text="Giới thiệu về bạn", style="Card.TLabel").grid(row=3, column=0, sticky="nw",
                                                                          padx=(0, 14), pady=(8, 0))
        self._text(me, "user_about", 2, "Bạn làm gì, thích gì, muốn trợ lý đối xử với bạn thế nào…"
                   ).grid(row=3, column=1, sticky="ew", pady=(6, 0))
        self._check(me, 4, "Cho trợ lý tự ghi nhớ điều về bạn qua trò chuyện (sở thích, thói quen, tính cách)",
                    "memory_enabled")
        ttk.Label(me, text="Những gì trợ lý đang nhớ về bạn — chọn một dòng để sửa hoặc xoá:",
                  style="CardMuted.TLabel").grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 4))
        c = self.theme.c
        self.mem_list = tk.Listbox(me, height=6, activestyle="none", relief="flat", bd=0, highlightthickness=1,
                                   highlightbackground=c["border"], highlightcolor=c["accent"], bg=c["log_bg"],
                                   fg=c["text"], selectbackground=c["accent_soft"], selectforeground=c["text"],
                                   font=self.theme.fonts["base"])
        self.mem_list.grid(row=6, column=0, columnspan=2, sticky="ew")
        mb = ttk.Frame(me, style="Card.TFrame")
        mb.grid(row=7, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(mb, text="Thêm", command=self._mem_add).pack(side="left")
        ttk.Button(mb, text="Sửa", command=self._mem_edit).pack(side="left", padx=6)
        ttk.Button(mb, text="Xoá dòng", style="Ghost.TButton", command=self._mem_delete).pack(side="left")
        ttk.Button(mb, text="Xoá hết", style="Ghost.TButton", command=self._mem_clear).pack(side="left", padx=6)
        self._mem_refresh()
        ttk.Separator(me).grid(row=8, column=0, columnspan=2, sticky="ew", pady=(12, 2))
        self._journal_widgets(me, 9)

        # ---- khi làm việc
        act = card(body, self.theme)
        act.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(act, text="Khi làm việc", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self._spin(act, 1, 0, "Tốc độ gõ (từ/phút) từ", "wpm_min", 5, 200)
        self._spin(act, 1, 2, "đến", "wpm_max", 5, 200)
        self._spin(act, 2, 0, "Đếm ngược trước khi bắt đầu (giây)", "start_delay", 0, 30)
        self._spin(act, 3, 0, "Số bước tối đa cho Việc chung", "general_max_steps", 5, 2000, 5)
        self._check(act, 4, "Cho trợ lý mở / chuyển sang ứng dụng khác (Excel, Word, Zalo…) khi việc cần", "allow_apps")
        self._check(act, 5, "  ↳ tự đưa cửa sổ vừa mở vào khớp vùng làm việc để AI nhìn thấy", "fit_windows")
        self._check(act, 6, "  ↳ cho AI biết tên các cửa sổ đang mở (để chọn đúng cửa sổ cần chuyển sang)",
                    "share_window_list")
        self._check(act, 7, "Hiện bảng theo dõi nổi khi đang làm (nhân vật, suy nghĩ của AI, nhật ký)", "show_panel")
        self._check(act, 8, "Chế độ nhanh (rút ngắn thời gian chờ giữa các thao tác)", "fast_mode")
        self._check(act, 9, "Vẽ lưới toạ độ lên ảnh (giúp model yếu click chuẩn hơn)", "draw_grid")
        self._check(act, 10, "Tự khởi động lại khi bị kẹt", "auto_restart")
        self._check(act, 11, "Đọc cấu trúc giao diện của app (UI Automation) để bấm / điền chính xác hơn", "use_uia")
        self._check(act, 12, "Cho trợ lý nghe âm thanh máy phát khi việc cần (bài nghe, video, ghi âm) — không bật micro",
                    "listen_enabled")
        self._spin(act, 13, 0, "  ↳ nghe tối đa mỗi lần (giây)", "listen_max_seconds", 10, 600, 10)
        self._check(act, 14, "Đánh dấu chỗ vừa bấm lên ảnh bước sau để AI tự chỉnh nếu lệch", "mark_clicks")
        self._check(act, 15, "Đánh số các nút / ô đọc được (UI Automation) lên ảnh cho AI", "mark_elements")
        self._check(act, 16, "Kéo thả không ăn thì tự thử thả quanh ô đích và nhớ cách thả cho từng app / trang",
                    "verify_drops")

        self._browser_card(body)

        pt = card(body, self.theme)
        pt.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(pt, text="Nhân vật nổi trên màn hình (chế độ Chill)", style="CardH2.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(pt, text="Ở chế độ Chill, nhân vật đi theo chuột, leo lên cạnh cửa sổ, nhìn xuống bàn phím khi bạn gõ. "
                  "Kéo để nhấc lên, nhấp đúp để trò chuyện, chuột phải để mở menu. Khi Fishyu làm việc, "
                  "nhân vật tự nghỉ.", style="CardMuted.TLabel", wraplength=640, justify="left"
                  ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 6))
        self._check(pt, 2, "Dùng nhân vật nổi", "pet_enabled")
        self._spin(pt, 3, 0, "Kích thước (px)", "pet_size", 60, 400, 10)
        self._check(pt, 4, "Đi theo chuột", "pet_follow")
        self._check(pt, 5, "Leo lên cạnh / thanh tiêu đề cửa sổ khi chuột ở trên cao", "pet_climb")
        self._check(pt, 6, "Nhìn xuống bàn phím khi bạn gõ (chỉ biết lúc bạn gõ, không biết gõ gì)", "pet_watch_keys")
        ttk.Button(pt, text="Gọi nhân vật về góc màn hình", style="Ghost.TButton",
                   command=self.pet.come_home).grid(row=7, column=0, sticky="w", pady=(8, 0))

        self._voice_card(body)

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

        ap = card(body, self.theme)
        ap.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(ap, text="Ứng dụng", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        bt = ttk.Frame(ap, style="Card.TFrame")
        bt.grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Button(bt, text="Tạo biểu tượng ngoài Desktop", command=lambda: self._make_shortcut("Desktop")
                   ).pack(side="left")
        ttk.Button(bt, text="Thêm vào Start Menu", command=lambda: self._make_shortcut("Programs")
                   ).pack(side="left", padx=6)
        self._check(ap, 2, "Tự kiểm tra bản mới trên GitHub (mỗi ngày một lần)", "check_updates")
        ttk.Button(ap, text="Kiểm tra bản mới ngay", style="Ghost.TButton",
                   command=lambda: self._check_updates(manual=True)).grid(row=3, column=0, sticky="w", pady=(6, 0))

        data = card(body, self.theme)
        data.outer.pack(fill="x")
        ttk.Label(data, text="Dữ liệu", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(data, text=f"Cấu hình, công việc, trò chuyện, trí nhớ, gói giao diện và nhật ký lưu ở {config_dir()}",
                  style="CardMuted.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(2, 8))
        ttk.Button(data, text="Mở thư mục dữ liệu", command=self._open_data_dir).pack(anchor="w")

    # ---- trí nhớ
    def _mem_refresh(self):
        if not hasattr(self, "mem_list") or not self.mem_list.winfo_exists():
            return
        self.mem_list.delete(0, "end")
        for f in self.memory.facts:
            self.mem_list.insert("end", "  " + f["text"])
        if not self.memory.facts:
            self.mem_list.insert("end", "  (chưa nhớ gì — cứ trò chuyện, trợ lý sẽ dần hiểu bạn)")

    def _mem_sel(self) -> int | None:
        sel = self.mem_list.curselection()
        return sel[0] if sel and self.memory.facts else None

    def _mem_add(self):
        t = simpledialog.askstring("Thêm điều cần nhớ", "Điều trợ lý nên nhớ về bạn:", parent=self.root)
        if t and t.strip():
            if not self.memory.add(t, source="user"):
                messagebox.showinfo("Trí nhớ", "Dòng này đã có, hoặc trông giống thông tin bí mật nên không lưu.")
            self._mem_refresh()

    def _mem_edit(self):
        i = self._mem_sel()
        if i is None:
            return
        t = simpledialog.askstring("Sửa", "Nội dung:", initialvalue=self.memory.facts[i]["text"], parent=self.root)
        if t and t.strip():
            self.memory.update(i, t)
            self._mem_refresh()

    def _mem_delete(self):
        i = self._mem_sel()
        if i is not None:
            self.memory.remove(i)
            self._mem_refresh()

    def _mem_clear(self):
        if self.memory.facts and messagebox.askyesno("Xoá trí nhớ", "Xoá hết những gì trợ lý nhớ về bạn?"):
            self.memory.clear()
            self._mem_refresh()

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

    def _text(self, parent, name, height, hint="") -> HintText:
        """Ô văn bản nhiều dòng gắn với một trường Config (lưu khi rời ô)."""
        t = HintText(parent, self.theme, height=height, hint=hint)
        t.bind("<FocusOut>", lambda e: self._schedule_save(), add="+")
        self.texts[name] = t
        return t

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
        for name, t in self.texts.items():
            t.set_value(getattr(c, name, ""))
        for v in (self.v_provider, self.v_key, self.v_model, self.v_base, self.v_reason, self.v_imgw):
            v.trace_add("write", lambda *_: self._schedule_save())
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
            c.assistant_name = c.assistant_name or ASSISTANT_DEFAULT
            for name, t in self.texts.items():
                if t.winfo_exists():
                    setattr(c, name, t.value())
        except (tk.TclError, ValueError, KeyError):
            if not silent:
                messagebox.showerror("Cài đặt", "Có ô cài đặt nhập sai định dạng số.")
            return False
        c.save()
        if hasattr(self, "pet"):
            if self.pet.brain and abs(self.pet.brain.w - self.pet.size) > 0.5:
                self.pet.reload()
            self.pet._apply_options()
            self._sync_pet()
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
            if self.agent is not None:
                self.panel.on_lines(lines)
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
        pr = self.panel.rect()
        if pr:
            hard.append(pr)  # không đè lên bảng theo dõi
        if self.approval is not None and self.approval.alive and self.approval.rect:
            hard.append(self.approval.rect)  # không che hộp thoại xin phép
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
        tools = task.mode == "tools"
        web = task.mode == "browser"          # trình duyệt ngầm: không cần vùng màn hình, không đụng chuột
        region = None if (tools or web) else self._resolve_region(task)
        if not problem and tools and not (task.workspace and os.path.isdir(task.workspace)):
            problem = ("Chưa chọn thư mục làm việc" if not task.workspace else "Không tìm thấy thư mục làm việc",
                       "Bấm Sửa ở việc này để chọn thư mục.", "tasks")
        elif not problem and not tools and not web and not region:
            problem = ("Chưa chọn vùng làm việc", "Chọn vùng mặc định ở mục Công việc hoặc Tự học.", "tasks")
        if problem:
            self.queue_running = False
            self.notifier.notify("warning", f"Chưa làm được: {task.title}", f"{problem[0]}. {problem[1]}",
                                 actions=[("Mở cài đặt", lambda p=problem[2]: (self._bring_to_front(),
                                                                               self.show_page(p)))],
                                 force=True)
            self._refresh_status()
            return False

        delay = 0 if (tools or web) else int(self.cfg.start_delay)   # không đụng chuột: khỏi đếm ngược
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
        if task.mode == "browser":
            if self.pet.visible:   # làm ngầm trong trình duyệt riêng: bạn và nhân vật cứ chơi tiếp
                self.pet.react("work", 4)
                self.pet.say("Mình làm ngầm trong trình duyệt riêng nha — bạn cứ làm việc của bạn!", 6)
        elif task.mode == "tools":
            if self.pet.visible:   # không dùng chuột nên nhân vật ở lại làm cùng
                self.pet.react("work", 4)
                self.pet.say(f"Mình làm trong thư mục \"{os.path.basename(task.workspace)}\" nha — "
                             "sửa gì cũng hỏi bạn trước!", 6)
        else:
            self.pet.hide()  # đang làm việc: ưu tiên công việc, nhân vật nổi tạm nghỉ
            if task.region_mode == "fullscreen" or self._overlaps(region):
                self.root.iconify()  # tránh để chính app lọt vào ảnh chụp
            winutil.exclude_from_capture(self.root)  # mở app ra giữa chừng cũng không lọt vào mắt AI
        mem = self.memory.text(25) if self.cfg.memory_enabled else ""
        self.agent = Agent(copy.deepcopy(self.cfg), self.log, on_finish=None, task=copy.deepcopy(task),
                           region=region, input_busy=self.input_busy, memory=mem,
                           browser=self._browser() if task.mode == "browser" else None,
                           on_event=lambda kind, ag, msg, **kw: self.ui(
                               lambda: self._on_agent_event(kind, ag, msg, **kw)))
        self.agent.start()
        self.panel.start(self.agent, task.title)
        self._set_base_mood()
        self._refresh_tasks()
        self._refresh_status()

    def _on_agent_event(self, kind: str, ag: Agent, msg: str, **kw):
        task = self.tasks.get(ag.task.id) if ag.task else None
        name = self.cfg.assistant_name or ASSISTANT_DEFAULT
        if kind == "step":
            self.panel.on_step(msg)
            return
        if self._browser_event(kind, ag, msg, **kw):
            return
        if kind == "listening":
            if getattr(self, "speaker", None):
                self.speaker.stop()          # giọng đọc của Fishyu không được lẫn vào đoạn đang nghe
            self.panel.on_step(f"♪ Mình đang nghe âm thanh máy phát ({msg})… Tạm đừng bật nhạc / video khác nhé.")
            return
        if kind == "listened":
            self.panel.on_step("♪ Nghe xong: " + (msg if len(msg) <= 200 else msg[:197] + "…"))
            return
        if kind in ("question", "answered", "paused", "resumed", "restart", "approval"):
            self.panel.on_event(kind)
        if kind == "approval":
            self._open_approval(ag, kw.get("change"))
            if task:
                task.status, task.question = "waiting", f"Xin duyệt: {msg}"
                self.tasks.save()
                self.notifier.notify("question", f"{name} xin phép · {task.title}",
                                     f"{msg}\nXem trước thay đổi rồi bấm Cho phép hoặc Không.",
                                     actions=[("Xem & duyệt", self._show_approval)], key=f"q-{task.id}",
                                     timeout=None, force=True)
        elif kind == "answered" and self.approval is not None:
            self.approval.close()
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
        if self.approval is not None:
            self.approval.close()
        if status in ("done", "blocked", "failed"):
            self.stats.on_task(status == "done")
        if task:
            if ag.ws is not None and ag.ws.backup_dir:
                task.backup = ag.ws.backup_dir
            follow = self.tasks.finish(task, status, reason)
            self.notifier.dismiss(f"q-{task.id}")
        self.current = None
        self.agent = None
        self.panel.finish(status, reason)
        winutil.include_in_capture(self.root)
        self._mood({"done": "happy", "blocked": "sad", "failed": "sad"}.get(status, "idle"), hold=6)
        self._set_base_mood()
        self.root.after(1500, self._after_work_pet)
        title = task.title if task else ag.title
        name = self.cfg.assistant_name or ASSISTANT_DEFAULT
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
        elif status == "done" and task and task.mode in ("general", "browser"):
            self.chat.add("assistant", f"Xong việc \"{title}\" rồi nhé! {reason[:500]}")
            self._render_chat()
        if status == "failed" and (getattr(ag, "fatal", False) or "hạn mức" in reason):
            self.queue_running = False   # việc sau cũng sẽ lỗi y vậy: tạm dừng hàng đợi, chỉ chỗ cần sửa
            self.notifier.notify("error", "Cần kiểm tra Kết nối AI", reason[:300], key="ai-config", timeout=None,
                                 actions=[("Mở Kết nối AI", lambda: (self._bring_to_front(), self.show_page("api")))],
                                 force=True)
        if ag.mode == "browser":
            pass   # làm ngầm: không bật cửa sổ app lên che việc bạn đang làm — thông báo nổi là đủ
        elif not (self.queue_running and self.tasks.next_due()):
            self.root.deiconify()
            if status != "done" or not self.queue_running:
                self.root.lift()
        self.log(f"{name}: {head}")
        self._refresh_tasks()
        self._refresh_status()

    def _after_work_pet(self):
        self._sync_pet()
        if self.pet.visible:
            last = self.tasks.items[-1] if self.tasks.items else None
            if last and last.status in FINAL:
                self.pet.react({"done": "happy", "blocked": "sad", "failed": "sad"}.get(last.status, "idle"), 5)
                self.pet.say((f"Xong \"{last.title}\" rồi nè!" if last.status == "done" else
                              f"\"{last.title}\" chưa xong — xem thông báo nha."), 6)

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
            self._focus_tick()
            if int(time.time()) % 15 == 0:
                self._set_base_mood()
        finally:
            self.root.after(1000, self._tick)

    def _refresh_status(self):
        if not hasattr(self, "lbl_status") or not self.lbl_status.winfo_exists():
            return
        c = self.theme.c
        ag = self.agent
        pend = self.tasks.pending_count()
        busy = bool(ag and ag.is_alive())
        if busy and ag.waiting_change is not None:
            text, dot = f"Đang chờ bạn duyệt thay đổi · {ag.title}", c["warning"]
        elif busy and ag.waiting_question:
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
        name = self.cfg.assistant_name or ASSISTANT_DEFAULT
        self.notifier.notify("success", "Thông báo hoạt động rồi!",
                             f"{name} sẽ báo ở chỗ trống trên màn hình như thế này.", force=True)
        self.notifier.notify("question", f"{name} hỏi bạn", "Đây là câu hỏi thử — gõ gì đó rồi bấm Gửi.",
                             ask=lambda a: self.log(f"Thử thông báo — bạn trả lời: {a}"), force=True)

    def _guard_keys(self, win):
        """Chặn menu hệ thống bật lên do bàn phím (bộ gõ tiếng Việt) trên cửa sổ có ô nhập chữ."""
        def go():
            try:
                if win.winfo_exists():
                    win.update_idletasks()
                    winutil.block_keyboard_sysmenu(win)
            except tk.TclError:
                pass
        win.after(150, go)

    def _startup_checks(self):
        self._guard_keys(self.root)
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
        self._mood("wave", hold=3.0)
        self._set_base_mood()
        self._sync_pet()
        self._migrate_shortcuts()
        self._offer_shortcut()
        self.root.after(4000, self._check_updates)

    # ================================================================ icon, lối tắt, bản mới
    def _touch(self):
        """Ghi nhận bạn vừa tương tác (để nhân vật thôi ngủ gật)."""
        was_sleeping = time.time() - self.last_activity > 600
        self.last_activity = time.time()
        if was_sleeping:
            self._set_base_mood()

    def _icon_path(self) -> str:
        return os.path.join(config_dir(), "fishyu.ico")

    def _apply_icon(self):
        """Icon cửa sổ / taskbar theo gói giao diện; lưu thêm file .ico cho lối tắt."""
        try:
            self.root.iconphoto(True, self.gallery.icon(64), self.gallery.icon(32))
        except tk.TclError:
            pass
        if winutil.IS_WIN:
            try:
                ico = self.skin.icon_image(256)
                ico.save(self._icon_path(), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                                   (128, 128), (256, 256)])
                self.root.iconbitmap(default=self._icon_path())
            except Exception:  # noqa: BLE001
                pass

    def _make_shortcut(self, where: str, quiet: bool = False):
        import sys
        icon = "" if getattr(sys, "frozen", False) else self._icon_path()
        try:
            lnk = winutil.create_shortcut(where, APP_TITLE, icon)
        except OSError as e:
            if not quiet:
                messagebox.showerror("Tạo lối tắt", f"Không tạo được lối tắt: {e}")
            return
        place = "Desktop" if where == "Desktop" else "Start Menu"
        self.notifier.notify("success", f"Đã thêm {APP_TITLE} vào {place}", lnk, force=True, sound=False)

    def _migrate_shortcuts(self):
        """3.0 đổi tên Fishyu-ED → Fishyu Hoshi: lối tắt cũ "Fishyu.lnk" (trỏ tới Fishyu.exe cũ) được thay bằng
        "Fishyu Hoshi.lnk" trỏ tới bản đang chạy."""
        import sys
        if not winutil.IS_WIN or not getattr(sys, "frozen", False) or APP_TITLE == "Fishyu":
            return

        def work():
            done = []
            for where in ("Desktop", "Programs"):
                if not winutil.shortcut_exists(where, "Fishyu") or winutil.shortcut_exists(where, APP_TITLE):
                    continue
                try:
                    winutil.create_shortcut(where, APP_TITLE, "")
                    os.remove(os.path.join(winutil.special_folder(where), "Fishyu.lnk"))
                    done.append("Desktop" if where == "Desktop" else "Start Menu")
                except OSError as e:
                    self.log(f"Không đổi được lối tắt cũ ở {where}: {e}")
            if done:
                self.ui(lambda: self.notifier.notify(
                    "success", f"Fishyu giờ là {APP_TITLE}", "Biểu tượng ở " + " và ".join(done) +
                    " đã trỏ sang bản mới. Dữ liệu, cài đặt, trò chuyện vẫn giữ nguyên.", force=True, sound=False))
        threading.Thread(target=work, daemon=True).start()

    def _offer_shortcut(self):
        """Lần đầu chạy bản exe mà chưa có biểu tượng ngoài Desktop thì gợi ý tạo."""
        import sys
        if self.cfg.shortcut_offered or not winutil.IS_WIN or not getattr(sys, "frozen", False):
            return
        self.cfg.shortcut_offered = True
        self.cfg.save()

        def check():
            exists = winutil.shortcut_exists("Desktop", APP_TITLE)
            if not exists:
                self.ui(lambda: self.notifier.notify(
                    "info", "Tạo biểu tượng ngoài Desktop?",
                    f"Để lần sau mở {APP_TITLE} chỉ cần nhấp đúp, không phải tìm.",
                    actions=[("Tạo biểu tượng", lambda: self._make_shortcut("Desktop")),
                             ("Thêm cả Start Menu", lambda: (self._make_shortcut("Desktop"),
                                                             self._make_shortcut("Programs")))],
                    timeout=None, force=True))
        threading.Thread(target=check, daemon=True).start()

    def _check_updates(self, manual: bool = False):
        today = dt.date.today().isoformat()
        if not manual and (not self.cfg.check_updates or self.cfg.last_update_check == today):
            return
        self.cfg.last_update_check = today
        self.cfg.save()

        def work():
            rel = updates.latest_release()
            if rel and updates.is_newer(rel["tag"]):
                url = rel["exe"] or rel["url"]
                self.ui(lambda: self.notifier.notify(
                    "info", f"Có bản mới: {rel['name']}", f"Bạn đang dùng {APP_VERSION}. Tải bản mới về, "
                    f"tắt {APP_TITLE} rồi chạy file mới — cấu hình được giữ nguyên.",
                    actions=[("Tải về", lambda: self._open_url(url)),
                             ("Xem có gì mới", lambda: self._open_url(rel["url"]))],
                    timeout=None, force=True))
            elif manual:
                msg = (f"Bạn đang dùng bản mới nhất ({APP_VERSION})." if rel else
                       "Không kiểm tra được (mất mạng hoặc GitHub không trả lời).")
                self.ui(lambda: self.notifier.notify("info", "Kiểm tra bản mới", msg, force=True, sound=False))
        threading.Thread(target=work, daemon=True).start()

    def _open_url(self, url: str):
        import webbrowser
        webbrowser.open(url)

    def _on_close(self):
        if self.agent and self.agent.is_alive():
            if not messagebox.askyesno("Thoát", "Đang có việc chạy. Dừng và thoát?"):
                return
            self.agent.stop()
        self._read_from_ui(silent=True)
        self.tasks.save()
        self.stats.save()
        self.activity.save(force=True)
        self.speaker.stop()
        self.recorder.cancel()
        self.notifier.clear()
        self.panel.destroy()
        self.pet.destroy()
        self._browser_shutdown()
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
        win.minsize(640, 600)
        win.geometry("720x680")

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
        ttk.Radiobutton(modes, text="Trình duyệt ngầm — việc trên web, chạy nền, bạn vẫn dùng máy bình thường",
                        value="browser",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Việc chung — văn phòng, tin nhắn, nhập liệu, soạn thảo…", value="general",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Làm với file — đọc / sửa Excel, Word, CSV trong một thư mục (hỏi trước khi sửa)",
                        value="tools",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Tự học — bài học, bài kiểm tra trực tuyến", value="study",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")

        # ---- thư mục (chế độ Làm với file) — cùng hàng với vùng làm việc, hiện thay cho nhau
        self.lbl_ws = ttk.Label(body, text="Thư mục", style="Card.TLabel")
        self.lbl_ws.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(12, 0))
        self.wsf = wsf = ttk.Frame(body, style="Card.TFrame")
        wsf.grid(row=4, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        wsf.columnconfigure(0, weight=1)
        self.v_ws = tk.StringVar(value=self.task.workspace)
        ttk.Entry(wsf, textvariable=self.v_ws).grid(row=0, column=0, sticky="ew")
        ttk.Button(wsf, text="Chọn thư mục…", style="Ghost.TButton", command=self._pick_folder
                   ).grid(row=0, column=1, padx=(6, 0))
        ttk.Label(wsf, text="Trợ lý chỉ đọc / sửa file trong thư mục này. Trước lần sửa đầu tiên, cả thư mục được "
                            "sao lưu — khôi phục được bằng một nút.", style="CardMuted.TLabel", wraplength=480,
                  justify="left").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))

        # ---- trang bắt đầu (chế độ Trình duyệt ngầm)
        self.lbl_url = ttk.Label(body, text="Trang web", style="Card.TLabel")
        self.lbl_url.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(12, 0))
        self.urlf = urlf = ttk.Frame(body, style="Card.TFrame")
        urlf.grid(row=4, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        urlf.columnconfigure(0, weight=1)
        self.v_url = tk.StringVar(value=self.task.url)
        ttk.Entry(urlf, textvariable=self.v_url).grid(row=0, column=0, sticky="ew")
        ttk.Button(urlf, text="Mở trình duyệt để đăng nhập", style="Ghost.TButton",
                   command=lambda: app._browser_show(True)).grid(row=0, column=1, padx=(6, 0))
        ttk.Label(urlf, text="Địa chỉ trang bắt đầu (để trống = làm tiếp ở trang đang mở). Trang cần đăng nhập thì "
                             "đăng nhập trước một lần trong trình duyệt của trợ lý — được nhớ cho lần sau.",
                  style="CardMuted.TLabel", wraplength=480, justify="left").grid(row=1, column=0, columnspan=2,
                                                                              sticky="w", pady=(2, 0))

        self.lbl_reg = ttk.Label(body, text="Vùng làm việc", style="Card.TLabel")
        self.lbl_reg.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(10, 0))
        self.regf = regf = ttk.Frame(body, style="Card.TFrame")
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
        app._guard_keys(win)
        self.v_mode.trace_add("write", lambda *_: self._mode_changed())
        self._mode_changed()
        win.after(50, lambda: (win.grab_set(), win.focus_force()))

    def _mode_changed(self):
        mode = self.v_mode.get()
        for w in (self.lbl_ws, self.wsf):
            w.grid() if mode == "tools" else w.grid_remove()
        for w in (self.lbl_url, self.urlf):
            w.grid() if mode == "browser" else w.grid_remove()
        for w in (self.lbl_reg, self.regf):
            w.grid_remove() if mode in ("tools", "browser") else w.grid()

    def _pick_folder(self):
        start = self.v_ws.get().strip()
        path = filedialog.askdirectory(parent=self.win, title="Chọn thư mục cho trợ lý làm việc",
                                       initialdir=start if os.path.isdir(start) else os.path.expanduser("~"),
                                       mustexist=True)
        if path:
            self.v_ws.set(os.path.normpath(path))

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
        mode = self.v_mode.get()
        ws = os.path.normpath(self.v_ws.get().strip()) if self.v_ws.get().strip() else ""
        if mode == "tools":
            if not ws or not os.path.isdir(ws):
                messagebox.showwarning("Thư mục", "Bấm \"Chọn thư mục…\" để chọn thư mục trợ lý được làm việc.",
                                       parent=self.win)
                return
            if os.path.dirname(ws) == ws or os.path.normcase(ws) in {
                    os.path.normcase(os.path.expanduser("~")), os.path.normcase(os.environ.get("SystemRoot", "/x"))}:
                if not messagebox.askyesno("Thư mục rất rộng", f"\"{ws}\" là cả ổ đĩa / thư mục người dùng / "
                                           "thư mục hệ thống. Nên chọn một thư mục nhỏ chỉ chứa file cần làm. "
                                           "Vẫn dùng thư mục này?", parent=self.win):
                    return
        elif mode != "browser" and self.v_region.get() == "custom" and not self.custom_region:
            messagebox.showwarning("Vùng làm việc", "Bấm \"Chọn…\" để chọn vùng riêng.", parent=self.win)
            return
        try:
            steps = max(0, int(self.v_steps.get()))
        except (tk.TclError, ValueError):
            steps = 0
        t = self.task
        t.title, t.instruction, t.mode = title, instr, mode
        t.workspace = ws if mode == "tools" else t.workspace
        url = self.v_url.get().strip()
        if mode == "browser" and url and "://" not in url:
            url = "https://" + url
        t.url = url if mode == "browser" else t.url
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
    winutil.set_app_id()  # trước khi tạo cửa sổ: taskbar dùng icon Fishyu
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
