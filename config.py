"""Lưu / đọc cấu hình của app (file JSON trong %APPDATA%\\AutoStudy).

Thư mục vẫn tên "AutoStudy" để bản 2.x đọc lại được cấu hình, API key và vùng đã chọn của bản 1.x.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields

APP_NAME = "AutoStudy"          # tên thư mục dữ liệu — giữ nguyên để tương thích bản cũ
APP_TITLE = "Fishyu"            # tên hiển thị
APP_VERSION = "2.0.0"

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

    # ---- 2.x: trợ lý / đồng nghiệp
    user_name: str = ""                 # AI gọi bạn bằng tên này
    assistant_name: str = "Fishyu"
    persona: str = ""                   # tính cách / cách nói chuyện mong muốn
    theme: str = "light"                # "light" | "dark"
    start_delay: int = 3                # đếm ngược (giây) trước khi bắt đầu một việc
    general_max_steps: int = 120        # số bước tối đa mặc định cho "Việc chung"

    # ---- 2.x: thông báo nổi
    notify_enabled: bool = True
    notify_seconds: int = 7             # thời gian tự ẩn (câu hỏi thì không tự ẩn)
    notify_progress: bool = False       # báo cả mỗi lần sang trang / tự khởi động lại
    notify_sound: bool = True
    notify_chat: bool = True            # báo khi trợ lý trả lời mà bạn đang ở cửa sổ khác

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
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        tmp = config_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path())
