"""Người bạn đồng hành: nhắc nghỉ, uống nước, đi ngủ, chào hỏi, và thỉnh thoảng hỏi thăm / gợi ý bằng AI.

Phần quyết định "lúc nào nên nói gì" nằm ở đây (không phụ thuộc giao diện, kiểm tra được). App gọi `Companion.tick`
vài giây một lần và hiện những lời nhắc trả về bằng bong bóng của nhân vật nổi hoặc thông báo.
Không làm phiền khi: trợ lý đang làm việc trên màn hình, bạn xem phim / chơi game toàn màn hình, đang họp / gọi video,
đang trong lượt tập trung (trừ báo hết giờ).
"""
from __future__ import annotations

import datetime as dt
import random
import time
from dataclasses import dataclass, field

CHECKIN_EVERY = {"off": 0, "low": 120, "normal": 60, "high": 30}     # phút giữa hai lần AI hỏi thăm
CHECKIN_LABEL = {"off": "Tắt", "low": "Thỉnh thoảng (~2 giờ)", "normal": "Vừa phải (~1 giờ)",
                 "high": "Hay hỏi (~30 phút)"}


@dataclass
class Nudge:
    kind: str                     # greet | welcome | break | water | sleep | hungry | checkin
    text: str
    actions: list = field(default_factory=list)   # [(nhãn, mã hành động)]
    mood: str = "talk"
    task: dict | None = None


@dataclass
class Context:
    """Ảnh chụp tình hình hiện tại (app điền vào mỗi lần tick)."""
    now: float
    idle: float = 0.0                 # giây chưa chạm máy
    continuous_min: float = 0.0       # phút dùng máy liên tục
    returned_after: float = 0.0       # vừa quay lại sau bao lâu vắng (giây), 0 nếu không
    busy: bool = False                # trợ lý đang làm việc trên màn hình
    fullscreen: bool = False
    meeting: bool = False
    focus: str = "idle"               # phase của Pomodoro
    needs: tuple = ()                 # nhu cầu của nhân vật: hungry / tired / sad
    pet_visible: bool = False
    tasks_today: int = 0              # số việc hẹn trong hôm nay
    last_chat: float = 0.0            # lần cuối bạn nhắn trong trò chuyện


GREET = {
    "morning": ["Chào buổi sáng {u}! Hôm nay mình làm gì nè?", "Sáng rồi nè {u}, ăn sáng chưa đó?",
                "Một ngày mới! Có gì cần mình phụ thì cứ giao nha {u}."],
    "noon": ["Trưa rồi {u} ơi, nhớ ăn trưa nha!", "Chào {u}! Buổi trưa vui vẻ nè."],
    "afternoon": ["Chào buổi chiều {u}! Cố lên, sắp hết ngày rồi.", "Chiều rồi nè {u}, uống miếng nước đi."],
    "evening": ["Chào buổi tối {u}! Hôm nay ổn không?", "Tối rồi, làm nhẹ nhàng thôi nha {u}."],
    "night": ["Khuya vậy mà {u} vẫn thức à?", "Cú đêm {u} đây rồi!"],
}
WELCOME = ["{u} về rồi! Mình chờ nãy giờ đó.", "A, {u} quay lại rồi nè!", "Chào mừng trở lại, {u}!"]
BREAK = ["{u} ngồi liền {m} phút rồi đó. Đứng dậy vươn vai, nhìn xa một chút nha!",
         "Đã {m} phút không nghỉ rồi… cho mắt nghỉ 5 phút đi {u}.",
         "Làm chăm quá! {m} phút rồi đó, uống nước và đi lại chút nha {u}."]
WATER = ["Uống nước chưa {u}? Một ngụm thôi cũng được!", "Nhắc nhẹ: uống nước nha {u}."]
SLEEP = ["Khuya rồi {u} ơi… mai làm tiếp nha, ngủ sớm cho khoẻ.",
         "Đã {t} rồi đó. Lưu việc lại rồi đi ngủ thôi {u}!"]
