"""Nén trí nhớ: trò chuyện lâu ngày được AI tóm tắt thành "nhật ký ký ức" gọn nhẹ, trí nhớ về bạn được gộp lại.

Vì sao: lịch sử trò chuyện và danh sách điều trợ lý nhớ cứ dài ra — gửi hết cho AI thì chậm, tốn token, còn bỏ đi thì
trợ lý quên. Cách làm (tự chạy mỗi 7 ngày, hoặc sớm hơn khi trò chuyện quá dài; bấm "Nén ngay" cũng được):
1. Tin nhắn cũ (ngoài ~40 tin gần nhất) được tóm theo từng tuần: chỉ giữ ý chính — bạn nhờ gì, kết quả ra sao,
   hẹn gì, cảm xúc / sự kiện đáng nhớ ("27/10: Thanh nhờ mở nhạc chill lúc làm báo cáo"). Điều đáng nhớ lâu dài
   được thêm vào trí nhớ. Tin gốc chuyển sang chat_archive\\ (vẫn nằm trên máy, AI không đọc nữa).
2. Trí nhớ quá dài thì gộp các ý trùng, ý cũ đã thay đổi, bỏ ý vụn vặt. Điều BẠN tự ghi được giữ nguyên.
3. Nhật ký quá dài thì các tuần cũ được gộp thành tóm tắt theo tháng.
Mọi bước chỉ ghi đè khi AI trả lời hợp lệ — lỗi giữa chừng thì dữ liệu cũ còn nguyên.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil

from config import config_dir

COMPACT_EVERY_DAYS = 7
KEEP_RECENT = 40          # số tin nhắn gần nhất giữ nguyên (đủ cho ngữ cảnh trò chuyện)
MIN_TO_COMPACT = 16       # ít tin cũ hơn thì chưa đáng nén
SIZE_TRIGGER = 200        # trò chuyện dài hơn thì nén luôn, không đợi đủ 7 ngày
FACTS_TRIGGER = 45        # trí nhớ dài hơn thì gộp lại
FACTS_TARGET = 35
MAX_JOURNAL_CHARS = 5000  # nhật ký dài hơn thì gộp các tuần cũ thành tháng
CHUNK_CHARS = 14000       # một lần gửi AI tối đa bấy nhiêu ký tự trò chuyện
TIME_FMT = "%Y-%m-%d %H:%M"


def journal_path() -> str:
    return os.path.join(config_dir(), "journal.json")


def _parse(t: str) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(str(t)[:16], TIME_FMT)
    except (TypeError, ValueError):
        return None


def _vn(d: dt.date) -> str:
    return d.strftime("%d/%m")


class Journal:
    def __init__(self, path: str | None = None):
        self.path = path or journal_path()
        self.entries: list[dict] = []        # {"from", "to", "kind": week|month, "text", "messages"}
        self.last_compact = ""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.entries = [e for e in raw.get("entries", []) if isinstance(e, dict) and e.get("text")]
            self.last_compact = str(raw.get("last_compact", ""))
        except (OSError, ValueError, AttributeError):
            pass

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"entries": self.entries, "last_compact": self.last_compact}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def clear(self) -> None:
        self.entries = []
        self.save()

    def label(self, e: dict) -> str:
        a, b = _parse(e["from"] + " 00:00"), _parse(e["to"] + " 00:00")
        if not a or not b:
            return ""
        if e.get("kind") == "month":
            return f"tháng {a.month}/{a.year}" if (a.year, a.month) == (b.year, b.month) else \
                f"{a.month}/{a.year} – {b.month}/{b.year}"
        return f"{_vn(a)} – {_vn(b)}"

    def text(self, limit_chars: int = 3000) -> str:
        """Nhật ký cho AI: mục mới nhất ưu tiên, trình bày từ cũ tới mới."""
        out, used = [], 0
        for e in reversed(self.entries):
            s = f"[{self.label(e)}] {e['text']}"
            if used + len(s) > limit_chars and out:
                break
            out.append(s)
            used += len(s)
        return "\n".join(reversed(out))

    def due(self, chat_len: int, facts_len: int, now: dt.datetime | None = None) -> bool:
        now = now or dt.datetime.now()
        if chat_len > SIZE_TRIGGER or facts_len > FACTS_TRIGGER + 15:
            return True
        last = _parse(self.last_compact)
        if last and now - last < dt.timedelta(days=COMPACT_EVERY_DAYS):
            return False
        return chat_len - KEEP_RECENT >= MIN_TO_COMPACT or facts_len > FACTS_TRIGGER


# --------------------------------------------------------------------------- lời nhắc cho AI
SUMMARY_PROMPT = """You keep a private diary for {assistant}, a companion app character who chats with {user}. Condense the conversation below into diary notes that {assistant} can reread later to remember what happened.

