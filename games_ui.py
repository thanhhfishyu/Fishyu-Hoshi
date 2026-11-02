"""Cửa sổ mini game: Nông trại, Tâng bóng, Oẳn tù tì, Cờ ca-rô (luật chơi ở games.py)."""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

import games
from sprite import Sprite
from theme import card

LEVELS = {"Dễ": "de", "Vừa": "vua", "Khó": "kho"}


class GamesMixin:
    """Gộp vào App. Dùng self.theme, self.gallery, self.stats, self.pet, self.cfg…"""

    def _init_games(self):
        self.farm = games.Farm()
        self.game_wins: dict[str, tk.Toplevel] = {}

    # ---------------------------------------------------------------- tiện ích chung
    def _game_window(self, key: str, title: str, size: str):
        old = self.game_wins.get(key)
        if old is not None and old.winfo_exists():
            old.deiconify()
            old.lift()
            old.focus_force()
            return None
        c = self.theme.c
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=c["bg"])
        win.geometry(size)
        win.resizable(False, False)
        self.game_wins[key] = win
        if hasattr(self, "_guard_keys"):
            self._guard_keys(win)
        win.bind("<Escape>", lambda e: win.destroy())
        return win

    def _game_say(self, sprite: Sprite | None, state: str, text: str, label: tk.Widget | None = None,
                  pet: bool = True):
        if sprite is not None and sprite.label.winfo_exists():
            sprite.play(state, 2.5)
        if label is not None and label.winfo_exists():
            label.configure(text=text)
        if pet and self.pet.visible:
            self.pet.react(state, 2.5)
            self.pet.say(text, 4.0)

    def _game_reward(self, game: str, outcome: str, score: int = 0):
        self.stats.on_game(game, outcome, score)
        if hasattr(self, "_refresh_companion"):
            self._refresh_companion(stats=True)

    def _name(self) -> str:
        return self.cfg.assistant_name or "Fishyu"

    # ================================================================ nông trại
    def _open_farm(self):
        win = self._game_window("farm", f"Nông trại của {self._name()}", "860x560")
        if win is None:
            return
        th, c = self.theme, self.theme.c
        outer = ttk.Frame(win, padding=16)
        outer.pack(fill="both", expand=True)
        head = ttk.Frame(outer)
        head.pack(fill="x")
        tk.Label(head, image=self.gallery.avatar(40), bg=c["bg"], bd=0).pack(side="left", padx=(0, 10))
        ttk.Label(head, text="Nông trại", style="H1.TLabel").pack(side="left")
        ttk.Label(head, text="   Gieo hạt → tưới nước → thu hoạch → vào bếp nấu món cho "
                             f"{self._name()} ăn. Cây lớn cả lúc bạn tắt app.", style="Muted.TLabel"
                  ).pack(side="left", padx=(8, 0))
        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(12, 0))
        cv = tk.Canvas(body, width=520, height=440, bg=c["surface"], highlightthickness=1,
                       highlightbackground=c["border"], bd=0)
        cv.pack(side="left")
        side = card(body, th, padding=12)
        side.outer.pack(side="left", fill="both", expand=True, padx=(12, 0))
        st = {"cv": cv, "side": side, "floats": []}
        cv.bind("<Button-1>", lambda e: self._farm_click(st, e))
        self._farm_side(st)
        self._farm_tick(st, win)

    def _plot_box(self, i: int) -> tuple[int, int, int, int]:
        col, row = i % 3, i // 3
        x0, y0 = 14 + col * 168, 14 + row * 212
        return x0, y0, x0 + 156, y0 + 198

    def _farm_draw(self, st):
        cv, c, farm = st["cv"], self.theme.c, self.farm
        cv.delete("plot")
        now = time.time()
        for i in range(games.PLOTS):
            x0, y0, x1, y1 = self._plot_box(i)
            soil_top = y0 + 86
            cv.create_rectangle(x0, soil_top, x1, y1 - 34, fill="#a8723f", outline="#7a4f28", width=2, tags="plot")
            for k in range(4):
                yy = soil_top + 14 + k * 20
                cv.create_line(x0 + 10, yy, x1 - 10, yy, fill="#8f5f33", width=2, tags="plot")
            p = farm.plots[i]
            cx = (x0 + x1) // 2
            if not p:
                cv.create_text(cx, soil_top - 30, text="+ Gieo hạt", fill=c["muted"], font=self.theme.fonts["bold"],
                               tags="plot")
                cv.create_text(cx, y1 - 16, text="Ô trống", fill=c["faint"], font=self.theme.fonts["small"], tags="plot")
                continue
            name, _mins, color = games.CROPS[p["crop"]]
            prog = farm.progress(i, now)
            ready = prog >= 1
            base = soil_top + 6
            h = 14 + 54 * prog
            for dx in (-34, 0, 34):       # ba khóm cây
                sx = cx + dx
                cv.create_line(sx, base, sx, base - h, fill="#3f8f3a", width=3, tags="plot")
                lw = 6 + 12 * prog
                cv.create_oval(sx - lw, base - h * 0.6 - 5, sx, base - h * 0.6 + 5, fill="#5fbf55", outline="", tags="plot")
                cv.create_oval(sx, base - h * 0.75 - 5, sx + lw, base - h * 0.75 + 5, fill="#5fbf55", outline="", tags="plot")
                if prog > 0.55:
                    r = 3 + 7 * min(1.0, (prog - 0.55) / 0.45)
                    cv.create_oval(sx - r, base - h - r, sx + r, base - h + r, fill=color, outline="#ffffff",
                                   tags="plot")
            if ready:
                for k, (sx, sy) in enumerate(((x0 + 18, y0 + 14), (x1 - 20, y0 + 26), (cx, y0 + 6))):
                    self._star(cv, sx, sy, 7 + 2 * (k % 2), "#ffcc33")
                status, col = "Thu hoạch!", c["accent"]
            else:
                left = int(farm.remaining(i, now) + 59) // 60
                status, col = (f"còn {left} phút" + (" · đã tưới" if p.get("watered") else "")), c["muted"]
            if p.get("watered") and not ready:
                cv.create_oval(x1 - 24, soil_top + 6, x1 - 12, soil_top + 22, fill="#4aa3ff", outline="", tags="plot")
                cv.create_polygon(x1 - 24, soil_top + 12, x1 - 18, soil_top - 2, x1 - 12, soil_top + 12,
                                  fill="#4aa3ff", outline="", tags="plot")
            cv.create_text(cx, y1 - 26, text=name, fill=c["text"], font=self.theme.fonts["bold"], tags="plot")
            cv.create_text(cx, y1 - 9, text=status, fill=col, font=self.theme.fonts["small"], tags="plot")
            # thanh tiến độ
            cv.create_rectangle(x0 + 10, y1 - 40, x1 - 10, y1 - 36, fill=c["surface2"], outline="", tags="plot")
            cv.create_rectangle(x0 + 10, y1 - 40, x0 + 10 + (x1 - x0 - 20) * prog, y1 - 36,
                                fill=c["success"] if ready else c["accent"], outline="", tags="plot")

    @staticmethod
    def _star(cv, x, y, r, color):
        import math
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts += [x + math.cos(a) * rr, y + math.sin(a) * rr]
        cv.create_polygon(*pts, fill=color, outline="", tags="plot")

    def _farm_tick(self, st, win):
        if not win.winfo_exists():
            return
        self._farm_draw(st)
        # chữ "+2 Lúa" bay lên rồi mờ dần
        cv = st["cv"]
        keep = []
        for item, n in st["floats"]:
            if n <= 0:
                cv.delete(item)
                continue
            cv.move(item, 0, -2)
            keep.append((item, n - 1))
        st["floats"] = keep
        win.after(60 if keep else 1000, lambda: self._farm_tick(st, win))

    def _farm_click(self, st, e):
        for i in range(games.PLOTS):
            x0, y0, x1, y1 = self._plot_box(i)
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                break
        else:
            return
        farm, cv = self.farm, st["cv"]
        m = tk.Menu(self.root, tearoff=0)
        p = farm.plots[i]
        if not p:
            for cid, (name, mins, _col) in games.CROPS.items():
                m.add_command(label=f"Gieo {name} ({mins} phút)",
                              command=lambda cid=cid: (farm.plant(i, cid), self._farm_draw(st)))
        elif farm.ready(i):
            crop, qty = farm.harvest(i)
            x0, y0, x1, _y1 = self._plot_box(i)
            item = cv.create_text((x0 + x1) // 2, y0 + 40, text=f"+{qty} {games.CROPS[crop][0]}",
                                  fill=self.theme.c["success"], font=(self.theme.family, 15, "bold"))
            st["floats"].append((item, 22))
            self.stats._bond("farm", 0.3)
            self.stats.save(force=False)
            self._farm_side(st)
            self._farm_draw(st)
            if self.pet.visible and farm.harvests % 3 == 1:
                self.pet.react("happy", 2.0)
                self.pet.say(f"Thu hoạch {games.CROPS[crop][0].lower()} rồi! Nấu gì cho mình ăn đi~", 4.0)
            return
        else:
            if not p.get("watered"):
                m.add_command(label="Tưới nước (lớn nhanh hơn 30%)",
                              command=lambda: (farm.water(i), self._farm_draw(st)))
            m.add_command(label="Nhổ bỏ cây này", command=lambda: (farm.clear(i), self._farm_draw(st)))
        m.tk_popup(e.x_root, e.y_root)

    def _farm_side(self, st):
        side, farm = st["side"], self.farm
        for w in side.winfo_children():
            w.destroy()
        ttk.Label(side, text="Kho", style="CardH2.TLabel").pack(anchor="w")
        items = ", ".join(f"{games.CROPS[k][0]} ×{n}" for k, n in farm.items.items()) or "Trống — thu hoạch để có đồ"
        ttk.Label(side, text=items, style="CardMuted.TLabel", wraplength=280, justify="left").pack(anchor="w",
                                                                                              pady=(2, 10))
        ttk.Label(side, text="Bếp", style="CardH2.TLabel").pack(anchor="w")
        for did, (name, need, _eff) in games.RECIPES.items():
            row = ttk.Frame(side, style="Card.TFrame")
            row.pack(fill="x", pady=2)
            ok = farm.can_cook(did)
            b = ttk.Button(row, text="Nấu", width=5, style="Accent.TButton" if ok else "TButton",
                           command=lambda did=did: (farm.cook(did), self._farm_side(st)))
            b.pack(side="right")
            if not ok:
                b.state(["disabled"])
            req = " + ".join(f"{n} {games.CROPS[k][0].lower()}" for k, n in need.items())
            ttk.Label(row, text=f"{name}\n{req}", style="Card.TLabel" if ok else "CardMuted.TLabel",
                      justify="left").pack(side="left")
        ttk.Label(side, text="Món đã nấu", style="CardH2.TLabel").pack(anchor="w", pady=(12, 0))
        if not farm.dishes:
            ttk.Label(side, text="Chưa có món nào.", style="CardMuted.TLabel").pack(anchor="w")
        for did, n in farm.dishes.items():
            row = ttk.Frame(side, style="Card.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Button(row, text="Cho ăn", command=lambda did=did: (self._feed_dish(did), self._farm_side(st))
                       ).pack(side="right")
            ttk.Label(row, text=f"{games.RECIPES[did][0]} ×{n}", style="Card.TLabel").pack(side="left")

    def _feed_dish(self, dish: str):
        if not self.farm.take_dish(dish):
            return
        name, _need, (full, mood, energy) = games.RECIPES[dish]
        ok, msg = self.stats.feed_dish(name, full, mood, energy, self.cfg.assistant_likes or "")
        if not ok:
            self.farm.dishes[dish] = self.farm.dishes.get(dish, 0) + 1   # chưa ăn được thì cất lại
            self.farm.save()
        self.pet.react("eat" if ok else "idle", 3.0)
        for sp in self.sprites:
            sp.play("eat" if ok else "idle", 3.0)
        if self.pet.visible:
            self.root.after(1500, lambda: self.pet.say(msg, 4.5))
        if hasattr(self, "_comp_say"):
            self._comp_say(msg)
        if hasattr(self, "_refresh_companion"):
            self._refresh_companion(stats=True)

    # ================================================================ tâng bóng
    def _open_ball(self):
        win = self._game_window("ball", f"Tâng bóng cùng {self._name()}", "460x690")
        if win is None:
            return
        c = self.theme.c
        outer = ttk.Frame(win, padding=12)
        outer.pack(fill="both", expand=True)
        top = ttk.Frame(outer)
        top.pack(fill="x")
        lbl = ttk.Label(top, text="Điểm: 0", style="H1.TLabel")
        lbl.pack(side="left")
        best = ttk.Label(top, text=f"Kỷ lục: {self.stats.meta.get('ball_best', 0)}", style="Muted.TLabel")
        best.pack(side="right")
        g = games.BallGame()
        cv = tk.Canvas(outer, width=g.w, height=g.h, bg="#dff1ff", highlightthickness=1,
                       highlightbackground=c["border"], bd=0, cursor="none")
        cv.pack(pady=(8, 0))
        ttk.Label(outer, text="Rê chuột để nhân vật đỡ bóng bằng đầu. Bấm vào khung để bắt đầu.", style="Muted.TLabel"
                  ).pack(pady=(6, 0))
        imgs = {s: self.gallery.frames(s, 100)[0] for s in ("idle", "happy", "sad")}
        st = {"g": g, "running": False, "last": 0.0, "pose": "idle", "pose_until": 0.0, "frame": 0}
        cv.create_rectangle(0, g.h - 10, g.w, g.h, fill="#9ad18b", outline="", tags="ground")
        char = cv.create_image(g.px, g.h - 8, image=imgs["idle"][0], anchor="s")
        ball = cv.create_oval(0, 0, 0, 0, fill="#ff7a59", outline="#ffffff", width=3)
        shine = cv.create_oval(0, 0, 0, 0, fill="#ffd3c4", outline="")
        msg = cv.create_text(g.w / 2, g.h * 0.42, text="Bấm để bắt đầu", font=(self.theme.family, 18, "bold"),
                             fill="#2b3a55", justify="center")

        def draw():
            cv.coords(ball, g.x - g.r, g.y - g.r, g.x + g.r, g.y + g.r)
            cv.coords(shine, g.x - g.r * 0.55, g.y - g.r * 0.6, g.x - g.r * 0.1, g.y - g.r * 0.15)
            pose = st["pose"] if time.time() < st["pose_until"] else ("sad" if g.over else "idle")
            frames = imgs[pose]
            st["frame"] = (st["frame"] + 1) % (len(frames) * 3)
            cv.itemconfigure(char, image=frames[st["frame"] // 3 % len(frames)])
            cv.coords(char, g.px, g.h - 8)

        def loop():
            if not win.winfo_exists() or not st["running"]:
                return
            now = time.time()
            dt = min(0.033, now - st["last"])
            st["last"] = now
            for _ in range(2):                       # 2 bước nhỏ cho va chạm chính xác
                if g.step(dt / 2):
                    lbl.configure(text=f"Điểm: {g.score}")
                    st["pose"], st["pose_until"] = "happy", now + 0.35
            draw()
            if g.over:
                st["running"] = False
                over()
                return
            win.after(15, loop)

        def over():
            rating = games.ball_rating(g.score)
            record = g.score > self.stats.meta.get("ball_best", 0)
            if g.score > 0:
                self._game_reward("ball", "play", g.score)
            best.configure(text=f"Kỷ lục: {self.stats.meta.get('ball_best', 0)}")
            cv.itemconfigure(msg, text=f"{g.score} lần — {rating}" + ("\nKỷ lục mới!" if record else "") +
                             "\nBấm để chơi lại", state="normal")
            say = (f"Kỷ lục mới {g.score} lần! Mình với bạn ăn ý ghê!" if record else
                   f"Tâng được {g.score} lần, {rating.lower()}")
            self._game_say(None, "cheer" if record else ("happy" if g.score >= 5 else "sad"), say)

        def start(_e=None):
            if st["running"]:
                return
            g.reset()
            lbl.configure(text="Điểm: 0")
            cv.itemconfigure(msg, state="hidden")
            st["running"], st["last"] = True, time.time()
            loop()

        cv.bind("<Motion>", lambda e: (g.move_paddle(e.x), None if st["running"] else draw()))
        cv.bind("<Button-1>", start)
        win.bind("<Left>", lambda e: g.move_paddle(g.px - 30))
        win.bind("<Right>", lambda e: g.move_paddle(g.px + 30))
        win.bind("<space>", start)
        draw()

    # ================================================================ oẳn tù tì
    def _open_rps(self):
        win = self._game_window("rps", f"Oẳn tù tì với {self._name()}", "520x560")
        if win is None:
            return
        th, c = self.theme, self.theme.c
        outer = ttk.Frame(win, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Oẳn tù tì — ai thắng 3 ván trước", style="H1.TLabel").pack(anchor="w")
        mid = card(outer, th, padding=12)
        mid.outer.pack(fill="x", pady=(10, 0))
        sp = Sprite(mid, self.gallery, 120, c["surface"])
        sp.label.pack(side="left")
        right = ttk.Frame(mid, style="Card.TFrame")
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        score = ttk.Label(right, text="", style="CardH2.TLabel")
        score.pack(anchor="w")
        say = ttk.Label(right, text="Ra tay đi nào!", style="Card.TLabel", wraplength=280, justify="left")
        say.pack(anchor="w", pady=(6, 0))
        cv = tk.Canvas(outer, width=480, height=170, bg=c["bg"], highlightthickness=0, bd=0)
        cv.pack(pady=(10, 0))
        btns = ttk.Frame(outer)
        btns.pack(pady=(4, 0))
        st = {"m": games.RpsMatch(rng=None)}
        name = self._name()
        user = self.cfg.user_name or "Bạn"

        def show_score():
            m = st["m"]
            score.configure(text=f"{user} {m.me} – {m.bot} {name}")

        def draw(mine=None, bot=None, r=None):
            cv.delete("all")
            cv.create_text(120, 14, text=user, fill=c["muted"], font=th.fonts["bold"])
            cv.create_text(360, 14, text=name, fill=c["muted"], font=th.fonts["bold"])
            cv.create_text(240, 90, text="vs", fill=c["faint"], font=(th.family, 18, "bold"))
            if mine:
                self._rps_icon(cv, mine, 120, 92, 56, c["accent"] if r and r > 0 else c["text"])
                self._rps_icon(cv, bot, 360, 92, 56, c["danger"] if r and r < 0 else c["text"])
                cv.create_text(120, 158, text=games.RPS[mine], fill=c["text"], font=th.fonts["base"])
                cv.create_text(360, 158, text=games.RPS[bot], fill=c["text"], font=th.fonts["base"])

        def play(choice):
            m = st["m"]
            if m.done:
                return
            bot, r = m.play(choice)
            draw(choice, bot, r)
            show_score()
            if m.done:
                if m.won:
                    self._game_reward("rps", "win")
                    self._game_say(sp, "poke", f"Hừ, {user} thắng rồi… ván sau mình phục thù!", say)
                else:
                    self._game_say(sp, "cheer", "Yay, mình thắng! Chơi nữa không?", say)
                self._rps_buttons(btns, play, done=True, again=new)
            elif r > 0:
                self._game_say(sp, "sad", "Á, thua ván này rồi!", say, pet=False)
            elif r < 0:
                self._game_say(sp, "happy", "Hehe, ván này của mình!", say, pet=False)
            else:
                self._game_say(sp, "think", "Hoà! Lại nào.", say, pet=False)

        def new():
            st["m"] = games.RpsMatch()
            show_score()
            draw()
            say.configure(text="Ra tay đi nào!")
            self._rps_buttons(btns, play, done=False, again=new)

        new()

    def _rps_buttons(self, frame, play, done: bool, again):
        for w in frame.winfo_children():
            w.destroy()
        if done:
            ttk.Button(frame, text="Ván mới", style="Accent.TButton", command=again).pack()
            return
        for k, name in games.RPS.items():
            ttk.Button(frame, text=name, width=10, command=lambda k=k: play(k)).pack(side="left", padx=6)

    def _rps_icon(self, cv, kind: str, x: float, y: float, s: float, color: str):
        """Vẽ búa (nắm tay), bao (bàn tay mở), kéo (hai ngón) bằng hình đơn giản."""
        skin = "#ffd9b8"
        if kind == "bua":
            cv.create_oval(x - s * 0.6, y - s * 0.5, x + s * 0.6, y + s * 0.6, fill=skin, outline=color, width=3)
            for k in range(4):
                cv.create_line(x - s * 0.45 + k * s * 0.3, y - s * 0.45, x - s * 0.45 + k * s * 0.3, y - s * 0.05,
                               fill=color, width=2)
        elif kind == "bao":
            cv.create_oval(x - s * 0.55, y - s * 0.1, x + s * 0.55, y + s * 0.7, fill=skin, outline=color, width=3)
            for k in range(4):
                fx = x - s * 0.45 + k * s * 0.3
                cv.create_rectangle(fx - s * 0.11, y - s * 0.75, fx + s * 0.11, y + s * 0.1, fill=skin,
                                    outline=color, width=2)
            cv.create_oval(x - s * 0.55, y - s * 0.1, x + s * 0.55, y + s * 0.7, fill=skin, outline="")
        else:
            cv.create_oval(x - s * 0.5, y, x + s * 0.5, y + s * 0.7, fill=skin, outline=color, width=3)
            for dx, ang in ((-0.18, -0.35), (0.18, 0.35)):
                bx = x + dx * s
                cv.create_polygon(bx - s * 0.11, y + s * 0.1, bx + s * 0.11, y + s * 0.1, bx + ang * s + s * 0.1,
                                  y - s * 0.8, bx + ang * s - s * 0.1, y - s * 0.8, fill=skin, outline=color, width=2)

    # ================================================================ cờ ca-rô
    def _open_caro(self):
        win = self._game_window("caro", f"Cờ ca-rô với {self._name()}", "760x560")
        if win is None:
            return
        th, c = self.theme, self.theme.c
        outer = ttk.Frame(win, padding=14)
        outer.pack(fill="both", expand=True)
        cell, n = 40, 12
        cv = tk.Canvas(outer, width=cell * n + 2, height=cell * n + 2, bg="#fbf6ea", highlightthickness=1,
                       highlightbackground=c["border"], bd=0)
        cv.pack(side="left")
        side = card(outer, th, padding=12)
        side.outer.pack(side="left", fill="both", expand=True, padx=(12, 0))
        ttk.Label(side, text="Cờ ca-rô", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(side, text="5 quân liền hàng ngang, dọc hoặc chéo là thắng. Bạn đi X.", style="CardMuted.TLabel",
                  wraplength=200, justify="left").pack(anchor="w", pady=(2, 8))
        sp = Sprite(side, self.gallery, 110, c["surface"])
        sp.label.pack()
        say = ttk.Label(side, text="Mời bạn đi trước!", style="Card.TLabel", wraplength=200, justify="left")
        say.pack(anchor="w", pady=(6, 10))
        lvl = tk.StringVar(value="Vừa")
        row = ttk.Frame(side, style="Card.TFrame")
        row.pack(anchor="w")
        ttk.Label(row, text="Mức:", style="Card.TLabel").pack(side="left")
        ttk.Combobox(row, textvariable=lvl, values=list(LEVELS), state="readonly", width=6).pack(side="left", padx=6)
        st = {"g": None, "busy": False, "first": 1}
        user = self.cfg.user_name or "Bạn"

        def draw():
            g = st["g"]
            cv.delete("all")
            for k in range(n + 1):
                cv.create_line(1, 1 + k * cell, 1 + n * cell, 1 + k * cell, fill="#e2d6bd")
                cv.create_line(1 + k * cell, 1, 1 + k * cell, 1 + n * cell, fill="#e2d6bd")
            last = g.moves[-1] if g.moves else None
            for r in range(n):
                for col in range(n):
                    who = g.b[r][col]
                    if not who:
                        continue
                    x, y = 1 + col * cell + cell / 2, 1 + r * cell + cell / 2
                    if last and (r, col) == last[:2]:
                        cv.create_rectangle(x - cell / 2 + 2, y - cell / 2 + 2, x + cell / 2 - 2, y + cell / 2 - 2,
                                            fill="#fff0b3", outline="")
                    if (r, col) in g.win_line:
                        cv.create_rectangle(x - cell / 2 + 2, y - cell / 2 + 2, x + cell / 2 - 2, y + cell / 2 - 2,
                                            fill="#c9f2d0", outline="")
                    if who == 1:
                        d = cell * 0.28
                        cv.create_line(x - d, y - d, x + d, y + d, fill=c["accent"], width=4, capstyle="round")
                        cv.create_line(x - d, y + d, x + d, y - d, fill=c["accent"], width=4, capstyle="round")
                    else:
                        d = cell * 0.3
                        cv.create_oval(x - d, y - d, x + d, y + d, outline="#e5537a", width=4)

        def finish():
            g = st["g"]
            if g.winner == 1:
                self._game_reward("caro", "win")
                self._game_say(sp, "poke", f"Ơ… {user} thắng rồi! Giỏi ghê, ván nữa đi!", say)
            elif g.winner == 2:
                self._game_reward("caro", "lose")
                self._game_say(sp, "cheer", "Năm con liền! Mình thắng rồi nha~", say)
            else:
                self._game_reward("caro", "draw")
                self._game_say(sp, "happy", "Hoà! Kín cả bàn luôn.", say)

        def bot_move():
            g = st["g"]
            if g.winner:
                return
            r, col = g.best_move(2)
            g.place(r, col, 2)
            st["busy"] = False
            draw()
            if g.winner:
                finish()
            else:
                say.configure(text="Tới lượt bạn.")
                sp.play("idle", 0.5)

        def click(e):
            g = st["g"]
            if st["busy"] or g.winner:
                return
            col, r = int((e.x - 1) // cell), int((e.y - 1) // cell)
            if not g.place(r, col, 1):
                return
            draw()
            if g.winner:
                finish()
                return
            st["busy"] = True
            say.configure(text="Để mình nghĩ…")
            sp.play("think", None)
            win.after(450, bot_move)

        def new():
            st["g"] = games.Gomoku(n, level=LEVELS.get(lvl.get(), "vua"))
            st["busy"] = False
            draw()
            if st["first"] == 2:
                say.configure(text="Ván này mình đi trước nha!")
                st["busy"] = True
                win.after(400, bot_move)
            else:
                say.configure(text="Mời bạn đi trước!")
            st["first"] = 3 - st["first"]

        ttk.Button(side, text="Ván mới", style="Accent.TButton", command=new).pack(anchor="w", pady=(12, 0))
        cv.bind("<Button-1>", click)
        new()
