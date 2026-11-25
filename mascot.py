"""Nhân vật mặc định "Fishyu" (chú cá nhỏ) — vẽ bằng PIL, không cần file ảnh.

Dùng làm gói giao diện có sẵn, và làm khung mẫu khi xuất "gói mẫu" để người dùng vẽ đè.
Mỗi khung là ảnh RGBA 512×512, nhân vật nằm giữa, đáy gần mép dưới — đúng quy ước của gói giao diện.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

SIZE = 512
K = 2  # vẽ to gấp đôi rồi thu nhỏ cho mịn
S = SIZE * K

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
FACING = "left"  # chú cá được vẽ quay mặt sang trái (app tự lật khi đi sang phải)

BODY = (142, 197, 255)
BODY_DARK = (61, 111, 182)
BELLY = (232, 244, 255)
FIN = (111, 168, 240)
CHEEK = (255, 159, 178)
INK = (34, 45, 72)
WHITE = (255, 255, 255)


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _mix(a, b, t):
    return tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


def frame(state: str, i: int, body: tuple[int, int, int] | None = None) -> Image.Image:
    """Vẽ khung thứ i của trạng thái `state`."""
    n = STATES.get(state, STATES["idle"])[0]
    t = (i % n) / n
    col = body or BODY
    dark = _mix(col, BODY_DARK, 0.75) if body else BODY_DARK
    fin = _mix(col, BODY_DARK, 0.25) if body else FIN
    if state == "sad":
        col = _mix(col, (170, 180, 200), 0.35)
        fin = _mix(fin, (160, 170, 190), 0.35)

    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")  # "RGBA": màu bán trong suốt được trộn lên, không khoét lỗ
    lw = 9 * K // 2 * 2

    # chuyển động chung
    bob = math.sin(2 * math.pi * t) * 10 * K
    if state == "happy":
        bob = -abs(math.sin(2 * math.pi * t)) * 34 * K
    elif state == "sleep":
        bob = math.sin(2 * math.pi * t) * 5 * K
    elif state == "sad":
        bob = 14 * K + math.sin(2 * math.pi * t) * 3 * K
    elif state == "walk":
        bob = -abs(math.sin(2 * math.pi * t)) * 22 * K
    elif state in ("fall", "drag", "climb"):
        bob = 0
    elif state == "sit":
        bob = 26 * K + math.sin(2 * math.pi * t) * 3 * K
    elif state == "dance":
        bob = -abs(math.sin(2 * math.pi * t * 2)) * 20 * K
    elif state == "cheer":
        bob = -abs(math.sin(2 * math.pi * t)) * 46 * K
    elif state == "stretch":
        bob = -math.sin(math.pi * t) * 18 * K
    elif state in ("poke", "eat", "yawn", "pat"):
        bob = math.sin(2 * math.pi * t) * 4 * K
    cx, cy = int(S * 0.44), int(S * 0.6 + bob)
    rx, ry = int(S * 0.27), int(S * 0.235)
    if state == "sit":
        rx, ry = int(S * 0.285), int(S * 0.21)  # ngồi: hơi bẹt xuống
    elif state == "pat":   # được xoa: hơi bẹp xuống theo nhịp tay
        sq = math.sin(2 * math.pi * t * 2)
        rx, ry = int(rx * (1.05 + 0.03 * sq)), int(ry * (0.93 - 0.04 * sq))
        cy += int(S * 0.235) - ry
    elif state == "stretch":  # vươn vai: dài ra rồi co lại
        st = math.sin(math.pi * t)
        rx, ry = int(rx * (1 - 0.08 * st)), int(ry * (1 + 0.2 * st))
        cy += int(S * 0.235) - ry

    # bóng dưới chân
    if state not in ("fall", "drag", "climb"):
        sh = int(rx * (0.9 - (abs(bob) / (60 * K)) * 0.3))
        d.ellipse((cx - sh, S - 34 * K, cx + sh, S - 14 * K), fill=(20, 30, 60, 40))

    # đuôi (bên phải), vẫy nhẹ
    wag = math.sin(2 * math.pi * t * (2 if state in ("happy", "work", "walk", "climb", "drag") else 1)) * (
        26 * K if state in ("walk", "fall", "drag") else 16 * K)
    tx = cx + rx - 20 * K
    tail = [(tx, cy), (tx + 120 * K, cy - 90 * K + wag), (tx + 96 * K, cy + wag * 0.3),
            (tx + 120 * K, cy + 90 * K + wag)]
    d.polygon(tail, fill=fin, outline=dark, width=lw)

    # vây lưng
    top = cy - ry
    d.polygon([(cx - 70 * K, top + 26 * K), (cx - 10 * K, top - 70 * K), (cx + 60 * K, top + 20 * K)],
              fill=fin, outline=dark, width=lw)

    # thân + bụng
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=col, outline=dark, width=lw)
    d.ellipse((cx - int(rx * 0.62), cy + int(ry * 0.05), cx + int(rx * 0.55), cy + int(ry * 0.92)), fill=BELLY)
    # vệt sáng
    d.ellipse((cx - int(rx * 0.7), cy - int(ry * 0.78), cx - int(rx * 0.35), cy - int(ry * 0.55)),
              fill=(255, 255, 255, 150))

    # vây bên (vẫy tay khi chào)
    fx, fy = cx - rx + 34 * K, cy + 40 * K
    ang = -0.4
    if state == "wave":
        ang = -1.9 + math.sin(2 * math.pi * t * 2) * 0.55
        fx, fy = cx - rx + 50 * K, cy - 10 * K
    elif state == "work":
        ang = -0.9 + (0.35 if i % 2 else 0)
    elif state == "fall":
        ang = -2.3 + math.sin(2 * math.pi * t * 2) * 0.5   # vẫy loạn xạ khi rơi
        fx, fy = cx - rx + 40 * K, cy - 20 * K
    elif state == "climb":
        ang = -1.6 + (0.7 if (i // 2) % 2 else -0.2)      # bám, với lên, bám
        fx, fy = cx - rx + 40 * K, cy
    elif state == "walk":
        ang = -0.4 + math.sin(2 * math.pi * t) * 0.45
    elif state == "drag":
        ang = -2.0 + math.sin(2 * math.pi * t) * 0.3
        fx, fy = cx - rx + 44 * K, cy - 14 * K
    elif state == "dance":   # vây vẫy lên xuống theo nhạc (góc 0.9 ≈ giơ lên phía trên bên trái)
        ang = 0.25 + math.sin(2 * math.pi * t * 2) * 0.65
        fx, fy = cx - rx + 30 * K, cy
    elif state in ("cheer", "stretch"):
        ang = 0.95 + (math.sin(2 * math.pi * t * 2) * 0.25 if state == "cheer" else 0.15 * math.sin(math.pi * t))
        fx, fy = cx - rx + 34 * K, cy - 16 * K
    elif state == "eat":
        ang = 0.3
        fx, fy = cx - rx + 30 * K, cy + 34 * K
    L = 86 * K
    p2 = (fx + math.cos(ang + math.pi) * L, fy + math.sin(ang + math.pi) * L)
    p3 = (fx + math.cos(ang + math.pi + 0.55) * L * 0.8, fy + math.sin(ang + math.pi + 0.55) * L * 0.8)
    d.polygon([(fx, fy), p2, p3], fill=fin, outline=dark, width=lw)

    # mắt
    ex1, ex2, ey = cx - 78 * K, cx + 44 * K, cy - 30 * K
    erx, ery = 40 * K, 46 * K
    closed = (state == "idle" and i % n in (9,)) or state in ("sleep", "stretch", "yawn")
    happy_eyes = state in ("happy", "wave", "pat", "dance", "cheer")
    look = {"think": (-12 * K, -16 * K), "work": (6 * K, 14 * K), "ask": (0, -6 * K),
            "type": (-10 * K, 18 * K), "fall": (0, -14 * K), "drag": (0, -10 * K), "climb": (-14 * K, 0),
            "walk": (-14 * K, 2 * K), "eat": (-16 * K, 14 * K)}.get(state, (0, 0))
    for ex in (ex1, ex2):
        if state == "poke":   # nhắm tịt mắt kiểu > <
            sgn = 1 if ex == ex1 else -1
            d.line([(ex - sgn * 24 * K, ey - 22 * K), (ex + sgn * 20 * K, ey), (ex - sgn * 24 * K, ey + 22 * K)],
                   fill=INK, width=lw + 2 * K, joint="curve")
        elif closed:
            d.arc((ex - erx, ey - 10 * K, ex + erx, ey + 30 * K), 200, 340, fill=INK, width=lw)
        elif happy_eyes:
            d.arc((ex - erx, ey - 10 * K, ex + erx, ey + 50 * K), 200, 340, fill=INK, width=lw + 2 * K)
        else:
            d.ellipse((ex - erx, ey - ery, ex + erx, ey + ery), fill=WHITE, outline=dark, width=lw // 2)
            px, py = ex + look[0], ey + 6 * K + look[1]
            d.ellipse((px - 24 * K, py - 28 * K, px + 24 * K, py + 28 * K), fill=INK)
            d.ellipse((px - 14 * K, py - 20 * K, px - 2 * K, py - 6 * K), fill=WHITE)
            d.ellipse((px + 6 * K, py + 6 * K, px + 12 * K, py + 12 * K), fill=WHITE)
        if state == "sad":  # lông mày buồn
            d.line((ex - 30 * K, ey - ery - 6 * K, ex + 26 * K, ey - ery - 24 * K) if ex == ex1 else
                   (ex - 26 * K, ey - ery - 24 * K, ex + 30 * K, ey - ery - 6 * K), fill=INK, width=lw)

    # má hồng
    for mx in (ex1 - 20 * K, ex2 + 30 * K):
        d.ellipse((mx - 26 * K, ey + 44 * K, mx + 26 * K, ey + 66 * K), fill=CHEEK + (200,))

    # miệng
    mx, my = (ex1 + ex2) // 2, ey + 74 * K
    if state == "talk":
        o = abs(math.sin(math.pi * i / 4))
        d.ellipse((mx - 22 * K, my - 6 * K, mx + 22 * K, my + int((8 + 26 * o) * K)), fill=(170, 60, 80),
                  outline=INK, width=lw // 2)
    elif state in ("happy", "wave", "dance", "cheer"):
        d.chord((mx - 34 * K, my - 22 * K, mx + 34 * K, my + 30 * K), 0, 180, fill=(190, 70, 90),
                outline=INK, width=lw // 2)
    elif state == "pat":
        d.chord((mx - 24 * K, my - 14 * K, mx + 24 * K, my + 20 * K), 0, 180, fill=(190, 70, 90),
                outline=INK, width=lw // 2)
    elif state in ("poke", "stretch"):
        d.ellipse((mx - 12 * K, my, mx + 12 * K, my + 22 * K), fill=(170, 60, 80), outline=INK, width=lw // 2)
    elif state == "eat":   # nhai nhóp nhép
        o = abs(math.sin(2 * math.pi * t * 2))
        d.ellipse((mx - 20 * K, my - 4 * K, mx + 20 * K, my + int((6 + 22 * o) * K)), fill=(170, 60, 80),
                  outline=INK, width=lw // 2)
    elif state == "yawn":  # há to rồi khép lại
        o = math.sin(math.pi * t)
        w, h = (16 + 18 * o) * K, (8 + 62 * o) * K
        d.ellipse((mx - w, my - 10 * K, mx + w, my - 10 * K + h), fill=(150, 50, 72), outline=INK, width=lw // 2)
    elif state == "sad":
        d.arc((mx - 26 * K, my, mx + 26 * K, my + 36 * K), 200, 340, fill=INK, width=lw)
    elif state == "ask" or state == "think":
        d.ellipse((mx - 10 * K, my, mx + 10 * K, my + 18 * K), fill=INK)
    elif state in ("fall", "drag"):
        d.ellipse((mx - 16 * K, my - 4 * K, mx + 16 * K, my + 28 * K), fill=(170, 60, 80), outline=INK,
                  width=lw // 2)
    elif state == "sleep":
        d.ellipse((mx - 8 * K, my + 2 * K, mx + 8 * K, my + 14 * K), fill=INK)
    else:
        d.arc((mx - 26 * K, my - 24 * K, mx + 26 * K, my + 14 * K), 30, 150, fill=INK, width=lw)

    # chi tiết theo trạng thái
    if state == "think":
        for k in range(3):
            if (i // 3) % 4 >= k:
                r = (10 + 8 * k) * K
                bx, by = cx + 90 * K + k * 50 * K, cy - ry - 30 * K - k * 52 * K
                d.ellipse((bx - r, by - r, bx + r, by + r), fill=WHITE, outline=dark, width=lw // 2)
    elif state == "work":
        lx, ly = cx - 20 * K, cy + ry - 40 * K
        d.rounded_rectangle((lx - 150 * K, ly - 96 * K, lx + 150 * K, ly + 26 * K), radius=14 * K,
                            fill=(58, 66, 92), outline=INK, width=lw // 2)
        d.rounded_rectangle((lx - 134 * K, ly - 82 * K, lx + 134 * K, ly + 12 * K), radius=8 * K,
                            fill=(150, 210, 255) if i % 2 else (125, 190, 250))
        for k in range(4):
            yy = ly - 66 * K + k * 20 * K
            w = (70 + ((i + k) * 37) % 120) * K
            d.rounded_rectangle((lx - 116 * K, yy, lx - 116 * K + w, yy + 8 * K), radius=4 * K,
                                fill=(255, 255, 255, 200))
        d.rounded_rectangle((lx - 180 * K, ly + 22 * K, lx + 180 * K, ly + 44 * K), radius=10 * K,
                            fill=(80, 90, 120), outline=INK, width=lw // 2)
    elif state == "happy" or state == "wave":
        for k in range(5 if state == "happy" else 3):
            a = 2 * math.pi * (k / 5 + t * 0.5)
            sx, sy = cx + math.cos(a) * (rx + 70 * K), cy - 40 * K + math.sin(a) * (ry + 40 * K)
            _star(d, sx, sy, (16 + 6 * ((i + k) % 3)) * K, (255, 214, 90))
    elif state == "sad":
        ty = ey + 30 * K + (t * 120 * K)
        d.ellipse((ex1 - 10 * K, ty, ex1 + 10 * K, ty + 26 * K), fill=(120, 180, 255, 220))
    elif state == "ask":
        qx, qy = cx + rx - 10 * K, cy - ry - 70 * K + math.sin(2 * math.pi * t) * 10 * K
        d.ellipse((qx - 62 * K, qy - 62 * K, qx + 62 * K, qy + 62 * K), fill=WHITE, outline=dark, width=lw // 2)
        d.arc((qx - 26 * K, qy - 40 * K, qx + 26 * K, qy + 8 * K), 180, 450, fill=(91, 87, 217), width=lw + 2 * K)
        d.line((qx, qy + 8 * K, qx, qy + 22 * K), fill=(91, 87, 217), width=lw + 2 * K)
        d.ellipse((qx - 8 * K, qy + 32 * K, qx + 8 * K, qy + 48 * K), fill=(91, 87, 217))
    elif state == "sleep":
        for k in range(3):
            ph = (t + k / 3) % 1.0
            zx = cx + 110 * K + k * 34 * K + ph * 40 * K
            zy = cy - ry - 10 * K - ph * 150 * K
            zs = (18 + 10 * k) * K
            alpha = int(255 * (1 - ph))
            d.line([(zx - zs, zy - zs), (zx + zs, zy - zs), (zx - zs, zy + zs), (zx + zs, zy + zs)],
                   fill=(91, 87, 217, alpha), width=lw)

    elif state == "type":  # nhìn xuống bàn phím, vài "phím" nhỏ nhấp nháy dưới chân
        for k in range(5):
            on = (i + k * 3) % 4 == 0
            kx = cx - 150 * K + k * 62 * K
            ky = S - 70 * K
            d.rounded_rectangle((kx, ky, kx + 48 * K, ky + 30 * K), radius=6 * K,
                                fill=(91, 87, 217, 200) if on else (180, 186, 205, 160))
    elif state == "pat":   # bàn tay xoa đầu + tim bay lên
        hx = cx - 30 * K + math.sin(2 * math.pi * t * 2) * 46 * K
        hy = cy - ry - 34 * K
        d.rounded_rectangle((hx - 70 * K, hy - 26 * K, hx + 70 * K, hy + 34 * K), radius=30 * K,
                            fill=(255, 226, 205), outline=INK, width=lw // 2)
        for k in range(3):
            d.line((hx - 40 * K + k * 34 * K, hy + 10 * K, hx - 40 * K + k * 34 * K, hy + 32 * K), fill=INK,
                   width=lw // 2)
        for k in range(2):
            ph = (t + k * 0.5) % 1.0
            _heart(d, cx + 120 * K + k * 50 * K, cy - ry - 20 * K - ph * 120 * K, (18 + 6 * k) * K,
                   (255, 110, 150, int(255 * (1 - ph))))
    elif state == "poke":  # dấu ! và vệt rung
        qx, qy = cx + rx - 20 * K, cy - ry - 50 * K
        d.rounded_rectangle((qx - 12 * K, qy - 60 * K, qx + 12 * K, qy + 10 * K), radius=10 * K, fill=(235, 90, 90))
        d.ellipse((qx - 13 * K, qy + 24 * K, qx + 13 * K, qy + 50 * K), fill=(235, 90, 90))
        for k in range(3):
            yy = cy - 50 * K + k * 50 * K
            d.line((cx - rx - 60 * K, yy, cx - rx - 22 * K, yy - 10 * K), fill=(150, 170, 210, 200), width=lw)
    elif state == "eat":   # cơm nắm nhỏ dần theo từng miếng
        left = 1 - (i // 3) / (n // 3 + 1)
        fx0, fy0 = mx - 110 * K, my + 10 * K
        r = int(56 * K * max(0.25, left))
        d.polygon([(fx0, fy0 - r), (fx0 - r, fy0 + r * 0.8), (fx0 + r, fy0 + r * 0.8)], fill=(250, 250, 245),
                  outline=INK, width=lw // 2)
        d.rectangle((fx0 - r * 0.45, fy0 + r * 0.2, fx0 + r * 0.45, fy0 + r * 0.8), fill=(40, 60, 50))
        for k in range(2):  # vụn cơm
            ph = (t * 2 + k * 0.5) % 1.0
            d.ellipse((fx0 + 20 * K + k * 30 * K, fy0 + 40 * K + ph * 80 * K, fx0 + 30 * K + k * 30 * K,
                       fy0 + 50 * K + ph * 80 * K), fill=(250, 250, 245, int(255 * (1 - ph))))
    elif state == "dance":  # nốt nhạc bay
        for k in range(3):
            ph = (t + k / 3) % 1.0
            nx = cx - 160 * K + k * 150 * K + math.sin(2 * math.pi * ph) * 20 * K
            ny = cy - ry - 30 * K - ph * 140 * K
            _note(d, nx, ny, 16 * K, (91, 87, 217, int(255 * (1 - ph))), lw)
    elif state == "cheer":  # kim tuyến rơi
        colors = [(255, 120, 150), (255, 214, 90), (110, 200, 160), (120, 160, 255), (190, 130, 250)]
        for k in range(12):
            ph = (t + k / 12) % 1.0
            px = (k * 83) % (S - 120 * K) + 60 * K
            py = ph * (S * 0.7) + 20 * K
            a = 2 * math.pi * (ph * 2 + k / 7)
            w = abs(math.cos(a)) * 16 * K + 4 * K
            d.rectangle((px - w / 2, py, px + w / 2, py + 22 * K), fill=colors[k % len(colors)] + (230,))
    elif state == "stretch":  # vài tia "duỗi"
        st = math.sin(math.pi * t)
        if st > 0.5:
            for k in (-1, 1):
                d.line((cx + k * (rx + 30 * K), cy - ry, cx + k * (rx + 60 * K), cy - ry - 30 * K), fill=INK, width=lw)
    elif state == "yawn":
        o = math.sin(math.pi * t)
        if o > 0.6:  # giọt nước mắt nhỏ ở khoé mắt
            d.ellipse((ex2 + 30 * K, ey + 6 * K, ex2 + 46 * K, ey + 30 * K), fill=(120, 180, 255, 220))
    elif state == "fall":
        for k in range(3):  # vệt gió
            lx = cx - 60 * K + k * 60 * K
            off = ((i * 30 + k * 40) % 90) * K
            d.line((lx, cy - ry - 150 * K + off, lx, cy - ry - 100 * K + off), fill=(150, 170, 210, 150), width=lw)

    # xoay cả hình cho sinh động: đi lắc lư, rơi chao đảo, bị nhấc thì đung đưa, leo thì dựng đứng
    if state == "walk":
        im = im.rotate(math.sin(2 * math.pi * t) * 5, center=(cx, S - 30 * K), resample=Image.BICUBIC)
    elif state == "fall":
        im = im.rotate(math.sin(2 * math.pi * t) * 10, center=(cx, cy), resample=Image.BICUBIC)
    elif state == "drag":
        im = im.rotate(math.sin(2 * math.pi * t) * 14, center=(cx, cy - ry - 40 * K), resample=Image.BICUBIC)
    elif state == "type":
        im = im.rotate(-6, center=(cx, S - 30 * K), resample=Image.BICUBIC)
    elif state == "dance":
        im = im.rotate(math.sin(2 * math.pi * t) * 12, center=(cx, S - 30 * K), resample=Image.BICUBIC)
    elif state == "poke":  # giật mình, rung rồi dịu lại
        im = im.rotate(12 * math.exp(-3 * t) * math.cos(6 * math.pi * t), center=(cx, S - 30 * K),
                       resample=Image.BICUBIC)
    elif state == "climb":
        im = im.rotate(-90, center=(cx, cy), resample=Image.BICUBIC)   # đầu hướng lên trên
        box = im.getbbox()
        if box:  # dời cho đáy hình chạm mép dưới, giữa theo chiều ngang
            climb = math.sin(2 * math.pi * t) * 8 * K
            dx = S // 2 - (box[0] + box[2]) // 2
            dy = (S - 16 * K) - box[3] + int(climb)
            im = im.transform(im.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy), resample=Image.BICUBIC)

    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _star(d, x, y, r, color):
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    d.polygon(pts, fill=color)


def _heart(d, x, y, r, color):
    d.ellipse((x - r, y - r * 0.6, x, y + r * 0.4), fill=color)
    d.ellipse((x, y - r * 0.6, x + r, y + r * 0.4), fill=color)
    d.polygon([(x - r * 0.97, y), (x + r * 0.97, y), (x, y + r * 1.15)], fill=color)


def _note(d, x, y, r, color, lw):
    d.ellipse((x - r * 1.2, y - r * 0.8, x + r * 0.6, y + r * 0.8), fill=color)
    d.line((x + r * 0.5, y, x + r * 0.5, y - r * 4), fill=color, width=lw)
    d.line((x + r * 0.5, y - r * 4, x + r * 2, y - r * 3.2), fill=color, width=lw)


def frames(state: str, body_hex: str | None = None) -> list[Image.Image]:
    n = STATES.get(state, STATES["idle"])[0]
    body = _hex(body_hex) if body_hex else None
    return [frame(state, i, body) for i in range(n)]


def avatar(size: int = 256, body_hex: str | None = None) -> Image.Image:
    """Mặt nhân vật trong khung tròn (dùng cho chat / thông báo)."""
    f = frame("idle", 0, _hex(body_hex) if body_hex else None)
    crop = f.crop((80, 150, 380, 450)).resize((size, size), Image.LANCZOS)
    bg = Image.new("RGBA", (size, size), (236, 235, 252, 255))
    bg.alpha_composite(crop)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(bg, (0, 0), mask.resize((size, size), Image.LANCZOS))
    return out


def app_icon(size: int = 256, accent=(91, 87, 217), star: bool = True) -> Image.Image:
    """Icon app: ô vuông bo góc màu nhấn, chú cá ở giữa."""
    big = size * 4
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    top, bot = _mix(accent, (255, 255, 255), 0.25), _mix(accent, (0, 0, 0), 0.2)
    for y in range(big):  # nền chuyển màu dọc
        d.line((0, y, big, y), fill=_mix(top, bot, y / big))
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 4.6, fill=255)
    bg = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    bg.paste(im, (0, 0), mask)
    fish = frame("idle", 0).resize((int(big * 0.98), int(big * 0.98)), Image.LANCZOS)
    bg.alpha_composite(fish, (int(big * 0.0), int(big * -0.04)))
    if star:   # 3.0 Fishyu Hoshi: ngôi sao (hoshi) nhỏ ở góc
        _hoshi(ImageDraw.Draw(bg), big * 0.80, big * 0.20, big * 0.155)
    return bg.resize((size, size), Image.LANCZOS)


def _hoshi(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float) -> None:
    import math
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=(255, 206, 64), outline=(255, 255, 255), width=max(2, int(r * 0.12)))
