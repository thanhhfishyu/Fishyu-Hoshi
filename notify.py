"""Thông báo nổi trên màn hình — tự tìm chỗ trống để hiện.

- Không đè lên vùng làm việc của AI (nếu còn chỗ khác), không đè lên nhau, ưu tiên góc xa vùng nhất.
- Không cướp bàn phím: hoãn hiện khi AI đang click/gõ, cửa sổ không nhận focus khi hiện ra.
- Không lọt vào ảnh chụp gửi cho AI (Windows 10 2004+).
- Câu hỏi của AI có ô trả lời ngay trên thông báo.
"""
from __future__ import annotations

import threading
import tkinter as tk
from typing import Callable, Iterable

import winutil
from theme import KIND_COLORS, Theme

Rect = tuple[int, int, int, int]  # left, top, width, height


# --------------------------------------------------------------------------- tìm chỗ trống
def intersects(a: Rect, b: Rect) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def inflate(r: Rect, d: int) -> Rect:
    return (r[0] - d, r[1] - d, r[2] + 2 * d, r[3] + 2 * d)


def find_slot(size: tuple[int, int], areas: Iterable[Rect], avoid: Iterable[Rect],
              soft_avoid: Iterable[Rect] = (), margin: int = 14, step: int = 6,
              focus: Rect | None = None) -> tuple[int, int, bool]:
    """Tìm vị trí (x, y) cho cửa sổ kích thước `size` sao cho nằm gọn trong một vùng màn hình
    và không chạm vào bất kỳ hình chữ nhật nào trong `avoid` (vùng làm việc, thông báo khác).
    `soft_avoid` (vd. cửa sổ chính của app) được tránh nếu được, không thì bỏ qua.
    `focus` là vùng làm việc: các góc xa nó nhất được thử trước (mặc định: phần tử đầu của avoid).

    Thứ tự thử: từng màn hình (màn hình chính trước) → 4 góc, góc xa vùng cần tránh nhất trước
    → trượt dần từ góc vào trong theo chiều dọc (để các thông báo xếp chồng lên nhau).
    Trả về (x, y, found). found=False nghĩa là không còn chỗ trống, dùng vị trí dự phòng."""
    w, h = size
    areas = list(areas)
    hard = list(avoid)
    soft = list(soft_avoid)
    if focus is None:
        focus = hard[0] if hard else None

    def corner_order(area: Rect):
        ax, ay, aw, ah = area
        corners = {
            "br": (ax + aw - margin - w, ay + ah - margin - h, -1),
            "tr": (ax + aw - margin - w, ay + margin, 1),
            "bl": (ax + margin, ay + ah - margin - h, -1),
            "tl": (ax + margin, ay + margin, 1),
        }
        names = ["br", "tr", "bl", "tl"]
        if focus:
            fx, fy = focus[0] + focus[2] / 2, focus[1] + focus[3] / 2
            # góc xa tâm vùng làm việc nhất trước; hoà thì giữ thứ tự quen thuộc (dưới phải trước)
            names.sort(key=lambda n: -((corners[n][0] + w / 2 - fx) ** 2 + (corners[n][1] + h / 2 - fy) ** 2) // 2500)
        return [corners[n] for n in names]

    for blockers in (hard + soft, hard):
        for area in areas:
            ax, ay, aw, ah = area
            if aw < w + 2 * margin or ah < h + 2 * margin:
                continue
            for x, y0, direction in corner_order(area):
                y = y0
                while ay + margin <= y <= ay + ah - margin - h:
                    cand = (x, y, w, h)
                    hit = next((b for b in blockers if intersects(cand, b)), None)
                    if hit is None:
                        return x, y, True
                    # nhảy qua vật cản thay vì dò từng bước nhỏ
                    if direction < 0:
                        y = min(y - step, hit[1] - h - 1)
                    else:
                        y = max(y + step, hit[1] + hit[3] + 1)
        if not soft:
            break
    if areas:
        ax, ay, aw, ah = areas[0]
        return ax + aw - margin - w, ay + ah - margin - h, False
    return 0, 0, False


# --------------------------------------------------------------------------- cửa sổ thông báo
class Toast:
    WIDTH = 360

    def __init__(self, mgr: "Notifier", kind: str, title: str, message: str,
                 actions: list[tuple[str, Callable[[], None]]] | None = None,
                 ask: Callable[[str], None] | None = None, timeout: float | None = None,
                 on_click: Callable[[], None] | None = None, key: str | None = None):
        self.mgr, self.kind, self.key = mgr, kind, key
        self.ask, self.on_click = ask, on_click
        self.timeout = timeout
        self._after = None
        self.closed = False
        t: Theme = mgr.theme
        c = t.c
        fg_key, soft_key, icon = KIND_COLORS.get(kind, KIND_COLORS["info"])
        accent = c[fg_key]

        self.win = win = tk.Toplevel(mgr.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=c["border"])

        body = tk.Frame(win, bg=c["surface"], padx=14, pady=12)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Frame(body, bg=accent, width=4).pack(side="left", fill="y", padx=(0, 12))

        content = tk.Frame(body, bg=c["surface"])
        content.pack(side="left", fill="both", expand=True)

        head = tk.Frame(content, bg=c["surface"])
        head.pack(fill="x")
        avatar = mgr.get_avatar() if kind in ("chat", "question", "info") and mgr.get_avatar else None
        if avatar is not None:  # mặt nhân vật của gói giao diện
            al = tk.Label(head, image=avatar, bg=c["surface"], bd=0)
            al.image = avatar
            al.pack(side="left", padx=(0, 8))
        else:
            tk.Label(head, text=icon, bg=c[soft_key], fg=accent, font=t.fonts["bold"], width=2
                     ).pack(side="left", padx=(0, 8))
        tk.Label(head, text=title, bg=c["surface"], fg=c["text"], font=t.fonts["bold"],
                 anchor="w", justify="left", wraplength=self.WIDTH - 120).pack(side="left", fill="x", expand=True)
        close = tk.Label(head, text="✕", bg=c["surface"], fg=c["faint"], cursor="hand2", padx=4)
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.close())

        if message:
            tk.Label(content, text=message, bg=c["surface"], fg=c["muted"], font=t.fonts["base"],
                     justify="left", anchor="w", wraplength=self.WIDTH - 70
                     ).pack(fill="x", pady=(6, 0))

        self.entry = None
        if ask:
            row = tk.Frame(content, bg=c["surface"])
            row.pack(fill="x", pady=(10, 0))
            self.var = tk.StringVar()
            self.entry = tk.Entry(row, textvariable=self.var, relief="flat", bg=c["surface2"],
                                  fg=c["text"], insertbackground=c["text"], font=t.fonts["base"],
                                  highlightthickness=1, highlightbackground=c["border"],
                                  highlightcolor=c["accent"])
            self.entry.pack(side="left", fill="x", expand=True, ipady=5)
            self.entry.bind("<Return>", lambda e: self._submit())
            self._button(row, "Gửi", self._submit, primary=True).pack(side="left", padx=(8, 0))
            # bấm vào ô trả lời thì mới cho nhận bàn phím
            self.entry.bind("<Button-1>", lambda e: self._take_focus())

        if actions:
            row = tk.Frame(content, bg=c["surface"])
            row.pack(fill="x", pady=(10, 0))
            for i, (label, cb) in enumerate(actions):
                self._button(row, label, lambda cb=cb: self._act(cb), primary=(i == 0)
                             ).pack(side="left", padx=(0, 6))

        for wdg in (body, content, head) + tuple(content.winfo_children()):
            if on_click and isinstance(wdg, (tk.Frame, tk.Label)) and wdg is not close:
                wdg.bind("<Button-1>", lambda e: self._clicked(), add="+")
        win.bind("<Enter>", lambda e: self._pause())
        win.bind("<Leave>", lambda e: self._resume())

    def _button(self, parent, text, cmd, primary=False):
        c = self.mgr.theme.c
        b = tk.Label(parent, text=text, cursor="hand2", padx=12, pady=4,
                     bg=c["accent"] if primary else c["surface2"],
                     fg=c["on_accent"] if primary else c["text"], font=self.mgr.theme.fonts["bold"])
        b.bind("<Button-1>", lambda e: cmd())
        return b

    # ------------------------------------------------------------ hành vi
    def size(self) -> tuple[int, int]:
        self.win.update_idletasks()
        return self.WIDTH, max(60, self.win.winfo_reqheight())

    def rect(self) -> tuple[int, int, int, int]:
        return self.pos + self.size() if hasattr(self, "pos") else (0, 0, 0, 0)

    def show_at(self, x: int, y: int) -> None:
        self.pos = (x, y)
        w, h = self.size()
        win = self.win
        win.geometry(f"{w}x{h}+{x}+{y}")
        prev_fg = winutil.foreground_hwnd()
        try:
            win.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        win.deiconify()
        win.update_idletasks()
        winutil.make_no_activate(win)
        if self.mgr.capture_active():  # chỉ ẩn khỏi ảnh chụp khi AI đang nhìn màn hình
            winutil.exclude_from_capture(win)
        # nếu Windows vẫn trao focus cho thông báo thì trả lại cửa sổ cũ (trừ câu hỏi)
        if prev_fg and winutil.foreground_hwnd() != prev_fg and not self.ask:
            winutil.set_foreground(prev_fg)
        self._fade(0.0)
        self._resume()

    def _fade(self, a: float) -> None:
        if self.closed:
            return
        a = min(1.0, a + 0.2)
        try:
            self.win.attributes("-alpha", a)
        except tk.TclError:
            return
        if a < 1.0:
            self.win.after(25, lambda: self._fade(a))

    def _pause(self):
        if self._after:
            self.win.after_cancel(self._after)
            self._after = None

    def _resume(self):
        self._pause()
        if self.timeout and not self.closed:
            self._after = self.win.after(int(self.timeout * 1000), self.close)

    def _take_focus(self):
        self.timeout = None  # đang trả lời thì không tự ẩn
        self._pause()
        try:
            self.win.focus_force()
            if self.entry:
                self.entry.focus_set()
        except tk.TclError:
            pass

    def _submit(self):
        text = self.var.get().strip() if self.entry else ""
        if not text:
            return
        cb = self.ask
        self.close()
        if cb:
            cb(text)

    def _act(self, cb):
        self.close()
        cb()

    def _clicked(self):
        cb = self.on_click
        if cb:
            self.close()
            cb()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._pause()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.mgr._closed(self)


