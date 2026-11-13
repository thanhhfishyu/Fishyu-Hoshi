"""Vòng lặp làm việc: chụp vùng -> hỏi AI -> thực hiện thao tác -> lặp lại.

Ba chế độ:
- "study"   — tự học (giữ nguyên cách làm của bản 1.x): làm hết trang rồi bấm sang trang mới.
- "general" — việc bất kỳ người dùng giao: tự làm trên màn hình, hỏi lại khi cần, báo cáo khi xong.
- "tools"   — làm thẳng trên file trong một thư mục (như Codex / Claude Code): không chụp màn hình, đọc / sửa file
              và chạy đoạn Python; mọi thay đổi đều chờ bạn duyệt.
"""
from __future__ import annotations

import os
import queue
import threading
import time
from collections import deque

import capture
from actions import ALLOWED_KEYS, GENERAL_KEYS, Executor, OutOfRegion, Stopped
from llm import LLMError, QuotaError, complete_with_retry, extract_json, make_client
from prompts import STUDY_PROMPT, TOOLS_AUDIO_NOTE, general_prompt, tools_prompt, with_listening

# giữ tên cũ để mã/bản vá viết cho 1.x vẫn import được
SYSTEM_PROMPT = STUDY_PROMPT
AUDIO_EXT = {".mp3", ".wav", ".ogg", ".flac", ".aac", ".m4a", ".webm", ".opus", ".aiff"}

VALID_STATUS = {"working", "next_clicked", "all_done", "blocked"}
GENERAL_STATUS = {"working", "done", "need_user", "blocked"}


class Stuck(Exception):
    """AI bị kẹt nhưng có thể gỡ bằng cách làm lại với trí nhớ sạch."""


class Finished(Exception):
    """Kết thúc có kết quả: status là một trong tasks.FINAL."""

    def __init__(self, status: str, report: str):
        super().__init__(report)
        self.status, self.report = status, report


def _noop(*_a, **_k):
    return None