Write in Vietnamese, as short bullet points ("- "), grouped chronologically, each starting with the date (dd/mm). Keep ONLY what matters later: what {user} asked for or talked about and how it ended (e.g. "- 27/10: {user} nhờ mở nhạc chill lúc làm báo cáo; thích playlist lofi"), plans, promises and deadlines, important events, feelings worth remembering, tasks handed over and their results. Merge small talk into one line or drop it. Never include passwords, card or bank numbers, ID numbers or other secrets. At most {max_lines} bullets.

Also list durable FACTS about {user} (preferences, habits, people, goals, how they like to be treated) that are not already in the known facts below — short Vietnamese sentences in third person, e.g. "Thích nghe nhạc chill khi làm việc". Usually 0-5.

Known facts (do not repeat):
{facts}

Reply with ONLY one JSON object: {{"summary": "- dd/mm: ...\\n- ...", "facts": []}}"""

FACTS_PROMPT = """Below is the list of things {assistant} remembers about {user}. It has grown long and repetitive. Rewrite it into at most {target} short Vietnamese facts (third person, one idea each):
- merge duplicates and near-duplicates;
- when two facts conflict, keep the NEWER one (items are listed oldest first, with dates);
- drop facts that were only true for a day ("hôm nay mệt"), trivia and anything that looks like a secret;
- keep names, dates and specifics that matter.
Items marked [USER] were written by {user} themselves: copy them EXACTLY, do not merge or drop them.

{facts}

Reply with ONLY one JSON object: {{"facts": ["...", "..."]}}"""

MERGE_PROMPT = """These are diary notes {assistant} wrote about weeks spent with {user}. Condense them into one shorter summary for the whole period {period}: keep the important events, recurring habits, plans and outcomes; drop repetition. Vietnamese bullet points ("- "), at most 12 bullets.

{notes}

