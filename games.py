"""Mini game với nhân vật — phần luật chơi (không phụ thuộc giao diện, kiểm tra được).

- Nông trại: 6 ô đất, gieo hạt, tưới nước, chờ lớn (tính theo giờ thật, kể cả lúc tắt app), thu hoạch vào kho,
  vào bếp nấu món "nhà trồng" để cho nhân vật ăn (no và vui hơn hẳn đồ mua sẵn).
- Tâng bóng: nhân vật đội đầu tâng bóng theo chuột, mỗi lần chạm là một điểm.
- Oẳn tù tì: chạm 3 thắng trước.
- Cờ ca-rô: bàn 12×12, ai có 5 quân liền trước thì thắng; nhân vật tự tính nước đi.
Chơi xong (thắng hay thua) đều tăng thân thiết — có giới hạn mỗi ngày như các tương tác khác.
"""
from __future__ import annotations

import json
import os
import random
import time

from config import config_dir

# --------------------------------------------------------------------------- nông trại
CROPS = {  # id: (tên, số phút để lớn, màu quả)
    "rau": ("Rau cải", 5, "#56b35b"),
    "ca_chua": ("Cà chua", 8, "#e5533d"),
    "lua": ("Lúa", 12, "#e2b93b"),
    "tra": ("Lá trà", 15, "#2f8f5b"),
    "dau": ("Dâu tây", 20, "#e8456b"),
    "ca_phe": ("Cà phê", 25, "#8a5a33"),
}
RECIPES = {  # id: (tên món, nguyên liệu, (no bụng, tâm trạng, năng lượng))
    "salad": ("Salad cà chua", {"rau": 1, "ca_chua": 1}, (22, 9, 5)),
    "pho_nha": ("Phở rau thơm", {"lua": 1, "rau": 2}, (48, 11, 9)),
    "com_nha": ("Cơm tấm nhà trồng", {"lua": 2, "ca_chua": 1}, (55, 11, 11)),
    "tra_sua_nha": ("Trà sữa lá trà", {"tra": 2}, (16, 16, 6)),
    "sinh_to_dau": ("Sinh tố dâu", {"dau": 2}, (18, 16, 5)),
    "ca_phe_sua": ("Cà phê sữa đá", {"ca_phe": 2}, (6, 7, 30)),
}
PLOTS = 6
WATER_FACTOR = 0.7     # tưới nước: lớn nhanh hơn 30%


def farm_path() -> str:
    return os.path.join(config_dir(), "farm.json")


class Farm:
    def __init__(self, path: str | None = None):
        self.path = path or farm_path()
        self.plots: list[dict] = [{} for _ in range(PLOTS)]
        self.items: dict[str, int] = {}      # nguyên liệu trong kho
        self.dishes: dict[str, int] = {}     # món đã nấu
        self.harvests = 0
        self.notified_ready = 0
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            plots = raw.get("plots") or []
            for i in range(min(PLOTS, len(plots))):
                if isinstance(plots[i], dict) and plots[i].get("crop") in CROPS:
                    self.plots[i] = plots[i]
            self.items = {k: int(v) for k, v in (raw.get("items") or {}).items() if k in CROPS and int(v) > 0}
            self.dishes = {k: int(v) for k, v in (raw.get("dishes") or {}).items() if k in RECIPES and int(v) > 0}
            self.harvests = int(raw.get("harvests", 0))
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"plots": self.plots, "items": self.items, "dishes": self.dishes, "harvests": self.harvests},
                      f, ensure_ascii=False)
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ ô đất
    def grow_seconds(self, i: int) -> float:
        p = self.plots[i]
        if not p:
            return 0.0
        return CROPS[p["crop"]][1] * 60 * (WATER_FACTOR if p.get("watered") else 1.0)

    def progress(self, i: int, now: float | None = None) -> float:
        p = self.plots[i]
        if not p:
            return 0.0
        now = now if now is not None else time.time()
        return max(0.0, min(1.0, (now - p["planted"]) / max(1.0, self.grow_seconds(i))))

    def remaining(self, i: int, now: float | None = None) -> float:
        p = self.plots[i]
        if not p:
            return 0.0
        now = now if now is not None else time.time()
        return max(0.0, p["planted"] + self.grow_seconds(i) - now)

    def ready(self, i: int, now: float | None = None) -> bool:
        return bool(self.plots[i]) and self.progress(i, now) >= 1.0

    def ready_count(self, now: float | None = None) -> int:
        return sum(1 for i in range(PLOTS) if self.ready(i, now))

    def plant(self, i: int, crop: str, now: float | None = None) -> None:
        if crop not in CROPS:
            raise ValueError("không có loại hạt này")
        if self.plots[i]:
            raise ValueError("ô này đang có cây")
        self.plots[i] = {"crop": crop, "planted": now if now is not None else time.time(), "watered": False}
        self.save()

    def water(self, i: int, now: float | None = None) -> bool:
        p = self.plots[i]
        if not p or p.get("watered") or self.ready(i, now):
            return False
        p["watered"] = True
        self.save()
        return True

    def harvest(self, i: int, now: float | None = None) -> tuple[str, int]:
        if not self.ready(i, now):
            raise ValueError("cây chưa lớn")
        p = self.plots[i]
        qty = 3 if p.get("watered") else 2
        self.items[p["crop"]] = self.items.get(p["crop"], 0) + qty
        self.plots[i] = {}
        self.harvests += 1
        self.save()
        return p["crop"], qty

    def clear(self, i: int) -> None:
        self.plots[i] = {}
        self.save()

    # ------------------------------------------------------------ bếp
    def can_cook(self, dish: str) -> bool:
        need = RECIPES[dish][1]
        return all(self.items.get(k, 0) >= n for k, n in need.items())

    def cook(self, dish: str) -> None:
        if not self.can_cook(dish):
            raise ValueError("thiếu nguyên liệu")
        for k, n in RECIPES[dish][1].items():
            self.items[k] -= n
            if self.items[k] <= 0:
                del self.items[k]
        self.dishes[dish] = self.dishes.get(dish, 0) + 1
        self.save()

    def take_dish(self, dish: str) -> bool:
        if self.dishes.get(dish, 0) <= 0:
            return False
        self.dishes[dish] -= 1
        if not self.dishes[dish]:
            del self.dishes[dish]
        self.save()
        return True


