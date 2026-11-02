"""Trí nhớ dài hạn của trợ lý về người dùng (memory.json): sở thích, thói quen, tính cách…
Người dùng xem, sửa, xoá được trong Cài đặt. Không bao giờ lưu thông tin bí mật."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading

from config import config_dir

MAX_FACTS = 120

# chặn những gì trông như bí mật dù AI có lỡ gửi lên
_SECRET = re.compile(r"(m[aậ]t kh[aẩ]u|password|passcode|\bpin\b|\bcvv\b|otp|s[oố] th[eẻ]|t[aà]i kho[aả]n ng[aâ]n h[aà]ng|"
                     r"\d{9,}|\b\d{4}[ -]\d{4}[ -]\d{4})", re.IGNORECASE)


def memory_path() -> str:
    return os.path.join(config_dir(), "memory.json")


def _key(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


class MemoryStore:
    def __init__(self, path: str | None = None):
        self.path = path or memory_path()
        self.lock = threading.RLock()
        self.facts: list[dict] = []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.facts = [x for x in raw if isinstance(x, dict) and str(x.get("text", "")).strip()]
        except (OSError, ValueError, TypeError):
            self.facts = []

    def save(self) -> None:
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.facts, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def add(self, text: str, source: str = "chat") -> bool:
        text = re.sub(r"\s+", " ", str(text or "")).strip()[:200]
        if len(text) < 3 or _SECRET.search(text):
            return False
        k = _key(text)
        with self.lock:
            if any(_key(f["text"]) == k for f in self.facts):
                return False
            self.facts.append({"text": text, "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                               "source": source})
            self.facts = self.facts[-MAX_FACTS:]
            self.save()
        return True

    def add_many(self, items, source: str = "chat") -> list[str]:
        added = []
        for t in items or []:
            if isinstance(t, str) and self.add(t, source):
                added.append(t.strip())
        return added

    def remove(self, index: int) -> None:
        if 0 <= index < len(self.facts):
            self.facts.pop(index)
            self.save()

    def update(self, index: int, text: str) -> None:
        text = re.sub(r"\s+", " ", text).strip()[:200]
        if 0 <= index < len(self.facts) and text and not _SECRET.search(text):
            self.facts[index]["text"] = text
            self.save()

    def clear(self) -> None:
        self.facts = []
        self.save()

    def text(self, limit: int = 60) -> str:
        return "\n".join(f"- {f['text']}" for f in self.facts[-limit:])
