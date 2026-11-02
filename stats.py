"""Chỉ số của nhân vật (kiểu thú ảo VPet): tâm trạng, năng lượng, no bụng, thân thiết — lưu trong companion.json.

Chỉ số thay đổi theo thời gian và theo cách bạn đối xử: cho ăn, xoa đầu, trò chuyện, cùng tập trung, giao việc…
Nhân vật nói năng và cử chỉ theo chỉ số (đói thì kêu đói, mệt thì hay ngáp, thân thiết thì xưng hô thân mật hơn).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
import unicodedata

from config import config_dir

STATS = ("mood", "energy", "fullness", "affection")
LABEL = {"mood": "Tâm trạng", "energy": "Năng lượng", "fullness": "No bụng", "affection": "Thân thiết"}
DEFAULTS = {"mood": 70.0, "energy": 80.0, "fullness": 70.0, "affection": 15.0}

# món ăn: (tên, no bụng, tâm trạng, năng lượng)
FOODS = {
    "tra_sua": ("Trà sữa", 15, 8, 4),
    "banh_mi": ("Bánh mì", 30, 3, 5),
    "com": ("Cơm tấm", 45, 4, 8),
    "pho": ("Phở", 40, 5, 7),
    "trai_cay": ("Trái cây", 15, 4, 3),
    "kem": ("Kem", 10, 10, 0),
    "ca_phe": ("Cà phê", 3, 2, 22),
    "banh_ngot": ("Bánh ngọt", 18, 9, 2),
}
RELATIONS = [(0, "Mới quen"), (20, "Người quen"), (40, "Bạn bè"), (65, "Bạn thân"), (85, "Tri kỷ")]
DAILY_CAPS = {"pat": 5.0, "feed": 4.0, "chat": 3.0, "focus": 4.0, "play": 3.0, "game": 4.0,
              "farm": 3.0}   # thân thiết tối đa / ngày


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def companion_path() -> str:
    return os.path.join(config_dir(), "companion.json")


def _clamp(v: float) -> float:
    return max(0.0, min(100.0, float(v)))


class Stats:
    """Chỉ số + bộ đếm theo ngày. Dùng từ luồng giao diện."""

    def __init__(self, path: str | None = None):
        self.path = path or companion_path()
        self.values = dict(DEFAULTS)
        self.daily: dict[str, dict] = {}
        self.meta: dict = {}              # trạng thái dùng chung của phần Đồng hành (lần nhắc gần nhất…)
        self.days: list[str] = []         # các ngày đã ở cùng nhau
        self.last = time.time()
        self._saved_at = 0.0
        self.load()

    # ------------------------------------------------------------ lưu / đọc
    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        vals = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
        for k in STATS:
            try:
                self.values[k] = _clamp(vals.get(k, DEFAULTS[k]))
            except (TypeError, ValueError):
                self.values[k] = DEFAULTS[k]
        self.daily = raw.get("daily") if isinstance(raw.get("daily"), dict) else {}
        self.meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
        self.days = [d for d in raw.get("days", []) if isinstance(d, str)][-400:]
        try:
            self.last = float(raw.get("last", time.time()))
        except (TypeError, ValueError):
            self.last = time.time()
        self._offline(time.time())

    def save(self, force: bool = True) -> None:
        now = time.time()
        if not force and now - self._saved_at < 60:
            return
        self._saved_at = now
        keep = sorted(self.daily)[-31:]
        self.daily = {k: self.daily[k] for k in keep}
        data = {"stats": {k: round(v, 2) for k, v in self.values.items()}, "last": self.last,
                "daily": self.daily, "meta": self.meta, "days": self.days[-400:]}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # ------------------------------------------------------------ thời gian trôi
    def _offline(self, now: float) -> None:
        """App tắt một thời gian: nhân vật tự nghỉ ngơi, đói chậm hơn; lâu không gặp thì hơi nhớ bạn."""
        hours = max(0.0, (now - self.last) / 3600)
        if hours < 0.05:
            return
        v = self.values
        v["energy"] = _clamp(v["energy"] + 10 * min(hours, 10))
        v["fullness"] = _clamp(v["fullness"] - 2 * min(hours, 24))
        v["mood"] = _clamp(v["mood"] + (60 - v["mood"]) * min(1.0, hours / 12))
        if hours > 48:
            v["affection"] = _clamp(v["affection"] - min(5.0, (hours - 48) / 24))
        self.last = now

    def tick(self, now: float | None = None, working: bool = False, resting: bool = False) -> None:
        now = now or time.time()
        hours = (now - self.last) / 3600
        if hours <= 0:
            return
        if hours > 0.5:            # máy ngủ / treo lâu → tính như lúc tắt app
            self._offline(now)
            return
        v = self.values
        v["fullness"] = _clamp(v["fullness"] - 5 * hours)
        v["energy"] = _clamp(v["energy"] + (-8 if working else (18 if resting else -2)) * hours)
        target = 55 + 0.3 * (v["affection"] - 50)
        if v["fullness"] < 25:
            target -= 20
        if v["energy"] < 20:
            target -= 12
        v["mood"] = _clamp(v["mood"] + (target - v["mood"]) * min(1.0, 0.25 * hours))
        self.last = now
        today = dt.date.today().isoformat()
        if not self.days or self.days[-1] != today:
            self.days.append(today)
        self.save(force=False)

    # ------------------------------------------------------------ tương tác
    def _day(self) -> dict:
        return self.daily.setdefault(dt.date.today().isoformat(), {})

    def _count(self, key: str, n: float = 1) -> None:
        d = self._day()
        d[key] = d.get(key, 0) + n

    def _bond(self, kind: str, amount: float) -> None:
        d = self._day()
        got = d.get(f"bond_{kind}", 0.0)
        add = max(0.0, min(amount, DAILY_CAPS.get(kind, 2.0) - got))
        if add:
            d[f"bond_{kind}"] = got + add
            self.values["affection"] = _clamp(self.values["affection"] + add)

    def change(self, **delta) -> None:
        for k, d in delta.items():
            if k in self.values:
                self.values[k] = _clamp(self.values[k] + d)

    def favorite(self, food_id: str, likes: str) -> bool:
        name = FOODS.get(food_id, ("",))[0]
        return bool(name) and _plain(name) in _plain(likes)

    def feed(self, food_id: str, likes: str = "") -> tuple[bool, str]:
        """(ăn được không, câu nhân vật nói)."""
        if food_id not in FOODS:
            return False, "Món này lạ quá…"
        name, full, mood, energy = FOODS[food_id]
        if self.values["fullness"] >= 95:
            self.change(mood=-1)
            return False, "No căng bụng rồi, để lát nữa nha!"
        fav = self.favorite(food_id, likes)
        self.change(fullness=full, mood=mood * (1.6 if fav else 1), energy=energy)
        self._bond("feed", 1.5 if fav else 1.0)
        self._count("feeds")
        self.save()
        if fav:
            return True, f"Woa, {name.lower()}! Món mình thích nhất luôn!"
        if self.values["fullness"] >= 90:
            return True, "Ngon quá… no rồi nè, cảm ơn nha!"
        return True, f"Cảm ơn nha, {name.lower()} ngon lắm!"

    def feed_dish(self, name: str, full: float, mood: float, energy: float, likes: str = "") -> tuple[bool, str]:
        """Cho ăn món nhà trồng (nấu từ nông trại): no và vui hơn đồ mua sẵn, thêm thân thiết."""
        if self.values["fullness"] >= 95:
            self.change(mood=-1)
            return False, "No căng bụng rồi, để dành món này lát ăn nha!"
        fav = bool(name) and any(w in _plain(likes) for w in _plain(name).split() if len(w) > 2)
        self.change(fullness=full, mood=mood * (1.4 if fav else 1), energy=energy)
        self._bond("feed", 1.0)
        self._bond("farm", 1.0)
        self._count("feeds")
        self._count("homemade")
        self.save()
        return True, (f"{name} do bạn tự trồng á? Ngon nhất trần đời luôn!" if fav else
                      f"{name} nhà trồng ngon ghê, cảm ơn bạn nha!")

    def on_game(self, game: str, outcome: str, score: int = 0) -> None:
        """outcome: "win" (bạn thắng) | "lose" | "draw" | "play" (game không thắng thua, vd tâng bóng)."""
        self.change(mood=7 if outcome in ("win", "draw", "play") else 5, energy=-3)
        self._bond("game", 1.0 if outcome in ("win", "play") and score >= 0 else 0.7)
        self._count("games")
        self._count(f"game_{game}")
        if game == "ball":
            d = self._day()
            d["ball_best"] = max(d.get("ball_best", 0), score)
            self.meta["ball_best"] = max(self.meta.get("ball_best", 0), score)
        self.save()

    def pat(self) -> None:
        self.change(mood=3)
        self._bond("pat", 0.5)
        self._count("pats")
        self.save(force=False)

    def annoy(self) -> None:
        self.change(mood=-3)

    def play(self) -> None:
        self.change(mood=6, energy=-4)
        self._bond("play", 0.5)
        self._count("plays")
        self.save(force=False)

    def on_chat(self) -> None:
        self.change(mood=1)
        self._bond("chat", 0.3)
        self._count("chats")
        self.save(force=False)

    def on_task(self, ok: bool) -> None:
        self.change(mood=5 if ok else -3, energy=-3)
        self._count("tasks_done" if ok else "tasks_failed")
        self.save(force=False)

    def on_focus_done(self, minutes: int) -> None:
        self._bond("focus", 0.7)
        self._count("pomodoros")
        self._count("focus_min", minutes)
        self.change(mood=3, energy=-2)
        self.save()

    # ------------------------------------------------------------ đọc
    def get(self, k: str) -> float:
        return self.values.get(k, 0.0)

    def today(self) -> dict:
        return dict(self.daily.get(dt.date.today().isoformat(), {}))

    def relation(self) -> str:
        a = self.values["affection"]
        return [name for lo, name in RELATIONS if a >= lo][-1]

    def needs(self) -> list[str]:
        out = []
        if self.values["fullness"] < 25:
            out.append("hungry")
        if self.values["energy"] < 20:
            out.append("tired")
        if self.values["mood"] < 30:
            out.append("sad")
        return out

    def mood_word(self) -> str:
        n = self.needs()
        if "hungry" in n:
            return "đói bụng"
        if "tired" in n:
            return "buồn ngủ"
        m = self.values["mood"]
        return "rất vui" if m >= 80 else ("vui vẻ" if m >= 60 else ("bình thường" if m >= 40 else "hơi buồn"))

    def idle_state(self) -> str:
        """Tư thế rảnh rỗi hợp với chỉ số (dùng cho nhân vật nổi)."""
        if self.values["energy"] < 20:
            return "sleep"
        if self.values["mood"] < 30 or self.values["fullness"] < 15:
            return "sad"
        return "idle"

    def prompt_text(self) -> str:
        v = self.values
        needs = {"hungry": "hungry", "tired": "sleepy", "sad": "a bit down"}
        extra = ", ".join(needs[n] for n in self.needs())
        return (f"Your current state (like a virtual pet): mood {v['mood']:.0f}/100 ({self.mood_word()}), "
                f"energy {v['energy']:.0f}/100, fullness {v['fullness']:.0f}/100"
                f"{' — you feel ' + extra if extra else ''}. Relationship with the user: {self.relation()} "
                f"(closeness {v['affection']:.0f}/100; the closer, the more casual and affectionate you are). "
                f"You have spent {len(self.days)} day(s) together. Let this colour your tone subtly; mention hunger "
                "or tiredness only occasionally and playfully, never guilt-trip the user.")
