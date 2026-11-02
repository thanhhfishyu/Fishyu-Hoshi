"""Mở / chuyển sang ứng dụng khác cho trợ lý (chế độ Việc chung).

Trợ lý không được tự do bấm phím Windows hay thanh taskbar (vùng làm việc thường không chứa chúng
và gõ phím vào menu Start rất dễ chệch). Thay vào đó app làm hộ, theo cách an toàn:
1. Cửa sổ đã mở (kể cả đang thu nhỏ / bị ẩn sau cửa sổ khác) → khôi phục và đưa lên trước.
2. Ứng dụng quen thuộc (Excel, Word, Chrome…) → mở trực tiếp bằng tên chương trình.
3. Còn lại → tìm trong menu Start như người dùng vẫn làm (gõ tên rồi Enter).
Tên nằm trong danh sách cấm (cmd, PowerShell, Cài đặt, Task Manager, tắt máy…) thì từ chối.
Mở xong có thể tự đưa cửa sổ vào đúng vùng làm việc để AI nhìn thấy.
"""
from __future__ import annotations

import ctypes
import os
import re
import sys
import time
import unicodedata
from dataclasses import dataclass

IS_WIN = sys.platform == "win32"


def normalize(name: str) -> str:
    """Chữ thường, bỏ dấu tiếng Việt, gộp khoảng trắng — để so tên app/cửa sổ."""
    t = unicodedata.normalize("NFD", (name or "").lower().replace("đ", "d"))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+# ]", " ", t)).strip()


# Tên gọi → chương trình (Windows tìm được qua "App Paths", không cần đường dẫn)
ALIASES = {
    "excel": "excel.exe", "microsoft excel": "excel.exe",
    "word": "winword.exe", "microsoft word": "winword.exe",
    "powerpoint": "powerpnt.exe", "microsoft powerpoint": "powerpnt.exe",
    "outlook": "outlook.exe", "onenote": "onenote.exe",
    "chrome": "chrome.exe", "google chrome": "chrome.exe",
    "edge": "msedge.exe", "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe", "coc coc": "browser.exe", "coccoc": "browser.exe",
    "notepad": "notepad.exe", "so ghi chep": "notepad.exe",
    "paint": "mspaint.exe", "calculator": "calc.exe", "may tinh": "calc.exe",
    "file explorer": "explorer.exe", "explorer": "explorer.exe", "this pc": "explorer.exe",
    "snipping tool": "snippingtool.exe",
}

# Không bao giờ tự mở: dòng lệnh, cài đặt hệ thống, quản lý tiến trình, tắt / khởi động lại máy…
BLOCKED = [
    "cmd", "command prompt", "powershell", "terminal", "windows terminal", "wsl", "bash",
    "regedit", "registry", "shutdown", "shut down", "restart", "reboot", "sign out", "log off",
    "logoff", "lock", "sleep", "hibernate", "settings", "cai dat", "control panel", "task manager",
    "taskmgr", "diskpart", "disk management", "format", "msconfig", "system configuration",
    "services", "gpedit", "group policy", "uninstall", "add or remove", "device manager",
    "defender", "windows security", "firewall", "bios", "recovery", "reset this pc", "run",
    "mmc", "computer management", "event viewer", "credential", "password", "mat khau",
]


def is_blocked(name: str) -> bool:
    n = normalize(name)
    if not n:
        return True
    words = set(n.split())
    for b in BLOCKED:
        if (" " in b and b in n) or (" " not in b and b in words) or n == b:
            return True
    return False


@dataclass
class Window:
    hwnd: int
    title: str
    process: str          # tên tệp chương trình, vd "EXCEL.EXE"
    minimized: bool
    rect: tuple[int, int, int, int]   # left, top, width, height

    def label(self) -> str:
        proc = self.process.rsplit(".", 1)[0]
        return f"{self.title} [{proc}]" + (" (thu nhỏ)" if self.minimized else "")


