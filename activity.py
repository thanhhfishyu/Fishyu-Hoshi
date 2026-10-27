"""Theo dõi bạn đang dùng cửa sổ nào và bao lâu — để trợ lý biết lúc nào nên nhắc nghỉ, hỏi thăm, gợi ý giúp.

Chỉ ghi TÊN CỬA SỔ, TÊN CHƯƠNG TRÌNH và THỜI GIAN. Không chụp màn hình, không ghi phím, không đọc nội dung.
Dữ liệu chỉ nằm trên máy (%APPDATA%\\AutoStudy\\activity.json), giữ 14 ngày, xoá được bất cứ lúc nào.
Cửa sổ duyệt web ẩn danh và cửa sổ có chữ như "mật khẩu", "ngân hàng", "đăng nhập" không bị ghi tên.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from collections import deque

from config import config_dir

IDLE_AFTER = 120          # giây không chạm chuột / phím → coi như đang không dùng máy
BREAK_AFTER = 300         # rời máy ≥ 5 phút → tính là đã nghỉ
RETENTION_DAYS = 14
MAX_TITLES = 25

FRIENDLY = {
    "excel": "Excel", "winword": "Word", "powerpnt": "PowerPoint", "outlook": "Outlook", "onenote": "OneNote",
    "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "brave": "Brave", "opera": "Opera",
    "coccoc": "Cốc Cốc", "browser": "Cốc Cốc", "code": "VS Code", "devenv": "Visual Studio", "pycharm64": "PyCharm",
    "zalo": "Zalo", "telegram": "Telegram", "discord": "Discord", "messenger": "Messenger", "slack": "Slack",
    "teams": "Teams", "ms-teams": "Teams", "zoom": "Zoom", "notepad": "Notepad", "explorer": "File Explorer",
    "acrord32": "Adobe Reader", "acrobat": "Acrobat", "photoshop": "Photoshop", "spotify": "Spotify",
    "vlc": "VLC", "steam": "Steam", "obs64": "OBS", "notion": "Notion", "figma": "Figma", "capcut": "CapCut",
    "windowsterminal": "Terminal", "wordpad": "WordPad", "mspaint": "Paint", "obsidian": "Obsidian",
}
MEETING_PROCS = {"zoom", "teams", "ms-teams", "skype", "webex", "ciscocollabhost"}
MEETING_TITLE = re.compile(r"(google meet|meet\s*[-–]|zoom meeting|cuộc gọi|video call|đang gọi|microsoft teams.*(meeting|call))",
                           re.IGNORECASE)
PRIVATE_TITLE = re.compile(r"(inprivate|incognito|ẩn danh|private brows)", re.IGNORECASE)
SENSITIVE_TITLE = re.compile(r"(password|mật khẩu|ngân hàng|bank|banking|đăng nhập|sign in|log ?in|otp|1password|"
                             r"bitwarden|keepass|lastpass|ví điện tử|momo|vnpay)", re.IGNORECASE)


def activity_path() -> str:
    return os.path.join(config_dir(), "activity.json")


def app_key(process: str) -> str:
    return re.sub(r"\.exe$", "", (process or "").strip(), flags=re.IGNORECASE).lower()


def friendly(process: str) -> str:
    k = app_key(process)
    if not k:
        return "Không rõ"
    return FRIENDLY.get(k, k[:1].upper() + k[1:])


def clean_title(process: str, title: str) -> str:
    t = " ".join((title or "").split())
    if not t:
        return ""
    if PRIVATE_TITLE.search(t):
        return "(cửa sổ riêng tư)"
    if SENSITIVE_TITLE.search(t):
        return "(ẩn)"
    # bỏ đuôi tên trình duyệt / app cho gọn: "Bài giảng - YouTube - Google Chrome" → "Bài giảng - YouTube"
    t = re.sub(r"\s+[-–—]\s+(Google Chrome|Microsoft\u200b? Edge|Mozilla Firefox|Brave|Opera|Cốc Cốc|Excel|Word|"
               r"PowerPoint|Visual Studio Code)$", "", t)
    return t[:90]


def in_meeting(process: str, title: str) -> bool:
    return app_key(process) in MEETING_PROCS or bool(MEETING_TITLE.search(title or ""))


def fmt_minutes(sec: float) -> str:
    m = int(round(sec / 60))
    if m < 60:
        return f"{m} phút"
    return f"{m // 60} giờ" + (f" {m % 60} phút" if m % 60 else "")


class ActivityTracker:
    def __init__(self, path: str | None = None):
        self.path = path or activity_path()
        self.days: dict[str, dict] = {}
        self.recent: deque[tuple[float, str, str, float]] = deque(maxlen=3000)   # (lúc, app, tiêu đề, giây)
        self.last_sample = 0.0
        self.last_active = time.time()
        self.streak_start = time.time()     # bắt đầu chuỗi dùng máy liên tục (chưa nghỉ ≥ 5 phút)
        self.current = ("", "")
        self.current_since = time.time()
        self.returned_after = 0.0           # vừa quay lại sau bao lâu vắng (giây) — để chào "bạn về rồi"
        self._saved_at = 0.0
        self.load()

    # ------------------------------------------------------------ lưu
    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.days = raw.get("days", {}) if isinstance(raw, dict) else {}
        except (OSError, ValueError, AttributeError):
            self.days = {}
        self._prune()

    def _prune(self) -> None:
        cutoff = (dt.date.today() - dt.timedelta(days=RETENTION_DAYS)).isoformat()
        self.days = {k: v for k, v in self.days.items() if k >= cutoff and isinstance(v, dict)}

    def save(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._saved_at < 60:
            return
        self._saved_at = now
        self._prune()
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"days": self.days}, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def clear(self) -> None:
        self.days.clear()
        self.recent.clear()
        self.save(force=True)

    # ------------------------------------------------------------ ghi nhận
    def sample(self, process: str, title: str, idle: float, now: float | None = None) -> None:
        """Gọi định kỳ (vài giây một lần) với cửa sổ đang dùng và số giây bạn chưa chạm máy."""
        now = now or time.time()
        dt_s = min(30.0, now - self.last_sample) if self.last_sample else 0.0
        self.last_sample = now
        if idle >= IDLE_AFTER:
            return                           # đang vắng: không tính
        away = now - self.last_active - idle
        if away >= BREAK_AFTER:              # vừa quay lại sau một lúc vắng → chuỗi làm việc mới
            self.streak_start = now - idle
            self.returned_after = away
        self.last_active = now - idle
        if not process and not title:
            return
        key, name = app_key(process), friendly(process)
        t = clean_title(process, title)
        if (key, t) != self.current:
            self.current, self.current_since = (key, t), now
        if dt_s <= 0:
            return
        day = self.days.setdefault(dt.date.today().isoformat(), {"apps": {}, "active": 0.0})
        day["active"] = day.get("active", 0.0) + dt_s
        day.setdefault("first", dt.datetime.now().strftime("%H:%M"))
        day["last"] = dt.datetime.now().strftime("%H:%M")
        a = day["apps"].setdefault(key, {"name": name, "sec": 0.0, "titles": {}})
        a["sec"] = a.get("sec", 0.0) + dt_s
        if t:
            titles = a.setdefault("titles", {})
            titles[t] = titles.get(t, 0.0) + dt_s
            if len(titles) > MAX_TITLES * 2:
                a["titles"] = dict(sorted(titles.items(), key=lambda kv: -kv[1])[:MAX_TITLES])
        self.recent.append((now, name, t, dt_s))
        self.save()

    # ------------------------------------------------------------ đọc
    def continuous_minutes(self, now: float | None = None) -> float:
        now = now or time.time()
        if now - self.last_active >= BREAK_AFTER:
            return 0.0
        return (now - self.streak_start) / 60

    def took_break(self) -> None:
        """Bạn bấm "nghỉ" — tính lại chuỗi làm việc từ bây giờ."""
        self.streak_start = time.time()

    def today_active(self) -> float:
        return float(self.days.get(dt.date.today().isoformat(), {}).get("active", 0.0))

    def top_apps(self, day: str | None = None, n: int = 6) -> list[tuple[str, float, str]]:
        """[(tên app, giây, tiêu đề dùng nhiều nhất)] trong ngày."""
        d = self.days.get(day or dt.date.today().isoformat(), {})
        rows = []
        for a in d.get("apps", {}).values():
            titles = a.get("titles") or {}
            top = max(titles.items(), key=lambda kv: kv[1])[0] if titles else ""
            rows.append((a.get("name", "?"), float(a.get("sec", 0.0)), top))
        rows.sort(key=lambda r: -r[1])
        return rows[:n]

    def recent_summary(self, minutes: int = 60, titles: bool = True, now: float | None = None) -> str:
        """Tóm tắt ngắn cho AI: "Excel 35 phút ('Báo cáo Q3'), Chrome 12 phút ('YouTube')"."""
        now = now or time.time()
        agg: dict[str, dict] = {}
        for ts, name, title, sec in self.recent:
            if now - ts > minutes * 60:
                continue
            a = agg.setdefault(name, {"sec": 0.0, "titles": {}})
            a["sec"] += sec
            if title:
                a["titles"][title] = a["titles"].get(title, 0.0) + sec
        parts = []
        for name, a in sorted(agg.items(), key=lambda kv: -kv[1]["sec"])[:5]:
            if a["sec"] < 60:
                continue
            s = f"{name} {fmt_minutes(a['sec'])}"
            if titles and a["titles"]:
                tops = [t for t, _ in sorted(a["titles"].items(), key=lambda kv: -kv[1])[:2]]
                s += " (" + "; ".join(f"“{t}”" for t in tops) + ")"
            parts.append(s)
        return ", ".join(parts)

    def context_text(self, titles: bool = True, now: float | None = None) -> str:
        """Đoạn mô tả bạn đang làm gì — đưa cho AI khi trò chuyện / hỏi thăm."""
        now = now or time.time()
        lines = []
        key, t = self.current
        if key:
            cur = FRIENDLY.get(key, key)
            mins = (now - self.current_since) / 60
            lines.append(f"Right now: {cur}" + (f" — “{t}”" if titles and t else "") + f" (for {fmt_minutes(mins * 60)})")
        last = self.recent_summary(60, titles, now)
        if last:
            lines.append(f"Last hour: {last}")
        cont = self.continuous_minutes(now)
        if cont >= 1:
            lines.append(f"At the computer without a break for: {fmt_minutes(cont * 60)}")
        today = self.top_apps(n=4)
        if today:
            lines.append("Today so far: " + ", ".join(f"{n} {fmt_minutes(s)}" for n, s, _ in today) +
                         f" (total {fmt_minutes(self.today_active())})")
        return "\n".join(lines)
