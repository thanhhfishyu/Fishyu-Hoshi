"""Bộ não của nhân vật nổi trên màn hình (chế độ Chill) — chỉ có logic, không vẽ gì.

Thế giới của nhân vật:
- "mặt đất" là mép trên thanh taskbar của từng màn hình;
- "bậc đứng" là mép trên (thanh tiêu đề) của các cửa sổ, trừ phần bị cửa sổ khác che;
- "tường" là hai cạnh bên của cửa sổ — nhân vật bám vào đó để leo lên.

Mỗi khung hình (≈30 lần/giây) app gọi `update()` với vị trí chuột, bạn có đang gõ phím không, và danh sách
cửa sổ. Nhân vật: đi theo chuột trên bậc đang đứng; chuột ở cao thì tìm cạnh cửa sổ để leo (nhảy lên bám nếu
cạnh hơi cao); chuột ở thấp thì bước khỏi mép và rơi xuống; bạn gõ phím thì đứng lại nhìn xuống bàn phím;
rảnh lâu thì ngồi, rồi ngủ. Bị kéo bằng chuột thì đung đưa theo, thả ra thì rơi.

Toạ độ nhân vật (x, y) là điểm chân: giữa, sát đáy hình.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

Rect = tuple[int, int, int, int]  # left, top, width, height

GRAVITY = 2600.0
MAX_FALL = 2200.0
WALK = 170.0
RUN = 330.0
CLIMB = 150.0
CLIMB_TRIGGER = 90      # chuột cao hơn chân nhân vật bao nhiêu px thì đi tìm chỗ leo
DROP_TRIGGER = 70       # chuột thấp hơn bao nhiêu px thì sẵn sàng bước khỏi mép
SAME_LEVEL = 3          # hai bậc cách nhau ≤ 3px coi như liền nhau
CHASE_SECONDS = 6.0     # chỉ đuổi theo chuột nếu chuột vừa di chuyển trong khoảng này
TYPE_SECONDS = 1.2      # gõ phím trong khoảng này thì nhìn bàn phím
SPLASH_SPEED = 600.0    # chạm đất nhanh hơn mức này (rơi cao khoảng 70px trở lên) thì bắn nước tung toé
SPLASH_SECONDS = 0.75   # thời gian diễn cảnh tiếp đất trước khi đi tiếp


@dataclass
class Segment:
    x1: float
    x2: float
    y: float
    ground: bool = False

    def contains(self, x: float, pad: float = 0) -> bool:
        return self.x1 - pad <= x <= self.x2 + pad


@dataclass
class Wall:
    x: float
    top: float
    bottom: float
    side: str          # "left" = cạnh trái cửa sổ (nhân vật bám từ bên trái), "right" = cạnh phải


def _subtract(intervals: list[tuple[float, float]], cut: tuple[float, float]) -> list[tuple[float, float]]:
    out = []
    c1, c2 = cut
    for a, b in intervals:
        if c2 <= a or c1 >= b:
            out.append((a, b))
            continue
        if a < c1:
            out.append((a, c1))
        if c2 < b:
            out.append((c2, b))
    return out


def build_world(windows: list[Rect], areas: list[Rect], min_len: float = 40) -> tuple[list[Segment], list[Wall]]:
    """Bậc đứng và tường từ danh sách cửa sổ (theo thứ tự chồng lớp: cửa sổ trên cùng trước) và vùng làm
    việc của các màn hình. Phần mép bị cửa sổ khác che bị bỏ đi."""
    segs: list[Segment] = [Segment(a[0], a[0] + a[2], a[1] + a[3], ground=True) for a in areas]
    walls: list[Wall] = []

    def on_screen(x: float, y: float) -> bool:
        return any(a[0] <= x <= a[0] + a[2] and a[1] <= y <= a[1] + a[3] for a in areas)

    for i, (wx, wy, ww, wh) in enumerate(windows):
        if ww < 60 or wh < 40:
            continue
        above = windows[:i]
        # mép trên
        if any(a[1] + 6 < wy < a[1] + a[3] - 20 for a in areas):  # bỏ cửa sổ phóng to (mép trên sát đỉnh)
            parts = [(float(wx), float(wx + ww))]
            for ox, oy, ow, oh in above:
                if oy <= wy <= oy + oh:
                    parts = _subtract(parts, (ox, ox + ow))
            for a, b in parts:
                if b - a >= min_len and on_screen((a + b) / 2, wy):
                    segs.append(Segment(a, b, float(wy)))
        # hai cạnh bên
        for x, side in ((wx, "left"), (wx + ww, "right")):
            spans = [(float(wy), float(wy + wh))]
            for ox, oy, ow, oh in above:
                if ox - 2 <= x <= ox + ow + 2:
                    spans = _subtract(spans, (oy, oy + oh))
            for t, b in spans:
                # chỉ đoạn chạm tới mép trên mới leo lên được bậc
                if abs(t - wy) < 1 and b - t >= 30 and on_screen(x, (t + b) / 2):
                    walls.append(Wall(float(x), t, b, side))
    return segs, walls


class PetBrain:
    def __init__(self, width: float, height: float, start: tuple[float, float]):
        self.w, self.h = float(width), float(height)
        self.x, self.y = float(start[0]), float(start[1])
        self.vx = self.vy = 0.0
        self.phys = "stand"          # stand | climb | fall | jump | drag
        self.anim = "wave"
        self.facing = "left"
        self.segments: list[Segment] = []
        self.walls: list[Wall] = []
        self.surface: Segment | None = None
        self.wall: Wall | None = None
        self.target_wall: Wall | None = None
        self.idle_time = 0.0
        self.since_move = 99.0       # giây từ lần cuối chuột di chuyển
        self.since_key = 99.0        # giây từ lần cuối gõ phím
        self.last_cursor: tuple[float, float] | None = None
        self.drag_offset = (0.0, 0.0)
        self.drag_hist: list[tuple[float, float, float]] = []
        self.greet = 1.6             # vẫy chào lúc mới hiện
        self.landing = 0.0           # còn bao lâu nữa thì xong cảnh tiếp đất (vũng nước bắn tung)
        self.pursuing = False        # đang đi tới chỗ chuột dừng lại (kể cả khi chuột đã đứng yên)
        self.options = {"follow": True, "climb": True, "watch_keys": True}

    # ------------------------------------------------------------ thế giới
    def set_world(self, segments: list[Segment], walls: list[Wall]) -> None:
        self.segments, self.walls = segments, walls
        if self.surface is None and self.phys == "stand":
            self.surface = self._segment_at(self.x, self.y)
            if self.surface is None:
                self.phys = "fall"

    def _segment_at(self, x: float, y: float, tol: float = SAME_LEVEL) -> Segment | None:
        best = None
        for s in self.segments:
            if abs(s.y - y) <= tol and s.contains(x, 1):
                if best is None or (s.x2 - s.x1) > (best.x2 - best.x1):
                    best = s
        return best

    def _ground_below(self, x: float) -> Segment | None:
        grounds = [s for s in self.segments if s.ground]
        inside = [s for s in grounds if s.contains(x)]
        if inside:
            return inside[0]
        return min(grounds, key=lambda s: min(abs(s.x1 - x), abs(s.x2 - x)), default=None)

    def rect(self) -> Rect:
        return (int(self.x - self.w / 2), int(self.y - self.h), int(self.w), int(self.h))

    # ------------------------------------------------------------ kéo thả
    def grab(self, cursor: tuple[float, float]) -> None:
        self.phys, self.anim = "drag", "drag"
        self.landing = 0.0
        self.drag_offset = (self.x - cursor[0], self.y - cursor[1])
        self.drag_hist = []
        self.surface = self.wall = self.target_wall = None

    def release(self) -> None:
        if self.phys != "drag":
            return
        self.vx = self.vy = 0.0
        if len(self.drag_hist) >= 2:  # ném nhẹ theo hướng kéo
            (t0, x0, y0), (t1, x1, y1) = self.drag_hist[0], self.drag_hist[-1]
            dt = max(1e-3, t1 - t0)
            self.vx = max(-900.0, min(900.0, (x1 - x0) / dt))
            self.vy = max(-900.0, min(900.0, (y1 - y0) / dt))
        self.phys = "fall"

    # ------------------------------------------------------------ mỗi khung hình
    def update(self, dt: float, cursor: tuple[float, float], key_pressed: bool = False, now: float = 0.0) -> None:
        dt = max(0.0, min(dt, 0.1))
        cx, cy = cursor
        if self.last_cursor is None or math.hypot(cx - self.last_cursor[0], cy - self.last_cursor[1]) > 3:
            self.since_move = 0.0
        else:
            self.since_move += dt
        self.last_cursor = (cx, cy)
        self.since_key = 0.0 if key_pressed else self.since_key + dt
        self.greet = max(0.0, self.greet - dt)
        self.landing = max(0.0, self.landing - dt)

        if self.phys == "drag":
            self.x, self.y = cx + self.drag_offset[0], cy + self.drag_offset[1]
            self.drag_hist = (self.drag_hist + [(now, self.x, self.y)])[-5:]
            self.anim = "drag"
            return
        if self.phys in ("fall", "jump"):
            self._fall(dt)
            return
        if self.phys == "climb":
            self._climb(dt, cx, cy)
            return
        self._stand(dt, cx, cy)

    def _fall(self, dt: float) -> None:
        prev = self.y
        self.vy = min(MAX_FALL, self.vy + GRAVITY * dt)
        self.y += self.vy * dt
        self.x += self.vx * dt
        self.vx *= 0.98
        if self.phys == "jump":
            self.anim = "fall" if self.vy > 0 else "walk"
            tw = self.target_wall
            if tw and self.vy >= -50 and tw.top < self.y <= tw.bottom + 4:  # với tới cạnh → bám vào
                self.phys, self.wall, self.vy = "climb", tw, 0.0
                return
            if self.vy > 0:
                self.phys = "fall"
            return
        self.anim = "fall"
        if self.vy > 0:
            hits = [s for s in self.segments if s.contains(self.x) and prev - 1 <= s.y <= self.y]
            if hits:
                s = min(hits, key=lambda s: s.y)
                self._land(s, splash=self.vy >= SPLASH_SPEED)
                return
        g = self._ground_below(self.x)
        if g and self.y >= g.y:
            self.x = min(max(self.x, g.x1 + self.w / 2), g.x2 - self.w / 2)
            self._land(g, splash=self.vy >= SPLASH_SPEED)

    def _land(self, s: Segment, splash: bool = False) -> None:
        """Đứng lên bậc s. splash: rơi mạnh xuống → diễn cảnh tiếp đất (vũng nước bắn tung) một lúc."""
        self.y, self.vy, self.vx = s.y, 0.0, 0.0
        self.phys, self.surface, self.wall = "stand", s, None
        self.landing = SPLASH_SECONDS if splash else 0.0
        self.anim = "land" if splash else "idle"
        self.idle_time = 0.0

    def _climb(self, dt: float, cx: float, cy: float) -> None:
        w = self.wall
        alive = w and any(abs(o.x - w.x) < 2 and abs(o.top - w.top) < 2 and o.side == w.side for o in self.walls)
        if not alive or (cy > self.y + DROP_TRIGGER * 2 and self.since_move < CHASE_SECONDS):
            self.phys, self.wall = "fall", None        # cửa sổ biến mất / bạn kéo chuột xuống → buông tay
            return
        self.facing = "right" if w.side == "left" else "left"   # mặt hướng vào tường
        self.x = w.x - self.w * 0.28 if w.side == "left" else w.x + self.w * 0.28
        self.y -= CLIMB * dt
        self.anim = "climb"
        if self.y <= w.top:
            nx = w.x + self.w * 0.32 if w.side == "left" else w.x - self.w * 0.32
            s = self._segment_at(nx, w.top)
            if s:
                self.x = min(max(nx, s.x1 + 4), s.x2 - 4)
                self._land(s)
                self.target_wall = None
            else:
                self.phys, self.wall = "fall", None    # mép trên bị cửa sổ khác che

    def _stand(self, dt: float, cx: float, cy: float) -> None:
        s = self._segment_at(self.x, self.y)
        if s is None:
            self.phys, self.surface = "fall", None
            return
        self.surface = s
        if self.landing > 0:          # đang tiếp đất: đứng yên cho xong cảnh nước bắn
            self.anim = "land"
            return
        if self.greet > 0:
            self.anim = "wave"
            return
        if self.options["watch_keys"] and self.since_key < TYPE_SECONDS:
            self.anim, self.idle_time = "type", 0.0
            return

        if self.since_move < CHASE_SECONDS:
            self.pursuing = True
        elif self.since_move > 30:
            self.pursuing = False      # bỏ cuộc nếu mãi không tới được
        chasing = self.options["follow"] and self.pursuing
        tx = self.x
        drop_ok = False
        if chasing:
            tx = cx
            if self.options["climb"] and cy < self.y - CLIMB_TRIGGER:
                wall = self._pick_wall(cx, cy)
                if wall:
                    self.target_wall = wall
                    tx = wall.x - self.w * 0.28 if wall.side == "left" else wall.x + self.w * 0.28
                    if abs(self.x - tx) < 6:
                        if wall.bottom >= self.y - 4:
                            self.phys, self.wall = "climb", wall
                        else:   # cạnh tường hơi cao → nhảy lên bám
                            self.phys = "jump"
                            self.vy = -math.sqrt(2 * GRAVITY * (self.y - wall.bottom + 30))
                            self.vx = 0.0
                        return
            elif cy > self.y + DROP_TRIGGER and not s.ground:
                drop_ok = True

        dx = tx - self.x
        if chasing and abs(dx) <= 6 and not (cy < self.y - CLIMB_TRIGGER and self.target_wall):
            self.pursuing = self.since_move < CHASE_SECONDS   # tới nơi: thôi đuổi cho tới khi chuột lại di chuyển
        if abs(dx) > 6:
            speed = RUN if abs(dx) > 500 else WALK
            step = math.copysign(min(speed * dt, abs(dx)), dx)
            nx = self.x + step
            self.facing = "right" if dx > 0 else "left"
            nxt = self._segment_at(nx, self.y)
            if nxt is None:
                if drop_ok:
                    self.x, self.phys, self.surface = nx, "fall", None
                    self.vx = step / max(dt, 1e-3) * 0.5
                    return
                nx = min(max(nx, s.x1 + 2), s.x2 - 2)     # dừng ở mép, không tự rơi
            if abs(nx - self.x) < 0.5:
                self._rest(dt)
                return
            self.x = nx
            self.anim, self.idle_time = "walk", 0.0
            return
        self._rest(dt)

    def _rest(self, dt: float) -> None:
        self.idle_time += dt
        if self.idle_time > 90 and self.since_move > 60:
            self.anim = "sleep"
        elif self.idle_time > 12:
            self.anim = "sit"
        else:
            self.anim = "idle"

    def _pick_wall(self, cx: float, cy: float) -> Wall | None:
        """Cạnh cửa sổ tốt nhất để leo tới chỗ chuột: đi tới được trên bậc hiện tại, cạnh kéo xuống tới gần
        chân (hoặc đủ thấp để nhảy lên bám), mép trên cao hơn chân và gần chuột nhất."""
        s = self.surface
        if s is None:
            return None
        reach = self.h * 1.3  # nhảy cao tối đa
        best, best_score = None, None
        for w in self.walls:
            if w.top >= self.y - 30:
                continue
            if not (w.bottom >= self.y - reach and w.top < self.y):
                continue
            stand_x = w.x - self.w * 0.28 if w.side == "left" else w.x + self.w * 0.28
            if not s.contains(stand_x, -2):
                continue
            # mép trên quá cao so với chuột thì vẫn được, nhưng ưu tiên mép ngay dưới chuột
            score = abs(w.x - cx) + abs(w.top - cy) * 0.6 + (0 if w.top >= cy - 40 else 400)
            if best_score is None or score < best_score:
                best, best_score = w, score
        if self.target_wall and best and self.target_wall in self.walls:
            # giữ mục tiêu cũ nếu không tệ hơn nhiều — tránh chạy qua chạy lại
            tw = self.target_wall
            old = abs(tw.x - cx) + abs(tw.top - cy) * 0.6 + (0 if tw.top >= cy - 40 else 400)
            if old <= best_score + 60:
                return tw
        return best