class Agent(threading.Thread):
    def __init__(self, cfg, log, on_finish=None, *, task=None, region=None, on_event=None,
                 input_busy: threading.Event | None = None, memory: str = ""):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.log = log
        self.on_finish = on_finish
        self.on_event = on_event or _noop
        self.task = task
        self.mode = getattr(task, "mode", "study") or "study"
        r = region or cfg.region
        self.region = tuple(r) if r else None     # chế độ "tools" không cần vùng màn hình
        self.input_busy = input_busy or threading.Event()
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()     # bật = tạm dừng giữa hai bước
        self.memory = memory                      # điều trợ lý biết về người dùng (cho Việc chung)
        self.client = None
        self.outcome: tuple[str, str] = ("stopped", "chưa chạy")
        self._answers: queue.Queue[str] = queue.Queue()
        self._approvals: queue.Queue[tuple[bool, str]] = queue.Queue()
        self.waiting_question = ""
        self.waiting_change = None                 # thay đổi đang chờ bạn duyệt (chế độ "tools")
        self.fatal = False                         # dừng vì lỗi kết nối AI (key / model / hạn mức)
        self.ex = None
        self.ws = None
        self.listened = False
        self.answers: list[tuple[str, str]] = []   # (câu hỏi, câu trả lời) — không bao giờ bị quên
        self._elements_text = ""

    # ------------------------------------------------------------------ điều khiển từ giao diện
    def stop(self):
        self.stop_event.set()

    def pause(self, on: bool = True) -> None:
        if on:
            self.pause_event.set()
        else:
            self.pause_event.clear()

    @property
    def paused(self) -> bool:
        return self.pause_event.is_set()

    def _wait_if_paused(self) -> None:
        """Chỉ dừng ở ranh giới giữa các bước — không bao giờ giữa lúc đang kéo/gõ."""
        if not self.pause_event.is_set():
            return
        self.log("⏸ Tạm dừng — bấm Tiếp tục để làm tiếp")
        self._event("paused")
        while self.pause_event.is_set():
            if self.stop_event.is_set():
                raise Stopped()
            time.sleep(0.2)
        self.log("▶ Tiếp tục")
        self._event("resumed")
        self.last_call = 0.0

    def answer(self, text: str) -> None:
        """Người dùng trả lời câu hỏi đang chờ."""
        self._answers.put(text.strip())

    def approve(self, ok: bool, note: str = "") -> None:
        """Người dùng duyệt (hoặc từ chối) thay đổi đang chờ."""
        self._approvals.put((bool(ok), (note or "").strip()))

    def _sleep(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            if self.stop_event.is_set():
                raise Stopped()
            time.sleep(min(0.1, max(0.0, end - time.time())))

    @property
    def title(self) -> str:
        return getattr(self.task, "title", "") or "Tự học"

    def _event(self, kind: str, message: str = "", **extra) -> None:
        try:
            self.on_event(kind, self, message, **extra)
        except Exception:  # noqa: BLE001 — lỗi giao diện không được làm hỏng việc đang chạy
            pass

    def _ask(self, question: str) -> str:
        """Dừng lại hỏi người dùng, chờ tới khi có câu trả lời (hoặc bị dừng)."""
        self.waiting_question = question
        self.log(f"❓ Hỏi bạn: {question}")
        self._event("question", question)
        try:
            while True:
                if self.stop_event.is_set():
                    raise Stopped()
                try:
                    ans = self._answers.get(timeout=0.2)
                except queue.Empty:
                    continue
                self.log(f"↩ Bạn trả lời: {ans}")
                self.answers.append((question, ans))
                self._event("answered", ans)
                return ans
        finally:
            self.waiting_question = ""

    # ------------------------------------------------------------------ chạy
    def run(self):
        status, reason = "stopped", "kết thúc"
        import uia
        try:
            with uia.ThreadInit():  # UI Automation cần khởi tạo COM trong luồng này
                status, reason = self._supervise()
        except Stopped:
            status, reason = "stopped", "đã dừng theo yêu cầu"
        except QuotaError as e:   # hết hạn mức, key sai, không có model: làm tiếp chỉ lặp lại lỗi
            status, reason = "failed", str(e)
            self.fatal = True
        except Stuck as e:
            status = "blocked"
            reason = f"vẫn bị kẹt sau {self.cfg.max_restarts} lần tự khởi động lại — {e}"
        except Exception as e:  # noqa: BLE001 — báo mọi lỗi lên giao diện
            status, reason = "failed", f"lỗi: {e}"
        finally:
            self.outcome = (status, reason)
            u = getattr(self.client, "usage", None)
            if u and u["calls"]:
                self.log(f"Σ {u['calls']} lần gọi AI · {u['in']:,} token vào · {u['out']:,} token ra")
            self.log(f"■ Dừng: {reason}")
            self._event("finished", reason, status=status)
            if self.on_finish:
                self.on_finish()

    def _supervise(self) -> tuple[str, str]:
        """Chạy vòng lặp; khi bị kẹt thì tự 'bật lại' (xoá trí nhớ, nhìn lại màn hình từ đầu)."""
        cfg = self.cfg
        self.client = make_client(cfg)
        general = self.mode == "general"
        self.page, self.step = 1, 0
        self.last_call = 0.0
        self.max_steps = int(getattr(self.task, "max_steps", 0) or 0) or (
            cfg.max_steps if self.mode == "study" else cfg.general_max_steps)
        if self.mode == "tools":
            import filetools
            try:
                self.ws = filetools.Workspace(getattr(self.task, "workspace", ""), self.title, self.log)
            except filetools.ToolError as e:
                return "failed", str(e)
            self.log(f"▶ Bắt đầu [làm với file] {self.title} — thư mục {self.ws.root}, model {cfg.model}")
            loop = self._loop_tools
        else:
            self.ex = Executor(self.region, self.stop_event, cfg.wpm_min, cfg.wpm_max, self.log,
                               fast=cfg.fast_mode, input_busy=self.input_busy,
                               allowed_keys=GENERAL_KEYS if general else ALLOWED_KEYS,
                               allow_apps=general and bool(getattr(cfg, "allow_apps", True)),
                               fit_windows=bool(getattr(cfg, "fit_windows", True)))
            self._setup_precision()
            mode_label = "việc chung" if general else "học tập"
            self.log(f"▶ Bắt đầu [{mode_label}] {self.title} — vùng {self.region}, model {cfg.model}, "
                     f"suy nghĩ: {cfg.reasoning}, ảnh {cfg.image_max_width}px"
                     f"{', chế độ nhanh' if cfg.fast_mode else ''}")
            loop = self._loop_general if general else self._loop
        self._event("started", self.title)
        restarts, restart_page, note = 0, self.page, ""
        while True:
            try:
                return loop(note)
            except Finished as f:
                return f.status, f.report
            except (Stopped, QuotaError):
                raise
            except Exception as e:  # noqa: BLE001 — Stuck hoặc lỗi bất ngờ
                if self.stop_event.is_set():
                    raise Stopped()
                why = str(e) or e.__class__.__name__
                if self.page != restart_page:      # sang trang mới thì đếm lại từ đầu
                    restarts, restart_page = 0, self.page
                if not cfg.auto_restart or restarts >= cfg.max_restarts:
                    raise
                restarts += 1
                where = "trên trang này" if self.mode == "study" else "cho việc này"
                self.log(f"↻ Tự khởi động lại ({restarts}/{cfg.max_restarts} {where}) — {why}")
                self._event("restart", why)
                if self.mode == "tools":
                    note = (f"NOTE: the previous attempt got stuck ({why[:200]}). Your step memory was reset; "
                            "files you already changed are still changed. List the workspace again, check what is "
                            "already done and continue with a different approach.")
                elif self.mode == "study":
                    note = (f"NOTE: the previous attempt on this page got stuck ({why[:200]}). Your memory "
                            "was reset. Look at the screenshot carefully and decide fresh what is still "
                            "undone. If something you did earlier seems to have had no effect, use a "
                            "different method (for drag & drop: the click-item-then-click-target fallback; "
                            "for dropdown blanks: click the blank, then pick the option).")
                else:
                    note = (f"NOTE: the previous attempt got stuck ({why[:200]}). Your step memory was "
                            "reset. Look at the screenshot carefully, work out what is already done and "
                            "what remains, and use a different method than before. If you cannot make "
                            "progress, ask the user (need_user) or report blocked.")
                self._sleep(2.0)

    # ------------------------------------------------------------------ dùng chung
    def _observe(self, prev_thumb, unchanged_streak):
        img = capture.grab(self.region)
        th = capture.thumb(img)
        changed = capture.changed(prev_thumb, th)
        unchanged_streak = 0 if changed else unchanged_streak + 1
        return img, th, changed, unchanged_streak

    def _setup_precision(self) -> None:
        """Bấm chính xác (3.0): cách model viết toạ độ (đo bằng "Kiểm tra bấm"), thử lại khi thả trượt."""
        cfg, ex = self.cfg, self.ex
        mode = cfg.coord_mode() if hasattr(cfg, "coord_mode") else "normal"
        ex.coord_mode = mode
        ex.verify_drops = bool(getattr(cfg, "verify_drops", True))
        if ex.verify_drops:
            try:
                import dragmem
                ex.drag_memory = dragmem.DragMemory()
            except Exception:  # noqa: BLE001
                ex.drag_memory = None
        if mode != "normal":
            self.log(f"   (model {cfg.model} viết toạ độ kiểu \"{mode}\" — đã đo khi kiểm tra bấm, tự đổi lại)")

    def _prepare_image(self, img) -> tuple[bytes, str]:
        """Ảnh gửi AI + lời giải thích những gì app vẽ thêm lên ảnh (vòng đỏ chỗ vừa bấm, số id phần tử)."""
        cfg, ex = self.cfg, self.ex
        left, top, w, h = self.region if self.region else (0, 0, img.width, img.height)
        marks, tags = [], []
        if ex is not None and getattr(cfg, "mark_clicks", True):
            n = 0
            for kind, x, y in list(getattr(ex, "marks", None) or [])[-6:]:
                if not (left <= x < left + w and top <= y < top + h):
                    continue
                if kind == "click":
                    n += 1
                marks.append((str(n) if kind == "click" else kind, x - left, y - top))
        if ex is not None:
            ex.marks = []
        if (ex is not None and self.mode == "general" and getattr(cfg, "mark_elements", True)
                and getattr(ex, "elements", None)):
            for e in ex.elements.values():
                if e.kind in capture.TAG_KINDS:
                    x1, y1, x2, y2 = e.rect
                    tags.append((e.id, (x1 - left, y1 - top, x2 - left, y2 - top)))
        jpeg, size = capture.prepare_ex(img, cfg.image_max_width, cfg.draw_grid, marks, tags)
        if ex is not None:
            ex.image_size = size
        lines = [f"Screenshot size: {size[0]}x{size[1]} px. Coordinates use the 0-1000 scale, NOT pixels: "
                 "x = 0 (left edge) … 1000 (right edge), y = 0 (top edge) … 1000 (bottom edge); give x first."]
        if marks:
            lines.append("RED RINGS on this screenshot (drawn by the app, not part of the screen) show exactly where "
                         "your previous step's clicks landed, numbered in order (\"from\"/\"to\" = a drag). If a "
                         "ring is not on what you meant to hit, shift your coordinates by that error this time.")
        if tags:
            lines.append("YELLOW NUMBER TAGS (drawn by the app) are the ids of the UI elements list — act on those "
                         "elements with click_element / set_text / select_element instead of coordinates.")
        return jpeg, "\n" + "\n".join(lines)

    def _call_model(self, system: str, user_text: str, img):
        cfg = self.cfg
        wait = cfg.min_interval - (time.time() - self.last_call)  # giãn cách gọi API cho hợp quota
        if wait > 0:
            self._sleep(wait)
        self.last_call = time.time()
        jpeg = None
        if img is not None:
            jpeg, extra = self._prepare_image(img)
            user_text += extra
        raw = complete_with_retry(self.client, system, user_text, jpeg, self.stop_event, self.log)
        return extract_json(raw)

    def _run_actions(self, data) -> list[str]:
        cfg, ex = self.cfg, self.ex
        actions = data.get("actions") or []
        if not isinstance(actions, list):
            actions = []
        results = []
        self.listened = False
        for a in [a for a in actions if isinstance(a, dict)][:6]:
            if str(a.get("type", "")).strip().lower() == "listen":
                results.append(self._listen(a))   # nghe là thao tác cuối của lượt
                self.listened = True              # màn hình đứng yên khi nghe là bình thường
                break
            try:
                desc = ex.run(a)
                results.append("ok: " + desc)
                self.log("   → " + desc)
            except (OutOfRegion, ValueError, KeyError, TypeError) as e:
                results.append(f"FAILED {a.get('type')}: {e}")
                self.log(f"   ✗ {a.get('type')}: {e}")
            ex._sleep(ex.rng.uniform(*((0.1, 0.25) if cfg.fast_mode else (0.35, 0.8))))
        notes = getattr(ex, "notes", None)
        if notes:
            results.extend(notes)
            ex.notes = []
        return results

    def _listening_on(self) -> bool:
        return bool(getattr(self.cfg, "listen_enabled", True))

    def _system(self, base: str) -> str:
        """Lời nhắc gốc của chế độ (giữ nguyên) + phần hướng dẫn nghe nếu được bật."""
        if not self._listening_on():
            return base
        return with_listening(base, int(getattr(self.cfg, "listen_max_seconds", 180) or 180))

    def _listen(self, a: dict) -> str:
        """Ghi tiếng máy đang phát (bấm nút phát nếu có x, y), chuyển thành chữ, trả về cho AI."""
        import listen
        import voice
        if not self._listening_on():
            return "FAILED listen: listening is turned off in settings — use subtitles or ask the user"
        cap = int(getattr(self.cfg, "listen_max_seconds", 180) or 180)
        try:
            secs = max(3, min(int(float(a.get("seconds") or 90)), cap))
        except (TypeError, ValueError):
            secs = min(90, cap)
        play = None
        if a.get("x") is not None and a.get("y") is not None:
            try:
                play = (float(a["x"]), float(a["y"]))
            except (TypeError, ValueError):
                play = None
        clicked = []

        def start():
            if play:
                try:
                    self.ex.click(*play)
                    clicked.append(True)
                except (OutOfRegion, ValueError, TypeError) as e:
                    clicked.append(f"click failed: {e}")
        self.log(f"   ♪ đang nghe âm thanh máy phát (tối đa {secs}s)…")
        self._event("listening", f"tối đa {secs} giây")
        self.input_busy.set()              # thông báo của app chờ nghe xong mới hiện (không lẫn tiếng "ting")
        try:
            rec = listen.record(secs, self.stop_event, on_start=start, log=self.log)
        except listen.ListenError as e:
            self.log(f"   ✗ listen: {e}")
            return f"FAILED listen: {e}"
        finally:
            self.input_busy.clear()
        if rec.stopped_by == "stop":
            raise Stopped()
        note = f" ({clicked[0]})" if clicked and clicked[0] is not True else ""
        if rec.already_playing and play:
            note += (" (audio was ALREADY playing when listening started, so the play button was NOT clicked — "
                     "clicking it would have paused it)")
            self.log("   ♪ đang có tiếng sẵn — không bấm nút phát (bấm sẽ thành tạm dừng)")
        if not rec.heard:
            self.log(f"   ♪ không nghe thấy âm thanh nào (đã nghe {rec.devices} thiết bị, độ to lớn nhất "
                     f"{rec.peak:.0f})")
            return (f"listen: NOTHING was heard on any speaker/headphone in {listen.WAIT_START:.0f} s" + note + ". "
                    "The audio may not have started (click its play button with x, y — check the screenshot: if it "
                    "now shows a play ▶ icon it is paused), it may be muted inside the player, or it already "
                    "finished. Do not repeat the same listen blindly.")
        try:
            text = voice.transcribe(self.cfg, rec.wav, timeout=180, filename="listen.wav", task="listen")
        except Exception as e:  # noqa: BLE001
            self.log(f"   ✗ không chuyển được âm thanh thành chữ: {e}")
            return f"FAILED listen: heard {rec.seconds:.0f}s of audio but could not transcribe it: {e}"
        why = {"silence": "the audio finished", "max": f"reached the {secs}s limit — it may continue"}.get(
            rec.stopped_by, rec.stopped_by)
        if not text.strip():
            self.log(f"   ♪ có tiếng ({rec.seconds:.0f}s, độ to {rec.peak:.0f}) nhưng bản chép lời trống — có thể chỉ có "
                     "nhạc / không có lời, hoặc model không nghe được âm thanh")
            return (f"listen ({rec.seconds:.0f}s of audio, {why}){note}: sound WAS captured but the transcript came "
                    "back empty — it may be music or sound without speech, or the AI provider cannot transcribe "
                    "audio. Use subtitles if visible, or ask the user.")
        self.log(f"   ♪ nghe được {rec.seconds:.0f}s qua {rec.device or 'loa'}: {text[:160]}")
        self._event("listened", text[:200])
        return f"listen ({rec.seconds:.0f}s of audio, {why}){note}: TRANSCRIPT: {text[:3500] or '(empty)'}"

    # ------------------------------------------------------------------ chế độ Học tập (1.x)
    def _build_user_text(self, changed, history):
        lines = [f"Page #{self.page}, step #{self.step}.",
                 f"Screen changed since your last actions: {'yes' if changed else 'NO'}."]
        notes = [self.cfg.extra_instructions.strip(), getattr(self.task, "instruction", "").strip()]
        notes = [n for n in notes if n]
        if notes:
            lines.append("Extra instructions from the user: " + " ".join(notes))
        lines.append("Step log (oldest first):")
        lines.extend(history or ["(empty — this is the first step)"])
        return "\n".join(lines)

    def _loop(self, note: str) -> tuple[str, str]:
        cfg = self.cfg
        history: deque[str] = deque(maxlen=14)
        if note:
            history.append(note)
        prev_thumb = None
        unchanged_streak = 0
        blocked_streak = 0

        while self.step < self.max_steps:
            if self.stop_event.is_set():
                raise Stopped()
            self._wait_if_paused()
            self.step += 1

            img, prev_thumb, changed, unchanged_streak = self._observe(prev_thumb, unchanged_streak)
            if unchanged_streak >= 6:
                raise Stuck("màn hình không đổi sau 6 bước")

            user_text = self._build_user_text(changed, list(history))
            t0 = time.time()
            try:
                data = self._call_model(self._system(STUDY_PROMPT), user_text, img)
            except QuotaError:
                raise
            except LLMError as e:
                if self.stop_event.is_set():
                    raise Stopped()
                self.log(f"⚠ {e}")
                history.append(f"step {self.step}: (your previous reply was invalid: {str(e)[:120]})")
                continue

            thought = str(data.get("thought", "")).strip()
            status = str(data.get("page_status", "working")).strip().lower()
            if status not in VALID_STATUS:
                status = "working"

            self.log(f"[Trang {self.page} · bước {self.step} · AI {time.time() - t0:.1f}s] {thought}")
            self._event("step", thought, step=self.step, page=self.page)
            self._wait_if_paused()
            results = self._run_actions(data)
            if self.listened:
                prev_thumb, unchanged_streak = None, 0

            history.append(f"step {self.step} [page {self.page}] status={status}; "
                           f"thought={thought[:160]}; actions={' | '.join(results) or 'none'}")

            if status == "next_clicked":
                self.page += 1
                blocked_streak = 0
                history.clear()  # trang mới: trí nhớ cũ chỉ gây nhiễu
                history.append(f"--- moved to page #{self.page}; previous page is finished ---")
                self.log(f"➜ Sang trang {self.page}")
                self._event("progress", f"Đã xong trang {self.page - 1}, sang trang {self.page}")
                if self.page > cfg.max_pages:
                    return "done", f"đã làm đủ {cfg.max_pages} trang"
                self.ex._sleep(1.2 if cfg.fast_mode else 2.5)
            elif status == "all_done":
                return "done", f"AI báo đã làm xong toàn bộ ({self.page} trang)"
            elif status == "blocked":
                blocked_streak += 1
                if blocked_streak >= 3:
                    raise Stuck("AI báo bị kẹt 3 lần liên tiếp: " + thought[:200])
            else:
                blocked_streak = 0
        return "stopped", f"đạt giới hạn {self.max_steps} bước"

    # ------------------------------------------------------------------ chế độ Việc chung
    def _general_user_text(self, changed, history) -> str:
        t = self.task
        lines = ["TASK from the user:", (getattr(t, "instruction", "") or getattr(t, "title", "")).strip()]
        if self.answers:
            lines.append("Questions you asked and the user's answers (always follow these):")
            lines.extend(f"- Q: {q}\n  USER ANSWER: {a}" for q, a in self.answers)
        if self.memory.strip():
            lines.append("What you know about the user (preferences to respect while working):")
            lines.append(self.memory.strip())
        if self._elements_text:
            lines.append("UI elements in your region (from the accessibility tree; prefer click_element / set_text / "
                         "select_element with these ids):")
            lines.append(self._elements_text)
        if self.ex.allow_apps and getattr(self.cfg, "share_window_list", True):
            import apps
            wins = apps.window_summary()
            if wins:
                lines.append("Open windows on the computer (most recent first; use switch_app / open_app):")
                lines.append(wins)
        lines += [f"Step #{self.step} of at most {self.max_steps}.",
                  f"Screen changed since your last actions: {'yes' if changed else 'NO'}.",
                  "Step log (oldest first):"]
        lines.extend(history or ["(empty — this is the first step)"])
        return "\n".join(lines)

    def _read_elements(self) -> None:
        """Đọc phần tử giao diện của cửa sổ trong vùng (nếu bật và app hỗ trợ)."""
        self._elements_text = ""
        self.ex.elements = {}
        if not getattr(self.cfg, "use_uia", True):
            return
        import uia
        if not uia.available():
            return
        t0 = time.time()
        try:
            els = uia.snapshot(self.region, self.ex.focus_point)
        except Exception as e:  # noqa: BLE001
            self.log(f"   (không đọc được cấu trúc giao diện: {e})")
            return
        self.ex.elements = {e.id: e for e in els}
        self._elements_text = uia.describe(els, self.region)
        if els:
            self.log(f"   ⌁ đọc được {len(els)} phần tử giao diện ({time.time() - t0:.1f}s)")

    def _loop_general(self, note: str) -> tuple[str, str]:
        cfg = self.cfg
        system = self._system(general_prompt(cfg.assistant_name, cfg.user_name))
        history: deque[str] = deque(maxlen=16)
        if note:
            history.append(note)
        prev_thumb = None
        unchanged_streak = 0
        blocked_streak = 0

        while self.step < self.max_steps:
            if self.stop_event.is_set():
                raise Stopped()
            self._wait_if_paused()
            self.step += 1

            img, prev_thumb, changed, unchanged_streak = self._observe(prev_thumb, unchanged_streak)
            if unchanged_streak >= 6:
                raise Stuck("màn hình không đổi sau 6 bước")

            self._read_elements()
            t0 = time.time()
            try:
                data = self._call_model(system, self._general_user_text(changed, list(history)), img)
            except QuotaError:
                raise
            except LLMError as e:
                if self.stop_event.is_set():
                    raise Stopped()
                self.log(f"⚠ {e}")
                history.append(f"step {self.step}: (your previous reply was invalid: {str(e)[:120]})")
                continue

            thought = str(data.get("thought", "")).strip()
            status = str(data.get("status", data.get("page_status", "working"))).strip().lower()
            if status not in GENERAL_STATUS:
                status = {"all_done": "done", "next_clicked": "working"}.get(status, "working")
            self.log(f"[Bước {self.step} · AI {time.time() - t0:.1f}s] {thought}")
            self._event("step", thought, step=self.step, status=status)

            if status == "need_user":
                question = str(data.get("question") or thought or "Mình cần bạn xác nhận để làm tiếp.").strip()
                if data.get("actions"):
                    self.log("   (bỏ qua các thao tác đi kèm câu hỏi — chờ bạn trả lời trước)")
                ans = self._ask(question)
                history.append(f"step {self.step}: asked the user: {question[:200]} → USER ANSWER: {ans[:300]}")
                prev_thumb, unchanged_streak, blocked_streak = None, 0, 0
                continue

            self._wait_if_paused()
            results = self._run_actions(data)
            acts = data.get("actions") if isinstance(data.get("actions"), list) else []
            if self.listened or any(isinstance(a, dict) and str(a.get("type", "")).lower() in
                                    ("open_app", "switch_app") for a in acts):
                prev_thumb, unchanged_streak = None, 0  # đổi cửa sổ / vừa nghe: tính lại từ đầu
            history.append(f"step {self.step} status={status}; thought={thought[:160]}; "
                           f"actions={' | '.join(results) or 'none'}")

            report = str(data.get("report") or "").strip()
            if status == "done":
                raise Finished("done", report or thought or "Đã làm xong.")
            if status == "blocked":
                blocked_streak += 1
                if blocked_streak >= 3:
                    raise Finished("blocked", report or thought or "Không làm tiếp được.")
            else:
                blocked_streak = 0
        return "stopped", f"đạt giới hạn {self.max_steps} bước mà chưa xong"

    # ------------------------------------------------------------------ chế độ Làm với file
    def _approve(self, change) -> tuple[bool, str]:
        """Đưa thay đổi cho người dùng xem trước, chờ Cho phép / Từ chối (hoặc bị dừng)."""
        change.backup_note = self.ws.backup_status()
        self.waiting_change = change
        self.waiting_question = "Xin duyệt: " + change.title
        self.log(f"? Xin bạn duyệt: {change.title}")
        self._event("approval", change.title, change=change)
        try:
            while True:
                if self.stop_event.is_set():
                    raise Stopped()
                try:
                    ok, note = self._approvals.get(timeout=0.2)
                except queue.Empty:
                    continue
                self.log(("✓ Bạn cho phép" if ok else "✗ Bạn không cho phép") + (f" — góp ý: {note}" if note else ""))
                self._event("answered", "cho phép" if ok else "từ chối", approved=ok)
                return ok, note
        finally:
            self.waiting_question = ""
            self.waiting_change = None

    def _tool(self, a: dict) -> str:
        """Chạy một công cụ AI yêu cầu; trả về dòng kết quả đưa lại cho AI."""
        import filetools
        ws = self.ws
        typ = str(a.get("type", "")).strip().lower()
        path = str(a.get("path") or ".")
        try:
            if typ == "list_dir":
                self.log(f"   ▤ xem thư mục {path}")
                return f"list_dir {path}:\n" + ws.list_dir(path, a.get("depth") or 2)
            if typ == "read_file" and os.path.splitext(path)[1].lower() in AUDIO_EXT:
                return f"read_file {path} (audio):\n" + self._transcribe_file(path)
            if typ == "read_file":
                self.log(f"   ▤ đọc {path}")
                return f"read_file {path}:\n" + ws.read_file(path, a.get("start") or 1, a.get("lines") or 300,
                                                            a.get("sheet") or "", a.get("start_row") or 1,
                                                            a.get("rows") or 60)
            if typ == "search":
                self.log(f"   ⌕ tìm \"{str(a.get('pattern', ''))[:40]}\" trong {path}")
                return f"search {a.get('pattern', '')!r} in {path}:\n" + ws.search(a.get("pattern"), path,
                                                                                 a.get("glob") or "")
            if typ in ("write_file", "edit_file", "run_python"):
                if typ == "write_file":
                    ch = ws.propose_write(a.get("path"), a.get("content"))
                elif typ == "edit_file":
                    ch = ws.propose_edit(a.get("path"), a.get("old"), a.get("new"), bool(a.get("all")))
                else:
                    ch = ws.propose_run(a.get("code"), a.get("why") or "", a.get("timeout") or 60)
                label = ch.title
                ok, note = self._approve(ch)
                if not ok:
                    return (f"{typ} ({label}): DENIED by the user — nothing was changed."
                            + (f' User says: "{note}"' if note else " (no reason given — ask if unsure)"))
                self._wait_if_paused()
                result = ws.apply(ch, self.stop_event)
                self.log("   → " + result.split("\n", 1)[0])
                return f"{typ} ({label}): {result}"
            return f"FAILED: unknown tool '{typ}'. Use list_dir, read_file, search, write_file, edit_file, run_python."
        except filetools.Cancelled:
            raise Stopped()
        except filetools.ToolError as e:
            self.log(f"   ✗ {typ}: {e}")
            return f"FAILED {typ} {path}: {e}"
        except (OSError, ValueError, TypeError) as e:
            self.log(f"   ✗ {typ}: {e}")
            return f"FAILED {typ} {path}: {e.__class__.__name__}: {e}"

    def _transcribe_file(self, path: str) -> str:
        import filetools
        import voice
        full = self.ws.resolve(path)
        if not os.path.isfile(full):
            raise filetools.ToolError(f"không có file '{path}'")
        if not self._listening_on():
            raise filetools.ToolError("nghe âm thanh đang tắt trong Cài đặt")
        self.log(f"   ♪ nghe file {path}…")
        with open(full, "rb") as f:
            data = f.read()
        try:
            text = voice.transcribe(self.cfg, data, timeout=300, filename=full, task="listen")
        except (voice.VoiceError, LLMError) as e:   # lỗi nghe 1 file không làm hỏng cả việc
            raise filetools.ToolError(f"không chuyển được thành chữ: {e}") from e
        self.log(f"   ♪ {path}: {text[:120]}")
        return "TRANSCRIPT: " + (text[:8000] or "(no speech)")

    def _tools_user_text(self, history: list[tuple[str, list[str]]], listing: str) -> str:
        t = self.task
        lines = ["TASK from the user:", (getattr(t, "instruction", "") or getattr(t, "title", "")).strip(),
                 f"WORKSPACE folder: {self.ws.root}"]
        if self.answers:
            lines.append("Questions you asked and the user's answers (always follow these):")
            lines.extend(f"- Q: {q}\n  USER ANSWER: {a}" for q, a in self.answers)
        if self.memory.strip():
            lines.append("What you know about the user (preferences to respect while working):")
            lines.append(self.memory.strip())
        if listing:
            lines += ["Workspace listing at the start (use list_dir for fresh details):", listing]
        changes = self.ws.summary()
        if changes:
            lines += ["Files changed by you so far:", changes]
        lines += [f"Step #{self.step} of at most {self.max_steps}.", "Step log (oldest first; tool results under each step):"]
        if not history:
            lines.append("(empty — this is the first step)")
        # giữ đầy đủ kết quả của 4 bước gần nhất, bước cũ hơn chỉ giữ phần đầu cho đỡ tốn token
        for i, (head, results) in enumerate(history):
            recent = i >= len(history) - 4
            lines.append(head)
            for r in results:
                lines.append("  → " + (r if recent or len(r) <= 400 else r[:400] + " … (older result shortened)"))
        return "\n".join(lines)

    def _loop_tools(self, note: str) -> tuple[str, str]:
        cfg = self.cfg
        system = tools_prompt(cfg.assistant_name, cfg.user_name) + (TOOLS_AUDIO_NOTE if self._listening_on() else "")
        history: list[tuple[str, list[str]]] = []
        if note:
            history.append((note, []))
        try:
            listing = self.ws.list_dir(".", 2)
        except Exception as e:  # noqa: BLE001
            listing = f"(không liệt kê được: {e})"
        blocked_streak = 0
        idle_streak = 0
        while self.step < self.max_steps:
            if self.stop_event.is_set():
                raise Stopped()
            self._wait_if_paused()
            self.step += 1
            t0 = time.time()
            try:
                data = self._call_model(system, self._tools_user_text(history, listing), None)
            except QuotaError:
                raise
            except LLMError as e:
                if self.stop_event.is_set():
                    raise Stopped()
                self.log(f"⚠ {e}")
                history.append((f"step {self.step}: (your previous reply was invalid: {str(e)[:120]})", []))
                continue
            listing = ""   # danh sách ban đầu chỉ gửi lần đầu
            thought = str(data.get("thought", "")).strip()
            status = str(data.get("status", "working")).strip().lower()
            if status not in GENERAL_STATUS:
                status = {"all_done": "done"}.get(status, "working")
            self.log(f"[Bước {self.step} · AI {time.time() - t0:.1f}s] {thought}")
            self._event("step", thought, step=self.step, status=status)

            if status == "need_user":
                question = str(data.get("question") or thought or "Mình cần bạn xác nhận để làm tiếp.").strip()
                ans = self._ask(question)
                history.append((f"step {self.step}: asked the user: {question[:200]} → USER ANSWER: {ans[:300]}", []))
                blocked_streak = 0
                continue

            acts = data.get("actions") if isinstance(data.get("actions"), list) else []
            acts = [a for a in acts if isinstance(a, dict)][:4]
            results = []
            for a in acts:
                if self.stop_event.is_set():
                    raise Stopped()
                results.append(self._tool(a))
            history.append((f"step {self.step} status={status}; thought={thought[:200]}", results))
            if len(history) > 30:
                history = history[-30:]

            report = str(data.get("report") or "").strip()
            if status == "done":
                text = report or thought or "Đã làm xong."
                changes = self.ws.summary()
                if changes:
                    text += "\n\n" + changes
                if self.ws.backup_dir:
                    text += "\n(Đã sao lưu thư mục trước khi sửa — khôi phục được trong mục Công việc.)"
                raise Finished("done", text)
            if status == "blocked":
                blocked_streak += 1
                if blocked_streak >= 3:
                    raise Finished("blocked", report or thought or "Không làm tiếp được.")
            else:
                blocked_streak = 0
            idle_streak = 0 if acts else idle_streak + 1
            if idle_streak >= 4:
                raise Stuck("AI không dùng công cụ nào trong 4 bước liền")
        return "stopped", f"đạt giới hạn {self.max_steps} bước mà chưa xong"
