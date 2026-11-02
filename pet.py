"""Nhân vật nổi trên màn hình (chế độ Chill).

Một cửa sổ nhỏ không viền, nền trong suốt, luôn nổi trên cùng. Mỗi khung hình hỏi `PetBrain` nên làm gì
(đi theo chuột, leo cạnh cửa sổ, rơi, nhìn bàn phím…) rồi vẽ khung hoạt ảnh tương ứng của gói nhân vật.

- Kéo nhân vật bằng chuột để nhấc lên, thả ra là rơi xuống. Nhấp đúp để mở trò chuyện. Chuột phải: menu
  (cho ăn, chơi cùng, tập trung…).
- Rê chuột qua lại trên đầu = xoa đầu. Bấm vào người = chọc (chọc liên tục là dỗi đó!).
- Rảnh rỗi thì tự vươn vai, ngáp, nhảy nhót theo tâm trạng; lúc bạn tập trung thì ngồi làm cùng.
- Chỉ biết LÚC bạn gõ phím (để nhìn xuống bàn phím) — không ghi lại phím nào.
- Tự ẩn khi bạn xem phim / chơi game toàn màn hình, và khi Fishyu đang làm việc (chế độ Làm việc).
"""
from __future__ import annotations

import random
import time
import tkinter as tk

from PIL import Image, ImageOps

import apps
import skins
import winutil
from pet_brain import PetBrain, build_world
from sprite import to_tk

KEY = "#ff00fe"                    # màu "trong suốt" của cửa sổ (Windows bỏ qua mọi điểm ảnh màu này)
KEY_RGB = (255, 0, 254)
FPS = 30


