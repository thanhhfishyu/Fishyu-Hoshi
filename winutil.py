"""Hàm Windows qua ctypes: DPI, kích thước màn hình ảo, kiểm tra cửa sổ đang focus."""
from __future__ import annotations

import ctypes
import sys

IS_WIN = sys.platform == "win32"

# Dùng bản user32 / kernel32 RIÊNG của module này. `ctypes.windll.user32` là đối tượng dùng chung cả tiến trình:
# module khác (apps.py, thư viện uiautomation…) đặt argtypes / restype lên đó thì lời gọi ở đây bị lỗi kiểu
# ("expected LP__RECT instance instead of pointer to _RECT") — bản riêng thì không ai đụng tới được.
if IS_WIN:
    _U = ctypes.WinDLL("user32", use_last_error=True)
    _K = ctypes.WinDLL("kernel32", use_last_error=True)


def enable_dpi_awareness() -> None:
    """Bắt buộc gọi trước khi tạo Tk: để toạ độ chuột, ảnh chụp và cửa sổ chọn vùng
    cùng dùng pixel thật (tránh lệch khi Windows scale 125%/150%)."""
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            _U.SetProcessDPIAware()
        except Exception:
            pass


def virtual_screen() -> tuple[int, int, int, int]:
    """(left, top, width, height) của toàn bộ các màn hình gộp lại."""
    if not IS_WIN:
        return (0, 0, 1920, 1080)
    u = _U
    return (u.GetSystemMetrics(76), u.GetSystemMetrics(77),
            u.GetSystemMetrics(78), u.GetSystemMetrics(79))


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def root_at(x: int, y: int) -> int:
    u = _U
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
    _U.GetWindowTextW(ctypes.c_void_p(hwnd), buf, 256)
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


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def _send_mouse(flags: int, dx: int = 0, dy: int = 0) -> None:
    inp = _INPUT(type=0, u=_INPUTUNION(mi=_MOUSEINPUT(dx, dy, 0, flags, 0, 0)))
    _U.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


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
    u = _U
    u.GetForegroundWindow.restype = ctypes.c_void_p
    u.GetAncestor.restype = ctypes.c_void_p
    u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    fg = u.GetForegroundWindow()
    fg_root = u.GetAncestor(fg, 2) if fg else 0
    # cửa sổ của Fishyu (bảng theo dõi, thông báo) nằm đè lên điểm đó không tính — lấy cửa sổ thật bên dưới
    return bool(fg_root) and fg_root in (root_at(x, y), target_root_at(x, y))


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
    u = _U
    return (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))


def work_areas(fallback: tuple[int, int, int, int] | None = None) -> list[tuple[int, int, int, int]]:
    """Vùng làm việc (trừ thanh taskbar) của từng màn hình, màn hình chính đứng đầu.
    Mỗi phần tử là (left, top, width, height)."""
    if not IS_WIN:
        return [fallback or primary_screen()]
    u = _U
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
        return bool(_U.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd),
                                                                  _WDA_EXCLUDEFROMCAPTURE))
    except Exception:  # noqa: BLE001
        return False


def include_in_capture(tk_window) -> None:
    """Bỏ chế độ ẩn khỏi ảnh chụp (để bạn chụp màn hình app bình thường khi AI không làm việc)."""
    if IS_WIN:
        hwnd = _hwnd_of(tk_window)
        if hwnd:
            try:
                _U.SetWindowDisplayAffinity(ctypes.c_void_p(hwnd), 0)
            except Exception:  # noqa: BLE001
                pass


def make_no_activate(tk_window) -> None:
    """Cửa sổ không cướp bàn phím khi hiện lên / khi bị bấm, và không có nút trên taskbar."""
    if not IS_WIN:
        return
    hwnd = _hwnd_of(tk_window)
    if not hwnd:
        return
    u = _U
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
    u = _U
    u.GetForegroundWindow.restype = ctypes.c_void_p
    return u.GetForegroundWindow() or 0


def set_foreground(hwnd: int) -> None:
    if IS_WIN and hwnd:
        try:
            _U.SetForegroundWindow(ctypes.c_void_p(hwnd))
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


