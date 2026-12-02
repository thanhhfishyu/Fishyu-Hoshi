"""Trang Công việc: danh sách việc, chi tiết, duyệt thay đổi, khôi phục; hộp thoại giao việc."""
from __future__ import annotations

import datetime as dt
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import TYPE_CHECKING

from agent import Agent
from approve import ApprovalDialog
from config import ASSISTANT_DEFAULT
from tasks import FINAL, MODES, REGION_MODES, REPEATS, TIME_FMT, Task, parse_schedule
from theme import card
from widgets import HintText, labeled

if TYPE_CHECKING:
    from app import App


class TasksMixin:
    """Trang Công việc (trộn vào App)."""

    # ================================================================ trang Công việc
    def _page_tasks(self, page):
        def right(h):
            ttk.Button(h, text="+  Giao việc mới", style="Accent.TButton",
                       command=lambda: TaskDialog(self, None)).pack(side="right")
            ttk.Button(h, text="Dọn việc đã xong", style="Ghost.TButton", command=self._clear_finished
                       ).pack(side="right", padx=(0, 8))
        self._header(page, "Công việc", "Giao việc như cho một đồng nghiệp: mô tả bằng lời, hẹn giờ nếu muốn. "
                     "Việc làm lần lượt theo thứ tự trong danh sách.", right)

        reg = card(page, self.theme, padding=(16, 10))
        reg.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(reg, text="Vùng làm việc mặc định:", style="CardBold.TLabel").pack(side="left")
        self.lbl_region_tasks = ttk.Label(reg, text="", style="Card.TLabel")
        self.lbl_region_tasks.pack(side="left", padx=(8, 0))
        ttk.Button(reg, text="Hiện vùng", style="Ghost.TButton", command=self._show_region).pack(side="right")
        ttk.Button(reg, text="Chọn vùng", command=self._pick_region).pack(side="right", padx=(0, 6))

        body = ttk.Frame(page)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="taskcols")
        body.columnconfigure(1, weight=2, uniform="taskcols")
        body.rowconfigure(0, weight=1)

        lst = card(body, self.theme, padding=0)
        lst.outer.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        cols = ("mode", "when", "status")
        self.tree = ttk.Treeview(lst, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="  Việc", anchor="w")
        self.tree.heading("mode", text="Chế độ", anchor="w")
        self.tree.heading("when", text="Hẹn giờ", anchor="w")
        self.tree.heading("status", text="Trạng thái", anchor="w")
        self.tree.column("#0", width=200, minwidth=140, stretch=True)
        self.tree.column("mode", width=86, minwidth=70, stretch=False)
        self.tree.column("when", width=104, minwidth=80, stretch=False)
        self.tree.column("status", width=104, minwidth=80, stretch=False)
        c = self.theme.c
        for st, color in (("done", c["success"]), ("failed", c["danger"]), ("blocked", c["warning"]),
                          ("running", c["accent"]), ("waiting", c["accent"]), ("stopped", c["muted"])):
            self.tree.tag_configure(st, foreground=color)
        tsb = ttk.Scrollbar(lst, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tsb.set)
        tsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=6)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_task_detail())
        self.tree.bind("<Double-1>", lambda e: self._edit_selected())
        self.tasks_empty = ttk.Label(lst, style="CardMuted.TLabel", justify="center",
                                     text="Chưa có việc nào.\nBấm \"+ Giao việc mới\", hoặc nhờ trong "
                                          "mục Trò chuyện.")

        det = card(body, self.theme)
        det.outer.grid(row=0, column=1, sticky="nsew")
        det.columnconfigure(0, weight=1)
        self.d_title = ttk.Label(det, text="", style="CardH2.TLabel", wraplength=300, justify="left")
        self.d_title.grid(row=0, column=0, sticky="w")
        self.d_meta = ttk.Label(det, text="", style="CardMuted.TLabel", wraplength=300, justify="left")
        self.d_meta.grid(row=1, column=0, sticky="w", pady=(2, 8))
        det.bind("<Configure>", lambda e: [w.configure(wraplength=max(160, e.width - 40))
                                           for w in (self.d_title, self.d_meta)])
        self.d_text = tk.Text(det, height=8, width=30, wrap="word", state="disabled",
                              **{**self.theme.text_opts("log"), "highlightthickness": 0})
        self.d_text.grid(row=2, column=0, sticky="nsew")
        det.rowconfigure(2, weight=1)
        self.d_btns = ttk.Frame(det, style="Card.TFrame")
        self.d_btns.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        self.b_run = ttk.Button(self.d_btns, text="▶ Làm ngay", style="Accent.TButton", command=self._run_selected)
        self.b_answer = ttk.Button(self.d_btns, text="↩ Trả lời câu hỏi", style="Accent.TButton",
                                   command=self._answer_dialog)
        self.b_edit = ttk.Button(self.d_btns, text="Sửa", command=self._edit_selected)
        self.b_retry = ttk.Button(self.d_btns, text="Làm lại", command=self._retry_selected)
        self.d_moves = moves = ttk.Frame(det, style="Card.TFrame")
        moves.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(moves, text="↑", width=3, style="Ghost.TButton", command=lambda: self._move_selected(-1)
                   ).pack(side="left")
        ttk.Button(moves, text="↓", width=3, style="Ghost.TButton", command=lambda: self._move_selected(1)
                   ).pack(side="left")
        ttk.Label(moves, text="thứ tự làm", style="CardMuted.TLabel").pack(side="left", padx=(4, 0))
        self.b_del = ttk.Button(moves, text="Xoá", style="Ghost.TButton", command=self._delete_selected)
        self.d_restore = ttk.Frame(det, style="Card.TFrame")
        self.d_restore.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        self.b_restore = ttk.Button(self.d_restore, text="↶ Khôi phục file như trước khi làm", style="Ghost.TButton",
                                    command=self._restore_selected)

    def _selected_task(self) -> Task | None:
        sel = self.tree.selection() if hasattr(self, "tree") else ()
        return self.tasks.get(sel[0]) if sel else None

    def _refresh_tasks(self):
        if not hasattr(self, "tree"):
            return
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for t in self.tasks.items:
            icon = {"done": "✓", "failed": "✕", "blocked": "!", "running": "▶", "waiting": "?",
                    "stopped": "■"}.get(t.status, "•")
            self.tree.insert("", "end", iid=t.id, text=f"  {icon}  {t.title}",
                             values=(MODES.get(t.mode, t.mode), t.display_when(), t.display_status()),
                             tags=(t.status,))
        if not self.tasks.items:
            self.tasks_empty.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.tasks_empty.place_forget()
        keep = [k for k in keep if self.tasks.get(k)]
        if keep:
            self.tree.selection_set(keep)
        elif self.tasks.items:
            self.tree.selection_set(self.tasks.items[-1].id)
        self._show_task_detail()
        self._update_region_label()

    def _show_task_detail(self):
        t = self._selected_task()
        for b in (self.b_run, self.b_answer, self.b_edit, self.b_retry, self.b_restore, self.b_del):
            b.pack_forget()
        self.d_text.configure(state="normal")
        self.d_text.delete("1.0", "end")
        if not t:
            self.d_title.configure(text="Chọn một việc để xem chi tiết")
            self.d_meta.configure(text="")
            self.d_text.configure(state="disabled")
            return
        self.d_title.configure(text=t.title)
        if t.mode == "tools":
            where = os.path.basename(t.workspace.rstrip("\\/")) or t.workspace
        elif t.mode == "browser":
            where = "làm ngầm, không đụng chuột"
        else:
            where = REGION_MODES.get(t.region_mode, "")
        meta = [MODES.get(t.mode, t.mode), t.display_status(), where]
        if t.when():
            meta.append("hẹn " + t.display_when())
        if t.repeat != "none":
            meta.append(REPEATS.get(t.repeat, ""))
        if t.finished:
            meta.append("xong lúc " + t.finished[11:])
        self.d_meta.configure(text=" · ".join(m for m in meta if m))
        if t.mode == "tools" and t.workspace:
            self.d_text.insert("end", "Thư mục: " + t.workspace + "\n\n")
        if t.mode == "browser" and t.url:
            self.d_text.insert("end", "Trang bắt đầu: " + t.url + "\n\n")
        if t.question:
            self.d_text.insert("end", "? Đang hỏi bạn:\n" + t.question + "\n\n")
        if t.result:
            self.d_text.insert("end", "✎ Báo cáo:\n" + t.result + "\n\n")
        self.d_text.insert("end", "Yêu cầu:\n" + (t.instruction or t.title))
        self.d_text.configure(state="disabled")
        running = self.current is not None and self.current.id == t.id
        if t.status == "waiting" and running:
            self.b_answer.configure(text="✓ Xem & duyệt" if t.question.startswith("Xin duyệt") else
                                    "↩ Trả lời câu hỏi")
            self.b_answer.pack(side="left")
        elif t.status == "pending":
            self.b_run.pack(side="left")
        if t.status in FINAL:
            self.b_retry.pack(side="left", padx=(6, 0))
            if t.mode == "tools" and t.backup and os.path.isdir(t.backup):
                self.b_restore.pack(side="left")
        if not running:
            self.b_edit.pack(side="left", padx=(6, 0))
            self.b_del.pack(side="right")  # nằm ở hàng dưới, cạnh nút đổi thứ tự

    def _run_selected(self):
        t = self._selected_task()
        if t and t.status == "pending":
            t.schedule = ""
            self.tasks.save()
            self._start_task(t)

    def _retry_selected(self):
        t = self._selected_task()
        if not t or (self.current and self.current.id == t.id):
            return
        t.status, t.result, t.question, t.finished = "pending", "", "", ""
        self.tasks.save()
        self._after_new_task(t, start=True)

    def _edit_selected(self):
        t = self._selected_task()
        if t and not (self.current and self.current.id == t.id):
            TaskDialog(self, t)

    def _delete_selected(self):
        t = self._selected_task()
        if t and not (self.current and self.current.id == t.id):
            if messagebox.askyesno("Xoá việc", f"Xoá \"{t.title}\"?"):
                self.tasks.remove(t.id)
                self._refresh_tasks()

    def _move_selected(self, d: int):
        t = self._selected_task()
        if t:
            self.tasks.move(t.id, d)
            self._refresh_tasks()

    def _clear_finished(self):
        n = self.tasks.clear_finished()
        self._refresh_tasks()
        if n:
            self.log(f"Đã dọn {n} việc đã xong / đã dừng.")

    def _open_approval(self, ag: Agent, change):
        if change is None:
            return
        if self.approval is not None:
            self.approval.close()

        def closed(dlg):
            if self.approval is dlg:
                self.approval = None
        self.approval = ApprovalDialog(self, ag, change, on_close=closed)

    def _show_approval(self):
        ag = self.agent
        if self.approval is not None and self.approval.alive:
            self.approval.show()
        elif ag and ag.is_alive() and ag.waiting_change is not None:
            self._open_approval(ag, ag.waiting_change)

    def _restore_selected(self):
        t = self._selected_task()
        if not t or not t.backup or (self.current and self.current.id == t.id):
            return
        import filetools
        info = filetools.backup_info(t.backup)
        if not info:
            messagebox.showwarning("Khôi phục", "Không tìm thấy bản sao lưu của việc này (có thể đã bị xoá).")
            return
        n = len(info.get("created_files", []))
        if not messagebox.askyesno(
                "Khôi phục thư mục",
                f"Đưa các file trong\n{info['source']}\nvề như trước khi làm \"{t.title}\"?\n\n"
                f"File trợ lý tạo ra ({n}) sẽ được bỏ đi. Trạng thái hiện tại vẫn được sao lưu thêm một bản, "
                "đổi ý vẫn lấy lại được."):
            return

        def work():
            try:
                msg = filetools.restore(t.backup, self.log)
                kind, head = "success", "Đã khôi phục thư mục"
            except Exception as e:  # noqa: BLE001
                msg, kind, head = str(e), "error", "Không khôi phục được"
            self.log(f"{head}: {msg}")
            self.ui(lambda: self.notifier.notify(kind, head, msg[:300], force=True))
        threading.Thread(target=work, daemon=True).start()

    def _answer_dialog(self):
        if self.agent and self.agent.is_alive() and self.agent.waiting_change is not None:
            self._show_approval()
            return
        if not (self.agent and self.agent.is_alive() and self.agent.waiting_question):
            return
        ans = simpledialog.askstring(self.cfg.assistant_name or ASSISTANT_DEFAULT, self.agent.waiting_question,
                                     parent=self.root)
        if ans and ans.strip():
            self.agent.answer(ans)

    def _after_new_task(self, task: Task, start: bool):
        """Vừa thêm/sửa một việc: cập nhật danh sách và (nếu muốn) cho hàng đợi chạy."""
        self._refresh_tasks()
        if self.tree.exists(task.id):
            self.tree.selection_set(task.id)
            self.tree.see(task.id)
        if start:
            if not self.queue_running:
                self.queue_running = True
            if task.when() and task.when() > dt.datetime.now():
                self.notifier.notify("info", "Đã nhận việc", f"\"{task.title}\" — mình sẽ làm lúc "
                                     f"{task.display_when()}.", key="assigned")
        self._refresh_status()


