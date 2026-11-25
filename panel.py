"""Bảng theo dõi nổi: trong lúc trợ lý làm việc, bạn thấy ngay nhân vật, việc đang làm,
suy nghĩ của AI từng bước và nhật ký — không cần mở lại app. Có nút tạm dừng / dừng.

Bảng không bao giờ nằm trong vùng làm việc (kéo vào thì tự bật ra chỗ trống), không cướp bàn phím
và được ẩn khỏi ảnh chụp gửi cho AI."""
from __future__ import annotations

import time
import tkinter as tk

import winutil
from notify import find_slot, inflate, intersects
from sprite import Sprite


class LivePanel:
    WIDTH = 380

    def __init__(self, app):
        self.app = app
        self.win: tk.Toplevel | None = None
        self.expanded = False
        self.agent = None
        self.started = 0.0
        self._hide_after = None
        self._drag = None

    # ------------------------------------------------------------ dựng
    def _build(self):
        app = self.app
        t = app.theme
        c, f = t.c, t.fonts
        self.win = win = tk.Toplevel(app.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=c["border"])
        body = tk.Frame(win, bg=c["surface"], padx=12, pady=10)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        self.body = body

        head = tk.Frame(body, bg=c["surface"], cursor="fleur")
        head.pack(fill="x")
        self.sprite = Sprite(head, app.gallery, 76, c["surface"], base="work")
        self.sprite.label.pack(side="left", padx=(0, 10))
        info = tk.Frame(head, bg=c["surface"])
        info.pack(side="left", fill="both", expand=True)
        self.l_who = tk.Label(info, text="", bg=c["surface"], fg=c["accent"], font=f["bold"], anchor="w")
        self.l_who.pack(fill="x")
        self.l_task = tk.Label(info, text="", bg=c["surface"], fg=c["text"], font=f["bold"], anchor="w",
                               justify="left", wraplength=self.WIDTH - 140)
        self.l_task.pack(fill="x")
        self.l_status = tk.Label(info, text="", bg=c["surface"], fg=c["muted"], font=f["small"], anchor="w")
        self.l_status.pack(fill="x", pady=(2, 0))
        close = tk.Label(head, text="✕", bg=c["surface"], fg=c["faint"], cursor="hand2", padx=4)
        close.pack(side="right", anchor="n")
        close.bind("<Button-1>", lambda e: self.hide())
        for w in (head, info, self.l_who, self.l_task, self.l_status, self.sprite.label):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)
            w.bind("<ButtonRelease-1>", self._drag_end)

        self.l_thought = tk.Label(body, text="", bg=c["accent_soft"], fg=c["text"], font=f["base"],
                                  justify="left", anchor="w", wraplength=self.WIDTH - 50, padx=10, pady=8)
        self.l_thought.pack(fill="x", pady=(10, 0))

        # 3.1: xem trực tiếp trang trợ lý đang làm trong trình duyệt ngầm (bấm để hiện / ẩn trình duyệt)
        self.preview = tk.Label(body, bg=c["log_bg"], cursor="hand2", bd=0)
        self.preview.bind("<Button-1>", lambda e: self._toggle_browser())
        self._preview_img = None

        self.log = tk.Text(body, height=6, wrap="word", font=f["small"], bg=c["log_bg"], fg=c["muted"],
                           relief="flat", bd=0, highlightthickness=0, padx=8, pady=6, state="disabled",
                           cursor="arrow")
        self.log.pack(fill="both", expand=True, pady=(8, 0))
        self.log.tag_configure("err", foreground=c["danger"])
        self.log.tag_configure("ok", foreground=c["success"])
        self.log.tag_configure("head", foreground=c["accent"])
        self.log.tag_configure("think", foreground=c["text"])

        row = tk.Frame(body, bg=c["surface"])
        row.pack(fill="x", pady=(8, 0))
        self.b_pause = self._btn(row, "⏸ Tạm dừng", self._toggle_pause)
        self.b_pause.pack(side="left")
        self.b_stop = self._btn(row, "■ Dừng", self.app._stop_all, danger=True)
        self.b_stop.pack(side="left", padx=6)
        self.b_more = self._btn(row, "Xem thêm ▾", self._toggle_expand, ghost=True)
        self.b_more.pack(side="right")
        self.b_open = self._btn(row, "Mở app", self._open_app, ghost=True)
        self.b_open.pack(side="right", padx=4)
        self.b_web = self._btn(row, "🌐 Xem", self._toggle_browser, ghost=True)
        self._web_visible = False

    def _btn(self, parent, text, cmd, danger=False, ghost=False):
        c, f = self.app.theme.c, self.app.theme.fonts
        bg = c["danger_soft"] if danger else (c["surface"] if ghost else c["surface2"])
        fg = c["danger"] if danger else (c["muted"] if ghost else c["text"])
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=f["bold"] if not ghost else f["small"],
                     padx=10, pady=4, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ------------------------------------------------------------ vị trí
    def rect(self):
        if not self.win or not self.win.winfo_ismapped():
            return None
        return (self.win.winfo_x(), self.win.winfo_y(), self.win.winfo_width(), self.win.winfo_height())

    def _region(self):
        ag = self.agent
        return tuple(int(v) for v in ag.region) if ag and ag.region else None

    def _place(self, force_free: bool = False):
        self.win.update_idletasks()
        w, h = self.WIDTH, self.win.winfo_reqheight()
        region = self._region()
        fallback = (0, 0, self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight())
        areas = winutil.work_areas(fallback)
        pos = self.app.cfg.panel_pos
        if pos and not force_free and len(pos) == 2:
            cand = (int(pos[0]), int(pos[1]), w, h)
            inside = any(a[0] <= cand[0] and a[1] <= cand[1] and cand[0] + w <= a[0] + a[2]
                         and cand[1] + h <= a[1] + a[3] for a in areas)
            if inside and not (region and intersects(cand, inflate(region, 8))):
                self.win.geometry(f"{w}x{h}+{cand[0]}+{cand[1]}")
                return
        hard = [inflate(region, 8)] if region else []
        hard += [inflate(t.rect(), 4) for t in self.app.notifier.visible]
        x, y, _ok = find_slot((w, h), areas, hard, focus=region)
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def _fit(self):
        """Nội dung đổi chiều cao → co giãn bảng, giữ mép gần cạnh màn hình hơn đứng yên."""
        if not (self.win and self.win.winfo_ismapped()):
            return
        self.win.update_idletasks()
        h = self.win.winfo_reqheight()
        x, y, _w, cur = self.rect()
        if abs(h - cur) <= 2:
            return
        fallback = (0, 0, self.app.root.winfo_screenwidth(), self.app.root.winfo_screenheight())
        area = next((a for a in winutil.work_areas(fallback)
                     if a[0] <= x < a[0] + a[2] and a[1] <= y < a[1] + a[3]), fallback)
        if y + cur / 2 > area[1] + area[3] / 2:  # nửa dưới màn hình: giữ mép dưới, mọc lên trên
            y = y + cur - h
        y = max(area[1] + 4, min(y, area[1] + area[3] - h - 4))
        region = self._region()
        if region and intersects((x, y, self.WIDTH, h), inflate(region, 8)):
            self._place(force_free=True)
        else:
            self.win.geometry(f"{self.WIDTH}x{h}+{x}+{y}")

    def _drag_start(self, e):
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _drag_move(self, e):
        if self._drag:
            self.win.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _drag_end(self, _e):
        if not self._drag:
            return
        self._drag = None
        r, region = self.rect(), self._region()
        if r and region and intersects(r, region):
            # đè lên vùng làm việc thì AI có thể bấm nhầm vào bảng → bật ra chỗ trống
            self._place(force_free=True)
            self.app.notifier.notify("info", "Bảng theo dõi không được che vùng làm việc",
                                     "Mình đã dời nó sang chỗ trống gần nhất.", sound=False)
        r = self.rect()
        if r:
            self.app.cfg.panel_pos = [r[0], r[1]]
            self.app.cfg.save()

    # ------------------------------------------------------------ hành vi
    def start(self, agent, title: str):
        if not self.app.cfg.show_panel:
            return
        if self._hide_after:
            self.app.root.after_cancel(self._hide_after)
            self._hide_after = None
        if self.win is None or not self.win.winfo_exists():
            self._build()
        self.agent, self.started = agent, time.time()
        name = self.app.cfg.assistant_name or "Fishyu"
        self.l_who.configure(text=f"{name} đang làm việc")
        self.l_task.configure(text=title)
        self.l_thought.configure(text="Đang nhìn màn hình…")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.sprite.set_base("work")
        self.sprite.play("work", hold=None)
        web = getattr(agent, "mode", "") == "browser"
        if web:
            self.l_who.configure(text=f"{name} đang làm ngầm trên web")
            self.l_thought.configure(text="Đang mở trình duyệt riêng của mình — bạn cứ dùng máy bình thường nhé.")
            self.preview.configure(image="", text="")
            self._preview_img = None
            self.preview.pack(fill="x", pady=(8, 0), after=self.l_thought)
            self.b_open.pack_forget()            # chật hàng nút: "Mở app" nhường chỗ cho "Xem trình duyệt"
            self.b_web.pack(side="right", padx=4)
            self.set_browser_visible(bool(getattr(getattr(agent, "browser", None), "visible", False)))
        else:
            self.preview.pack_forget()
            self.b_web.pack_forget()
            if not self.b_open.winfo_manager():
                self.b_open.pack(side="right", padx=4)
        for b in (self.b_pause, self.b_stop):
            b.pack_forget()
        self.b_pause.configure(text="⏸ Tạm dừng")
        self.b_pause.pack(side="left")
        self.b_stop.pack(side="left", padx=6)
        self._set_expanded(self.expanded)
        win = self.win
        try:
            win.attributes("-alpha", 0.97)
        except tk.TclError:
            pass
        self._place()
        prev = winutil.foreground_hwnd()
        win.deiconify()
        win.update_idletasks()
        winutil.make_no_activate(win)
        winutil.exclude_from_capture(win)
        if prev and winutil.foreground_hwnd() != prev:
            winutil.set_foreground(prev)
        self._tick()

    def _tick(self):
        if not self.win or not self.win.winfo_exists() or not self.agent:
            return
        ag = self.agent
        el = int(time.time() - self.started)
        parts = [f"bước {getattr(ag, 'step', 0)}", f"{el // 60}:{el % 60:02d}"]
        if ag.mode == "study" and hasattr(ag, "page"):
            parts.insert(0, f"trang {ag.page}")
        if ag.paused:
            parts.append("đang tạm dừng")
        if getattr(ag, "waiting_change", None) is not None:
            parts.append("đang chờ bạn duyệt")
        elif ag.waiting_question:
            parts.append("đang chờ bạn trả lời")
        self.l_status.configure(text=" · ".join(parts))
        if ag.is_alive():
            self.win.after(1000, self._tick)

    def on_step(self, thought: str):
        if self.win and self.win.winfo_exists() and thought:
            self.l_thought.configure(text=thought if len(thought) <= 260 else thought[:257] + "…")
            self._fit()

    def on_frame(self, jpeg: bytes):
        """Ảnh mới nhất của trang trợ lý đang làm (trình duyệt ngầm)."""
        if not (self.win and self.win.winfo_exists() and jpeg and self.preview.winfo_ismapped()):
            return
        try:
            import io

            from PIL import Image, ImageTk
            im = Image.open(io.BytesIO(jpeg))
            w = self.WIDTH - 26
            im = im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS)
            self._preview_img = ImageTk.PhotoImage(im)
            self.preview.configure(image=self._preview_img)
            self._fit()
        except Exception:  # noqa: BLE001 — ảnh hỏng thì bỏ qua
            pass

    def set_browser_visible(self, on: bool):
        self._web_visible = on
        if self.win and self.win.winfo_exists():
            self.b_web.configure(text="🌐 Ẩn" if on else "🌐 Xem")

    def _toggle_browser(self):
        self.app._browser_show(not self._web_visible)

    def on_lines(self, lines: list[str]):
        if not (self.win and self.win.winfo_exists() and self.agent):
            return
        self.log.configure(state="normal")
        for line in lines:
            tag = ()
            if "✗" in line or "⚠" in line:
                tag = ("err",)
            elif "→" in line:
                tag = ("ok",)
            elif "[Bước" in line or "[Trang" in line:
                tag = ("think",)
            elif "❓" in line or "▶" in line or "↩" in line:
                tag = ("head",)
            self.log.insert("end", line[9:] + "\n", tag)  # bỏ giờ:phút:giây cho gọn
        # giữ tối đa ~400 dòng
        if int(self.log.index("end-1c").split(".")[0]) > 400:
            self.log.delete("1.0", "60.0")
        self.log.configure(state="disabled")
        self.log.see("end")

    def on_event(self, kind: str):
        if not (self.win and self.win.winfo_exists()):
            return
        if kind == "question":
            self.sprite.play("ask", hold=None)
            self.l_thought.configure(text="Mình đang chờ bạn trả lời câu hỏi (ở thông báo bên cạnh).")
        elif kind == "approval":
            self.sprite.play("ask", hold=None)
            self.l_thought.configure(text="Mình đang chờ bạn xem và duyệt thay đổi (cửa sổ xin phép).")
        elif kind == "answered":
            self.sprite.play("happy", hold=1.5)
        elif kind == "paused":
            self.sprite.play("idle", hold=None)
            self.b_pause.configure(text="▶ Tiếp tục")
        elif kind == "resumed":
            self.sprite.play("work", hold=None)
            self.b_pause.configure(text="⏸ Tạm dừng")
        elif kind == "restart":
            self.sprite.play("think", hold=2.5)
        self._fit()

    def finish(self, status: str, message: str):
        if not (self.win and self.win.winfo_exists()):
            return
        name = self.app.cfg.assistant_name or "Fishyu"
        mood, head = {"done": ("happy", f"{name} làm xong rồi!"), "blocked": ("sad", f"{name} bị kẹt"),
                      "failed": ("sad", f"{name} gặp lỗi")}.get(status, ("idle", f"{name} đã dừng"))
        self.sprite.set_base("idle")
        self.sprite.play(mood, hold=None)
        self.l_who.configure(text=head)
        self.l_thought.configure(text=message[:300])
        self.b_pause.pack_forget()
        self.b_stop.pack_forget()
        self._fit()
        self.agent = None
        self._hide_after = self.win.after(max(4, int(self.app.cfg.notify_seconds)) * 1000 + 3000, self.hide)

    def hide(self):
        if self._hide_after and self.win:
            try:
                self.win.after_cancel(self._hide_after)
            except tk.TclError:
                pass
        self._hide_after = None
        if self.win and self.win.winfo_exists():
            self.win.withdraw()

    def destroy(self):
        if self.win and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def _toggle_pause(self):
        ag = self.app.agent
        if ag and ag.is_alive():
            ag.pause(not ag.paused)
            self.b_pause.configure(text="▶ Tiếp tục" if ag.paused else "⏸ Tạm dừng")
            self.app._refresh_status()

    def _set_expanded(self, on: bool):
        self.expanded = on
        self.log.configure(height=18 if on else 6)
        self.b_more.configure(text="Thu gọn ▴" if on else "Xem thêm ▾")

    def _toggle_expand(self):
        self._set_expanded(not self.expanded)
        # cao hơn có thể chạm vùng làm việc / tràn màn hình → co giãn, nếu chạm thì dời chỗ
        self._fit()

    def _open_app(self):
        self.app._bring_to_front()
        self.app.show_page("log")
