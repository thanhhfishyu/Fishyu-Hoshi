"""Công việc giao cho trợ lý: lưu hàng đợi, hẹn giờ, lặp lại hằng ngày (file tasks.json)."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field, fields

from config import config_dir

MODES = {"browser": "Trình duyệt ngầm", "general": "Việc chung", "tools": "Làm với file", "study": "Học tập"}
REGION_MODES = {"default": "Vùng mặc định", "custom": "Vùng riêng", "fullscreen": "Toàn màn hình chính"}
REPEATS = {"none": "Một lần", "daily": "Hằng ngày", "weekdays": "Thứ 2 – Thứ 6"}

STATUS_LABEL = {
    "pending": "Chờ làm",
    "scheduled": "Hẹn giờ",
    "running": "Đang làm",
    "waiting": "Đang chờ bạn",
    "done": "Xong",
    "blocked": "Bị kẹt",
    "failed": "Lỗi",
    "stopped": "Đã dừng",
}
FINAL = {"done", "blocked", "failed", "stopped"}
TIME_FMT = "%Y-%m-%d %H:%M"

# ---------------------------------------------------------------------------- việc trên web → trình duyệt ngầm
# Việc trên web mà để "Việc chung" / "Học tập" thì trợ lý làm bằng chuột thật trên màn hình của bạn. Nhận ra loại
# việc này để chạy trong trình duyệt riêng (không đụng chuột / bàn phím). Tắt được trong Cài đặt.
_URL = re.compile(r"(?<![@\w.-])((?:https?://)?(?:[a-z0-9-]+\.)+(?:com|vn|net|org|edu|gov|io|info|me|app|dev|co|ai|"
                  r"tv|us|uk|jp|kr|cn|so|ly|gg|link)(?:\.[a-z]{2})?(?::\d+)?(?:/[^\s,;)\]\"'<>]*)?)", re.I)
_FULL_URL = re.compile(r"(https?://[^\s,;)\]\"'<>]+)", re.I)     # có http(s):// thì đuôi tên miền nào cũng được
KNOWN_SITES = [   # (từ khoá, trang mở đầu) — xét theo thứ tự, cụ thể trước chung chung
    ("google docs", "https://docs.google.com"), ("google sheet", "https://docs.google.com/spreadsheets"),
    ("google form", "https://docs.google.com/forms"), ("google drive", "https://drive.google.com"),
    ("google classroom", "https://classroom.google.com"), ("google meet", "https://meet.google.com"),
    ("gmail", "https://mail.google.com"), ("youtube", "https://www.youtube.com"),
    ("facebook", "https://www.facebook.com"), ("messenger", "https://www.messenger.com"),
    ("tiktok", "https://www.tiktok.com"), ("shopee", "https://shopee.vn"), ("lazada", "https://www.lazada.vn"),
    ("tiki", "https://tiki.vn"), ("azota", "https://azota.vn"), ("quizizz", "https://quizizz.com"),
    ("kahoot", "https://kahoot.it"), ("olm", "https://olm.vn"), ("hocmai", "https://hocmai.vn"),
    ("vietjack", "https://vietjack.com"), ("duolingo", "https://www.duolingo.com"),
    ("chatgpt", "https://chatgpt.com"), ("wikipedia", "https://vi.wikipedia.org"), ("canva", "https://www.canva.com"),
    ("google", "https://www.google.com"),
]
WEB_WORDS = ("trang web", "website", "web ", "trên web", "online", "trực tuyến", "trình duyệt", "đường link",
             "link ", "tra cứu", "tìm trên mạng", "tìm kiếm trên mạng", "lên mạng", "trên mạng", "bài thi online",
             "lms", "elearning", "e-learning")
# nhắc tới app trên máy → giữ nguyên chế độ cũ (cần màn hình / file thật)
DESKTOP = re.compile(r"\b(excel|word|powerpoint|notepad|paint|photoshop|premiere|capcut|zalo|outlook|teams|"
                     r"file explorer|thư mục|folder|phần mềm|ứng dụng trên máy|app trên máy|desktop|màn hình)\b",
                     re.I)


STUDY_WEB_INSTRUCTION = ("Tự học trên trang đang mở: làm hết bài học / bài tập trên trang này — đọc kỹ, trả lời "
                         "từng câu, xem / nghe khi bài yêu cầu, nộp hoặc bấm tiếp tục để sang phần sau, cho tới khi "
                         "xong cả bài. Gặp đăng nhập thì hỏi mình.")


def web_route(title: str, instruction: str = "", url: str = "") -> str | None:
    """Việc có vẻ làm trên web → địa chỉ trang bắt đầu ("" = chưa rõ trang, trợ lý tự mở); không phải → None."""
    text = f"{title}\n{instruction}"
    low = " " + text.lower() + " "
    if url.strip():
        return url.strip()
    found = _FULL_URL.search(text) or _URL.search(text)
    if DESKTOP.search(low) and not re.search(r"zalo web|chat\.zalo|outlook\.com|teams web", low):
        return None
    if found:
        u = found.group(1).rstrip(".")
        return u if "://" in u else "https://" + u
    for kw, site in KNOWN_SITES:
        if re.search(r"(?<![\w])" + re.escape(kw) + r"(?![\w])", low):
            return site
    if any(w in low for w in WEB_WORDS):
        return ""
    return None


def tasks_path() -> str:
    return os.path.join(config_dir(), "tasks.json")


def now() -> dt.datetime:
    return dt.datetime.now().replace(second=0, microsecond=0)


def parse_schedule(text: str, ref: dt.datetime | None = None) -> dt.datetime | None:
    """Đọc giờ hẹn người dùng gõ. Chấp nhận: "" (không hẹn), "14:30", "14h30", "9h",
    "28/10 14:30", "28/10/2026 14:30", "2026-10-28 14:30". Giờ đã qua trong ngày → ngày mai."""
    t = (text or "").strip().lower()
    if not t:
        return None
    ref = ref or now()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})[ t](\d{1,2})[:h](\d{0,2})", t)
    if m:
        y, mo, d, h, mi = m.groups()
        return dt.datetime(int(y), int(mo), int(d), int(h), int(mi or 0))
    m = re.fullmatch(r"(?:(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\s+)?(\d{1,2})\s*[:h]\s*(\d{0,2})", t)
    if not m:
        raise ValueError("Giờ hẹn không hợp lệ. Ví dụ: 14:30 hoặc 28/10 14:30")
    d, mo, y, h, mi = m.groups()
    h, mi = int(h), int(mi or 0)
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise ValueError("Giờ phải trong khoảng 00:00 – 23:59")
    if d:
        year = int(y) if y else ref.year
        if year < 100:
            year += 2000
        when = dt.datetime(year, int(mo), int(d), h, mi)
        if not y and when < ref - dt.timedelta(days=1):
            when = when.replace(year=year + 1)  # "02/01" gõ vào cuối năm = năm sau
        return when
    when = ref.replace(hour=h, minute=mi)
    if when < ref:
        when += dt.timedelta(days=1)
    return when


def next_occurrence(when: dt.datetime, repeat: str, ref: dt.datetime | None = None) -> dt.datetime | None:
    """Lần chạy kế tiếp của việc lặp lại (luôn ở tương lai so với ref)."""
    if repeat not in ("daily", "weekdays"):
        return None
    ref = ref or now()
    nxt = when
    while True:
        nxt += dt.timedelta(days=1)
        if repeat == "weekdays" and nxt.weekday() >= 5:
            continue
        if nxt > ref:
            return nxt


@dataclass
class Task:
    title: str
    instruction: str = ""
    mode: str = "general"              # "general" | "tools" | "study" | "browser"
    region_mode: str = "default"       # "default" | "custom" | "fullscreen"
    region: list | None = None         # dùng khi region_mode == "custom"
    schedule: str = ""                 # TIME_FMT hoặc "" = làm ngay khi tới lượt
    repeat: str = "none"               # "none" | "daily" | "weekdays"
    max_steps: int = 0                 # 0 = theo cài đặt chung
    status: str = "pending"
    result: str = ""                   # trợ lý báo cáo lại khi xong / lý do dừng
    question: str = ""                 # câu đang hỏi bạn (khi status == "waiting")
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created: str = field(default_factory=lambda: now().strftime(TIME_FMT))
    started: str = ""
    finished: str = ""
    runs: int = 0
    workspace: str = ""                # mode "tools": thư mục trợ lý được làm việc
    backup: str = ""                   # mode "tools": bản sao lưu thư mục trước lần làm gần nhất
    url: str = ""                      # mode "browser": trang bắt đầu (trống = làm tiếp ở trang đang mở)

    # ---------------------------------------------------------------- helpers
    def when(self) -> dt.datetime | None:
        if not self.schedule:
            return None
        try:
            return dt.datetime.strptime(self.schedule, TIME_FMT)
        except ValueError:
            return None

    def is_due(self, ref: dt.datetime | None = None) -> bool:
        if self.status != "pending":
            return False
        w = self.when()
        return w is None or w <= (ref or now())

    def display_status(self) -> str:
        if self.status == "pending" and self.when() and self.when() > now():
            return STATUS_LABEL["scheduled"]
        return STATUS_LABEL.get(self.status, self.status)

    def display_when(self) -> str:
        w = self.when()
        if not w:
            return "—"
        today = now().date()
        if w.date() == today:
            s = "Hôm nay " + w.strftime("%H:%M")
        elif w.date() == today + dt.timedelta(days=1):
            s = "Mai " + w.strftime("%H:%M")
        else:
            s = w.strftime("%d/%m %H:%M")
        if self.repeat != "none":
            s += " ↻"
        return s

    @classmethod
    def from_dict(cls, raw: dict) -> "Task":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})


class TaskStore:
    """Danh sách công việc. Chỉ dùng từ luồng giao diện."""

    def __init__(self, path: str | None = None):
        self.path = path or tasks_path()
        self.items: list[Task] = []
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.items = [Task.from_dict(x) for x in raw if isinstance(x, dict) and x.get("title")]
        except (OSError, ValueError, TypeError):
            self.items = []
        # app bị tắt giữa chừng → việc đang dở coi như đã dừng
        for t in self.items:
            if t.status in ("running", "waiting"):
                t.status, t.question = "stopped", ""
                t.result = t.result or "App bị tắt khi đang làm"

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump([asdict(t) for t in self.items], f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def get(self, task_id: str) -> Task | None:
        return next((t for t in self.items if t.id == task_id), None)

    def add(self, task: Task) -> Task:
        self.items.append(task)
        self.save()
        return task

    def remove(self, task_id: str) -> None:
        self.items = [t for t in self.items if t.id != task_id]
        self.save()

    def move(self, task_id: str, delta: int) -> None:
        i = next((i for i, t in enumerate(self.items) if t.id == task_id), None)
        if i is None:
            return
        j = max(0, min(len(self.items) - 1, i + delta))
        self.items.insert(j, self.items.pop(i))
        self.save()

    def clear_finished(self) -> int:
        before = len(self.items)
        self.items = [t for t in self.items if t.status not in FINAL]
        self.save()
        return before - len(self.items)

    def next_due(self, ref: dt.datetime | None = None) -> Task | None:
        """Việc đầu tiên trong hàng đợi đã tới giờ làm (theo thứ tự trong danh sách)."""
        return next((t for t in self.items if t.is_due(ref)), None)

    def next_scheduled(self) -> Task | None:
        future = [t for t in self.items if t.status == "pending" and t.when() and t.when() > now()]
        return min(future, key=lambda t: t.when(), default=None)

    def pending_count(self) -> int:
        return sum(1 for t in self.items if t.status == "pending")

    def finish(self, task: Task, status: str, result: str) -> Task | None:
        """Ghi kết quả. Nếu việc lặp lại thì tạo lượt kế tiếp và trả về nó."""
        task.status, task.result, task.question = status, result, ""
        task.finished = now().strftime(TIME_FMT)
        follow = None
        if task.repeat != "none":
            base = task.when() or now()
            nxt = next_occurrence(base, task.repeat)
            if nxt:
                follow = Task.from_dict({**asdict(task), "id": uuid.uuid4().hex[:10],
                                         "status": "pending", "result": "", "started": "",
                                         "finished": "", "schedule": nxt.strftime(TIME_FMT),
                                         "created": now().strftime(TIME_FMT)})
                task.repeat = "none"     # lượt cũ thành lịch sử, lượt mới giữ lịch lặp
                self.items.append(follow)
        self.save()
        return follow

    def summary(self, limit: int = 8) -> str:
        """Tóm tắt hàng đợi để trợ lý trò chuyện biết bạn đang có việc gì."""
        if not self.items:
            return "(chưa có việc nào)"
        rows = []
        for t in self.items[-limit:]:
            line = f"- [{t.display_status()}] {t.title} ({MODES.get(t.mode, t.mode)})"
            if t.when():
                line += f", hẹn {t.display_when()}"
            if t.result and t.status in FINAL:
                line += f" — kết quả: {t.result[:160]}"
            rows.append(line)
        return "\n".join(rows)