# ------------------------------------------------------------------ icon, lối tắt (2.1)
def set_app_id(app_id: str = "Fishyu.Assistant") -> None:
    """Để taskbar hiện icon của Fishyu (không phải icon Python) và gom cửa sổ đúng nhóm."""
    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:  # noqa: BLE001
            pass


def launch_command() -> tuple[str, str, str]:
    """(chương trình, tham số, thư mục làm việc) để mở lại chính app này từ lối tắt."""
    import os
    if getattr(sys, "frozen", False):
        return sys.executable, "", os.path.dirname(sys.executable)
    script = os.path.abspath(sys.argv[0] if sys.argv and sys.argv[0].endswith(".py")
                             else os.path.join(os.path.dirname(__file__), "app.py"))
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return (pyw if os.path.isfile(pyw) else exe), f'"{script}"', os.path.dirname(script)


def _ps(script: str, env: dict) -> tuple[bool, str]:
    import os
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-Command", script], capture_output=True, text=True, timeout=30,
                           env={**os.environ, **env}, creationflags=0x08000000)  # CREATE_NO_WINDOW
        return r.returncode == 0, (r.stdout or r.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def special_folder(name: str) -> str:
    """"Desktop" hoặc "Programs" (Start Menu) — đúng cả khi Desktop được OneDrive chuyển chỗ."""
    if not IS_WIN:
        import os
        return os.path.expanduser("~/Desktop")
    ok, out = _ps(f"[Environment]::GetFolderPath('{name}')", {})
    return out.splitlines()[-1] if ok and out else ""


def create_shortcut(where: str, name: str, icon: str = "") -> str:
    """Tạo lối tắt .lnk tới app ở `where` ("Desktop" | "Programs"). Trả về đường dẫn file .lnk.
    Giá trị truyền qua biến môi trường nên tên/đường dẫn có dấu cách hay ký tự lạ vẫn an toàn."""
    import os
    if not IS_WIN:
        raise OSError("Chỉ tạo lối tắt được trên Windows")
    folder = special_folder(where)
    if not folder:
        raise OSError("Không tìm thấy thư mục " + where)
    target, args, workdir = launch_command()
    lnk = os.path.join(folder, f"{name}.lnk")
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:FY_LNK);"
              "$s.TargetPath=$env:FY_TARGET;$s.Arguments=$env:FY_ARGS;$s.WorkingDirectory=$env:FY_DIR;"
              "if($env:FY_ICON){$s.IconLocation=$env:FY_ICON};$s.Description='Fishyu Hoshi - trợ lý & đồng nghiệp AI';"
              "$s.Save()")
    ok, out = _ps(script, {"FY_LNK": lnk, "FY_TARGET": target, "FY_ARGS": args, "FY_DIR": workdir,
                           "FY_ICON": icon or (target if getattr(sys, "frozen", False) else "")})
    if not ok or not os.path.isfile(lnk):
        raise OSError(out or "PowerShell không tạo được lối tắt")
    return lnk


def shortcut_exists(where: str, name: str) -> bool:
    import os
    folder = special_folder(where)
    return bool(folder) and os.path.isfile(os.path.join(folder, f"{name}.lnk"))


# ------------------------------------------------------------------ nhân vật nổi (2.2)
def cursor_pos(tk_root=None) -> tuple[int, int]:
    """Vị trí con trỏ chuột trên toàn màn hình (pixel thật)."""
    if IS_WIN:
        pt = _POINT()
        _U.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    if tk_root is not None:
        return tk_root.winfo_pointerxy()
    return 0, 0


def foreground_fullscreen() -> bool:
    """True nếu cửa sổ đang dùng phủ kín cả một màn hình (xem phim, chơi game, trình chiếu)."""
    if not IS_WIN:
        return False
    u = _U
    u.GetForegroundWindow.restype = ctypes.c_void_p
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return False
    cls = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(ctypes.c_void_p(hwnd), cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):  # màn hình nền / taskbar
        return False
    r = _RECT()
    u.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
    u.MonitorFromWindow.restype = ctypes.c_void_p
    mon = u.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(_MONITORINFO)
    if not u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi)):
        return False
    m = mi.rcMonitor
    return r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom



class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds() -> float:
    """Số giây kể từ lần cuối bạn chạm chuột / bàn phím (0 nếu không đọc được)."""
    if not IS_WIN:
        return 0.0
    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not _U.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        tick = _K.GetTickCount() & 0xFFFFFFFF
        return max(0.0, ((tick - info.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:  # noqa: BLE001
        return 0.0


def foreground_pid() -> int:
    if not IS_WIN:
        return 0
    try:
        pid = ctypes.c_ulong(0)
        _U.GetWindowThreadProcessId(ctypes.c_void_p(foreground_hwnd()), ctypes.byref(pid))
        return int(pid.value)
    except Exception:  # noqa: BLE001
        return 0


# --------------------------------------------------------------------------- chặn menu hệ thống mở bằng bàn phím
_WM_SYSCOMMAND, _SC_KEYMENU = 0x0112, 0xF100
_guards: dict[int, tuple] = {}     # hwnd → (hàm callback, WndProc cũ) — giữ tham chiếu để không bị thu gom
guard_hits = 0                     # số lần đã chặn (để kiểm tra)

if IS_WIN:
    _WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                                  ctypes.c_ssize_t)
    _UG = ctypes.WinDLL("user32")   # bản riêng cho phần này: make_no_activate đặt kiểu khác cho SetWindowLongPtrW
    _UG.CallWindowProcW.restype = ctypes.c_ssize_t
    _UG.CallWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t,
                                    ctypes.c_ssize_t]
    _SETWLP = getattr(_UG, "SetWindowLongPtrW", None) or _UG.SetWindowLongW
    _SETWLP.restype = ctypes.c_void_p
    _SETWLP.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]


def block_keyboard_sysmenu(tk_window) -> bool:
    """Không cho menu hệ thống (Khôi phục / Di chuyển / … / Đóng) bật lên từ BÀN PHÍM trên cửa sổ này.

    Một số bộ gõ tiếng Việt gửi kèm phím Alt (hoặc Alt+Space) khi gõ chữ — Windows hiểu là "mở menu hệ thống",
    menu bật ra giữa lúc đang gõ, gõ tiếp chữ "c" là trúng mục Đóng và app tắt. Chặn lệnh SC_KEYMENU ở đây;
    bấm chuột vào biểu tượng / chuột phải thanh tiêu đề vẫn mở menu bình thường."""
    if not IS_WIN:
        return False
    hwnd = _hwnd_of(tk_window)
    if not hwnd:
        return False
    if hwnd in _guards:
        return True
    holder: dict = {}

    def proc(h, msg, wp, lp):
        global guard_hits
        try:
            if msg == _WM_SYSCOMMAND and (wp & 0xFFF0) == _SC_KEYMENU:
                guard_hits += 1
                return 0
            return _UG.CallWindowProcW(holder["old"], h, msg, wp, lp)
        except Exception:  # noqa: BLE001 — không bao giờ để lỗi Python lọt vào vòng thông điệp của Windows
            return 0

    cb = _WNDPROC(proc)
    holder["old"] = _SETWLP(ctypes.c_void_p(hwnd), -4, ctypes.cast(cb, ctypes.c_void_p))   # GWLP_WNDPROC
    if not holder["old"]:
        return False
    _guards[hwnd] = (cb, holder["old"])
    return True


# --------------------------------------------------------------------------- gõ chữ (kể cả tiếng Việt có dấu)
_KEYEVENTF_KEYUP, _KEYEVENTF_UNICODE = 0x0002, 0x0004


def send_unicode_text(text: str) -> int:
    """Gõ chữ bằng sự kiện Unicode (VK_PACKET) cho MỌI ký tự — kể cả chữ không dấu.

    Nếu gõ chữ không dấu bằng phím thật thì bộ gõ tiếng Việt đang bật (Vietnamese Telex của Windows, Unikey…) sẽ
    biến đổi chúng ("aa" → "â", "s" → dấu sắc) và giữ lại trong ô soạn, còn chữ có dấu gửi bằng Unicode lại chen
    ngang → câu bị nát ("Cho bn" + "àạ…" dồn cuối). Gửi toàn bộ bằng Unicode thì bộ gõ không can thiệp."""
    if not IS_WIN or not text:
        return 0
    data = text.encode("utf-16-le")
    units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
    arr = (_INPUT * (len(units) * 2))()
    for i, cu in enumerate(units):
        arr[2 * i] = _INPUT(type=1, u=_INPUTUNION(ki=_KEYBDINPUT(0, cu, _KEYEVENTF_UNICODE, 0, 0)))
        arr[2 * i + 1] = _INPUT(type=1, u=_INPUTUNION(
            ki=_KEYBDINPUT(0, cu, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, 0, 0)))
    return int(_U.SendInput(len(arr), arr, ctypes.sizeof(_INPUT)))


