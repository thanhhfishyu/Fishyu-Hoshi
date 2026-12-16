"""Kiểm tra nhịp gõ phím (typing_sim) và trình chạy đoạn code của trợ lý (script_runner)."""
from __future__ import annotations

import builtins
import io
import os
import random
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import script_runner  # noqa: E402
from typing_sim import char_delays  # noqa: E402


class CharDelaysTest(unittest.TestCase):
    def test_one_delay_per_char_and_never_too_fast(self):
        text = "Xin chào, Fishyu! Hôm nay học gì?\nỔn."
        d = char_delays(text, rng=random.Random(1))
        self.assertEqual(len(d), len(text))
        self.assertTrue(all(x >= 0.025 for x in d))

    def test_empty_text(self):
        self.assertEqual(char_delays("", rng=random.Random(1)), [])

    def test_same_seed_same_rhythm(self):
        a = char_delays("lặp lại được", rng=random.Random(42))
        b = char_delays("lặp lại được", rng=random.Random(42))
        self.assertEqual(a, b)

    def test_pause_after_sentence_end(self):
        # Ký tự ngay sau dấu chấm luôn được cộng thêm ít nhất 0.35 giây.
        for seed in range(20):
            d = char_delays("a.b", wpm_min=50, wpm_max=50, rng=random.Random(seed))
            self.assertGreater(d[2], 0.35)

    def test_pause_after_newline(self):
        for seed in range(20):
            d = char_delays("a\nb", wpm_min=50, wpm_max=50, rng=random.Random(seed))
            self.assertGreater(d[2], 0.6)

    def test_faster_wpm_types_faster(self):
        text = "aaaa bbbb cccc dddd eeee ffff gggg hhhh" * 5
        slow = sum(char_delays(text, 20, 20, rng=random.Random(3)))
        fast = sum(char_delays(text, 90, 90, rng=random.Random(3)))
        self.assertLess(fast, slow)

    def test_bad_wpm_values_are_clamped(self):
        # wpm âm / bằng 0 / đảo thứ tự không làm chia cho 0 hay lỗi.
        for lo, hi in ((0, 0), (-10, 3), (80, 40)):
            d = char_delays("abc", lo, hi, rng=random.Random(0))
            self.assertEqual(len(d), 3)


class ScriptRunnerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="runner-")
        self.out = os.path.join(self.dir, "out.txt")
        self._saved = (sys.stdout, sys.stderr, list(sys.argv), builtins.open, io.open)

    def tearDown(self):
        sys.stdout, sys.stderr, sys.argv, builtins.open, io.open = (
            self._saved[0], self._saved[1], self._saved[2], self._saved[3], self._saved[4])
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_code(self, code: str) -> tuple[int, str]:
        script = os.path.join(self.dir, "s.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(code)
        rc = script_runner.main([script, self.out])
        with open(self.out, encoding="utf-8") as f:
            return rc, f.read()

    def test_missing_arguments(self):
        self.assertEqual(script_runner.main([]), 2)
        self.assertEqual(script_runner.main(["chỉ_một.py"]), 2)

    def test_output_is_captured_in_utf8(self):
        rc, out = self.run_code('print("Tiếng Việt có dấu: ắ ổ ữ")\n')
        self.assertEqual(rc, 0)
        self.assertIn("Tiếng Việt có dấu: ắ ổ ữ", out)

    def test_error_traceback_goes_to_output(self):
        rc, out = self.run_code("raise ValueError('hỏng rồi')\n")
        self.assertEqual(rc, 1)
        self.assertIn("ValueError", out)
        self.assertIn("hỏng rồi", out)

    def test_sys_exit_codes(self):
        self.assertEqual(self.run_code("import sys; sys.exit(3)\n")[0], 3)
        self.assertEqual(self.run_code("import sys; sys.exit(0)\n")[0], 0)
        rc, out = self.run_code("import sys; sys.exit('thoát kèm lời nhắn')\n")
        self.assertEqual(rc, 1)
        self.assertIn("thoát kèm lời nhắn", out)

    def test_script_sees_its_own_argv(self):
        rc, out = self.run_code("import sys, os; print(os.path.basename(sys.argv[0]), len(sys.argv))\n")
        self.assertEqual(rc, 0)
        self.assertIn("s.py 1", out)

    def test_streams_restored_and_output_closed(self):
        self.run_code("print('xong')\n")
        self.assertIs(sys.stdout, sys.__stdout__)
        # File kết quả đã đóng nên xoá được ngay (Windows không cho xoá file đang mở).
        os.remove(self.out)
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