HUNGRY = ["Đói bụng quá… {u} cho mình ăn gì đi!", "Bụng mình kêu rồi nè {u}…"]


def part_of_day(hour: int) -> str:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 14:
        return "noon"
    if 14 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 23:
        return "evening"
    return "night"


class Companion:
    def __init__(self, cfg, meta: dict, rng: random.Random | None = None, get_lines=None):
        self.cfg = cfg
        self.meta = meta                   # lưu trong companion.json (qua stats.Stats.meta)
        self.rng = rng or random.Random()
        self.get_lines = get_lines or (lambda _key: [])   # câu nói riêng của gói nhân vật
        self.started = time.time()
        self.last_nudge = 0.0
        self.snooze_break_until = 0.0
        self.active_since_water = 0.0      # phút dùng máy kể từ lần nhắc uống nước
        self._last_tick = 0.0

    # ------------------------------------------------------------ tiện ích
    def _u(self) -> str:
        return self.cfg.user_name or "bạn"

    def _pick(self, key: str, lines: list[str], **kw) -> str:
        pool = self.get_lines(key) or lines
        text = self.rng.choice(pool)
        try:
            return text.format(u=self._u(), **kw)
        except (KeyError, IndexError, ValueError):
            return text.replace("{u}", self._u())

    def quiet(self, c: Context) -> bool:
        return c.busy or c.fullscreen or c.meeting

    def snooze_break(self, minutes: int = 15) -> None:
        self.snooze_break_until = time.time() + minutes * 60

    # ------------------------------------------------------------ quy tắc
    def tick(self, c: Context) -> list[Nudge]:
        """Trả về các lời nhắc nên hiện bây giờ (thường là rỗng)."""
        cfg, out = self.cfg, []
        if not getattr(cfg, "companion_enabled", True):
            return out
        dt_min = min(1.0, (c.now - self._last_tick) / 60) if self._last_tick else 0.0
        self._last_tick = c.now
        active = c.idle < 120
        if active:
            self.active_since_water += dt_min
        if self.quiet(c) or not active:
            return out
        now_dt = dt.datetime.fromtimestamp(c.now)
        today = now_dt.date().isoformat()

        # chào ngày mới (một lần mỗi ngày, sau 5 giờ sáng) / chào khi quay lại sau lúc vắng
        if self.meta.get("greet_day") != today and now_dt.hour >= 5 and c.now - self.started > 20:
            self.meta["greet_day"] = today
            text = self._pick("greet", GREET[part_of_day(now_dt.hour)])
            if c.tasks_today:
                text += f" Hôm nay có {c.tasks_today} việc đã hẹn."
            out.append(Nudge("greet", text, mood="wave"))
            self.last_nudge = c.now
            return out
        if c.returned_after >= 30 * 60 and c.now - self.meta.get("welcome_at", 0) > 2 * 3600:
            self.meta["welcome_at"] = c.now
            out.append(Nudge("welcome", self._pick("welcome", WELCOME), mood="wave"))
            self.last_nudge = c.now
            return out

        if c.focus != "idle":            # đang tập trung: Pomodoro tự báo giờ nghỉ, không làm phiền thêm
            return out
        gap_ok = c.now - self.last_nudge > 10 * 60

        # đi ngủ (23:30 – 4:00), tối đa 2 lần một đêm
        night = (now_dt.hour == 23 and now_dt.minute >= 30) or now_dt.hour < 4
        if getattr(cfg, "remind_sleep", True) and night:
            key = (now_dt - dt.timedelta(hours=6)).date().isoformat()     # đêm thuộc về ngày hôm trước
            n = self.meta.get("sleep_n", 0) if self.meta.get("sleep_night") == key else 0
            if n < 2 and c.now - self.meta.get("sleep_at", 0) > 60 * 60:
                self.meta.update(sleep_night=key, sleep_n=n + 1, sleep_at=c.now)
                out.append(Nudge("sleep", self._pick("sleep", SLEEP, t=now_dt.strftime("%H:%M")), mood="yawn"))
                self.last_nudge = c.now
                return out

        # nghỉ giải lao sau N phút liên tục
        every = int(getattr(cfg, "break_every", 50) or 50)
        if getattr(cfg, "remind_break", True) and c.continuous_min >= every and c.now >= self.snooze_break_until \
                and gap_ok:
            self.snooze_break(20)
            out.append(Nudge("break", self._pick("break", BREAK, m=int(c.continuous_min)), mood="stretch",
                             actions=[("Nghỉ 5 phút", "break"), ("Để sau", "snooze")]))
            self.last_nudge = c.now
            return out

        # uống nước mỗi ~90 phút dùng máy
        if getattr(cfg, "remind_water", True) and self.active_since_water >= 90 and gap_ok:
            self.active_since_water = 0.0
            out.append(Nudge("water", self._pick("water", WATER), mood="happy"))
            self.last_nudge = c.now
            return out

        # nhân vật đói (chỉ khi đang hiện trên màn hình), tối đa 3 tiếng một lần
        if "hungry" in c.needs and c.pet_visible and gap_ok and c.now - self.meta.get("hungry_at", 0) > 3 * 3600:
            self.meta["hungry_at"] = c.now
            out.append(Nudge("hungry", self._pick("hungry", HUNGRY), mood="sad", actions=[("Cho ăn", "feed")]))
            self.last_nudge = c.now
        return out

    def checkin_due(self, c: Context) -> bool:
        """Đã tới lúc AI hỏi thăm chưa (gọi riêng vì cần mạng)."""
        every = CHECKIN_EVERY.get(getattr(self.cfg, "checkin_level", "normal"), 60)
        if not every or not getattr(self.cfg, "companion_enabled", True) or not self.cfg.api_key:
            return False
        if self.quiet(c) or c.focus != "idle" or c.idle > 60 or c.continuous_min < 10:
            return False
        hour = dt.datetime.fromtimestamp(c.now).hour
        if not (8 <= hour < 23):
            return False
        last = max(self.meta.get("checkin_at", 0), self.started + 15 * 60 - every * 60)
        if c.now - last < every * 60 or c.now - self.last_nudge < 15 * 60 or c.now - c.last_chat < 10 * 60:
            return False
        return True

    def mark_checkin(self, now: float | None = None) -> None:
        self.meta["checkin_at"] = now or time.time()
        self.last_nudge = now or time.time()


