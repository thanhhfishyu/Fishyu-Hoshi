"""Hàm Windows qua ctypes: DPI, kích thước màn hình ảo, kiểm tra cửa sổ đang focus."""
from __future__ import annotations

import ctypes
import sys

IS_WIN = sys.platform == "win32"


def enable_dpi_awareness() -> None:
    """Bắt buộc gọi trước khi tạo Tk: để toạ độ chuột, ảnh chụp và cửa sổ chọn vùng
    cùng dùng pixel thật (tránh lệch khi Windows scale 125%/150%)."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen() -> tuple[int, int, int, int]:
    """(left, top, width, height) của toàn bộ các màn hình gộp lại."""
    if not IS_WIN:
        return (0, 0, 1920, 1080)
    u = ctypes.windll.user32
    return (u.GetSystemMetrics(76), u.GetSystemMetrics(77),
            u.GetSystemMetrics(78), u.GetSystemMetrics(79))


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def root_at(x: int, y: int) -> int:
    u = ctypes.windll.user32
    u.WindowFromPoint.restype = ctypes.c_void_p
    u.WindowFromPoint.argtypes = [_POINT]
    u.GetAncestor.restype = ctypes.c_void_p
    u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    hwnd = u.WindowFromPoint(_POINT(int(x), int(y)))
    return u.GetAncestor(hwnd, 2) if hwnd else 0  # GA_ROOT


def window_title_at(x: int, y: int) -> str:
    if not IS_WIN:
        return ""
    hwnd = root_at(x, y)
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
    return buf.value


# ------------------------------------------------------------------ SendInput chuột
# Kéo thả HTML5 trong trình duyệt cần sự kiện di chuột "thật" qua SendInput;
# chỉ đặt vị trí con trỏ (SetCursorPos) thường không kích hoạt được dragover/drop.
_MOVE, _LEFTDOWN, _LEFTUP = 0x0001, 0x0002, 0x0004
_VIRTUALDESK, _ABSOLUTE = 0x4000, 0x8000


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def _send_mouse(flags: int, dx: int = 0, dy: int = 0) -> None:
    inp = _INPUT(type=0, u=_INPUTUNION(mi=_MOUSEINPUT(dx, dy, 0, flags, 0, 0)))
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def mouse_move_abs(x: int, y: int) -> None:
    """Di chuột tới pixel (x, y) bằng SendInput (toạ độ chuẩn hoá trên màn hình ảo)."""
    vl, vt, vw, vh = virtual_screen()
    nx = round((x - vl) * 65535 / max(1, vw - 1))
    ny = round((y - vt) * 65535 / max(1, vh - 1))
    _send_mouse(_MOVE | _ABSOLUTE | _VIRTUALDESK, nx, ny)


def mouse_left(down: bool) -> None:
    _send_mouse(_LEFTDOWN if down else _LEFTUP)


def foreground_is_window_at(x: int, y: int) -> bool:
    """True nếu cửa sổ đang nhận bàn phím chính là cửa sổ nằm tại điểm (x, y).
    Dùng để chắc chắn phím gõ chỉ đi vào đúng cửa sổ trong vùng đã chọn."""
    if not IS_WIN:
        return True
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetAncestor.restype = ctypes.c_void_p
    u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    fg = u.GetForegroundWindow()
    fg_root = u.GetAncestor(fg, 2) if fg else 0
    return bool(fg_root) and fg_root == root_at(x, y)


# ------------------------------------------------------------------ màn hình & cửa sổ nổi (2.x)
class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT),
                ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


def primary_screen() -> tuple[int, int, int, int]:
    """(left, top, width, height) của màn hình chính."""
    if not IS_WIN:
        return (0, 0, 1920, 1080)
    u = ctypes.windll.user32
    return (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))


def work_areas(fallback: tuple[int, int, int, int] | None = None) -> list[tuple[int, int, int, int]]:
    """Vùng làm việc (trừ thanh taskbar) của từng màn hình, màn hình chính đứng đầu.
    Mỗi phần tử là (left, top, width, height)."""
    if not IS_WIN:
        return [fallback or primary_screen()]
    u = ctypes.windll.user32
    areas: list[tuple[tuple[int, int, int, int], bool]] = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.POINTER(_RECT), ctypes.c_void_p)

    def cb(hmon, _hdc, _rect, _data):
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if u.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(mi)):
            r = mi.rcWork
            areas.append(((r.left, r.top, r.right - r.left, r.bottom - r.top), bool(mi.dwFlags & 1)))
        return 1

    try:
        u.EnumDisplayMonitors(None, None, proc_t(cb), None)
    except Exception:  # noqa: BLE001
        areas = []
    if not areas:
        return [fallback or primary_screen()]
    areas.sort(key=lambda a: not a[1])  # màn hình chính trước
    return [a[0] for a in areas]


def _hwnd_of(tk_window) -> int:
    """HWND thật (khung ngoài) của một cửa sổ Tk."""
    try:
        return int(tk_window.wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return 0


_WDA_EXCLUDEFROMCAPTURE = 0x00000011
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW, _WS_EX_NOACTIVATE, _WS_EX_TOPMOST = 0x00000080, 0x08000000, 0x00000008


def exclude_from_capture(tk_window) -> bool:
    """Ẩn cửa sổ khỏi ảnh chụp màn hình (Windows 10 2004+). Người vẫn thấy bình thường,
    nhưng ảnh gửi cho AI không chứa nó — thông báo nổi không làm AI nhìn nhầm."""
    if not IS_WIN:
        return False
    hwnd = _hwnd_of(tk_window)
    if not hwnd:
        return False
    try:
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd),
                                                                  _WDA_EXCLUDEFROMCAPTURE))
    except Exception:  # noqa: BLE001
        return False


def make_no_activate(tk_window) -> None:
    """Cửa sổ không cướp bàn phím khi hiện lên / khi bị bấm, và không có nút trên taskbar."""
    if not IS_WIN:
        return
    hwnd = _hwnd_of(tk_window)
    if not hwnd:
        return
    u = ctypes.windll.user32
    try:
        get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get.restype = ctypes.c_ssize_t
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        set_.restype = ctypes.c_ssize_t
        set_.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
        ex = get(ctypes.c_void_p(hwnd), _GWL_EXSTYLE)
        set_(ctypes.c_void_p(hwnd), _GWL_EXSTYLE,
             ex | _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE | _WS_EX_TOPMOST)
    except Exception:  # noqa: BLE001
        pass


def foreground_hwnd() -> int:
    if not IS_WIN:
        return 0
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    return u.GetForegroundWindow() or 0


def set_foreground(hwnd: int) -> None:
    if IS_WIN and hwnd:
        try:
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        except Exception:  # noqa: BLE001
            pass


def app_is_foreground(tk_root) -> bool:
    """True nếu người dùng đang nhìn vào cửa sổ chính của app."""
    if not IS_WIN:
        try:
            return tk_root.focus_displayof() is not None and tk_root.state() == "normal"
        except Exception:  # noqa: BLE001
            return False
    fg = foreground_hwnd()
    return bool(fg) and fg == _hwnd_of(tk_root)


def beep(kind: str = "info") -> None:
    if not IS_WIN:
        return
    try:
        import winsound
        winsound.MessageBeep({"question": 0x20, "warning": 0x30, "error": 0x10}.get(kind, 0x40))
    except Exception:  # noqa: BLE001
        pass