class TaskDialog:
    def __init__(self, app: App, task: Task | None, on_save=None, is_new: bool | None = None):
        self.app, self.on_save = app, on_save
        self.is_new = task is None if is_new is None else is_new
        self.task = task or Task(title="")
        self.custom_region = list(self.task.region) if self.task.region else None
        th = app.theme
        c = th.c
        self.win = win = tk.Toplevel(app.root)
        win.title("Giao việc mới" if self.is_new else "Sửa việc")
        win.configure(bg=c["bg"])
        win.transient(app.root)
        win.minsize(640, 600)
        win.geometry("720x680")

        outer = ttk.Frame(win, padding=20)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Giao việc mới" if self.is_new else "Sửa việc", style="H1.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Mô tả như nhờ một đồng nghiệp: làm gì, ở đâu, xong thì thế nào là đạt.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 12))

        body = card(outer, th)
        body.outer.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)

        self.v_title = tk.StringVar(value=self.task.title)
        labeled(body, "Tên việc", 0, ttk.Entry(body, textvariable=self.v_title))

        ttk.Label(body, text="Yêu cầu chi tiết", style="Card.TLabel").grid(row=2, column=0, sticky="nw",
                                                                          padx=(0, 14), pady=(10, 0))
        self.t_instr = HintText(body, th, height=6,
                                hint="Ví dụ: Mở file Excel đang mở trong vùng, điền cột 'Thành tiền' = Số lượng × "
                                     "Đơn giá cho tất cả các dòng, rồi Ctrl+S. Hỏi mình nếu có dòng trống.")
        self.t_instr.grid(row=2, column=1, columnspan=2, sticky="nsew", pady=(8, 0))
        body.rowconfigure(2, weight=1)
        self.t_instr.set_value(self.task.instruction)

        ttk.Label(body, text="Chế độ", style="Card.TLabel").grid(row=3, column=0, sticky="w", padx=(0, 14), pady=(12, 0))
        modes = ttk.Frame(body, style="Card.TFrame")
        modes.grid(row=3, column=1, columnspan=2, sticky="w", pady=(12, 0))
        self.v_mode = tk.StringVar(value=self.task.mode)
        ttk.Radiobutton(modes, text="Trình duyệt ngầm — việc trên web, chạy nền, bạn vẫn dùng máy bình thường",
                        value="browser",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Việc chung — văn phòng, tin nhắn, nhập liệu, soạn thảo…", value="general",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Làm với file — đọc / sửa Excel, Word, CSV trong một thư mục (hỏi trước khi sửa)",
                        value="tools",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")
        ttk.Radiobutton(modes, text="Tự học — bài học, bài kiểm tra trực tuyến", value="study",
                        variable=self.v_mode, style="Card.TRadiobutton").pack(anchor="w")

        # ---- thư mục (chế độ Làm với file) — cùng hàng với vùng làm việc, hiện thay cho nhau
        self.lbl_ws = ttk.Label(body, text="Thư mục", style="Card.TLabel")
        self.lbl_ws.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(12, 0))
        self.wsf = wsf = ttk.Frame(body, style="Card.TFrame")
        wsf.grid(row=4, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        wsf.columnconfigure(0, weight=1)
        self.v_ws = tk.StringVar(value=self.task.workspace)
        ttk.Entry(wsf, textvariable=self.v_ws).grid(row=0, column=0, sticky="ew")
        ttk.Button(wsf, text="Chọn thư mục…", style="Ghost.TButton", command=self._pick_folder
                   ).grid(row=0, column=1, padx=(6, 0))
        ttk.Label(wsf, text="Trợ lý chỉ đọc / sửa file trong thư mục này. Trước lần sửa đầu tiên, cả thư mục được "
                            "sao lưu — khôi phục được bằng một nút.", style="CardMuted.TLabel", wraplength=480,
                  justify="left").grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 0))

        # ---- trang bắt đầu (chế độ Trình duyệt ngầm)
        self.lbl_url = ttk.Label(body, text="Trang web", style="Card.TLabel")
        self.lbl_url.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(12, 0))
        self.urlf = urlf = ttk.Frame(body, style="Card.TFrame")
        urlf.grid(row=4, column=1, columnspan=2, sticky="ew", pady=(10, 0))
        urlf.columnconfigure(0, weight=1)
        self.v_url = tk.StringVar(value=self.task.url)
        ttk.Entry(urlf, textvariable=self.v_url).grid(row=0, column=0, sticky="ew")
        ttk.Button(urlf, text="Mở trình duyệt để đăng nhập", style="Ghost.TButton",
                   command=lambda: app._browser_show(True)).grid(row=0, column=1, padx=(6, 0))
        ttk.Label(urlf, text="Địa chỉ trang bắt đầu (để trống = làm tiếp ở trang đang mở). Trang cần đăng nhập thì "
                             "đăng nhập trước một lần trong trình duyệt của trợ lý — được nhớ cho lần sau.",
                  style="CardMuted.TLabel", wraplength=480, justify="left").grid(row=1, column=0, columnspan=2,
                                                                              sticky="w", pady=(2, 0))

        self.lbl_reg = ttk.Label(body, text="Vùng làm việc", style="Card.TLabel")
        self.lbl_reg.grid(row=4, column=0, sticky="nw", padx=(0, 14), pady=(10, 0))
        self.regf = regf = ttk.Frame(body, style="Card.TFrame")
        regf.grid(row=4, column=1, columnspan=2, sticky="w", pady=(10, 0))
        self.v_region = tk.StringVar(value=self.task.region_mode)
        ttk.Radiobutton(regf, text=f"Mặc định ({app._region_text(app.cfg.region)})", value="default",
                        variable=self.v_region, style="Card.TRadiobutton").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(regf, text="Vùng riêng cho việc này", value="custom", variable=self.v_region,
                        style="Card.TRadiobutton").grid(row=1, column=0, sticky="w")
        ttk.Button(regf, text="Chọn…", style="Ghost.TButton", command=self._pick).grid(row=1, column=1, sticky="w", padx=6)
        self.lbl_custom = ttk.Label(regf, text=app._region_text(self.custom_region) if self.custom_region else "",
                                    style="CardMuted.TLabel")
        self.lbl_custom.grid(row=1, column=2, sticky="w")
        ttk.Radiobutton(regf, text="Toàn màn hình chính (AI thấy cả màn hình — chỉ dùng khi cần)",
                        value="fullscreen", variable=self.v_region, style="Card.TRadiobutton"
                        ).grid(row=2, column=0, columnspan=3, sticky="w")

        ttk.Label(body, text="Hẹn giờ", style="Card.TLabel").grid(row=5, column=0, sticky="w", padx=(0, 14), pady=(12, 0))
        sch = ttk.Frame(body, style="Card.TFrame")
        sch.grid(row=5, column=1, columnspan=2, sticky="w", pady=(12, 0))
        w = self.task.when()
        self.v_sched = tk.StringVar(value=w.strftime("%d/%m %H:%M") if w else "")
        ttk.Entry(sch, textvariable=self.v_sched, width=16).pack(side="left")
        self.v_repeat = tk.StringVar(value=REPEATS.get(self.task.repeat, REPEATS["none"]))
        ttk.Combobox(sch, textvariable=self.v_repeat, values=list(REPEATS.values()), state="readonly",
                     width=14).pack(side="left", padx=(8, 0))
        ttk.Label(body, text="Để trống = làm ngay khi tới lượt. Ví dụ: 14:30, 9h, 28/10 08:00",
                  style="CardMuted.TLabel").grid(row=6, column=1, columnspan=2, sticky="w", pady=(2, 0))

        self.v_steps = tk.IntVar(value=self.task.max_steps)
        ttk.Label(body, text="Số bước tối đa", style="Card.TLabel").grid(row=7, column=0, sticky="w",
                                                                        padx=(0, 14), pady=(12, 0))
        stepf = ttk.Frame(body, style="Card.TFrame")
        stepf.grid(row=7, column=1, columnspan=2, sticky="w", pady=(12, 0))
        ttk.Spinbox(stepf, textvariable=self.v_steps, from_=0, to=5000, increment=10, width=8).pack(side="left")
        ttk.Label(stepf, text="0 = theo cài đặt chung", style="CardMuted.TLabel").pack(side="left", padx=8)

        btns = ttk.Frame(outer)
        btns.pack(fill="x", pady=(14, 0))
        if self.is_new:
            ttk.Button(btns, text="Giao việc  ➤", style="Accent.TButton", command=lambda: self._save(start=True)
                       ).pack(side="right")
            ttk.Button(btns, text="Chỉ thêm vào danh sách", command=lambda: self._save(start=False)
                       ).pack(side="right", padx=8)
        else:
            ttk.Button(btns, text="Lưu", style="Accent.TButton", command=lambda: self._save(start=False)
                       ).pack(side="right", padx=(0, 8))
        ttk.Button(btns, text="Huỷ", style="Ghost.TButton", command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        app._guard_keys(win)
        self.v_mode.trace_add("write", lambda *_: self._mode_changed())
        self._mode_changed()
        win.after(50, lambda: (win.grab_set(), win.focus_force()))

    def _mode_changed(self):
        mode = self.v_mode.get()
        for w in (self.lbl_ws, self.wsf):
            w.grid() if mode == "tools" else w.grid_remove()
        for w in (self.lbl_url, self.urlf):
            w.grid() if mode == "browser" else w.grid_remove()
        for w in (self.lbl_reg, self.regf):
            w.grid_remove() if mode in ("tools", "browser") else w.grid()

    def _pick_folder(self):
        start = self.v_ws.get().strip()
        path = filedialog.askdirectory(parent=self.win, title="Chọn thư mục cho trợ lý làm việc",
                                       initialdir=start if os.path.isdir(start) else os.path.expanduser("~"),
                                       mustexist=True)
        if path:
            self.v_ws.set(os.path.normpath(path))

    def _pick(self):
        self.win.withdraw()

        def got(r):
            self.win.deiconify()
            if r:
                self.custom_region = r
                self.v_region.set("custom")
                self.lbl_custom.configure(text=self.app._region_text(r))
        self.app._pick_region(callback=got)

    def _save(self, start: bool):
        title = self.v_title.get().strip()
        instr = self.t_instr.value()
        if not title and instr:
            title = instr.splitlines()[0][:60]
        if not title:
            messagebox.showwarning("Giao việc", "Hãy đặt tên hoặc mô tả việc cần làm.", parent=self.win)
            return
        try:
            when = parse_schedule(self.v_sched.get())
        except ValueError as e:
            messagebox.showwarning("Hẹn giờ", str(e), parent=self.win)
            return
        mode = self.v_mode.get()
        ws = os.path.normpath(self.v_ws.get().strip()) if self.v_ws.get().strip() else ""
        if mode == "tools":
            if not ws or not os.path.isdir(ws):
                messagebox.showwarning("Thư mục", "Bấm \"Chọn thư mục…\" để chọn thư mục trợ lý được làm việc.",
                                       parent=self.win)
                return
            if os.path.dirname(ws) == ws or os.path.normcase(ws) in {
                    os.path.normcase(os.path.expanduser("~")), os.path.normcase(os.environ.get("SystemRoot", "/x"))}:
                if not messagebox.askyesno("Thư mục rất rộng", f"\"{ws}\" là cả ổ đĩa / thư mục người dùng / "
                                           "thư mục hệ thống. Nên chọn một thư mục nhỏ chỉ chứa file cần làm. "
                                           "Vẫn dùng thư mục này?", parent=self.win):
                    return
        elif mode != "browser" and self.v_region.get() == "custom" and not self.custom_region:
            messagebox.showwarning("Vùng làm việc", "Bấm \"Chọn…\" để chọn vùng riêng.", parent=self.win)
            return
        try:
            steps = max(0, int(self.v_steps.get()))
        except (tk.TclError, ValueError):
            steps = 0
        t = self.task
        t.title, t.instruction, t.mode = title, instr, mode
        t.workspace = ws if mode == "tools" else t.workspace
        url = self.v_url.get().strip()
        if mode == "browser" and url and "://" not in url:
            url = "https://" + url
        t.url = url if mode == "browser" else t.url
        t.region_mode = self.v_region.get()
        t.region = self.custom_region if t.region_mode == "custom" else None
        t.schedule = when.strftime(TIME_FMT) if when else ""
        t.repeat = next((k for k, v in REPEATS.items() if v == self.v_repeat.get()), "none")
        t.max_steps = steps
        if t.status in FINAL and not self.is_new:
            pass  # sửa việc đã xong không tự chạy lại; dùng nút "Làm lại"
        if self.is_new:
            self.app.tasks.add(t)
        else:
            self.app.tasks.save()
        self.win.destroy()
        self.app._after_new_task(t, start=start)
        if self.on_save:
            self.on_save(t)
