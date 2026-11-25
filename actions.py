"""Thực hiện thao tác chuột / bàn phím, LUÔN giới hạn trong vùng đã chọn."""
from __future__ import annotations

import math
import random
import threading
import time

from typing_sim import char_delays
import winutil


# loại phần tử không "hút" cú bấm lệch (ô chữ lớn, vùng nền…)
SNAP_SKIP = {"Document", "Text", "MenuBar", "Header"}


class OutOfRegion(Exception):
    pass


class Stopped(Exception):
    pass


# Chỉ cho phép các phím "an toàn" — không có Alt+Tab, Win, Alt+F4, Ctrl+W...
ALLOWED_KEYS = {
    "enter", "tab", "backspace", "delete", "space", "esc",
    "up", "down", "left", "right", "page_up", "page_down", "home", "end",
    "ctrl+a", "shift+tab", "ctrl+home", "ctrl+end",
}
# "Việc chung" cần thêm phím soạn thảo / sao chép. Vẫn không có phím đóng cửa sổ, chuyển app, Win.
GENERAL_KEYS = ALLOWED_KEYS | {
    "f2", "f5",
    "ctrl+c", "ctrl+v", "ctrl+x", "ctrl+z", "ctrl+y", "ctrl+f", "ctrl+s",
    "ctrl+b", "ctrl+i", "ctrl+u", "ctrl+enter", "shift+enter",
    "shift+up", "shift+down", "shift+left", "shift+right",
}
KEY_ALIASES = {"return": "enter", "escape": "esc", "pageup": "page_up",
               "pagedown": "page_down", "arrowup": "up", "arrowdown": "down",
               "arrowleft": "left", "arrowright": "right", "del": "delete"}


def normalize_key(name: str) -> str:
    k = name.strip().lower().replace(" ", "")
    parts = [KEY_ALIASES.get(p, p) for p in k.split("+")]
    return "+".join(parts)


def norm_to_screen(region, nx: float, ny: float, margin: int = 2) -> tuple[int, int]:
    """Đổi toạ độ 0-1000 của ảnh sang pixel màn hình; chặn nếu nằm ngoài vùng."""
    if not (0 <= nx <= 1000 and 0 <= ny <= 1000):
        raise OutOfRegion(f"toạ độ ({nx}, {ny}) nằm ngoài vùng")
    left, top, w, h = region
    x = left + round(nx / 1000 * w)
    y = top + round(ny / 1000 * h)
    x = min(max(x, left + margin), left + w - 1 - margin)
    y = min(max(y, top + margin), top + h - 1 - margin)
    return x, y


COORD_MODES = ("normal", "swap", "pixels")


def convert_coords(nx: float, ny: float, mode: str = "normal", image_size: tuple[int, int] | None = None
                   ) -> tuple[float, float]:
    """Toạ độ AI trả về → thang 0–1000 chuẩn của app.
    normal: x, y đã là 0–1000. swap: model quen viết [y, x] (vd. vài model Gemini cũ). pixels: model đếm theo pixel
    của ảnh được gửi (nhiều model kiểu OpenAI / Qwen)."""
    nx, ny = float(nx), float(ny)
    if mode == "swap":
        nx, ny = ny, nx
    elif mode == "pixels" and image_size and image_size[0] > 0 and image_size[1] > 0:
        nx, ny = nx * 1000 / image_size[0], ny * 1000 / image_size[1]
    return nx, ny


def looks_like_pixels(nx: float, ny: float, image_size: tuple[int, int] | None) -> bool:
    """AI đưa số > 1000 nhưng vẫn nằm trong kích thước ảnh → gần như chắc chắn là toạ độ pixel."""
    if not image_size:
        return False
    w, h = image_size
    return (nx > 1000 or ny > 1000) and 0 <= nx <= w and 0 <= ny <= h and max(w, h) > 1000