# --------------------------------------------------------------------------- tâng bóng
class BallGame:
    """Bóng rơi theo trọng lực; nhân vật (thanh đỡ) chạy theo chuột; bóng chạm đầu nhân vật thì nảy lên."""

    def __init__(self, w: int = 420, h: int = 560, paddle_w: int = 96, rng: random.Random | None = None):
        self.w, self.h, self.pw = w, h, paddle_w
        self.rng = rng or random.Random()
        self.reset()

    def reset(self) -> None:
        self.r = 15
        self.x, self.y = self.w / 2, self.h * 0.25
        self.vx, self.vy = self.rng.uniform(-90, 90), 0.0
        self.px = self.w / 2
        self.py = self.h - 110          # mép trên đầu nhân vật
        self.score = 0
        self.over = False

    def move_paddle(self, x: float) -> None:
        self.px = max(self.pw / 2, min(self.w - self.pw / 2, x))

    def step(self, dt: float) -> bool:
        """Chạy dt giây. Trả về True nếu vừa có một lần tâng."""
        if self.over:
            return False
        bounced = False
        g = 900 + 12 * min(self.score, 40)          # càng lâu bóng càng nhanh
        self.vy += g * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < self.r:
            self.x, self.vx = self.r, abs(self.vx)
        elif self.x > self.w - self.r:
            self.x, self.vx = self.w - self.r, -abs(self.vx)
        if self.y < self.r:
            self.y, self.vy = self.r, abs(self.vy) * 0.5
        if self.vy > 0 and self.py - self.r <= self.y <= self.py + 18 and abs(self.x - self.px) <= self.pw / 2 + self.r:
            self.y = self.py - self.r
            speed = min(980.0, 640.0 + 9 * self.score)
            self.vy = -speed
            self.vx = max(-420.0, min(420.0, self.vx * 0.4 + (self.x - self.px) * 7))
            self.score += 1
            bounced = True
        if self.y - self.r > self.h:
            self.over = True
        return bounced


# --------------------------------------------------------------------------- oẳn tù tì
RPS = {"bua": "Búa", "bao": "Bao", "keo": "Kéo"}
RPS_ICON = {"bua": "✊", "bao": "✋", "keo": "✌"}
_BEATS = {"bua": "keo", "keo": "bao", "bao": "bua"}


def rps_result(me: str, other: str) -> int:
    """1 nếu me thắng, -1 nếu thua, 0 hoà."""
    if me == other:
        return 0
    return 1 if _BEATS[me] == other else -1


class RpsMatch:
    def __init__(self, target: int = 3, rng: random.Random | None = None):
        self.target = target
        self.rng = rng or random.Random()
        self.me = self.bot = 0
        self.history: list[str] = []

    def bot_pick(self) -> str:
        # thỉnh thoảng "đoán ý" bạn: ra cái thắng được nước bạn hay ra nhất
        if len(self.history) >= 3 and self.rng.random() < 0.35:
            fav = max(RPS, key=self.history.count)
            return next(k for k, v in _BEATS.items() if v == fav)
        return self.rng.choice(list(RPS))

    def play(self, mine: str) -> tuple[str, int]:
        if self.done:
            raise ValueError("ván đã kết thúc")
        bot = self.bot_pick()
        self.history.append(mine)
        r = rps_result(mine, bot)
        if r > 0:
            self.me += 1
        elif r < 0:
            self.bot += 1
        return bot, r

    @property
    def done(self) -> bool:
        return self.me >= self.target or self.bot >= self.target

    @property
    def won(self) -> bool:
        return self.me >= self.target


