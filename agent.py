"""Vòng lặp làm việc: chụp vùng -> hỏi AI -> thực hiện thao tác -> lặp lại.

Hai chế độ:
- "study"   — tự học (giữ nguyên cách làm của bản 1.x): làm hết trang rồi bấm sang trang mới.
- "general" — việc bất kỳ người dùng giao: tự làm, hỏi lại khi cần, báo cáo khi xong.
"""
from __future__ import annotations

import queue
import threading
import time
from collections import deque

import capture
from actions import ALLOWED_KEYS, GENERAL_KEYS, Executor, OutOfRegion, Stopped
from llm import LLMError, QuotaError, complete_with_retry, extract_json, make_client
from prompts import STUDY_PROMPT, general_prompt

# giữ tên cũ để mã/bản vá viết cho 1.x vẫn import được
SYSTEM_PROMPT = STUDY_PROMPT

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
        self.region = tuple(region or cfg.region)
        self.input_busy = input_busy or threading.Event()
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()     # bật = tạm dừng giữa hai bước
        self.memory = memory                      # điều trợ lý biết về người dùng (cho Việc chung)
        self.client = None
        self.outcome: tuple[str, str] = ("stopped", "chưa chạy")
        self._answers: queue.Queue[str] = queue.Queue()
        self.waiting_question = ""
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
        except QuotaError as e:
            status, reason = "failed", str(e)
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
        self.ex = Executor(self.region, self.stop_event, cfg.wpm_min, cfg.wpm_max, self.log,
                           fast=cfg.fast_mode, input_busy=self.input_busy,
                           allowed_keys=GENERAL_KEYS if general else ALLOWED_KEYS,
                           allow_apps=general and bool(getattr(cfg, "allow_apps", True)),
                           fit_windows=bool(getattr(cfg, "fit_windows", True)))
        self.page, self.step = 1, 0
        self.last_call = 0.0
        self.max_steps = int(getattr(self.task, "max_steps", 0) or 0) or (
            cfg.general_max_steps if self.mode == "general" else cfg.max_steps)
        mode_label = "việc chung" if self.mode == "general" else "học tập"
        self.log(f"▶ Bắt đầu [{mode_label}] {self.title} — vùng {self.region}, model {cfg.model}, "
                 f"suy nghĩ: {cfg.reasoning}, ảnh {cfg.image_max_width}px"
                 f"{', chế độ nhanh' if cfg.fast_mode else ''}")
        self._event("started", self.title)
        loop = self._loop_general if self.mode == "general" else self._loop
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
                if self.mode == "study":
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
                self.ex._sleep(2.0)

    # ------------------------------------------------------------------ dùng chung
    def _observe(self, prev_thumb, unchanged_streak):
        img = capture.grab(self.region)
        th = capture.thumb(img)
        changed = capture.changed(prev_thumb, th)
        unchanged_streak = 0 if changed else unchanged_streak + 1
        return img, th, changed, unchanged_streak

    def _call_model(self, system: str, user_text: str, img):
        cfg = self.cfg
        wait = cfg.min_interval - (time.time() - self.last_call)  # giãn cách gọi API cho hợp quota
        if wait > 0:
            self.ex._sleep(wait)
        self.last_call = time.time()
        jpeg = capture.prepare(img, cfg.image_max_width, cfg.draw_grid)
        raw = complete_with_retry(self.client, system, user_text, jpeg, self.stop_event, self.log)
        return extract_json(raw)

    def _run_actions(self, data) -> list[str]:
        cfg, ex = self.cfg, self.ex
        actions = data.get("actions") or []
        if not isinstance(actions, list):
            actions = []
        results = []
        for a in [a for a in actions if isinstance(a, dict)][:6]:
            try:
                desc = ex.run(a)
                results.append("ok: " + desc)
                self.log("   → " + desc)
            except (OutOfRegion, ValueError, KeyError, TypeError) as e:
                results.append(f"FAILED {a.get('type')}: {e}")
                self.log(f"   ✗ {a.get('type')}: {e}")
            ex._sleep(ex.rng.uniform(*((0.1, 0.25) if cfg.fast_mode else (0.35, 0.8))))
        return results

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
                data = self._call_model(STUDY_PROMPT, user_text, img)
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
        system = general_prompt(cfg.assistant_name, cfg.user_name)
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
            if any(isinstance(a, dict) and str(a.get("type", "")).lower() in ("open_app", "switch_app")
                   for a in acts):
                prev_thumb, unchanged_streak = None, 0  # đổi cửa sổ: màn hình mới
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
