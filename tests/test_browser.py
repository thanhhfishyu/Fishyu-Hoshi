"""Kiểm tra chế độ "Trình duyệt ngầm" (3.1) với trình duyệt THẬT và AI giả:
đọc phần tử trên trang, bấm / gõ tiếng Việt / chọn / kéo thả (kể cả ô thả nhỏ, tự thử lại và ghi nhớ),
sang trang, tab mới, đọc chữ cả trang, nghe âm thanh trong trang, hỏi người dùng (đăng nhập)."""
from __future__ import annotations

import io
import json
import math
import os
import re
import struct
import sys
import tempfile
import threading
import time
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-browser-")

import browser as br  # noqa: E402
import tasks  # noqa: E402
from config import Config  # noqa: E402

try:
    import playwright  # noqa: F401
    HAVE_PW = True
except ImportError:
    HAVE_PW = False


def tone_wav(seconds=2.5, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / rate)))
                               for i in range(int(rate * seconds))))
    return buf.getvalue()


PAGES = {
    "/quiz": """<html><head><title>Bài 1 - Học Vui</title></head><body style="font-family:sans-serif">
<h2>Câu 1: Thủ đô của Việt Nam là?</h2>
<label><input type=radio name=q value=a> Huế</label> <label><input type=radio name=q value=b> Hà Nội</label>
<p>Câu 2: Họ tên <input id=ten placeholder="Họ và tên"></p>
<p>Câu 3: <select id=lop><option>Lớp 10</option><option>Lớp 11</option><option>Lớp 12</option></select></p>
<a href="/drag" id=next>Tiếp tục ➜</a>
<a href="/popup" target=_blank>Mở tài liệu</a>
<script>document.getElementById('ten').addEventListener('input', e => window.__typed = e.target.value);</script>
</body></html>""",
    "/drag": """<html><head><title>Bài 2 - Kéo thả</title></head><body style="font-family:sans-serif">
<p>Kéo từ vào chỗ trống:</p>
<div id=src draggable=true style="width:90px;height:30px;background:#acf;line-height:30px">Con mèo</div>
<div style="height:60px"></div>
Con vật hay bắt chuột: <span id=dst class=blank style="display:inline-block;width:120px;height:12px;border-bottom:2px dashed #888"></span>
<p id=res></p>
<script>
src.addEventListener('dragstart', e => e.dataTransfer.setData('text', 'Con mèo'));
dst.addEventListener('dragover', e => e.preventDefault());
dst.addEventListener('drop', e => { e.preventDefault(); dst.textContent = e.dataTransfer.getData('text');
  dst.style.background = '#cfc'; res.textContent = 'Đúng rồi!'; });
</script></body></html>""",
    "/popup": "<html><head><title>Tài liệu</title></head><body><p>Đáp án câu 1 là Hà Nội.</p></body></html>",
    "/audio": """<html><head><title>Nghe</title></head><body>
<audio id=a src="/clip.wav"></audio><button id=play onclick="document.getElementById('a').play()">▶ Nghe</button>
</body></html>""",
    "/login": """<html><head><title>Đăng nhập</title></head><body>
<input id=u placeholder="Tên đăng nhập"><input id=p type=password placeholder="Mật khẩu"><button>Đăng nhập</button>
</body></html>""",
}


LOG = (lambda m: print(m)) if os.environ.get("FY_DEBUG") else (lambda m: None)


def safe_print(m):
    print(str(m).encode("ascii", "replace").decode())


def find_id(text: str, pattern: str) -> int:
    m = re.search(r"^\[(\d+)\] [^\n]*" + re.escape(pattern), text, re.M)
    if not m:
        raise AssertionError(f"không thấy phần tử '{pattern}' trong:\n{text[:3000]}")
    return int(m.group(1))


def pos(text: str, pattern: str) -> tuple[int, int]:
    m = re.search(r"^\[\d+\] [^\n]*" + re.escape(pattern) + r"[^\n]*@\((\d+),(\d+)\)", text, re.M)
    return int(m.group(1)), int(m.group(2))


