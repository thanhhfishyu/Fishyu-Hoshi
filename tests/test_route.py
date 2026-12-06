"""Việc trên web (dù để Việc chung / Học tập) phải chạy trong trình duyệt ngầm, không dùng chuột của người dùng."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tasks import web_route  # noqa: E402
from uia import looks_like_url  # noqa: E402


class WebRouteTests(unittest.TestCase):
    def test_web_tasks_go_to_the_background_browser(self):
        self.assertEqual(web_route("Làm bài", "Vào azota.vn/de-thi/123 làm bài"), "https://azota.vn/de-thi/123")
        self.assertEqual(web_route("Làm bài", "Làm bài trên trang https://olm.vn/bt?id=5."), "https://olm.vn/bt?id=5")
        self.assertEqual(web_route("Bài nghe", "Mở youtube nghe bài nghe unit 5"), "https://www.youtube.com")
        self.assertEqual(web_route("Gửi thư", "Gửi email bằng Gmail cho cô chủ nhiệm"), "https://mail.google.com")
        self.assertEqual(web_route("Điền form", "Điền Google Form khảo sát"), "https://docs.google.com/forms")
        self.assertEqual(web_route("Giá vàng", "Tra cứu giá vàng hôm nay"), "")       # web, trang chưa rõ
        self.assertEqual(web_route("x", "", url="https://lms.example.edu/c/1"), "https://lms.example.edu/c/1")
        self.assertEqual(web_route("Bài", "Vào http://lms.truong.school/bai-1, làm bài"), "http://lms.truong.school/bai-1")

    def test_desktop_and_plain_tasks_stay(self):
        for text in ("Nhập số liệu vào Excel", "Soạn văn bản Word", "Nhắn Zalo cho mẹ", "Sắp xếp file trong thư mục",
                     "Viết mail cho a@b.com", "Tóm tắt đoạn văn này", "Mở Premiere cắt video"):
            self.assertIsNone(web_route("Việc", text), text)
        self.assertEqual(web_route("Zalo", "Nhắn tin trên chat.zalo.me cho Lan"), "https://chat.zalo.me")

    def test_address_bar_values(self):
        for v in ("https://azota.vn/x", "olm.vn/bai-tap", "abc.edu.vn"):
            self.assertTrue(looks_like_url(v), v)
        for v in ("", "Tìm kiếm trên Google", "hello"):
            self.assertFalse(looks_like_url(v), v)


if __name__ == "__main__":
    unittest.main()
