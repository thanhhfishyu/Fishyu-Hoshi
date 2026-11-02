"""Kiểm tra nén trí nhớ: tóm trò chuyện cũ theo tuần, gộp trí nhớ, gộp nhật ký, giữ dữ liệu khi AI lỗi."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-journal-")

import journal  # noqa: E402
from chat import ChatStore  # noqa: E402
from config import Config  # noqa: E402
from memory import MemoryStore  # noqa: E402


def tmp(name):
    return os.path.join(tempfile.mkdtemp(), name)


def fill_chat(store: ChatStore, start: dt.datetime, n: int, step_hours: float = 6):
    for i in range(n):
        t = (start + dt.timedelta(hours=i * step_hours)).strftime("%Y-%m-%d %H:%M")
        role = "user" if i % 2 == 0 else "assistant"
        text = "Mở nhạc chill giúp mình" if i == 0 else f"tin {i}"
        store.messages.append({"role": role, "text": text, "time": t})
    store.save()


class FakeAI:
    def __init__(self, fail_after=None):
        self.calls = []
        self.fail_after = fail_after

    def __call__(self, system, user_text):
        self.calls.append((system, user_text))
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise RuntimeError("mạng lỗi")
        if "Rewrite it into at most" in system:
            return json.dumps({"facts": ["Thích nghe nhạc chill khi làm việc", "Làm kế toán", "Hay thức khuya"]})
        if "Condense them into one shorter summary" in system:
            return json.dumps({"summary": "- Tháng này: làm báo cáo, nghe nhạc chill"})
        first = user_text.split("\n")[1] if "\n" in user_text else ""
        day = first.split("(")[1][8:10] + "/" + first.split("(")[1][5:7] if "(" in first else "??"
        return json.dumps({"summary": f"- {day}: Thanh nhờ mở nhạc chill", "facts": ["Thích nghe nhạc chill"]})


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config(user_name="Thanh", api_key="k")
        self.chat = ChatStore(tmp("chat.json"))
        self.mem = MemoryStore(tmp("memory.json"))
        self.j = journal.Journal(tmp("journal.json"))

    def test_old_messages_condensed_by_week_and_archived(self):
        fill_chat(self.chat, dt.datetime(2026, 10, 5, 9, 0), 100)      # ~25 ngày, 4 tuần
        ai = FakeAI()
        rep = journal.compact(self.cfg, self.chat, self.mem, self.j, ai)
        self.assertEqual(len(self.chat.messages), journal.KEEP_RECENT)  # chỉ còn tin gần nhất
        self.assertEqual(rep["messages"], 100 - journal.KEEP_RECENT)
        self.assertGreaterEqual(rep["weeks"], 2)
        self.assertEqual(len(self.j.entries), rep["weeks"])
        self.assertIn("nhạc chill", self.j.entries[0]["text"])
        self.assertIn("Thích nghe nhạc chill", self.mem.text())
        self.assertIn("Mở nhạc chill giúp mình", ai.calls[0][1])        # gửi AI đúng tin cũ
        arch = os.path.join(os.environ["APPDATA"], "AutoStudy", "chat_archive", "2026-10.jsonl")
        with open(arch, encoding="utf-8") as f:
            self.assertGreaterEqual(len(f.readlines()), 60)
        txt = self.j.text()
        self.assertTrue(txt.startswith("["))
        self.assertTrue(self.j.last_compact)
        # vừa nén xong → chưa tới hạn nén lại
        self.assertFalse(self.j.due(len(self.chat.messages), len(self.mem.facts)))

    def test_failure_keeps_unprocessed_messages(self):
        fill_chat(self.chat, dt.datetime(2026, 10, 5, 9, 0), 100)
        with self.assertRaises(RuntimeError):
            journal.compact(self.cfg, self.chat, self.mem, self.j, FakeAI(fail_after=1))
        # tuần đầu đã tóm xong thì được bỏ; các tuần sau còn nguyên
        self.assertGreater(len(self.chat.messages), journal.KEEP_RECENT)
        self.assertEqual(len(self.j.entries), 1)

    def test_facts_consolidated_user_facts_kept(self):
        self.mem.add("Tên con mèo là Mướp", source="user")
        for i in range(50):
            self.mem.add(f"Thích món số {i}")
        rep = journal.compact(self.cfg, self.chat, self.mem, self.j, FakeAI())
        texts = [f["text"] for f in self.mem.facts]
        self.assertIn("Tên con mèo là Mướp", texts)
        self.assertIn("Làm kế toán", texts)
        self.assertEqual(rep["facts_before"], 51)
        self.assertEqual(rep["facts_after"], 4)
        self.assertTrue(os.path.exists(self.mem.path[:-5] + ".bak.json"))

    def test_long_journal_merged_into_month(self):
        for w in range(6):
            d = dt.date(2026, 8, 3) + dt.timedelta(weeks=w)
            self.j.entries.append({"from": d.isoformat(), "to": (d + dt.timedelta(days=6)).isoformat(),
                                   "kind": "week", "text": "- x" * 600, "messages": 30})
        rep = journal.compact(self.cfg, self.chat, self.mem, self.j, FakeAI())
        self.assertGreater(rep["merged"], 0)
        self.assertTrue(any(e["kind"] == "month" for e in self.j.entries))
        self.assertLessEqual(sum(len(e["text"]) for e in self.j.entries), journal.MAX_JOURNAL_CHARS)

    def test_due_rules(self):
        self.assertFalse(self.j.due(30, 10))
        self.assertTrue(self.j.due(journal.KEEP_RECENT + journal.MIN_TO_COMPACT, 10))
        self.assertTrue(self.j.due(journal.SIZE_TRIGGER + 1, 0))
        self.j.last_compact = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        self.assertFalse(self.j.due(journal.KEEP_RECENT + journal.MIN_TO_COMPACT, 10))
        self.assertTrue(self.j.due(journal.SIZE_TRIGGER + 1, 0))       # quá dài thì vẫn nén

    def test_chat_prompt_includes_journal(self):
        from chat import build_request
        self.chat.add("user", "Nhớ hôm trước mình nhờ gì không?")
        system, _ = build_request(self.chat, self.cfg, "(none)", journal="[05/10 – 11/10] - 05/10: nhạc chill")
        self.assertIn("05/10: nhạc chill", system)

    def test_rotate_log(self):
        p = tmp("log.txt")
        with open(p, "w") as f:
            f.write("x" * 2000)
        self.assertTrue(journal.rotate_log(p, 1000))
        self.assertTrue(os.path.exists(p[:-4] + ".old.txt"))
        self.assertFalse(os.path.exists(p))


if __name__ == "__main__":
    unittest.main()
