"""Hẹn giờ tập trung kiểu Pomodoro: 25 phút làm — 5 phút nghỉ, sau 4 lượt nghỉ dài 15 phút (đổi được trong Cài đặt)."""
from __future__ import annotations

import time

PHASE_LABEL = {"idle": "Chưa bắt đầu", "focus": "Đang tập trung", "short": "Nghỉ ngắn", "long": "Nghỉ dài"}


class Pomodoro:
    def __init__(self, focus_min: int = 25, short_min: int = 5, long_min: int = 15, every: int = 4,
                 auto_break: bool = True):
        self.focus_min, self.short_min, self.long_min, self.every = focus_min, short_min, long_min, every
        self.auto_break = auto_break
        self.phase = "idle"
        self.ends_at = 0.0
        self.paused_left: float | None = None
        self.count = 0              # số lượt tập trung đã xong trong chu kỳ hiện tại
        self.label = ""             # đang tập trung vào việc gì (tuỳ chọn)
        self.started_at = 0.0

    # ------------------------------------------------------------ điều khiển
    def configure(self, focus_min, short_min, long_min, auto_break=True) -> None:
        self.focus_min, self.short_min, self.long_min = int(focus_min), int(short_min), int(long_min)
        self.auto_break = bool(auto_break)

    def _set(self, phase: str, minutes: float, now: float | None = None) -> None:
        now = now if now is not None else time.time()
        self.phase, self.paused_left = phase, None
        self.started_at = now
        self.ends_at = now + minutes * 60

    def start_focus(self, label: str = "", now: float | None = None) -> None:
        self.label = label.strip()
        self._set("focus", self.focus_min, now)

    def start_break(self, long: bool | None = None, now: float | None = None) -> None:
        if long is None:
            long = self.count > 0 and self.count % self.every == 0
        self._set("long" if long else "short", self.long_min if long else self.short_min, now)

    def pause(self, now: float | None = None) -> None:
        if self.phase != "idle" and self.paused_left is None:
            self.paused_left = max(0.0, self.ends_at - (now if now is not None else time.time()))

    def resume(self, now: float | None = None) -> None:
        if self.paused_left is not None:
            self.ends_at = (now if now is not None else time.time()) + self.paused_left
            self.paused_left = None

    def stop(self) -> None:
        self.phase, self.paused_left, self.label = "idle", None, ""

    def skip(self, now: float | None = None) -> str | None:
        """Bỏ qua phần còn lại của lượt hiện tại (lượt tập trung bỏ dở không được tính)."""
        if self.phase == "focus":
            self.start_break(now=now)
            return "skipped_focus"
        if self.phase in ("short", "long"):
            self.stop()
            return "skipped_break"
        return None

    @property
    def paused(self) -> bool:
        return self.paused_left is not None

    @property
    def active(self) -> bool:
        return self.phase != "idle"

    # ------------------------------------------------------------ thời gian
    def remaining(self, now: float | None = None) -> float:
        if self.phase == "idle":
            return 0.0
        if self.paused_left is not None:
            return self.paused_left
        return max(0.0, self.ends_at - (now if now is not None else time.time()))

    def total(self) -> float:
        return {"focus": self.focus_min, "short": self.short_min, "long": self.long_min}.get(self.phase, 0) * 60

    def progress(self, now: float | None = None) -> float:
        tot = self.total()
        return 0.0 if not tot else max(0.0, min(1.0, 1 - self.remaining(now) / tot))

    def text(self, now: float | None = None) -> str:
        if self.phase == "idle":
            return f"{self.focus_min:02d}:00"
        s = int(round(self.remaining(now)))
        return f"{s // 60:02d}:{s % 60:02d}"

    def tick(self, now: float | None = None) -> str | None:
        """Gọi mỗi giây. Trả về sự kiện khi hết giờ: "focus_done" | "break_done"."""
        now = now if now is not None else time.time()
        if self.phase == "idle" or self.paused_left is not None or now < self.ends_at:
            return None
        if self.phase == "focus":
            self.count += 1
            if self.auto_break:
                self.start_break(now=now)
            else:
                self.phase = "idle"
            return "focus_done"
        self.phase = "idle"
        return "break_done"
