"""Kiểm tra phần "bấm chính xác" (3.0): đổi toạ độ theo cách model viết, vòng đỏ chỗ vừa bấm và số id phần tử vẽ
lên ảnh, hút cú bấm lệch vào nút gần, thả trượt thì thử quanh đích và ghi nhớ, đo độ chính xác của model,
cửa sổ của app không hứng cú bấm của AI (chạy thật trên Windows)."""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-precision-")

from PIL import Image, ImageDraw  # noqa: E402

import actions  # noqa: E402
import calibrate as cal  # noqa: E402
import capture  # noqa: E402
import dragmem  # noqa: E402
import tasks  # noqa: E402
import winutil  # noqa: E402
from config import Config  # noqa: E402
from uia import Element  # noqa: E402


class CoordTests(unittest.TestCase):
    def test_convert_modes(self):
        self.assertEqual(actions.convert_coords(100, 700), (100, 700))
        self.assertEqual(actions.convert_coords(100, 700, "swap"), (700, 100))
        self.assertEqual(actions.convert_coords(640, 360, "pixels", (1280, 720)), (500, 500))

    def test_pixel_detection(self):
        self.assertTrue(actions.looks_like_pixels(1150, 300, (1280, 720)))
        self.assertFalse(actions.looks_like_pixels(900, 300, (1280, 720)))
        self.assertFalse(actions.looks_like_pixels(1400, 300, (1280, 720)))     # quá cả ảnh → lỗi thật
        self.assertFalse(actions.looks_like_pixels(1150, 300, None))

    def test_config_coord_mode_per_model(self):
        c = Config(model="m1", coord_modes={"gemini|m1": "swap"})
        self.assertEqual(c.coord_mode(), "swap")
        c.model = "m2"
        self.assertEqual(c.coord_mode(), "normal")
        c.coord_modes = {"gemini|m2": "lung tung"}
        self.assertEqual(c.coord_mode(), "normal")


def bare_executor(region=(100, 50, 1000, 500)):
    """Executor không cần pynput / màn hình: chỉ phần tính toán."""
    ex = actions.Executor.__new__(actions.Executor)
    ex.region = region
    ex.log = lambda m: None
    ex.coord_mode = "normal"
    ex.image_size = (1000, 500)
    ex.notes, ex.marks, ex.elements = [], [], {}
    ex.stop = threading.Event()
    ex.rng = random.Random(0)
    ex.verify_drops, ex.drag_memory, ex.dpi_scale = True, None, 1.0
    ex._shield_logged = False
    ex.fast = True
    return ex


class ImageDetailTests(unittest.TestCase):
    def test_openai_high_detail_with_fallback(self):
        import copy

        import llm
        sent = []

        class R:
            def __init__(self, code, data):
                self.status_code, self._d, self.text, self.headers = code, data, json.dumps(data), {}

            def json(self):
                return self._d

        def post(url, json=None, **kw):
            sent.append(copy.deepcopy(json))
            if "detail" in json["messages"][1]["content"][1]["image_url"]:
                return R(400, {"error": {"message": "Unrecognized request argument: detail"}})
            return R(200, {"choices": [{"message": {"content": "ok"}}]})
        c = llm.OpenAICompatClient("k", "m", "https://proxy.example/v1")
        with mock.patch("requests.post", post):
            self.assertEqual(c.complete("s", "u", b"\xff\xd8"), "ok")
        self.assertEqual(sent[0]["messages"][1]["content"][1]["image_url"]["detail"], "high")
        self.assertNotIn("detail", sent[1]["messages"][1]["content"][1]["image_url"])


class ExecutorMathTests(unittest.TestCase):
    def test_to_screen_switches_to_pixels_once(self):
        ex = bare_executor()
        ex.image_size = (1280, 640)
        self.assertEqual(ex.to_screen(500, 500), (600, 300))
        x, y = ex.to_screen(1280 * 0.75, 320)           # 960? < 1000 → vẫn hiểu là thang 0–1000
        self.assertEqual(ex.coord_mode, "normal")
        x, y = ex.to_screen(1200, 320)                  # > 1000 nhưng trong ảnh → pixel
        self.assertEqual(ex.coord_mode, "pixels")
        self.assertEqual((x, y), (100 + round(1200 / 1280 * 1000), 50 + 250))
        self.assertIn("pixel coordinates", ex.notes[0])
        with self.assertRaises(actions.OutOfRegion):
            ex.to_screen(1300 * 1.5, 100)

    def test_snap_near_miss_onto_button(self):
        ex = bare_executor()
        btn = Element(3, "Button", "Nộp bài", (400, 200, 440, 220))
        big = Element(4, "Document", "trang", (100, 50, 1100, 550))
        ex.elements = {3: btn, 4: big}
        self.assertEqual(ex.snap(445, 210)[:2], (420, 210))          # lệch 5 px ra ngoài → vào giữa nút
        self.assertIs(ex.snap(445, 210)[2], btn)
        self.assertEqual(ex.snap(430, 205), (430, 205, None))       # đã trúng nút → giữ nguyên
        self.assertEqual(ex.snap(500, 300), (500, 300, None))       # xa → giữ nguyên