# --------------------------------------------------------------------------- cờ ca-rô
DIRS = ((0, 1), (1, 0), (1, 1), (1, -1))


class Gomoku:
    def __init__(self, n: int = 12, rng: random.Random | None = None, level: str = "vua"):
        self.n = n
        self.b = [[0] * n for _ in range(n)]     # 0 trống, 1 bạn (X), 2 nhân vật (O)
        self.rng = rng or random.Random()
        self.level = level                        # "de" | "vua" | "kho"
        self.winner = 0
        self.moves: list[tuple[int, int, int]] = []
        self.win_line: list[tuple[int, int]] = []

    def inside(self, r: int, c: int) -> bool:
        return 0 <= r < self.n and 0 <= c < self.n

    def place(self, r: int, c: int, who: int) -> bool:
        if self.winner or not self.inside(r, c) or self.b[r][c]:
            return False
        self.b[r][c] = who
        self.moves.append((r, c, who))
        line = self._five(r, c, who)
        if line:
            self.winner, self.win_line = who, line
        elif len(self.moves) == self.n * self.n:
            self.winner = -1   # hoà
        return True

    def _five(self, r: int, c: int, who: int) -> list[tuple[int, int]]:
        for dr, dc in DIRS:
            cells = [(r, c)]
            for s in (1, -1):
                rr, cc = r + dr * s, c + dc * s
                while self.inside(rr, cc) and self.b[rr][cc] == who:
                    cells.append((rr, cc))
                    rr, cc = rr + dr * s, cc + dc * s
            if len(cells) >= 5:
                return sorted(cells)
        return []

    def _line(self, r: int, c: int, who: int, dr: int, dc: int) -> tuple[int, int]:
        """Đặt thử quân `who` tại (r, c): số quân liền theo hướng và số đầu còn trống."""
        count, open_ends = 1, 0
        for s in (1, -1):
            rr, cc = r + dr * s, c + dc * s
            while self.inside(rr, cc) and self.b[rr][cc] == who:
                count += 1
                rr, cc = rr + dr * s, cc + dc * s
            if self.inside(rr, cc) and self.b[rr][cc] == 0:
                open_ends += 1
        return count, open_ends

    @staticmethod
    def _value(count: int, open_ends: int) -> int:
        if count >= 5:
            return 1_000_000
        if open_ends == 0:
            return 0
        table = {4: (20_000, 120_000), 3: (1_500, 12_000), 2: (120, 900), 1: (8, 40)}
        return table.get(count, (0, 0))[open_ends - 1]

    def score(self, r: int, c: int, who: int) -> int:
        return sum(self._value(*self._line(r, c, who, dr, dc)) for dr, dc in DIRS)

    def candidates(self) -> list[tuple[int, int]]:
        if not self.moves:
            return [(self.n // 2, self.n // 2)]
        out = set()
        for r, c, _w in self.moves:
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    rr, cc = r + dr, c + dc
                    if self.inside(rr, cc) and not self.b[rr][cc]:
                        out.add((rr, cc))
        return sorted(out)

    def best_move(self, who: int = 2) -> tuple[int, int]:
        other = 1 if who == 2 else 2
        scored = []
        for r, c in self.candidates():
            attack, defend = self.score(r, c, who), self.score(r, c, other)
            center = -abs(r - self.n / 2) - abs(c - self.n / 2)
            scored.append((attack * 1.15 + defend + center * 0.5, r, c))
        scored.sort(reverse=True)
        top = scored[0]
        if top[0] >= 1_000_000 or self.level == "kho":
            return top[1], top[2]
        # thắng ngay / chặn nước thắng của bạn thì luôn đi; còn lại tuỳ mức độ mà thỉnh thoảng đi "hớ"
        slip = {"de": 0.45, "vua": 0.12}.get(self.level, 0.12)
        if top[0] < 100_000 and self.rng.random() < slip and len(scored) > 1:
            pick = self.rng.choice(scored[1:min(len(scored), 5)])
            return pick[1], pick[2]
        return top[1], top[2]


def ball_rating(score: int) -> str:
    if score >= 40:
        return "Huyền thoại!"
    if score >= 25:
        return "Siêu đỉnh!"
    if score >= 12:
        return "Giỏi lắm!"
    if score >= 5:
        return "Khá đó!"
    return "Thử lại nha!"