class DesktopPet:
    def __init__(self, app):
        self.app = app
        self.win: tk.Toplevel | None = None
        self.label: tk.Label | None = None
        self.brain: PetBrain | None = None
        self.visible = False
        self._after = None
        self._cache: dict = {}
        self._anim = ("", 0.0)     # (trạng thái, lúc bắt đầu)
        self._last = time.time()
        self._world_at = 0.0
        self._key_hit = False
        self._kb = None
        self._press = None
        self._dragging = False
        self._bubble: tk.Toplevel | None = None
        self._bubble_until = 0.0
        self._hidden_fullscreen = False
        self._override: tuple[str, float] | None = None   # (trạng thái, đến lúc) — vd vui khi được bấm
        self._transparent = False
        self.focus_mode = False         # bạn đang tập trung → nhân vật ngồi "làm cùng"
        self._pat_track: list[tuple[float, int]] = []
        self._last_pat = 0.0
        self._last_pat_say = 0.0
        self._clicks: list[float] = []
        self._click_after = None
        self._next_idle_act = time.time() + 30

    # ------------------------------------------------------------ bật / tắt
    @property
    def size(self) -> int:
        return max(60, min(400, int(getattr(self.app.cfg, "pet_size", 150) or 150)))

    def show(self):
        if self.visible:
            return
        if self.win is None or not self.win.winfo_exists():
            self._build()
        if self.brain is None:
            areas = self._areas()
            a = areas[0]
            self.brain = PetBrain(self.size, self.size, (a[0] + a[2] - self.size, a[1] + a[3]))
        self.brain.greet = 1.6
        self._apply_options()
        self.visible = True
        self._last = time.time()
        self._world_at = 0
        self.win.deiconify()
        self.win.update_idletasks()
        winutil.make_no_activate(self.win)
        self._start_keyboard()
        self._tick()

    def hide(self):
        self.visible = False
        if self._after:
            try:
                self.win.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        self._stop_keyboard()
        self._close_bubble()
        if self.win is not None and self.win.winfo_exists():
            self.win.withdraw()

    def destroy(self):
        self.hide()
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def reload(self):
        """Đổi gói nhân vật / kích thước."""
        self._cache.clear()
        if self.brain:
            self.brain.w = self.brain.h = float(self.size)
        if self.win is not None and self.win.winfo_exists():
            self.win.geometry(f"{self.size}x{self.size}")

    def come_home(self):
        """Gọi nhân vật về góc dưới phải màn hình chính."""
        if self.brain:
            a = self._areas()[0]
            self.brain.x, self.brain.y = a[0] + a[2] - self.size, a[1] + a[3]
            self.brain.phys, self.brain.surface = "stand", None
            self.brain.greet = 1.2

    def react(self, state: str, seconds: float = 3.0):
        """Biểu lộ cảm xúc trong vài giây (vui khi xong việc, nói khi trả lời…)."""
        self._override = (state, time.time() + seconds)

    # ------------------------------------------------------------ cửa sổ
    def _build(self):
        self.win = win = tk.Toplevel(self.app.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=KEY)
        try:
            win.attributes("-transparentcolor", KEY)
            self._transparent = True
        except tk.TclError:  # không phải Windows (chạy thử): nền thường
            self._transparent = False
            win.configure(bg=self.app.theme.c["bg"])
        win.geometry(f"{self.size}x{self.size}")
        self.label = tk.Label(win, bd=0, highlightthickness=0, bg=KEY if self._transparent else self.app.theme.c["bg"],
                              cursor="hand2")
        self.label.pack(fill="both", expand=True)
        for w in (win, self.label):
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<B1-Motion>", self._on_motion)
            w.bind("<ButtonRelease-1>", self._on_release)
            w.bind("<Double-Button-1>", self._on_double)
            w.bind("<Button-3>", self._menu)
            w.bind("<Motion>", self._on_hover)

    def _areas(self):
        fallback = (0, 0, self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight())
        return winutil.work_areas(fallback)

    def _apply_options(self):
        c = self.app.cfg
        if self.brain:
            self.brain.options.update(follow=bool(c.pet_follow), climb=bool(c.pet_climb),
                                      watch_keys=bool(c.pet_watch_keys))

    # ------------------------------------------------------------ bàn phím (chỉ biết lúc gõ, không biết gõ gì)
    def _start_keyboard(self):
        if self._kb is not None or not self.app.cfg.pet_watch_keys:
            return
        try:
            from pynput import keyboard

            def on_press(_key):
                self._key_hit = True   # không lưu phím nào

            self._kb = keyboard.Listener(on_press=on_press)
            self._kb.daemon = True
            self._kb.start()
        except Exception:  # noqa: BLE001
            self._kb = None

    def _stop_keyboard(self):
        if self._kb is not None:
            try:
                self._kb.stop()
            except Exception:  # noqa: BLE001
                pass
            self._kb = None

    # ------------------------------------------------------------ vòng lặp
    def _refresh_world(self):
        areas = self._areas()
        try:
            wins = [w.rect for w in apps.list_windows() if not w.minimized]
        except Exception:  # noqa: BLE001
            wins = []
        segs, walls = build_world(wins, areas)
        self.brain.set_world(segs, walls)
        full = winutil.foreground_fullscreen()
        if full != self._hidden_fullscreen:
            self._hidden_fullscreen = full
            if full:
                self.win.withdraw()
                self._close_bubble()
            else:
                self.win.deiconify()
                winutil.make_no_activate(self.win)

    def _tick(self):
        if not self.visible or self.win is None or not self.win.winfo_exists():
            return
        now = time.time()
        dt, self._last = now - self._last, now
        try:
            if now - self._world_at > 0.5:
                self._world_at = now
                self._refresh_world()
            if not self._hidden_fullscreen:
                cur = winutil.cursor_pos(self.app.root)
                key, self._key_hit = self._key_hit, False
                self.brain.update(dt, cur, key_pressed=key, now=now)
                self._maybe_idle_act(now)
                self._render(now)
        finally:
            self._after = self.win.after(int(1000 / FPS), self._tick)

    def _render(self, now: float):
        b = self.brain
        state = b.anim
        if self._override and now < self._override[1] and b.phys == "stand" and state in ("idle", "sit", "sleep", "type"):
            state = self._override[0]
        elif self._override and now >= self._override[1]:
            self._override = None
        if self._override is None and self.focus_mode and b.phys == "stand" and state in ("idle", "sit", "sleep"):
            state = "work"   # bạn đang tập trung: nhân vật cũng "làm bài" cùng
        if self._anim[0] != state:
            self._anim = (state, now)
        skin = self.app.skin
        frames, spec, real = self._frames(skin, state, b.facing)
        idx = int((now - self._anim[1]) * spec.fps)
        if spec.loop:
            idx %= len(frames)
        else:
            idx = min(idx, len(frames) - 1)
        img = frames[idx]
        self.label.configure(image=img)
        self.label.image = img
        x, y, w, h = b.rect()
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        if self._bubble is not None:
            if now > self._bubble_until:
                self._close_bubble()
            else:
                self._place_bubble()

    def _frames(self, skin: skins.Skin, state: str, facing: str):
        try:
            spec0 = skin.spec(state)[1]
        except Exception:  # noqa: BLE001
            spec0 = None
        drawn = (spec0.facing if spec0 and spec0.facing else skin.facing)
        # tư thế nhìn thẳng ("front") không bao giờ lật; tư thế có hướng thì lật khi đi ngược hướng đã vẽ
        flip = drawn in ("left", "right") and facing != drawn
        key = (skin.id, state, flip, self.size)
        if key not in self._cache:
            try:
                frs, spec = skin.frames(state)
                real = skin.spec(state)[0]
            except Exception:  # noqa: BLE001
                frs, spec = skins.builtin().frames(state)
                real = state
            out = []
            for f in frs:
                im = f.resize((self.size, self.size), Image.LANCZOS) if f.size != (self.size, self.size) else f
                if flip:
                    im = ImageOps.mirror(im)
                out.append(to_tk(self._flatten(im), self.win))
            self._cache[key] = (out, spec, real)
        return self._cache[key]

    def _flatten(self, im: Image.Image) -> Image.Image:
        """Cửa sổ trong suốt theo một màu: điểm ảnh mờ < ngưỡng → trong suốt, còn lại → đặc.
        Viền hơi răng cưa nhưng không bị quầng màu hồng."""
        if not self._transparent:
            bg = Image.new("RGBA", im.size, self.app.theme.c["bg"])
            bg.alpha_composite(im)
            return bg.convert("RGB")
        r, g, b, a = im.split()
        solid = Image.merge("RGB", (r, g, b))
        mask = a.point(lambda v: 255 if v >= 110 else 0)
        out = Image.new("RGB", im.size, KEY_RGB)
        out.paste(solid, (0, 0), mask)
        return out

    # ------------------------------------------------------------ chuột
    def _on_press(self, e):
        self._press = (e.x_root, e.y_root, time.time())
        self._dragging = False

    def _on_motion(self, e):
        if not self._press or not self.brain:
            return
        if not self._dragging and abs(e.x_root - self._press[0]) + abs(e.y_root - self._press[1]) > 5:
            self._dragging = True
            self.brain.grab((self._press[0], self._press[1]))

    def _on_release(self, e):
        if self._dragging and self.brain:
            self.brain.release()
        elif self._press and self.brain:
            y = e.y
            # đợi chút xem có phải nhấp đúp (mở trò chuyện) không rồi mới tính là chọc / xoa
            self._click_after = self.win.after(260, lambda: self._single_click(y))
        self._press, self._dragging = None, False

    def _on_double(self, _e):
        if self._click_after:
            try:
                self.win.after_cancel(self._click_after)
            except tk.TclError:
                pass
            self._click_after = None
        self._open_chat()

    def _single_click(self, y: int):
        self._click_after = None
        now = time.time()
        self._clicks = [t for t in self._clicks if now - t < 3] + [now]
        if len(self._clicks) >= 5:          # chọc liên tục → dỗi
            self._clicks = []
            self._event("annoyed")
        elif y < self.size * 0.45:          # bấm vào đầu = xoa nhẹ
            self._event("pat", say=now - self._last_pat_say > 8)
            self._last_pat_say = now
        else:
            self._event("poke")

    def _on_hover(self, e):
        """Rê chuột qua lại trên đầu nhân vật (không bấm) = xoa đầu."""
        if self._press or not self.brain or not self.visible:
            return
        now = time.time()
        if e.y > self.size * 0.55 or not (self.size * 0.12 < e.x < self.size * 0.88):
            self._pat_track = []
            return
        tr = self._pat_track
        tr.append((now, e.x))
        tr[:] = [(t, x) for t, x in tr if now - t < 1.2]
        rev, last_dir, anchor = 0, 0, tr[0][1]
        for _t, x in tr[1:]:
            d = x - anchor
            if abs(d) >= 8:
                sgn = 1 if d > 0 else -1
                if last_dir and sgn != last_dir:
                    rev += 1
                last_dir, anchor = sgn, x
        if rev >= 3 and now - self._last_pat > 1.5:
            self._last_pat, self._pat_track = now, []
            self._event("pat", say=now - self._last_pat_say > 8)
            self._last_pat_say = now

    def _event(self, kind: str, **kw):
        handler = getattr(self.app, "_pet_event", None)
        if handler:
            handler(kind, **kw)
        else:
            self.react("happy", 2.0)

    def _maybe_idle_act(self, now: float):
        """Thỉnh thoảng tự làm gì đó khi rảnh: vươn vai, ngáp, nhảy, nói vu vơ (tuỳ tâm trạng)."""
        b = self.brain
        if now < self._next_idle_act:
            return
        self._next_idle_act = now + random.uniform(25, 70)
        if self._override or self.focus_mode or b.phys != "stand" or b.anim not in ("idle", "sit"):
            return
        handler = getattr(self.app, "_pet_idle_act", None)
        if handler:
            handler()

    def _open_chat(self):
        self.app._bring_to_front()
        self.app.show_page("chat")

    def _menu(self, e):
        app = self.app
        m = tk.Menu(app.root, tearoff=0)
        st = getattr(app, "stats", None)
        if st is not None:
            m.add_command(label=f"{app.cfg.assistant_name or 'Fishyu'}: {st.mood_word()} · {st.relation()}",
                          state="disabled")
            m.add_separator()
        m.add_command(label="Trò chuyện", command=self._open_chat)
        if st is not None:
            from stats import FOODS
            feed = tk.Menu(m, tearoff=0)
            farm = getattr(app, "farm", None)
            if farm is not None and farm.dishes:
                import games
                for did, n in farm.dishes.items():
                    feed.add_command(label=f"{games.RECIPES[did][0]} ×{n} (nhà trồng)",
                                     command=lambda d=did: app._feed_dish(d))
                feed.add_separator()
            for fid, (name, *_rest) in FOODS.items():
                feed.add_command(label=name, command=lambda f=fid: app._feed(f))
            m.add_cascade(label="Cho ăn", menu=feed)
            m.add_command(label="Xoa đầu", command=app._pat)
            m.add_command(label="Chơi cùng", command=app._play)
            if hasattr(app, "_open_farm"):
                play = tk.Menu(m, tearoff=0)
                for label, cmd in (("Nông trại", app._open_farm), ("Tâng bóng", app._open_ball),
                                   ("Oẳn tù tì", app._open_rps), ("Cờ ca-rô", app._open_caro)):
                    play.add_command(label=label, command=cmd)
                m.add_cascade(label="Mini game", menu=play)
            if app.focus.active:
                m.add_command(label="Dừng tập trung", command=app._focus_stop)
            else:
                m.add_command(label=f"Tập trung {app.cfg.focus_minutes} phút cùng nhau", command=app._focus_start)
            m.add_separator()
        m.add_command(label="Chuyển sang chế độ Làm việc (ẩn nhân vật)", command=lambda: app._set_mode("work"))
        m.add_command(label="Gọi về góc màn hình", command=self.come_home)
        size = tk.Menu(m, tearoff=0)
        for label, px in (("Nhỏ", 100), ("Vừa", 150), ("Lớn", 220)):
            size.add_command(label=label, command=lambda px=px: app._set_pet_size(px))
        m.add_cascade(label="Kích thước", menu=size)
        m.add_separator()
        m.add_command(label="Mở Fishyu", command=app._bring_to_front)
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ bong bóng lời nói
    def say(self, text: str, seconds: float = 7.0):
        if not self.visible or self._hidden_fullscreen or self.win is None:
            return
        self._close_bubble()
        c, f = self.app.theme.c, self.app.theme.fonts
        bub = tk.Toplevel(self.app.root)
        bub.overrideredirect(True)
        bub.attributes("-topmost", True)
        bub.configure(bg=c["border"])
        lab = tk.Label(bub, text=text if len(text) <= 160 else text[:157] + "…", bg=c["surface"], fg=c["text"],
                       font=f["base"], wraplength=240, justify="left", padx=12, pady=8, cursor="hand2")
        lab.pack(padx=1, pady=1)
        for w in (bub, lab):
            w.bind("<Button-1>", lambda e: (self._close_bubble(), self._open_chat()))
        self._bubble = bub
        self._bubble_until = time.time() + seconds
        self._place_bubble()
        bub.update_idletasks()
        winutil.make_no_activate(bub)
        self.react("talk", min(seconds, 4.0))

    def _place_bubble(self):
        bub, b = self._bubble, self.brain
        if bub is None or b is None:
            return
        bub.update_idletasks()
        bw, bh = bub.winfo_reqwidth(), bub.winfo_reqheight()
        x, y, w, h = b.rect()
        a = next((a for a in self._areas() if a[0] <= b.x <= a[0] + a[2]), self._areas()[0])
        bx = min(max(int(b.x - bw / 2), a[0] + 4), a[0] + a[2] - bw - 4)
        by = y - bh + int(h * 0.12)
        if by < a[1] + 4:
            by = y + h - int(h * 0.1)
        bub.geometry(f"+{bx}+{by}")

    def _close_bubble(self):
        if self._bubble is not None:
            try:
                self._bubble.destroy()
            except tk.TclError:
                pass
            self._bubble = None
