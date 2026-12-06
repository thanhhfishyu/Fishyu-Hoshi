"""Lưu / đọc cấu hình của app (file JSON trong %APPDATA%\\AutoStudy).

Thư mục vẫn tên "AutoStudy" để bản 2.x đọc lại được cấu hình, API key và vùng đã chọn của bản 1.x.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields

APP_NAME = "AutoStudy"          # tên thư mục dữ liệu — giữ nguyên để tương thích bản cũ
APP_TITLE = "Fishyu Hoshi"      # tên app (3.0: Fishyu-ED → Fishyu Hoshi)
ASSISTANT_DEFAULT = "Fishyu"    # tên mặc định của nhân vật trợ lý (bạn đổi được ở Cài đặt)
EXE_NAME = "FishyuHoshi.exe"
APP_VERSION = "3.3.0"
REPO = "thanhhfishyu/Fishyu-Hoshi"

GEMINI_MODELS = [
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
]

OPENAI_PRESETS = {
    "CKEY.VN": "https://api.xah.io/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "OpenAI": "https://api.openai.com/v1",
}


# Gợi ý model cho từng Base URL (vẫn có thể bấm "Tải danh sách" để lấy đầy đủ)
OPENAI_MODEL_HINTS = {
    "https://api.xah.io/v1": ["gemini-3.8-flash", "gpt-5.4", "claude-sonnet-4.6"],
}


# Ô số trong Cài đặt: trường → (kiểu, nhỏ nhất, lớn nhất). Giao diện dùng chung bảng này cho ô chọn số
# và khi lưu (giá trị ngoài khoảng bị kéo về mép).
LIMITS = {
    "wpm_min": (int, 5, 200), "wpm_max": (int, 5, 200), "min_interval": (float, 0, 120),
    "max_steps": (int, 10, 5000), "max_pages": (int, 1, 999), "max_restarts": (int, 1, 20),
    "start_delay": (int, 0, 30), "general_max_steps": (int, 5, 2000), "notify_seconds": (int, 2, 60),
    "pet_size": (int, 60, 400), "break_every": (int, 15, 240), "focus_minutes": (int, 5, 120),
    "short_break_minutes": (int, 1, 30), "long_break_minutes": (int, 5, 60), "voice_rate": (int, -50, 50),
    "listen_max_seconds": (int, 10, 600), "browser_idle_minutes": (int, 5, 240),
}


def config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


@dataclass
class Config:
    provider: str = "gemini"            # "gemini" | "openai"
    api_key: str = ""
    model: str = "gemini-flash-latest"
    base_url: str = "https://openrouter.ai/api/v1"
    min_interval: float = 4.5           # giây tối thiểu giữa 2 lần gọi API (free tier ~15 RPM)
    max_steps: int = 400
    max_pages: int = 50
    wpm_min: int = 35
    wpm_max: int = 55
    image_max_width: int = 1280
    reasoning: str = "low"              # "default" | "low" | "off" — thấp hơn = nhanh hơn
    fast_mode: bool = True              # rút ngắn thời gian chờ giữa các thao tác
    auto_restart: bool = True          # bị kẹt thì tự "bật lại" với trí nhớ sạch
    max_restarts: int = 3               # số lần tự bật lại tối đa trên mỗi trang
    draw_grid: bool = False
    extra_instructions: str = ""        # ghi chú chung cho chế độ Học tập
    region: list | None = None          # [left, top, width, height] theo pixel thật

    # ---- trợ lý / đồng nghiệp
    user_name: str = ""                 # AI gọi bạn bằng tên này
    assistant_name: str = "Fishyu"
    persona: str = ""                   # tính cách / cách nói chuyện mong muốn
    theme: str = "light"                # "light" | "dark"
    start_delay: int = 3                # đếm ngược (giây) trước khi bắt đầu một việc
    general_max_steps: int = 120        # số bước tối đa mặc định cho "Việc chung"

    # ---- thông báo nổi
    notify_enabled: bool = True
    notify_seconds: int = 7             # thời gian tự ẩn (câu hỏi thì không tự ẩn)
    notify_progress: bool = False       # báo cả mỗi lần sang trang / tự khởi động lại
    notify_sound: bool = True
    notify_chat: bool = True            # báo khi trợ lý trả lời mà bạn đang ở cửa sổ khác

    # ---- nhân vật chi tiết & trí nhớ
    assistant_pronouns: str = ""        # cách xưng hô, vd "em - anh", "tớ - cậu"
    assistant_likes: str = ""           # thích ăn gì, thích làm gì
    assistant_strengths: str = ""       # sở trường
    assistant_bio: str = ""             # tiểu sử / chi tiết khác
    user_about: str = ""                # bạn tự giới thiệu về mình
    memory_enabled: bool = True         # cho trợ lý tự ghi nhớ điều về bạn qua trò chuyện
    memory_compact: bool = True         # 2.4: mỗi 7 ngày nén trò chuyện cũ thành nhật ký ký ức, gộp trí nhớ trùng

    # ---- làm việc với ứng dụng khác, bảng theo dõi, giao diện
    allow_apps: bool = True             # Việc chung: cho mở / chuyển ứng dụng
    fit_windows: bool = True            # mở xong thì đưa cửa sổ vào khớp vùng làm việc
    share_window_list: bool = True      # gửi kèm tên các cửa sổ đang mở để AI biết chuyển sang đâu
    show_panel: bool = True             # hiện bảng theo dõi nổi khi đang làm việc
    panel_pos: list | None = None       # vị trí bảng theo dõi người dùng kéo tới
    skin: str = "fishyu"                # gói giao diện đang dùng (id thư mục trong skins/)
    check_updates: bool = True
    last_update_check: str = ""
    shortcut_offered: bool = False
    use_uia: bool = True                # Việc chung: đọc cấu trúc giao diện (UI Automation) để bấm chính xác
    listen_enabled: bool = True         # 2.5: được nghe âm thanh máy phát (bài nghe, video, tin nhắn thoại) khi việc cần
    listen_max_seconds: int = 180       # nghe tối đa mỗi lần (giây)
    # ---- bấm chính xác
    mark_clicks: bool = True            # vẽ vòng đỏ chỗ vừa bấm lên ảnh bước sau để AI tự chỉnh
    mark_elements: bool = True          # Việc chung: đánh số phần tử giao diện lên ảnh (khớp với danh sách id)
    verify_drops: bool = True           # thả không ăn thì tự thử quanh ô đích và nhớ chỗ lệch cho app / trang đó
    coord_modes: dict = field(default_factory=dict)  # model → cách viết toạ độ đo được ("swap" / "pixels")
    # ---- trình duyệt ngầm
    browser_channel: str = "auto"       # "auto" (Edge → Chrome) | "msedge" | "chrome"
    browser_mute: bool = True           # tắt tiếng trình duyệt của trợ lý với bạn
    browser_idle_minutes: int = 20      # rảnh bao lâu thì đóng trình duyệt cho nhẹ máy
    web_auto: bool = True               # việc trên web (dù chọn Việc chung / Học tập) tự chạy trong trình duyệt ngầm

    # ---- nhân vật nổi trên màn hình
    pet_enabled: bool = True            # có dùng nhân vật nổi không
    pet_mode: str = "chill"             # "chill" = nhân vật nổi chơi cùng bạn | "work" = chỉ làm việc, ẩn nhân vật
    pet_size: int = 150                 # px
    pet_follow: bool = True             # đi theo chuột
    pet_climb: bool = True              # leo lên cạnh cửa sổ khi chuột ở cao
    pet_watch_keys: bool = True         # nhìn xuống bàn phím khi bạn gõ (chỉ biết lúc gõ, không biết gõ gì)

    # ---- người bạn đồng hành
    companion_enabled: bool = True      # chào hỏi, nhắc nghỉ / uống nước / đi ngủ, AI thỉnh thoảng hỏi thăm
    checkin_level: str = "normal"       # AI hỏi thăm: "off" | "low" | "normal" | "high"
    activity_enabled: bool = True       # ghi tên cửa sổ + thời gian bạn dùng (chỉ lưu trên máy, không chụp màn hình)
    activity_share_titles: bool = True  # cho AI biết tên cửa sổ khi trò chuyện / hỏi thăm (tắt = chỉ tên chương trình)
    remind_break: bool = True
    break_every: int = 50               # phút dùng máy liên tục thì nhắc nghỉ
    remind_water: bool = True
    remind_sleep: bool = True           # nhắc đi ngủ khi đã quá 23:30
    focus_minutes: int = 25             # Pomodoro
    short_break_minutes: int = 5
    long_break_minutes: int = 15
    focus_auto_break: bool = True       # hết lượt tập trung thì tự đếm giờ nghỉ

    # ---- giọng nói
    voice_enabled: bool = False         # đọc to câu trả lời của trợ lý
    voice_name: str = "vi-VN-HoaiMyNeural"
    voice_rate: int = 0                 # % nhanh / chậm hơn, -50..50
    voice_nudges: bool = True           # đọc cả lời nhắc / hỏi thăm của nhân vật
    voice_autosend: bool = False        # nói xong thì gửi luôn (không cần bấm Gửi)
    stt_model: str = ""                 # model chuyển giọng nói thành chữ cho API kiểu OpenAI (trống = tự chọn)

    @classmethod
    def load(cls) -> "Config":
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        known = {f.name for f in fields(cls)}
        data = {k: v for k, v in raw.items() if k in known}
        if not isinstance(data.get("coord_modes", {}), dict):
            data.pop("coord_modes")
        return cls(**data)

    def coord_mode(self) -> str:
        """Cách model đang chọn viết toạ độ (đo bằng nút "Kiểm tra bấm"); mặc định "normal"."""
        m = (self.coord_modes or {}).get(f"{self.provider}|{self.model}", "normal")
        return m if m in ("normal", "swap", "pixels") else "normal"

    def save(self) -> None:
        tmp = config_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path())
