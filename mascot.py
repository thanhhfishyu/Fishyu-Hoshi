"""Nhân vật mặc định "Fishyu" (chú cá voi nhỏ, kiểu pixel) — vẽ bằng PIL, không cần file ảnh.

Dùng làm gói giao diện có sẵn, và làm khung mẫu khi xuất "gói mẫu" để người dùng vẽ đè.
Mỗi khung là ảnh RGBA 512×512, nhân vật nằm giữa, đáy gần mép dưới — đúng quy ước của gói giao diện.
Nhân vật được vẽ trên lưới 64×64 ô rồi phóng to (mỗi ô = 8×8 px) để giữ nét pixel.
"""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZE = 512
G = 64            # lưới pixel
PX = SIZE // G    # mỗi ô lưới = 8 px

STATES = {  # tên: (số khung, khung/giây, lặp lại)
    "idle": (12, 8, True),
    "talk": (8, 10, True),
    "think": (12, 8, True),
    "work": (8, 10, True),
    "happy": (10, 12, True),
    "sad": (10, 8, True),
    "ask": (10, 8, True),
    "sleep": (12, 6, True),
    "wave": (10, 10, True),
    # ---- nhân vật nổi trên màn hình (chế độ Chill)
    "walk": (8, 12, True),
    "climb": (8, 10, True),
    "fall": (6, 12, True),
    "land": (11, 14, False),   # rơi mạnh chạm đất: bẹp người, nước bắn tung, vũng nước nhỏ dần
    "drag": (8, 10, True),
    "type": (10, 10, True),
    "sit": (12, 6, True),
    # ---- tương tác (xoa đầu, chọc, cho ăn, chơi, cổ vũ, vươn vai, ngáp)
    "pat": (10, 10, True),
    "poke": (8, 14, False),
    "eat": (12, 10, True),
    "dance": (12, 12, True),
    "cheer": (10, 12, True),
    "stretch": (12, 8, False),
    "yawn": (12, 8, False),
}
FACING = "left"  # cá voi được vẽ quay đầu sang trái (app tự lật khi đi sang phải)

BODY = (84, 154, 228)
BODY_DARK = (30, 54, 104)       # viền
BELLY = (228, 242, 253)
FIN = (60, 124, 204)
CHEEK = (255, 146, 170)
INK = (22, 30, 56)
WHITE = (255, 255, 255)
WATER = (120, 204, 255)
WATER_LIGHT = (214, 242, 255)
WATER_DEEP = (52, 150, 232)
MOUTH = (186, 62, 88)
GOLD = (255, 206, 64)
ACCENT = (14, 116, 196)         # màu nhấn (dấu hỏi, chữ z, nốt nhạc…)

# ---- hình pixel nhỏ: "#" = màu chính, "o" = màu phụ, "." = trong suốt
_STAR = ["..#..", ".###.", "#####", ".###.", ".#.#."]
_HEART = [".#.#.", "#####", "#####", ".###.", "..#.."]
_Z = ["####", "..#.", ".#..", "####"]
_QMARK = [".##.", "#..#", "..#.", ".#..", "....", ".#.."]
_NOTE = ["..###", "..#.#", "..#.#", "###.#", "##..."]
_ONIGIRI = ["...#...", "..###..", ".#####.", "#######", "#ooooo#", ".ooooo."]
_HAND = [".#.#.#.", "#######", "#######", ".#####."]


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _mix(a, b, t):
    return tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


def _sprite(d: ImageDraw.ImageDraw, rows: list[str], x: int, y: int, color, color2=None) -> None:
    """Vẽ một hình pixel nhỏ, góc trên trái tại (x, y) theo ô lưới."""
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch == "#":
                d.point((x + c, y + r), fill=color)
            elif ch == "o" and color2 is not None:
                d.point((x + c, y + r), fill=color2)


def _outline(layer: Image.Image, color) -> Image.Image:
    """Thêm viền 1 ô quanh mọi phần không trong suốt của layer."""
    a = layer.getchannel("A").point(lambda v: 255 if v > 0 else 0)
    ring = ImageChops.subtract(a.filter(ImageFilter.MaxFilter(3)), a)
    out = Image.new("RGBA", layer.size, color + (255,))
    out.putalpha(ring)
    out.alpha_composite(layer)
    return out


