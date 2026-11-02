"""Trang "Đồng hành" và mọi thứ biến Fishyu thành người bạn ở bên: chỉ số nhân vật, cho ăn / xoa đầu / chơi,
hẹn giờ tập trung, theo dõi hôm nay bạn làm gì (chỉ tên cửa sổ + thời gian), nhắc nghỉ và AI thỉnh thoảng hỏi thăm."""
from __future__ import annotations

import copy
import datetime as dt
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import activity as activitymod
import apps
import companion as compmod
import llm
import prompts
import winutil
from focus import PHASE_LABEL, Pomodoro
from sprite import Sprite
from stats import FOODS, LABEL, Stats
from theme import card
from widgets import ScrollFrame

STAT_COLORS = {"mood": "accent", "energy": "warning", "fullness": "success", "affection": "danger"}


class CompanionMixin:
    """Gộp vào App. Dùng self.cfg, self.theme, self.gallery, self.pet, self.notifier, self.chat, self.tasks…"""

    # ================================================================ khởi tạo & vòng lặp
    def _init_companion(self):
        cfg = self.cfg
        self.stats = Stats()
        self.activity = activitymod.ActivityTracker()
        self.focus = Pomodoro(cfg.focus_minutes, cfg.short_break_minutes, cfg.long_break_minutes,
                              auto_break=cfg.focus_auto_break)
        self.companion = compmod.Companion(cfg, self.stats.meta, get_lines=self._skin_lines)
        self._checkin_busy = False
        self.last_chat_at = 0.0
        self.comp_widgets: dict = {}
        self.root.after(4000, self._companion_tick)

    def _skin_lines(self, key: str) -> list[str]:
        return list(getattr(self.skin, "lines", {}).get(key, []))

    def _line(self, key: str, **kw) -> str:
        return compmod.say_line(key, self.cfg.user_name, self._skin_lines, **kw)

    def _companion_tick(self):
        """Mỗi 5 giây: ghi cửa sổ đang dùng, cập nhật chỉ số, xem có nên nhắc / hỏi thăm gì không."""
        try:
            self._companion_step()
            self._comp_err = ""
        except Exception as e:  # noqa: BLE001 — không để lỗi phần đồng hành làm hỏng app
            msg = f"{e.__class__.__name__}: {e}"
            if msg != getattr(self, "_comp_err", ""):   # cùng một lỗi thì chỉ ghi một lần, không lặp mỗi 5 giây
                self._comp_err = msg
                self.log(f"⚠ Đồng hành: {msg}")
        finally:
            self.root.after(5000, self._companion_tick)

    def _companion_step(self):
        cfg, now = self.cfg, time.time()
        idle = winutil.idle_seconds() if winutil.IS_WIN else 0.0
        meeting = False
        if winutil.IS_WIN and cfg.activity_enabled:
            proc = title = ""
            pid = winutil.foreground_pid()
            if pid and pid == os.getpid():
                proc = "Fishyu"
            elif pid:
                w = apps.window_info(winutil.foreground_hwnd())
                if w:
                    proc, title = w.process, w.title
            self.activity.sample(proc, title, idle, now)
            meeting = activitymod.in_meeting(proc, title)
        busy = bool(self.agent and self.agent.is_alive())
        pet_sleep = bool(self.pet.visible and self.pet.brain and self.pet.brain.anim == "sleep")
        self.stats.tick(now, working=busy or self.focus.phase == "focus", resting=idle > 300 or pet_sleep)
        today = dt.date.today()
        ctx = compmod.Context(
            now=now, idle=idle, continuous_min=self.activity.continuous_minutes(now),
            returned_after=self.activity.returned_after, busy=self._screen_busy(),
            fullscreen=winutil.foreground_fullscreen(), meeting=meeting, focus=self.focus.phase,
            needs=tuple(self.stats.needs()), pet_visible=self.pet.visible,
            tasks_today=sum(1 for t in self.tasks.items if t.status == "pending" and t.when() and
                            t.when().date() == today),
            last_chat=self.last_chat_at)
        self.activity.returned_after = 0.0
        for n in self.companion.tick(ctx):
            self._deliver(n)
        farm = getattr(self, "farm", None)
        if farm is not None:
            ready = farm.ready_count(now)
            if ready > farm.notified_ready and cfg.companion_enabled and not self.companion.quiet(ctx) \
                    and self.focus.phase == "idle" and self.pet.visible:
                self.pet.react("happy", 2.5)
                self.pet.say(f"Ruộng có {ready} ô chín rồi nè! Vào Nông trại thu hoạch nha.", 6.0)
            farm.notified_ready = ready
        if not self._checkin_busy and self.companion.checkin_due(ctx):
            self._start_checkin()
        if self.page == "companion":
            self._refresh_companion(stats=True)

    # ================================================================ hiện lời nhắc
    def _deliver(self, n: compmod.Nudge):
        name = self.cfg.assistant_name or "Fishyu"
        if n.kind == "checkin":
            self.chat.add("assistant", n.text, task=n.task)
            n.chat_idx = len(self.chat.messages) - 1  # type: ignore[attr-defined]
            self._render_chat()
        self.log(f"♥ {name}: {n.text}")
        acts = [(label, (lambda code=code, n=n: self._nudge_action(code, n))) for label, code in n.actions]
        on_pet = self.pet.visible and not self.pet._hidden_fullscreen
        if on_pet:
            self.pet.react(n.mood, 4.0)
            self.pet.say(n.text, 10.0)
        if self.cfg.voice_nudges:
            self._speak(n.text)
        if not on_pet or acts:
            kind = "chat" if n.kind in ("checkin", "greet", "welcome") else "info"
            self.notifier.notify(kind, name, n.text, actions=acts or None, key=f"nudge-{n.kind}",
                                 sound=not on_pet, timeout=None if n.kind == "checkin" and n.task else -1)
        for sp in self.sprites:
            sp.play(n.mood if n.mood in ("happy", "wave", "ask", "talk", "stretch", "yawn", "sad") else "talk", 4.0)

    def _nudge_action(self, code: str, n: compmod.Nudge):
        if code == "break":
            self.activity.took_break()
            self.focus.start_break(long=False)
            self.pet.react("stretch", 3.0)
            self.notifier.notify("success", "Nghỉ giải lao", f"{self.focus.short_min} phút — đứng dậy, uống nước, "
                                 "nhìn ra xa nha. Hết giờ mình gọi.", sound=False)
        elif code == "snooze":
            self.companion.snooze_break(15)
        elif code == "feed":
            self._bring_to_front()
            self.show_page("companion")
        elif code == "chat":
            self._bring_to_front()
            self.show_page("chat")
        elif code == "assign":
            idx = getattr(n, "chat_idx", None)
            if idx is not None:
                self._assign_from_chat(idx, edit=bool(n.task and n.task.get("mode") == "tools"))
        self._refresh_companion()

    def _start_checkin(self, force: bool = False):
        cfg = copy.deepcopy(self.cfg)
        if not cfg.api_key:
            if force:
                messagebox.showinfo("Hỏi thăm", "Cần nhập API key ở mục Kết nối AI trước.")
            return
        self._checkin_busy = True
        self.companion.mark_checkin()
        system = compmod.checkin_prompt(
            cfg, self._activity_context(cfg), self._state_context(),
            self.memory.text(25) if cfg.memory_enabled else "", self.tasks.summary(),
            self.chat.transcript(cfg.user_name, cfg.assistant_name, limit=6), prompts.profile_text(cfg))

        def work():
            n = None
            try:
                client = llm.make_client(cfg)
                raw = llm.complete_with_retry(client, system, "Decide now whether to say something.", None,
                                              threading.Event(), self.log, max_retries=2)
                n = compmod.parse_checkin(raw)
            except Exception as e:  # noqa: BLE001
                self.log(f"⚠ Hỏi thăm: {e}")
            finally:
                self._checkin_busy = False
            if n:
                self.ui(lambda: self._deliver(n))
            elif force:
                self.ui(lambda: self.notifier.notify("info", cfg.assistant_name or "Fishyu",
                                                     "Giờ mình chưa có gì để nói — đang để bạn tập trung đó!",
                                                     sound=False))
        threading.Thread(target=work, daemon=True).start()

    # ================================================================ ngữ cảnh cho AI
    def _activity_context(self, cfg=None) -> str:
        cfg = cfg or self.cfg
        if not cfg.activity_enabled:
            return "(the user turned activity tracking off)"
        return self.activity.context_text(titles=cfg.activity_share_titles)

    def _state_context(self) -> str:
        lines = [self.stats.prompt_text()]
        f = self.focus
        if f.phase == "focus":
            lines.append(f"The user is in a focus session{' on “' + f.label + '”' if f.label else ''}: "
                         f"{int(f.remaining() // 60)} minutes left — keep it short and do not distract them.")
        elif f.phase in ("short", "long"):
            lines.append("The user is on a short break from a focus session.")
        return "\n".join(lines)

    def _companion_status(self) -> str:
        """Đoạn đưa vào lời nhắc trò chuyện: trạng thái nhân vật + bạn đang làm gì."""
        out = [self._state_context()]
        if self.cfg.activity_enabled:
            act = self._activity_context()
            if act:
                out.append("What the user has been doing on the computer (window names and time, recorded locally "
                           "with their permission — mention it only when relevant, never say you are tracking them):\n"
                           + act)
        return "\n".join(out)

    # ================================================================ tương tác với nhân vật
    def _pet_event(self, kind: str, **kw):
        """Nhân vật nổi báo: được xoa đầu / bị chọc / bị chọc liên tục."""
        if kind == "pat":
            self.stats.pat()
            self.pet.react("pat", 2.2)
            if kw.get("say", True):
                self.pet.say(self._line("pat"), 3.5)
        elif kind == "poke":
            self.stats.change(mood=-0.5)
            self.pet.react("poke", 1.2)
            self.pet.say(self._line("poke"), 2.5)
        elif kind == "annoyed":
            self.stats.annoy()
            self.pet.react("poke", 2.0)
            self.pet.say(self._line("annoyed"), 3.5)
        self._refresh_companion(stats=True)

    def _feed(self, food_id: str):
        ok, msg = self.stats.feed(food_id, self.cfg.assistant_likes or "")
        if ok:
            self.pet.react("eat", 3.0)
            for sp in self.sprites:
                sp.play("eat", 3.0)
        else:
            self.pet.react("sad" if "lạ" in msg else "idle", 1.5)
        if self.pet.visible:
            self.root.after(1800 if ok else 0, lambda: self.pet.say(msg, 4.0))
        self._comp_say(msg)
        self._refresh_companion(stats=True)

    def _pat(self):
        self.stats.pat()
        msg = self._line("pat")
        self.pet.react("pat", 2.2)
        for sp in self.sprites:
            sp.play("pat", 2.2)
        if self.pet.visible:
            self.pet.say(msg, 3.0)
        self._comp_say(msg)
        self._refresh_companion(stats=True)

    def _play(self):
        if self.stats.get("energy") < 10:
            msg = "Mệt quá… cho mình nghỉ chút rồi chơi nha."
            self.pet.react("yawn", 2.5)
        else:
            self.stats.play()
            msg = self._line("play")
            self.pet.react("dance", 4.0)
            for sp in self.sprites:
                sp.play("dance", 4.0)
        if self.pet.visible:
            self.pet.say(msg, 3.5)
        self._comp_say(msg)
        self._refresh_companion(stats=True)

    def _comp_say(self, text: str):
        w = self.comp_widgets.get("say")
        if w is not None and w.winfo_exists():
            w.configure(text=text)

    def _feed_menu(self, widget=None, x=None, y=None):
        m = tk.Menu(self.root, tearoff=0)
        likes = self.cfg.assistant_likes or ""
        farm = getattr(self, "farm", None)
        if farm is not None and farm.dishes:
            import games
            for did, n in farm.dishes.items():
                m.add_command(label=f"{games.RECIPES[did][0]} ×{n}  (nhà trồng)",
                              command=lambda did=did: self._feed_dish(did))
            m.add_separator()
        for fid, (name, full, _mood, _en) in FOODS.items():
            fav = "  ♥" if self.stats.favorite(fid, likes) else ""
            m.add_command(label=f"{name}{fav}", command=lambda f=fid: self._feed(f))
        if x is None and widget is not None:
            x, y = widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height()
        m.tk_popup(int(x or 0), int(y or 0))

    # ================================================================ tập trung
    def _focus_apply_cfg(self):
        c = self.cfg
        self.focus.configure(c.focus_minutes, c.short_break_minutes, c.long_break_minutes, c.focus_auto_break)

    def _focus_start(self):
        self._read_from_ui(silent=True)
        self._focus_apply_cfg()
        label = ""
        v = self.comp_widgets.get("focus_label")
        if v is not None:
            label = v.get().strip()
        self.focus.start_focus(label)
        self.pet.focus_mode = True
        msg = self._line("focus_start", m=self.focus.focus_min)
        if self.pet.visible:
            self.pet.say(msg, 4.0)
        self._comp_say(msg)
        self.log(f"◷ Bắt đầu tập trung {self.focus.focus_min} phút" + (f": {label}" if label else ""))
        self._refresh_companion()

    def _focus_pause(self):
        if self.focus.paused:
            self.focus.resume()
        else:
            self.focus.pause()
        self._refresh_companion()

    def _focus_skip(self):
        ev = self.focus.skip()
        if ev == "skipped_focus":
            self.pet.focus_mode = False
        self._refresh_companion()

    def _focus_stop(self):
        self.focus.stop()
        self.pet.focus_mode = False
        self._refresh_companion()

    def _focus_tick(self):
        """Gọi mỗi giây từ App._tick."""
        ev = self.focus.tick()
        name = self.cfg.assistant_name or "Fishyu"
        if ev == "focus_done":
            self.pet.focus_mode = False
            self.stats.on_focus_done(self.focus.focus_min)
            self.activity.took_break()
            msg = self._line("focus_done")
            nxt = (f"Nghỉ {self.focus.long_min if self.focus.phase == 'long' else self.focus.short_min} phút nha."
                   if self.focus.phase != "idle" else "")
            self.pet.react("cheer", 5.0)
            if self.pet.visible:
                self.pet.say(f"{msg} {nxt}".strip(), 6.0)
            self.notifier.notify("success", f"{name}: xong một lượt tập trung!", f"{msg} {nxt}".strip(),
                                 actions=[("Bỏ nghỉ, làm tiếp", self._focus_start)], key="focus", force=True)
            self.log(f"◷ Xong lượt tập trung ({self.stats.today().get('pomodoros', 0)} lượt hôm nay)")
        elif ev == "break_done":
            msg = self._line("break_done")
            self.pet.react("wave", 3.0)
            if self.pet.visible:
                self.pet.say(msg, 6.0)
            self.notifier.notify("info", f"{name}: hết giờ nghỉ", msg,
                                 actions=[(f"Tập trung {self.cfg.focus_minutes} phút", self._focus_start)],
                                 key="focus", timeout=None, force=True)
        if self.page == "companion":
            self._refresh_companion(timer_only=ev is None)

    # ================================================================ trang Đồng hành
    def _page_companion(self, page):
        name = self.cfg.assistant_name or "Fishyu"

        def right(h):
            ttk.Button(h, text="Hỏi thăm thử ngay", style="Ghost.TButton",
                       command=lambda: self._start_checkin(force=True)).pack(side="right")
        self._header(page, "Đồng hành", f"Chăm sóc {name}, cùng tập trung, và để {name} để ý giúp bạn: nhắc nghỉ, "
                     "uống nước, hỏi thăm lúc cần. Chỉ ghi tên cửa sổ và thời gian, lưu trên máy này.", right)
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body
        body.columnconfigure(0, weight=1, uniform="comp")
        body.columnconfigure(1, weight=1, uniform="comp")
        c, th = self.theme.c, self.theme
        W = self.comp_widgets = {}
        W["sf"] = sf

        def wrap(label, parent, pad=12):
            parent.bind("<Configure>", lambda e: label.configure(wraplength=max(120, e.width - pad)), add="+")

        # ---- nhân vật + chỉ số
        pc = card(body, th)
        pc.outer.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 12))
        top = ttk.Frame(pc, style="Card.TFrame")
        top.pack(fill="x")
        sp = Sprite(top, self.gallery, 130, c["surface"])
        sp.label.pack(side="left", padx=(0, 14))
        self.sprites.append(sp)
        W["sprite"] = sp
        sp.label.bind("<Button-1>", lambda e: self._pat())
        info = ttk.Frame(top, style="Card.TFrame")
        info.pack(side="left", fill="both", expand=True)
        ttk.Label(info, text=name, style="CardH2.TLabel").pack(anchor="w")
        W["relation"] = ttk.Label(info, text="", style="CardMuted.TLabel")
        W["relation"].pack(anchor="w")
        W["say"] = ttk.Label(info, text="Bấm vào mình để xoa đầu nè!", style="Card.TLabel", wraplength=230,
                             justify="left")
        W["say"].pack(anchor="w", pady=(8, 0))
        W["relation"].configure(wraplength=220, justify="left")
        wrap(W["relation"], info)
        wrap(W["say"], info)
        bars = ttk.Frame(pc, style="Card.TFrame")
        bars.pack(fill="x", pady=(12, 0))
        bars.columnconfigure(1, weight=1)
        W["bars"] = {}
        for i, k in enumerate(("mood", "energy", "fullness", "affection")):
            ttk.Label(bars, text=LABEL[k], style="Card.TLabel").grid(row=i, column=0, sticky="w", pady=3)
            cv = tk.Canvas(bars, height=10, bg=c["surface"], highlightthickness=0, bd=0)
            cv.grid(row=i, column=1, sticky="ew", padx=10)
            val = ttk.Label(bars, text="", style="CardMuted.TLabel", width=4)
            val.grid(row=i, column=2, sticky="e")
            cv.bind("<Configure>", lambda e: self._refresh_companion(stats=True))
            W["bars"][k] = (cv, val)
        acts = ttk.Frame(pc, style="Card.TFrame")
        acts.pack(fill="x", pady=(12, 0))
        feed = ttk.Button(acts, text="Cho ăn ▾", style="Accent.TButton")
        feed.configure(command=lambda b=feed: self._feed_menu(b))
        feed.pack(side="left")
        ttk.Button(acts, text="Xoa đầu", command=self._pat).pack(side="left", padx=6)
        ttk.Button(acts, text="Chơi cùng", command=self._play).pack(side="left")
        W["today"] = ttk.Label(pc, text="", style="CardMuted.TLabel", wraplength=380, justify="left")
        W["today"].pack(anchor="w", pady=(10, 0))
        wrap(W["today"], pc, 36)

        # ---- tập trung
        fc = card(body, th)
        fc.outer.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 12))
        ttk.Label(fc, text="Tập trung (Pomodoro)", style="CardH2.TLabel").pack(anchor="w")
        W["phase"] = ttk.Label(fc, text="", style="CardMuted.TLabel")
        W["phase"].pack(anchor="w")
        W["timer"] = tk.Label(fc, text="25:00", bg=c["surface"], fg=c["text"], font=(th.family, 38, "bold"))
        W["timer"].pack(anchor="w", pady=(4, 0))
        W["fbar"] = tk.Canvas(fc, height=8, bg=c["surface"], highlightthickness=0, bd=0)
        W["fbar"].pack(fill="x", pady=(2, 8))
        W["fbar"].bind("<Configure>", lambda e: self._refresh_companion())
        row = ttk.Frame(fc, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Đang làm:", style="Card.TLabel").pack(side="left")
        W["focus_label"] = tk.StringVar()
        ttk.Entry(row, textvariable=W["focus_label"]).pack(side="left", fill="x", expand=True, padx=(8, 0))
        btns = ttk.Frame(fc, style="Card.TFrame")
        btns.pack(fill="x", pady=(10, 0))
        W["b_start"] = ttk.Button(btns, text="▶  Bắt đầu tập trung", style="Accent.TButton", command=self._focus_start)
        W["b_pause"] = ttk.Button(btns, text="⏸  Tạm dừng", command=self._focus_pause)
        W["b_skip"] = ttk.Button(btns, text="Bỏ qua", style="Ghost.TButton", command=self._focus_skip)
        W["b_stop"] = ttk.Button(btns, text="Dừng", style="Ghost.TButton", command=self._focus_stop)
        W["focus_today"] = ttk.Label(fc, text="", style="CardMuted.TLabel")
        W["focus_today"].pack(anchor="w", pady=(10, 0))
        note = ttk.Label(fc, text=f"Trong lúc tập trung, {name} không làm phiền và ngồi làm cùng bạn.",
                         style="CardMuted.TLabel", wraplength=380, justify="left")
        note.pack(anchor="w", pady=(4, 0))
        wrap(note, fc, 36)

        # ---- góc vui chơi
        gc = card(body, th)
        gc.outer.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(0, 12))
        ttk.Label(gc, text="Góc vui chơi", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(gc, text=f"Chơi với {name} để thân thiết hơn; trồng rau nấu món ngon cho {name} ăn.",
                  style="CardMuted.TLabel", wraplength=360, justify="left").pack(anchor="w", pady=(2, 8))
        grid = ttk.Frame(gc, style="Card.TFrame")
        grid.pack(fill="x")
        for i, (label, cmd) in enumerate((("Nông trại", self._open_farm), ("Tâng bóng", self._open_ball),
                                          ("Oẳn tù tì", self._open_rps), ("Cờ ca-rô", self._open_caro))):
            grid.columnconfigure(i % 2, weight=1)
            ttk.Button(grid, text=label, style="Accent.TButton" if i == 0 else "TButton", command=cmd
                       ).grid(row=i // 2, column=i % 2, sticky="ew", padx=(0 if i % 2 == 0 else 6, 0), pady=3)
        W["farm"] = ttk.Label(gc, text="", style="CardMuted.TLabel", wraplength=360, justify="left")
        W["farm"].pack(anchor="w", pady=(8, 0))
        wrap(W["farm"], gc, 36)

        # ---- hôm nay bạn làm gì
        ac = card(body, th)
        ac.outer.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(8, 0), pady=(0, 12))
        head = ttk.Frame(ac, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Button(head, text="Xoá dữ liệu", style="Ghost.TButton", command=self._clear_activity).pack(side="right")
        ttk.Label(head, text="Hôm nay bạn dùng máy", style="CardH2.TLabel").pack(side="left")
        W["act_total"] = ttk.Label(ac, text="", style="CardMuted.TLabel")
        W["act_total"].pack(anchor="w")
        W["act_rows"] = ttk.Frame(ac, style="Card.TFrame")
        W["act_rows"].pack(fill="x", pady=(8, 0))
        W["act_rows"].columnconfigure(1, weight=1)

        # ---- nhắc nhở & hỏi thăm
        rc = card(body, th)
        rc.outer.grid(row=2, column=0, sticky="nsew", padx=(0, 8), pady=(0, 12))
        rc.columnconfigure(1, weight=1)
        ttk.Label(rc, text="Nhắc nhở & hỏi thăm", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        self._check(rc, 1, "Bật người bạn đồng hành", "companion_enabled")
        ttk.Label(rc, text="AI hỏi thăm", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=(8, 0))
        v = tk.StringVar(value=compmod.CHECKIN_LABEL.get(self.cfg.checkin_level, compmod.CHECKIN_LABEL["normal"]))
        cb = ttk.Combobox(rc, textvariable=v, values=list(compmod.CHECKIN_LABEL.values()), state="readonly", width=22)
        cb.grid(row=2, column=1, columnspan=3, sticky="w", pady=(8, 0), padx=(10, 0))
        v.trace_add("write", lambda *_: self._set_checkin(v.get()))
        r = 3
        for label, key in (("Nhắc nghỉ giải lao", "remind_break"), ("Nhắc uống nước", "remind_water"),
                           ("Nhắc đi ngủ khi đã khuya", "remind_sleep")):
            self._check(rc, r, label, key)
            r += 1
        self._spin(rc, r, 0, "Nhắc nghỉ sau (phút)", "break_every", 15, 240, 5)
        r += 1
        ttk.Separator(rc).grid(row=r, column=0, columnspan=4, sticky="ew", pady=(12, 4))
        r += 1
        self._check(rc, r, "Để ý cửa sổ bạn đang dùng", "activity_enabled")
        self._check(rc, r + 1, "Cho AI biết tên cửa sổ", "activity_share_titles")
        hint = ttk.Label(rc, text="Chỉ ghi tên cửa sổ + thời gian, lưu trên máy này 14 ngày; không chụp màn hình, "
                                  "không ghi phím. Tắt ô thứ hai thì AI chỉ biết tên chương trình (Excel, Chrome…).",
                         style="CardMuted.TLabel", wraplength=360, justify="left")
        hint.grid(row=r + 2, column=0, columnspan=4, sticky="w", pady=(2, 0))
        wrap(hint, rc, 36)
        r += 3
        ttk.Separator(rc).grid(row=r, column=0, columnspan=4, sticky="ew", pady=(12, 4))
        r += 1
        self._spin(rc, r, 0, "Tập trung (phút)", "focus_minutes", 5, 120, 5)
        self._spin(rc, r + 1, 0, "Nghỉ ngắn (phút)", "short_break_minutes", 1, 30, 1)
        self._spin(rc, r + 2, 0, "Nghỉ dài (phút)", "long_break_minutes", 5, 60, 5)
        self._check(rc, r + 3, "Hết lượt tập trung thì tự đếm giờ nghỉ", "focus_auto_break")
        self.root.after(200, lambda: self._refresh_companion(full=True))

    def _set_checkin(self, label: str):
        level = next((k for k, v in compmod.CHECKIN_LABEL.items() if v == label), "normal")
        self.cfg.checkin_level = level
        self.cfg.save()

    def _clear_activity(self):
        if messagebox.askyesno("Xoá dữ liệu", "Xoá toàn bộ dữ liệu thời gian dùng máy đã ghi?"):
            self.activity.clear()
            self._refresh_companion(full=True)

    # ---------------------------------------------------------------- vẽ lại
    def _refresh_companion(self, stats: bool = False, full: bool = False, timer_only: bool = False):
        W = getattr(self, "comp_widgets", {})
        if not W or not W.get("timer") or not W["timer"].winfo_exists():
            return
        c = self.theme.c
        f = self.focus
        # bộ hẹn giờ
        W["timer"].configure(text=f.text(), fg=c["accent"] if f.phase == "focus" else
                             (c["success"] if f.phase in ("short", "long") else c["text"]))
        phase = PHASE_LABEL.get(f.phase, "")
        if f.paused:
            phase += " · tạm dừng"
        if f.phase == "focus" and f.label:
            phase += f" — {f.label}"
        W["phase"].configure(text=phase)
        self._bar(W["fbar"], f.progress() if f.active else 0.0, c["accent"] if f.phase == "focus" else c["success"])
        if timer_only:
            return
        for b in ("b_start", "b_pause", "b_skip", "b_stop"):
            W[b].pack_forget()
        if f.active:
            W["b_pause"].configure(text="▶  Tiếp tục" if f.paused else "⏸  Tạm dừng")
            W["b_pause"].pack(side="left")
            W["b_skip"].pack(side="left", padx=6)
            W["b_stop"].pack(side="left")
        else:
            W["b_start"].configure(text=f"▶  Bắt đầu tập trung {self.cfg.focus_minutes} phút")
            W["b_start"].pack(side="left")
        td = self.stats.today()
        dots = "●" * (f.count % f.every) + "○" * (f.every - f.count % f.every)
        W["focus_today"].configure(text=f"Hôm nay: {int(td.get('pomodoros', 0))} lượt · "
                                        f"{int(td.get('focus_min', 0))} phút tập trung   {dots}")
        # chỉ số
        for k, (cv, lab) in W["bars"].items():
            v = self.stats.get(k)
            self._bar(cv, v / 100, c[STAT_COLORS[k]])
            lab.configure(text=f"{v:.0f}")
        W["relation"].configure(text=f"{self.stats.relation()} · {len(self.stats.days)} ngày bên nhau · "
                                     f"đang {self.stats.mood_word()}")
        W["today"].configure(text=f"Hôm nay: xoa đầu {int(td.get('pats', 0))} · cho ăn {int(td.get('feeds', 0))} · "
                                  f"chơi {int(td.get('games', 0))} · trò chuyện {int(td.get('chats', 0))} · "
                                  f"việc xong {int(td.get('tasks_done', 0))}")
        if W.get("farm") is not None and hasattr(self, "farm"):
            fm = self.farm
            growing = sum(1 for p in fm.plots if p)
            dishes = sum(fm.dishes.values())
            parts = [f"Ruộng: {fm.ready_count()} ô chín / {growing} ô đang trồng"]
            if dishes:
                parts.append(f"{dishes} món nhà trồng đang chờ")
            best = self.stats.meta.get("ball_best", 0)
            if best:
                parts.append(f"kỷ lục tâng bóng {best}")
            W["farm"].configure(text=" · ".join(parts))
        if stats and not full:
            return
        # hoạt động hôm nay
        rows = W["act_rows"]
        for w in rows.winfo_children():
            w.destroy()
        if not self.cfg.activity_enabled:
            W["act_total"].configure(text="Đang tắt theo dõi — bật ở ô bên cạnh nếu muốn mình để ý giúp.")
            return
        top = self.activity.top_apps(n=7)
        total = self.activity.today_active()
        W["act_total"].configure(text=(f"Tổng {activitymod.fmt_minutes(total)} — từ "
                                       f"{self.activity.days.get(dt.date.today().isoformat(), {}).get('first', '?')}"
                                       if total >= 60 else "Chưa có dữ liệu hôm nay (chỉ ghi trên Windows)."))
        mx = max((s for _n, s, _t in top), default=1) or 1
        for i, (n, sec, title) in enumerate(top):
            ttk.Label(rows, text=n, style="Card.TLabel", width=12).grid(row=i * 2, column=0, sticky="w", pady=(4, 0))
            cv = tk.Canvas(rows, height=8, bg=c["surface"], highlightthickness=0, bd=0)
            cv.grid(row=i * 2, column=1, sticky="ew", padx=8, pady=(4, 0))
            cv.bind("<Configure>", lambda e, cv=cv, r=sec / mx: self._bar(cv, r, c["info"]))
            ttk.Label(rows, text=activitymod.fmt_minutes(sec), style="CardMuted.TLabel").grid(
                row=i * 2, column=2, sticky="e", pady=(4, 0))
            if title and self.cfg.activity_share_titles:
                ttk.Label(rows, text=title[:60], style="CardMuted.TLabel").grid(row=i * 2 + 1, column=0, columnspan=3,
                                                                              sticky="w")

    def _bar(self, cv: tk.Canvas, ratio: float, color: str):
        try:
            w, h = max(10, cv.winfo_width()), int(cv.cget("height"))
        except tk.TclError:
            return
        cv.delete("all")
        c = self.theme.c
        r = h // 2
        cv.create_rectangle(r, 0, w - r, h, fill=c["surface2"], outline="")
        cv.create_oval(0, 0, h, h, fill=c["surface2"], outline="")
        cv.create_oval(w - h, 0, w, h, fill=c["surface2"], outline="")
        fw = max(0, min(w, int(w * max(0.0, min(1.0, ratio)))))
        if fw >= h:
            cv.create_rectangle(r, 0, fw - r, h, fill=color, outline="")
            cv.create_oval(0, 0, h, h, fill=color, outline="")
            cv.create_oval(fw - h, 0, fw, h, fill=color, outline="")
        elif fw > 0:
            cv.create_oval(0, 0, h, h, fill=color, outline="")

    def _pet_idle_act(self):
        """Nhân vật nổi rảnh rỗi: làm gì tuỳ chỉ số."""
        import random
        e, m, r = self.stats.get("energy"), self.stats.get("mood"), random.random()
        needs = self.stats.needs()
        if "tired" in needs or (e < 35 and r < 0.6):
            self.pet.react("yawn", 2.0)
        elif "hungry" in needs and r < 0.5:
            self.pet.react("sad", 2.5)
        elif m > 75 and r < 0.3:
            self.pet.react("dance", 3.0)
        elif r < 0.45:
            self.pet.react("stretch", 2.0)
        elif r < 0.55 and self.cfg.companion_enabled and time.time() - self.stats.meta.get("idle_say", 0) > 900:
            self.stats.meta["idle_say"] = time.time()
            self.pet.say(self._line("idle"), 5.0)
