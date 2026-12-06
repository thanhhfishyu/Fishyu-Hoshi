"""Trình duyệt ngầm trong app (3.1): mở / hiện / ẩn trình duyệt của trợ lý, thẻ cài đặt, sự kiện khi đang làm."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import browser as br

CHANNELS = {"auto": "Tự chọn (Edge → Chrome)", "msedge": "Microsoft Edge", "chrome": "Google Chrome"}


class BrowserMixin:
    """Gộp vào App. Dùng self.cfg, self.log, self.ui, self.notifier, self.panel."""

    def _init_browser(self):
        self.browser_session: br.BrowserSession | None = None
        self.root.after(60_000, self._browser_idle_tick)

    def _browser(self) -> br.BrowserSession:
        s = self.browser_session
        if s is None:
            s = br.BrowserSession(lambda: self.cfg, self.log)
            s.on_change = lambda on: self.ui(lambda: self._browser_visible_changed(on))
            self.browser_session = s
        return s

    def _browser_busy(self) -> bool:
        return bool(self.agent and self.agent.is_alive() and self.agent.mode == "browser")

    def _browser_show(self, on: bool = True, quiet: bool = False):
        """Hiện / ẩn cửa sổ trình duyệt của trợ lý (chạy ở luồng phụ để giao diện không bị đứng)."""
        s = self._browser()

        def work():
            try:
                if on and not s.alive:
                    self.ui(lambda: self._browser_status("Đang mở trình duyệt…"))
                s.start()
                if not s.show(on):
                    raise br.BrowserError("trình duyệt đang chạy ở chế độ ẩn hoàn toàn, không hiện được")
            except Exception as e:  # noqa: BLE001
                msg = str(e)[:300]
                self.log(f"⚠ Trình duyệt của trợ lý: {msg}")
                if not quiet:
                    self.ui(lambda: self.notifier.notify("error", "Không mở được trình duyệt của trợ lý", msg,
                                                         force=True))
            self.ui(self._browser_status)
        threading.Thread(target=work, daemon=True).start()

    def _browser_close(self):
        s = self.browser_session
        if s is None or not s.alive:
            return
        if self._browser_busy():
            messagebox.showinfo("Trình duyệt của trợ lý", "Trợ lý đang làm việc trong trình duyệt — dừng việc trước.")
            return
        threading.Thread(target=lambda: (s.close(), self.ui(self._browser_status)), daemon=True).start()

    def _browser_idle_tick(self):
        """Không có việc trên web một lúc lâu thì đóng trình duyệt cho nhẹ máy (lần sau tự mở lại)."""
        try:
            s = self.browser_session
            mins = int(self.cfg.browser_idle_minutes or 20)
            if (s is not None and s.alive and not s.visible and not self._browser_busy()
                    and time.time() - s.last_used > mins * 60):
                self.log("Trình duyệt của trợ lý rảnh lâu — đóng cho nhẹ máy (lần sau tự mở lại).")
                threading.Thread(target=s.close, daemon=True).start()
        finally:
            self.root.after(60_000, self._browser_idle_tick)

    def _browser_visible_changed(self, on: bool):
        self.panel.set_browser_visible(on)
        self._browser_status()

    # ---------------------------------------------------------------- sự kiện từ trợ lý
    def _browser_event(self, kind: str, ag, msg: str, **kw) -> bool:
        if kind == "frame":
            self.panel.on_frame(kw.get("jpeg") or b"")
            return True
        if kind == "browser_show":
            self._browser_show(True)
            return True
        if kind == "browser_hide":
            s = self.browser_session
            if s is not None and s.visible:
                self._browser_show(False, quiet=True)
            return True
        if kind == "listening_web":
            self.panel.on_step(f"♪ Mình đang nghe âm thanh trong trình duyệt của mình ({msg}) — bạn sẽ không nghe "
                               "thấy, cứ làm việc bình thường nhé.")
            return True
        return False

    # ---------------------------------------------------------------- thẻ trong Cài đặt
    def _browser_card(self, body):
        from theme import card
        bc = card(body, self.theme)
        bc.outer.pack(fill="x", pady=(0, 12))
        bc.columnconfigure(1, weight=1)
        ttk.Label(bc, text="Trình duyệt của trợ lý (làm ngầm trên web)", style="CardH2.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(bc, text="Việc ở chế độ \"Trình duyệt ngầm\" chạy trong một trình duyệt riêng nằm ngoài màn hình: "
                  "trợ lý không đụng chuột / bàn phím, bạn cứ làm việc khác. Lần đầu, mở trình duyệt này để đăng nhập "
                  "các trang cần dùng — đăng nhập được nhớ trên máy (tách biệt với trình duyệt của bạn).",
                  style="CardMuted.TLabel", wraplength=640, justify="left").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(2, 8))
        row = ttk.Frame(bc, style="Card.TFrame")
        row.grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Button(row, text="Mở để đăng nhập / xem", style="Accent.TButton",
                   command=lambda: self._browser_show(True)).pack(side="left")
        ttk.Button(row, text="Ẩn đi", command=lambda: self._browser_show(False)).pack(side="left", padx=6)
        ttk.Button(row, text="Đóng trình duyệt", style="Ghost.TButton", command=self._browser_close).pack(side="left")
        ttk.Button(row, text="Thư mục dữ liệu", style="Ghost.TButton",
                   command=lambda: self._open_path(self._browser().profile_root)).pack(side="left", padx=6)
        self.lbl_browser = ttk.Label(bc, text="", style="CardMuted.TLabel")
        self.lbl_browser.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.v_bchannel = tk.StringVar(value=CHANNELS.get(self.cfg.browser_channel, CHANNELS["auto"]))
        cb = ttk.Combobox(bc, textvariable=self.v_bchannel, values=list(CHANNELS.values()), state="readonly", width=26)
        cb.bind("<<ComboboxSelected>>", lambda e: self._browser_channel_changed())
        ttk.Label(bc, text="Trình duyệt dùng", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(10, 0))
        cb.grid(row=4, column=1, sticky="w", pady=(10, 0))
        self._check(bc, 5, "Tắt tiếng trình duyệt của trợ lý (khi cần nghe, trợ lý vẫn thu được tiếng trong trang)",
                    "browser_mute")
        self._spin(bc, 6, 0, "Rảnh bao lâu thì đóng cho nhẹ máy (phút)", "browser_idle_minutes", 5)
        self._check(bc, 7, "Việc trên web (có địa chỉ trang, YouTube, Gmail, bài học online…) và Tự học trên trang "
                           "web: tự làm ngầm ở đây, không dùng chuột của bạn", "web_auto")
        self._browser_status()

    def _browser_channel_changed(self):
        val = next((k for k, v in CHANNELS.items() if v == self.v_bchannel.get()), "auto")
        if val == self.cfg.browser_channel:
            return
        self.cfg.browser_channel = val
        self.cfg.save()
        s = self.browser_session
        if s is not None and s.alive and not self._browser_busy():
            threading.Thread(target=lambda: (s.close(), self.ui(self._browser_status)), daemon=True).start()

    def _browser_status(self, text: str | None = None):
        lbl = getattr(self, "lbl_browser", None)
        if lbl is None or not lbl.winfo_exists():
            return
        s = self.browser_session
        if text is None:
            if s is None or not s.alive:
                text = "Chưa mở (tự mở khi có việc trên web)."
            else:
                where = "đang hiện trên màn hình" if s.visible else {
                    "offscreen": "đang chạy ngầm ngoài màn hình", "minimized": "đang chạy ngầm (thu nhỏ)",
                    "headless": "đang chạy ẩn hoàn toàn"}.get(s.hidden_how, "đang chạy")
                text = f"{ {'msedge': 'Edge', 'chrome': 'Chrome'}.get(s.channel, s.channel) } {where}."
        lbl.configure(text=text)

    def _browser_shutdown(self):
        s = self.browser_session
        if s is not None:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass
