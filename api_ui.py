"""Trang Kết nối AI: nhà cung cấp, key, model, kiểm tra key / hạn mức."""
from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import llm
from config import GEMINI_MODELS, OPENAI_MODEL_HINTS, OPENAI_PRESETS
from theme import card
from widgets import ScrollFrame, labeled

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


class ApiMixin:
    """Trang Kết nối AI (trộn vào App)."""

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
        self._spin(perf, 5, 0, "Giãn cách gọi API (giây)", "min_interval", 0.5,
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
