"""Lưu / đọc cấu hình của app (file JSON trong %APPDATA%\\AutoStudy)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields

APP_NAME = "AutoStudy"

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
    extra_instructions: str = ""
    region: list | None = None          # [left, top, width, height] theo pixel thật

    @classmethod
    def load(cls) -> "Config":
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
