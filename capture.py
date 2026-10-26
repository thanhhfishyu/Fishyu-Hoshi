"""Chụp đúng vùng đã chọn, thu nhỏ ảnh để tiết kiệm token, đo thay đổi màn hình."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw, ImageChops, ImageStat


def grab(region) -> Image.Image:
    import mss  # import trễ để test được phần còn lại trên máy không có màn hình

    left, top, w, h = region
    with mss.mss() as sct:
        shot = sct.grab({"left": int(left), "top": int(top), "width": int(w), "height": int(h)})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def prepare(img: Image.Image, max_width: int = 1280, grid: bool = False) -> bytes:
    """Trả về JPEG gửi cho model. Toạ độ model trả về là 0-1000 nên không cần hệ số scale."""
    im = img
    if im.width > max_width:
        h = round(im.height * max_width / im.width)
        im = im.resize((max_width, h), Image.LANCZOS)
    if grid:
        im = draw_grid(im)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def draw_grid(img: Image.Image) -> Image.Image:
    """Vẽ lưới mờ mỗi 100 đơn vị (thang 0-1000) để model yếu ước lượng toạ độ tốt hơn."""
    im = img.convert("RGBA")
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    w, h = im.size
    for i in range(1, 10):
        x = round(w * i / 10)
        y = round(h * i / 10)
        d.line([(x, 0), (x, h)], fill=(255, 0, 255, 70), width=1)
        d.line([(0, y), (w, y)], fill=(255, 0, 255, 70), width=1)
        d.text((x + 2, 2), str(i * 100), fill=(255, 0, 255, 200))
        d.text((2, y + 2), str(i * 100), fill=(255, 0, 255, 200))
    return Image.alpha_composite(im, overlay).convert("RGB")


def thumb(img: Image.Image) -> Image.Image:
    return img.convert("L").resize((320, 320))


def changed(prev: Image.Image | None, cur: Image.Image, min_pixels: int = 6) -> bool:
    """True nếu màn hình thay đổi, kể cả thay đổi nhỏ cục bộ (vd. thả 1 từ vào chỗ trống).
    Đếm số điểm ảnh khác biệt rõ thay vì lấy trung bình toàn ảnh (trung bình bỏ sót thay đổi nhỏ)."""
    if prev is None:
        return True
    diff = ImageChops.difference(prev, cur).point(lambda v: 255 if v > 28 else 0)
    return ImageStat.Stat(diff).sum[0] / 255 >= min_pixels
