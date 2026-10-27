"""Hiển thị nhân vật động trong Tk: chuyển khung PIL thành ảnh Tk (có bộ nhớ đệm) và chạy hoạt ảnh."""
from __future__ import annotations

import base64
import io
import tkinter as tk

from PIL import Image

import skins

try:  # Pillow trên Windows có sẵn ImageTk; không có thì dùng PNG base64 (chậm hơn một chút)
    from PIL import ImageTk
except ImportError:  # pragma: no cover
    ImageTk = None


def to_tk(im: Image.Image, master) -> tk.PhotoImage:
    if ImageTk is not None:
        try:
            return ImageTk.PhotoImage(im, master=master)
        except Exception:  # noqa: BLE001 — thiếu _imagingtk
            pass
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return tk.PhotoImage(master=master, data=base64.b64encode(buf.getvalue()))


class Gallery:
    """Bộ nhớ đệm ảnh Tk theo (gói, trạng thái, chiều cao). Một gói dùng chung cho mọi Sprite."""

    def __init__(self, root: tk.Misc, skin: skins.Skin, bg: str | None = None):
        self.root, self.skin = root, skin
        self.bg = bg
        self._cache: dict = {}

    def set_skin(self, skin: skins.Skin, bg: str | None = None):
        self.skin, self.bg = skin, bg
        self._cache.clear()

    def _bg_rgb(self):
        if not self.bg:
            return None
        h = self.bg.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)

    def frames(self, state: str, height: int):
        key = (self.skin.id, state, height)
        if key not in self._cache:
            try:
                frs, spec = self.skin.frames(state)
            except Exception:  # noqa: BLE001 — gói lỗi: dùng nhân vật có sẵn
                frs, spec = skins.builtin().frames(state)
            bg = self._bg_rgb()
            imgs = []
            for f in frs:
                im = skins.scale_frame(f, height)
                if bg:  # trộn sẵn lên màu nền: Tk vẽ viền mờ của PNG trong suốt không đẹp trên mọi nền
                    base = Image.new("RGBA", im.size, bg)
                    base.alpha_composite(im)
                    im = base
                imgs.append(to_tk(im, self.root))
            self._cache[key] = (imgs, spec)
        return self._cache[key]

    def avatar(self, size: int) -> tk.PhotoImage:
        key = (self.skin.id, "@avatar", size)
        if key not in self._cache:
            try:
                im = self.skin.avatar_image(size)
            except Exception:  # noqa: BLE001
                im = skins.builtin().avatar_image(size)
            self._cache[key] = to_tk(im, self.root)
        return self._cache[key]

    def icon(self, size: int) -> tk.PhotoImage:
        key = (self.skin.id, "@icon", size)
        if key not in self._cache:
            try:
                im = self.skin.icon_image(size)
            except Exception:  # noqa: BLE001
                im = skins.builtin().icon_image(size)
            self._cache[key] = to_tk(im, self.root)
        return self._cache[key]


class Sprite:
    """Nhân vật động đặt trong một khung Tk. `base` là trạng thái nền (idle / work / sleep);
    `play(state, hold)` chạy một trạng thái trong `hold` giây rồi trở về nền."""

    def __init__(self, parent, gallery: Gallery, height: int, bg: str, base: str = "idle"):
        self.gallery, self.height = gallery, height
        self.label = tk.Label(parent, bg=bg, bd=0, highlightthickness=0)
        self.base = base
        self.state = base
        self._i = 0
        self._after = None
        self._until = None
        self._alive = True
        self.label.bind("<Destroy>", lambda e: self._dead(), add="+")
        self._show(base)

    def _dead(self):
        self._alive = False
        if self._after:
            try:
                self.label.after_cancel(self._after)
            except tk.TclError:
                pass

    def set_base(self, state: str):
        self.base = state
        if self._until is None and self.state != state:
            self._show(state)

    def play(self, state: str, hold: float | None = 3.0):
        if self._until:
            self.label.after_cancel(self._until)
        self._until = None
        if hold:
            self._until = self.label.after(int(hold * 1000), self._back)
        self._show(state)

    def _back(self):
        self._until = None
        self._show(self.base)

    def _show(self, state: str):
        if not self._alive:
            return
        self.state, self._i = state, 0
        if self._after:
            self.label.after_cancel(self._after)
            self._after = None
        self._tick()

    def _tick(self):
        if not self._alive:
            return
        imgs, spec = self.gallery.frames(self.state, self.height)
        if not imgs:
            return
        if self._i >= len(imgs):
            if not spec.loop:
                self._show(spec.next if spec.next != self.state else self.base)
                return
            self._i = 0
        self.label.configure(image=imgs[self._i])
        self.label.image = imgs[self._i]
        self._i += 1
        self._after = self.label.after(max(16, int(1000 / spec.fps)), self._tick)
