"""Gói giao diện nhân vật (.fishyu) — thay nhân vật, màu sắc và tính cách của trợ lý.

Một gói là file .fishyu (= .zip đổi đuôi) hoặc một thư mục, chứa:

    skin.json          mô tả gói (xem docs/SKIN_FORMAT.md)
    avatar.png         mặt nhân vật (tuỳ chọn)
    icon.png           icon app (tuỳ chọn)
    preview.png        ảnh xem trước (tuỳ chọn)
    idle/00.png …      mỗi trạng thái một thư mục khung hình PNG
    talk/ think/ work/ happy/ sad/ ask/ sleep/ wave/

Mỗi trạng thái cũng có thể là một ảnh spritesheet (lưới khung) hoặc một GIF/WebP động.
Mọi gói dùng chung tên trạng thái, nên đổi nhân vật A sang B chỉ là đổi gói.
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field

from PIL import Image, ImageSequence

import mascot
from config import config_dir

FORMAT = 1
BUILTIN_ID = "fishyu"
STATE_NAMES = ["idle", "talk", "think", "work", "happy", "sad", "ask", "sleep", "wave"]
# trạng thái của nhân vật nổi trên màn hình (chế độ Chill) — đều tuỳ chọn
PET_STATES = ["walk", "climb", "fall", "land", "drag", "type", "sit"]
# trạng thái tương tác (xoa đầu, chọc, cho ăn, chơi…) — đều tuỳ chọn
INTERACT_STATES = ["pat", "poke", "eat", "dance", "cheer", "stretch", "yawn"]
ALL_STATES = STATE_NAMES + PET_STATES + INTERACT_STATES
# thiếu trạng thái thì thử lần lượt các trạng thái thay thế, cuối cùng là idle
FALLBACK = {"walk": ["idle"], "climb": ["walk"], "fall": ["drag"], "land": [], "drag": ["fall"], "type": ["work"],
            "sit": [], "work": [], "sleep": [], "wave": ["happy"],
            "pat": ["happy"], "poke": ["sad"], "eat": ["happy"], "dance": ["happy"], "cheer": ["happy"],
            "stretch": ["idle"], "yawn": ["sleep"]}
STATE_HELP = {
    "idle": "đứng chờ (bắt buộc)",
    "talk": "đang nói / trả lời tin nhắn",
    "think": "đang nghĩ (chờ AI trả lời)",
    "work": "đang làm việc trên máy",
    "happy": "vui — xong việc",
    "sad": "buồn — gặp lỗi / bị kẹt",
    "ask": "đang hỏi bạn",
    "sleep": "ngủ — rảnh lâu",
    "wave": "chào — khi mở app",
    "walk": "đi bộ / chạy theo chuột (vẽ nhân vật quay mặt theo hướng đi)",
    "climb": "leo lên cạnh cửa sổ (vẽ nhân vật bám tường, tường ở phía mặt nhân vật)",
    "fall": "rơi xuống",
    "land": "tiếp đất sau khi rơi (chạy một lần, vd. bắn nước / bụi tung lên)",
    "drag": "bị bạn nhấc lên bằng chuột (lơ lửng, đung đưa)",
    "type": "nhìn xuống bàn phím khi bạn gõ",
    "sit": "ngồi nghỉ",
    "pat": "được xoa đầu (tuỳ chọn)",
    "poke": "bị chọc / giật mình (tuỳ chọn)",
    "eat": "đang ăn khi bạn cho ăn (tuỳ chọn)",
    "dance": "nhảy múa khi chơi cùng / vui (tuỳ chọn)",
    "cheer": "cổ vũ khi bạn xong một lượt tập trung (tuỳ chọn)",
    "stretch": "vươn vai — giờ nghỉ giải lao (tuỳ chọn)",
    "yawn": "ngáp — mệt / khuya (tuỳ chọn)",
}
PERSONA_KEYS = ["name", "pronouns", "personality", "likes", "strengths", "bio", "greeting"]
# câu nói riêng theo tình huống (tuỳ chọn): {u} = tên bạn
LINE_KEYS = {
    "pat": "được xoa đầu", "poke": "bị chọc", "annoyed": "bị chọc liên tục", "feed": "được cho ăn",
    "full": "no rồi mà vẫn bị cho ăn", "hungry": "đói bụng", "play": "được chơi cùng", "idle": "tự nói vu vơ lúc rảnh",
    "greet": "chào khi bạn mở máy", "welcome": "chào khi bạn quay lại", "break": "nhắc nghỉ giải lao",
    "water": "nhắc uống nước", "sleep": "nhắc đi ngủ khi khuya", "focus_start": "bắt đầu lượt tập trung",
    "focus_done": "xong lượt tập trung", "break_done": "hết giờ nghỉ", "task_done": "làm xong việc bạn giao",
}
COLOR_KEYS = {"bg", "surface", "surface2", "hover", "border", "text", "muted", "faint", "accent",
              "accent_hover", "accent_soft", "on_accent", "success", "success_soft", "warning",
              "warning_soft", "danger", "danger_soft", "info", "info_soft", "sidebar", "bubble_me",
              "bubble_me_text", "bubble_ai", "bubble_ai_text", "log_bg"}
ALLOWED_EXT = {".png", ".gif", ".webp", ".jpg", ".jpeg", ".json", ".txt", ".md"}
MAX_FILES = 3000
MAX_BYTES = 300 * 1024 * 1024
MAX_FRAMES = 120
MAX_SIDE = 2048


class SkinError(Exception):
    pass


class SkinExists(SkinError):
    def __init__(self, skin_id: str, name: str):
        super().__init__(f"Đã có gói \"{name}\" ({skin_id})")
        self.skin_id, self.name = skin_id, name


def skins_dir() -> str:
    d = os.path.join(config_dir(), "skins")
    os.makedirs(d, exist_ok=True)
    return d


def _slug(text: str) -> str:
    import apps
    s = re.sub(r"[^a-z0-9]+", "-", apps.normalize(text)).strip("-")
    return s[:40] or "nhan-vat"


def _color(v) -> str | None:
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) else None


@dataclass
class StateSpec:
    kind: str                     # "frames" | "sheet" | "gif" | "builtin"
    src: str = ""
    fps: float = 8
    loop: bool = True
    next: str = "idle"
    columns: int = 1
    rows: int = 1
    count: int = 0
    facing: str = ""              # "" = theo character.facing | "left" | "right" | "front" (không lật)


@dataclass
class Skin:
    id: str
    name: str
    root: str | None              # None = nhân vật có sẵn
    author: str = ""
    version: str = ""
    description: str = ""
    states: dict[str, StateSpec] = field(default_factory=dict)
    theme: dict[str, dict] = field(default_factory=dict)     # {"light": {...}, "dark": {...}}
    theme_default: str = ""
    persona: dict[str, str] = field(default_factory=dict)
    facing: str = "right"          # nhân vật trong ảnh đang quay mặt về phía nào
    avatar: str = ""
    icon: str = ""
    preview: str = ""
    lines: dict[str, list[str]] = field(default_factory=dict)   # câu nói riêng của nhân vật theo tình huống
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def builtin(self) -> bool:
        return self.root is None

    def path(self, rel: str) -> str:
        p = os.path.normpath(os.path.join(self.root or "", rel))
        if self.root and not p.startswith(os.path.normpath(self.root)):
            raise SkinError(f"đường dẫn ra ngoài gói: {rel}")
        return p

    def spec(self, state: str) -> tuple[str, StateSpec]:
        """Trạng thái thực sự dùng (thiếu thì thử trạng thái thay thế, cuối cùng là idle)."""
        if state in self.states:
            return state, self.states[state]
        for alt in FALLBACK.get(state, []):
            if alt in self.states:
                return alt, self.states[alt]
        return "idle", self.states["idle"]

    def frames(self, state: str) -> tuple[list[Image.Image], StateSpec]:
        name, spec = self.spec(state)
        if name not in self._cache:
            self._cache[name] = self._load(name, spec)
        return self._cache[name], spec

    def _load(self, name: str, spec: StateSpec) -> list[Image.Image]:
        if spec.kind == "builtin":
            return mascot.frames(name)
        out: list[Image.Image] = []
        if spec.kind == "frames":
            pattern = spec.src if any(c in spec.src for c in "*?[") else os.path.join(spec.src, "*.png")
            files = sorted(glob.glob(self.path(pattern)), key=_natural)
            for f in files[:MAX_FRAMES]:
                out.append(_open(f))
        elif spec.kind == "sheet":
            sheet = _open(self.path(spec.src))
            cols, rows = max(1, spec.columns), max(1, spec.rows)
            fw, fh = sheet.width // cols, sheet.height // rows
            total = spec.count or cols * rows
            for k in range(min(total, MAX_FRAMES)):
                c, r = k % cols, k // cols
                out.append(sheet.crop((c * fw, r * fh, (c + 1) * fw, (r + 1) * fh)))
        elif spec.kind == "gif":
            with Image.open(self.path(spec.src)) as g:
                for fr in ImageSequence.Iterator(g):
                    out.append(fr.convert("RGBA"))
                    if len(out) >= MAX_FRAMES:
                        break
        if not out:
            raise SkinError(f"trạng thái \"{name}\" không có khung hình nào ({spec.src})")
        return out

    def avatar_image(self, size: int) -> Image.Image:
        key = ("avatar", size)
        if key not in self._cache:
            if self.avatar and not self.builtin and os.path.isfile(self.path(self.avatar)):
                im = _open(self.path(self.avatar))
                im = _fit(im, size, size)
                self._cache[key] = _round(im)
            elif self.builtin:
                self._cache[key] = mascot.avatar(size)
            else:
                im = self.frames("idle")[0][0]
                self._cache[key] = _round(_fit(im.crop(im.getbbox() or (0, 0, im.width, im.height)), size, size,
                                               bg=(224, 240, 252, 255)))
        return self._cache[key]

    def icon_image(self, size: int = 256) -> Image.Image:
        if self.icon and not self.builtin and os.path.isfile(self.path(self.icon)):
            return _fit(_open(self.path(self.icon)), size, size)
        if self.builtin:
            return mascot.app_icon(size)
        return self.avatar_image(size)

    def preview_image(self, height: int) -> Image.Image:
        if self.preview and not self.builtin and os.path.isfile(self.path(self.preview)):
            return _fit(_open(self.path(self.preview)), height * 2, height)
        return scale_frame(self.frames("idle")[0][0], height)


def _natural(s: str):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", s)]


def _open(path: str) -> Image.Image:
    with Image.open(path) as im:
        if max(im.size) > MAX_SIDE:
            raise SkinError(f"ảnh quá lớn (>{MAX_SIDE}px): {os.path.basename(path)}")
        return im.convert("RGBA")


def _fit(im: Image.Image, w: int, h: int, bg=(0, 0, 0, 0)) -> Image.Image:
    im = im.copy()
    im.thumbnail((w, h), Image.LANCZOS)
    out = Image.new("RGBA", (w, h), bg)
    out.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
    return out


def _round(im: Image.Image) -> Image.Image:
    from PIL import ImageDraw
    s = im.width
    mask = Image.new("L", (s * 4, s * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, s * 4 - 1, s * 4 - 1), fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0), mask.resize(im.size, Image.LANCZOS))
    return out


def scale_frame(im: Image.Image, height: int) -> Image.Image:
    w = max(1, round(im.width * height / im.height))
    return im.resize((w, height), Image.LANCZOS)


# --------------------------------------------------------------------------- đọc skin.json
def builtin() -> Skin:
    return Skin(id=BUILTIN_ID, name="Fishyu", root=None, author="Fishyu", version="1",
                description="Chú cá voi nhỏ chăm chỉ — nhân vật có sẵn.",
                states={n: StateSpec("builtin", fps=mascot.STATES[n][1]) for n in ALL_STATES},
                facing=mascot.FACING,
                persona={"name": "Fishyu", "personality": "Vui vẻ, chăm chỉ, hơi tinh nghịch, luôn động viên.",
                         "likes": "Bơi lội, trà sữa trân châu, sắp xếp mọi thứ gọn gàng",
                         "strengths": "Làm việc tỉ mỉ, nhớ lâu, giải thích dễ hiểu"})


def parse_manifest(root: str) -> Skin:
    mf = os.path.join(root, "skin.json")
    try:
        with open(mf, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise SkinError("Không thấy skin.json trong gói") from None
    except ValueError as e:
        raise SkinError(f"skin.json bị lỗi cú pháp: {e}") from None
    if not isinstance(data, dict):
        raise SkinError("skin.json phải là một đối tượng JSON")
    fmt = int(data.get("format", 1) or 1)
    if fmt > FORMAT:
        raise SkinError(f"Gói dùng định dạng {fmt}, bản app này chỉ đọc tới {FORMAT} — hãy cập nhật app")
    name = str(data.get("name") or "").strip() or os.path.basename(root)
    skin = Skin(id=_slug(str(data.get("id") or name)), name=name[:60], root=root,
                author=str(data.get("author") or "")[:60], version=str(data.get("version") or "")[:20],
                description=str(data.get("description") or "")[:300],
                avatar=str(data.get("avatar") or ("avatar.png" if os.path.isfile(os.path.join(root, "avatar.png")) else "")),
                icon=str(data.get("icon") or ("icon.png" if os.path.isfile(os.path.join(root, "icon.png")) else "")),
                preview=str(data.get("preview") or ("preview.png" if os.path.isfile(os.path.join(root, "preview.png")) else "")))

    ch = data.get("character") if isinstance(data.get("character"), dict) else {}
    states_raw = ch.get("states") if isinstance(ch.get("states"), dict) else {}
    default_fps = float(ch.get("fps") or 8)
    if str(ch.get("facing", "")).lower() in ("left", "right"):
        skin.facing = str(ch["facing"]).lower()
    for st in ALL_STATES:  # thư mục trùng tên trạng thái được nhận tự động
        if st not in states_raw and os.path.isdir(os.path.join(root, st)):
            states_raw[st] = {"frames": st}
    for st, v in states_raw.items():
        st = str(st).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", st):
            continue
        if isinstance(v, str):
            v = {"frames": v}
        if not isinstance(v, dict):
            continue
        if v.get("sheet"):
            spec = StateSpec("sheet", str(v["sheet"]), columns=int(v.get("columns") or 1),
                             rows=int(v.get("rows") or 1), count=int(v.get("count") or 0))
        elif v.get("gif"):
            spec = StateSpec("gif", str(v["gif"]))
        elif v.get("frames"):
            spec = StateSpec("frames", str(v["frames"]))
        else:
            continue
        spec.fps = max(1.0, min(60.0, float(v.get("fps") or default_fps)))
        spec.loop = bool(v.get("loop", True))
        nxt = str(v.get("next") or "idle").lower()
        spec.next = nxt if nxt in ALL_STATES else "idle"
        fc = str(v.get("facing") or "").lower()
        spec.facing = fc if fc in ("left", "right", "front") else ""
        skin.path(spec.src.split("*")[0] or ".")  # chặn đường dẫn ra ngoài gói
        skin.states[st] = spec
    if "idle" not in skin.states:
        raise SkinError("Gói phải có trạng thái \"idle\" (thư mục idle/ chứa các khung PNG)")

    th = data.get("theme") if isinstance(data.get("theme"), dict) else {}
    shared = {k: c for k, v in (th.get("colors") or {}).items() if k in COLOR_KEYS and (c := _color(v))}
    for mode in ("light", "dark"):
        own = {k: c for k, v in (th.get(mode) or {}).items() if k in COLOR_KEYS and (c := _color(v))}
        if shared or own:
            skin.theme[mode] = {**shared, **own}
    if th.get("default") in ("light", "dark"):
        skin.theme_default = th["default"]

    pers = data.get("persona") if isinstance(data.get("persona"), dict) else {}
    skin.persona = {k: str(pers[k]).strip()[:600] for k in PERSONA_KEYS if str(pers.get(k) or "").strip()}

    lines = data.get("lines") if isinstance(data.get("lines"), dict) else {}
    for key, vals in lines.items():
        if key in LINE_KEYS:
            vals = [vals] if isinstance(vals, str) else vals
            if isinstance(vals, list):
                clean = [str(v).strip()[:200] for v in vals[:30] if str(v or "").strip()]
                if clean:
                    skin.lines[key] = clean
    return skin


def validate(skin: Skin) -> list[str]:
    """Nạp thử mọi trạng thái. Trả về danh sách cảnh báo (lỗi nặng thì ném SkinError)."""
    warnings = []
    skin.frames("idle")
    sizes = set()
    for st in list(skin.states):
        try:
            frs, _ = skin.frames(st)
            sizes.add(frs[0].size)
        except (SkinError, OSError, ValueError) as e:
            if st == "idle":
                raise SkinError(str(e)) from None
            warnings.append(f"Bỏ qua trạng thái \"{st}\": {e}")
            skin.states.pop(st, None)
    if len(sizes) > 1:
        warnings.append("Các trạng thái có kích thước khung khác nhau — nhân vật có thể bị nhảy vị trí khi đổi trạng thái.")
    missing = [s for s in STATE_NAMES if s not in skin.states]
    if missing:
        warnings.append("Chưa có: " + ", ".join(missing) + " — tạm dùng \"idle\".")
    pet_missing = [s for s in PET_STATES if s not in skin.states]
    if pet_missing and len(pet_missing) < len(PET_STATES):
        warnings.append("Nhân vật nổi chưa có: " + ", ".join(pet_missing) + " — tạm dùng trạng thái gần giống.")
    return warnings


# --------------------------------------------------------------------------- quản lý gói đã cài
def list_skins() -> list[Skin]:
    out = [builtin()]
    for d in sorted(os.listdir(skins_dir())):
        root = os.path.join(skins_dir(), d)
        if os.path.isdir(root) and os.path.isfile(os.path.join(root, "skin.json")):
            try:
                s = parse_manifest(root)
                s.id = d
                out.append(s)
            except SkinError:
                continue
    return out


def get(skin_id: str) -> Skin:
    if skin_id and skin_id != BUILTIN_ID:
        root = os.path.join(skins_dir(), skin_id)
        if os.path.isfile(os.path.join(root, "skin.json")):
            try:
                s = parse_manifest(root)
                s.id = skin_id
                return s
            except SkinError:
                pass
    return builtin()


def _safe_extract(zip_path: str, dest: str) -> None:
    with zipfile.ZipFile(zip_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            raise SkinError(f"Gói có quá nhiều file (>{MAX_FILES})")
        if sum(i.file_size for i in infos) > MAX_BYTES:
            raise SkinError("Gói quá lớn khi giải nén (>300 MB)")
        base = os.path.realpath(dest)
        for i in infos:
            name = i.filename.replace("\\", "/")
            if name.startswith("/") or re.match(r"^[a-zA-Z]:", name) or ".." in name.split("/"):
                raise SkinError(f"Đường dẫn không an toàn trong gói: {i.filename}")
            if "__MACOSX" in name or os.path.basename(name).startswith("."):
                continue
            if os.path.splitext(name)[1].lower() not in ALLOWED_EXT:
                continue  # bỏ qua file lạ (exe, script…) — gói chỉ cần ảnh và json
            target = os.path.realpath(os.path.join(dest, name))
            if not target.startswith(base + os.sep):
                raise SkinError(f"Đường dẫn không an toàn trong gói: {i.filename}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def _find_root(folder: str) -> str:
    """skin.json nằm ngay gốc, hoặc trong một thư mục con duy nhất (khi nén cả thư mục)."""
    if os.path.isfile(os.path.join(folder, "skin.json")):
        return folder
    subs = [os.path.join(folder, d) for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d))
            and d != "__MACOSX"]
    for s in subs:
        if os.path.isfile(os.path.join(s, "skin.json")):
            return s
    # không có skin.json nhưng có thư mục idle/ → coi như gói tối giản
    for cand in [folder] + subs:
        if os.path.isdir(os.path.join(cand, "idle")):
            return cand
    raise SkinError("Không thấy skin.json (hoặc thư mục idle/) trong gói")


def inspect(path: str) -> tuple[Skin, list[str], str]:
    """Đọc thử gói (file .fishyu/.zip hoặc thư mục). Trả (skin, cảnh báo, thư mục tạm cần dọn)."""
    tmp = tempfile.mkdtemp(prefix="fishyu-skin-")
    try:
        if os.path.isdir(path):
            src = _find_root(path)
            work = os.path.join(tmp, "pack")
            shutil.copytree(src, work, ignore=lambda d, names: [
                n for n in names if os.path.isfile(os.path.join(d, n))
                and os.path.splitext(n)[1].lower() not in ALLOWED_EXT])
        else:
            if not zipfile.is_zipfile(path):
                raise SkinError("File không phải gói .fishyu / .zip hợp lệ")
            _safe_extract(path, tmp)
            work = _find_root(tmp)
        if not os.path.isfile(os.path.join(work, "skin.json")):
            with open(os.path.join(work, "skin.json"), "w", encoding="utf-8") as f:
                json.dump({"format": FORMAT, "name": os.path.splitext(os.path.basename(path.rstrip("/\\")))[0]}, f)
        skin = parse_manifest(work)
        warnings = validate(skin)
        return skin, warnings, tmp
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def install(path: str, overwrite: bool = False) -> tuple[Skin, list[str]]:
    skin, warnings, tmp = inspect(path)
    try:
        if skin.id == BUILTIN_ID:
            skin.id = BUILTIN_ID + "-2"
        dest = os.path.join(skins_dir(), skin.id)
        if os.path.exists(dest):
            if not overwrite:
                raise SkinExists(skin.id, skin.name)
            shutil.rmtree(dest)
        shutil.copytree(skin.root, dest)
        final = get(skin.id)
        return final, warnings
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def remove(skin_id: str) -> None:
    if skin_id == BUILTIN_ID:
        raise SkinError("Không xoá được nhân vật có sẵn")
    shutil.rmtree(os.path.join(skins_dir(), skin_id), ignore_errors=True)


# --------------------------------------------------------------------------- gói mẫu
TEMPLATE_README = """# Gói nhân vật mẫu cho Fishyu

