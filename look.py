"""Trang "Giao diện": chọn / thêm / tạo gói nhân vật (.fishyu), xem thử hoạt ảnh, đổi sáng–tối."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import skins
from config import REPO
from sprite import Sprite
from theme import card
from widgets import ScrollFrame

SKIN_DOC_URL = f"https://github.com/{REPO}/blob/main/docs/SKIN_FORMAT.md"


class LookMixin:
    """Gộp vào App. Dùng self.theme, self.gallery, self.skin, self.cfg, self.notifier…"""

    def _page_look(self, page):
        def right(h):
            ttk.Button(h, text="Hướng dẫn định dạng", style="Ghost.TButton",
                       command=lambda: self._open_url(SKIN_DOC_URL)).pack(side="right")
        self._header(page, "Giao diện", "Đổi nhân vật như thay áo: mọi gói dùng chung khung trạng thái, nên chỉ "
                     "cần chọn gói khác là nhân vật, màu sắc (và tính cách, nếu gói có) thay theo.", right)
        sf = ScrollFrame(page, self.theme)
        sf.pack(fill="both", expand=True)
        body = sf.body
        c = self.theme.c

        # ---- nhân vật đang dùng + xem thử trạng thái
        cur = card(body, self.theme)
        cur.outer.pack(fill="x", pady=(0, 12))
        left = ttk.Frame(cur, style="Card.TFrame")
        left.pack(side="left", padx=(0, 18))
        self.look_sprite = Sprite(left, self.gallery, 180, c["surface"])
        self.look_sprite.label.pack()
        info = ttk.Frame(cur, style="Card.TFrame")
        info.pack(side="left", fill="both", expand=True)
        sk = self.skin
        ttk.Label(info, text=sk.name, style="CardH2.TLabel").pack(anchor="w")
        meta = " · ".join(x for x in (f"của {sk.author}" if sk.author else "", f"phiên bản {sk.version}"
                                      if sk.version else "", "có sẵn" if sk.builtin else "") if x)
        if meta:
            ttk.Label(info, text=meta, style="CardMuted.TLabel").pack(anchor="w")
        if sk.description:
            ttk.Label(info, text=sk.description, style="Card.TLabel", wraplength=520, justify="left"
                      ).pack(anchor="w", pady=(6, 0))
        ttk.Label(info, text="Xem thử từng trạng thái:", style="CardMuted.TLabel").pack(anchor="w", pady=(12, 4))
        states = ttk.Frame(info, style="Card.TFrame")
        states.pack(anchor="w")
        for i, st in enumerate(skins.ALL_STATES):
            have = st in sk.states
            b = ttk.Button(states, text=st if have else f"{st} → {sk.spec(st)[0]}", style="Chip.TButton",
                           command=lambda s=st: self.look_sprite.play(s, hold=4.0))
            b.grid(row=i // 5, column=i % 5, sticky="ew", padx=(0, 6), pady=2)
        if sk.persona and not sk.builtin:
            ttk.Button(info, text="Dùng tính cách đi kèm nhân vật này", style="Ghost.TButton",
                       command=lambda: self._apply_persona(sk, ask=False)).pack(anchor="w", pady=(10, 0))

        # ---- các gói đã cài
        lst = card(body, self.theme)
        lst.outer.pack(fill="x", pady=(0, 12))
        top = ttk.Frame(lst, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Gói nhân vật", style="CardH2.TLabel").pack(side="left")
        ttk.Button(top, text="Thêm từ thư mục…", command=self._skin_add_folder).pack(side="right")
        ttk.Button(top, text="+ Thêm gói (.fishyu / .zip)…", style="Accent.TButton",
                   command=self._skin_add_file).pack(side="right", padx=6)
        grid = ttk.Frame(lst, style="Card.TFrame")
        grid.pack(fill="x", pady=(10, 0))
        for i, s in enumerate(skins.list_skins()):
            self._skin_row(grid, s, i)

        # ---- tự tạo gói
        mk = card(body, self.theme)
        mk.outer.pack(fill="x", pady=(0, 12))
        ttk.Label(mk, text="Tự vẽ nhân vật", style="CardH2.TLabel").pack(anchor="w")
        ttk.Label(mk, text="Tạo một gói mẫu đầy đủ (khung hình của chú cá Fishyu, skin.json điền sẵn, hướng dẫn). "
                  "Vẽ nhân vật của bạn đè lên các ảnh — PNG nền trong suốt 512×512, nhân vật đứng giữa, chân sát "
                  "mép dưới — rồi bấm \"Thêm từ thư mục\". Xong có thể đóng gói thành .fishyu để chia sẻ.",
                  style="CardMuted.TLabel", wraplength=640, justify="left").pack(anchor="w", pady=(2, 10))
        row = ttk.Frame(mk, style="Card.TFrame")
        row.pack(anchor="w")
        ttk.Button(row, text="Tạo gói mẫu để vẽ…", command=self._skin_template).pack(side="left")
        ttk.Button(row, text="Đóng gói thư mục thành .fishyu…", command=self._skin_pack).pack(side="left", padx=6)

        # ---- sáng / tối
        md = card(body, self.theme)
        md.outer.pack(fill="x")
        ttk.Label(md, text="Chế độ màu", style="CardH2.TLabel").pack(anchor="w")
        self.v_mode = tk.StringVar(value=self.theme.name)
        r2 = ttk.Frame(md, style="Card.TFrame")
        r2.pack(anchor="w", pady=(6, 0))
        for val, label in (("light", "Sáng"), ("dark", "Tối")):
            ttk.Radiobutton(r2, text=label, value=val, variable=self.v_mode, style="Card.TRadiobutton",
                            command=self._set_mode).pack(side="left", padx=(0, 16))

    def _skin_row(self, parent, s: skins.Skin, i: int):
        c = self.theme.c
        using = s.id == self.skin.id
        row = tk.Frame(parent, bg=c["accent_soft"] if using else c["surface2"], padx=12, pady=10)
        row.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 10), pady=(0, 10))
        parent.columnconfigure(i % 2, weight=1, uniform="skins")
        bg = row["bg"]
        try:
            from sprite import to_tk
            img = to_tk(s.avatar_image(52), self.root)
        except Exception:  # noqa: BLE001
            img = None
        lab = tk.Label(row, image=img, bg=bg, bd=0) if img else tk.Label(row, text="?", bg=bg, width=4)
        lab.image = img
        lab.pack(side="left", padx=(0, 10))
        txt = tk.Frame(row, bg=bg)
        txt.pack(side="left", fill="x", expand=True)
        tk.Label(txt, text=s.name, bg=bg, fg=c["text"], font=self.theme.fonts["bold"], anchor="w").pack(fill="x")
        sub = s.author and f"của {s.author}" or ("nhân vật có sẵn" if s.builtin else "")
        n = len([x for x in skins.STATE_NAMES if x in s.states])
        sub = " · ".join(x for x in (sub, f"{n}/{len(skins.STATE_NAMES)} trạng thái") if x)
        tk.Label(txt, text=sub, bg=bg, fg=c["muted"], font=self.theme.fonts["small"], anchor="w").pack(fill="x")
        btns = tk.Frame(row, bg=bg)
        btns.pack(side="right")
        if using:
            tk.Label(btns, text="✓ Đang dùng", bg=bg, fg=c["accent"], font=self.theme.fonts["bold"]).pack()
        else:
            ttk.Button(btns, text="Dùng", style="Accent.TButton", command=lambda: self._use_skin(s.id)).pack(side="left")
            if not s.builtin:
                ttk.Button(btns, text="Xoá", style="Ghost.TButton", command=lambda: self._skin_remove(s)
                           ).pack(side="left", padx=(4, 0))

    # ------------------------------------------------------------ hành động
    def _use_skin(self, skin_id: str, ask_persona: bool = True):
        self._read_from_ui(silent=True)
        try:
            new = skins.get(skin_id)
            skins.validate(new)
        except (skins.SkinError, OSError, ValueError) as e:
            messagebox.showerror("Giao diện", f"Không dùng được gói này: {e}")
            return
        self.skin = new
        self.cfg.skin = new.id
        if new.theme_default and new.theme_default != self.cfg.theme and not new.builtin:
            self.cfg.theme = new.theme_default
        self.cfg.save()
        self.theme.set(self.cfg.theme, new.theme)
        if ask_persona and new.persona and not new.builtin:
            self._apply_persona(new, ask=True, rebuild=False)
        self._rebuild()
        self.show_page("look")
        self._mood("wave", hold=3)

    def _apply_persona(self, sk: skins.Skin, ask: bool = True, rebuild: bool = True):
        p = sk.persona
        if ask and not messagebox.askyesno(
                "Tính cách nhân vật",
                f"Gói \"{sk.name}\" có kèm tính cách nhân vật"
                + (f" ({p.get('name')})" if p.get("name") else "") + ".\n\n"
                "Dùng luôn tính cách này? (Phần Nhân vật trong Cài đặt sẽ được điền lại — bạn vẫn sửa được.)"):
            return
        mapping = {"name": "assistant_name", "pronouns": "assistant_pronouns", "personality": "persona",
                   "likes": "assistant_likes", "strengths": "assistant_strengths", "bio": "assistant_bio"}
        for k, field in mapping.items():
            if p.get(k):
                setattr(self.cfg, field, p[k])
        self.cfg.save()
        if rebuild:
            self._rebuild()
            self.show_page("look")

    def _set_mode(self):
        mode = self.v_mode.get()
        if mode != self.theme.name:
            self._read_from_ui(silent=True)
            self.cfg.theme = mode
            self.cfg.save()
            self.theme.set(mode)
            self._rebuild()
            self.show_page("look")

    def _skin_install(self, path: str):
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            try:
                sk, warnings = skins.install(path)
            except skins.SkinExists as e:
                if not messagebox.askyesno("Gói đã có", f"{e}. Thay bằng bản mới này?"):
                    return
                sk, warnings = skins.install(path, overwrite=True)
        except (skins.SkinError, OSError, ValueError) as e:
            messagebox.showerror("Thêm gói giao diện", str(e))
            return
        finally:
            self.root.config(cursor="")
        msg = f"Đã thêm nhân vật \"{sk.name}\"."
        if warnings:
            msg += "\n\nLưu ý:\n- " + "\n- ".join(warnings)
        if messagebox.askyesno("Thêm gói giao diện", msg + "\n\nDùng nhân vật này luôn?"):
            self._use_skin(sk.id)
        else:
            self._rebuild()
            self.show_page("look")

    def _skin_add_file(self):
        path = filedialog.askopenfilename(
            title="Chọn gói nhân vật", parent=self.root,
            filetypes=[("Gói Fishyu", "*.fishyu *.zip"), ("Tất cả", "*.*")])
        if path:
            self._skin_install(path)

    def _skin_add_folder(self):
        path = filedialog.askdirectory(title="Chọn thư mục gói nhân vật (có skin.json hoặc thư mục idle/)",
                                       parent=self.root)
        if path:
            self._skin_install(path)

    def _skin_remove(self, s: skins.Skin):
        if messagebox.askyesno("Xoá gói", f"Xoá nhân vật \"{s.name}\" khỏi máy?"):
            skins.remove(s.id)
            self._rebuild()
            self.show_page("look")

    def _skin_template(self):
        parent = filedialog.askdirectory(title="Chọn nơi lưu gói mẫu", parent=self.root,
                                         initialdir=os.path.expanduser("~"))
        if not parent:
            return
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            folder = skins.export_template(parent)
        except OSError as e:
            messagebox.showerror("Gói mẫu", f"Không ghi được: {e}")
            return
        finally:
            self.root.config(cursor="")
        self.notifier.notify("success", "Đã tạo gói mẫu", folder + "\nMở HUONG_DAN.md để xem cách vẽ.",
                             actions=[("Mở thư mục", lambda: self._open_path(folder))], force=True)
        self._open_path(folder)

    def _skin_pack(self):
        folder = filedialog.askdirectory(title="Chọn thư mục gói nhân vật cần đóng gói", parent=self.root)
        if not folder:
            return
        try:
            sk, warnings, tmp = skins.inspect(folder)
        except (skins.SkinError, OSError, ValueError) as e:
            messagebox.showerror("Đóng gói", str(e))
            return
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        out = filedialog.asksaveasfilename(title="Lưu gói", parent=self.root, defaultextension=".fishyu",
                                           initialfile=f"{sk.id}.fishyu", filetypes=[("Gói Fishyu", "*.fishyu")])
        if not out:
            return
        try:
            skins.pack(folder, out)
        except (skins.SkinError, OSError) as e:
            messagebox.showerror("Đóng gói", str(e))
            return
        extra = ("\nLưu ý: " + " ".join(warnings)) if warnings else ""
        self.notifier.notify("success", f"Đã đóng gói \"{sk.name}\"", out + extra, force=True,
                             actions=[("Mở thư mục", lambda: self._open_path(os.path.dirname(out)))])

    def _open_path(self, path: str):
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            pass
