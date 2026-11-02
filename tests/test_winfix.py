"""Hồi quy cho bản 2.3.1: lỗi kiểu ctypes dùng chung (LP__RECT) và menu hệ thống bật lên khi gõ tiếng Việt."""
from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import unittest
import unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import winutil  # noqa: E402

IS_WIN = sys.platform == "win32"


class SharedCtypesTests(unittest.TestCase):
    def test_no_module_changes_shared_windll(self):
        """Không module nào được đặt argtypes / restype lên ctypes.windll.* dùng chung (thư viện khác cũng dùng nó)."""
        bad = []
        for name in sorted(os.listdir(ROOT)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                src = f.read()
            for i, line in enumerate(src.splitlines(), 1):
                if re.search(r"windll\.\w+\.\w+\.(argtypes|restype)\s*=", line) or \
                        re.search(r"=\s*ctypes\.windll\.(user32|kernel32)\s*$", line):
                    bad.append(f"{name}:{i}: {line.strip()}")
        self.assertEqual(bad, [])

    @unittest.skipUnless(IS_WIN, "chỉ chạy trên Windows")
    def test_window_helpers_work_after_apps_and_uiautomation(self):
        import apps
        import uia
        uia.available()                     # thư viện uiautomation đặt restype lên ctypes.windll dùng chung
        winutil.foreground_fullscreen()     # trước đây: TypeError expected LP__RECT instance…
        self.assertTrue(winutil.primary_screen()[2] > 0)
        self.assertTrue(winutil.work_areas())
        winutil.foreground_is_window_at(10, 10)
        apps.list_windows()
        apps.foreground_process()
        self.assertGreaterEqual(winutil.idle_seconds(), 0)


@unittest.skipUnless(IS_WIN, "chỉ chạy trên Windows")
class KeyboardSysMenuTests(unittest.TestCase):
    def test_keyboard_menu_blocked_other_commands_pass(self):
        import tkinter as tk
        u = ctypes.WinDLL("user32")
        u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        u.SendMessageW.restype = ctypes.c_ssize_t
        u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
        root = tk.Tk()
        try:
            root.geometry("240x120+60+60")
            root.update()
            self.assertTrue(winutil.block_keyboard_sysmenu(root))
            self.assertTrue(winutil.block_keyboard_sysmenu(root))     # gọi lại không cài chồng
            hwnd = winutil._hwnd_of(root)
            before = winutil.guard_hits
            # chốt an toàn: nếu chặn hỏng, menu mở ra sẽ treo test — huỷ menu sau 3 giây
            t = threading.Timer(3.0, lambda: u.PostMessageW(hwnd, 0x001F, 0, 0))   # WM_CANCELMODE
            t.start()
            u.SendMessageW(hwnd, 0x0112, 0xF100, 0x20)       # WM_SYSCOMMAND, SC_KEYMENU, Alt+Space
            u.SendMessageW(hwnd, 0x0112, 0xF100, 0)          # Alt nhấn rồi thả
            t.cancel()
            self.assertEqual(winutil.guard_hits, before + 2)
            u.SendMessageW(hwnd, 0x0112, 0xF020, 0)          # SC_MINIMIZE vẫn chạy bình thường
            root.update()
            self.assertEqual(root.state(), "iconic")
        finally:
            root.destroy()


class FatalApiErrorTests(unittest.TestCase):
    """Bản 2.4: key sai / không có model thì dừng việc ngay, không thử lại mỗi vài giây tới hết số bước."""

    def resp(self, status, text):
        import json as _json

        class R:
            status_code = status
            headers = {}

            def json(self):
                return _json.loads(text)
        r = R()
        r.text = text
        return r

    def test_404_upstream_is_fatal_with_hint(self):
        import llm
        with self.assertRaises(llm.FatalLLMError) as cm:
            llm._raise_for(self.resp(404, '{"error": {"message": "The upstream resource was not found."}}'))
        self.assertIn("chọn model khác", str(cm.exception))
        with self.assertRaises(llm.FatalLLMError):
            llm._raise_for(self.resp(401, '{"error": {"message": "invalid api key"}}'))

    def test_retry_404_twice_then_give_up(self):
        import llm

        class C:
            calls = 0

            def complete(self, *a):
                C.calls += 1
                raise llm.FatalLLMError("Không tìm thấy model", 404)
        import itertools
        import types
        clock = itertools.count(0, 1.0)                # đồng hồ giả: mỗi lần hỏi trôi 1 giây
        fake_time = types.SimpleNamespace(time=lambda: next(clock), sleep=lambda _s: None)
        with unittest.mock.patch.object(llm, "time", fake_time):
            with self.assertRaises(llm.FatalLLMError):
                llm.complete_with_retry(C(), "s", "u", None, threading.Event(), lambda m: None)
        self.assertEqual(C.calls, 3)

    def test_agent_stops_at_once(self):
        import agent as agentmod
        import llm
        import tasks
        from config import Config

        class C:
            calls = 0
            usage = {"calls": 0, "in": 0, "out": 0}

            def complete(self, *a):
                C.calls += 1
                raise llm.FatalLLMError("Key không hợp lệ", 401)
        t = tasks.Task(title="x", instruction="y", mode="tools", workspace=os.path.dirname(os.path.abspath(__file__)))
        with unittest.mock.patch.object(agentmod, "make_client", return_value=C()):
            ag = agentmod.Agent(Config(min_interval=0, api_key="k"), lambda m: None, task=t)
            ag.start()
            ag.join(10)
        self.assertEqual(ag.outcome[0], "failed")
        self.assertTrue(ag.fatal)
        self.assertEqual(C.calls, 1)


@unittest.skipUnless(IS_WIN, "chỉ chạy trên Windows")
class TypingTests(unittest.TestCase):
    def test_types_vietnamese_into_notepad(self):
        import subprocess
        import time

        import apps
        import uia
        from actions import Executor
        text = "Chào bạn, hiện tại Thanh đang nghỉ trưa ạ. Ừ, được nhé — ổn áp 100%!"
        proc = subprocess.Popen(["notepad.exe"])
        try:
            win = None
            for _ in range(40):
                time.sleep(0.25)
                win = apps.find_window("notepad")
                if win:
                    break
            self.assertIsNotNone(win)
            apps.bring_to_front(win.hwnd)
            time.sleep(0.5)
            x, y, w, h = win.rect
            region = (x + 8, y + 8, w - 16, h - 16)
            ex = Executor(region, threading.Event(), 400, 500, lambda m: None, fast=True)
            ex.focus_point = (x + w // 2, y + h // 2)
            winutil.set_foreground(win.hwnd)
            time.sleep(0.3)
            ex.type_text(text)
            time.sleep(0.5)
            with uia.ThreadInit():
                vals = [e.value for e in uia.snapshot(region) if e.kind in ("Edit", "Document")]
            self.assertTrue(any(text in v for v in vals), vals)
        finally:
            proc.kill()


if __name__ == "__main__":
    unittest.main()
