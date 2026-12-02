"""Trang Cài đặt và các ô cài đặt gắn với Config (tự lưu khi đổi)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from config import LIMITS, config_dir
from theme import card
from widgets import HintText, ScrollFrame, labeled


class SettingsMixin:
    """Trang Cài đặt (trộn vào App)."""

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
        self._spin(act, 1, 0, "Tốc độ gõ (từ/phút) từ", "wpm_min")
        self._spin(act, 1, 2, "đến", "wpm_max")
        r = self._rows(act, 2, [
            ("spin", "Đếm ngược trước khi bắt đầu (giây)", "start_delay"),
            ("spin", "Số bước tối đa cho Việc chung", "general_max_steps", 5),
            ("check", "Cho trợ lý mở / chuyển sang ứng dụng khác (Excel, Word, Zalo…) khi việc cần", "allow_apps"),
            ("check", "  ↳ tự đưa cửa sổ vừa mở vào khớp vùng làm việc để AI nhìn thấy", "fit_windows"),
            ("check", "  ↳ cho AI biết tên các cửa sổ đang mở (để chọn đúng cửa sổ cần chuyển sang)",
             "share_window_list"),
            ("check", "Hiện bảng theo dõi nổi khi đang làm (nhân vật, suy nghĩ của AI, nhật ký)", "show_panel"),
            ("check", "Chế độ nhanh (rút ngắn thời gian chờ giữa các thao tác)", "fast_mode"),
            ("check", "Cho trợ lý nghe âm thanh máy phát khi việc cần (bài nghe, video, ghi âm) — không bật micro",
             "listen_enabled"),
            ("spin", "  ↳ nghe tối đa mỗi lần (giây)", "listen_max_seconds", 10),
        ])
        adv = self._advanced(act, r, "Nâng cao: bấm chính xác & tự gỡ kẹt")
        self._rows(adv, 0, [
            ("check", "Đọc cấu trúc giao diện của app (UI Automation) để bấm / điền chính xác hơn", "use_uia"),
            ("check", "Đánh số các nút / ô đọc được (UI Automation) lên ảnh cho AI", "mark_elements"),
            ("check", "Đánh dấu chỗ vừa bấm lên ảnh bước sau để AI tự chỉnh nếu lệch", "mark_clicks"),
            ("check", "Kéo thả không ăn thì tự thử thả quanh ô đích và nhớ cách thả cho từng app / trang",
             "verify_drops"),
            ("check", "Vẽ lưới toạ độ lên ảnh (giúp model yếu click chuẩn hơn)", "draw_grid"),
            ("check", "Tự khởi động lại khi bị kẹt", "auto_restart"),
        ])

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
        self._spin(pt, 3, 0, "Kích thước (px)", "pet_size", 10)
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
        self._spin(nt, 3, 0, "Tự ẩn sau (giây)", "notify_seconds")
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

    def _spin(self, parent, row, col, label, name, inc=1.0, hint=""):
        kind, lo, hi = LIMITS[name]
        var = self.vars.get(name) or self._bind(name, tk.DoubleVar() if kind is float else tk.IntVar())
        ttk.Label(parent, text=label, style="Card.TLabel").grid(row=row, column=col, sticky="w",
                                                                padx=(0, 10), pady=(8, 0))
        ttk.Spinbox(parent, textvariable=var, from_=lo, to=hi, increment=inc, width=8
                    ).grid(row=row, column=col + 1, sticky="w", padx=(0, 18), pady=(8, 0))
        if hint:
            ttk.Label(parent, text=hint, style="CardMuted.TLabel").grid(
                row=row + 1, column=col + 1, columnspan=3, sticky="w", pady=(2, 0))

    def _rows(self, parent, row: int, items) -> int:
        """Xếp các ô cài đặt lần lượt từ hàng `row`, tự đánh số hàng; trả về hàng kế tiếp.
        Mỗi mục: ("check", nhãn, trường) hoặc ("spin", nhãn, trường[, bước nhảy])."""
        for kind, label, name, *rest in items:
            if kind == "check":
                self._check(parent, row, label, name)
            else:
                self._spin(parent, row, 0, label, name, *rest)
            row += 1
        return row

    def _advanced(self, parent, row: int, title: str) -> ttk.Frame:
        """Phần "nâng cao" thu gọn sẵn trong một thẻ cài đặt; trả về khung để đặt các ô vào."""
        box = ttk.Frame(parent, style="Card.TFrame")
        btn = ttk.Button(parent, style="Ghost.TButton", text=f"▸  {title}")

        def toggle():
            if box.winfo_ismapped():
                box.grid_remove()
                btn.configure(text=f"▸  {title}")
            else:
                box.grid()
                btn.configure(text=f"▾  {title}")
        btn.configure(command=toggle)
        btn.grid(row=row, column=0, columnspan=4, sticky="w", pady=(12, 0))
        box.grid(row=row + 1, column=0, columnspan=4, sticky="ew", padx=(14, 0))
        box.grid_remove()
        return box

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
