"""Kiểm tra phần Đồng hành: chỉ số nhân vật, Pomodoro, ghi thời gian dùng máy, quy tắc nhắc nhở & hỏi thăm."""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-comp-")

import activity  # noqa: E402
import companion as comp  # noqa: E402
from config import Config  # noqa: E402
from focus import Pomodoro  # noqa: E402
from stats import Stats  # noqa: E402


def tmpfile(name: str) -> str:
    return os.path.join(tempfile.mkdtemp(), name)


class StatsTests(unittest.TestCase):
    def test_feed_pat_and_daily_caps(self):
        s = Stats(tmpfile("c.json"))
        s.values.update(fullness=20, affection=10, mood=50)
        ok, msg = s.feed("tra_sua", likes="Thích uống trà sữa trân châu")
        self.assertTrue(ok)
        self.assertIn("thích nhất", msg)                       # món khoái khẩu
        self.assertGreater(s.get("fullness"), 30)
        for _ in range(50):
            s.pat()
        self.assertLessEqual(s.get("affection"), 10 + 1.5 + 5.0 + 0.01)   # tối đa 5 điểm / ngày từ xoa đầu
        s.values["fullness"] = 99
        ok, msg = s.feed("com")
        self.assertFalse(ok)
        self.assertIn("No căng", msg)
        self.assertEqual(s.today()["feeds"], 1)

    def test_time_passes_and_persists(self):
        path = tmpfile("c.json")
        s = Stats(path)
        s.values.update(fullness=60, energy=60)
        s.last = time.time() - 600          # 10 phút trước
        s.tick(working=True)
        self.assertLess(s.get("fullness"), 60)
        self.assertLess(s.get("energy"), 60)
        s.values["affection"] = 70
        s.save()
        s2 = Stats(path)
        self.assertAlmostEqual(s2.get("affection"), 70, delta=0.5)
        self.assertEqual(s2.relation(), "Bạn thân")
        self.assertIn("Relationship with the user: Bạn thân", s2.prompt_text())

    def test_offline_rest_restores_energy(self):
        path = tmpfile("c.json")
        with open(path, "w") as f:
            json.dump({"stats": {"energy": 10, "fullness": 80, "mood": 40, "affection": 30},
                       "last": time.time() - 8 * 3600}, f)
        s = Stats(path)
        self.assertGreater(s.get("energy"), 80)
        self.assertLess(s.get("fullness"), 80)


class PomodoroTests(unittest.TestCase):
    def test_cycle_with_long_break_every_four(self):
        p = Pomodoro(25, 5, 15, every=4)
        t = 1000.0
        events = []
        for _ in range(4):
            p.start_focus("báo cáo", now=t)
            t += 25 * 60
            events.append(p.tick(now=t))
            self.assertIn(p.phase, ("short", "long"))
            phase = p.phase
            t += (15 if phase == "long" else 5) * 60
            events.append(p.tick(now=t))
        self.assertEqual(events.count("focus_done"), 4)
        self.assertEqual(events.count("break_done"), 4)
        self.assertEqual(phase, "long")        # lượt thứ 4 → nghỉ dài
        self.assertEqual(p.phase, "idle")

    def test_pause_resume_skip(self):
        p = Pomodoro(25, 5, 15)
        p.start_focus(now=0)
        p.pause(now=60)
        self.assertEqual(p.text(now=600), "24:00")   # tạm dừng thì đồng hồ đứng yên
        p.resume(now=600)
        self.assertEqual(p.text(now=660), "23:00")
        self.assertEqual(p.skip(now=700), "skipped_focus")
        self.assertEqual(p.phase, "short")
        self.assertEqual(p.count, 0)                 # bỏ dở không được tính


class ActivityTests(unittest.TestCase):
    def test_records_time_titles_and_privacy(self):
        a = activity.ActivityTracker(tmpfile("a.json"))
        t = time.time()
        for i in range(13):    # 1 phút trong Excel
            a.sample("EXCEL.EXE", "Báo cáo Q3.xlsx - Excel", idle=0, now=t + i * 5)
        for i in range(6):
            a.sample("chrome.exe", "Đăng nhập ngân hàng - Google Chrome", idle=0, now=t + 65 + i * 5)
        a.sample("chrome.exe", "Thứ gì đó - InPrivate - Microsoft​ Edge", idle=0, now=t + 130)
        top = a.top_apps()
        self.assertEqual(top[0][0], "Excel")
        self.assertEqual(top[0][2], "Báo cáo Q3.xlsx")
        titles = a.days[dt.date.today().isoformat()]["apps"]["chrome"]["titles"]
        self.assertNotIn("Đăng nhập ngân hàng", " ".join(titles))
        self.assertIn("(ẩn)", titles)
        self.assertIn("(cửa sổ riêng tư)", titles)
        summary = a.recent_summary(60, titles=True, now=t + 100)
        self.assertIn("Excel 1 phút (“Báo cáo Q3.xlsx”)", summary)
        self.assertNotIn("Báo cáo", a.recent_summary(60, titles=False, now=t + 100))

    def test_idle_is_not_counted_and_break_resets_streak(self):
        a = activity.ActivityTracker(tmpfile("a.json"))
        t = time.time()
        a.last_active = a.streak_start = t
        for i in range(120):                       # 10 phút làm liên tục
            a.sample("WINWORD.EXE", "Luận văn.docx", idle=0, now=t + i * 5)
        self.assertGreater(a.continuous_minutes(now=t + 600), 9)
        a.sample("WINWORD.EXE", "Luận văn.docx", idle=400, now=t + 1000)   # đang vắng: không tính
        self.assertAlmostEqual(a.today_active(), 595, delta=10)
        a.sample("WINWORD.EXE", "Luận văn.docx", idle=0, now=t + 1300)     # quay lại sau ~11 phút
        self.assertLess(a.continuous_minutes(now=t + 1300), 1)
        self.assertGreater(a.returned_after, 300)

    def test_meeting_detection(self):
        self.assertTrue(activity.in_meeting("Zoom.exe", "Zoom Meeting"))
        self.assertTrue(activity.in_meeting("chrome.exe", "Meet - abc-defg-hij"))
        self.assertFalse(activity.in_meeting("EXCEL.EXE", "Bảng lương"))


class CompanionRuleTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config(user_name="Thanh", api_key="k")
        self.meta = {}
        self.c = comp.Companion(self.cfg, self.meta, rng=random.Random(1))
        self.c.started = 0

    def ctx(self, hour=10, **kw):
        now = dt.datetime.now().replace(hour=hour, minute=0, second=0).timestamp()
        return comp.Context(now=now, **kw)

    def test_greets_once_a_day_then_reminds_break(self):
        n = self.c.tick(self.ctx(continuous_min=5))
        self.assertEqual([x.kind for x in n], ["greet"])
        self.assertIn("Thanh", n[0].text)
        self.assertEqual(self.c.tick(self.ctx(continuous_min=5)), [])
        self.c.last_nudge = 0
        n = self.c.tick(self.ctx(continuous_min=55))
        self.assertEqual(n[0].kind, "break")
        self.assertEqual([code for _l, code in n[0].actions], ["break", "snooze"])
        self.assertEqual(self.c.tick(self.ctx(continuous_min=60)), [])     # không nhắc dồn dập

    def test_quiet_when_busy_fullscreen_meeting_or_focus(self):
        self.meta["greet_day"] = dt.date.today().isoformat()
        for kw in ({"busy": True}, {"fullscreen": True}, {"meeting": True}, {"focus": "focus"}):
            self.c.last_nudge = 0
            self.assertEqual(self.c.tick(self.ctx(continuous_min=90, **kw)), [], kw)

    def test_sleep_reminder_late_at_night_at_most_twice(self):
        self.meta["greet_day"] = dt.date.today().isoformat()
        night = dt.datetime.now().replace(hour=23, minute=45, second=0).timestamp()
        kinds = []
        for k in range(6):
            self.c.last_nudge = 0
            kinds += [x.kind for x in self.c.tick(comp.Context(now=night + k * 3700, continuous_min=5))]
        self.assertEqual(kinds.count("sleep"), 2)

    def test_skin_lines_override_defaults(self):
        c = comp.Companion(self.cfg, {}, rng=random.Random(0), get_lines=lambda k: ["Ohayo {u}!"] if k == "greet" else [])
        c.started = 0
        n = c.tick(self.ctx())
        self.assertEqual(n[0].text, "Ohayo Thanh!")

    def test_checkin_due_rules(self):
        self.cfg.checkin_level = "normal"
        now = dt.datetime.now().replace(hour=15, minute=0, second=0).timestamp()
        ok = comp.Context(now=now, continuous_min=30)
        self.assertTrue(self.c.checkin_due(ok))
        self.c.mark_checkin(now)
        self.assertFalse(self.c.checkin_due(comp.Context(now=now + 1800, continuous_min=30)))
        self.assertTrue(self.c.checkin_due(comp.Context(now=now + 3700, continuous_min=30)))
        self.assertFalse(self.c.checkin_due(comp.Context(now=now + 3700, continuous_min=30, focus="focus")))
        self.assertFalse(self.c.checkin_due(comp.Context(now=now + 3700, continuous_min=30, last_chat=now + 3500)))
        self.cfg.checkin_level = "off"
        self.assertFalse(self.c.checkin_due(comp.Context(now=now + 9000, continuous_min=30)))

    def test_parse_checkin(self):
        self.assertIsNone(comp.parse_checkin('{"say": ""}'))
        n = comp.parse_checkin('{"say": "Cần mình tổng hợp số liệu không?", "task": {"title": "Tổng hợp", '
                               '"instruction": "Gộp các sheet", "mode": "tools"}, "mood": "ask"}')
        self.assertEqual(n.task["mode"], "tools")
        self.assertEqual(n.actions[0], ("Giao việc này", "assign"))
        prompt = comp.checkin_prompt(self.cfg, "Right now: Excel", "mood 70", "", "", "", "- Name: Fishyu")
        self.assertIn("Right now: Excel", prompt)
        self.assertIn("never say you are \"monitoring\"", prompt)


class InteractionStateTests(unittest.TestCase):
    def test_new_states_drawn_and_fall_back(self):
        import mascot
        import skins
        for st in skins.INTERACT_STATES:
            self.assertEqual(len(mascot.frames(st)), mascot.STATES[st][0])
        sk = skins.Skin(id="x", name="x", root=None, states={"idle": skins.StateSpec("builtin"),
                                                             "happy": skins.StateSpec("builtin"),
                                                             "sleep": skins.StateSpec("builtin")})
        self.assertEqual(sk.spec("pat")[0], "happy")
        self.assertEqual(sk.spec("yawn")[0], "sleep")
        self.assertEqual(sk.spec("stretch")[0], "idle")

    def test_skin_lines_parsed(self):
        import skins
        from PIL import Image
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "idle"))
        Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(os.path.join(root, "idle", "00.png"))
        with open(os.path.join(root, "skin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "T", "character": {"states": {"idle": {"frames": "idle"}}},
                       "lines": {"pat": ["Nya~", "  "], "hungry": "Đói!", "hack": ["x"]}}, f, ensure_ascii=False)
        sk = skins.parse_manifest(root)
        self.assertEqual(sk.lines, {"pat": ["Nya~"], "hungry": ["Đói!"]})


if __name__ == "__main__":
    unittest.main()