class FakeDragExecutor:
    """Gắn phần kéo thả của Executor lên một "trang" giả: chỉ thả trong ô đích nhỏ mới ăn."""

    def __init__(self, drop_box, memory):
        self.ex = bare_executor()
        self.ex.drag_memory = memory
        self.drops = []
        self.page_changed = False
        box = drop_box

        def drag_once(x1, y1, x2, y2):
            self.drops.append((x2, y2))
            if box[0] <= x2 <= box[2] and box[1] <= y2 <= box[3]:
                self.page_changed = True
        self.ex._drag_once = drag_once
        self.ex._grab_spots = lambda *a: ["before"]
        self.ex._spots_changed = lambda before, *a: self.page_changed
        self.ex._drag_key = lambda x, y: "chrome.exe|azota"


class DragRetryTests(unittest.TestCase):
    def setUp(self):
        self.mem = dragmem.DragMemory(os.path.join(tempfile.mkdtemp(), "drag_tips.json"))

    def test_retries_around_target_and_remembers(self):
        # AI nhắm (600, 300) nhưng ô thả chỉ là dải 590–610 × 306–312 (thấp hơn ~8 px)
        f = FakeDragExecutor((590, 306, 610, 312), self.mem)
        note = f.ex.drag(300, 300, 500, 500)
        self.assertEqual(f.drops[0], (600, 300))
        self.assertEqual(f.drops[-1], (600, 308))
        self.assertIn("+0,+8 px", note)
        self.assertEqual(self.mem.offset("chrome.exe|azota"), (0, 8))
        self.assertEqual(f.ex.marks[-1], ("to", 600, 308))
        # lần sau: thử ngay chỗ đã nhớ, một phát ăn luôn
        mem2 = dragmem.DragMemory(self.mem.path)
        g = FakeDragExecutor((590, 306, 610, 312), mem2)
        g.ex.drag(300, 300, 500, 500)
        self.assertEqual(g.drops, [(600, 308)])

    def test_gives_up_after_few_tries(self):
        f = FakeDragExecutor((0, 0, 1, 1), self.mem)
        note = f.ex.drag(300, 300, 500, 500)
        self.assertEqual(len(f.drops), dragmem.MAX_RETRIES + 1)
        self.assertIn("NO visible effect", note)
        self.assertIsNone(self.mem.offset("chrome.exe|azota"))

    def test_first_try_ok_no_note(self):
        f = FakeDragExecutor((590, 290, 610, 310), self.mem)
        self.assertEqual(f.ex.drag(300, 300, 500, 500), "")
        self.assertEqual(len(f.drops), 1)

    def test_site_key(self):
        self.assertEqual(dragmem.site_key("chrome.exe", "Bài 3 - Azota - Google Chrome"), "chrome.exe|azota")
        self.assertEqual(dragmem.site_key("EXCEL.EXE", "Book1 - Excel"), "excel.exe")

    def test_site_key_firefox_dash(self):
        # Firefox ngăn tên trang bằng gạch dài, nên mỗi trang vẫn có khoá riêng
        self.assertEqual(dragmem.site_key("firefox.exe", "Bài 3 - Azota \u2014 Mozilla Firefox"), "firefox.exe|azota")
        self.assertEqual(dragmem.site_key("firefox.exe", "Bài 3 \u2013 Azota \u2013 Firefox"), "firefox.exe|azota")
        # gạch nối trong tên trang (không có dấu cách hai bên) không bị tách
        self.assertEqual(dragmem.site_key("chrome.exe", "Đề thi - Quizizz-Pro - Google Chrome"), "chrome.exe|quizizz-pro")


