"""Kiểm tra bộ não nhân vật nổi (không cần màn hình)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pet_brain import PetBrain, build_world  # noqa: E402

AREA = [(0, 0, 1920, 1040)]          # taskbar ở dưới: mặt đất y = 1040
WIN = (600, 400, 700, 640)           # cửa sổ chạm taskbar: mép trên y = 400, cạnh trái x = 600


def run(brain, cursor, seconds, key=False, windows=(WIN,), areas=AREA):
    segs, walls = build_world(list(windows), areas)
    brain.set_world(segs, walls)
    t = 0.0
    while t < seconds:
        brain.update(1 / 30, cursor, key_pressed=key, now=t)
        t += 1 / 30
    return brain


class WorldTests(unittest.TestCase):
    def test_occlusion_and_maximized(self):
        top = (700, 100, 300, 200)        # cửa sổ trên cùng nằm cao hơn, không che mép trên của WIN
        cover = (650, 350, 200, 200)      # che một đoạn mép trên của WIN (y=400 nằm trong 350..550)
        maxed = (0, -8, 1920, 1048)       # cửa sổ phóng to: không có bậc ở mép trên
        segs, walls = build_world([top, cover, WIN, maxed], AREA)
        win_tops = [(s.x1, s.x2) for s in segs if s.y == 400]
        self.assertEqual(win_tops, [(600.0, 650.0), (850.0, 1300.0)])
        self.assertFalse(any(s.y == -8 for s in segs))
        self.assertTrue(any(s.ground and s.y == 1040 for s in segs))
        left = [w for w in walls if w.x == 600 and w.side == "left"]
        self.assertEqual((left[0].top, left[0].bottom), (400, 1040))


class BrainTests(unittest.TestCase):
    def new(self, x=200):
        b = PetBrain(150, 150, (x, 1040))
        b.greet = 0
        return b

    def test_walks_toward_cursor_on_ground(self):
        b = run(self.new(200), (500, 1000), 3)
        self.assertAlmostEqual(b.x, 500, delta=7)
        self.assertEqual(b.facing, "right")
        self.assertEqual(b.phys, "stand")

    def test_climbs_window_to_reach_cursor_above(self):
        b = run(self.new(200), (900, 380), 8)
        self.assertEqual(b.phys, "stand")
        self.assertEqual(b.y, 400)          # đứng trên thanh tiêu đề
        self.assertAlmostEqual(b.x, 900, delta=8)

    def test_drops_off_window_when_cursor_below(self):
        b = run(self.new(200), (900, 380), 8)
        b = run(b, (1600, 1000), 6)
        self.assertEqual(b.y, 1040)
        self.assertAlmostEqual(b.x, 1600, delta=8)

    def test_jumps_to_grab_wall_slightly_above(self):
        floating = (600, 400, 700, 560)     # đáy cửa sổ ở y=960, cách mặt đất 80px — nhảy lên bám được
        b = run(self.new(200), (900, 380), 10, windows=(floating,))
        self.assertEqual(b.y, 400)

    def test_typing_stops_and_looks_at_keyboard(self):
        b = run(self.new(200), (900, 1000), 0.5, key=True)
        x = b.x
        b = run(b, (900, 1000), 0.5, key=True)
        self.assertEqual(b.anim, "type")
        self.assertEqual(b.x, x)

    def test_rests_then_sits_when_cursor_still(self):
        b = run(self.new(500), (500, 1000), 20)
        self.assertEqual(b.anim, "sit")

    def test_drag_release_falls_onto_window_top(self):
        b = self.new(200)
        run(b, (200, 1000), 0.2)
        b.grab((200, 950))
        run(b, (900, 200), 0.5)
        self.assertEqual(b.phys, "drag")
        b.release()
        run(b, (900, 200), 3)
        self.assertEqual((b.phys, b.y), ("stand", 400))

    def test_falls_when_window_disappears(self):
        b = run(self.new(200), (900, 380), 8)
        run(b, (900, 380), 3, windows=())
        self.assertEqual(b.y, 1040)

    def test_hard_landing_splashes_then_stands_still(self):
        b = self.new(900)
        run(b, (900, 1000), 0.2)
        b.grab((900, 950))                           # nhấc lên cao hơn thanh tiêu đề ~110px rồi thả
        run(b, (900, 200), 0.5)
        b.release()
        segs, walls = build_world([WIN], AREA)
        b.set_world(segs, walls)
        t, seen = 0.0, []
        while b.phys != "stand" and t < 3:          # rơi tới khi chạm thanh tiêu đề
            b.update(1 / 30, (900, 300), now=t)
            t += 1 / 30
        self.assertEqual((b.anim, b.y), ("land", 400))
        x = b.x
        for _ in range(int(0.5 * 30)):              # đang tiếp đất: đứng yên dù chuột ở xa
            b.update(1 / 30, (1250, 380), now=t)
            seen.append(b.anim)
            t += 1 / 30
        self.assertEqual(set(seen), {"land"})
        self.assertEqual(b.x, x)
        run(b, (1250, 380), 1.0)
        self.assertNotEqual(b.anim, "land")

    def test_small_step_and_climbing_up_do_not_splash(self):
        b = run(self.new(200), (900, 380), 8)        # leo lên thanh tiêu đề: không bắn nước
        self.assertEqual(b.y, 400)
        self.assertEqual(b.landing, 0.0)
        b.vy = 300.0                                 # chạm đất chậm (bước hụt một chút)
        b._land(b.surface, splash=b.vy >= 600.0)
        self.assertEqual((b.anim, b.landing), ("idle", 0.0))




class SkinFallbackTests(unittest.TestCase):
    def test_pet_states_fall_back_sensibly(self):
        import skins
        sk = skins.Skin(id="x", name="x", root=None,
                        states={"idle": skins.StateSpec("builtin"), "walk": skins.StateSpec("builtin"),
                                "work": skins.StateSpec("builtin")})
        self.assertEqual(sk.spec("climb")[0], "walk")
        self.assertEqual(sk.spec("type")[0], "work")
        self.assertEqual(sk.spec("fall")[0], "idle")
        self.assertEqual(sk.spec("sit")[0], "idle")
        self.assertEqual(sk.spec("land")[0], "idle")    # gói tự vẽ chưa có cảnh tiếp đất: đứng yên như cũ
        self.assertEqual(len(skins.builtin().frames("land")[0]), 11)
        self.assertEqual(skins.builtin().facing, "left")

    def test_per_state_facing_parsed(self):
        import json
        import tempfile

        import skins
        from PIL import Image
        root = tempfile.mkdtemp()
        for st in ("idle", "walk"):
            os.makedirs(os.path.join(root, st))
            Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(os.path.join(root, st, "00.png"))
        with open(os.path.join(root, "skin.json"), "w") as f:
            json.dump({"name": "T", "character": {"facing": "left", "states": {
                "idle": {"frames": "idle", "facing": "front"}, "walk": {"frames": "walk"},
                "talk": {"frames": "idle", "facing": "sideways"}}}}, f)
        sk = skins.parse_manifest(root)
        self.assertEqual(sk.states["idle"].facing, "front")
        self.assertEqual(sk.states["walk"].facing, "")
        self.assertEqual(sk.states["talk"].facing, "")
        self.assertEqual(sk.facing, "left")


if __name__ == "__main__":
    unittest.main()