# --------------------------------------------------------------------------- AI hỏi thăm
CHECKIN_PROMPT = """You are {assistant}, {user}'s companion and coworker living in a small app on their Windows computer. Stay in character:
{profile}

You can see roughly what {user} has been doing on the computer (window names and time only, recorded locally with their permission). Decide whether to send ONE short message right now, the way a thoughtful friend sitting nearby would. Good reasons:
- offer concrete help with what they are doing ("Thấy bạn làm bảng Excel nãy giờ — cần mình tổng hợp số liệu không?"), and if there is a clear job you could take over, propose it as a task;
- they have been at it a long time: suggest a short break, water, stretching;
- it is late, or they seem stuck on one thing for very long: gentle encouragement or a tip;
- simply ask how it is going, or share a small cheerful thought.
Rules: speak Vietnamese (unless {user} usually writes in another language); 1-2 short sentences; natural, warm, never preachy; do not list what they did minute by minute and never say you are "monitoring" or "tracking" them — mention it casually ("thấy bạn…"). Do not repeat a recent message. If nothing is worth saying now, return an empty "say".
Tasks: only propose one when you could really do it: mode "tools" for work on files in a folder (Excel/Word/CSV/text), "general" for work on the screen; the instruction must be complete and standalone.

WHAT {user_upper} IS DOING:
{activity}

YOUR STATE:
{state}

WHAT YOU KNOW ABOUT {user_upper}:
{memory}

Tasks in the queue:
{tasks}

Recent chat (oldest first):
{chat}

Current time: {now}

Reply with ONLY one JSON object:
{{"say": "", "task": null | {{"title": "...", "instruction": "...", "mode": "tools" | "general", "schedule": ""}}, "mood": "talk" | "happy" | "think" | "wave" | "ask"}}"""


