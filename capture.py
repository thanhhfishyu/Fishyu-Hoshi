"""Chụp đúng vùng đã chọn, thu nhỏ ảnh để tiết kiệm token, đo thay đổi màn hình."""
from __future__ import annotations

import io

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat


def grab(region) -> Image.Image:
    import mss  # import trễ để test được phần còn lại trên máy không có màn hình

    left, top, w, h = region
    with mss.mss() as sct:
        shot = sct.grab({"left": int(left), "top": int(top), "width": int(w), "height": int(h)})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def prepare(img: Image.Image, max_width: int = 1280, grid: bool = False) -> bytes:
    """Trả về JPEG gửi cho model. Toạ độ model trả về là 0-1000 nên không cần hệ số scale."""
    return prepare_ex(img, max_width, grid)[0]


# loại phần tử giao diện được đánh số lên ảnh (ô bảng tính, chữ thuần… quá nhiều, chỉ nằm trong danh sách)
TAG_KINDS = {"Button", "Edit", "CheckBox", "Radio", "ComboBox", "ListItem", "MenuItem", "Tab", "Link", "TreeItem",
             "Slider", "Spinner"}
MARK_COLOR = (235, 30, 60)
TAG_BG = (255, 214, 0)


def prepare_ex(img: Image.Image, max_width: int = 1280, grid: bool = False, marks=None, tags=None
               ) -> tuple[bytes, tuple[int, int]]:
    """Như prepare, thêm:
    marks: [(nhãn, x, y)] — chỗ vừa bấm / kéo (pixel trong ảnh gốc), vẽ vòng đỏ để AI thấy mình bấm trúng đâu.
    tags:  [(id, (x1, y1, x2, y2))] — khung phần tử giao diện (pixel trong ảnh gốc), vẽ số id nhỏ ở góc.
    Trả về (JPEG, (rộng, cao) của ảnh gửi đi)."""
    im = img
    k = 1.0
    if im.width > max_width:
        k = max_width / im.width
        im = im.resize((max_width, round(im.height * k)), Image.LANCZOS)
    if grid:
        im = draw_grid(im)
    if tags:
        im = draw_tags(im, [(i, tuple(round(v * k) for v in box)) for i, box in tags])
    if marks:
        im = draw_marks(im, [(lab, round(x * k), round(y * k)) for lab, x, y in marks])
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=88)
    return buf.getvalue(), im.size


def _font():
    try:
        return ImageFont.load_default(size=11)
    except TypeError:            # Pillow cũ
        return ImageFont.load_default()


def draw_marks(img: Image.Image, marks) -> Image.Image:
    im = img.convert("RGB")
    d = ImageDraw.Draw(im)
    f = _font()
    for lab, x, y in marks:
        r = 9
        d.ellipse([x - r, y - r, x + r, y + r], outline=MARK_COLOR, width=2)
        d.line([(x - 3, y), (x + 3, y)], fill=MARK_COLOR, width=1)
        d.line([(x, y - 3), (x, y + 3)], fill=MARK_COLOR, width=1)
        tx, ty = x + r + 2, y - r - 2
        tw = d.textlength(str(lab), font=f) if hasattr(d, "textlength") else 6 * len(str(lab))
        d.rectangle([tx - 1, ty - 1, tx + tw + 2, ty + 12], fill=MARK_COLOR)
        d.text((tx, ty), str(lab), fill=(255, 255, 255), font=f)
    return im


def draw_tags(img: Image.Image, tags) -> Image.Image:
    im = img.convert("RGBA")
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    f = _font()
    taken: list[tuple[int, int, int, int]] = []
    for i, (x1, y1, x2, y2) in tags:
        d.rectangle([x1, y1, x2, y2], outline=TAG_BG + (150,), width=1)
        label = str(i)
        tw = int(d.textlength(label, font=f)) if hasattr(d, "textlength") else 6 * len(label)
        box = [x1, y1, x1 + tw + 3, y1 + 12]
        if any(not (box[2] < a[0] or box[0] > a[2] or box[3] < a[1] or box[1] > a[3]) for a in taken):
            box = [x2 - tw - 3, y1, x2, y1 + 12]        # trùng nhãn khác → đặt ở góc phải
        taken.append(tuple(box))
        d.rectangle(box, fill=TAG_BG + (225,))
        d.text((box[0] + 2, box[1]), label, fill=(0, 0, 0, 255), font=f)
    return Image.alpha_composite(im, over).convert("RGB")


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


def diff_pixels(a: Image.Image, b: Image.Image, level: int = 28) -> int:
    """Số điểm ảnh khác nhau rõ giữa hai ảnh cùng cỡ."""
    if a.size != b.size:
        return a.width * a.height
    d = ImageChops.difference(a.convert("L"), b.convert("L")).point(lambda v: 255 if v > level else 0)
    return int(ImageStat.Stat(d).sum[0] / 255)
