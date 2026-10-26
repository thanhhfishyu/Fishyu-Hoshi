"""Vòng lặp chính: chụp vùng -> hỏi AI -> thực hiện thao tác -> lặp lại."""
from __future__ import annotations

import threading
import time
from collections import deque

import capture
from actions import Executor, OutOfRegion, Stopped
from llm import LLMError, QuotaError, complete_with_retry, extract_json, make_client

SYSTEM_PROMPT = """You are an automation agent operating ONLY inside one rectangular region of a Windows screen. The region shows the user's own self-study app. Each turn you receive a screenshot of that region (nothing outside it is visible or reachable) plus a log of your previous steps.

On each page, work in this order:
1. VIDEOS: if a video has not been started, click its play button once. You do NOT need to watch it. Once it is playing or was already played, treat it as done and move on.
2. QUESTIONS: answer every question on the page as correctly as possible using your own knowledge. Work out the input method from the screenshot (radio buttons, checkboxes, dropdowns, text fields, matching, ordering, drag targets, etc.) and plan the clicks/typing it needs. For multi-select questions choose ALL correct options. If a question has its own Submit/Check button, press it after answering.
   DRAG & DROP (matching, ordering/sorting, dragging words into blanks, grouping into categories, sliders): use "drag" from the CENTER of the item to the CENTER of the target slot. Plan the full mapping first (which item goes where), then do it. If dropping makes the remaining items shift/reflow (e.g. a word bank that shrinks), do only ONE or TWO drags per turn and re-check the new screenshot before the next. For "connect with lines" matching, drag from one item's dot/handle to the other's. If a drag had no visible effect, try the click-click fallback: click the item, then click the target.
3. WRITING: click inside the text box first, then use one "type" action containing the complete answer. Write in the language of the prompt, follow any length or format requirement, and produce well-structured, natural text.
4. Scroll down to make sure nothing on the page is left. When EVERYTHING on the page is done, click the button that goes to the next page/lesson (e.g. "Next", "Tiếp theo", "Bài tiếp", "Continue", "Hoàn thành") and set page_status to "next_clicked".
5. If everything is done and there is no next button, set page_status to "all_done".

Rules:
- Coordinates: x and y are numbers from 0 to 1000, normalized to the screenshot width and height ((0,0) = top-left, (1000,1000) = bottom-right). Aim at the center of the target.
- At most 6 actions per turn. Any action that changes the layout (scroll, opening a dropdown, submit, page navigation) must be the LAST action of the turn so you can look at the result first.
- Before pressing a Submit/Check button after drag & drop, verify in the screenshot that every item sits in the slot you intended.
- Dropdowns: click to open, then prefer keyboard (arrow keys + "enter") because the opened list may fall outside the region.
- Allowed keys: enter, tab, shift+tab, backspace, delete, space, esc, up, down, left, right, page_up, page_down, home, end, ctrl+a, ctrl+home, ctrl+end.
- Only touch elements of the lesson. Never click browser/OS controls, account, logout, delete, settings or payment elements.
- Use the step log to avoid redoing work. If your last actions had no visible effect, try a different approach instead of repeating it.
- If you are stuck (login wall, captcha, error page, nothing to do) set page_status to "blocked" and explain why.

Reply with ONLY one JSON object, no prose:
{
  "thought": "short Vietnamese description of what you see and your plan",
  "page_status": "working" | "next_clicked" | "all_done" | "blocked",
  "actions": [
    {"type": "click", "x": 500, "y": 300, "label": "what is clicked"},
    {"type": "double_click", "x": 0, "y": 0, "label": "..."},
    {"type": "drag", "x": 200, "y": 300, "to_x": 700, "to_y": 320, "label": "item -> target"},
    {"type": "type", "text": "text to type"},
    {"type": "key", "key": "enter"},
    {"type": "scroll", "x": 500, "y": 500, "direction": "down", "amount": 5},
    {"type": "wait", "seconds": 2}
  ]
}"""

VALID_STATUS = {"working", "next_clicked", "all_done", "blocked"}


class Stuck(Exception):
    """AI bị kẹt nhưng có thể gỡ bằng cách làm lại với trí nhớ sạch."""


