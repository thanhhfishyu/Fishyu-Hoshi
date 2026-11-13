"""Kiểm tra AI bấm có chuẩn không — tìm ra vì sao bấm lệch.

Hai phần:
1. Đường đi của máy (không cần AI): ảnh chụp có đúng chỗ không, chuột có tới đúng pixel không. Lệch ở đây là do
   Windows (phóng to màn hình 125/150%, nhiều màn hình khác tỉ lệ…), không phải do AI.
2. Model AI: cho xem vài hình tròn có chữ, hỏi tâm ở đâu, đo lệch bao nhiêu pixel. Đồng thời đoán model có
   "viết toạ độ kiểu khác" không — đảo [y, x] hay đếm theo pixel của ảnh thay vì thang 0–1000 — nếu có thì app tự
   đổi lại cho model đó từ giờ.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from actions import convert_coords

LABELS = "ABCD"
COLORS = {"A": (220, 50, 60), "B": (40, 160, 80), "C": (40, 100, 220), "D": (235, 140, 20)}
RADIUS = 16

SYSTEM = ("You locate things on screenshots. Reply with JSON only, exactly {\"x\": <number>, \"y\": <number>}.\n"
          "- Coordinates: x and y are numbers from 0 to 1000, normalized to the screenshot width and height "
          "((0,0) = top-left, (1000,1000) = bottom-right). Aim at the center of the target.")


def user_text(label: str, size: tuple[int, int]) -> str:
    return (f"Screenshot size: {size[0]}x{size[1]} px. Find the filled circle with the letter \"{label}\" inside "
            f"it. Reply with the coordinates of its center as JSON {{\"x\": ..., \"y\": ...}}.")


@dataclass
class Target:
    label: str
    x: int          # tâm, pixel trong khung kiểm tra
    y: int
    r: int = RADIUS


def layout(w: int, h: int, rng: random.Random | None = None, n: int = 4) -> list[Target]:
    """Đặt n hình tròn ngẫu nhiên, không chồng nhau, cách mép."""
    rng = rng or random.Random()
    out: list[Target] = []
    tries = 0
    while len(out) < n and tries < 2000:
        tries += 1
        x = rng.randint(RADIUS * 3, w - RADIUS * 3)
        y = rng.randint(RADIUS * 3, h - RADIUS * 3)
        if all(math.hypot(x - t.x, y - t.y) > RADIUS * 6 for t in out):
            out.append(Target(LABELS[len(out)], x, y))
    return out


def parse_point(data) -> tuple[float, float]:
    """{"x":..,"y":..} (hoặc vài kiểu hay gặp: {"point": [x, y]}, [x, y]) → (x, y) đúng như model viết."""
    if isinstance(data, dict):
        if "x" in data and "y" in data:
            return float(data["x"]), float(data["y"])
        for k in ("point", "center", "coordinates"):
            v = data.get(k)
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                return float(v[0]), float(v[1])
            if isinstance(v, dict):
                return parse_point(v)
    if isinstance(data, (list, tuple)) and len(data) >= 2:
        return float(data[0]), float(data[1])
    raise ValueError(f"không đọc được toạ độ từ: {str(data)[:120]}")


@dataclass
class Sample:
    label: str
    target: tuple[float, float]       # tâm thật, thang 0–1000
    got: tuple[float, float]          # model trả về (chưa đổi)


@dataclass
class Report:
    mode: str = "normal"              # cách viết toạ độ phù hợp nhất
    errors: dict = field(default_factory=dict)   # mode → lệch trung bình (pixel màn hình)
    hits: int = 0                     # số lần trúng hình (theo mode đã chọn)
    total: int = 0
    mean_px: float = 0.0
    verdict: str = ""
    advice: str = ""


def _err_px(sample: Sample, mode: str, image_size, region_size) -> float:
    x, y = convert_coords(*sample.got, mode, image_size)
    tx, ty = sample.target
    w, h = region_size
    return math.hypot((x - tx) / 1000 * w, (y - ty) / 1000 * h)


def analyze(samples: list[Sample], image_size: tuple[int, int], region_size: tuple[int, int],
            radius: float = RADIUS) -> Report:
    rep = Report(total=len(samples))
    if not samples:
        rep.verdict = "Chưa có kết quả"
        return rep
    for mode in ("normal", "swap", "pixels"):
        errs = [_err_px(s, mode, image_size, region_size) for s in samples]
        rep.errors[mode] = sum(errs) / len(errs)
    normal = rep.errors["normal"]
    alt = min(("swap", "pixels"), key=lambda m: rep.errors[m])
    # chỉ đổi cách hiểu toạ độ khi bằng chứng rõ: tốt hơn hẳn và tự nó đủ chuẩn
    if rep.errors[alt] < normal * 0.5 and rep.errors[alt] < 45 and len(samples) >= 2:
        rep.mode = alt
    rep.mean_px = rep.errors[rep.mode]
    rep.hits = sum(_err_px(s, rep.mode, image_size, region_size) <= radius for s in samples)
    m = rep.mean_px
    if m <= 10:
        rep.verdict = "Rất chuẩn"
    elif m <= 22:
        rep.verdict = "Khá chuẩn — nút nhỏ thỉnh thoảng có thể trượt"
    elif m <= 45:
        rep.verdict = "Lệch nhiều — nút / ô nhỏ hay bị bấm trượt"
    else:
        rep.verdict = "Rất lệch — model này không hợp để bấm trên màn hình"
    tips = []
    if rep.mode == "swap":
        tips.append("Model này viết toạ độ ngược [y, x] — app sẽ tự đảo lại cho model này.")
    elif rep.mode == "pixels":
        tips.append("Model này đếm theo pixel của ảnh thay vì thang 0–1000 — app sẽ tự đổi lại cho model này.")
    if m > 22:
        tips.append("Thử: bật \"Vẽ lưới toạ độ lên ảnh\" (Cài đặt → Khi làm việc), chọn ảnh gửi AI rộng 1600, "
                    "chọn vùng làm việc nhỏ hơn, hoặc đổi sang model mạnh hơn về nhìn ảnh.")
    rep.advice = " ".join(tips)
    return rep


def pipeline_offset(img, color: tuple[int, int, int], expect: tuple[float, float], tol: int = 40):
    """Tìm tâm vùng có đúng màu `color` trong ảnh chụp; trả về (dx, dy) so với chỗ mong đợi, None nếu không thấy."""
    px = img.convert("RGB").load()
    w, h = img.size
    sx = sy = n = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            r, g, b = px[x, y]
            if abs(r - color[0]) + abs(g - color[1]) + abs(b - color[2]) <= tol:
                sx += x
                sy += y
                n += 1
    if n < 8:
        return None
    return sx / n - expect[0], sy / n - expect[1]