class ScriptedAI:
    """AI giả: mỗi lượt là một hàm nhận (user_text) → dict trả lời."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.prompts, self.images, self.systems = [], [], []
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system, user_text, image=None, json_mode=True):
        self.systems.append(system)
        self.prompts.append(user_text)
        self.images.append(image)
        self.usage["calls"] += 1
        return json.dumps(self.steps.pop(0)(user_text))


@unittest.skipUnless(HAVE_PW, "chưa cài Playwright")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = br.BrowserSession(lambda: Config(), safe_print, headless=True, profile_dir=tempfile.mkdtemp())
        try:
            cls.session.start(timeout=120)
        except br.BrowserError as e:
            if br.IS_WIN:      # máy Windows (cả máy CI) luôn có Edge: không mở được là lỗi thật
                raise
            raise unittest.SkipTest(f"không mở được trình duyệt: {e}")
        wav = tone_wav()

        def route(r):
            path = "/" + r.request.url.split("/", 3)[-1].split("?")[0]
            if path == "/clip.wav":
                r.fulfill(body=wav, content_type="audio/wav")
            else:
                r.fulfill(body=PAGES.get(path, "<p>404</p>"), content_type="text/html; charset=utf-8")
        cls.session.call(lambda: cls.session.ctx.route("http://fy.test/**", route))

    @classmethod
    def tearDownClass(cls):
        cls.session.close()

    def run_agent(self, steps, url="http://fy.test/quiz", instruction="Làm bài", answers=(), cfg=None):
        import agent as agentmod
        ai = ScriptedAI(steps)
        events = []
        task = tasks.Task(title="Bài trên web", instruction=instruction, mode="browser", url=url)
        cfg = cfg or Config(min_interval=0, api_key="x")
        with mock.patch.object(agentmod, "make_client", return_value=ai):
            ag = agentmod.Agent(cfg, LOG, task=task, browser=self.session,
                                on_event=lambda kind, a, msg, **kw: events.append((kind, msg, kw)))
            answers = list(answers)

            def answer():
                while ag.is_alive():
                    if ag.waiting_question and answers:
                        ag.answer(answers.pop(0))
                    time.sleep(0.02)
            ag.start()
            threading.Thread(target=answer, daemon=True).start()
            ag.join(90)
        return ag, ai, events

    def page_eval(self, js):
        return self.session.call(lambda: self.session._active().evaluate(js))

    # ------------------------------------------------------------------ kiểm tra
    def test_snapshot_lists_elements_with_vietnamese_names(self):
        self.session.goto("http://fy.test/quiz")
        snap = self.session.snapshot()
        text = br.describe(snap.elements, snap.size)
        self.assertIn('radio "Hà Nội" (unchecked)', text)
        self.assertIn('textbox "Họ và tên"', text)
        self.assertIn("options: Lớp 10 | Lớp 11 | Lớp 12", text)
        self.assertIn('link "Tiếp tục ➜"', text)
        self.assertNotIn('label "Hà Nội"', text)            # nhãn trùng ô chọn bị gộp
        self.assertEqual(snap.title, "Bài 1 - Học Vui")
        self.assertTrue(snap.jpeg.startswith(b"\xff\xd8"))

    def test_full_lesson_in_background(self):
        def s1(t):
            return {"thought": "làm câu 1-3", "status": "working", "actions": [
                {"type": "click", "id": find_id(t, "Hà Nội")},
                {"type": "type", "id": find_id(t, "Họ và tên"), "text": "Nguyễn Thị Thanh Hương"},
                {"type": "select", "id": find_id(t, "Lớp 10"), "option": "Lớp 12"},
                {"type": "click", "id": find_id(t, "Tiếp tục")},
                {"type": "click", "id": find_id(t, "Hà Nội")}]}   # sau khi đã sang trang → bị bỏ

        def s2(t):
            self.assertIn("PAGE: Bài 2 - Kéo thả", t)
            x, _y = pos(t, "Con mèo")
            # AI nhắm hơi cao hơn chỗ trống (ô thả chỉ cao 14 px) → lần thả đầu trượt, app tự thử quanh đó
            return {"thought": "kéo thả", "status": "working", "actions": [
                {"type": "drag", "id": find_id(t, "Con mèo"), "to_x": x + 120, "to_y": self.blank_y() - 14}]}

        def s3(t):
            self.assertIn("the drop only took effect", t)
            return {"thought": "xong", "status": "done", "report": "Đã làm xong bài 1 và 2.", "actions": []}
        ag, ai, events = self.run_agent([s1, s2, s3])
        self.assertEqual(ag.outcome, ("done", "Đã làm xong bài 1 và 2."), ai.prompts[-1][-2000:])
        self.assertIn("ok: fill 22 chars into", ai.prompts[1])
        self.assertNotIn("Hà Nội\" | ok: click", ai.prompts[1].split("Tiếp tục")[1])   # thao tác sau khi sang trang bị bỏ
        self.assertIn("RED RINGS", ai.prompts[1])
        self.assertEqual(self.page_eval("document.getElementById('res').textContent"), "Đúng rồi!")
        self.assertTrue(any(k == "frame" and kw.get("jpeg") for k, _m, kw in events))
        self.assertIn("YOUR OWN web browser", ai.systems[0])

    def blank_y(self):
        """Tâm chỗ trống theo thang 0–1000 của ảnh."""
        y, vh = self.page_eval("(() => { const r = document.getElementById('dst').getBoundingClientRect(); "
                               "return [r.top + r.height / 2, innerHeight]; })()")
        return round(y * 1000 / vh)

    def test_vietnamese_typing_exact(self):
        self.session.goto("http://fy.test/quiz")
        ag, ai, _ = self.run_agent([
            lambda t: {"thought": "gõ", "status": "working", "actions": [
                {"type": "type", "id": find_id(t, "Họ và tên"), "text": "Đặng Thị Ngọc Hoà – lớp 12A ✓"}]},
            lambda t: {"thought": "xong", "status": "done", "report": "ok", "actions": []}], url="")
        self.assertEqual(self.page_eval("document.getElementById('ten').value"), "Đặng Thị Ngọc Hoà – lớp 12A ✓")
        self.assertEqual(self.page_eval("window.__typed"), "Đặng Thị Ngọc Hoà – lớp 12A ✓")

    def test_new_tab_and_read_page(self):
        ag, ai, _ = self.run_agent([
            lambda t: {"thought": "mở tài liệu", "status": "working", "actions": [
                {"type": "click", "id": find_id(t, "Mở tài liệu")}]},
            lambda t: {"thought": "đọc", "status": "working", "actions": [{"type": "read_page"}]},
            lambda t: {"thought": "xong", "status": "done", "report": "Đáp án là Hà Nội", "actions": []}])
        self.assertEqual(ag.outcome[0], "done")
        self.assertIn("PAGE: Tài liệu", ai.prompts[1])
        self.assertIn("Tabs: [0]", ai.prompts[1])
        self.assertIn("PAGE TEXT:\nĐáp án câu 1 là Hà Nội.", ai.prompts[2])
        self.session.call(lambda: [p.close() for p in self.session.ctx.pages[1:]])

    def test_listen_inside_page(self):
        import voice
        heard = {}

        def transcribe(cfg, data, timeout=90, filename="", task=""):
            heard["bytes"], heard["task"] = len(data), task
            return "Hello, my name is Tom. I live in Hanoi."
        with mock.patch.object(voice, "transcribe", transcribe):
            ag, ai, events = self.run_agent([
                lambda t: {"thought": "nghe", "status": "working", "actions": [
                    {"type": "listen", "id": find_id(t, "Nghe"), "seconds": 20}]},
                lambda t: {"thought": "xong", "status": "done", "report": "Tom sống ở Hà Nội", "actions": []}],
                url="http://fy.test/audio")
        self.assertEqual(ag.outcome[0], "done", ai.prompts[-1][-1500:])
        self.assertIn("TRANSCRIPT: Hello, my name is Tom.", ai.prompts[1])
        self.assertEqual(heard["task"], "listen")
        self.assertGreater(heard["bytes"], 16000 * 2)          # ≥ 1 giây tiếng 16 kHz
        self.assertIn("listening_web", [k for k, _m, _kw in events])

    def test_login_asks_user_and_never_types_password(self):
        ag, ai, events = self.run_agent([
            lambda t: {"thought": "gõ mật khẩu?", "status": "working", "actions": [
                {"type": "type", "id": find_id(t, "Mật khẩu"), "text": "123456"}]},
            lambda t: {"thought": "cần đăng nhập", "status": "need_user", "show_browser": True,
                       "question": "Bạn đăng nhập giúp mình nhé, xong thì trả lời 'xong'.", "actions": []},
            lambda t: {"thought": "xong", "status": "done", "report": "ok", "actions": []}],
            url="http://fy.test/login", answers=["xong"])
        self.assertIn("FAILED type: không gõ vào ô mật khẩu", ai.prompts[1])
        self.assertIn("password field — never type secrets", ai.prompts[0])
        kinds = [k for k, _m, _kw in events]
        self.assertLess(kinds.index("browser_show"), kinds.index("browser_hide"))
        self.assertIn("USER ANSWER: xong", ai.prompts[2])
        self.assertEqual(self.page_eval("document.getElementById('p').value"), "")

    def test_reopens_after_user_closes_the_browser(self):
        """Bạn bấm ✕ trên cửa sổ trình duyệt của trợ lý → lần sau tự mở lại, không kẹt lỗi
        "Target page, context or browser has been closed"."""
        s = br.BrowserSession(lambda: Config(), safe_print, headless=True, profile_dir=tempfile.mkdtemp())
        try:
            s.start(timeout=120)
            s.call(lambda: s._active().set_content("<p>trước</p>"))

            def user_closes():
                s.ctx.new_cdp_session(s._active()).send("Browser.close")
            try:
                s.call(user_closes)
            except Exception:  # noqa: BLE001 — đóng giữa lúc đang gọi
                pass
            time.sleep(1)
            snap = s.snapshot()                          # tự mở lại
            self.assertTrue(snap.jpeg.startswith(b"\xff\xd8"))
            self.assertTrue(s.alive)
            s.call(lambda: s._active().set_content("<button>Sau khi mở lại</button>"))
            self.assertEqual([e.name for e in s.snapshot().elements], ["Sau khi mở lại"])
        finally:
            s.close()

    def test_click_by_visible_text(self):
        """Nút không có trong danh sách phần tử: AI bấm theo chữ hiện trên nút."""
        ag, ai, _ = self.run_agent([
            lambda t: {"thought": "bấm theo chữ", "status": "working", "actions": [
                {"type": "click", "text": "Tiếp tục ➜"}]},
            lambda t: {"thought": "xong", "status": "done", "report": "ok", "actions": []}])
        self.assertIn('ok: click text "Tiếp tục ➜"', ai.prompts[1])
        self.assertIn("PAGE: Bài 2 - Kéo thả", ai.prompts[1])

    def test_blocked_keys(self):
        self.assertEqual(br.to_pw_key("ctrl+a"), "Control+a")
        self.assertEqual(br.to_pw_key("Enter"), "Enter")
        for k in ("ctrl+w", "alt+f4", "ctrl+shift+i", "f12"):
            with self.assertRaises(ValueError):
                br.to_pw_key(k)


@unittest.skipUnless(HAVE_PW and br.IS_WIN, "chỉ chạy trên Windows")
class HiddenWindowTests(unittest.TestCase):
    """Trình duyệt có cửa sổ thật (như khi dùng app) phải nằm ngoài màn hình mà vẫn chạy bình thường."""

    def test_offscreen_window_keeps_working(self):
        s = br.BrowserSession(lambda: Config(), safe_print, headless=False, profile_dir=tempfile.mkdtemp())
        try:
            s.start(timeout=120)
        except br.BrowserError:
            raise
        try:
            self.assertIn(s.hidden_how, ("offscreen", "minimized"))
            self.assertFalse(s.visible)

            def page():
                p = s._active()
                p.set_content("<p id=n>0</p><script>let i = 0; setInterval(() => n.textContent = ++i, 100)</script>")
                p.wait_for_timeout(1500)
                return int(p.evaluate("n.textContent")), p.evaluate("[screenX, screenY]")
            ticks, (sx, sy) = s.call(page)
            self.assertGreaterEqual(ticks, 8, "hẹn giờ trong trang bị làm chậm khi nằm ngầm")
            if s.hidden_how == "offscreen":
                self.assertLess(min(sx, sy), -10000)
            snap = s.snapshot()
            self.assertGreater(len(snap.jpeg), 1000)
            self.assertTrue(s.show(True))
            self.assertTrue(s.visible)
            x, y = s.call(lambda: s._active().evaluate("[screenX, screenY]"))
            self.assertGreater(x, -100)
            self.assertTrue(s.show(False))
            self.assertFalse(s.visible)
            self.assertGreater(len(s.snapshot().jpeg), 1000)
            safe_print(f"hidden as: {s.hidden_how} channel: {s.channel}")
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
