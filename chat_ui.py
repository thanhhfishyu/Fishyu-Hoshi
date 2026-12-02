"""Trang Trò chuyện: khung chat, gửi tin, đề xuất công việc từ lời trò chuyện."""
from __future__ import annotations

import copy
import datetime as dt
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import capture
import chat as chatmod
import llm
import winutil
from config import ASSISTANT_DEFAULT
from sprite import Sprite
from tasks import MODES, TIME_FMT, Task, parse_schedule
from tasks_ui import TaskDialog
from theme import card
from widgets import HintText


class ChatMixin:
    """Trang Trò chuyện (trộn vào App)."""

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
