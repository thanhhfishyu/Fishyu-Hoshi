"""Hồi quy cho bản 2.3.1: lỗi kiểu ctypes dùng chung (LP__RECT) và menu hệ thống bật lên khi gõ tiếng Việt."""
from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import unittest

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


if __name__ == "__main__":
    unittest.main()