class Executor:
    def __init__(self, region, stop_event: threading.Event, wpm_min: int, wpm_max: int, log,
                 fast: bool = False, allowed_keys: set[str] | None = None,
                 input_busy: threading.Event | None = None, allow_apps: bool = False,
                 fit_windows: bool = True):
        from pynput.keyboard import Controller as KB, Key
        from pynput.mouse import Button, Controller as MS

        self.region = region
        self.stop = stop_event
        self.wpm = (wpm_min, wpm_max)
        self.log = log
        self.kb, self.ms = KB(), MS()
        self.Key, self.Button = Key, Button
        self.rng = random.Random()
        self.fast = fast
        self.allowed_keys = allowed_keys or ALLOWED_KEYS
        # bật trong lúc đang điều khiển chuột/phím — app hoãn hiện thông báo để không cướp focus
        self.input_busy = input_busy or threading.Event()
        self.focus_point: tuple[int, int] | None = None   # nơi click gần nhất (cửa sổ nhận phím)
        self.allow_apps = allow_apps        # Việc chung: được mở / chuyển ứng dụng
        self.elements: dict = {}            # phần tử giao diện (UI Automation) của bước hiện tại, theo id
        self.fit_windows = fit_windows      # mở xong thì đưa cửa sổ vào khớp vùng làm việc
        self.coord_mode = "normal"          # cách model viết toạ độ (xem convert_coords); "Kiểm tra bấm" có thể đổi
        self.image_size: tuple[int, int] | None = None   # kích thước ảnh vừa gửi cho AI
        self.marks: list[tuple[str, int, int]] = []      # chỗ vừa bấm / kéo trong bước này (vẽ lên ảnh bước sau)
        self.notes: list[str] = []                       # ghi chú cho AI (vd. đã đổi toạ độ pixel)
        self.verify_drops = True            # thả không ăn thì thử quanh đích (cần chụp được màn hình)
        self.drag_memory = None             # dragmem.DragMemory — app gắn vào khi chạy thật
        self.dpi_scale = winutil.dpi_scale() if hasattr(winutil, "dpi_scale") else 1.0
        self._shield_logged = False

    # ------------------------------------------------------------ helpers
    def to_screen(self, nx, ny) -> tuple[int, int]:
        """Toạ độ AI → pixel màn hình (theo cách viết toạ độ của model), chặn nếu ngoài vùng."""
        nx, ny = float(nx), float(ny)
        if self.coord_mode != "pixels" and looks_like_pixels(nx, ny, self.image_size):
            self.coord_mode = "pixels"
            msg = (f"note: ({nx:g}, {ny:g}) looked like pixel coordinates of the {self.image_size[0]}x"
                   f"{self.image_size[1]} screenshot — converted. Please use the 0-1000 scale.")
            self.notes.append(msg)
            self.log("   (AI đưa toạ độ theo pixel ảnh — từ giờ tự đổi sang thang 0–1000)")
        nx, ny = convert_coords(nx, ny, self.coord_mode, self.image_size)
        return norm_to_screen(self.region, nx, ny)

    def _shield(self, points):
        """Cửa sổ của Fishyu (ẩn khỏi ảnh AI) đang che chỗ bấm thì cho bấm xuyên qua."""
        guard = winutil.click_through_own(points)

        class _Ctx:
            def __enter__(_self):
                n = guard.__enter__()
                if n and not self._shield_logged:
                    self._shield_logged = True
                    self.log("   (bảng theo dõi / thông báo của app đang che chỗ bấm — cho bấm xuyên qua)")
                return n

            def __exit__(_self, *exc):
                return guard.__exit__(*exc)
        return _Ctx()

    def _check(self):
        if self.stop.is_set():
            raise Stopped()

    def _sleep(self, s: float):
        end = time.time() + s
        while time.time() < end:
            self._check()
            time.sleep(min(0.05, max(0, end - time.time())))

    def center(self) -> tuple[int, int]:
        left, top, w, h = self.region
        return left + w // 2, top + h // 2

    def focus_target(self) -> tuple[int, int]:
        """Điểm dùng để xác định cửa sổ phải đang nhận bàn phím: chỗ vừa click (nếu có), không
        thì giữa vùng. Quan trọng khi vùng rộng chứa nhiều cửa sổ (vd. toàn màn hình)."""
        return self.focus_point or self.center()

    def _move_raw(self, x: int, y: int):
        if winutil.IS_WIN:
            winutil.mouse_move_abs(x, y)
        else:
            self.ms.position = (x, y)

    def _left(self, down: bool):
        if winutil.IS_WIN:
            winutil.mouse_left(down)
        elif down:
            self.ms.press(self.Button.left)
        else:
            self.ms.release(self.Button.left)

    def move_to(self, x: int, y: int, slow: bool = False):
        """Di chuột theo đường cong mượt, tốc độ thay đổi như tay người."""
        sx, sy = self.ms.position
        dist = math.hypot(x - sx, y - sy)
        steps = max(8, min(45, int(dist / 18)))
        if self.fast and not slow:
            steps = max(5, min(20, int(dist / 40)))
        if slow:  # khi đang kéo: nhiều bước hơn để trang kịp nhận dragover
            steps = max(25, min(90, int(dist / 8)))
        # điểm điều khiển lệch nhẹ khỏi đường thẳng
        cx = (sx + x) / 2 + self.rng.uniform(-0.15, 0.15) * dist
        cy = (sy + y) / 2 + self.rng.uniform(-0.15, 0.15) * dist
        for i in range(1, steps + 1):
            self._check()
            t = i / steps
            t = t * t * (3 - 2 * t)  # ease in-out
            px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * x
            py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * y
            self._move_raw(round(px), round(py))
            time.sleep(self.rng.uniform(0.012, 0.025) if slow else self.rng.uniform(0.006, 0.014))
        self._move_raw(x, y)

    def drag(self, nx1, ny1, nx2, ny2) -> str:
        """Nhấn giữ ở điểm nguồn, kéo từ từ tới điểm đích, rung nhẹ rồi thả.
        Hoạt động với kéo thả HTML5, thư viện kéo thả JS (SortableJS, dnd-kit...) và thanh trượt.
        Thả mà trang không đổi gì (ô đích nhỏ, nhắm lệch) → kéo lại, thả ở vài điểm quanh đích; điểm nào ăn thì nhớ
        theo app / trang web để lần sau thử trước. Trả về ghi chú cho AI ("" nếu không có gì đáng nói)."""
        x1, y1 = self.to_screen(nx1, ny1)
        x2, y2 = self.to_screen(nx2, ny2)
        self.marks += [("from", x1, y1), ("to", x2, y2)]
        mem = self.drag_memory if self.verify_drops else None
        key = self._drag_key(x2, y2) if mem else ""
        learned = mem.offset(key) if mem else None
        tries = mem.candidates(key, self.dpi_scale) if mem else [(0, 0)]
        for i, (dx, dy) in enumerate(tries):
            tx, ty = self._inside(x2 + dx, y2 + dy)
            before = self._grab_spots(x1, y1, x2, y2) if mem else None
            self._drag_once(x1, y1, tx, ty)
            if before is None:
                return ""
            if self._spots_changed(before, x1, y1, x2, y2):
                off = (tx - x2, ty - y2)
                if off != (learned or (0, 0)):
                    mem.remember(key, *off)
                if off != (0, 0):
                    self.marks[-1] = ("to", tx, ty)
                    self.log(f"   ✓ thả trúng khi lệch ({off[0]:+d}, {off[1]:+d}) px — đã nhớ cho {key}")
                    return (f"the drop only took effect {off[0]:+d},{off[1]:+d} px away from your target "
                            "(the app retried around it and remembered this for this app/site)")
                return ""
            if i + 1 < len(tries):
                nx, ny = tries[i + 1]
                self.log(f"   ↻ thả chưa ăn — kéo lại, thả lệch ({nx:+d}, {ny:+d}) px")
        self.log("   ✗ thả nhiều chỗ quanh đích vẫn không ăn")
        return (f"the drop had NO visible effect, even after {len(tries)} tries around the target — check the "
                "target, or use the click-item-then-click-target method")

    def _drag_once(self, x1, y1, x2, y2):
        self.move_to(x1, y1)
        self._sleep(self.rng.uniform(0.12, 0.25))
        with self._shield([(x1, y1), (x2, y2)]):
            self._drag_held(x1, y1, x2, y2)
        self._sleep(0.2)

    def _inside(self, x: int, y: int) -> tuple[int, int]:
        left, top, w, h = self.region
        return min(max(x, left + 2), left + w - 3), min(max(y, top + 2), top + h - 3)

    def _drag_key(self, x: int, y: int) -> str:
        import dragmem
        try:
            import apps
            hwnd = winutil.target_root_at(x, y)
            win = apps.window_info(hwnd) if hwnd else None
            return dragmem.site_key(getattr(win, "process", ""), getattr(win, "title", ""))
        except Exception:  # noqa: BLE001
            return dragmem.site_key("", "")

    SPOT = 70   # nửa cạnh ô vuông quanh nguồn / đích dùng để biết thả có ăn không

    def _spot(self, x, y):
        return (x - self.SPOT, y - self.SPOT, 2 * self.SPOT, 2 * self.SPOT)

    def _grab_spots(self, x1, y1, x2, y2):
        try:
            import capture
            return [capture.grab(self._spot(x1, y1)), capture.grab(self._spot(x2, y2))]
        except Exception:  # noqa: BLE001 — không chụp được thì thôi kiểm tra
            return None

    def _spots_changed(self, before, x1, y1, x2, y2) -> bool:
        import capture
        left, top, w, h = self.region                  # đưa chuột ra chỗ khác để hiệu ứng rê chuột không tính
        away = (x2 + 3 * self.SPOT, y2) if x2 + 3 * self.SPOT < left + w else (x2 - 3 * self.SPOT, y2)
        self._move_raw(*self._inside(*away))
        self._sleep(0.35)
        try:
            after = [capture.grab(self._spot(x1, y1)), capture.grab(self._spot(x2, y2))]
        except Exception:  # noqa: BLE001
            return True
        return any(capture.diff_pixels(a, b) >= 25 for a, b in zip(before, after))

    def _drag_held(self, x1, y1, x2, y2):
        self._left(True)
        try:
            self._sleep(self.rng.uniform(0.2, 0.35))   # giữ chuột một chút để trang nhận "bắt đầu kéo"
            for d in (3, 6, 10):                          # vượt ngưỡng kéo của trình duyệt
                self._move_raw(x1 + d, y1 + d // 2)
                time.sleep(0.04)
            self.move_to(x2, y2, slow=True)
            for d in (3, -3, 2, 0):                       # rê trên đích để kích hoạt dragover
                self._move_raw(x2 + d, y2 + (d // 2))
                time.sleep(0.06)
            self._sleep(self.rng.uniform(0.15, 0.3))
        finally:
            self._left(False)                             # luôn nhả chuột kể cả khi bị dừng

    # ------------------------------------------------------------ actions
    def click(self, nx, ny, double=False, right=False, raw: bool = False):
        """raw=True: (nx, ny) đã là thang 0–1000 chuẩn của app (vd. tâm phần tử giao diện), không đổi theo model."""
        x, y = norm_to_screen(self.region, nx, ny) if raw else self.to_screen(nx, ny)
        self.click_px(x, y, double, right)

    def click_px(self, x: int, y: int, double=False, right=False):
        self.move_to(x, y)
        self._sleep(self.rng.uniform(0.03, 0.08) if self.fast else self.rng.uniform(0.06, 0.18))
        btn = self.Button.right if right else self.Button.left
        with self._shield([(x, y)]):
            self.ms.click(btn, 2 if double else 1)
        self.focus_point = (x, y)
        self.marks.append(("click", x, y))

    def snap(self, x: int, y: int, max_px: int = 14):
        """Cú bấm theo toạ độ rơi sát mép (không trúng) một nút / ô đọc được qua UI Automation → kéo vào giữa nó.
        Trả về (x, y, phần tử hoặc None)."""
        best, best_d = None, max_px + 1
        for e in self.elements.values():
            if not getattr(e, "enabled", True) or e.kind in SNAP_SKIP:
                continue
            x1, y1, x2, y2 = e.rect
            if x2 - x1 > 400 or y2 - y1 > 200:          # vùng lớn (khung, bảng) — không hút
                continue
            if x1 <= x <= x2 and y1 <= y <= y2:
                return x, y, None                       # đã trúng một phần tử → giữ nguyên
            dx = max(x1 - x, 0, x - x2)
            dy = max(y1 - y, 0, y - y2)
            d = math.hypot(dx, dy)
            if d < best_d:
                best, best_d = e, d
        if best is None:
            return x, y, None
        cx, cy = best.center
        return cx, cy, best

    def scroll(self, nx, ny, direction: str, amount: int):
        x, y = self.to_screen(nx, ny)
        self.move_to(x, y)
        amount = max(1, min(int(amount or 3), 15))
        dy = -1 if direction == "down" else 1
        with self._shield([(x, y)]):
            for _ in range(amount):
                self._check()
                self.ms.scroll(0, dy)
                time.sleep(self.rng.uniform(0.04, 0.09))

    def _ensure_focus(self):
        cx, cy = self.focus_target()
        if not winutil.foreground_is_window_at(cx, cy):
            raise OutOfRegion("Cửa sổ đang nhận bàn phím không phải cửa sổ trong vùng — bỏ qua để an toàn")

    def key(self, name: str):
        k = normalize_key(name)
        if k not in self.allowed_keys:
            raise OutOfRegion(f"phím '{name}' không được phép")
        self._ensure_focus()
        parts = k.split("+")
        mods = [getattr(self.Key, p) for p in parts[:-1]]
        last = parts[-1]
        main = getattr(self.Key, last) if hasattr(self.Key, last) else last
        for m in mods:
            self.kb.press(m)
        try:
            self.kb.press(main)
            time.sleep(self.rng.uniform(0.04, 0.09))
            self.kb.release(main)
        finally:
            for m in reversed(mods):
                self.kb.release(m)

    def type_text(self, text: str):
        """Gõ từng ký tự với nhịp tự nhiên. Trên Windows mọi ký tự đi bằng sự kiện Unicode và bộ gõ tiếng Việt
        (Telex của Windows, Unikey…) được tạm tắt trong lúc gõ, nên chữ có dấu ra đúng thứ tự, không bị biến đổi."""
        self._ensure_focus()
        text = text.replace("\r\n", "\n")
        delays = char_delays(text, *self.wpm, rng=self.rng)
        cx, cy = self.focus_target()
        ime = winutil.ime_pause() if winutil.IS_WIN else None
        try:
            for i, (ch, d) in enumerate(zip(text, delays)):
                self._sleep(d)
                if i % 8 == 0 and not winutil.foreground_is_window_at(cx, cy):
                    raise OutOfRegion("Cửa sổ mất focus giữa chừng — dừng gõ")
                if ch == "\n":
                    self.kb.press(self.Key.enter)
                    self.kb.release(self.Key.enter)
                elif ch == "\t":
                    self.kb.press(self.Key.tab)
                    self.kb.release(self.Key.tab)
                elif winutil.IS_WIN:
                    winutil.send_unicode_text(ch)
                else:
                    self.kb.type(ch)
        finally:
            if ime is not None:
                winutil.ime_resume(ime)

    def run(self, action: dict) -> str:
        """Thực hiện 1 action do model trả về. Trả về mô tả ngắn để ghi log."""
        self._check()
        self.input_busy.set()
        try:
            return self._run(action)
        finally:
            self.input_busy.clear()

    # ------------------------------------------------------------ mở / chuyển ứng dụng
    def _full_screen_region(self) -> bool:
        left, top, w, h = self.region
        sl, st, sw, sh = winutil.primary_screen()
        return left <= sl + 2 and top <= st + 2 and w >= sw - 4 and h >= sh - 4

    def _use_window(self, win) -> str:
        """Đưa cửa sổ lên trước, khớp vào vùng (nếu được), và nhận nó làm nơi gõ phím."""
        import apps
        ok = apps.bring_to_front(win.hwnd)
        fitted = False
        if self.fit_windows and not self._full_screen_region():
            apps.fit_to_region(win.hwnd, self.region)
            apps.bring_to_front(win.hwnd)
            fitted = True
        info = apps.window_info(win.hwnd) or win
        x, y, w, h = info.rect
        cx, cy = x + w // 2, y + h // 2
        left, top, rw, rh = self.region
        if left <= cx < left + rw and top <= cy < top + rh:
            self.focus_point = (cx, cy)
        else:
            self.focus_point = None
        where = "đã đưa vào vùng làm việc" if fitted else (
            "nằm trong vùng" if self.focus_point else "NẰM NGOÀI vùng làm việc — bạn sẽ không thấy nó")
        return f"\"{info.title[:60]}\" ({where}{'' if ok else ', Windows chưa cho đưa lên trước'})"

    def switch_app(self, name: str) -> str:
        import apps
        if not self.allow_apps:
            raise OutOfRegion("việc này không được phép mở / chuyển ứng dụng")
        win = apps.find_window(name)
        if not win:
            raise ValueError(f"không thấy cửa sổ nào khớp \"{name}\" — thử open_app")
        return "chuyển sang " + self._use_window(win)

    def open_app(self, name: str) -> str:
        import apps
        if not self.allow_apps:
            raise OutOfRegion("việc này không được phép mở / chuyển ứng dụng")
        name = str(name or "").strip()[:60]
        if apps.is_blocked(name):
            raise OutOfRegion(f"không được tự mở \"{name}\" (ứng dụng hệ thống) — hãy hỏi người dùng")
        win = apps.find_window(name)
        if win:  # đã mở sẵn (kể cả đang thu nhỏ) → dùng luôn
            return "mở lại cửa sổ có sẵn " + self._use_window(win)
        before = {w.hwnd for w in apps.list_windows()}
        exe = apps.ALIASES.get(apps.normalize(name))
        started = bool(exe) and apps.shell_open(exe)
        if not started:
            self.input_busy.set()
            started = apps.open_via_start(self.kb, self.Key, name, self._sleep)
        if not started:
            raise ValueError(f"không mở được \"{name}\" (menu Start không nhận lệnh) — hỏi người dùng")
        # chờ cửa sổ mới xuất hiện
        end = time.time() + 15
        while time.time() < end:
            self._sleep(0.5)
            wins = apps.list_windows()
            fresh = [w for w in wins if w.hwnd not in before]
            win = apps.find_window(name, fresh) or (fresh[0] if fresh else None)
            if win:
                self._sleep(0.8)  # để app vẽ xong cửa sổ
                return "đã mở " + self._use_window(win)
        raise ValueError(f"đã gọi mở \"{name}\" nhưng chưa thấy cửa sổ mới sau 15 giây")

    # ------------------------------------------------------------ thao tác theo phần tử giao diện
    def _element(self, action: dict):
        try:
            eid = int(action.get("id"))
        except (TypeError, ValueError):
            raise ValueError("thiếu id phần tử") from None
        e = self.elements.get(eid)
        if e is None:
            raise ValueError(f"không có phần tử [{eid}] trong danh sách mới nhất — xem lại danh sách")
        if not e.enabled:
            raise ValueError(f"phần tử [{eid}] đang bị vô hiệu hoá")
        return e

    def _norm_center(self, e) -> tuple[float, float]:
        import uia
        return uia.to_norm(self.region, *e.center)

    def click_element(self, action: dict) -> str:
        import uia
        e = self._element(action)
        label = f'[{e.id}] {e.kind} "{e.name[:40]}"'
        if e.kind not in ("Edit", "Document", "Cell", "Slider"):
            how = uia.do_click(e)
            if how:
                self.focus_point = e.center
                return f"{how} {label}"
        nx, ny = self._norm_center(e)
        self.click(nx, ny, raw=True)
        return f"click {label}"

    def set_text(self, action: dict) -> str:
        import uia
        e = self._element(action)
        text = str(action.get("text", ""))
        label = f'[{e.id}] {e.kind} "{e.name[:40]}"'
        if uia.do_set_text(e, text):
            self.focus_point = e.center
            return f"điền {len(text)} ký tự vào {label}"
        nx, ny = self._norm_center(e)       # không hỗ trợ điền thẳng → bấm vào rồi gõ như người
        self.click(nx, ny, raw=True)
        self._sleep(0.15)
        if "ctrl+a" in self.allowed_keys:   # thay toàn bộ nội dung cũ, giống điền thẳng
            self.key("ctrl+a")
        self.type_text(text)
        return f"gõ {len(text)} ký tự vào {label}"

    def select_element(self, action: dict) -> str:
        import uia
        e = self._element(action)
        if uia.do_select(e):
            return f'chọn [{e.id}] {e.kind} "{e.name[:40]}"'
        nx, ny = self._norm_center(e)
        self.click(nx, ny, raw=True)
        return f'click chọn [{e.id}] {e.kind} "{e.name[:40]}"'

    def _run(self, action: dict) -> str:
        t = str(action.get("type", "")).lower()
        if t == "click_element":
            return self.click_element(action)
        if t == "set_text":
            return self.set_text(action)
        if t == "select_element":
            return self.select_element(action)
        if t in ("open_app", "switch_app"):
            name = str(action.get("name") or action.get("app") or action.get("text") or "")
            return self.open_app(name) if t == "open_app" else self.switch_app(name)
        if t in ("click", "double_click", "right_click"):
            x, y = self.to_screen(action["x"], action["y"])
            x, y, near = self.snap(x, y) if self.elements else (x, y, None)
            self.click_px(x, y, double=(t == "double_click"), right=(t == "right_click"))
            out = f"{t} ({action['x']},{action['y']}) {action.get('label', '')}".strip()
            if near is not None:
                out += f' — was just outside [{near.id}] {near.kind} "{near.name[:30]}", clicked its center'
            return out
        if t == "drag":
            tx = action.get("to_x", action.get("x2"))
            ty = action.get("to_y", action.get("y2"))
            if tx is None or ty is None:
                raise ValueError("drag thiếu điểm đích to_x/to_y")
            note = self.drag(float(action["x"]), float(action["y"]), float(tx), float(ty))
            return (f"drag ({action['x']},{action['y']}) → ({tx},{ty}) "
                    f"{action.get('label', '')}".strip() + (f" — {note}" if note else ""))
        if t == "type":
            text = str(action.get("text", ""))
            self.type_text(text)
            preview = text[:60].replace("\n", " ")
            return f"type {len(text)} ký tự: \"{preview}{'…' if len(text) > 60 else ''}\""
        if t == "key":
            self.key(str(action.get("key", "")))
            return f"key {action.get('key')}"
        if t == "scroll":
            x = float(action.get("x", 500))
            y = float(action.get("y", 500))
            self.scroll(x, y, str(action.get("direction", "down")).lower(),
                        int(action.get("amount", 3)))
            return f"scroll {action.get('direction', 'down')} x{action.get('amount', 3)}"
        if t == "wait":
            s = max(0.0, min(float(action.get("seconds", 1)), 15.0))
            self._sleep(s)
            return f"wait {s:.0f}s"
        raise ValueError(f"không biết action '{t}'")