def checkin_prompt(cfg, activity: str, state: str, memory: str, tasks: str, chat: str, profile: str) -> str:
    user = cfg.user_name or "bạn"
    return CHECKIN_PROMPT.format(assistant=cfg.assistant_name or "Fishyu", user=user, user_upper=user.upper(),
                                 profile=profile, activity=activity or "(no recent activity recorded)",
                                 state=state or "(normal)", memory=memory or "(nothing yet)",
                                 tasks=tasks or "(none)", chat=chat or "(no recent chat)",
                                 now=dt.datetime.now().strftime("%A %d/%m/%Y %H:%M"))


def parse_checkin(raw: str) -> Nudge | None:
    from chat import _reply_and_task
    from llm import LLMError, extract_json
    try:
        data = extract_json(raw)
    except LLMError:
        return None
    say = str(data.get("say") or "").strip()
    if not say:
        return None
    _r, task = _reply_and_task({"reply": say, "task": data.get("task")})
    mood = str(data.get("mood") or "talk").strip().lower()
    acts = [("Trả lời", "chat")]
    if task:
        acts.insert(0, ("Giao việc này", "assign"))
    return Nudge("checkin", say[:400], acts, mood if mood in ("talk", "happy", "think", "wave", "ask") else "talk",
                 task)


# --------------------------------------------------------------------------- câu nói mặc định khi tương tác
LINES = {
    "pat": ["Hehe, nhột quá!", "Xoa nữa đi~", "Thích ghê á!", "{u} xoa đầu mình kìa!", "Dễ chịu ghê…"],
    "poke": ["Ui da!", "Gì vậy {u}?", "Hửm?", "Chọc mình làm chi nè!", "Ơi, mình đây!"],
    "annoyed": ["Thôi mà, chọc hoài!", "Xù lông rồi nha!", "Hừ… giận {u} 5 phút!", "Đau đó nha!"],
    "play": ["Yay, chơi nào!", "Nhảy với mình đi {u}!", "Vui quá trời!", "Lắc lư lắc lư~"],
    "idle": ["Có gì cần mình giúp không nè?", "Mình ở đây nha {u}.", "Lalala~", "Hôm nay trời đẹp ghê.",
             "{u} làm tốt lắm đó!"],
    "focus_start": ["Tập trung nào! Mình làm cùng {u} nha.", "Bắt đầu! {m} phút thôi, cố lên!",
                    "Mình cũng ngồi làm cùng nè. Cố lên {u}!"],
    "focus_done": ["Xong một lượt rồi! Giỏi quá {u}!", "Tuyệt vời! Nghỉ chút đi {u}.",
                   "Thêm một lượt tập trung nữa — {u} đỉnh thật!"],
    "break_done": ["Hết giờ nghỉ rồi, mình làm tiếp nha?", "Nạp năng lượng xong chưa {u}? Tiếp tục thôi!"],
    "task_done": ["Xong việc rồi nè!", "Hoàn thành! {u} xem thử nha."],
}


def say_line(key: str, user: str, get_lines=None, rng: random.Random | None = None, **kw) -> str:
    pool = (get_lines(key) if get_lines else None) or LINES.get(key) or ["…"]
    text = (rng or random).choice(pool)
    try:
        return text.format(u=user or "bạn", **kw)
    except (KeyError, IndexError, ValueError):
        return text.replace("{u}", user or "bạn")
