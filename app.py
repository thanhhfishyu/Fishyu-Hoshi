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
from tkinter import messagebox, ttk  # noqa: E402

import winutil  # noqa: E402

winutil.enable_dpi_awareness()  # phải gọi trước khi tạo cửa sổ Tk

import chat as chatmod  # noqa: E402
import region as regionmod  # noqa: E402
import skins  # noqa: E402
import updates  # noqa: E402
from agent import Agent  # noqa: E402
from api_ui import PROVIDER_LABEL, PROVIDERS, REASONING, REASONING_LABEL, ApiMixin  # noqa: E402
from approve import ApprovalDialog  # noqa: E402
from browser_ui import BrowserMixin  # noqa: E402
from calibrate_ui import CalibrateMixin  # noqa: E402
from chat_ui import ChatMixin  # noqa: E402
from companion_page import CompanionMixin  # noqa: E402
from config import APP_TITLE, APP_VERSION, ASSISTANT_DEFAULT, LIMITS, Config, config_dir  # noqa: E402
from games_ui import GamesMixin  # noqa: E402
from journal_ui import JournalMixin  # noqa: E402
from look import LookMixin  # noqa: E402
from memory import MemoryStore  # noqa: E402
from notify import Notifier  # noqa: E402
from panel import LivePanel  # noqa: E402
from pet import DesktopPet  # noqa: E402
from settings_ui import SettingsMixin  # noqa: E402
from sprite import Gallery, Sprite  # noqa: E402
from tasks import FINAL, STUDY_WEB_INSTRUCTION, TIME_FMT, Task, TaskStore, web_route  # noqa: E402
from tasks_ui import TasksMixin  # noqa: E402
from theme import Theme, card  # noqa: E402
from voice_ui import VoiceMixin  # noqa: E402
from widgets import HintText, ScrollFrame  # noqa: E402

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

class App(ChatMixin, TasksMixin, ApiMixin, SettingsMixin, LookMixin, CompanionMixin, VoiceMixin,
          JournalMixin, GamesMixin, CalibrateMixin, BrowserMixin):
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
        self._spin(st, 1, 0, "Số trang tối đa", "max_pages")
        self._spin(st, 2, 0, "Số bước tối đa", "max_steps", 10)
        self._check(st, 3, "Tự khởi động lại khi bị kẹt (xoá trí nhớ, nhìn lại từ đầu)", "auto_restart")
        self._spin(st, 4, 0, "  ↳ tối đa (lần mỗi trang)", "max_restarts")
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
        url = self._study_page_url() if self.cfg.web_auto else ""
        if url:   # bài học đang mở trong trình duyệt của bạn → làm ngầm cùng trang đó trong trình duyệt riêng
            t.mode, t.url, t.instruction = "browser", url, STUDY_WEB_INSTRUCTION
            self.log(f"Tự học: trang đang mở là {url} — làm ngầm trong trình duyệt riêng của trợ lý")
        self.tasks.add(t)
        self._refresh_tasks()
        self._start_task(t)

    def _study_page_url(self) -> str:
        """Vùng tự học đang là một trang web (Chrome / Edge / Cốc Cốc…)? → địa chỉ trang, để làm ngầm."""
        import apps
        import dragmem
        import uia
        r = self.cfg.region
        if not (winutil.IS_WIN and r):
            return ""
        try:
            hwnd = winutil.target_root_at(r[0] + r[2] // 2, r[1] + r[3] // 2)
            win = apps.window_info(hwnd) if hwnd else None
            if not win or win.process.lower() not in dragmem.BROWSERS:
                return ""
            return uia.browser_url(hwnd)
        except Exception as e:  # noqa: BLE001
            self.log(f"(không đọc được địa chỉ trang đang mở: {e})")
            return ""

    def _route_to_browser(self, task: Task) -> None:
        """Việc trên web để ở Việc chung / Học tập → chạy trong trình duyệt ngầm (không đụng chuột của bạn)."""
        if not self.cfg.web_auto or task.mode not in ("general", "study"):
            return
        url = web_route(task.title, task.instruction, task.url)
        if url is None:
            return
        task.mode, task.url = "browser", url or task.url
        self.tasks.save()
        self.log(f"↪ \"{task.title}\" là việc trên web — chuyển sang làm ngầm trong trình duyệt riêng"
                 + (f" ({url})" if url else ""))
        self.notifier.notify("info", "Làm ngầm trên trình duyệt riêng",
                             f"\"{task.title}\" là việc trên web nên mình làm trong trình duyệt riêng — bạn cứ "
                             "dùng chuột, bàn phím bình thường. (Tắt ở Cài đặt → Trình duyệt của trợ lý.)",
                             sound=False)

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

    def _open_path(self, path: str):
        """Mở một thư mục trong Explorer (tạo nếu chưa có); không mở được thì ghi đường dẫn vào nhật ký."""
        try:
            os.makedirs(path, exist_ok=True)
            os.startfile(path)  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            self.log(f"Thư mục: {path}")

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
            for name, var in self.vars.items():   # ô số (_spin), ô đánh dấu (_check), ô chữ (_entry)
                if name in LIMITS:
                    kind, lo, hi = LIMITS[name]
                    setattr(c, name, max(lo, min(hi, kind(var.get()))))
                elif isinstance(var, tk.BooleanVar):
                    setattr(c, name, bool(var.get()))
                else:
                    setattr(c, name, str(var.get()).strip())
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
        if not problem:
            self._route_to_browser(task)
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
def main():
    winutil.set_app_id()  # trước khi tạo cửa sổ: taskbar dùng icon Fishyu
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