def _params(state: str, i: int, n: int) -> dict:
    """Chuyển động theo trạng thái: nhấp nhô, vẫy đuôi, tư thế vây, kiểu mắt / miệng."""
    t = (i % n) / n
    s1 = math.sin(2 * math.pi * t)
    p = {"bob": round(s1 * 1.2), "dx": 0, "wag": round(math.sin(2 * math.pi * t) * 1.4), "fin": "down",
         "eyes": "derp", "look": (0, 0), "mouth": "flat", "squash": 0, "spout": 0}
    if state == "idle":
        if i % n == 9:
            p["eyes"] = "closed"
    elif state == "talk":
        p["mouth"] = "open" if i % 4 in (1, 2) else "small"
    elif state == "think":
        p["look"], p["mouth"] = (0, -1), "dot"
    elif state == "work":
        p["look"], p["fin"], p["mouth"] = (1, 1), ("up" if i % 2 else "down"), "flat"
        p["wag"] = round(math.sin(4 * math.pi * t) * 1.4)
    elif state == "happy":
        p["bob"] = -round(abs(s1) * 4)
        p["eyes"], p["mouth"], p["fin"] = "derp", "gape", "up"
        p["look"] = (0, -1)
        p["spout"] = 4 + round(abs(s1) * 4)
        p["wag"] = round(math.sin(4 * math.pi * t) * 1.6)
    elif state == "sad":
        p["bob"] = 2 + round(s1 * 0.4)
        p["eyes"], p["mouth"], p["wag"] = "sad", "frown", 0
    elif state == "ask":
        p["look"], p["mouth"] = (0, -1), "dot"
    elif state == "sleep":
        p["bob"] = round(s1 * 0.6)
        p["eyes"], p["mouth"], p["wag"] = "closed", "dot", 0
    elif state == "wave":
        p["eyes"], p["mouth"] = "derp", "gape"
        p["fin"] = "wave1" if (i // 2) % 2 else "wave2"
        p["spout"] = 3
    elif state == "walk":
        p["bob"] = -round(abs(s1) * 3)
        p["look"], p["fin"] = (-1, 0), ("up" if i % 4 < 2 else "down")
        p["wag"] = round(math.sin(4 * math.pi * t) * 2)
    elif state == "climb":
        p["bob"], p["fin"], p["look"] = 0, ("up" if (i // 2) % 2 else "wave2"), (-1, 0)
        p["wag"] = round(math.sin(4 * math.pi * t) * 2)
    elif state == "fall":
        p["bob"], p["eyes"], p["mouth"] = 0, "wide", "o"
        p["fin"] = "wave1" if i % 2 else "wave2"
        p["dx"] = round(s1 * 1.5)
        p["wag"] = 2 if i % 2 else -2
    elif state == "land":
        sq = (3, 2, 1, 0, 0, -1, 0)[i] if i < 7 else 0      # bẹp xuống, nảy nhẹ, đứng lại
        p["squash"], p["bob"] = sq, sq                       # bob = squash: đáy vẫn chạm đất
        p["eyes"] = "wide" if i < 4 else "derp"
        p["mouth"] = "o" if i < 6 else "flat"
        p["fin"] = "wave1" if i < 3 else ("up" if i < 6 else "down")
        p["wag"] = (2, -2, 1, -1, 0)[i] if i < 5 else 0
        p["spout"] = (0, 0, 0, 0, 0, 3, 5, 4, 2, 0, 0)[i]  # phì một tia nước nhỏ sau cú tiếp đất
    elif state == "drag":
        p["bob"], p["eyes"], p["mouth"] = 0, "wide", "o"
        p["fin"] = "wave2"
        p["dx"] = round(s1 * 2)
        p["wag"] = round(s1 * 2)
    elif state == "type":
        p["look"], p["fin"] = (0, 1), ("up" if i % 2 else "down")
        p["bob"] = round(s1 * 0.6)
    elif state == "sit":
        p["bob"], p["squash"] = 2 + round(s1 * 0.4), 1
        p["wag"] = round(s1 * 0.8)
    elif state == "pat":
        p["squash"] = 1 if (i // 2) % 2 else 0
        p["eyes"], p["mouth"] = "closed", "gape"
        p["bob"] = p["squash"]
    elif state == "poke":
        p["eyes"], p["mouth"] = "poke", "o"
        p["dx"] = round(3 * math.exp(-3 * t) * math.cos(6 * math.pi * t))
        p["bob"] = 0
    elif state == "eat":
        p["mouth"] = "chew_open" if (i // 2) % 2 else "chew"
        p["look"], p["fin"], p["bob"] = (-1, 1), "up", 0
    elif state == "dance":
        p["bob"] = -round(abs(math.sin(4 * math.pi * t)) * 3)
        p["dx"] = round(math.sin(2 * math.pi * t) * 2)
        p["eyes"], p["mouth"] = "derp", "gape"
        p["look"] = (1 if (i // 3) % 2 else -1, 0)
        p["fin"] = "wave1" if (i // 3) % 2 else "up"
        p["wag"] = round(math.sin(4 * math.pi * t) * 2)
    elif state == "cheer":
        p["bob"] = -round(abs(s1) * 6)
        p["eyes"], p["mouth"], p["fin"] = "derp", "gape", "wave1"
        p["look"] = (0, -1)
        p["spout"] = 6 + round(abs(s1) * 3)
    elif state == "stretch":
        st = math.sin(math.pi * t)
        p["squash"] = -round(st * 2)
        p["bob"] = -round(st * 2)
        p["eyes"] = "closed"
        p["mouth"] = "o" if st > 0.5 else "small"
        p["fin"] = "up"
        p["wag"] = round(st * 2)
        p["spout"] = round(st * 10) if st > 0.3 else 0   # vươn mình rồi phì nước từ lỗ thở
    elif state == "yawn":
        o = math.sin(math.pi * t)
        p["eyes"] = "closed"
        p["mouth"] = "yawn_big" if o > 0.6 else ("o" if o > 0.25 else "small")
        p["bob"] = 0
    return p


def frame(state: str, i: int, body: tuple[int, int, int] | None = None, shadow: bool = True) -> Image.Image:
    """Vẽ khung thứ i của trạng thái `state` (shadow=False: không vẽ bóng dưới chân, dùng cho icon)."""
    n = STATES.get(state, STATES["idle"])[0]
    t = (i % n) / n
    p = _params(state, i, n)
    col = body or BODY
    dark = _mix(col, BODY_DARK, 0.8) if body else BODY_DARK
    fin = _mix(col, BODY_DARK, 0.25) if body else FIN
    hi = _mix(col, WHITE, 0.45)
    if state == "sad":
        col = _mix(col, (170, 180, 200), 0.35)
        fin = _mix(fin, (160, 170, 190), 0.35)
        hi = _mix(hi, (200, 205, 215), 0.35)

    # ---- khung xương: thân tròn, đầu bên trái, đuôi cong lên bên phải
    cx, cy = 26 + p["dx"], 45 + p["bob"]
    rx, ry = 19, 12 - p["squash"]
    top, bottom = cy - ry, cy + ry
    wag = p["wag"]

    sil = Image.new("RGBA", (G, G), (0, 0, 0, 0))     # phần có viền chung
    d = ImageDraw.Draw(sil)
    # đuôi: cuống cong lên, vây đuôi hai thuỳ
    tail_x = cx + rx - 4
    d.polygon([(tail_x - 2, cy - 6), (tail_x + 8, cy - 9 + wag), (tail_x + 10, cy - 6 + wag),
               (tail_x + 4, cy + 3), (tail_x - 2, cy + 6)], fill=col)
    fx, fy = tail_x + 9, cy - 9 + wag
    d.polygon([(fx - 1, fy + 1), (fx - 6, fy - 5), (fx - 2, fy - 4), (fx, fy - 2)], fill=fin)
    d.polygon([(fx - 1, fy + 1), (fx + 6, fy - 6), (fx + 5, fy - 2), (fx + 2, fy + 1)], fill=fin)
    # thân
    d.ellipse((cx - rx, top, cx + rx, bottom), fill=col)
    # bụng nhạt có vạch (đặc trưng cá voi) — chỉ trong phần thân
    belly = Image.new("RGBA", (G, G), (0, 0, 0, 0))
    bd = ImageDraw.Draw(belly)
    bd.ellipse((cx - rx + 2, cy + 1, cx + rx - 6, bottom + 6), fill=BELLY)
    groove = _mix(BELLY, col, 0.35)
    for gy in range(cy + 4, bottom, 2):
        bd.line((cx - rx + 6, gy, cx + 4, gy), fill=groove)
    body_mask = Image.new("L", (G, G), 0)
    ImageDraw.Draw(body_mask).ellipse((cx - rx, top, cx + rx, bottom), fill=255)
    belly.putalpha(ImageChops.multiply(belly.getchannel("A"), body_mask))
    sil.alpha_composite(belly)
    # vệt sáng trên lưng
    for k, (x, y) in enumerate([(cx - 9, top + 2), (cx - 7, top + 2), (cx - 5, top + 2), (cx - 11, top + 3),
                                (cx - 12, top + 4)]):
        d.point((x, y), fill=hi)
    d.point((cx - 3, top + 3), fill=hi)

    img = _outline(sil, dark)
    d = ImageDraw.Draw(img, "RGBA")   # màu bán trong suốt được trộn lên, không khoét lỗ

    # ---- vây bên: mái chèo nhỏ ở sườn dưới, chìa ra sau (có viền riêng để tách khỏi thân)
    fbx, fby = cx - 2, cy + 3
    fins = {
        "down": [(fbx, fby), (fbx + 3, fby - 1), (fbx + 8, fby + 4), (fbx + 7, fby + 6), (fbx + 3, fby + 4)],
        "up": [(fbx, fby), (fbx + 3, fby + 1), (fbx + 9, fby - 2), (fbx + 8, fby - 4), (fbx + 3, fby - 2)],
        "wave1": [(fbx, fby), (fbx + 3, fby), (fbx + 1, fby - 7), (fbx - 1, fby - 8), (fbx - 2, fby - 3)],
        "wave2": [(fbx, fby), (fbx + 3, fby), (fbx + 5, fby - 7), (fbx + 3, fby - 8), (fbx, fby - 3)],
    }
    poly = fins.get(p["fin"], fins["down"])
    d.polygon(poly, fill=fin, outline=dark)

    # ---- mặt
    ex, ey = cx - 11, cy - 3
    lx, ly = p["look"]
    eyes = p["eyes"]
    for k, e in enumerate((ex, ex + 7)):
        if eyes == "derp":   # ngô ngố: chấm đen trống rỗng, hai mắt lệch nhau, mỗi mắt nhìn một kiểu
            ox, oy = (lx, ly) if k == 0 else (max(-1, min(1, -lx)) if lx else 1, ly - 1)
            d.rectangle((e + ox, ey + 1 + oy, e + ox + 1, ey + 2 + oy), fill=INK)
        elif eyes == "wide":
            d.rectangle((e - 1, ey - 1, e + 2, ey + 2), fill=WHITE, outline=INK)
            d.point((e + lx, ey + ly), fill=INK)
            d.point((e + 1 + lx, ey + 1 + ly), fill=INK)
        elif eyes == "closed":
            d.line((e - 1, ey + 2, e + 2, ey + 2), fill=INK)
        elif eyes == "sad":
            d.rectangle((e, ey + 1, e + 1, ey + 2), fill=INK)
            sgn = -1 if k == 0 else 1
            d.line((e - 1, ey - 1 + (0 if sgn < 0 else 1), e + 2, ey - 1 + (1 if sgn < 0 else 0)), fill=INK)
        elif eyes == "poke":
            sgn = 1 if k == 0 else -1
            x0 = e if sgn > 0 else e + 2
            d.point((x0, ey), fill=INK)
            d.point((x0 + sgn, ey + 1), fill=INK)
            d.point((x0, ey + 2), fill=INK)
    # má hồng
    for mx in (ex - 2, ex + 8):
        d.line((mx, ey + 4, mx + 1, ey + 4), fill=CHEEK)
    # miệng
    m = p["mouth"]
    mx, my = ex + 3, ey + 5
    if m == "flat":       # miệng thẳng, hơi xiên
        d.line((mx, my + 1, mx + 2, my + 1), fill=INK)
        d.point((mx + 3, my), fill=INK)
    elif m == "gape":     # há miệng ngơ ngác, lè lưỡi
        d.rectangle((mx + 1, my, mx + 3, my + 2), fill=MOUTH, outline=INK)
        d.point((mx + 2, my + 2), fill=CHEEK)
    elif m == "small":
        d.line((mx + 1, my + 1, mx + 2, my + 1), fill=INK)
    elif m == "dot":
        d.point((mx + 2, my + 1), fill=INK)
    elif m in ("open", "o", "chew_open"):
        h = 2 if m == "open" else 1
        d.rectangle((mx + 1, my, mx + 2 + (m == "open"), my + h), fill=MOUTH, outline=INK)
    elif m == "chew":
        d.line((mx, my + 1, mx + 3, my + 1), fill=INK)
    elif m == "frown":
        d.point((mx, my + 1), fill=INK)
        d.line((mx + 1, my, mx + 2, my), fill=INK)
        d.point((mx + 3, my + 1), fill=INK)
    elif m == "yawn_big":
        d.rectangle((mx, my - 1, mx + 3, my + 3), fill=MOUTH, outline=INK)

    # ---- tia nước phun từ lỗ thở (đặc trưng cá voi)
    if p["spout"]:
        sx, sy = cx - 2, top - 1
        h = p["spout"]
        d.line((sx, sy, sx, sy - h), fill=WATER)
        d.point((sx, sy - h + 1), fill=WATER_LIGHT)
        spray = [(-2, -h), (2, -h), (-3, -h + 2), (3, -h + 2), (-1, -h - 1), (1, -h - 1)]
        if h >= 7:   # tia cao: toả rộng thành vòi, giọt rơi xuống hai bên
            spray += [(-4, -h + 1), (4, -h + 1), (-5, -h + 4), (5, -h + 4), (-5, -h + 6), (5, -h + 6)]
            d.line((sx + 1, sy - 1, sx + 1, sy - h + 2), fill=WATER_LIGHT)
        for k, (ddx, ddy) in enumerate(spray):
            d.point((sx + ddx, sy + ddy), fill=WATER if k % 2 else WATER_LIGHT)

    # ---- chi tiết theo trạng thái
    if state == "think":
        for k in range(3):
            if (i // 3) % 4 >= k:
                r = 1 + k
                bx, by = cx + 6 + k * 5, top - 3 - k * 5
                d.ellipse((bx - r, by - r, bx + r, by + r), fill=WHITE, outline=dark)
    elif state == "work":
        lx0, ly0 = cx - 24, cy + 4
        d.rectangle((lx0, ly0, lx0 + 14, ly0 + 9), fill=(58, 66, 92), outline=INK)
        d.rectangle((lx0 + 1, ly0 + 1, lx0 + 13, ly0 + 8), fill=(150, 210, 255) if i % 2 else (125, 190, 250))
        for k in range(3):
            w = 4 + ((i + k) * 5) % 8
            d.line((lx0 + 2, ly0 + 2 + k * 2, lx0 + 2 + w, ly0 + 2 + k * 2), fill=WHITE)
        d.rectangle((lx0 - 2, ly0 + 10, lx0 + 16, ly0 + 11), fill=(80, 90, 120), outline=INK)
    elif state in ("happy", "wave"):
        for k in range(4 if state == "happy" else 2):
            a = 2 * math.pi * (k / 4 + t * 0.5)
            _sprite(d, _STAR, round(cx + math.cos(a) * (rx + 6)) - 2, round(cy - 8 + math.sin(a) * (ry + 6)) - 2,
                    GOLD)
    elif state == "sad":
        ty = ey + 3 + int(t * 10)
        d.line((ex, ty, ex, ty + 1), fill=WATER)
    elif state == "ask":
        qx, qy = cx + 10, top - 12 + round(math.sin(2 * math.pi * t))
        d.ellipse((qx - 5, qy - 5, qx + 5, qy + 5), fill=WHITE, outline=dark)
        _sprite(d, _QMARK, qx - 2, qy - 3, ACCENT)
    elif state == "sleep":
        for k in range(3):
            ph = (t + k / 3) % 1.0
            zx = cx + 8 + k * 4 + round(ph * 4)
            zy = top - 2 - round(ph * 16)
            alpha = int(255 * (1 - ph))
            _sprite(d, _Z, zx, zy, ACCENT + (alpha,))
    elif state == "type":
        for k in range(5):
            on = (i + k * 3) % 4 == 0
            kx = cx - 20 + k * 7
            d.rectangle((kx, G - 7, kx + 5, G - 5), fill=ACCENT if on else (180, 186, 205), outline=INK)
    elif state == "pat":
        hx = cx - 6 + round(math.sin(4 * math.pi * t) * 5)
        _sprite(d, _HAND, hx, top - 5, (255, 226, 205))
        for k in range(2):
            ph = (t + k * 0.5) % 1.0
            _sprite(d, _HEART, cx + 12 + k * 6, top - 4 - round(ph * 12), (255, 110, 150, int(255 * (1 - ph))))
    elif state == "poke":
        qx, qy = cx + rx - 4, top - 9
        d.rectangle((qx, qy, qx + 1, qy + 4), fill=(235, 90, 90))
        d.rectangle((qx, qy + 6, qx + 1, qy + 7), fill=(235, 90, 90))
        for k in range(3):
            yy = cy - 6 + k * 6
            d.line((cx - rx - 6, yy, cx - rx - 3, yy - 1), fill=(150, 170, 210))
    elif state == "eat":
        left = 1 - (i // 3) / (n // 3 + 1)
        rows = _ONIGIRI[-max(2, round(len(_ONIGIRI) * left)):]
        _sprite(d, rows, mx - 9, my + 2 - len(rows) + 3, (250, 250, 245), (40, 60, 50))
        ph = (t * 2) % 1.0
        d.point((mx - 4, my + 4 + round(ph * 6)), fill=(250, 250, 245, int(255 * (1 - ph))))
    elif state == "dance":
        for k in range(3):
            ph = (t + k / 3) % 1.0
            nx = cx - 18 + k * 16 + round(math.sin(2 * math.pi * ph) * 2)
            ny = top - 4 - round(ph * 14)
            _sprite(d, _NOTE, nx, ny, ACCENT + (int(255 * (1 - ph)),))
    elif state == "cheer":
        colors = [(255, 120, 150), (255, 214, 90), (110, 200, 160), (120, 160, 255), (190, 130, 250)]
        for k in range(12):
            ph = (t + k / 12) % 1.0
            px = (k * 11) % (G - 10) + 5
            py = round(ph * 40) + 2
            w = 1 if abs(math.cos(2 * math.pi * (ph * 2 + k / 7))) > 0.5 else 0
            d.rectangle((px, py, px + w, py + 1), fill=colors[k % len(colors)])
    elif state == "stretch":
        if math.sin(math.pi * t) > 0.5:
            for k in (-1, 1):
                x0 = cx + k * (rx + 3)
                d.line((x0, top, x0 + k * 3, top - 3), fill=INK)
    elif state == "yawn":
        if math.sin(math.pi * t) > 0.6:
            d.line((ex + 9, ey + 1, ex + 9, ey + 2), fill=WATER)
    elif state == "land":   # nước bắn: giọt bay theo đường cong ra hai bên
        ground = G - 4
        for k, (vx, vy) in enumerate([(5, 26), (8, 21), (3, 30), (9, 16), (6, 24), (2, 19)]):
            tau = i / 10 * 1.6
            h = vy * tau - 14 * tau * tau
            if h < -1 or i == 0:
                continue
            for side in (-1, 1):
                x = cx + side * (rx - 3 + round(vx * tau * 1.2))
                y = ground - round(h)
                fade = int(255 * max(0.35, 1 - i / 11))
                d.rectangle((x, y, x, y + (1 if k < 4 else 0)), fill=(WATER if k % 2 else WATER_DEEP) + (fade,))
        if 1 <= i <= 3:   # vương miện nước dựng lên ở mép vũng
            for side in (-1, 1):
                x0 = cx + side * (rx + 1 + i)
                d.line((x0, ground - 1, x0, ground - 3 - (3 - abs(2 - i))), fill=WATER)
                d.point((x0 + side, ground - 5), fill=WATER_LIGHT)
    elif state == "fall":
        for k in range(3):
            lx0 = cx - 8 + k * 8
            off = (i * 4 + k * 5) % 10
            d.line((lx0, top - 18 + off, lx0, top - 13 + off), fill=(150, 170, 210))

    # ---- bóng dưới chân (không có khi đang rơi / bị nhấc / leo)
    if shadow and state not in ("fall", "drag", "climb"):
        lift = max(0, 45 - cy)
        sw = max(8, rx - lift)
        shadow = Image.new("RGBA", (G, G), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.ellipse((26 - sw, G - 5, 26 + sw, G - 2), fill=(20, 30, 60, 40))
        if state == "land":   # vũng nước loang ra rồi nhỏ dần
            pw = rx + (2, 4, 5, 5, 5, 5, 5, 4, 4, 3, 2)[i]
            a = int(200 * (1 - max(0, i - 4) / 9))
            sd.ellipse((cx - pw, G - 6, cx + pw, G - 1), fill=WATER + (a,), outline=WATER_LIGHT + (a,))
            sd.line((cx - pw + 4, G - 4, cx - pw + 8, G - 4), fill=WATER_LIGHT + (a,))
        shadow.alpha_composite(img)
        img = shadow

    if state == "climb":   # leo: dựng đứng, đầu hướng lên, đáy chạm mép dưới, giữa theo chiều ngang
        img = img.transpose(Image.Transpose.ROTATE_270)
        box = img.getbbox()
        if box:
            climb = round(math.sin(2 * math.pi * t))
            dx = G // 2 - (box[0] + box[2]) // 2
            dy = (G - 2) - box[3] + climb
            moved = Image.new("RGBA", (G, G), (0, 0, 0, 0))
            moved.alpha_composite(img, (max(0, dx), max(0, dy)), (max(0, -dx), max(0, -dy)))
            img = moved

    return img.resize((SIZE, SIZE), Image.NEAREST)


def frames(state: str, body_hex: str | None = None) -> list[Image.Image]:
    n = STATES.get(state, STATES["idle"])[0]
    body = _hex(body_hex) if body_hex else None
    return [frame(state, i, body) for i in range(n)]


def avatar(size: int = 256, body_hex: str | None = None) -> Image.Image:
    """Mặt nhân vật trong khung tròn (dùng cho chat / thông báo)."""
    f = frame("idle", 0, _hex(body_hex) if body_hex else None)
    crop = f.crop((28, 184, 328, 484)).resize((size, size), Image.LANCZOS)
    bg = Image.new("RGBA", (size, size), (224, 240, 252, 255))
    bg.alpha_composite(crop)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask.resize((size, size), Image.LANCZOS))
    return out


def app_icon(size: int = 256, accent=ACCENT, star: bool = True) -> Image.Image:
    """Icon app: ô vuông bo góc màu biển, cá voi ở giữa, ngôi sao (hoshi) ở góc."""
    big = size * 4
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    top, bot = _mix(accent, (255, 255, 255), 0.35), _mix(accent, (0, 0, 0), 0.15)
    for y in range(big):  # nền chuyển màu dọc
        d.line((0, y, big, y), fill=_mix(top, bot, y / big))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 4.6, fill=255)
    bg = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    bg.paste(im, (0, 0), mask)
    whale = frame("idle", 0, shadow=False)
    whale = whale.crop(whale.getbbox() or (0, 0, SIZE, SIZE))
    scale = big * 0.78 / max(whale.size)
    whale = whale.resize((round(whale.width * scale), round(whale.height * scale)), Image.NEAREST)
    bg.alpha_composite(whale, (int(big * 0.07), int(big * 0.60 - whale.height / 2)))
    if star:   # Fishyu Hoshi: ngôi sao (hoshi) nhỏ ở góc
        _hoshi(ImageDraw.Draw(bg), big * 0.80, big * 0.20, big * 0.155)
    return bg.resize((size, size), Image.LANCZOS)


def _hoshi(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float) -> None:
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=GOLD, outline=(255, 255, 255), width=max(2, int(r * 0.12)))
