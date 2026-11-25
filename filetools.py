"""Chế độ "Làm với file": trợ lý làm thẳng trên file trong một thư mục (giống Codex / Claude Code, cho việc văn phòng).

Không nhìn màn hình, không dùng chuột — dùng công cụ:
- Đọc (không cần hỏi): xem thư mục, đọc file chữ / CSV / Excel / Word, tìm chữ trong các file.
- Thay đổi (luôn hỏi bạn trước, kèm bản xem trước): ghi file, sửa một đoạn trong file, chạy đoạn Python.
- Trước thay đổi đầu tiên, cả thư mục được sao lưu vào %APPDATA%\\AutoStudy\\backups\\… — khôi phục bằng một nút.
- Không bao giờ đọc / ghi ngoài thư mục làm việc.
"""
from __future__ import annotations

import datetime as dt
import difflib
import filecmp
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field

from config import config_dir

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".idea", ".vs", "$RECYCLE.BIN",
             "System Volume Information"}
TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ".css", ".js", ".ts", ".py", ".ini",
            ".cfg", ".toml", ".yaml", ".yml", ".log", ".sql", ".bat", ".cmd", ".ps1", ".sh", ".java", ".c", ".h",
            ".cpp", ".cs", ".go", ".rs", ".php", ".rb", ".srt", ".vtt", ".tex", ".rtf", ".svg", ".env", ".jsonl"}
OFFICE_EXT = {".xlsx", ".xlsm", ".docx"}
UNSUPPORTED = {".xls": "Excel đời cũ (.xls)", ".doc": "Word đời cũ (.doc)", ".pptx": "PowerPoint",
               ".ppt": "PowerPoint", ".pdf": "PDF"}
MAX_OUT = 12000              # ký tự tối đa mỗi kết quả đọc gửi cho AI
MAX_RUN_OUT = 4000           # ký tự tối đa kết quả chạy code
LIST_LIMIT = 300
SCAN_LIMIT = 20000           # số file tối đa khi quét thư mục
BACKUP_MAX_BYTES = 400 * 1024 * 1024
BACKUP_MAX_FILES = 20000


class ToolError(Exception):
    """Lỗi do yêu cầu của AI (đường dẫn sai, đoạn cần sửa không có…) — báo lại cho AI để nó tự sửa."""


class Cancelled(Exception):
    """Người dùng bấm Dừng trong lúc đoạn code đang chạy."""


@dataclass
class Change:
    """Một thay đổi trợ lý xin làm — chỉ thực hiện khi bạn bấm Cho phép."""
    kind: str                       # "write" | "edit" | "run"
    title: str
    preview: str                    # diff hoặc mã nguồn
    warnings: list[str] = field(default_factory=list)
    path: str = ""                  # đường dẫn tuyệt đối (write / edit)
    content: str = ""               # nội dung mới (write / edit) hoặc mã (run)
    before: str | None = None       # nội dung lúc xin duyệt — file đổi trong lúc chờ thì không ghi đè
    encoding: str = "utf-8"
    newline: str | None = None
    timeout: int = 60
    why: str = ""
    backup_note: str = ""


# --------------------------------------------------------------------------- tiện ích
def _within(path: str, root: str) -> bool:
    p, r = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
    try:
        return os.path.commonpath([p, r]) == r
    except ValueError:  # khác ổ đĩa
        return False