class Notifier:
    """Quản lý các thông báo nổi. Mọi phương thức phải gọi từ luồng giao diện."""

    MAX_VISIBLE = 4

    def __init__(self, root: tk.Tk, theme: Theme, get_cfg, get_avoid, input_busy: threading.Event,
                 on_open: Callable[[], None], get_avatar: Callable[[], object] | None = None):
        self.root, self.theme = root, theme
        self.get_cfg, self.get_avoid = get_cfg, get_avoid
        self.get_avatar = get_avatar
        self.capture_active: Callable[[], bool] = lambda: True
        self.input_busy = input_busy
        self.on_open = on_open
        self.visible: list[Toast] = []
        self.pending: list[dict] = []
        self._tick_scheduled = False

    def notify(self, kind: str, title: str, message: str = "", *, actions=None, ask=None,
               timeout: float | None = -1, key: str | None = None, force: bool = False,
               sound: bool = True) -> None:
        """timeout=-1 → theo cài đặt; None → không tự ẩn. key: thông báo cùng key thay cho cái cũ."""
        cfg = self.get_cfg()
        if not force and not cfg.notify_enabled:
            return
        if timeout == -1:
            timeout = None if ask else max(2, int(cfg.notify_seconds)) * (1.6 if kind == "error" else 1)
        if key:
            self.dismiss(key)
        self.pending.append(dict(kind=kind, title=title, message=message, actions=actions, ask=ask,
                                 timeout=timeout, key=key, sound=sound and cfg.notify_sound))
        self._pump()

    def dismiss(self, key: str) -> None:
        self.pending = [p for p in self.pending if p["key"] != key]
        for t in list(self.visible):
            if t.key == key:
                t.close()

    def clear(self) -> None:
        self.pending.clear()
        for t in list(self.visible):
            t.close()

    def _pump(self) -> None:
        if not self.pending:
            return
        # AI đang click/gõ → đợi xong thao tác rồi mới hiện để không cướp focus
        if self.input_busy.is_set():
            if not self._tick_scheduled:
                self._tick_scheduled = True
                self.root.after(250, self._tick)
            return
        while self.pending:
            p = self.pending.pop(0)
            while len(self.visible) >= self.MAX_VISIBLE:
                self.visible[0].close()
            self._show(p)

    def _tick(self):
        self._tick_scheduled = False
        self._pump()

    def _show(self, p: dict) -> None:
        toast = Toast(self, p["kind"], p["title"], p["message"], actions=p["actions"], ask=p["ask"],
                      timeout=p["timeout"], key=p["key"],
                      on_click=None if p["ask"] else self.on_open)
        hard, soft = self.get_avoid()
        focus = hard[0] if hard else (soft[0] if soft else None)
        hard = [inflate(r, 8) for r in hard] + [inflate(t.rect(), 4) for t in self.visible]
        fallback = (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        x, y, _ok = find_slot(toast.size(), winutil.work_areas(fallback), hard, soft, focus=focus)
        toast.show_at(x, y)
        self.visible.append(toast)
        if p["sound"]:
            winutil.beep("question" if p["ask"] else ("error" if p["kind"] == "error" else "info"))

    def _closed(self, toast: Toast) -> None:
        if toast in self.visible:
            self.visible.remove(toast)