_WM_IME_CONTROL, _IMC_GETOPENSTATUS, _IMC_SETOPENSTATUS = 0x0283, 0x0005, 0x0006
if IS_WIN:
    try:
        _IMM = ctypes.WinDLL("imm32")
        _IMM.ImmGetDefaultIMEWnd.restype = ctypes.c_void_p
        _IMM.ImmGetDefaultIMEWnd.argtypes = [ctypes.c_void_p]
    except OSError:
        _IMM = None
    _UM = ctypes.WinDLL("user32")       # bản riêng cho SendMessageTimeoutW
    _UM.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    _UM.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t,
                                        ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]


def _ime_msg(hwnd: int, cmd: int, value: int = 0) -> int | None:
    if not IS_WIN or not hwnd or _IMM is None:
        return None
    ime = _IMM.ImmGetDefaultIMEWnd(ctypes.c_void_p(hwnd))
    if not ime:
        return None
    res = ctypes.c_size_t(0)
    ok = _UM.SendMessageTimeoutW(ime, _WM_IME_CONTROL, cmd, value, 0x0002, 300, ctypes.byref(res))  # ABORTIFHUNG
    return int(res.value) if ok else None


def ime_pause(hwnd: int | None = None) -> tuple[int, bool]:
    """Tạm tắt bộ gõ (IME) của cửa sổ đang nhận phím trong lúc trợ lý gõ. Trả về để ime_resume bật lại."""
    hwnd = hwnd or foreground_hwnd()
    try:
        was_open = _ime_msg(hwnd, _IMC_GETOPENSTATUS)
        if was_open:
            _ime_msg(hwnd, _IMC_SETOPENSTATUS, 0)
            return hwnd, True
    except Exception:  # noqa: BLE001
        pass
    return hwnd, False


def ime_resume(state: tuple[int, bool]) -> None:
    hwnd, was_open = state
    if was_open:
        try:
            _ime_msg(hwnd, _IMC_SETOPENSTATUS, 1)
        except Exception:  # noqa: BLE001
            pass


# ------------------------------------------------------------------ cửa sổ của chính app không được hứng cú bấm của AI
# Bảng theo dõi, thông báo nổi, nhân vật… được ẩn khỏi ảnh chụp gửi AI (exclude_from_capture). AI vì thế "nhìn xuyên"
# qua chúng — nhưng chuột thì không: cú bấm rơi vào chỗ bị che sẽ trúng cửa sổ của Fishyu thay vì nút AI nhắm tới.
# Lúc bấm, các cửa sổ đó được cho "bấm xuyên qua" (WS_EX_TRANSPARENT) rồi trả lại như cũ ngay sau đó.
_WS_EX_TRANSPARENT, _WS_EX_LAYERED, _LWA_ALPHA = 0x00000020, 0x00080000, 0x2
_GA_ROOT, _GW_HWNDNEXT = 2, 2
if IS_WIN:
    _UC = ctypes.WinDLL("user32", use_last_error=True)    # bản riêng: argtypes không đụng với phần khác
    _UC.WindowFromPoint.restype = ctypes.c_void_p
    _UC.WindowFromPoint.argtypes = [_POINT]
    _UC.GetAncestor.restype = ctypes.c_void_p
    _UC.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _UC.GetWindow.restype = ctypes.c_void_p
    _UC.GetWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _UC.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    _UC.IsWindowVisible.argtypes = [ctypes.c_void_p]
    _UC.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_RECT)]
    _GWLP = getattr(_UC, "GetWindowLongPtrW", None) or _UC.GetWindowLongW
    _SWLP = getattr(_UC, "SetWindowLongPtrW", None) or _UC.SetWindowLongW
    _GWLP.restype = ctypes.c_ssize_t
    _GWLP.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _SWLP.restype = ctypes.c_ssize_t
    _SWLP.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    _UC.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ubyte, ctypes.c_ulong]
    _UC.RedrawWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]