def _size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def _slug(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s[:40] or "viec"


def _clip(text: str, limit: int, hint: str = "") -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… (cắt bớt, còn {len(text) - limit} ký tự{'; ' + hint if hint else ''})"


def read_text(path: str, limit: int = 5 * 1024 * 1024) -> tuple[str, str, str | None]:
    """(nội dung, bảng mã, kiểu xuống dòng). ToolError nếu là file nhị phân."""
    with open(path, "rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ToolError(f"file quá lớn ({_size(os.path.getsize(path))}) để đọc như văn bản")
    if b"\x00" in raw[:8192]:
        raise ToolError("đây là file nhị phân, không đọc như văn bản được")
    newline = "\r\n" if b"\r\n" in raw[:65536] else None
    for enc in ("utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8", "cp1258"):
        try:
            text = raw.decode(enc)
            return text.replace("\r\n", "\n").replace("\r", "\n"), enc, newline
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1").replace("\r\n", "\n"), "latin-1", newline


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat(sep=" ") if isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, float):
        return f"{v:.10g}"
    s = str(v).replace("\n", "\\n")
    return s if len(s) <= 80 else s[:77] + "…"


def read_xlsx(path: str, sheet: str = "", start_row: int = 1, rows: int = 60, max_cols: int = 30) -> str:
    """Ô có địa chỉ: công thức hiện dạng "=B2*C2 → 24" (giá trị Excel đã tính lần lưu trước, nếu có)."""
    import openpyxl
    from openpyxl.utils import get_column_letter
    try:
        wb_f = openpyxl.load_workbook(path, read_only=True, data_only=False)
    except Exception as e:  # noqa: BLE001
        raise ToolError(f"không mở được file Excel: {e}") from e
    try:
        wb_v = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001
        wb_v = None
    try:
        names = wb_f.sheetnames
        if sheet and sheet not in names:
            raise ToolError(f"không có sheet '{sheet}'. Các sheet: {names}")
        start_row, rows = max(1, int(start_row or 1)), max(1, min(int(rows or 60), 500))
        out = [f"Excel workbook — sheets: {names}"]
        for name in ([sheet] if sheet else names):
            ws = wb_f[name]
            wv = wb_v[name] if wb_v is not None else None
            dims = f"{ws.max_row or '?'} rows × {ws.max_column or '?'} cols"
            out.append(f"\n## Sheet '{name}' ({dims}) — rows {start_row}..{start_row + rows - 1}")
            vals = wv.iter_rows(min_row=start_row, max_row=start_row + rows - 1, max_col=max_cols,
                                values_only=True) if wv is not None else None
            empty = True
            for r, frow in enumerate(ws.iter_rows(min_row=start_row, max_row=start_row + rows - 1,
                                                  max_col=max_cols, values_only=True), start_row):
                vrow = next(vals, None) if vals is not None else None
                cells = []
                for ci, fv in enumerate(frow, 1):
                    if fv is None or fv == "":
                        continue
                    s = f"{get_column_letter(ci)}{r}: {_cell(fv)}"
                    if isinstance(fv, str) and fv.startswith("="):
                        cached = vrow[ci - 1] if vrow is not None and ci - 1 < len(vrow) else None
                        s += f" → {_cell(cached)}" if cached is not None else " → (chưa tính)"
                    cells.append(s)
                if cells:
                    empty = False
                    out.append(" | ".join(cells))
                if sum(len(x) for x in out) > MAX_OUT:
                    out.append(f"… (đủ giới hạn — đọc tiếp với \"sheet\": \"{name}\", \"start_row\": {r + 1})")
                    return "\n".join(out)
            if empty:
                out.append("(không có dữ liệu trong các dòng này)")
        return "\n".join(out)
    finally:
        wb_f.close()
        if wb_v is not None:
            wb_v.close()


def read_docx(path: str) -> str:
    """Đoạn văn đánh số [p1], [p2]… (tiêu đề có dấu #) và bảng theo hàng."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try:
        d = docx.Document(path)
    except Exception as e:  # noqa: BLE001
        raise ToolError(f"không mở được file Word: {e}") from e
    out, pi, ti = ["Word document (paragraphs numbered in order; tables shown row by row):"], 0, 0
    for el in d.element.body.iterchildren():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "p":
            pi += 1
            p = Paragraph(el, d)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            m = re.match(r"Heading (\d)", style)
            prefix = "#" * int(m.group(1)) + " " if m else ("• " if "List" in style else "")
            out.append(f"[p{pi}] {prefix}{text}")
        elif tag == "tbl":
            ti += 1
            t = Table(el, d)
            out.append(f"[table {ti}] {len(t.rows)} rows")
            for ri, row in enumerate(t.rows, 1):
                out.append(f"  r{ri}: " + " | ".join(c.text.strip().replace("\n", " ") for c in row.cells))
                if ri >= 80:
                    out.append("  …")
                    break
        if sum(len(x) for x in out) > MAX_OUT:
            out.append("… (tài liệu dài — đọc phần còn lại bằng run_python với python-docx)")
            break
    return "\n".join(out)


# ---- cảnh báo khi xin chạy code
DANGER = [
    (r"\b(os\.remove|os\.unlink|os\.rmdir|os\.removedirs|shutil\.rmtree|send2trash)\b|\.unlink\(|\.rmdir\(",
     "Xoá file hoặc thư mục"),
    (r"\b(shutil\.move|os\.rename|os\.replace|os\.renames)\b|\.rename\(", "Đổi tên / di chuyển file"),
    (r"\b(subprocess|os\.system|os\.popen|os\.startfile|os\.exec\w*|os\.spawn\w*)\b", "Chạy chương trình khác"),
    (r"\b(requests|urllib|http\.client|socket|ftplib|smtplib|aiohttp|httpx|webbrowser)\b", "Kết nối mạng / Internet"),
    (r"\b(winreg|ctypes|_winapi|msvcrt)\b", "Can thiệp hệ thống (registry / Windows API)"),
    (r"(?<![\w.])(eval|exec|compile|__import__)\s*\(", "Chạy mã sinh động (khó biết trước sẽ làm gì)"),
    (r"\b(expanduser|getenv)\b|Path\.home|os\.environ", "Đọc thư mục cá nhân / biến môi trường"),
    (r"\.\.[\\/]", "Đường dẫn đi ra ngoài thư mục làm việc (..)"),
]
_ABS = re.compile(r"""[rRbBuUfF]{0,2}(['"])((?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|Windows|Program))[^'"\n]*)\1""")


def code_warnings(code: str, root: str) -> list[str]:
    out = []
    body = code
    for rx, label in DANGER:
        if re.search(rx, body) and label not in out:
            out.append(label)
    for m in _ABS.finditer(body):
        p = m.group(2)
        if not _within(p, root):
            out.append(f"Đường dẫn ngoài thư mục làm việc: {p[:80]}")
    return out


# --------------------------------------------------------------------------- chạy code
def script_command(script: str, out: str) -> list[str]:
    """Bản exe chạy code bằng chính FishyuHoshi.exe (không cần cài Python); bản chạy từ mã nguồn dùng python hiện tại."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--run-script", script, out]
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "script_runner.py")
    return [sys.executable, "-X", "utf8", runner, script, out]


def _kill(p: subprocess.Popen) -> None:
    """Dừng đoạn code; máy bận thì tiến trình có thể tắt chậm — không coi đó là lỗi."""
    try:
        p.kill()
        p.wait(20)
    except (OSError, subprocess.TimeoutExpired):
        pass


def run_script(code: str, cwd: str, timeout: int = 60, stop_event=None) -> tuple[str, int | None, bool]:
    """(kết quả in ra, mã thoát, có bị quá giờ không). Cancelled nếu bấm Dừng."""
    folder = os.path.join(config_dir(), "scripts")
    os.makedirs(folder, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    fd, script = tempfile.mkstemp(prefix=f"script-{stamp}-", suffix=".py", dir=folder)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(code)
    out_path = script[:-3] + ".out.txt"
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
    p = subprocess.Popen(script_command(script, out_path), cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    t0, timed_out = time.time(), False
    try:
        while p.poll() is None:
            if stop_event is not None and stop_event.is_set():
                _kill(p)
                raise Cancelled()
            if time.time() - t0 > timeout:
                _kill(p)
                timed_out = True
                break
            time.sleep(0.1)
    finally:
        try:
            with open(out_path, "r", encoding="utf-8", errors="replace") as f:
                output = f.read()
            os.remove(out_path)
        except OSError:
            output = ""
    _prune_scripts(folder)
    return output, p.returncode, timed_out


def _prune_scripts(folder: str, keep: int = 60) -> None:
    try:
        files = sorted((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".py")),
                       key=os.path.getmtime)
        for path in files[:-keep]:
            os.remove(path)
    except OSError:
        pass


# --------------------------------------------------------------------------- thư mục làm việc
class Workspace:
    def __init__(self, root: str, label: str = "", log=None, backup_root: str | None = None):
        if not root or not os.path.isdir(root):
            raise ToolError(f"không tìm thấy thư mục làm việc: {root or '(chưa chọn)'}")
        self.root = os.path.realpath(root)
        self.label = label
        self.log = log or (lambda *_a: None)
        self.backup_root = backup_root or os.path.join(config_dir(), "backups")
        self.backup_dir = ""
        self.partial = False
        self.backup_files: list[str] = []
        self.created: list[str] = []
        self.modified: list[str] = []
        self.deleted: list[str] = []

    # ---------------------------------------------------------------- đường dẫn
    def resolve(self, path) -> str:
        p = str(path or ".").strip().strip('"').strip("'") or "."
        full = os.path.realpath(os.path.join(self.root, p))
        if not _within(full, self.root):
            raise ToolError(f"'{p}' nằm ngoài thư mục làm việc — chỉ được dùng file bên trong {self.root}")
        return full

    def rel(self, full: str) -> str:
        r = os.path.relpath(full, self.root)
        return "." if r == "." else r.replace("\\", "/")

    def _iter_files(self, base: str | None = None):
        n = 0
        for d, dirs, files in os.walk(base or self.root):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for name in sorted(files):
                n += 1
                if n > SCAN_LIMIT:
                    return
                yield os.path.join(d, name)

    def scan(self) -> dict[str, tuple[int, int]]:
        snap = {}
        for full in self._iter_files():
            try:
                st = os.stat(full)
            except OSError:
                continue
            snap[self.rel(full)] = (st.st_size, st.st_mtime_ns)
        return snap

    # ---------------------------------------------------------------- công cụ đọc
    def list_dir(self, path=".", depth=2) -> str:
        base = self.resolve(path)
        if not os.path.isdir(base):
            raise ToolError(f"'{path}' không phải thư mục")
        depth = max(1, min(int(depth or 2), 4))
        lines: list[str] = []
        count = 0

        def walk(d, level, prefix):
            nonlocal count
            try:
                entries = sorted(os.scandir(d), key=lambda e: (not e.is_dir(), e.name.lower()))
            except OSError as e:
                lines.append(f"{prefix}(không đọc được: {e.strerror})")
                return
            for e in entries:
                if count >= LIST_LIMIT:
                    return
                count += 1
                if e.is_dir(follow_symlinks=False):
                    if e.name in SKIP_DIRS:
                        lines.append(f"{prefix}{e.name}/ (bỏ qua)")
                        continue
                    lines.append(f"{prefix}{e.name}/")
                    if level < depth:
                        walk(e.path, level + 1, prefix + "  ")
                else:
                    try:
                        st = e.stat()
                        when = dt.datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")
                        lines.append(f"{prefix}{e.name}  ({_size(st.st_size)}, sửa {when})")
                    except OSError:
                        lines.append(f"{prefix}{e.name}")

        walk(base, 1, "")
        if count >= LIST_LIMIT:
            lines.append(f"… (dừng ở {LIST_LIMIT} mục — xem từng thư mục con để thấy thêm)")
        head = f"{self.rel(base)}/"
        return head + "\n" + ("\n".join(lines) if lines else "(thư mục trống)")

    def read_file(self, path, start=1, lines=300, sheet="", start_row=1, rows=60) -> str:
        full = self.resolve(path)
        if os.path.isdir(full):
            raise ToolError(f"'{path}' là thư mục — dùng list_dir")
        if not os.path.isfile(full):
            raise ToolError(f"không có file '{path}' (xem lại bằng list_dir)")
        ext = os.path.splitext(full)[1].lower()
        if ext in (".xlsx", ".xlsm"):
            return read_xlsx(full, str(sheet or ""), int(start_row or 1), int(rows or 60))
        if ext == ".docx":
            return read_docx(full)
        if ext in UNSUPPORTED:
            raise ToolError(f"chưa đọc trực tiếp được {UNSUPPORTED[ext]}. Nhờ {'' if ext == '.pdf' else 'bạn '}"
                            "lưu lại dưới dạng .xlsx / .docx / .txt, hoặc hỏi người dùng")
        if ext in (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"):
            from PIL import Image
            with Image.open(full) as im:
                return f"ảnh {im.format} {im.width}×{im.height}px, {_size(os.path.getsize(full))} (không xem được nội dung ảnh)"
        text, enc, _nl = read_text(full)
        all_lines = text.split("\n")
        start = max(1, int(start or 1))
        count = max(1, min(int(lines or 300), 2000))
        chunk = all_lines[start - 1:start - 1 + count]
        body = "\n".join(f"{i}\t{ln[:500]}" for i, ln in enumerate(chunk, start))
        end = start + len(chunk) - 1
        head = f"{self.rel(full)} — {len(all_lines)} dòng, bảng mã {enc}; hiển thị dòng {start}–{end}"
        out = head + "\n" + body
        if end < len(all_lines):
            out += f"\n… (còn {len(all_lines) - end} dòng — đọc tiếp với \"start\": {end + 1})"
        return _clip(out, MAX_OUT, "đọc tiếp bằng \"start\"")

    def search(self, pattern, path=".", glob="", max_hits=80) -> str:
        pattern = str(pattern or "")
        if not pattern:
            raise ToolError("thiếu \"pattern\"")
        try:
            rx = re.compile(pattern, re.IGNORECASE)
        except re.error:
            rx = re.compile(re.escape(pattern), re.IGNORECASE)
        base = self.resolve(path)
        files = [base] if os.path.isfile(base) else self._iter_files(base)
        hits, scanned = [], 0
        for full in files:
            name = os.path.basename(full)
            if glob and not fnmatch.fnmatch(name.lower(), str(glob).lower()):
                continue
            ext = os.path.splitext(name)[1].lower()
            try:
                if os.path.getsize(full) > 10 * 1024 * 1024:
                    continue
                scanned += 1
                if ext in (".xlsx", ".xlsm"):
                    hits += self._search_xlsx(full, rx)
                elif ext == ".docx":
                    import docx
                    for i, p in enumerate(docx.Document(full).paragraphs, 1):
                        if rx.search(p.text):
                            hits.append(f"{self.rel(full)} [p{i}]: {p.text.strip()[:200]}")
                elif ext in TEXT_EXT or not ext:
                    text, _e, _n = read_text(full, 2 * 1024 * 1024)
                    for i, line in enumerate(text.split("\n"), 1):
                        if rx.search(line):
                            hits.append(f"{self.rel(full)}:{i}: {line.strip()[:200]}")
            except (ToolError, OSError, ValueError, KeyError):
                continue
            except Exception:  # noqa: BLE001 — file hỏng thì bỏ qua
                continue
            if len(hits) >= max_hits:
                break
        if not hits:
            return f"không tìm thấy \"{pattern}\" (đã xem {scanned} file)"
        more = " (có thể còn nữa)" if len(hits) >= max_hits else ""
        return f"{len(hits[:max_hits])} kết quả{more}:\n" + "\n".join(hits[:max_hits])

    def _search_xlsx(self, full: str, rx) -> list[str]:
        import openpyxl
        from openpyxl.utils import get_column_letter
        out = []
        wb = openpyxl.load_workbook(full, read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                for r, row in enumerate(ws.iter_rows(values_only=True, max_row=5000), 1):
                    for ci, v in enumerate(row, 1):
                        if v is not None and rx.search(str(v)):
                            out.append(f"{self.rel(full)} [{ws.title}!{get_column_letter(ci)}{r}]: {_cell(v)}")
                            if len(out) >= 40:
                                return out
        finally:
            wb.close()
        return out

    # ---------------------------------------------------------------- xin thay đổi
    def _diff(self, rel: str, old: str, new: str) -> str:
        d = difflib.unified_diff(old.split("\n"), new.split("\n"), fromfile=f"{rel} (cũ)", tofile=f"{rel} (mới)",
                                 lineterm="", n=3)
        return "\n".join(d)

    def propose_write(self, path, content) -> Change:
        full = self.resolve(path)
        rel = self.rel(full)
        ext = os.path.splitext(full)[1].lower()
        if ext in OFFICE_EXT or ext in UNSUPPORTED:
            raise ToolError("write_file chỉ ghi file chữ. Với Excel / Word hãy dùng run_python (openpyxl / python-docx)")
        if os.path.isdir(full):
            raise ToolError(f"'{path}' là thư mục")
        content = str(content if content is not None else "")
        if os.path.exists(full):
            old, enc, nl = read_text(full)
            if old == content:
                raise ToolError(f"{rel} đã có đúng nội dung này rồi")
            return Change("write", f"Ghi đè file {rel}", self._diff(rel, old, content),
                          ["Thay toàn bộ nội dung file đang có"], full, content, old, enc, nl)
        enc = "utf-8-sig" if ext in (".csv", ".tsv") else "utf-8"   # Excel mở CSV tiếng Việt không lỗi phông
        n = content.count("\n") + 1
        return Change("write", f"Tạo file mới {rel}", f"(file mới, {n} dòng)\n\n{content}", [], full, content, None,
                      enc, None)

    def propose_edit(self, path, old, new, replace_all=False) -> Change:
        full = self.resolve(path)
        rel = self.rel(full)
        if not os.path.isfile(full):
            raise ToolError(f"không có file '{path}'")
        if os.path.splitext(full)[1].lower() in OFFICE_EXT:
            raise ToolError("edit_file chỉ sửa file chữ. Với Excel / Word hãy dùng run_python")
        old, new = str(old or ""), str(new if new is not None else "")
        if not old:
            raise ToolError("thiếu \"old\" (đoạn chữ cần thay)")
        text, enc, nl = read_text(full)
        old_n, new_n = old.replace("\r\n", "\n"), new.replace("\r\n", "\n")
        n = text.count(old_n)
        if n == 0:
            raise ToolError(f"không thấy đoạn \"old\" trong {rel} — đọc lại file và chép đúng từng ký tự "
                            "(kể cả dấu cách, xuống dòng)")
        if n > 1 and not replace_all:
            raise ToolError(f"đoạn \"old\" xuất hiện {n} lần trong {rel} — thêm vài chữ xung quanh để chỉ còn một "
                            "chỗ, hoặc đặt \"all\": true để thay tất cả")
        result = text.replace(old_n, new_n) if replace_all else text.replace(old_n, new_n, 1)
        if result == text:
            raise ToolError("nội dung mới giống hệt nội dung cũ")
        title = f"Sửa file {rel}" + (f" ({n} chỗ)" if replace_all and n > 1 else "")
        return Change("edit", title, self._diff(rel, text, result), [], full, result, text, enc, nl)

    def propose_run(self, code, why="", timeout=60) -> Change:
        code = str(code or "")
        if not code.strip():
            raise ToolError("thiếu \"code\"")
        try:
            compile(code, "<script>", "exec")
        except SyntaxError as e:
            raise ToolError(f"đoạn code có lỗi cú pháp ở dòng {e.lineno}: {e.msg}") from e
        timeout = max(5, min(int(timeout or 60), 600))
        why = str(why or "").strip()
        title = "Chạy đoạn Python" + (f" — {why[:80]}" if why else "")
        ch = Change("run", title, code, code_warnings(code, self.root), content=code, timeout=timeout, why=why)
        if timeout > 120:
            ch.warnings.append(f"Cho chạy tối đa {timeout} giây")
        return ch

    def backup_status(self) -> str:
        if self.backup_dir and self.partial:
            return ("Thư mục quá lớn nên chỉ sao lưu từng file được sửa trực tiếp; file do đoạn code thay đổi "
                    "sẽ KHÔNG có bản sao lưu.")
        if self.backup_dir:
            return f"Thư mục đã được sao lưu trước đó ({os.path.basename(self.backup_dir)}) — khôi phục được."
        return "Trước khi thay đổi, cả thư mục sẽ được sao lưu để khôi phục được."

    # ---------------------------------------------------------------- thực hiện (sau khi được duyệt)
    def apply(self, ch: Change, stop_event=None) -> str:
        self.ensure_backup()
        if ch.kind in ("write", "edit"):
            return self._write(ch)
        if ch.kind == "run":
            return self._run(ch, stop_event)
        raise ToolError(f"không rõ thay đổi '{ch.kind}'")

    def _write(self, ch: Change) -> str:
        full, rel = ch.path, self.rel(ch.path)
        exists = os.path.exists(full)
        cur = read_text(full)[0] if exists else None
        if cur != ch.before:
            raise ToolError(f"{rel} vừa bị thay đổi trong lúc chờ duyệt — đọc lại rồi đề xuất lại")
        self._backup_file(full)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = full + ".fishyu-tmp"
        try:
            with open(tmp, "w", encoding=ch.encoding, newline=ch.newline) as f:
                f.write(ch.content)
            os.replace(tmp, full)
        except PermissionError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise ToolError(f"không ghi được {rel} — file đang mở trong chương trình khác? Đóng file rồi thử lại "
                            f"({e.strerror})") from e
        self._record(created=[] if exists else [rel], modified=[rel] if exists else [])
        return f"đã {'sửa' if exists else 'tạo'} {rel} ({ch.content.count(chr(10)) + 1} dòng)"

    def _run(self, ch: Change, stop_event) -> str:
        before = self.scan()
        self.log(f"   ▷ đang chạy code (tối đa {ch.timeout}s)…")
        output, code, timed_out = run_script(ch.content, self.root, ch.timeout, stop_event)
        after = self.scan()
        created = sorted(k for k in after if k not in before)
        modified = sorted(k for k in after if k in before and after[k] != before[k])
        deleted = sorted(k for k in before if k not in after)
        self._record(created, modified, deleted)
        head = (f"QUÁ GIỜ — đã dừng sau {ch.timeout}s" if timed_out else
                ("chạy xong" if code == 0 else f"LỖI (mã thoát {code})"))
        parts = [head]
        for label, items in (("file mới", created), ("file đã sửa", modified), ("file đã xoá", deleted)):
            if items:
                parts.append(f"{label}: " + ", ".join(items[:30]) + (" …" if len(items) > 30 else ""))
        out = output.strip()
        if len(out) > MAX_RUN_OUT:
            out = out[:MAX_RUN_OUT // 2] + "\n… (bớt phần giữa) …\n" + out[-MAX_RUN_OUT // 2:]
        parts.append("output:\n" + (out or "(không in gì)"))
        return "\n".join(parts)

    def _record(self, created=(), modified=(), deleted=()) -> None:
        for rel in created:
            if rel not in self.created:
                self.created.append(rel)
            if rel in self.deleted:
                self.deleted.remove(rel)
        for rel in modified:
            if rel not in self.modified and rel not in self.created:
                self.modified.append(rel)
        for rel in deleted:
            if rel in self.created:
                self.created.remove(rel)
            elif rel not in self.deleted:
                self.deleted.append(rel)
            if rel in self.modified:
                self.modified.remove(rel)
        self._save_manifest()

    def summary(self) -> str:
        parts = []
        for label, items in (("Tạo mới", self.created), ("Đã sửa", self.modified), ("Đã xoá", self.deleted)):
            if items:
                parts.append(f"{label}: " + ", ".join(items[:15]) + (" …" if len(items) > 15 else ""))
        return "\n".join(parts)

    # ---------------------------------------------------------------- sao lưu
    def ensure_backup(self) -> str:
        if self.backup_dir:
            return self.backup_dir
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(self.backup_root, f"{_slug(self.label or os.path.basename(self.root))}-{stamp}")
        n = 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(self.backup_root, f"{_slug(self.label or os.path.basename(self.root))}-{stamp}-{n}")
        files, total = [], 0
        for full in self._iter_files():
            files.append(full)
            try:
                total += os.path.getsize(full)
            except OSError:
                pass
        self.partial = total > BACKUP_MAX_BYTES or len(files) >= min(BACKUP_MAX_FILES, SCAN_LIMIT)
        os.makedirs(os.path.join(dest, "files"), exist_ok=True)
        self.backup_dir = dest
        failed = 0
        if not self.partial:
            for full in files:
                try:
                    self._copy_in(full)
                except OSError:
                    failed += 1
        self._save_manifest()
        if self.partial:
            self.log(f"   ⛁ thư mục lớn ({_size(total)}, {len(files)} file) — chỉ sao lưu từng file được sửa")
        else:
            self.log(f"   ⛁ đã sao lưu {len(self.backup_files)} file ({_size(total)}) vào {dest}"
                     + (f" — {failed} file không đọc được" if failed else ""))
        return dest

    def _copy_in(self, full: str) -> None:
        rel = self.rel(full)
        dst = os.path.join(self.backup_dir, "files", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(full, dst)
        if rel not in self.backup_files:
            self.backup_files.append(rel)

    def _backup_file(self, full: str) -> None:
        """Ở chế độ sao lưu từng phần: chép file trước khi sửa (lần đầu)."""
        if self.partial and os.path.isfile(full) and self.rel(full) not in self.backup_files:
            try:
                self._copy_in(full)
                self._save_manifest()
            except OSError:
                pass

    def _save_manifest(self) -> None:
        if not self.backup_dir:
            return
        data = {"version": 1, "source": self.root, "label": self.label, "partial": self.partial,
                "created_at": os.path.basename(self.backup_dir), "files": self.backup_files,
                "created_files": self.created, "modified_files": self.modified, "deleted_files": self.deleted}
        tmp = os.path.join(self.backup_dir, "backup.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(self.backup_dir, "backup.json"))


def backup_info(backup_dir: str) -> dict | None:
    try:
        with open(os.path.join(backup_dir, "backup.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) and data.get("source") else None
    except (OSError, ValueError):
        return None


def restore(backup_dir: str, log=None) -> str:
    """Đưa thư mục về như lúc sao lưu: chép lại file cũ, xoá file trợ lý đã tạo.
    Trạng thái hiện tại được sao lưu thêm một bản trước khi khôi phục (đổi ý vẫn lấy lại được)."""
    info = backup_info(backup_dir)
    if not info:
        raise ToolError("không đọc được bản sao lưu (thiếu backup.json)")
    src = info["source"]
    if not os.path.isdir(src):
        raise ToolError(f"không còn thư mục gốc: {src}")
    files = [r for r in info.get("files", []) if _within(os.path.join(src, r), src)]
    created = [r for r in info.get("created_files", []) if _within(os.path.join(src, r), src)]
    safety = Workspace(src, label="truoc-khi-khoi-phuc", log=log or (lambda *_a: None),
                       backup_root=os.path.dirname(os.path.abspath(backup_dir)))
    safety.ensure_backup()
    restored = removed = 0
    for rel in files:
        b = os.path.join(backup_dir, "files", rel)
        dst = os.path.join(src, rel)
        if not os.path.isfile(b):
            continue
        if os.path.isfile(dst) and filecmp.cmp(b, dst, shallow=False):
            continue
        safety._backup_file(dst)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(b, dst)
        restored += 1
    keep = set(files)
    for rel in created:
        dst = os.path.join(src, rel)
        if rel not in keep and os.path.isfile(dst):
            safety._backup_file(dst)
            os.remove(dst)
            removed += 1
    safety._save_manifest()
    return (f"Đã khôi phục {restored} file và bỏ {removed} file trợ lý đã tạo. Bản trước khi khôi phục: "
            f"{safety.backup_dir}")
