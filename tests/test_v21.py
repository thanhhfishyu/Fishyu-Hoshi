"""Kiểm tra tính năng 2.1: mở ứng dụng, trí nhớ, gói giao diện, kiểm tra bản mới."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("APPDATA", tempfile.mkdtemp(prefix="fishyu-test-"))

from PIL import Image  # noqa: E402

import apps  # noqa: E402
import chat  # noqa: E402
import memory  # noqa: E402
import prompts  # noqa: E402
import skins  # noqa: E402
import updates  # noqa: E402
from config import Config  # noqa: E402


class AppsTests(unittest.TestCase):
    def test_normalize_vietnamese(self):
        self.assertEqual(apps.normalize("  Máy Tính  "), "may tinh")
        self.assertEqual(apps.normalize("Đồng hồ"), "dong ho")

    def test_blocked_system_tools(self):
        for name in ("cmd", "PowerShell", "Task Manager", "Cài đặt", "shutdown", "Control Panel", "regedit", ""):
            self.assertTrue(apps.is_blocked(name), name)
        for name in ("Excel", "Zalo", "Google Chrome", "Word", "Máy tính", "Notepad"):
            self.assertFalse(apps.is_blocked(name), name)

    def test_window_matching_prefers_process_name(self):
        wins = [apps.Window(1, "Báo cáo tháng 10 - Word", "WINWORD.EXE", False, (0, 0, 10, 10)),
                apps.Window(2, "Bảng chấm công.xlsx - Excel", "EXCEL.EXE", True, (0, 0, 10, 10)),
                apps.Window(3, "Excel tips - Google Chrome", "chrome.exe", False, (0, 0, 10, 10))]
        self.assertEqual(apps.find_window("Excel", wins).hwnd, 2)
        self.assertEqual(apps.find_window("chấm công", wins).hwnd, 2)
        self.assertEqual(apps.find_window("word", wins).hwnd, 1)
        self.assertIsNone(apps.find_window("Zalo", wins))
        self.assertIn("(thu nhỏ)", wins[1].label())

    def test_general_prompt_mentions_app_actions(self):
        p = prompts.general_prompt("Cá", "Thanh")
        self.assertIn('"open_app"', p)
        self.assertIn("switch_app", p)
        self.assertNotIn("{", p.split("Reply with ONLY")[0].replace('{"type"', ""))


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.m = memory.MemoryStore(os.path.join(tempfile.mkdtemp(), "memory.json"))

    def test_add_dedupe_and_secret_filter(self):
        self.assertTrue(self.m.add("Thích uống trà sữa ít đường"))
        self.assertFalse(self.m.add("thích uống trà sữa, ít đường!"))
        self.assertFalse(self.m.add("Mật khẩu email là abc123"))
        self.assertFalse(self.m.add("Số thẻ 4111 1111 1111 1111"))
        self.assertEqual(len(self.m.facts), 1)
        again = memory.MemoryStore(self.m.path)
        self.assertEqual(again.text(), "- Thích uống trà sữa ít đường")

    def test_edit_remove_clear(self):
        self.m.add_many(["Làm kế toán", "Hay thức khuya"])
        self.m.update(0, "Làm kế toán ở công ty gỗ")
        self.m.remove(1)
        self.assertEqual([f["text"] for f in self.m.facts], ["Làm kế toán ở công ty gỗ"])
        self.m.clear()
        self.assertEqual(self.m.facts, [])


class ChatProfileTests(unittest.TestCase):
    def test_profile_and_memory_in_prompt(self):
        cfg = Config(user_name="Thanh", assistant_name="Sakura", assistant_pronouns="em - anh",
                     assistant_likes="Bánh flan", user_about="Sinh viên năm 3")
        store = chat.ChatStore(os.path.join(tempfile.mkdtemp(), "chat.json"))
        store.add("user", "Chào em")
        system, _ = chat.build_request(store, cfg, "(trống)", "- Thích mèo")
        for s in ("Sakura", "em - anh", "Bánh flan", "Sinh viên năm 3", "Thích mèo", '"remember"'):
            self.assertIn(s, system)

    def test_parse_full_reply(self):
        d = chat.parse_reply_full(json.dumps({"reply": "Dạ", "task": None, "remember": ["Thích mèo", 5, None],
                                              "mood": "HAPPY"}))
        self.assertEqual(d["remember"], ["Thích mèo", "5"])
        self.assertEqual(d["mood"], "happy")
        self.assertEqual(chat.parse_reply_full('{"reply": "x", "mood": "dance"}')["mood"], "talk")


def _png(path, color=(255, 0, 0, 255), size=(64, 64)):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGBA", size, color).save(path)


class SkinTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["APPDATA"] = self.tmp  # cài gói vào thư mục riêng của bài kiểm tra

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_builtin_has_all_states(self):
        sk = skins.builtin()
        self.assertEqual(set(sk.states), set(skins.ALL_STATES))
        frs, spec = sk.frames("talk")
        self.assertGreater(len(frs), 4)
        self.assertEqual(frs[0].size, (512, 512))
        self.assertEqual(sk.avatar_image(40).size, (40, 40))

    def test_template_roundtrip_install_and_pack(self):
        folder = skins.export_template(self.tmp, "Sakura Chan")
        for st in skins.STATE_NAMES:
            self.assertTrue(os.path.isfile(os.path.join(folder, st, "00.png")))
        self.assertTrue(os.path.isfile(os.path.join(folder, "HUONG_DAN.md")))
        sk, warnings = skins.install(folder)
        self.assertEqual(sk.id, "sakura-chan")
        self.assertEqual(warnings, [])
        self.assertEqual(sk.persona["name"], "Sakura Chan")
        self.assertEqual(sk.theme["light"]["accent"], "#0e74c4")
        with self.assertRaises(skins.SkinExists):
            skins.install(folder)
        out = skins.pack(folder, os.path.join(self.tmp, "sakura.fishyu"))
        sk2, _ = skins.install(out, overwrite=True)
        self.assertIn("sakura-chan", [s.id for s in skins.list_skins()])
        self.assertGreater(len(sk2.frames("happy")[0]), 1)
        skins.remove("sakura-chan")
        self.assertEqual(skins.get("sakura-chan").id, skins.BUILTIN_ID)

    def test_minimal_folder_without_manifest_sheet_and_gif(self):
        root = os.path.join(self.tmp, "Mèo Mun")
        for i in range(3):
            _png(os.path.join(root, "idle", f"{i}.png"))
        sheet = Image.new("RGBA", (64 * 4, 64), (0, 0, 255, 255))
        sheet.save(os.path.join(root, "talk.png"))
        frames = [Image.new("RGB", (64, 64), c) for c in ((255, 0, 0), (0, 255, 0))]
        frames[0].save(os.path.join(root, "think.gif"), save_all=True, append_images=frames[1:], duration=100)
        with open(os.path.join(root, "skin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "Mèo Mun", "character": {"states": {
                "talk": {"sheet": "talk.png", "columns": 4, "fps": 12},
                "think": {"gif": "think.gif"},
                "happy": {"frames": "happy/*.png"}}},  # thư mục không có → cảnh báo, bỏ qua
                "theme": {"colors": {"accent": "#ff66aa", "bogus": "#000000"}, "dark": {"bg": "nope"}}}, f)
        sk, warnings = skins.install(root)
        self.assertEqual(sk.id, "meo-mun")
        self.assertEqual(len(sk.frames("talk")[0]), 4)
        self.assertEqual(len(sk.frames("think")[0]), 2)
        self.assertEqual(sk.frames("sad")[0], sk.frames("idle")[0])  # thiếu → dùng idle
        self.assertTrue(any("happy" in w for w in warnings))
        self.assertEqual(sk.theme, {"light": {"accent": "#ff66aa"}, "dark": {"accent": "#ff66aa"}})

    def test_rejects_zip_slip_and_missing_idle(self):
        bad = os.path.join(self.tmp, "bad.fishyu")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("skin.json", "{}")
            z.writestr("../../evil.png", "x")
        with self.assertRaises(skins.SkinError):
            skins.install(bad)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.tmp), "evil.png")))
        noidle = os.path.join(self.tmp, "noidle.zip")
        with zipfile.ZipFile(noidle, "w") as z:
            z.writestr("pack/skin.json", json.dumps({"name": "X"}))
            z.writestr("pack/run.exe", "MZ")
        with self.assertRaises(skins.SkinError):
            skins.install(noidle)

    def test_ignores_non_image_files_and_finds_nested_root(self):
        src = os.path.join(self.tmp, "src")
        _png(os.path.join(src, "idle", "00.png"))
        with open(os.path.join(src, "skin.json"), "w") as f:
            json.dump({"name": "Nested"}, f)
        z = os.path.join(self.tmp, "nested.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.write(os.path.join(src, "skin.json"), "Nested/skin.json")
            zf.write(os.path.join(src, "idle", "00.png"), "Nested/idle/00.png")
            zf.writestr("Nested/virus.bat", "echo hi")
        sk, _ = skins.install(z)
        self.assertFalse(os.path.exists(os.path.join(sk.root, "virus.bat")))
        self.assertEqual(len(sk.frames("idle")[0]), 1)


class UpdateTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertTrue(updates.is_newer("v2.2.0", "2.1.0"))
        self.assertTrue(updates.is_newer("v2.10.0", "2.9.9"))
        self.assertFalse(updates.is_newer("v2.1.0", "2.1.0"))
        self.assertFalse(updates.is_newer("v2.0.0", "2.1.0"))
        self.assertFalse(updates.is_newer("", "2.1.0"))

    def test_version_compare_missing_parts(self):
        # thẻ ghi thiếu số cuối vẫn là cùng một bản
        self.assertFalse(updates.is_newer("v3.3.0", "3.3"))
        self.assertFalse(updates.is_newer("v3.3", "3.3.0"))
        self.assertTrue(updates.is_newer("v3.4", "3.3.0"))
        self.assertTrue(updates.is_newer("v4", "3.9.9"))
        # chữ đi kèm (vd. bản thử) không làm lệch phép so sánh
        self.assertFalse(updates.is_newer("v3.3.0-beta", "3.3.0"))
        self.assertTrue(updates.is_newer("Fishyu Hoshi 3.3.1", "3.3.0"))


if __name__ == "__main__":
    unittest.main()
