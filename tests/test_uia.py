"""Kiểm tra phần đọc cấu trúc giao diện. Phần chạy thật với Notepad chỉ chạy trên Windows."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uia  # noqa: E402

REGION = (100, 100, 800, 600)


def el(kind, name, rect, **kw):
    return uia.Element(0, kind, name, rect, **kw)


class FilterTests(unittest.TestCase):
    def test_keeps_visible_in_region_and_numbers_in_reading_order(self):
        raw = [el("Button", "Lưu", (700, 600, 760, 630)),
               el("Edit", "Họ tên", (150, 150, 400, 175), value="Thanh"),
               el("Button", "Ngoài vùng", (1000, 150, 1060, 175)),
               el("Text", "", (150, 300, 200, 320)),                 # chữ không tên → bỏ
               el("Button", "Lưu", (701, 601, 761, 631)),            # trùng lặp → bỏ
               el("Edit", "Mật khẩu", (150, 200, 400, 225), password=True, value="")]
        out = uia.filter_elements(raw, REGION)
        self.assertEqual([e.name for e in out], ["Họ tên", "Mật khẩu", "Lưu"])
        self.assertEqual([e.id for e in out], [1, 2, 3])
        text = uia.describe(out, REGION)
        self.assertIn('[1] Edit "Họ tên" = "Thanh" @(', text)
        self.assertIn("password field", text)

    def test_password_never_filled(self):
        e = el("Edit", "Mật khẩu", (0, 0, 10, 10), password=True, patterns=("value",))
        with self.assertRaises(uia.ElementError):
            uia.do_set_text(e, "secret")

    def test_norm_coordinates(self):
        self.assertEqual(uia.to_norm(REGION, 500, 400), (500, 500))


@unittest.skipUnless(sys.platform == "win32" and uia.available(), "chỉ chạy trên Windows có UI Automation")
class NotepadTests(unittest.TestCase):
    def test_read_and_fill_notepad(self):
        import apps
        proc = subprocess.Popen(["notepad.exe"])
        try:
            win = None
            for _ in range(40):
                time.sleep(0.25)
                win = apps.find_window("notepad")
                if win:
                    break
            self.assertIsNotNone(win, "không thấy cửa sổ Notepad")
            apps.bring_to_front(win.hwnd)
            region = (win.rect[0] + 8, win.rect[1] + 8, win.rect[2] - 16, win.rect[3] - 16)
            with uia.ThreadInit():
                els = uia.snapshot(region)
                kinds = {e.kind for e in els}
                self.assertTrue(kinds & {"Edit", "Document"}, f"không thấy ô soạn thảo: {kinds}")
                box = next(e for e in els if e.kind in ("Edit", "Document"))
                if "value" in box.patterns:
                    self.assertTrue(uia.do_set_text(box, "Xin chào từ Fishyu"))
                    again = {e.id: e for e in uia.snapshot(region)}
                    vals = [e.value for e in again.values() if e.kind in ("Edit", "Document")]
                    self.assertTrue(any("Fishyu" in v for v in vals), vals)
        finally:
            proc.kill()


if __name__ == "__main__":
    unittest.main()