def match_score(win: Window, name: str) -> int:
    """Điểm khớp giữa cửa sổ và tên người dùng/AI nói. 0 = không khớp."""
    n = normalize(name)
    if not n:
        return 0
    title, proc = normalize(win.title), normalize(win.process.rsplit(".", 1)[0])
    target = normalize(ALIASES.get(n, "").rsplit(".", 1)[0]) if n in ALIASES else ""
    if target and proc == target:
        return 100
    if proc == n:
        return 90
    if n in title:
        return 70 if title.endswith(n) else 60
    if all(w in title or w in proc for w in n.split()):
        return 40
    return 0


# --------------------------------------------------------------------------- Windows API
if IS_WIN:
    # bản riêng (không dùng ctypes.windll.user32 chung): argtypes đặt ở đây không ảnh hưởng module khác
    _u = ctypes.WinDLL("user32", use_last_error=True)
    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _k.OpenProcess.restype = ctypes.c_void_p
    _k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_bool, ctypes.c_ulong]
    _k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p,
                                              ctypes.POINTER(ctypes.c_ulong)]
    _k.CloseHandle.argtypes = [ctypes.c_void_p]
    _WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    class _RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    _u.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    _u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    _u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    _u.IsIconic.argtypes = [ctypes.c_void_p]
    _u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
    _u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    _u.GetWindowThreadProcessId.restype = ctypes.c_ulong
    _u.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _u.GetWindow.restype = ctypes.c_void_p
    _u.GetForegroundWindow.restype = ctypes.c_void_p
    _u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _u.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    _u.BringWindowToTop.argtypes = [ctypes.c_void_p]
    _u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    _u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _u.IsZoomed.argtypes = [ctypes.c_void_p]
    _u.AttachThreadInput.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_bool]


def _process_name(pid: int) -> str:
    h = _k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = ctypes.c_ulong(520)
        if _k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        _k.CloseHandle(h)


def _cloaked(hwnd) -> bool:
    """Cửa sổ UWP bị "ẩn" (cloaked) vẫn báo là hiện — bỏ qua chúng."""
    try:
        val = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(hwnd), 14, ctypes.byref(val),
                                                   ctypes.sizeof(val))
        return bool(val.value)
    except Exception:  # noqa: BLE001
        return False


def window_info(hwnd) -> Window | None:
    if not IS_WIN or not hwnd:
        return None
    n = _u.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return None
    buf = ctypes.create_unicode_buffer(n + 1)
    _u.GetWindowTextW(hwnd, buf, n + 1)
    pid = ctypes.c_ulong(0)
    _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    r = _RECT()
    _u.GetWindowRect(hwnd, ctypes.byref(r))
    return Window(int(hwnd), buf.value, _process_name(pid.value), bool(_u.IsIconic(hwnd)),
                  (r.left, r.top, r.right - r.left, r.bottom - r.top))


def list_windows(exclude_pid: int | None = None) -> list[Window]:
    """Các cửa sổ ứng dụng người dùng nhìn thấy trên taskbar, cửa sổ dùng gần nhất trước."""
    if not IS_WIN:
        return []
    exclude_pid = os.getpid() if exclude_pid is None else exclude_pid
    out: list[Window] = []

    def cb(hwnd, _):
        try:
            if not _u.IsWindowVisible(hwnd) or _u.GetWindow(hwnd, 4):  # GW_OWNER: hộp thoại con
                return True
            ex = _u.GetWindowLongW(hwnd, -20)
            if ex & 0x00000080:  # WS_EX_TOOLWINDOW
                return True
            if _cloaked(hwnd):
                return True
            pid = ctypes.c_ulong(0)
            _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == exclude_pid:
                return True
            w = window_info(hwnd)
            if w and w.title.strip() and w.title not in ("Program Manager", "Windows Input Experience"):
                out.append(w)
        except Exception:  # noqa: BLE001
            pass
        return True

    _u.EnumWindows(_WNDENUMPROC(cb), None)
    return out


