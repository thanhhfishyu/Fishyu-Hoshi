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