Thư mục này là một gói giao diện hoàn chỉnh (đang dùng nhân vật cá voi Fishyu). Vẽ nhân vật của bạn đè lên
các ảnh, giữ nguyên tên thư mục và tên file, rồi trong app vào **Giao diện → Thêm từ thư mục** và chọn thư mục này.
Muốn chia sẻ cho người khác: nén cả thư mục thành .zip rồi đổi đuôi thành **.fishyu**.

## Quy tắc vẽ
- Mỗi khung là ảnh **PNG nền trong suốt, 512×512 px** (có thể dùng 1024×1024 nếu muốn nét hơn, nhưng mọi khung phải
  cùng kích thước).
- Nhân vật đứng giữa, **chân/đáy sát mép dưới**, giữ cùng vị trí ở mọi khung và mọi trạng thái — nhờ vậy đổi
  trạng thái hay đổi nhân vật không bị nhảy.
- Mỗi trạng thái 6–16 khung, đặt tên 00.png, 01.png, … theo thứ tự. Khung cuối nên nối mượt về khung đầu.
- Thiếu trạng thái nào thì app tự dùng `idle`. Không muốn dùng trạng thái nào thì xoá thư mục của nó.

## Các trạng thái
{states}

Sáu trạng thái cuối (walk, climb, fall, drag, type, sit) dành cho **nhân vật nổi trên màn hình** ở chế độ Chill.
Chúng tuỳ chọn: thiếu thì app dùng trạng thái gần giống (walk → idle, climb → walk, type → work…).