class ImageMarkTests(unittest.TestCase):
    def test_marks_and_tags_drawn_and_scaled(self):
        img = Image.new("RGB", (2000, 1000), (255, 255, 255))
        jpeg, size = capture.prepare_ex(img, 1000, marks=[("1", 1000, 500)],
                                        tags=[(7, (100, 100, 300, 160))])
        self.assertEqual(size, (1000, 500))
        out = Image.open(__import__("io").BytesIO(jpeg)).convert("RGB")
        r, g, b = out.getpixel((500 + 9, 250))                    # trên vòng tròn bán kính 9 px
        self.assertGreater(r, 180)
        self.assertLess(g, 120)
        r, g, b = out.getpixel((52, 53))                           # nhãn vàng ở góc phần tử (đã thu nhỏ ½)
        self.assertGreater(r, 180)
        self.assertGreater(g, 160)
        self.assertLess(b, 120)
        self.assertEqual(capture.prepare(img, 1000)[:2], b"\xff\xd8")


class CalibrateTests(unittest.TestCase):
    def setUp(self):
        self.targets = [(200, 300), (700, 600), (400, 850)]

    def samples(self, f):
        return [cal.Sample(str(i), t, f(*t)) for i, t in enumerate(self.targets)]

    def test_accurate_model(self):
        rep = cal.analyze(self.samples(lambda x, y: (x + 4, y - 3)), (640, 340), (640, 340))
        self.assertEqual(rep.mode, "normal")
        self.assertEqual(rep.hits, 3)
        self.assertLess(rep.mean_px, 10)

    def test_swapped_model_detected(self):
        rep = cal.analyze(self.samples(lambda x, y: (y, x)), (640, 340), (640, 340))
        self.assertEqual(rep.mode, "swap")
        self.assertIn("ngược", rep.advice)

    def test_pixel_model_detected(self):
        rep = cal.analyze(self.samples(lambda x, y: (x * 1.28, y * 0.72)), (1280, 720), (640, 340))
        self.assertEqual(rep.mode, "pixels")

    def test_sloppy_model(self):
        rep = cal.analyze(self.samples(lambda x, y: (x + 90, y + 80)), (640, 340), (640, 340))
        self.assertEqual(rep.mode, "normal")
        self.assertIn("lưới", rep.advice)

    def test_parse_and_layout(self):
        self.assertEqual(cal.parse_point({"x": 1, "y": 2}), (1, 2))
        self.assertEqual(cal.parse_point({"point": [3, 4]}), (3, 4))
        with self.assertRaises(ValueError):
            cal.parse_point({"answer": "ở giữa"})
        ts = cal.layout(640, 340, random.Random(1))
        self.assertEqual([t.label for t in ts], list("ABCD"))
        for a in ts:
            for b in ts:
                if a is not b:
                    self.assertGreater(abs(a.x - b.x) + abs(a.y - b.y), cal.RADIUS * 4)

    def test_pipeline_offset(self):
        img = Image.new("RGB", (200, 100), (247, 247, 251))
        ImageDraw.Draw(img).ellipse([60, 30, 92, 62], fill=cal.COLORS["A"])
        dx, dy = cal.pipeline_offset(img, cal.COLORS["A"], (76, 46))
        self.assertLess(abs(dx), 1.5)
        self.assertLess(abs(dy), 1.5)
        self.assertIsNone(cal.pipeline_offset(img, (0, 0, 0), (0, 0)))


# ------------------------------------------------------------------ trợ lý: vẽ vòng đỏ, số id, ghi chú
class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts, self.images = [], []
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system, user_text, image=None, json_mode=True):
        self.prompts.append(user_text)
        self.images.append(image)
        return json.dumps(self.replies.pop(0))


