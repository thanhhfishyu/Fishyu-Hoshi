"""Tính nhịp gõ phím giống người thật (không phụ thuộc hệ điều hành)."""
from __future__ import annotations

import random


def char_delays(text: str, wpm_min: int = 35, wpm_max: int = 55,
                rng: random.Random | None = None) -> list[float]:
    """Trả về độ trễ (giây) TRƯỚC mỗi ký tự.

    - Tốc độ nền chọn ngẫu nhiên trong [wpm_min, wpm_max] (1 từ = 5 ký tự).
    - Mỗi phím dao động ngẫu nhiên (phân phối log-normal, như người gõ thật).
    - Dừng lâu hơn sau dấu câu, xuống dòng, và thỉnh thoảng "ngập ngừng" giữa các từ.
    - Tốc độ trôi nhẹ theo thời gian (lúc nhanh lúc chậm).
    """
    rng = rng or random.Random()
    lo, hi = sorted((max(5, wpm_min), max(5, wpm_max)))
    wpm = rng.uniform(lo, hi)
    out: list[float] = []
    prev = ""
    for ch in text:
        base = 60.0 / (wpm * 5)
        d = base * rng.lognormvariate(0, 0.35)
        if prev in ".!?":
            d += rng.uniform(0.35, 0.9)
        elif prev in ",;:":
            d += rng.uniform(0.12, 0.35)
        elif prev == "\n":
            d += rng.uniform(0.6, 1.6)
        elif prev == " " and rng.random() < 0.03:
            d += rng.uniform(0.8, 2.2)          # ngập ngừng nghĩ từ tiếp theo
        if ch.isupper() and prev != ch:
            d += rng.uniform(0.03, 0.1)          # với tay giữ Shift
        out.append(max(0.025, d))
        prev = ch
        wpm = min(hi * 1.15, max(lo * 0.85, wpm + rng.uniform(-0.6, 0.6)))
    return out