## Hướng mặt
`character.facing` trong skin.json cho biết nhân vật trong ảnh đang **quay mặt về phía nào** (`"left"` hoặc
`"right"`). Chỉ cần vẽ một hướng — khi đi về phía ngược lại app tự lật ảnh. Cá voi mẫu quay sang trái
(`"facing": "left"`); nếu nhân vật của bạn quay sang phải thì sửa thành `"right"`.
Trạng thái `climb`: vẽ nhân vật bám vào bức tường nằm **ở phía mặt nhân vật** đang quay tới.

## skin.json
- `name`, `author`, `description`: hiện trong mục Giao diện.
- `character.states.<trạng thái>.fps`: tốc độ khung hình. `loop: false` + `next: "idle"` để chạy một lần rồi về idle.
- Thay thư mục khung bằng **spritesheet**: `"talk": {{"sheet": "talk.png", "columns": 6, "rows": 1, "fps": 10}}`
  hoặc **GIF/WebP động**: `"think": {{"gif": "think.gif"}}`.
- `theme.light` / `theme.dark`: đổi màu giao diện (mã màu #rrggbb). Khoá hay dùng: `accent` (màu nhấn),
  `accent_soft`, `bubble_me` (bong bóng tin của bạn), `bubble_ai`, `bg`, `surface`, `sidebar`.
- `persona`: tính cách đi kèm nhân vật (tên, xưng hô, tính cách, sở thích, sở trường, tiểu sử, lời chào).
- `avatar.png` (256×256): mặt nhân vật cho khung chat và thông báo. `icon.png` (256×256): icon app.

## Mẹo với Figma
Mỗi khung là một Frame 512×512, nền trong suốt, đặt tên layer kiểu `idle/00`, `idle/01`, `talk/00`…
Chọn tất cả → Export PNG 1x: Figma tự tạo đúng các thư mục như trên.
"""


def export_template(dest_parent: str, name: str = "Nhân vật của tôi") -> str:
    """Ghi một gói mẫu đầy đủ (khung hình nhân vật có sẵn + skin.json + hướng dẫn) để vẽ đè."""
    folder = os.path.join(dest_parent, "Fishyu-goi-mau")
    k = 2
    while os.path.exists(folder):
        folder = os.path.join(dest_parent, f"Fishyu-goi-mau-{k}")
        k += 1
    os.makedirs(folder)
    states = {}
    for st in ALL_STATES:
        n, fps, loop = mascot.STATES[st]
        os.makedirs(os.path.join(folder, st))
        for i, fr in enumerate(mascot.frames(st)):
            fr.save(os.path.join(folder, st, f"{i:02d}.png"))
        states[st] = {"frames": st, "fps": fps, "loop": loop}
    mascot.avatar(256).save(os.path.join(folder, "avatar.png"))
    mascot.app_icon(256).save(os.path.join(folder, "icon.png"))
    manifest = {
        "format": FORMAT,
        "id": _slug(name),
        "name": name,
        "author": "",
        "version": "1.0",
        "description": "Mô tả ngắn về nhân vật",
        "avatar": "avatar.png",
        "icon": "icon.png",
        "character": {"size": [512, 512], "anchor": "bottom", "facing": mascot.FACING, "states": states},
        "theme": {
            "default": "light",
            "light": {"accent": "#0e74c4", "accent_soft": "#e2f0fb", "bubble_me": "#0e74c4"},
            "dark": {"accent": "#4db1f2", "accent_soft": "#12304a", "bubble_me": "#1f86d1"},
        },
        "persona": {
            "name": name,
            "pronouns": "mình - bạn",
            "personality": "Tính cách, cách nói chuyện của nhân vật",
            "likes": "Thích ăn gì, thích làm gì",
            "strengths": "Sở trường",
            "bio": "Tiểu sử ngắn",
            "greeting": "Chào bạn! Hôm nay mình giúp gì được nè?",
        },
    }
    with open(os.path.join(folder, "skin.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(folder, "HUONG_DAN.md"), "w", encoding="utf-8") as f:
        f.write(TEMPLATE_README.format(states="\n".join(f"- `{s}/` — {STATE_HELP[s]}" for s in ALL_STATES)))
    _guide().save(os.path.join(folder, "khung_can_chinh.png"))
    return folder


def _guide() -> Image.Image:
    """Ảnh 512×512 nền trong suốt có đường căn: mép đất, đường giữa, vùng an toàn — đặt làm lớp dưới
    cùng trong Figma/Photoshop để mọi khung vẽ cùng vị trí."""
    from PIL import ImageDraw
    im = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((24, 24, 487, 495), outline=(14, 116, 196, 120), width=2)           # vùng an toàn
    d.line((256, 0, 256, 511), fill=(14, 116, 196, 110), width=1)                    # trục giữa
    d.line((0, 496, 511, 496), fill=(230, 80, 120, 200), width=3)                   # mặt đất (chân chạm đây)
    d.ellipse((246, 486, 266, 506), outline=(230, 80, 120, 220), width=3)           # điểm neo chân
    d.text((30, 470), "chan cham duong do", fill=(230, 80, 120, 220))
    d.text((262, 30), "truc giua", fill=(14, 116, 196, 200))
    return im


def pack(folder: str, out_path: str) -> str:
    """Nén một thư mục gói thành file .fishyu."""
    root = _find_root(folder)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _dirs, files in os.walk(root):
            for fn in files:
                if os.path.splitext(fn)[1].lower() in ALLOWED_EXT:
                    full = os.path.join(d, fn)
                    z.write(full, os.path.relpath(full, root))
    return out_path