def _pid_of(hwnd) -> int:
    pid = ctypes.c_ulong(0)
    _UC.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _top_at(x: int, y: int) -> int:
    h = _UC.WindowFromPoint(_POINT(int(x), int(y)))
    return (_UC.GetAncestor(h, _GA_ROOT) or h or 0) if h else 0


def own_window_at(x: int, y: int) -> int:
    """Cửa sổ trên cùng tại (x, y) nếu nó là của chính app (0 nếu không)."""
    if not IS_WIN:
        return 0
    import os
    try:
        h = _top_at(x, y)
        return h if h and _pid_of(h) == os.getpid() else 0
    except Exception:  # noqa: BLE001
        return 0


class click_through_own:
    """with click_through_own([(x, y), …]) as n: — trong khối này, cửa sổ của app đang che các điểm đó không hứng
    chuột (n = số cửa sổ đã cho bấm xuyên). Ra khỏi khối là trả lại như cũ."""

    def __init__(self, points):
        self.points = [(int(x), int(y)) for x, y in points]
        self.changed: list[tuple[int, int]] = []

    def __enter__(self) -> int:
        if not IS_WIN:
            return 0
        try:
            for x, y in self.points:
                for _ in range(6):                      # có thể có vài cửa sổ chồng nhau
                    h = own_window_at(x, y)
                    if not h or any(h == c[0] for c in self.changed):
                        break
                    old = int(_GWLP(h, _GWL_EXSTYLE))
                    _SWLP(h, _GWL_EXSTYLE, old | _WS_EX_TRANSPARENT | _WS_EX_LAYERED)
                    if not old & _WS_EX_LAYERED:        # mới thành "layered" thì phải đặt độ mờ, không là biến mất
                        _UC.SetLayeredWindowAttributes(h, 0, 255, _LWA_ALPHA)
                    self.changed.append((h, old))
        except Exception:  # noqa: BLE001 — không làm hỏng cú bấm vì chuyện này
            pass
        return len(self.changed)

    def __exit__(self, *exc):
        for h, old in reversed(self.changed):
            try:
                _SWLP(h, _GWL_EXSTYLE, old)
                if not old & _WS_EX_LAYERED:
                    _UC.RedrawWindow(h, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0400)  # INVALIDATE|ERASE|ALLCHILDREN|FRAME
            except Exception:  # noqa: BLE001
                pass
        self.changed.clear()
        return False


def target_root_at(x: int, y: int) -> int:
    """Cửa sổ gốc tại (x, y) mà AI đang làm việc — bỏ qua cửa sổ của chính app (bảng theo dõi, thông báo…)
    nằm đè lên, lấy cửa sổ ngay bên dưới."""
    if not IS_WIN:
        return 0
    import os
    me = os.getpid()
    try:
        h = _top_at(x, y)
        if not h or _pid_of(h) != me:
            return h or 0
        w, n = _UC.GetWindow(h, _GW_HWNDNEXT), 0
        while w and n < 600:
            n += 1
            if _UC.IsWindowVisible(w) and _pid_of(w) != me:
                r = _RECT()
                ex = int(_GWLP(w, _GWL_EXSTYLE))
                clickthrough = (ex & _WS_EX_TRANSPARENT) and (ex & _WS_EX_LAYERED)
                if (not clickthrough and _UC.GetWindowRect(w, ctypes.byref(r))
                        and r.left <= x < r.right and r.top <= y < r.bottom):
                    return w
            w = _UC.GetWindow(w, _GW_HWNDNEXT)
    except Exception:  # noqa: BLE001
        pass
    return 0


def dpi_scale() -> float:
    """Hệ số phóng to màn hình chính (1.0 = 100%, 1.5 = 150%)."""
    if not IS_WIN:
        return 1.0
    try:
        return max(1.0, _UC.GetDpiForSystem() / 96.0)
    except Exception:  # noqa: BLE001
        return 1.0
