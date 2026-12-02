"""Bảng màu và kiểu ttk cho giao diện (sáng / tối). Không cần thư viện ngoài."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

PALETTES = {  # tông xanh biển cho hợp với nhân vật cá voi
    "light": {
        "bg": "#f2f6fa", "surface": "#ffffff", "surface2": "#eaf1f7", "hover": "#dde8f2",
        "border": "#d6e0ea", "text": "#142235", "muted": "#5d6b7e", "faint": "#94a2b3",
        "accent": "#0e74c4", "accent_hover": "#0a5fa3", "accent_soft": "#e2f0fb", "on_accent": "#ffffff",
        "success": "#16915a", "success_soft": "#e3f5ec", "warning": "#b8730a", "warning_soft": "#fbf0dc",
        "danger": "#cf3f3f", "danger_soft": "#fbe6e6", "info": "#2f6fd6", "info_soft": "#e4eefc",
        "sidebar": "#ffffff", "bubble_me": "#0e74c4", "bubble_me_text": "#ffffff",
        "bubble_ai": "#eaf1f7", "bubble_ai_text": "#142235", "log_bg": "#f9fbfd",
    },
    "dark": {
        "bg": "#0f151c", "surface": "#17202a", "surface2": "#1f2a36", "hover": "#283545",
        "border": "#2a3644", "text": "#e4ebf2", "muted": "#98a6b6", "faint": "#66768a",
        "accent": "#4db1f2", "accent_hover": "#6cc1f7", "accent_soft": "#12304a", "on_accent": "#06131f",
        "success": "#3cc486", "success_soft": "#16332a", "warning": "#e3a33a", "warning_soft": "#3a2e17",
        "danger": "#f06b6b", "danger_soft": "#3d1f22", "info": "#6aa0ff", "info_soft": "#1c2a44",
        "sidebar": "#131b24", "bubble_me": "#1f86d1", "bubble_me_text": "#ffffff",
        "bubble_ai": "#1f2a36", "bubble_ai_text": "#e4ebf2", "log_bg": "#121a22",
    },
}

KIND_COLORS = {  # màu nhấn của thông báo / trạng thái
    "info": ("info", "info_soft", "ℹ"),
    "success": ("success", "success_soft", "✓"),
    "warning": ("warning", "warning_soft", "!"),
    "error": ("danger", "danger_soft", "✕"),
    "question": ("accent", "accent_soft", "?"),
    "chat": ("accent", "accent_soft", "✉"),
}


def pick_family(root: tk.Misc) -> str:
    fams = set(tkfont.families(root))
    for f in ("Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"):
        if f in fams:
            return f
    return "TkDefaultFont"


class Theme:
    def __init__(self, root: tk.Tk, name: str = "light", overrides: dict | None = None):
        self.root = root
        self.family = pick_family(root)
        mono = set(tkfont.families(root))
        self.mono = next((f for f in ("Cascadia Mono", "Consolas", "DejaVu Sans Mono") if f in mono),
                         "TkFixedFont")
        self.name = name if name in PALETTES else "light"
        self.overrides = overrides or {}
        self.c = {**PALETTES[self.name], **self.overrides.get(self.name, {})}
        self.fonts = {
            "base": (self.family, 10),
            "small": (self.family, 9),
            "bold": (self.family, 10, "bold"),
            "h1": (self.family, 17, "bold"),
            "h2": (self.family, 12, "bold"),
            "brand": (self.family, 14, "bold"),
            "nav": (self.family, 10),
            "mono": (self.mono, 9),
            "icon": (self.family, 13),
        }
        self.style = ttk.Style(root)
        self.apply()

    def set(self, name: str, overrides: dict | None = None) -> None:
        """Đổi sáng/tối và (tuỳ chọn) màu riêng của gói giao diện: {"light": {...}, "dark": {...}}."""
        self.name = name if name in PALETTES else "light"
        if overrides is not None:
            self.overrides = overrides
        self.c = {**PALETTES[self.name], **self.overrides.get(self.name, {})}
        self.apply()

    def apply(self) -> None:
        c, f, s = self.c, self.fonts, self.style
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        r = self.root
        r.configure(bg=c["bg"])
        for cls in ("Text", "Entry", "Label", "Spinbox", "Listbox"):
            r.option_add(f"*{cls}.Font", f["base"])
        r.option_add("*TCombobox*Listbox.background", c["surface"])
        r.option_add("*TCombobox*Listbox.foreground", c["text"])
        r.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
        r.option_add("*TCombobox*Listbox.selectForeground", c["on_accent"])
        r.option_add("*TCombobox*Listbox.font", f["base"])

        s.configure(".", background=c["bg"], foreground=c["text"], font=f["base"],
                    bordercolor=c["border"], lightcolor=c["surface"], darkcolor=c["surface"],
                    troughcolor=c["surface2"], focuscolor=c["accent"], selectbackground=c["accent"],
                    selectforeground=c["on_accent"], insertcolor=c["text"])

        for name, bg in (("TFrame", c["bg"]), ("Card.TFrame", c["surface"]),
                         ("Sidebar.TFrame", c["sidebar"]), ("Soft.TFrame", c["surface2"])):
            s.configure(name, background=bg)

        def label(name, bg, fg, font):
            s.configure(name, background=bg, foreground=fg, font=font)

        label("TLabel", c["bg"], c["text"], f["base"])
        label("Muted.TLabel", c["bg"], c["muted"], f["small"])
        label("H1.TLabel", c["bg"], c["text"], f["h1"])
        label("Card.TLabel", c["surface"], c["text"], f["base"])
        label("CardBold.TLabel", c["surface"], c["text"], f["bold"])
        label("CardH2.TLabel", c["surface"], c["text"], f["h2"])
        label("CardMuted.TLabel", c["surface"], c["muted"], f["small"])
        label("Brand.TLabel", c["sidebar"], c["text"], f["brand"])
        label("SidebarMuted.TLabel", c["sidebar"], c["muted"], f["small"])
        for kind, (fg, bg, _) in KIND_COLORS.items():
            label(f"Pill{kind.title()}.TLabel", c[bg], c[fg], f["small"])
        label("Status.TLabel", c["surface"], c["muted"], f["small"])

        # nút
        s.configure("TButton", background=c["surface2"], foreground=c["text"], borderwidth=0,
                    focusthickness=0, padding=(12, 6), font=f["base"], relief="flat")
        s.map("TButton", background=[("disabled", c["surface2"]), ("pressed", c["border"]),
                                     ("active", c["hover"])],
              foreground=[("disabled", c["faint"])])
        s.configure("Accent.TButton", background=c["accent"], foreground=c["on_accent"],
                    font=f["bold"], padding=(14, 7))
        s.map("Accent.TButton", background=[("disabled", c["surface2"]), ("pressed", c["accent_hover"]),
                                            ("active", c["accent_hover"])],
              foreground=[("disabled", c["faint"])])
        s.configure("Danger.TButton", background=c["danger_soft"], foreground=c["danger"], font=f["bold"])
        s.map("Danger.TButton", background=[("disabled", c["surface2"]), ("active", c["danger_soft"])],
              foreground=[("disabled", c["faint"])])
        s.configure("Chip.TButton", background=c["surface2"], foreground=c["text"], padding=(10, 3),
                    font=f["small"])
        s.map("Chip.TButton", background=[("active", c["hover"])])
        s.configure("Ghost.TButton", background=c["surface"], foreground=c["muted"], padding=(8, 4))
        s.map("Ghost.TButton", background=[("active", c["surface2"])],
              foreground=[("active", c["text"])])
        s.configure("Nav.TButton", background=c["sidebar"], foreground=c["muted"], anchor="w",
                    padding=(14, 9), font=f["nav"])
        s.map("Nav.TButton", background=[("active", c["surface2"])], foreground=[("active", c["text"])])
        s.configure("NavActive.TButton", background=c["accent_soft"], foreground=c["accent"], anchor="w",
                    padding=(14, 9), font=(self.family, 10, "bold"))
        s.map("NavActive.TButton", background=[("active", c["accent_soft"])])

        # ô nhập
        field = dict(fieldbackground=c["surface"], background=c["surface"], foreground=c["text"],
                     bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"],
                     arrowcolor=c["muted"], insertcolor=c["text"], padding=(8, 5))
        for name in ("TEntry", "TCombobox", "TSpinbox"):
            s.configure(name, **field)
            s.map(name, bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["accent"])],
                  darkcolor=[("focus", c["accent"])],
                  fieldbackground=[("readonly", c["surface"]), ("disabled", c["surface2"])],
                  foreground=[("disabled", c["faint"])],
                  selectbackground=[("readonly", c["surface"])],
                  selectforeground=[("readonly", c["text"])])

        self._indicators()
        for base in ("TCheckbutton", "TRadiobutton"):
            for prefix, bg in (("", c["bg"]), ("Card.", c["surface"])):
                s.configure(prefix + base, background=bg, foreground=c["text"], font=f["base"],
                            padding=(0, 3))
                s.map(prefix + base, background=[("active", bg)],
                      foreground=[("disabled", c["faint"])])

        s.configure("Treeview", background=c["surface"], fieldbackground=c["surface"],
                    foreground=c["text"], rowheight=34, borderwidth=0, font=f["base"])
        s.map("Treeview", background=[("selected", c["accent_soft"])],
              foreground=[("selected", c["text"])])
        s.configure("Treeview.Heading", background=c["surface"], foreground=c["muted"],
                    font=f["small"], relief="flat", padding=(8, 6), borderwidth=0)
        s.map("Treeview.Heading", background=[("active", c["surface2"])])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        for orient in ("Vertical", "Horizontal"):
            s.configure(f"{orient}.TScrollbar", background=c["surface2"], troughcolor=c["surface"],
                        bordercolor=c["surface"], arrowcolor=c["muted"], lightcolor=c["surface2"],
                        darkcolor=c["surface2"], gripcount=0, arrowsize=12)
            s.map(f"{orient}.TScrollbar", background=[("active", c["hover"])])
        s.configure("TSeparator", background=c["border"])
        s.configure("Horizontal.TProgressbar", background=c["accent"], troughcolor=c["surface2"],
                    bordercolor=c["surface2"], lightcolor=c["accent"], darkcolor=c["accent"])

    def _indicators(self) -> None:
        """Ô tick / nút chọn bo tròn, vẽ bằng PIL (sắc nét theo DPI), thay cho kiểu mặc định của clam."""
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            return
        import base64
        import io

        c = self.c
        try:
            scale = float(self.root.tk.call("tk", "scaling"))
        except (tk.TclError, ValueError):
            scale = 1.333
        px = max(14, round(12 * scale))
        ss = 4  # vẽ to rồi thu nhỏ cho mịn

        def rgb(h):
            return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))

        def make(kind, on, hover=False):
            n = px * ss
            im = Image.new("RGBA", (n + 2 * ss, n), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            box = (ss, ss, n - ss, n - ss)
            fill = rgb(c["accent"]) if on else rgb(c["surface"])
            edge = rgb(c["accent"]) if (on or hover) else rgb(c["faint"])
            if kind == "check":
                d.rounded_rectangle(box, radius=n // 5, fill=fill, outline=edge, width=ss * 2)
                if on:
                    w = rgb(c["on_accent"])
                    d.line([(n * .28, n * .52), (n * .44, n * .68), (n * .74, n * .34)], fill=w,
                           width=int(ss * 2.6), joint="curve")
            else:
                d.ellipse(box, fill=rgb(c["surface"]), outline=edge, width=ss * 2)
                if on:
                    m = n * .3
                    d.ellipse((m, m, n - m, n - m), fill=rgb(c["accent"]))
            im = im.resize((px + 2, px), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "PNG")
            return tk.PhotoImage(master=self.root, data=base64.b64encode(buf.getvalue()))

        if not hasattr(self, "_imgs"):
            self._imgs = {}  # giữ ảnh của mọi bảng màu đã dùng: phần tử ttk tạo rồi không xoá được
        for kind, base in (("check", "TCheckbutton"), ("radio", "TRadiobutton")):
            tag = f"{self.name}.{c['accent'][1:]}.{c['surface'][1:]}"  # màu riêng của gói giao diện
            name = f"Fishyu.{kind}.indicator.{tag}"
            if (tag, kind) not in self._imgs:
                off, on, hov = make(kind, False), make(kind, True), make(kind, False, True)
                self._imgs[(tag, kind)] = (off, on, hov)
                self.style.element_create(name, "image", off, ("selected", on), ("active", hov),
                                          border=0, sticky="w", padding=(0, 0, 6, 0))
            for prefix in ("", "Card."):
                self.style.layout(prefix + base, [
                    (f"{base}.padding", {"sticky": "nswe", "children": [
                        (name, {"side": "left", "sticky": ""}),
                        (f"{base}.label", {"side": "left", "sticky": "nswe"}),
                    ]}),
                ])

    # ------------------------------------------------------------ widget tk thuần
    def text_opts(self, kind: str = "field") -> dict:
        c = self.c
        bg = {"field": c["surface"], "log": c["log_bg"], "chat": c["surface"]}[kind]
        return dict(bg=bg, fg=c["text"], insertbackground=c["text"], relief="flat",
                    selectbackground=c["accent"], selectforeground=c["on_accent"],
                    highlightthickness=1, highlightbackground=c["border"], highlightcolor=c["accent"],
                    borderwidth=0, padx=10, pady=8)


def card(parent, theme: Theme, padding=16, **grid) -> ttk.Frame:
    """Khung thẻ trắng có viền mảnh. Trả về khung bên trong để đặt nội dung."""
    outer = tk.Frame(parent, bg=theme.c["surface"], highlightthickness=1, bd=0,
                     highlightbackground=theme.c["border"], highlightcolor=theme.c["border"])
    inner = ttk.Frame(outer, style="Card.TFrame", padding=padding)
    inner.pack(fill="both", expand=True)
    inner.outer = outer  # type: ignore[attr-defined]
    return inner