class Agent(threading.Thread):
    def __init__(self, cfg, log, on_finish=None):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.log = log
        self.on_finish = on_finish
        self.stop_event = threading.Event()
        self.client = None

    def stop(self):
        self.stop_event.set()

    # ------------------------------------------------------------------
    def _build_user_text(self, changed, history):
        lines = [f"Page #{self.page}, step #{self.step}.",
                 f"Screen changed since your last actions: {'yes' if changed else 'NO'}."]
        if self.cfg.extra_instructions.strip():
            lines.append("Extra instructions from the user: " + self.cfg.extra_instructions.strip())
        lines.append("Step log (oldest first):")
        lines.extend(history or ["(empty — this is the first step)"])
        return "\n".join(lines)

    def run(self):
        reason = "kết thúc"
        try:
            reason = self._supervise()
        except Stopped:
            reason = "đã dừng theo yêu cầu"
        except QuotaError as e:
            reason = str(e)
        except Stuck as e:
            reason = f"vẫn bị kẹt sau {self.cfg.max_restarts} lần tự khởi động lại — {e}"
        except Exception as e:  # noqa: BLE001 — báo mọi lỗi lên giao diện
            reason = f"lỗi: {e}"
        finally:
            u = getattr(self.client, "usage", None)
            if u and u["calls"]:
                self.log(f"Σ {u['calls']} lần gọi AI · {u['in']:,} token vào · {u['out']:,} token ra")
            self.log(f"■ Dừng: {reason}")
            if self.on_finish:
                self.on_finish()

    def _supervise(self) -> str:
        """Chạy vòng lặp; khi bị kẹt thì tự 'bật lại' (xoá trí nhớ, nhìn lại màn hình từ đầu)."""
        cfg = self.cfg
        self.region = tuple(cfg.region)
        self.client = make_client(cfg)
        self.ex = Executor(self.region, self.stop_event, cfg.wpm_min, cfg.wpm_max, self.log,
                           fast=cfg.fast_mode)
        self.page, self.step = 1, 0
        self.last_call = 0.0
        self.log(f"▶ Bắt đầu — vùng {self.region}, model {cfg.model}, suy nghĩ: {cfg.reasoning}, "
                 f"ảnh {cfg.image_max_width}px{', chế độ nhanh' if cfg.fast_mode else ''}")
        restarts, restart_page, note = 0, self.page, ""
        while True:
            try:
                return self._loop(note)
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
                self.log(f"↻ Tự khởi động lại ({restarts}/{cfg.max_restarts} trên trang này) — {why}")
                note = (f"NOTE: the previous attempt on this page got stuck ({why[:200]}). Your memory "
                        "was reset. Look at the screenshot carefully and decide fresh what is still "
                        "undone. If something you did earlier seems to have had no effect, use a "
                        "different method (for drag & drop: the click-item-then-click-target fallback; "
                        "for dropdown blanks: click the blank, then pick the option).")
                self.ex._sleep(2.0)

    def _loop(self, note: str) -> str:
        cfg, ex = self.cfg, self.ex
        history: deque[str] = deque(maxlen=14)
        if note:
            history.append(note)
        prev_thumb = None
        unchanged_streak = 0
        blocked_streak = 0

        while self.step < cfg.max_steps:
            if self.stop_event.is_set():
                raise Stopped()
            self.step += 1

            img = capture.grab(self.region)
            th = capture.thumb(img)
            changed = capture.changed(prev_thumb, th)
            prev_thumb = th
            unchanged_streak = 0 if changed else unchanged_streak + 1
            if unchanged_streak >= 6:
                raise Stuck("màn hình không đổi sau 6 bước")

            # giãn cách gọi API cho hợp quota
            wait = cfg.min_interval - (time.time() - self.last_call)
            if wait > 0:
                ex._sleep(wait)
            self.last_call = time.time()

            jpeg = capture.prepare(img, cfg.image_max_width, cfg.draw_grid)
            user_text = self._build_user_text(changed, list(history))
            t0 = time.time()
            try:
                raw = complete_with_retry(self.client, SYSTEM_PROMPT, user_text, jpeg,
                                          self.stop_event, self.log)
                data = extract_json(raw)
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
            actions = data.get("actions") or []
            if not isinstance(actions, list):
                actions = []
            actions = [a for a in actions if isinstance(a, dict)][:6]

            self.log(f"[Trang {self.page} · bước {self.step} · AI {time.time() - t0:.1f}s] {thought}")
            results = []
            for a in actions:
                try:
                    desc = ex.run(a)
                    results.append("ok: " + desc)
                    self.log("   → " + desc)
                except (OutOfRegion, ValueError, KeyError, TypeError) as e:
                    results.append(f"FAILED {a.get('type')}: {e}")
                    self.log(f"   ✗ {a.get('type')}: {e}")
                ex._sleep(ex.rng.uniform(*((0.1, 0.25) if cfg.fast_mode else (0.35, 0.8))))

            history.append(f"step {self.step} [page {self.page}] status={status}; "
                           f"thought={thought[:160]}; actions={' | '.join(results) or 'none'}")

            if status == "next_clicked":
                self.page += 1
                blocked_streak = 0
                history.clear()  # trang mới: trí nhớ cũ chỉ gây nhiễu
                history.append(f"--- moved to page #{self.page}; previous page is finished ---")
                self.log(f"➜ Sang trang {self.page}")
                if self.page > cfg.max_pages:
                    return f"đã làm đủ {cfg.max_pages} trang"
                ex._sleep(1.2 if cfg.fast_mode else 2.5)
            elif status == "all_done":
                return "AI báo đã làm xong toàn bộ"
            elif status == "blocked":
                blocked_streak += 1
                if blocked_streak >= 3:
                    raise Stuck("AI báo bị kẹt 3 lần liên tiếp: " + thought[:200])
            else:
                blocked_streak = 0
        return f"đạt giới hạn {cfg.max_steps} bước"
