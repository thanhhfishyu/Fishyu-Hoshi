"""Cửa sổ "Kiểm tra AI bấm có chuẩn không" (Kết nối AI → Tốc độ & chất lượng)."""
from __future__ import annotations

import copy
import random
import threading
import time
import tkinter as tk
from tkinter import ttk

import calibrate as cal
import capture
import llm
import winutil


class CalibrateMixin:
    """Gộp vào App. Dùng self.root, self.cfg, self.theme, self.ui, self.log."""

    def _open_calibration(self):
        cfg = self.cfg
        if getattr(self, "_cal_win", None) is not None and self._cal_win.winfo_exists():
            self._cal_win.lift()
            return
        if self.agent and self.agent.is_alive():
            from tkinter import messagebox
            messagebox.showinfo("Kiểm tra bấm", "Đợi trợ lý làm xong việc hiện tại rồi kiểm tra nhé.")
            return
        c = self.theme.c
        win = tk.Toplevel(self.root)
        self._cal_win = win
        win.title("Kiểm tra AI bấm có chuẩn không")
        win.configure(bg=c["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        outer = ttk.Frame(win, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Kiểm tra AI bấm có chuẩn không", style="H1.TLabel").pack(anchor="w")
        ttk.Label(outer, text=f"Model {cfg.model}. Đừng di chuột trong lúc kiểm tra (khoảng 20–40 giây, gọi AI 3 lần).",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        W, H = 640, 340
        cv = tk.Canvas(outer, width=W, height=H, bg="#f7f7fb", highlightthickness=0)
        cv.pack()
        rng = random.Random()
        for _ in range(14):    # vài hình gây nhiễu cho giống màn hình thật
            x, y = rng.randint(10, W - 60), rng.randint(10, H - 30)
            cv.create_rectangle(x, y, x + rng.randint(30, 90), y + rng.randint(12, 24), fill="#e3e3ec", outline="")
        targets = cal.layout(W, H, rng)
        for t in targets:
            col = "#%02x%02x%02x" % cal.COLORS[t.label]
            cv.create_oval(t.x - t.r, t.y - t.r, t.x + t.r, t.y + t.r, fill=col, outline="")
            cv.create_text(t.x, t.y, text=t.label, fill="white", font=("Segoe UI", 11, "bold"))
        status = ttk.Label(outer, text="Đang chuẩn bị…", style="Muted.TLabel", wraplength=W, justify="left")
        status.pack(anchor="w", pady=(10, 0))
        result = ttk.Label(outer, text="", wraplength=W, justify="left")
        result.pack(anchor="w", pady=(6, 0))
        btns = ttk.Frame(outer)
        btns.pack(fill="x", pady=(10, 0))
        stop = threading.Event()

        def close():
            stop.set()
            win.destroy()
        ttk.Button(btns, text="Đóng", command=close).pack(side="right")
        win.protocol("WM_DELETE_WINDOW", close)
        clicks: list[tuple[int, int]] = []
        cv.bind("<Button-1>", lambda e: clicks.append((e.x_root, e.y_root)))

        def say(text):
            self.ui(lambda: status.winfo_exists() and status.configure(text=text))

        def region():
            return (cv.winfo_rootx(), cv.winfo_rooty(), W, H)

        def work():
            ccfg = copy.deepcopy(cfg)
            time.sleep(0.8)
            reg = region()
            lines = []
            # ---- 1. máy: ảnh chụp & chuột
            if winutil.IS_WIN:
                say("1/2 · Kiểm tra ảnh chụp và chuột của máy (không cần AI)…")
                try:
                    img = capture.grab(reg)
                    a = targets[0]
                    off = cal.pipeline_offset(img, cal.COLORS[a.label], (a.x, a.y))
                    exp = (reg[0] + a.x, reg[1] + a.y)
                    winutil.mouse_move_abs(*exp)
                    time.sleep(0.15)
                    winutil.mouse_left(True)
                    winutil.mouse_left(False)
                    time.sleep(0.4)
                    got = clicks[-1] if clicks else None
                    cap_ok = off is not None and abs(off[0]) <= 3 and abs(off[1]) <= 3
                    click_ok = got is not None and abs(got[0] - exp[0]) <= 2 and abs(got[1] - exp[1]) <= 2
                    if cap_ok and click_ok:
                        lines.append("✓ Máy: ảnh chụp và chuột khớp nhau (lệch ≤ 2 px).")
                    else:
                        lines.append("✗ Máy: " + ("ảnh chụp lệch " + (f"{off[0]:+.0f}, {off[1]:+.0f} px" if off else
                                                                       "không thấy hình") + "; " if not cap_ok else "")
                                     + ("chuột tới " + (f"lệch {got[0] - exp[0]:+d}, {got[1] - exp[1]:+d} px" if got else
                                                        "không bấm được vào khung") if not click_ok else "")
                                     + f". Thường do phóng to màn hình (đang {winutil.dpi_scale():.0%}) hoặc nhiều "
                                       "màn hình khác tỉ lệ — thử đặt cùng tỉ lệ, hoặc chạy app trên màn hình chính.")
                except Exception as e:  # noqa: BLE001
                    lines.append(f"(Không kiểm tra được phần máy: {e})")
                self.ui(lambda: result.configure(text="\n".join(lines)))
            if stop.is_set():
                return
            # ---- 2. model AI
            if not ccfg.api_key:
                say("Cần nhập API key ở trên trước khi kiểm tra model.")
                return
            client = llm.make_client(ccfg)
            samples: list[cal.Sample] = []
            size = (W, H)
            last = 0.0
            for i, t in enumerate(targets[1:4], 1):
                if stop.is_set():
                    return
                say(f"2/2 · Hỏi AI tìm hình \"{t.label}\" ({i}/3)…")
                wait = ccfg.min_interval - (time.time() - last)
                if wait > 0:
                    time.sleep(wait)
                last = time.time()
                try:
                    img = capture.grab(region())
                    jpeg, size = capture.prepare_ex(img, ccfg.image_max_width, ccfg.draw_grid)
                    raw = llm.complete_with_retry(client, cal.SYSTEM, cal.user_text(t.label, size), jpeg, stop,
                                                  self.log, max_retries=2)
                    got = cal.parse_point(llm.extract_json(raw))
                except Exception as e:  # noqa: BLE001
                    lines.append(f"✗ AI lỗi khi tìm \"{t.label}\": {str(e)[:200]}")
                    self.ui(lambda: result.configure(text="\n".join(lines)))
                    continue
                samples.append(cal.Sample(t.label, (t.x * 1000 / W, t.y * 1000 / H), got))
            rep = cal.analyze(samples, size, (W, H))
            if samples:
                key = f"{ccfg.provider}|{ccfg.model}"
                modes = dict(self.cfg.coord_modes or {})
                if rep.mode == "normal":
                    modes.pop(key, None)
                else:
                    modes[key] = rep.mode
                self.cfg.coord_modes = modes
                self.cfg.save()
                lines.append(f"{'✓' if rep.mean_px <= 22 else '✗'} AI ({ccfg.model}): {rep.verdict} — lệch trung bình "
                             f"{rep.mean_px:.0f} px, trúng {rep.hits}/{rep.total} hình.")
                if rep.advice:
                    lines.append(rep.advice)

                def draw():
                    if not cv.winfo_exists():
                        return
                    for s in samples:      # dấu × chỗ AI chỉ (đã đổi theo cách viết toạ độ của model)
                        x, y = cal.convert_coords(*s.got, rep.mode, size)
                        px, py = x / 1000 * W, y / 1000 * H
                        cv.create_line(px - 7, py - 7, px + 7, py + 7, fill="black", width=2)
                        cv.create_line(px - 7, py + 7, px + 7, py - 7, fill="black", width=2)
                        cv.create_text(px + 12, py - 10, text=s.label, fill="black", font=("Segoe UI", 9))
                self.ui(draw)
            self.log("Kiểm tra bấm: " + " | ".join(lines))
            say("Xong. Dấu × là chỗ AI chỉ.")
            self.ui(lambda: result.winfo_exists() and result.configure(text="\n".join(lines)))
            self.ui(lambda: getattr(self, "_coord_status", lambda: None)())

        win.after(300, lambda: threading.Thread(target=work, daemon=True).start())

    def _coord_status(self):
        lbl = getattr(self, "lbl_coord", None)
        if lbl is None or not lbl.winfo_exists():
            return
        mode = self.cfg.coord_mode()
        text = {"normal": "", "swap": "Model này: đang tự đảo toạ độ [y, x] (đo khi kiểm tra bấm).",
                "pixels": "Model này: đang tự đổi toạ độ pixel sang thang 0–1000 (đo khi kiểm tra bấm)."}[mode]
        lbl.configure(text=text)
