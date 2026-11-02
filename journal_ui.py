"""Nén trí nhớ trong app: tự chạy mỗi 7 ngày, nút "Nén ngay", cửa sổ xem nhật ký ký ức."""
from __future__ import annotations

import copy
import os
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import journal as journalmod
import llm


class JournalMixin:
    """Gộp vào App. Dùng self.cfg, self.chat, self.memory, self.notifier, self.log…"""

    def _init_journal(self):
        self.journal = journalmod.Journal()
        self._compacting = False
        if journalmod.rotate_log(self.log_path):
            self.log("Nhật ký log.txt đã lớn — bản cũ chuyển sang log.old.txt")
        self.root.after(90_000, self._compact_tick)

    def _compact_tick(self):
        try:
            self._maybe_compact()
        finally:
            self.root.after(3_600_000, self._compact_tick)   # kiểm tra lại mỗi giờ

    def _maybe_compact(self, force: bool = False):
        cfg = self.cfg
        if self._compacting or not cfg.api_key:
            if force and not cfg.api_key:
                messagebox.showinfo("Nén trí nhớ", "Cần nhập API key ở mục Kết nối AI trước.")
            return
        if not force:
            if not cfg.memory_compact or self.chat_busy or (self.agent and self.agent.is_alive()):
                return
            if not self.journal.due(len(self.chat.messages), len(self.memory.facts)):
                return
        self._compacting = True
        self._journal_status("Đang nén…")
        ccfg = copy.deepcopy(cfg)
        client = llm.make_client(ccfg)
        stop = threading.Event()

        def complete(system, user_text):
            return llm.complete_with_retry(client, system, user_text, None, stop, self.log, max_retries=3)

        before = len(self.chat.messages)

        def work():
            rep, err = None, ""
            try:
                rep = journalmod.compact(ccfg, self.chat, self.memory, self.journal, complete, self.log, force=force)
            except Exception as e:  # noqa: BLE001 — giữ nguyên dữ liệu, báo lỗi
                err = str(e)
            self.ui(lambda: self._compact_done(rep, err, before, force))
        threading.Thread(target=work, daemon=True).start()

    def _compact_done(self, rep, err: str, before: int, force: bool):
        self._compacting = False
        if err:
            self.log(f"⚠ Nén trí nhớ chưa xong: {err}")
            if force:
                self.notifier.notify("error", "Nén trí nhớ chưa xong", err[:300], force=True)
        elif rep:
            parts = []
            if rep["messages"]:
                parts.append(f"{rep['messages']} tin nhắn cũ → {rep['weeks']} mục nhật ký")
                self.chat.add("note", f"✎ Đã nén {rep['messages']} tin nhắn cũ vào nhật ký ký ức "
                                      "(xem ở Cài đặt → Về bạn). Mình vẫn nhớ ý chính nha!")
                self._render_chat()
            if rep["facts_after"] != rep["facts_before"]:
                parts.append(f"trí nhớ {rep['facts_before']} → {rep['facts_after']} điều")
            elif rep["facts_added"]:
                parts.append(f"thêm {rep['facts_added']} điều đáng nhớ")
            if rep["merged"]:
                parts.append(f"gộp {rep['merged']} tuần cũ thành tháng")
            msg = "; ".join(parts) or "Chưa có gì cần nén."
            if force or parts:
                self.notifier.notify("success", "Đã nén trí nhớ", msg, force=force, sound=False)
            self._mem_refresh()
        self._journal_status()

    # ---------------------------------------------------------------- giao diện trong Cài đặt
    def _journal_widgets(self, parent, row: int):
        self._check(parent, row, "Tự nén trò chuyện cũ & trí nhớ mỗi 7 ngày (giữ ý chính, AI nhẹ và nhanh hơn)",
                    "memory_compact")
        f = ttk.Frame(parent, style="Card.TFrame")
        f.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Button(f, text="Nén ngay", command=lambda: self._maybe_compact(force=True)).pack(side="left")
        ttk.Button(f, text="Xem nhật ký ký ức", style="Ghost.TButton", command=self._show_journal
                   ).pack(side="left", padx=6)
        self.lbl_journal = ttk.Label(f, text="", style="CardMuted.TLabel")
        self.lbl_journal.pack(side="left", padx=(6, 0))
        self._journal_status()

    def _journal_status(self, text: str | None = None):
        lbl = getattr(self, "lbl_journal", None)
        if lbl is None or not lbl.winfo_exists():
            return
        if text is None:
            j = self.journal
            last = j.last_compact[8:10] + "/" + j.last_compact[5:7] if j.last_compact else "chưa nén lần nào"
            text = (f"{len(j.entries)} mục nhật ký · {len(self.chat.messages)} tin đang giữ · "
                    f"lần nén gần nhất: {last}")
        lbl.configure(text=text)

    def _show_journal(self):
        th, c = self.theme, self.theme.c
        win = tk.Toplevel(self.root)
        win.title("Nhật ký ký ức")
        win.configure(bg=c["bg"])
        win.geometry("640x560")
        win.transient(self.root)
        outer = ttk.Frame(win, padding=18)
        outer.pack(fill="both", expand=True)
        name = self.cfg.assistant_name or "Fishyu"
        ttk.Label(outer, text="Nhật ký ký ức", style="H1.TLabel").pack(anchor="w")
        ttk.Label(outer, text=f"Những cuộc trò chuyện cũ {name} đã tóm lại để vẫn nhớ ý chính. Tin nhắn gốc nằm ở "
                              f"thư mục chat_archive trong dữ liệu của app.", style="Muted.TLabel", wraplength=580,
                  justify="left").pack(anchor="w", pady=(2, 10))
        btns = ttk.Frame(outer)
        btns.pack(side="bottom", fill="x", pady=(10, 0))
        ttk.Button(btns, text="Đóng", command=win.destroy).pack(side="right")

        def clear():
            if messagebox.askyesno("Xoá nhật ký", "Xoá toàn bộ nhật ký ký ức? (Tin nhắn gốc trong chat_archive "
                                   "vẫn giữ.)", parent=win):
                self.journal.clear()
                win.destroy()
                self._journal_status()
        ttk.Button(btns, text="Xoá nhật ký", style="Ghost.TButton", command=clear).pack(side="left")
        ttk.Button(btns, text="Mở thư mục tin nhắn gốc", style="Ghost.TButton",
                   command=lambda: self._open_path(os.path.join(os.path.dirname(self.journal.path), "chat_archive"))
                   ).pack(side="left", padx=6)
        t = tk.Text(outer, wrap="word", **{**th.text_opts("log"), "highlightthickness": 0})
        t.pack(fill="both", expand=True)
        t.tag_configure("h", font=th.fonts["bold"], spacing1=8)
        if not self.journal.entries:
            t.insert("end", "Chưa có gì — nhật ký được tạo khi trò chuyện đủ dài (tự chạy mỗi 7 ngày, hoặc bấm "
                            "\"Nén ngay\").")
        for e in reversed(self.journal.entries):
            kind = "Tháng" if e.get("kind") == "month" else "Tuần"
            t.insert("end", f"{kind} {self.journal.label(e)} · {e.get('messages', 0)} tin nhắn\n", "h")
            t.insert("end", e["text"].strip() + "\n")
        t.configure(state="disabled")

    def _open_path(self, path: str):
        os.makedirs(path, exist_ok=True)
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except AttributeError:
            self.log(f"Thư mục: {path}")