Reply with ONLY one JSON object: {{"summary": "- ..."}}"""


def _names(cfg) -> dict:
    return {"assistant": cfg.assistant_name or "Fishyu", "user": cfg.user_name or "người dùng"}


def _transcript(msgs: list[dict], cfg) -> str:
    who = {"user": cfg.user_name or "User", "assistant": cfg.assistant_name or "Fishyu"}
    lines = []
    for m in msgs:
        if m.get("role") not in who:
            continue
        extra = f" [đề xuất việc: {m['task'].get('title', '')}]" if isinstance(m.get("task"), dict) else ""
        lines.append(f"{who[m['role']]} ({m.get('time', '')}): {m.get('text', '')}{extra}")
    return "\n".join(lines)


def _week_groups(msgs: list[dict]) -> list[list[dict]]:
    """Gom tin theo tuần (thứ 2 → chủ nhật), tin không rõ ngày đi theo tin trước nó."""
    groups: list[list[dict]] = []
    key = None
    for m in msgs:
        t = _parse(m.get("time", ""))
        k = t.isocalendar()[:2] if t else key
        if k != key or not groups:
            groups.append([])
            key = k
        groups[-1].append(m)
    return groups


def _chunks(msgs: list[dict]) -> list[list[dict]]:
    out, cur, size = [], [], 0
    for m in msgs:
        n = len(m.get("text", "")) + 40
        if cur and size + n > CHUNK_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(m)
        size += n
    if cur:
        out.append(cur)
    return out


def _archive(msgs: list[dict]) -> None:
    folder = os.path.join(config_dir(), "chat_archive")
    os.makedirs(folder, exist_ok=True)
    by_month: dict[str, list[dict]] = {}
    for m in msgs:
        by_month.setdefault(str(m.get("time", ""))[:7] or "khong-ro", []).append(m)
    for month, items in by_month.items():
        with open(os.path.join(folder, f"{month}.jsonl"), "a", encoding="utf-8") as f:
            for m in items:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")


def compact(cfg, chat, memory, journal: Journal, complete, log=None, force: bool = False) -> dict:
    """Chạy nén. complete(system, user_text) -> chữ AI trả về (JSON). Trả về báo cáo ngắn."""
    from llm import extract_json
    log = log or (lambda *_a: None)
    names = _names(cfg)
    report = {"messages": 0, "weeks": 0, "facts_added": 0, "facts_before": len(memory.facts),
              "facts_after": len(memory.facts), "merged": 0}

    # ---- 1. tóm tắt trò chuyện cũ theo tuần
    old = chat.messages[:-KEEP_RECENT] if len(chat.messages) > KEEP_RECENT else []
    if old and (force or len(old) >= MIN_TO_COMPACT or len(chat.messages) > SIZE_TRIGGER):
        for group in _week_groups(old):
            talk = [m for m in group if m.get("role") in ("user", "assistant")]
            notes = []
            for part in _chunks(talk):
                system = SUMMARY_PROMPT.format(max_lines=max(4, min(15, len(part) // 4)),
                                               facts=memory.text(80) or "(none)", **names)
                data = extract_json(complete(system, "Conversation:\n" + _transcript(part, cfg)))
                s = str(data.get("summary") or "").strip()
                if s:
                    notes.append(s)
                facts = data.get("facts") or []
                if isinstance(facts, list):
                    report["facts_added"] += len(memory.add_many([str(x) for x in facts], source="journal"))
            times = [t for t in (_parse(m.get("time", "")) for m in group) if t]
            if notes and times:
                journal.entries.append({"from": min(times).date().isoformat(), "to": max(times).date().isoformat(),
                                        "kind": "week", "text": "\n".join(notes), "messages": len(talk)})
                journal.entries.sort(key=lambda e: e["from"])
                journal.save()
            # nhóm này đã tóm xong → chuyển tin gốc sang kho lưu, bỏ khỏi trò chuyện
            _archive(group)
            ids = {id(m) for m in group}
            with chat.lock:
                chat.messages = [m for m in chat.messages if id(m) not in ids]
                chat.save()
            report["messages"] += len(talk)
            report["weeks"] += 1
        if report["messages"]:
            log(f"✎ Đã nén {report['messages']} tin nhắn cũ thành {report['weeks']} mục nhật ký ký ức")

    # ---- 2. gộp trí nhớ quá dài
    if len(memory.facts) > FACTS_TRIGGER or (force and len(memory.facts) > FACTS_TARGET):
        listing = "\n".join(f"- ({f.get('time', '')[:10]}){' [USER]' if f.get('source') == 'user' else ''} {f['text']}"
                            for f in memory.facts)
        data = extract_json(complete(FACTS_PROMPT.format(target=FACTS_TARGET, facts=listing, **names),
                                     "Rewrite the list now."))
        new = [str(x).strip() for x in (data.get("facts") or []) if str(x).strip()]
        if len(new) >= 3:
            if os.path.exists(memory.path):   # bản dự phòng trước khi thay
                shutil.copyfile(memory.path, memory.path[:-5] + ".bak.json")
            with memory.lock:
                user_facts = [f for f in memory.facts if f.get("source") == "user"]
                memory.facts = list(user_facts)
                memory.save()
                memory.add_many(new, source="journal")
            report["facts_after"] = len(memory.facts)
            log(f"✎ Đã gộp trí nhớ: {report['facts_before']} → {report['facts_after']} điều")

    # ---- 3. nhật ký quá dài → gộp các tuần cũ nhất theo tháng
    while sum(len(e["text"]) for e in journal.entries) > MAX_JOURNAL_CHARS:
        weeks = [e for e in journal.entries if e.get("kind") == "week"]
        if len(weeks) < 2:
            break
        month = weeks[0]["from"][:7]
        batch = [e for e in weeks if e["from"][:7] == month] or weeks[:2]
        if len(batch) < 2:
            batch = weeks[:2]
        period = f"{batch[0]['from']} – {batch[-1]['to']}"
        notes = "\n\n".join(f"[{journal.label(e)}]\n{e['text']}" for e in batch)
        data = extract_json(complete(MERGE_PROMPT.format(period=period, notes=notes, **names), "Condense now."))
        s = str(data.get("summary") or "").strip()
        if not s:
            break
        keep = [e for e in journal.entries if e not in batch]
        keep.append({"from": batch[0]["from"], "to": batch[-1]["to"], "kind": "month", "text": s,
                     "messages": sum(e.get("messages", 0) for e in batch)})
        journal.entries = sorted(keep, key=lambda e: e["from"])
        journal.save()
        report["merged"] += len(batch)

    journal.last_compact = dt.datetime.now().strftime(TIME_FMT)
    journal.save()
    return report


def rotate_log(path: str, max_bytes: int = 1_000_000) -> bool:
    """log.txt quá lớn thì đổi thành log.old.txt (bản cũ hơn bị thay)."""
    try:
        if os.path.getsize(path) > max_bytes:
            os.replace(path, path[:-4] + ".old.txt")
            return True
    except OSError:
        pass
    return False
