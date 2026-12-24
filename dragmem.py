"""Nhớ cách thả trúng ô kéo thả nhỏ.

Ô đích của bài kéo thả thường nhỏ, AI nhắm lệch vài pixel là thả trượt. Khi thả mà trang không đổi gì, app tự kéo
lại và thả ở vài điểm quanh đích; điểm lệch nào ăn thì ghi nhớ theo ứng dụng / trang web để lần sau thử nó trước.
Lưu ở drag_tips.json trong thư mục dữ liệu, chỉ là vài con số.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

from config import config_dir

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "coccoc.exe", "browser.exe",
            "vivaldi.exe"}
# điểm thử quanh đích (pixel), ưu tiên lệch dọc: ô thả thường rộng nhưng thấp
RING = [(0, 8), (0, -8), (10, 0), (-10, 0), (0, 16), (0, -16)]
MAX_RETRIES = 4


def site_key(process: str, title: str) -> str:
    """Khoá ghi nhớ: tên chương trình; với trình duyệt thêm tên trang (thường nằm ngay trước tên trình duyệt)."""
    proc = (process or "?").lower()
    if proc in BROWSERS:
        # Chrome/Edge ngăn bằng " - ", Firefox bằng " — " (gạch dài), vài trình duyệt dùng " – "
        parts = [p.strip() for p in re.split(r" [-\u2013\u2014] ", title or "") if p.strip()]
        site = parts[-2] if len(parts) >= 2 else ""
        return f"{proc}|{site[:40].lower()}"
    return proc


class DragMemory:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(config_dir(), "drag_tips.json")
        self.lock = threading.Lock()
        self.tips: dict[str, dict] = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.tips = {k: v for k, v in data.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            pass

    def offset(self, key: str) -> tuple[int, int] | None:
        t = self.tips.get(key)
        if not t:
            return None
        return int(t.get("dx", 0)), int(t.get("dy", 0))

    def candidates(self, key: str, scale: float = 1.0) -> list[tuple[int, int]]:
        """Thứ tự thả thử: chỗ đã từng ăn (nếu có), đúng chỗ AI nhắm, rồi vòng quanh."""
        learned = self.offset(key)
        ring = [(round(dx * scale), round(dy * scale)) for dx, dy in RING]
        out = [learned] if learned and learned != (0, 0) else []
        for c in [(0, 0)] + ring:
            if c not in out:
                out.append(c)
        return out[:MAX_RETRIES + 1]

    def remember(self, key: str, dx: int, dy: int) -> None:
        with self.lock:
            t = self.tips.get(key) or {}
            same = (int(t.get("dx", 0)), int(t.get("dy", 0))) == (dx, dy)
            self.tips[key] = {"dx": dx, "dy": dy, "wins": (int(t.get("wins", 0)) + 1) if same else 1,
                              "updated": time.strftime("%Y-%m-%d %H:%M")}
            self._save()

    def forget(self, key: str) -> None:
        with self.lock:
            if self.tips.pop(key, None) is not None:
                self._save()

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.tips, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass
