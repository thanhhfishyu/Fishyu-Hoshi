"""Trò chuyện với trợ lý: lưu lịch sử (chat.json), dựng lời nhắc, đọc câu trả lời."""
from __future__ import annotations

import datetime as dt
import json
import os
import threading

from config import config_dir
from llm import LLMError, extract_json
from prompts import chat_prompt

MAX_SAVED = 300      # số tin nhắn giữ lại trên đĩa
CONTEXT = 24         # số tin nhắn gần nhất gửi kèm cho AI


def chat_path() -> str:
    return os.path.join(config_dir(), "chat.json")


class ChatStore:
    def __init__(self, path: str | None = None):
        self.path = path or chat_path()
        self.lock = threading.RLock()      # nén trí nhớ chạy ở luồng khác cũng sửa danh sách này
        self.messages: list[dict] = []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.messages = [m for m in raw if isinstance(m, dict) and m.get("text")]
        except (OSError, ValueError, TypeError):
            self.messages = []

    def add(self, role: str, text: str, task: dict | None = None, image: bool = False) -> dict:
        msg = {"role": role, "text": text, "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M")}
        if task:
            msg["task"] = task
        if image:
            msg["image"] = True
        with self.lock:
            self.messages.append(msg)
            self.messages = self.messages[-MAX_SAVED:]
            self.save()
        return msg

    def save(self) -> None:
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.messages, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)

    def clear(self) -> None:
        with self.lock:
            self.messages = []
            self.save()

    def transcript(self, user_name: str, assistant_name: str, limit: int = CONTEXT) -> str:
        who = {"user": user_name or "User", "assistant": assistant_name or "Fishyu"}
        lines = []
        for m in self.messages[-limit:]:
            if m["role"] not in who:
                continue
            extra = ""
            if m.get("task"):
                extra = f" [proposed task: {m['task'].get('title', '')}]"
            if m.get("image"):
                extra += " [attached a screenshot]"
            lines.append(f"{who[m['role']]} ({m.get('time', '')}): {m['text']}{extra}")
        return "\n".join(lines)


MOODS = {"happy", "think", "sad", "talk", "wave", "ask", "work", "idle"}


def build_request(store: ChatStore, cfg, tasks_summary: str, memory: str = "", status: str = "",
                  journal: str = "") -> tuple[str, str]:
    """(system, user_text) cho lượt trả lời tiếp theo. Tin cuối trong store là của người dùng."""
    now = dt.datetime.now().strftime("%A %d/%m/%Y %H:%M")
    system = chat_prompt(cfg, tasks_summary, now, memory, status, journal)
    history = store.transcript(cfg.user_name, cfg.assistant_name)
    user_text = ("Conversation so far (oldest first). Reply to the LAST message from the user.\n\n"
                 + history)
    return system, user_text


def parse_reply_full(raw: str) -> dict:
    """Đọc JSON trả lời: {reply, task, remember, mood}. Model trả chữ thường thì dùng nguyên văn."""
    try:
        data = extract_json(raw)
    except LLMError:
        text = (raw or "").strip()
        if not text:
            raise
        return {"reply": text, "task": None, "remember": [], "mood": "talk"}
    reply, task = _reply_and_task(data)
    remember = data.get("remember") or []
    if isinstance(remember, str):
        remember = [remember]
    remember = [str(x).strip() for x in remember if isinstance(x, (str, int, float)) and str(x).strip()][:5]
    mood = str(data.get("mood") or "talk").strip().lower()
    return {"reply": reply, "task": task, "remember": remember,
            "mood": mood if mood in MOODS else "talk"}


def parse_reply(raw: str) -> tuple[str, dict | None]:
    """(reply, task) — giữ cho mã cũ."""
    d = parse_reply_full(raw)
    return d["reply"], d["task"]


def _reply_and_task(data: dict) -> tuple[str, dict | None]:
    reply = str(data.get("reply") or "").strip()
    task = data.get("task")
    if isinstance(task, dict) and str(task.get("title") or "").strip():
        task = {
            "title": str(task.get("title")).strip()[:120],
            "instruction": str(task.get("instruction") or task.get("title")).strip(),
            "mode": m if (m := str(task.get("mode", "")).lower()) in ("study", "tools", "browser") else "general",
            "url": str(task.get("url") or "").strip()[:500],
            "schedule": str(task.get("schedule") or "").strip(),
        }
    else:
        task = None
    if not reply:
        reply = "Mình đề xuất giao việc này nhé." if task else "…"
    return reply, task
