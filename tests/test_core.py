"""Kiểm tra phần logic không cần màn hình: chạy `python -m unittest discover -s tests`."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-test-")

import chat  # noqa: E402
import tasks  # noqa: E402
from actions import GENERAL_KEYS, ALLOWED_KEYS, normalize_key  # noqa: E402
from config import Config  # noqa: E402
from notify import find_slot, intersects  # noqa: E402


class SlotTests(unittest.TestCase):
    AREA = [(0, 0, 1920, 1040)]
    SIZE = (360, 110)

    def test_prefers_corner_far_from_region(self):
        region = (1200, 600, 700, 420)  # góc dưới phải đang bận
        x, y, ok = find_slot(self.SIZE, self.AREA, [region])
        self.assertTrue(ok)
        self.assertFalse(intersects((x, y, *self.SIZE), region))
        self.assertLess(x, 960)
        self.assertLess(y, 520)   # góc trên trái là xa nhất

    def test_stacks_without_overlap(self):
        placed = []
        for _ in range(4):
            x, y, ok = find_slot(self.SIZE, self.AREA, placed)
            self.assertTrue(ok)
            r = (x, y, *self.SIZE)
            for p in placed:
                self.assertFalse(intersects(r, p))
            placed.append(r)

    def test_avoids_region_on_right_half(self):
        region = (960, 0, 960, 1040)
        x, y, ok = find_slot(self.SIZE, self.AREA, [region])
        self.assertTrue(ok)
        self.assertLessEqual(x + self.SIZE[0], 960)

    def test_uses_second_monitor_when_first_is_full(self):
        areas = [(0, 0, 1920, 1040), (1920, 0, 1280, 984)]
        region = (0, 0, 1920, 1040)
        x, y, ok = find_slot(self.SIZE, areas, [region])
        self.assertTrue(ok)
        self.assertGreaterEqual(x, 1920)

    def test_soft_avoid_is_dropped_when_no_room(self):
        region = (0, 0, 1920, 520)
        app_window = (0, 520, 1920, 520)
        x, y, ok = find_slot(self.SIZE, self.AREA, [region], [app_window])
        self.assertTrue(ok)
        self.assertFalse(intersects((x, y, *self.SIZE), region))

    def test_fallback_when_screen_is_full(self):
        x, y, ok = find_slot(self.SIZE, self.AREA, [(0, 0, 1920, 1040)])
        self.assertFalse(ok)
        self.assertEqual((x, y), (1920 - 14 - 360, 1040 - 14 - 110))


class ScheduleTests(unittest.TestCase):
    REF = dt.datetime(2026, 10, 27, 11, 30)

    def test_formats(self):
        p = lambda s: tasks.parse_schedule(s, self.REF)  # noqa: E731
        self.assertIsNone(p(""))
        self.assertEqual(p("14:30"), dt.datetime(2026, 10, 27, 14, 30))
        self.assertEqual(p("14h30"), dt.datetime(2026, 10, 27, 14, 30))
        self.assertEqual(p("9h"), dt.datetime(2026, 10, 28, 9, 0))          # đã qua → mai
        self.assertEqual(p("28/10 08:00"), dt.datetime(2026, 10, 28, 8, 0))
        self.assertEqual(p("2/1 08:00"), dt.datetime(2027, 1, 2, 8, 0))     # đầu năm sau
        self.assertEqual(p("2026-11-01 07:05"), dt.datetime(2026, 11, 1, 7, 5))
        with self.assertRaises(ValueError):
            p("chiều nay")
        with self.assertRaises(ValueError):
            p("25:00")

    def test_weekdays_skip_weekend(self):
        fri = dt.datetime(2026, 10, 30, 8, 0)
        self.assertEqual(tasks.next_occurrence(fri, "weekdays", fri), dt.datetime(2026, 11, 2, 8, 0))
        self.assertEqual(tasks.next_occurrence(fri, "daily", fri), dt.datetime(2026, 10, 31, 8, 0))
        self.assertIsNone(tasks.next_occurrence(fri, "none", fri))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "tasks.json")

    def test_queue_order_and_due(self):
        s = tasks.TaskStore(self.path)
        later = (tasks.now() + dt.timedelta(hours=2)).strftime(tasks.TIME_FMT)
        a = s.add(tasks.Task(title="A", schedule=later))
        b = s.add(tasks.Task(title="B"))
        self.assertEqual(s.next_due().id, b.id)
        self.assertEqual(s.next_scheduled().id, a.id)
        s.move(b.id, -1)
        self.assertEqual([t.title for t in s.items], ["B", "A"])

    def test_repeat_creates_follow_up_and_reload_resets_running(self):
        s = tasks.TaskStore(self.path)
        t = s.add(tasks.Task(title="Báo cáo", repeat="daily", schedule="2026-10-27 08:00"))
        follow = s.finish(t, "done", "ok")
        self.assertIsNotNone(follow)
        self.assertEqual(follow.status, "pending")
        self.assertEqual(follow.repeat, "daily")
        self.assertEqual(t.repeat, "none")
        follow.status = "running"
        s.save()
        s2 = tasks.TaskStore(self.path)
        self.assertEqual(s2.get(follow.id).status, "stopped")
        self.assertIn("Báo cáo", s2.summary())


class ChatTests(unittest.TestCase):
    def test_parse_reply_with_task(self):
        raw = json.dumps({"reply": "Ok để mình làm!", "task": {"title": "Trả lời mail",
                                                                 "instruction": "Trả lời 3 mail", "mode": "x"}})
        reply, task = chat.parse_reply("```json\n" + raw + "\n```")
        self.assertEqual(reply, "Ok để mình làm!")
        self.assertEqual(task["mode"], "general")
        self.assertEqual(task["instruction"], "Trả lời 3 mail")

    def test_parse_plain_text_and_null_task(self):
        self.assertEqual(chat.parse_reply("Chào bạn!"), ("Chào bạn!", None))
        self.assertEqual(chat.parse_reply('{"reply": "hi", "task": null}'), ("hi", None))

    def test_build_request_contains_history(self):
        store = chat.ChatStore(os.path.join(tempfile.mkdtemp(), "chat.json"))
        store.add("user", "Mai nhắc mình nộp báo cáo nhé")
        cfg = Config(user_name="Thanh", assistant_name="Cá")
        system, user = chat.build_request(store, cfg, "(chưa có việc nào)")
        self.assertIn("Thanh", system)
        self.assertIn("Cá", system)
        self.assertIn("nộp báo cáo", user)


class KeyTests(unittest.TestCase):
    def test_general_keys_superset_and_dangerous_keys_blocked(self):
        self.assertTrue(ALLOWED_KEYS <= GENERAL_KEYS)
        for k in ("alt+f4", "alt+tab", "win", "ctrl+w", "ctrl+shift+esc", "ctrl+alt+delete"):
            self.assertNotIn(normalize_key(k), GENERAL_KEYS)
        self.assertIn(normalize_key("Ctrl + V"), GENERAL_KEYS)


# ------------------------------------------------------------------ agent với AI & màn hình giả
class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system, user_text, image=None, json_mode=True):
        self.prompts.append(user_text)
        self.usage["calls"] += 1
        return json.dumps(self.replies.pop(0))


class FakeExecutor:
    def __init__(self, *a, **kw):
        import random
        self.rng = random.Random(0)
        self.done = []
        self.allow_apps = kw.get("allow_apps", False)
        self.elements = {}
        self.focus_point = None

    def _sleep(self, s):
        pass

    def run(self, a):
        self.done.append(a)
        return a.get("type")


class AgentTests(unittest.TestCase):
    def _run(self, replies, answers=()):
        import agent as agentmod
        from PIL import Image

        frames = iter(range(1000))

        def grab(_region):
            return Image.new("RGB", (64, 64), (next(frames) * 37 % 255, 0, 0))  # màn hình luôn đổi

        client = FakeClient(replies)
        events = []
        task = tasks.Task(title="Điền form", instruction="Điền form đăng ký", mode="general")
        cfg = Config(min_interval=0, api_key="x")
        with mock.patch.object(agentmod, "make_client", return_value=client), \
                mock.patch.object(agentmod, "Executor", FakeExecutor), \
                mock.patch.object(agentmod.capture, "grab", grab):
            ag = agentmod.Agent(cfg, lambda m: None, task=task, region=(0, 0, 64, 64),
                                on_event=lambda kind, a, msg, **kw: events.append((kind, msg)))
            answers = list(answers)

            def answer_when_asked():
                while ag.is_alive():
                    if ag.waiting_question and answers:
                        ag.answer(answers.pop(0))
                    time.sleep(0.01)
            ag.start()
            threading.Thread(target=answer_when_asked, daemon=True).start()
            ag.join(5)
        return ag, client, events

    def test_asks_user_then_finishes_with_report(self):
        replies = [
            {"thought": "thấy form", "status": "working",
             "actions": [{"type": "click", "x": 10, "y": 10}]},
            {"thought": "cần email", "status": "need_user", "question": "Dùng email nào?",
             "actions": [{"type": "click", "x": 900, "y": 900, "label": "Gửi"}]},
            {"thought": "điền xong", "status": "done", "report": "Đã điền form bằng a@b.vn",
             "actions": []},
        ]
        ag, client, events = self._run(replies, answers=["a@b.vn"])
        self.assertEqual(ag.outcome, ("done", "Đã điền form bằng a@b.vn"))
        self.assertIn(("question", "Dùng email nào?"), events)
        self.assertIn("USER ANSWER: a@b.vn", client.prompts[-1])
        # thao tác đi kèm câu hỏi KHÔNG được thực hiện
        self.assertEqual([a["x"] for a in ag.ex.done], [10])

    def test_study_mode_prompt_unchanged(self):
        import agent as agentmod
        from prompts import STUDY_PROMPT
        self.assertIs(agentmod.SYSTEM_PROMPT, STUDY_PROMPT)
        self.assertIn('"next_clicked"', STUDY_PROMPT)

    def test_blocked_three_times_reports_blocked(self):
        blocked = {"thought": "cần đăng nhập", "status": "blocked", "report": "Trang yêu cầu đăng nhập",
                   "actions": []}
        ag, _, _ = self._run([blocked] * 3)
        self.assertEqual(ag.outcome, ("blocked", "Trang yêu cầu đăng nhập"))


if __name__ == "__main__":
    unittest.main()