class MarkingExecutor:
    def __init__(self, *a, **kw):
        self.rng = random.Random(0)
        self.allow_apps = kw.get("allow_apps", False)
        self.elements, self.focus_point, self.marks, self.notes = {}, None, [], []
        self.coord_mode = "normal"

    def _sleep(self, s):
        pass

    def run(self, a):
        if a.get("type") == "click":
            self.marks.append(("click", 10 + int(a["x"]) // 10, 10 + int(a["y"]) // 10))
            self.notes.append("note: hello")
        return a.get("type")


class AgentMarkTests(unittest.TestCase):
    def test_marks_tags_and_notes_reach_the_ai(self):
        import agent as agentmod
        frames = iter(range(1000))

        def grab(_region):
            return Image.new("RGB", (100, 100), (next(frames) * 37 % 255, 200, 200))

        replies = [{"thought": "bấm", "status": "working", "actions": [{"type": "click", "x": 300, "y": 400}]},
                   {"thought": "xong", "status": "done", "report": "ok", "actions": []}]
        client = FakeClient(replies)
        cfg = Config(min_interval=0, api_key="x", coord_modes={"gemini|gemini-flash-latest": "swap"})
        task = tasks.Task(title="t", instruction="bấm nút", mode="general")
        btn = Element(1, "Button", "OK", (20, 20, 60, 40))

        def read_elements(self_):
            self_._elements_text = '[1] Button "OK" @(400,300)'
            self_.ex.elements = {1: btn}
        with mock.patch.object(agentmod, "make_client", return_value=client), \
                mock.patch.object(agentmod, "Executor", MarkingExecutor), \
                mock.patch.object(agentmod.capture, "grab", grab), \
                mock.patch.object(agentmod.Agent, "_read_elements", read_elements):
            ag = agentmod.Agent(cfg, lambda m: None, task=task, region=(10, 10, 100, 100))
            ag.start()
            ag.join(5)
        self.assertEqual(ag.outcome[0], "done")
        self.assertEqual(ag.ex.coord_mode, "swap")
        self.assertIn("Screenshot size: 100x100 px", client.prompts[0])
        self.assertIn("YELLOW NUMBER TAGS", client.prompts[0])
        self.assertNotIn("RED RINGS", client.prompts[0])
        self.assertIn("RED RINGS", client.prompts[1])
        self.assertIn("note: hello", client.prompts[1])
        img = Image.open(__import__("io").BytesIO(client.images[1])).convert("RGB")
        r, g, b = img.getpixel((30 + 9, 40))      # vòng đỏ quanh chỗ vừa bấm: màn hình (40, 50) = (30, 40) trong vùng
        self.assertGreater(r, 150)
        self.assertLess(g, 150)


# ------------------------------------------------------------------ chạy thật trên Windows
TARGET_APP = textwrap.dedent('''
    import sys, tkinter as tk, ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    out = sys.argv[1]
    r = tk.Tk(); r.overrideredirect(True); r.geometry("300x200+200+200")   # cửa sổ thường (không luôn trên cùng)
    c = tk.Canvas(r, width=300, height=200, bg="white", highlightthickness=0); c.pack()
    c.bind("<Button-1>", lambda e: open(out, "a").write(f"{e.x_root} {e.y_root}\\n"))
    open(out + ".ready", "w").write("1")
    r.after(30000, r.destroy)
    r.mainloop()
''')


@unittest.skipUnless(winutil.IS_WIN, "chỉ chạy trên Windows")
class WindowsClickThroughTests(unittest.TestCase):
    def test_overlay_of_app_does_not_eat_clicks(self):
        import tkinter as tk
        winutil.enable_dpi_awareness()
        d = tempfile.mkdtemp()
        script, out = os.path.join(d, "target.py"), os.path.join(d, "clicks.txt")
        with open(script, "w", encoding="utf-8") as f:
            f.write(TARGET_APP)
        proc = subprocess.Popen([sys.executable, script, out])
        try:
            for _ in range(100):
                if os.path.exists(out + ".ready"):
                    break
                time.sleep(0.1)
            time.sleep(0.8)
            root = tk.Tk()
            root.withdraw()
            ov = tk.Toplevel(root)
            ov.overrideredirect(True)
            ov.geometry("120x80+290+260")        # "bảng theo dõi" của app đè lên giữa cửa sổ đích
            ov.attributes("-topmost", True)
            ov.configure(bg="purple")
            hits = []
            ov.bind("<Button-1>", lambda e: hits.append(1))
            for _ in range(10):
                root.update()
                time.sleep(0.05)
            pt = (350, 300)
            self.assertTrue(winutil.own_window_at(*pt), "cửa sổ của app phải đang nằm trên điểm bấm")
            self.assertNotEqual(winutil.target_root_at(*pt), winutil.own_window_at(*pt))

            def click():
                winutil.mouse_move_abs(*pt)
                time.sleep(0.1)
                winutil.mouse_left(True)
                winutil.mouse_left(False)

            click()                                  # không che chắn: trúng cửa sổ của app
            for _ in range(10):
                root.update()
                time.sleep(0.05)
            self.assertEqual(hits, [1])
            with winutil.click_through_own([pt]) as n:
                self.assertEqual(n, 1)
                self.assertEqual(winutil.own_window_at(*pt), 0)
                click()
                time.sleep(0.4)
            for _ in range(10):
                root.update()
                time.sleep(0.05)
            self.assertEqual(hits, [1])               # cửa sổ của app không nhận thêm
            with open(out) as f:
                got = [tuple(map(int, line.split())) for line in f if line.strip()]
            self.assertEqual(got, [pt])               # cú bấm tới đúng cửa sổ đích, đúng pixel
            self.assertTrue(winutil.own_window_at(*pt))   # bảng (luôn trên cùng) lại hứng chuột như cũ
            root.destroy()
        finally:
            proc.kill()


if __name__ == "__main__":
    unittest.main()
