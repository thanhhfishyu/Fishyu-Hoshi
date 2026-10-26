"""AutoStudy — giao diện chính."""
from __future__ import annotations

import copy
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

import winutil

winutil.enable_dpi_awareness()  # phải gọi trước khi tạo cửa sổ Tk

import llm  # noqa: E402
import region as regionmod  # noqa: E402
from agent import Agent  # noqa: E402
from config import (GEMINI_MODELS, OPENAI_MODEL_HINTS, OPENAI_PRESETS,  # noqa: E402
                    Config, config_dir)

PROVIDERS = {
    "Gemini (Google AI Studio)": "gemini",
    "Tương thích OpenAI (OpenRouter, Groq, OpenAI…)": "openai",
}
PROVIDER_LABEL = {v: k for k, v in PROVIDERS.items()}
REASONING = {
    "Thấp — nhanh (khuyên dùng)": "low",
    "Tắt — nhanh nhất, dễ sai hơn": "off",
    "Mặc định của model — chậm, kỹ nhất": "default",
}
REASONING_LABEL = {v: k for k, v in REASONING.items()}
IMAGE_SIZES = ["1024", "1280", "1600"]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = Config.load()
        self.q: queue.Queue = queue.Queue()
        self.agent: Agent | None = None
        self.log_path = os.path.join(config_dir(), "log.txt")

        root.title("AutoStudy — tự học tự động")
        root.minsize(620, 640)
        self._build()
        self._load_into_ui()
        self._start_hotkey()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(100, self._drain)

    # ================================================================ UI
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)

        # ---- API
        api = ttk.LabelFrame(main, text=" 1. API ", padding=8)
        api.grid(row=0, column=0, sticky="ew", **pad)
        api.columnconfigure(1, weight=1)

        ttk.Label(api, text="Nhà cung cấp").grid(row=0, column=0, sticky="w")
        self.v_provider = tk.StringVar()
        cb = ttk.Combobox(api, textvariable=self.v_provider, state="readonly",
                          values=list(PROVIDERS))
        cb.grid(row=0, column=1, columnspan=2, sticky="ew", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_provider())

        ttk.Label(api, text="API key").grid(row=1, column=0, sticky="w")
        self.v_key = tk.StringVar()
        self.e_key = ttk.Entry(api, textvariable=self.v_key, show="•")
        self.e_key.grid(row=1, column=1, sticky="ew", pady=2)
        self.v_show = tk.BooleanVar(value=False)
        ttk.Checkbutton(api, text="Hiện", variable=self.v_show,
                        command=lambda: self.e_key.config(show="" if self.v_show.get() else "•")
                        ).grid(row=1, column=2, padx=(6, 0))

        ttk.Label(api, text="Model").grid(row=2, column=0, sticky="w")
        self.v_model = tk.StringVar()
        self.cb_model = ttk.Combobox(api, textvariable=self.v_model)
        self.cb_model.grid(row=2, column=1, sticky="ew", pady=2)
        ttk.Button(api, text="Tải danh sách", command=self._fetch_models
                   ).grid(row=2, column=2, padx=(6, 0))

        self.lbl_base = ttk.Label(api, text="Base URL")
        self.lbl_base.grid(row=3, column=0, sticky="w")
        self.v_base = tk.StringVar()
        self.cb_base = ttk.Combobox(api, textvariable=self.v_base,
                                    values=list(OPENAI_PRESETS.values()))
        self.cb_base.grid(row=3, column=1, columnspan=2, sticky="ew", pady=2)
        self.cb_base.bind("<<ComboboxSelected>>", lambda e: self._apply_model_hints(True))

        btns = ttk.Frame(api)
        btns.grid(row=4, column=1, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Button(btns, text="Kiểm tra key", command=self._test_key).pack(side="left")
        ttk.Button(btns, text="Kiểm tra hạn mức", command=self._check_quota
                   ).pack(side="left", padx=6)

        # ---- Region
        reg = ttk.LabelFrame(main, text=" 2. Vùng làm việc ", padding=8)
        reg.grid(row=1, column=0, sticky="ew", **pad)
        reg.columnconfigure(2, weight=1)
        ttk.Button(reg, text="Chọn vùng (kéo chuột)", command=self._pick_region
                   ).grid(row=0, column=0)
        ttk.Button(reg, text="Hiện vùng", command=self._show_region
                   ).grid(row=0, column=1, padx=6)
        self.lbl_region = ttk.Label(reg, text="Chưa chọn vùng", foreground="#b00")
        self.lbl_region.grid(row=0, column=2, sticky="w")

        # ---- Settings
        st = ttk.LabelFrame(main, text=" 3. Cài đặt ", padding=8)
        st.grid(row=2, column=0, sticky="ew", **pad)
        self.v_wmin, self.v_wmax = tk.IntVar(), tk.IntVar()
        self.v_interval = tk.DoubleVar()
        self.v_steps, self.v_pages = tk.IntVar(), tk.IntVar()
        self.v_grid = tk.BooleanVar()
        self.v_fast = tk.BooleanVar()
        self.v_restart = tk.BooleanVar()
        self.v_maxrestart = tk.IntVar()
        self.v_reason = tk.StringVar()
        self.v_imgw = tk.StringVar()

        def spin(row, col, label, var, lo, hi, inc=1.0):
            ttk.Label(st, text=label).grid(row=row, column=col, sticky="w", padx=(0, 4))
            ttk.Spinbox(st, textvariable=var, from_=lo, to=hi, increment=inc, width=7
                        ).grid(row=row, column=col + 1, sticky="w", padx=(0, 16), pady=2)

        spin(0, 0, "Tốc độ gõ (từ/phút) từ", self.v_wmin, 10, 150)
        spin(0, 2, "đến", self.v_wmax, 10, 150)
        spin(1, 0, "Giãn cách gọi API (giây)", self.v_interval, 0, 60, 0.5)
        spin(1, 2, "Số trang tối đa", self.v_pages, 1, 999)
        spin(2, 0, "Số bước tối đa", self.v_steps, 10, 5000, 10)
        ttk.Label(st, text="Ảnh gửi AI rộng (px)").grid(row=2, column=2, sticky="w", padx=(0, 4))
        ttk.Combobox(st, textvariable=self.v_imgw, values=IMAGE_SIZES, width=6
                     ).grid(row=2, column=3, sticky="w", pady=2)
        ttk.Label(st, text="Mức suy nghĩ của AI").grid(row=3, column=0, sticky="w", padx=(0, 4))
        ttk.Combobox(st, textvariable=self.v_reason, values=list(REASONING), state="readonly",
                     width=34).grid(row=3, column=1, columnspan=3, sticky="w", pady=2)
        ttk.Checkbutton(st, text="Chế độ nhanh (rút ngắn thời gian chờ giữa các thao tác)",
                        variable=self.v_fast).grid(row=4, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(st, text="Vẽ lưới toạ độ lên ảnh (giúp model yếu click chuẩn hơn)",
                        variable=self.v_grid).grid(row=5, column=0, columnspan=4, sticky="w")
        ttk.Checkbutton(st, text="Tự khởi động lại khi bị kẹt — tối đa (lần/trang)",
                        variable=self.v_restart).grid(row=6, column=0, columnspan=3, sticky="w")
        ttk.Spinbox(st, textvariable=self.v_maxrestart, from_=1, to=20, width=7
                    ).grid(row=6, column=3, sticky="w", pady=2)
        ttk.Label(st, text="Ghi chú thêm cho AI (tuỳ chọn):").grid(
            row=7, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.t_extra = tk.Text(st, height=3, width=60, wrap="word")
        self.t_extra.grid(row=8, column=0, columnspan=4, sticky="ew")

        # ---- Run
        run = ttk.Frame(main)
        run.grid(row=3, column=0, sticky="ew", **pad)
        self.btn_start = ttk.Button(run, text="▶  Bắt đầu", command=self._start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(run, text="■  Dừng (F8)", command=self._stop, state="disabled")
        self.btn_stop.pack(side="left", padx=6)
        ttk.Label(run, text="Nhớ tắt Unikey/EVKey (chuyển sang E) trước khi chạy",
                  foreground="#a60").pack(side="left", padx=8)

        # ---- Log
        main.rowconfigure(4, weight=1)
        self.log_box = scrolledtext.ScrolledText(main, height=14, state="disabled",
                                                 wrap="word", font=("Consolas", 9))
        self.log_box.grid(row=4, column=0, sticky="nsew", **pad)

    def _load_into_ui(self):
        c = self.cfg
        self.v_provider.set(PROVIDER_LABEL.get(c.provider, list(PROVIDERS)[0]))
        self.v_key.set(c.api_key)
        self.v_model.set(c.model)
        self.v_base.set(c.base_url)
        self.v_wmin.set(c.wpm_min)
        self.v_wmax.set(c.wpm_max)
        self.v_interval.set(c.min_interval)
        self.v_steps.set(c.max_steps)
        self.v_pages.set(c.max_pages)
        self.v_grid.set(c.draw_grid)
        self.v_fast.set(c.fast_mode)
        self.v_restart.set(c.auto_restart)
        self.v_maxrestart.set(c.max_restarts)
        self.v_reason.set(REASONING_LABEL.get(c.reasoning, list(REASONING)[0]))
        self.v_imgw.set(str(c.image_max_width))
        self.t_extra.insert("1.0", c.extra_instructions)
        self._on_provider(initial=True)
        self._update_region_label()

    def _read_from_ui(self) -> bool:
        c = self.cfg
        try:
            c.provider = PROVIDERS[self.v_provider.get()]
            c.api_key = self.v_key.get().strip()
            c.model = self.v_model.get().strip()
            c.base_url = self.v_base.get().strip()
            c.wpm_min = int(self.v_wmin.get())
            c.wpm_max = int(self.v_wmax.get())
            c.min_interval = float(self.v_interval.get())
            c.max_steps = int(self.v_steps.get())
            c.max_pages = int(self.v_pages.get())
            c.draw_grid = bool(self.v_grid.get())
            c.fast_mode = bool(self.v_fast.get())
            c.auto_restart = bool(self.v_restart.get())
            c.max_restarts = max(1, int(self.v_maxrestart.get()))
            c.reasoning = REASONING.get(self.v_reason.get(), "low")
            c.image_max_width = max(640, min(2560, int(self.v_imgw.get())))
            c.extra_instructions = self.t_extra.get("1.0", "end").strip()
        except (tk.TclError, ValueError, KeyError):
            messagebox.showerror("Cài đặt", "Có ô cài đặt nhập sai định dạng số.")
            return False
        c.save()
        return True

    def _on_provider(self, initial=False):
        is_gemini = PROVIDERS.get(self.v_provider.get()) == "gemini"
        if is_gemini:
            self.lbl_base.grid_remove()
            self.cb_base.grid_remove()
            self.cb_model.config(values=GEMINI_MODELS)
            if not initial or not self.v_model.get():
                self.v_model.set(GEMINI_MODELS[0])
        else:
            self.lbl_base.grid()
            self.cb_base.grid()
            if not initial:
                self.v_model.set("")
            self._apply_model_hints(not initial)

    def _apply_model_hints(self, set_default: bool):
        hints = OPENAI_MODEL_HINTS.get(self.v_base.get().strip().rstrip("/"), [])
        self.cb_model.config(values=hints)
        if hints and (set_default or not self.v_model.get()):
            self.v_model.set(hints[0])

    # ================================================================ log / threading
    def log(self, msg: str):
        """An toàn khi gọi từ thread khác."""
        self.q.put(time.strftime("%H:%M:%S ") + msg)

    def ui(self, fn):
        self.q.put(fn)

    def _drain(self):
        try:
            while True:
                item = self.q.get_nowait()
                if callable(item):
                    item()
                    continue
                self.log_box.config(state="normal")
                self.log_box.insert("end", item + "\n")
                self.log_box.see("end")
                self.log_box.config(state="disabled")
                try:
                    with open(self.log_path, "a", encoding="utf-8") as f:
                        f.write(item + "\n")
                except OSError:
                    pass
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def _start_hotkey(self):
        try:
            from pynput import keyboard
            self.hotkey = keyboard.GlobalHotKeys({"<f8>": self._hotkey_stop})
            self.hotkey.daemon = True
            self.hotkey.start()
        except Exception as e:  # noqa: BLE001
            self.hotkey = None
            self.log(f"Không bật được phím tắt F8: {e}")

    def _hotkey_stop(self):
        if self.agent and self.agent.is_alive():
            self.agent.stop()
            self.log("F8 — đang dừng...")

    # ================================================================ API helpers
    def _client(self):
        if not self._read_from_ui():
            return None
        if not self.cfg.api_key:
            messagebox.showwarning("API", "Bạn chưa nhập API key.")
            return None
        return llm.make_client(self.cfg)

    def _fetch_models(self):
        client = self._client()
        if not client:
            return

        def work():
            try:
                models = client.list_models()
                self.ui(lambda: self.cb_model.config(values=models))
                self.log(f"Đã tải {len(models)} model. Bấm vào ô Model để chọn.")
            except Exception as e:  # noqa: BLE001
                self.log(f"✗ Không tải được danh sách model: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _test_key(self):
        client = self._client()
        if not client:
            return
        self.log("Đang kiểm tra key...")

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
                    self.log(f"✓ Key hoạt động, model {self.cfg.model} đọc được ảnh — sẵn sàng.")
                else:
                    self.log(f"⚠ Key hoạt động nhưng model trả lời màu '{color}' (đáp án đúng là đỏ) — "
                             "có thể model này không đọc được ảnh, nên chọn model khác.")
            except Exception as e:  # noqa: BLE001
                self.log(f"✗ {e}")
        threading.Thread(target=work, daemon=True).start()

    def _check_quota(self):
        if not self._read_from_ui():
            return
        if not self.cfg.api_key:
            messagebox.showwarning("API", "Bạn chưa nhập API key.")
            return
        self.log("Đang kiểm tra hạn mức...")
        cfg = copy.deepcopy(self.cfg)

        def work():
            try:
                for line in llm.check_quota(cfg).splitlines():
                    self.log("  " + line)
            except Exception as e:  # noqa: BLE001
                self.log(f"✗ {e}")
        threading.Thread(target=work, daemon=True).start()

    # ================================================================ region
    def _update_region_label(self):
        r = self.cfg.region
        if r:
            cx, cy = r[0] + r[2] // 2, r[1] + r[3] // 2
            title = winutil.window_title_at(cx, cy)
            txt = f"{r[2]}×{r[3]} tại ({r[0]}, {r[1]})"
            if title:
                txt += f" — cửa sổ: {title[:45]}"
            self.lbl_region.config(text=txt, foreground="#070")
        else:
            self.lbl_region.config(text="Chưa chọn vùng", foreground="#b00")

    def _pick_region(self):
        self.root.withdraw()

        def done(r):
            self.root.deiconify()
            if r:
                self.cfg.region = list(r)
                self.cfg.save()
                self._update_region_label()
                regionmod.flash_region(self.root, r)
                self.log(f"Đã chọn vùng {r}")
        self.root.after(250, lambda: regionmod.select_region(self.root, done))

    def _show_region(self):
        if self.cfg.region:
            regionmod.flash_region(self.root, self.cfg.region)

    # ================================================================ run
    def _overlaps_region(self) -> bool:
        r = self.cfg.region
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        return not (x + w <= r[0] or r[0] + r[2] <= x or y + h <= r[1] or r[1] + r[3] <= y)

    def _start(self):
        if self.agent and self.agent.is_alive():
            return
        if not self._read_from_ui():
            return
        if not self.cfg.api_key:
            messagebox.showwarning("API", "Bạn chưa nhập API key.")
            return
        if not self.cfg.model:
            messagebox.showwarning("API", "Bạn chưa chọn model.")
            return
        if not self.cfg.region:
            messagebox.showwarning("Vùng", "Hãy chọn vùng làm việc trước.")
            return

        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")
        if self._overlaps_region():
            self.root.iconify()  # tránh để chính app lọt vào ảnh chụp
        self.agent = Agent(copy.deepcopy(self.cfg), self.log,
                           on_finish=lambda: self.ui(self._on_finished))
        self.agent.start()

    def _stop(self):
        if self.agent:
            self.agent.stop()
            self.log("Đang dừng...")

    def _on_finished(self):
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.root.deiconify()
        self.root.lift()

    def _on_close(self):
        if self.agent and self.agent.is_alive():
            self.agent.stop()
        self._read_from_ui()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        ttk.Style(root).theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
