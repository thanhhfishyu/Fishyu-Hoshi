"""Đọc cấu trúc giao diện của cửa sổ bằng Windows UI Automation (như Microsoft UFO).

Thay vì chỉ đoán toạ độ trên ảnh chụp, trợ lý được biết danh sách nút, ô nhập, mục chọn… đang hiện trong vùng
làm việc — có tên, loại, vị trí — và thao tác theo số thứ tự của phần tử:
    {"type": "click_element", "id": 12}
    {"type": "set_text", "id": 5, "text": "..."}     ← điền thẳng giá trị (nhanh, đúng từng chữ)
    {"type": "select_element", "id": 7}               ← chọn mục trong danh sách / ô đánh dấu
App nào không hỗ trợ (game, một số app vẽ riêng) thì danh sách trống và trợ lý dùng cách nhìn ảnh như cũ.
Không bao giờ đọc nội dung ô mật khẩu.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field

IS_WIN = sys.platform == "win32"

# loại phần tử đưa cho AI (bỏ khung, nhóm, thanh cuộn… cho gọn)
INTERESTING = {
    "ButtonControl": "Button", "SplitButtonControl": "Button", "EditControl": "Edit",
    "DocumentControl": "Document", "CheckBoxControl": "CheckBox", "RadioButtonControl": "Radio",
    "ComboBoxControl": "ComboBox", "ListItemControl": "ListItem", "MenuItemControl": "MenuItem",
    "TabItemControl": "Tab", "HyperlinkControl": "Link", "TreeItemControl": "TreeItem",
    "DataItemControl": "Cell", "SliderControl": "Slider", "SpinnerControl": "Spinner",
    "TextControl": "Text", "HeaderItemControl": "Header", "MenuBarControl": "MenuBar",
}
MAX_NODES = 700      # số nút tối đa duyệt mỗi lần (app phức tạp như trình duyệt có hàng nghìn)
MAX_ELEMENTS = 90    # số phần tử tối đa gửi cho AI
TIME_BUDGET = 1.6    # giây


@dataclass
class Element:
    id: int
    kind: str
    name: str
    rect: tuple[int, int, int, int]          # left, top, right, bottom (pixel màn hình)
    value: str = ""
    enabled: bool = True
    focused: bool = False
    password: bool = False
    patterns: tuple[str, ...] = ()
    control: object = field(default=None, repr=False, compare=False)

    @property
    def center(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.rect
        return (x1 + x2) // 2, (y1 + y2) // 2


def to_norm(region, x: int, y: int) -> tuple[int, int]:
    left, top, w, h = region
    return round((x - left) * 1000 / max(1, w)), round((y - top) * 1000 / max(1, h))


def inside(region, x: int, y: int, margin: int = 2) -> bool:
    left, top, w, h = region
    return left + margin <= x <= left + w - margin and top + margin <= y <= top + h - margin


def describe(elements: list[Element], region, limit_chars: int = 5000) -> str:
    """Danh sách phần tử dạng chữ cho AI: [id] Loại "tên" = giá trị @(x,y) (toạ độ 0–1000 trong vùng)."""
    lines = []
    for e in elements:
        x, y = to_norm(region, *e.center)
        s = f'[{e.id}] {e.kind}'
        if e.name:
            s += f' "{e.name[:60]}"'
        if e.password:
            s += " (password field — never type secrets)"
        elif e.value and e.value != e.name:
            s += f' = "{e.value[:50]}"'
        flags = []
        if not e.enabled:
            flags.append("disabled")
        if e.focused:
            flags.append("focused")
        if flags:
            s += " (" + ", ".join(flags) + ")"
        s += f" @({x},{y})"
        lines.append(s)
    out = "\n".join(lines)
    return out[:limit_chars]


def filter_elements(raw: list[Element], region) -> list[Element]:
    """Giữ phần tử nhìn thấy trong vùng, có ích để thao tác; đánh số lại từ 1."""
    keep = []
    seen = set()
    for e in raw:
        x1, y1, x2, y2 = e.rect
        if x2 - x1 < 3 or y2 - y1 < 3:
            continue
        cx, cy = e.center
        if not inside(region, cx, cy):
            continue
        if e.kind == "Text" and not e.name:
            continue
        # trùng lặp (cùng loại, cùng tên, tâm cách nhau ≤ 6px — vd nút lồng trong khung cùng tên) → bỏ
        dup = any(k == e.kind and n == e.name and abs(x - cx) <= 6 and abs(y - cy) <= 6
                  for k, n, x, y in seen)
        if dup:
            continue
        seen.add((e.kind, e.name, cx, cy))
        keep.append(e)
    # ưu tiên phần tử thao tác được, chữ thuần để sau
    keep.sort(key=lambda e: (e.kind == "Text", e.rect[1], e.rect[0]))
    keep = keep[:MAX_ELEMENTS]
    keep.sort(key=lambda e: (e.rect[1] // 12, e.rect[0]))  # thứ tự đọc: trên → dưới, trái → phải
    for i, e in enumerate(keep, 1):
        e.id = i
    return keep


# --------------------------------------------------------------------------- Windows
_auto = None


def available() -> bool:
    global _auto
    if not IS_WIN:
        return False
    if _auto is None:
        try:
            import uiautomation as auto  # noqa: PLC0415
            auto.SetGlobalSearchTimeout(1)
            _auto = auto
        except Exception:  # noqa: BLE001
            _auto = False
    return bool(_auto)


class ThreadInit:
    """Mỗi luồng dùng UI Automation phải khởi tạo COM riêng."""

    def __enter__(self):
        self._ctx = None
        if available():
            self._ctx = _auto.UIAutomationInitializerInThread()
            self._ctx.__enter__()
        return self

    def __exit__(self, *exc):
        if self._ctx is not None:
            self._ctx.__exit__(*exc)
        return False


# chỉ hỏi những mẫu thao tác hợp với từng loại (mỗi lần hỏi là một lần gọi sang tiến trình khác — tốn thời gian)
KIND_PATTERNS = {
    "Button": ("invoke", "toggle"), "Edit": ("value",), "Document": ("value",), "CheckBox": ("toggle",),
    "Radio": ("select",), "ListItem": ("select", "invoke"), "Tab": ("select",), "TreeItem": ("select", "expand"),
    "ComboBox": ("expand", "value"), "MenuItem": ("invoke", "expand"), "Link": ("invoke",),
    "Cell": ("value", "select"), "Slider": ("value",), "Spinner": ("value",), "Header": ("invoke",),
}


def _pattern_names(ctl, kind: str) -> tuple[str, ...]:
    pid = _auto.PatternId
    ids = {"invoke": pid.InvokePattern, "value": pid.ValuePattern, "toggle": pid.TogglePattern,
           "select": pid.SelectionItemPattern, "expand": pid.ExpandCollapsePattern}
    names = []
    for n in KIND_PATTERNS.get(kind, ()):
        p = ids[n]
        try:
            if ctl.GetPattern(p):
                names.append(n)
        except Exception:  # noqa: BLE001
            pass
    return tuple(names)


def snapshot(region, focus_point: tuple[int, int] | None = None) -> list[Element]:
    """Các phần tử trong vùng của cửa sổ đang nằm ở giữa vùng (hoặc chỗ vừa click)."""
    if not available():
        return []
    auto = _auto
    left, top, w, h = region
    px, py = focus_point or (left + w // 2, top + h // 2)
    try:
        ctl = auto.ControlFromPoint(int(px), int(py))
        root = ctl.GetTopLevelControl() if ctl else None
    except Exception:  # noqa: BLE001
        return []
    if root is None:
        return []
    raw: list[Element] = []
    t0 = time.time()
    visited = 0
    stack = [(root, 0)]
    try:
        focused = auto.GetFocusedControl()
        fb = focused.BoundingRectangle if focused else None
        frect = (fb.left, fb.top, fb.right, fb.bottom) if fb else None
    except Exception:  # noqa: BLE001
        frect = None
    while stack and visited < MAX_NODES and time.time() - t0 < TIME_BUDGET:
        node, depth = stack.pop()
        visited += 1
        try:
            tname = node.ControlTypeName
            br = node.BoundingRectangle
            rect = (br.left, br.top, br.right, br.bottom)
            off = node.IsOffscreen
        except Exception:  # noqa: BLE001
            continue
        # cả nhánh nằm ngoài vùng thì khỏi duyệt tiếp
        if rect[2] < left or rect[0] > left + w or rect[3] < top or rect[1] > top + h:
            if depth > 0:
                continue
        kind = INTERESTING.get(tname)
        if kind and not off:
            try:
                name = (node.Name or "").strip()
                pw = bool(node.IsPassword) if kind == "Edit" else False
                pats = _pattern_names(node, kind)
                value = ""
                if "value" in pats and not pw:
                    try:
                        value = (node.GetValuePattern().Value or "").strip().replace("\n", " ")
                    except Exception:  # noqa: BLE001
                        value = ""
                raw.append(Element(0, kind, name, rect, value[:120], bool(node.IsEnabled),
                                   frect == rect, pw, pats, node))
            except Exception:  # noqa: BLE001
                pass
        if depth < 18:
            try:
                kids = node.GetChildren()
            except Exception:  # noqa: BLE001
                kids = []
            for k in reversed(kids):
                stack.append((k, depth + 1))
    return filter_elements(raw, region)


# --------------------------------------------------------------------------- thao tác
class ElementError(Exception):
    pass


def do_click(e: Element) -> str:
    """Bấm bằng mẫu Invoke/Toggle/Select nếu phần tử hỗ trợ (không cần di chuột). Trả "" nếu phải bấm chuột."""
    ctl = e.control
    try:
        if "invoke" in e.patterns:
            ctl.GetInvokePattern().Invoke()
            return "invoke"
        if "toggle" in e.patterns:
            ctl.GetTogglePattern().Toggle()
            return "toggle"
        if "select" in e.patterns and e.kind in ("ListItem", "Tab", "TreeItem", "Radio"):
            ctl.GetSelectionItemPattern().Select()
            return "select"
        if "expand" in e.patterns and e.kind in ("ComboBox", "MenuItem", "TreeItem"):
            p = ctl.GetExpandCollapsePattern()
            (p.Collapse if p.ExpandCollapseState == 1 else p.Expand)()
            return "expand"
    except Exception:  # noqa: BLE001
        return ""
    return ""


def do_set_text(e: Element, text: str) -> bool:
    """Điền giá trị bằng mẫu Value (đúng từng chữ, không phụ thuộc bộ gõ). False nếu không hỗ trợ."""
    if e.password:
        raise ElementError("không điền vào ô mật khẩu — hãy để người dùng tự nhập")
    if "value" not in e.patterns:
        return False
    try:
        e.control.GetValuePattern().SetValue(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def do_select(e: Element) -> bool:
    try:
        if "select" in e.patterns:
            e.control.GetSelectionItemPattern().Select()
            return True
        if "toggle" in e.patterns:
            e.control.GetTogglePattern().Toggle()
            return True
    except Exception:  # noqa: BLE001
        return False
    return False


def looks_like_url(v: str) -> bool:
    v = (v or "").strip()
    return bool(v) and " " not in v and ("://" in v or ("." in v.split("/")[0] and len(v) > 3))


def browser_url(hwnd: int) -> str:
    """Địa chỉ trang đang mở trong cửa sổ trình duyệt (đọc ô địa chỉ của Chrome / Edge / Cốc Cốc / Firefox).
    "" nếu không đọc được. Gọi trong luồng đã ThreadInit (hoặc luồng chính)."""
    if not available() or not hwnd:
        return ""
    try:
        win = _auto.ControlFromHandle(hwnd)
        for i in range(1, 4):            # ô địa chỉ là ô nhập đầu tiên trên thanh công cụ
            edit = win.EditControl(searchDepth=14, foundIndex=i)
            if not edit.Exists(0.4, 0.1):
                break
            try:
                v = edit.GetValuePattern().Value.strip()
            except Exception:  # noqa: BLE001
                continue
            if looks_like_url(v):
                return v if "://" in v else "https://" + v
    except Exception:  # noqa: BLE001
        pass
    return ""
