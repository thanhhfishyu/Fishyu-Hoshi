"""Kiểm tra luật mini game: nông trại, tâng bóng, oẳn tù tì, cờ ca-rô, và phần thưởng chỉ số."""
from __future__ import annotations

import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-games-")

import games  # noqa: E402
from stats import Stats  # noqa: E402


def tmp(name):
    return os.path.join(tempfile.mkdtemp(), name)


class FarmTests(unittest.TestCase):
    def test_grow_water_harvest_cook_persist(self):
        path = tmp("farm.json")
        f = games.Farm(path)
        f.plant(0, "lua", now=0)
        f.plant(1, "lua", now=0)
        f.plant(2, "ca_chua", now=0)
        with self.assertRaises(ValueError):
            f.plant(0, "rau", now=0)                      # ô đang có cây
        self.assertTrue(f.water(1, now=60))
        self.assertFalse(f.water(1, now=60))              # tưới một lần thôi
        self.assertFalse(f.ready(0, now=11 * 60))
        self.assertTrue(f.ready(1, now=9 * 60))            # đã tưới: 12 × 0.7 = 8.4 phút
        self.assertEqual(f.ready_count(now=12 * 60), 3)
        self.assertEqual(f.harvest(0, now=12 * 60), ("lua", 2))
        self.assertEqual(f.harvest(1, now=12 * 60), ("lua", 3))
        f.harvest(2, now=12 * 60)
        self.assertFalse(f.plots[0])
        self.assertTrue(f.can_cook("com_nha"))
        f.cook("com_nha")
        self.assertEqual(f.items, {"lua": 3, "ca_chua": 1})
        self.assertEqual(f.dishes, {"com_nha": 1})
        with self.assertRaises(ValueError):
            f.cook("sinh_to_dau")
        f2 = games.Farm(path)                             # đọc lại từ file
        self.assertEqual(f2.dishes, {"com_nha": 1})
        self.assertEqual(f2.harvests, 3)
        self.assertTrue(f2.take_dish("com_nha"))
        self.assertFalse(f2.take_dish("com_nha"))

    def test_growth_counts_while_app_closed(self):
        f = games.Farm(tmp("farm.json"))
        f.plant(3, "rau", now=1000)
        f2 = games.Farm(f.path)
        self.assertTrue(f2.ready(3, now=1000 + 5 * 60))


class BallTests(unittest.TestCase):
    def test_paddle_under_ball_scores_and_miss_ends(self):
        g = games.BallGame(rng=random.Random(0))
        g.vx = 0
        hits = 0
        for _ in range(2000):                              # nhân vật luôn đứng dưới bóng
            g.move_paddle(g.x)
            hits += g.step(1 / 120)
        self.assertGreaterEqual(g.score, 3)
        self.assertEqual(g.score, hits)
        self.assertFalse(g.over)
        g.move_paddle(0 if g.x > g.w / 2 else g.w)        # bỏ chạy → rơi bóng
        for _ in range(2000):
            g.step(1 / 120)
            if g.over:
                break
        self.assertTrue(g.over)

    def test_walls_keep_ball_inside(self):
        g = games.BallGame(rng=random.Random(1))
        g.vx = 900
        for _ in range(200):
            g.move_paddle(g.x)
            g.step(1 / 120)
            self.assertTrue(g.r - 0.01 <= g.x <= g.w - g.r + 0.01)


class RpsTests(unittest.TestCase):
    def test_rules_and_match(self):
        self.assertEqual(games.rps_result("bua", "keo"), 1)
        self.assertEqual(games.rps_result("keo", "bua"), -1)
        self.assertEqual(games.rps_result("bao", "bao"), 0)
        m = games.RpsMatch(rng=random.Random(3))
        rounds = 0
        while not m.done:
            m.play("bua")
            rounds += 1
        self.assertTrue(m.me == 3 or m.bot == 3)
        with self.assertRaises(ValueError):
            m.play("bao")
        self.assertGreaterEqual(rounds, 3)


class GomokuTests(unittest.TestCase):
    def test_five_in_a_row_wins(self):
        g = games.Gomoku(12)
        for c in range(4):
            g.place(5, c, 1)
        self.assertFalse(g.winner)
        g.place(5, 4, 1)
        self.assertEqual(g.winner, 1)
        self.assertEqual(len(g.win_line), 5)
        self.assertFalse(g.place(0, 0, 2))                # hết ván thì không đi tiếp

    def test_bot_blocks_open_four_and_takes_win(self):
        g = games.Gomoku(12, rng=random.Random(0), level="de")
        for c in range(3, 7):
            g.place(6, c, 1)                               # bạn có 4 quân liền
        g.place(0, 0, 2)
        self.assertIn(g.best_move(2), [(6, 2), (6, 7)])    # dù ở mức Dễ vẫn phải chặn
        g2 = games.Gomoku(12, rng=random.Random(0), level="de")
        for r in range(2, 6):
            g2.place(r, 8, 2)                              # nhân vật có 4 quân liền
        g2.place(11, 11, 1)
        r, c = g2.best_move(2)
        g2.place(r, c, 2)
        self.assertEqual(g2.winner, 2)

    def test_bot_beats_random_player(self):
        rng = random.Random(7)
        wins = 0
        for _ in range(3):
            g = games.Gomoku(12, rng=random.Random(1), level="kho")
            while not g.winner:
                cand = g.candidates()
                g.place(*rng.choice(cand), 1)
                if g.winner:
                    break
                g.place(*g.best_move(2), 2)
            wins += g.winner == 2
        self.assertEqual(wins, 3)


class RewardTests(unittest.TestCase):
    def test_games_and_homemade_food_raise_bond_with_cap(self):
        s = Stats(tmp("c.json"))
        s.values.update(affection=20, fullness=30, mood=50)
        for _ in range(10):
            s.on_game("caro", "win")
        self.assertAlmostEqual(s.get("affection"), 24, delta=0.01)   # tối đa 4 điểm / ngày từ game
        self.assertEqual(s.today()["game_caro"], 10)
        s.on_game("ball", "play", score=17)
        self.assertEqual(s.meta["ball_best"], 17)
        ok, msg = s.feed_dish("Trà sữa lá trà", 16, 16, 6, likes="mê trà sữa")
        self.assertTrue(ok)
        self.assertIn("Ngon nhất", msg)
        self.assertEqual(s.today()["homemade"], 1)
        s.values["fullness"] = 99
        ok, _ = s.feed_dish("Cơm tấm nhà trồng", 55, 11, 11)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