def find_window(name: str, windows: list[Window] | None = None) -> Window | None:
    windows = list_windows() if windows is None else windows
    scored = [(match_score(w, name), i, w) for i, w in enumerate(windows)]
    scored = [s for s in scored if s[0] > 0]
    if not scored:
        return None
    scored.sort(key=lambda s: (-s[0], s[1]))
    return scored[0][2]


def foreground_process() -> str:
    if not IS_WIN:
        return ""
    w = window_info(_u.GetForegroundWindow())
    if w:
        return w.process
    pid = ctypes.c_ulong(0)
    _u.GetWindowThreadProcessId(_u.GetForegroundWindow(), ctypes.byref(pid))
    return _process_name(pid.value)


def bring_to_front(hwnd: int) -> bool:
    """Khôi phục cửa sổ đang thu nhỏ và đưa lên trước. Windows hạn chế việc "giành" foreground,
    nên thử thêm cách gắn luồng nhập liệu tạm thời nếu lần đầu không được."""
    if not IS_WIN:
        return False
    if _u.IsIconic(hwnd):
        _u.ShowWindow(hwnd, 9)  # SW_RESTORE
    else:
        _u.ShowWindow(hwnd, 5)  # SW_SHOW
    _u.SetForegroundWindow(hwnd)
    if int(_u.GetForegroundWindow() or 0) != int(hwnd):
        fg = _u.GetForegroundWindow()
        me = _k.GetCurrentThreadId()
        other = _u.GetWindowThreadProcessId(fg, None) if fg else 0
        if other and other != me:
            _u.AttachThreadInput(me, other, True)
            try:
                _u.BringWindowToTop(hwnd)
                _u.SetForegroundWindow(hwnd)
            finally:
                _u.AttachThreadInput(me, other, False)
    time.sleep(0.25)
    return int(_u.GetForegroundWindow() or 0) == int(hwnd)


def fit_to_region(hwnd: int, region) -> None:
    """Đặt cửa sổ khớp vùng làm việc để AI nhìn thấy toàn bộ."""
    if not IS_WIN:
        return
    if _u.IsZoomed(hwnd) or _u.IsIconic(hwnd):
        _u.ShowWindow(hwnd, 9)
        time.sleep(0.2)
    left, top, w, h = (int(v) for v in region)
    _u.SetWindowPos(hwnd, None, left, top, w, h, 0x0004 | 0x0040)  # NOZORDER | SHOWWINDOW
    time.sleep(0.3)


def shell_open(exe: str) -> bool:
    if not IS_WIN:
        return False
    rc = ctypes.windll.shell32.ShellExecuteW(None, "open", exe, None, None, 1)
    return int(rc) > 32


# chỉ các tiến trình của menu Start / ô tìm kiếm Windows 10–11 — KHÔNG gồm explorer.exe, để không bao giờ
# gõ tên app rồi Enter vào một cửa sổ File Explorer (có thể mở nhầm file đang chọn)
START_HOSTS = {"searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "searchui.exe"}


def open_via_start(kb, Key, name: str, sleep) -> bool:
    """Mở menu Start, gõ tên, Enter — như người dùng tự tìm. Chỉ gõ khi chắc chắn ô tìm kiếm
    của Windows đang nhận phím."""
    kb.press(Key.cmd)
    kb.release(Key.cmd)
    sleep(0.9)
    if foreground_process().lower() not in START_HOSTS:
        return False
    kb.type(name)
    sleep(1.4)
    if foreground_process().lower() not in START_HOSTS:
        return False
    kb.press(Key.enter)
    kb.release(Key.enter)
    return True


def window_summary(limit: int = 12) -> str:
    """Danh sách cửa sổ đang mở gửi kèm cho AI (để biết có thể switch_app sang đâu)."""
    try:
        wins = list_windows()[:limit]
    except Exception:  # noqa: BLE001
        return ""
    return "\n".join(f"- {w.label()}" for w in wins)
