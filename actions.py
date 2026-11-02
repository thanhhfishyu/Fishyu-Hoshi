"""Thực hiện thao tác chuột / bàn phím, LUÔN giới hạn trong vùng đã chọn."""
from __future__ import annotations

import math
import random
import threading
import time

from typing_sim import char_delays
import winutil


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

    # ------------------------------------------------------------ helpers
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

    def drag(self, nx1, ny1, nx2, ny2):
        """Nhấn giữ ở điểm nguồn, kéo từ từ tới điểm đích, rung nhẹ rồi thả.
        Hoạt động với kéo thả HTML5, thư viện kéo thả JS (SortableJS, dnd-kit...) và thanh trượt."""
        x1, y1 = norm_to_screen(self.region, nx1, ny1)
        x2, y2 = norm_to_screen(self.region, nx2, ny2)
        self.move_to(x1, y1)
        self._sleep(self.rng.uniform(0.12, 0.25))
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
        self._sleep(0.2)

    # ------------------------------------------------------------ actions
    def click(self, nx, ny, double=False, right=False):
        x, y = norm_to_screen(self.region, nx, ny)
        self.move_to(x, y)
        self._sleep(self.rng.uniform(0.03, 0.08) if self.fast else self.rng.uniform(0.06, 0.18))
        btn = self.Button.right if right else self.Button.left
        self.ms.click(btn, 2 if double else 1)
        self.focus_point = (x, y)

    def scroll(self, nx, ny, direction: str, amount: int):
        x, y = norm_to_screen(self.region, nx, ny)
        self.move_to(x, y)
        amount = max(1, min(int(amount or 3), 15))
        dy = -1 if direction == "down" else 1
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
        self.click(nx, ny)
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
        self.click(nx, ny)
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
        self.click(nx, ny)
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
            self.click(float(action["x"]), float(action["y"]),
                       double=(t == "double_click"), right=(t == "right_click"))
            return f"{t} ({action['x']},{action['y']}) {action.get('label', '')}".strip()
        if t == "drag":
            tx = action.get("to_x", action.get("x2"))
            ty = action.get("to_y", action.get("y2"))
            if tx is None or ty is None:
                raise ValueError("drag thiếu điểm đích to_x/to_y")
            self.drag(float(action["x"]), float(action["y"]), float(tx), float(ty))
            return (f"drag ({action['x']},{action['y']}) → ({tx},{ty}) "
                    f"{action.get('label', '')}").strip()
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
