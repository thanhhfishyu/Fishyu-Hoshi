"""Kiểm tra bản mới trên GitHub Releases (mỗi ngày tối đa một lần, tắt được trong Cài đặt)."""
from __future__ import annotations

import re

import requests

from config import APP_VERSION, REPO


def _ver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag or "")
    return tuple(int(n) for n in nums[:3]) or (0,)


def is_newer(tag: str, current: str = APP_VERSION) -> bool:
    return _ver(tag) > _ver(current)


def latest_release(timeout: float = 8) -> dict | None:
    """{"tag", "name", "url", "exe"} của bản phát hành mới nhất, hoặc None nếu không kiểm tra được."""
    try:
        r = requests.get(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=timeout,
                         headers={"Accept": "application/vnd.github+json"})
        if r.status_code != 200:
            return None
        d = r.json()
    except (requests.RequestException, ValueError):
        return None
    exe = next((a.get("browser_download_url") for a in d.get("assets", [])
                if str(a.get("name", "")).lower().endswith(".exe")), "")
    return {"tag": d.get("tag_name", ""), "name": d.get("name") or d.get("tag_name", ""),
            "url": d.get("html_url", f"https://github.com/{REPO}/releases"), "exe": exe}
