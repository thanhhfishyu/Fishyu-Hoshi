"""Trình duyệt riêng của trợ lý — làm việc trên web NGẦM, không đụng chuột / bàn phím của bạn (3.1).

- Dùng Edge (hoặc Chrome) có sẵn trên máy với một hồ sơ riêng trong thư mục dữ liệu của app (đăng nhập một lần là
  nhớ). Cửa sổ nằm ngoài màn hình; bấm "Xem trình duyệt" để kéo vào giữa màn hình, "Ẩn" để đưa ra lại.
- Trợ lý nhìn ảnh chụp thẳng từ trang (không bị cửa sổ khác che) và danh sách phần tử trên trang (nút, ô nhập,
  mục kéo thả…, có số id vẽ lên ảnh). Thao tác được gửi thẳng vào trang qua giao thức của trình duyệt — trang nhận như
  người thật bấm / gõ, còn chuột và bàn phím thật vẫn của bạn.
- Trình duyệt bị tắt tiếng với bạn; khi cần nghe, app thu tiếng ngay trong trang (hoặc tải thẳng file âm thanh).

Playwright chỉ dùng được trong luồng đã tạo ra nó, nên mọi thao tác chạy trên một luồng riêng của phiên; nơi khác
gọi qua BrowserSession.call().
"""
from __future__ import annotations

import base64
import os
import queue
import sys
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

from config import config_dir

IS_WIN = sys.platform == "win32"
WINDOW = (1280, 880)               # cỡ cửa sổ trình duyệt của AI
HIDDEN_AT = (-32000, -32000)       # "ngoài màn hình"
MAX_ELEMENTS = 130


class BrowserError(Exception):
    pass


def is_closed_error(e: BaseException) -> bool:
    """Lỗi vì trình duyệt / trang đã bị đóng (vd. bạn bấm ✕ trên cửa sổ trình duyệt của trợ lý)."""
    return e.__class__.__name__ == "TargetClosedError" or "has been closed" in str(e) or \
        "Browser closed" in str(e) or "Target closed" in str(e)


class Cancelled(Exception):
    pass


# --------------------------------------------------------------------------- JS chạy trong trang
# Đánh dấu và liệt kê phần tử thao tác được đang hiện trong khung nhìn. Trả về toạ độ theo CSS px của khung đó.
ELEMENTS_JS = r"""
([startId, maxN]) => {
  for (const el of document.querySelectorAll('[data-fy]')) el.removeAttribute('data-fy');
  const vw = innerWidth, vh = innerHeight;
  const SEL = 'a[href],button,input,select,textarea,summary,label,option,[role=button],[role=link],[role=checkbox],' +
    '[role=radio],[role=option],[role=tab],[role=menuitem],[role=switch],[role=combobox],[role=textbox],' +
    '[role=slider],[role=listitem],[role=treeitem],[draggable=true],[contenteditable=""],[contenteditable=true],' +
    '[onclick],[tabindex]:not([tabindex="-1"]),[class*=drop i],[class*=blank i],[class*=slot i],' +
    '[class*=dropzone i],[class*=answer i],[class*=choice i],[class*=option i]';
  const cand = new Set();
  for (const el of document.querySelectorAll(SEL)) cand.add(el);
  let scanned = 0;
  for (const el of document.querySelectorAll('div,span,li,img,svg,p,td,i')) {
    if (++scanned > 4000) break;
    // con trỏ "bàn tay" được kế thừa: chỉ lấy phần tử ngoài cùng có nó
    if (getComputedStyle(el).cursor === 'pointer' &&
        !(el.parentElement && getComputedStyle(el.parentElement).cursor === 'pointer')) cand.add(el);
  }
  const kindOf = (el) => {
    const t = el.tagName.toLowerCase(), r = (el.getAttribute('role') || '').toLowerCase();
    if (t === 'input') {
      const ty = (el.type || 'text').toLowerCase();
      if (['checkbox', 'radio'].includes(ty)) return ty;
      if (['button', 'submit', 'reset', 'image'].includes(ty)) return 'button';
      if (ty === 'file') return 'file';
      if (ty === 'range') return 'slider';
      return 'textbox';
    }
    if (t === 'textarea' || el.isContentEditable) return 'textbox';
    if (t === 'select') return 'select';
    if (t === 'a') return 'link';
    if (t === 'button' || t === 'summary') return 'button';
    if (r) return r;
    if (el.getAttribute('draggable') === 'true') return 'draggable';
    if (t === 'label') return 'label';
    if (t === 'img') return 'image';
    return 'clickable';
  };
  const nameOf = (el) => {
    const pick = (s) => (s || '').replace(/\s+/g, ' ').trim();
    let n = pick(el.getAttribute('aria-label')) || pick(el.getAttribute('alt')) || pick(el.getAttribute('title'));
    if (!n && el.labels && el.labels.length) n = pick(el.labels[0].innerText);
    if (!n) n = pick(el.getAttribute('placeholder'));
    if (!n && !['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) n = pick(el.innerText);
    if (!n && el.tagName === 'INPUT' && ['button', 'submit'].includes(el.type)) n = pick(el.value);
    return n.slice(0, 90);
  };
  const visible = (el, r) => {
    if (r.width < 4 || r.height < 4) return false;
    if (r.bottom < 0 || r.right < 0 || r.top > vh || r.left > vw) return false;
    const cs = getComputedStyle(el);
    if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return false;
    const cx = Math.min(Math.max(r.left + r.width / 2, 1), vw - 1), cy = Math.min(Math.max(r.top + r.height / 2, 1), vh - 1);
    const hit = document.elementFromPoint(cx, cy);
    if (!hit) return false;
    return hit === el || el.contains(hit) || hit.contains(el) || (el.tagName === 'INPUT' && hit.tagName === 'LABEL');
  };
  let items = [];
  for (const el of cand) {
    const r = el.getBoundingClientRect();
    if (!visible(el, r)) continue;
    items.push({el, r, kind: kindOf(el)});
  }
  // nhãn của ô chọn nhìn thấy được → chỉ giữ ô chọn (tên lấy từ nhãn); ô chọn bị ẩn thì giữ nhãn để bấm
  const shown = new Set(items.map(i => i.el));
  items = items.filter(i => !(i.el.tagName === 'LABEL' && i.el.control && shown.has(i.el.control)));
  // bỏ phần tử con trùng khung với phần tử cha đã có (vd. <span> trong <button>)
  const kept = [];
  const set = new Set(items.map(i => i.el));  // eslint-disable-line
  for (const it of items) {
    let p = it.el.parentElement, dup = false;
    while (p) {
      if (set.has(p)) {
        const q = p.getBoundingClientRect();
        if (Math.abs(q.left - it.r.left) < 3 && Math.abs(q.top - it.r.top) < 3 &&
            Math.abs(q.width - it.r.width) < 4 && Math.abs(q.height - it.r.height) < 4) { dup = true; break; }
      }
      p = p.parentElement;
    }
    if (!dup) kept.push(it);
  }
  const rank = (k) => ['textbox', 'select', 'checkbox', 'radio', 'button', 'draggable', 'link'].includes(k) ? 0 : 1;
  kept.sort((a, b) => rank(a.kind) - rank(b.kind) || a.r.top - b.r.top || a.r.left - b.r.left);
  const out = [];
  let id = startId;
  for (const it of kept.slice(0, maxN)) {
    const el = it.el;
    el.setAttribute('data-fy', String(id));
    const o = {id, kind: it.kind, name: nameOf(el), tag: el.tagName.toLowerCase(),
               x: it.r.left, y: it.r.top, w: it.r.width, h: it.r.height};
    if (el.disabled) o.disabled = true;
    if (it.kind === 'checkbox' || it.kind === 'radio') o.checked = !!el.checked;
    if (el.getAttribute('aria-checked')) o.checked = el.getAttribute('aria-checked') === 'true';
    if (el.tagName === 'INPUT' && el.type === 'password') o.password = true;
    else if ('value' in el && it.kind === 'textbox') o.value = String(el.value || '').slice(0, 80);
    else if (el.isContentEditable) o.value = (el.innerText || '').trim().slice(0, 80);
    if (el.tagName === 'SELECT') {
      o.value = el.selectedOptions.length ? el.selectedOptions[0].text : '';
      o.options = Array.from(el.options).slice(0, 15).map(x => x.text.trim());
    }
    if (el === document.activeElement) o.focused = true;
    out.push(o);
    id++;
  }
  out.sort((a, b) => (Math.round(a.y / 12) - Math.round(b.y / 12)) || a.x - b.x);
  return out;
}
"""

PAGE_TEXT_JS = r"""
(limit) => {
  const t = (document.body ? document.body.innerText : '').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim();
  return t.slice(0, limit);
}
"""

MEDIA_JS = r"""
() => Array.from(document.querySelectorAll('audio,video')).map((m, i) => {
  const r = m.getBoundingClientRect();
  return {i, tag: m.tagName.toLowerCase(), src: m.currentSrc || m.src || '', paused: m.paused,
          duration: isFinite(m.duration) ? m.duration : 0, time: m.currentTime,
          x: r.left, y: r.top, w: r.width, h: r.height};
})
"""

# Gắn vào MỌI trang ngay từ đầu: chuyển tiếng của Web Audio (AudioContext) sang một "nhánh" để app thu được khi cần.
AUDIO_HOOK_JS = r"""
(() => {
  if (window.__fyAudio) return;
  const A = window.__fyAudio = {taps: [], listeners: []};
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC || !window.AudioNode) return;
  const orig = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (dest, ...rest) {
    try {
      if (dest && dest instanceof AudioDestinationNode && !this.__fyTapped) {
        const ctx = this.context;
        if (!ctx.__fyTap) {
          ctx.__fyTap = ctx.createMediaStreamDestination();
          A.taps.push(ctx.__fyTap.stream);
          for (const f of A.listeners) { try { f(ctx.__fyTap.stream); } catch (e) {} }
        }
        orig.call(this, ctx.__fyTap);
        this.__fyTapped = true;
      }
    } catch (e) {}
    return orig.call(this, dest, ...rest);
  };
})();
"""

# Ghi âm trong trang: gộp tiếng của mọi <audio>/<video> đang / sắp phát và của Web Audio, đổi về 16 kHz mono.
RECORD_START_JS = r"""
([maxS, silenceAfter, waitStart, thr]) => {
  if (window.__fyRec && window.__fyRec.state === 'recording') window.__fyRec.stop();
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const mix = ctx.createGain();
  const proc = ctx.createScriptProcessor(4096, 1, 1);
  mix.connect(proc); proc.connect(ctx.destination);
  const R = window.__fyRec = {state: 'recording', heard: false, peak: 0, chunks: [], samples: 0,
                              errors: [], sources: 0, reason: '', t0: performance.now(), lastLoud: 0};
  R.lastLoud = R.t0;
  const ratio = ctx.sampleRate / 16000;
  let carry = 0;
  proc.onaudioprocess = (e) => {
    if (R.state !== 'recording') return;
    const d = e.inputBuffer.getChannelData(0);
    let s2 = 0; for (let i = 0; i < d.length; i++) s2 += d[i] * d[i];
    const rms = Math.sqrt(s2 / d.length);
    R.peak = Math.max(R.peak, rms);
    const now = performance.now();
    if (rms >= thr) { R.heard = true; R.lastLoud = now; }
    if (R.heard) {
      const n = Math.floor((d.length - carry) / ratio);
      const out = new Int16Array(Math.max(0, n));
      for (let k = 0; k < n; k++) {
        const a = Math.floor(carry + k * ratio), b = Math.min(d.length, Math.floor(carry + (k + 1) * ratio));
        let s = 0; for (let j = a; j < b; j++) s += d[j];
        const v = s / Math.max(1, b - a);
        out[k] = Math.max(-32768, Math.min(32767, Math.round(v * 32767)));
      }
      carry = (carry + n * ratio) - d.length; if (carry < 0) carry = 0;
      R.chunks.push(out); R.samples += out.length;
    }
  };
  const seen = new Set();
  const add = (stream) => {
    if (!stream || seen.has(stream) || !stream.getAudioTracks().length) return;
    seen.add(stream);
    try { ctx.createMediaStreamSource(stream).connect(mix); R.sources++; } catch (e) { R.errors.push(String(e)); }
  };
  const tapMedia = (m) => {
    if (m.__fyStream) { add(m.__fyStream); return; }
    try { m.__fyStream = m.captureStream ? m.captureStream() : m.mozCaptureStream(); add(m.__fyStream); }
    catch (e) { R.errors.push((e && e.name || 'Error') + '|' + (m.currentSrc || m.src || '')); }
  };
  const tapAll = () => { for (const m of document.querySelectorAll('audio,video')) if (!m.paused) tapMedia(m); };
  R.onplay = (ev) => { if (ev.target && /^(AUDIO|VIDEO)$/.test(ev.target.tagName)) setTimeout(() => tapMedia(ev.target), 50); };
  document.addEventListener('play', R.onplay, true);
  document.addEventListener('playing', R.onplay, true);
  if (window.__fyAudio) { for (const s of window.__fyAudio.taps) add(s); window.__fyAudio.listeners.push(add); }
  tapAll();
  R.timer = setInterval(() => {
    if (R.state !== 'recording') return;
    tapAll();
    const now = performance.now();
    if (now - R.t0 >= maxS * 1000) R.reason = 'max';
    else if (R.heard && now - R.lastLoud >= silenceAfter * 1000) R.reason = 'silence';
    else if (!R.heard && now - R.t0 >= waitStart * 1000) R.reason = 'nothing';
    if (R.reason) R.stop();
  }, 200);
  R.stop = () => {
    if (R.state !== 'recording') return;
    R.state = 'done';
    clearInterval(R.timer);
    document.removeEventListener('play', R.onplay, true);
    document.removeEventListener('playing', R.onplay, true);
    if (window.__fyAudio) window.__fyAudio.listeners = window.__fyAudio.listeners.filter(f => f !== add);
    try { proc.disconnect(); mix.disconnect(); ctx.close(); } catch (e) {}
  };
  if (ctx.state === 'suspended') ctx.resume();
  return true;
}
"""

RECORD_POLL_JS = r"""
() => { const R = window.__fyRec; if (!R) return null;
        return {state: R.state, heard: R.heard, peak: R.peak, samples: R.samples, reason: R.reason,
                errors: R.errors.slice(0, 5), sources: R.sources}; }
"""

RECORD_DATA_JS = r"""
() => {
  const R = window.__fyRec; if (!R) return '';
  const all = new Int16Array(R.samples); let o = 0;
  for (const c of R.chunks) { all.set(c, o); o += c.length; }
  const u8 = new Uint8Array(all.buffer); let s = '';
  for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
  R.chunks = []; return btoa(s);
}
"""


# --------------------------------------------------------------------------- dữ liệu trả về
@dataclass
class Element:
    id: int
    kind: str
    name: str
    rect: tuple[float, float, float, float]      # x, y, w, h — CSS px trong khung nhìn của trang chính
    frame: int = 0                               # chỉ số khung (iframe) trong danh sách khung của trang
    value: str = ""
    checked: bool | None = None
    disabled: bool = False
    password: bool = False
    focused: bool = False
    options: list = field(default_factory=list)

    @property
    def center(self) -> tuple[float, float]:
        x, y, w, h = self.rect
        return x + w / 2, y + h / 2


@dataclass
class Snapshot:
    jpeg: bytes
    size: tuple[int, int]                        # ảnh = khung nhìn, CSS px
    url: str
    title: str
    tabs: list[str]
    active_tab: int
    elements: list[Element]
    scroll: str = ""                             # "đầu trang" / "giữa" / "cuối trang"


@dataclass
class AudioResult:
    pcm: bytes = b""                             # 16 kHz mono 16-bit
    seconds: float = 0.0
    heard: bool = False
    reason: str = ""
    peak: float = 0.0
    file: bytes = b""                            # hoặc: file âm thanh tải thẳng về (khi không thu được trong trang)
    filename: str = ""
    note: str = ""


def describe(elements: list[Element], size: tuple[int, int], limit_chars: int = 6000) -> str:
    """Danh sách phần tử cho AI: [id] loại "tên" = giá trị (trạng thái) @(x,y) — toạ độ 0–1000 trên ảnh."""
    w, h = size
    lines = []
    for e in elements:
        cx, cy = e.center
        s = f"[{e.id}] {e.kind}"
        if e.name:
            s += f' "{e.name[:70]}"'
        if e.password:
            s += " (password field — never type secrets)"
        elif e.value and e.value != e.name:
            s += f' = "{e.value[:60]}"'
        if e.options:
            s += " options: " + " | ".join(o[:30] for o in e.options[:10])
        flags = []
        if e.checked is not None:
            flags.append("checked" if e.checked else "unchecked")
        if e.disabled:
            flags.append("disabled")
        if e.focused:
            flags.append("focused")
        if flags:
            s += " (" + ", ".join(flags) + ")"
        s += f" @({round(cx * 1000 / max(1, w))},{round(cy * 1000 / max(1, h))})"
        lines.append(s)
    return "\n".join(lines)[:limit_chars]


def site_of(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


KEY_MAP = {"enter": "Enter", "tab": "Tab", "esc": "Escape", "escape": "Escape", "backspace": "Backspace",
           "delete": "Delete", "space": " ", "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft",
           "right": "ArrowRight", "page_up": "PageUp", "pageup": "PageUp", "page_down": "PageDown",
           "pagedown": "PageDown", "home": "Home", "end": "End", "f5": "F5", "f2": "F2",
           "ctrl": "Control", "shift": "Shift", "alt": "Alt"}
BLOCKED_KEYS = {"ctrl+w", "ctrl+shift+w", "ctrl+q", "alt+f4", "ctrl+shift+q", "ctrl+n", "ctrl+shift+n", "ctrl+t",
                "ctrl+shift+delete", "ctrl+p", "ctrl+s", "ctrl+o", "ctrl+h", "ctrl+j", "ctrl+u", "ctrl+shift+i",
                "f12", "ctrl+shift+j"}


def to_pw_key(name: str) -> str:
    """"ctrl+a" → "Control+a"; chặn phím đóng / mở cửa sổ, công cụ nhà phát triển…"""
    k = name.strip().lower().replace(" ", "")
    if not k or k in BLOCKED_KEYS:
        raise ValueError(f"phím '{name}' không được phép trong trình duyệt của AI")
    parts = []
    for p in k.split("+"):
        p = {"control": "ctrl", "return": "enter", "del": "delete", "arrowup": "up", "arrowdown": "down",
             "arrowleft": "left", "arrowright": "right"}.get(p, p)
        parts.append(KEY_MAP.get(p, p.upper() if len(p) > 1 and p.startswith("f") else p))
    return "+".join(parts)


# --------------------------------------------------------------------------- phiên trình duyệt
class _Job:
    def __init__(self, fn, args, kwargs):
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.done = threading.Event()
        self.result = None
        self.error: BaseException | None = None


class BrowserSession:
    """Một trình duyệt dùng chung cho các việc ngầm (giữ đăng nhập, giữ tab giữa các việc)."""

    def __init__(self, get_cfg, log=None, headless: bool | None = None, profile_dir: str | None = None,
                 channel: str | None = None):
        self.get_cfg = get_cfg
        self._log_fn = log or (lambda m: None)
        self.headless = headless
        self.profile_root = profile_dir or os.path.join(config_dir(), "browser")
        self.channel_pref = channel
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._error = ""
        self.ctx = None
        self.page = None
        self.channel = ""
        self.visible = False
        self.hidden_how = ""                      # "offscreen" | "minimized" | "headless"
        self.last_used = time.time()
        self.on_change = None                     # gọi khi hiện / ẩn (để giao diện cập nhật nút)
        self._start_lock = threading.Lock()
        self._closed = threading.Event()          # trình duyệt đã bị đóng (bấm ✕, bị tắt, bị lỗi) → mở lại khi cần
        self._to_hide: list = []                  # cửa sổ mới bật lên, chờ đưa ra ngoài màn hình

    def log(self, msg: str) -> None:
        """Ghi nhật ký; lỗi khi ghi (vd. console không in được ký tự lạ) không được làm hỏng trình duyệt."""
        try:
            self._log_fn(msg)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ luồng riêng
    @property
    def alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and self._ready.is_set() and not self._error
                    and not self._closed.is_set())

    def start(self, timeout: float = 90) -> None:
        if self.alive:
            return
        with self._start_lock:                            # app và trợ lý có thể cùng gọi: chỉ mở một trình duyệt
            if self._closed.is_set() and self._thread and self._thread.is_alive():
                self._q.put(None)                         # trình duyệt cũ đã chết: dọn luồng cũ trước
                self._thread.join(15)
            if not (self._thread and self._thread.is_alive()):
                self._closed.clear()
                self._ready.clear()
                self._error = ""
                self._thread = threading.Thread(target=self._run, name="fishyu-browser", daemon=True)
                self._thread.start()
        self._ready.wait(timeout)
        if self._error:
            raise BrowserError(self._error)
        if not self._ready.is_set():
            raise BrowserError("trình duyệt mở quá lâu không xong")

    def call(self, fn, *args, timeout: float = 120, reopen: bool = False, **kwargs):
        """Chạy fn(*args) trên luồng của trình duyệt, chờ kết quả.
        reopen=True: trình duyệt đã bị đóng thì mở lại rồi làm lại một lần (cho thao tác làm lại được an toàn)."""
        for attempt in (0, 1):
            self.start()
            self.last_used = time.time()
            job = _Job(fn, args, kwargs)
            self._q.put(job)
            if not job.done.wait(timeout):
                raise BrowserError("trình duyệt không phản hồi")
            if job.error is None:
                return job.result
            if is_closed_error(job.error):
                self._mark_closed()
                if reopen and attempt == 0:
                    self.log("   🌐 trình duyệt của trợ lý đã bị đóng — mở lại…")
                    continue
                raise BrowserError("trình duyệt của trợ lý đã bị đóng (lần sau sẽ tự mở lại)") from job.error
            raise job.error
        raise BrowserError("trình duyệt của trợ lý đã bị đóng")

    def _mark_closed(self) -> None:
        if not self._closed.is_set():
            self._closed.set()
            was_visible, self.visible = self.visible, False
            if was_visible and self.on_change:
                try:
                    self.on_change(False)
                except Exception:  # noqa: BLE001
                    pass

    def close(self) -> None:
        if self._thread and self._thread.is_alive():
            self._q.put(None)
            self._thread.join(15)
        self._thread = None
        self._ready.clear()

    def _run(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self._error = "thiếu thư viện Playwright"
            self._ready.set()
            return
        try:
            with sync_playwright() as p:
                try:
                    self._launch(p)
                except Exception as e:  # noqa: BLE001
                    self._error = str(e).splitlines()[0][:300] if str(e) else e.__class__.__name__
                    self._ready.set()
                    return
                self._ready.set()
                while True:
                    job = self._q.get()
                    if job is None:
                        break
                    try:
                        job.result = job.fn(*job.args, **job.kwargs)
                    except BaseException as e:  # noqa: BLE001 — trả lỗi về cho nơi gọi
                        job.error = e
                    finally:
                        job.done.set()
                    if self.ctx is None or self._closed.is_set():
                        break
                try:
                    if self.ctx is not None:
                        self.ctx.close()
                except Exception:  # noqa: BLE001
                    pass
        except Exception as e:  # noqa: BLE001
            self._error = self._error or str(e)[:300]
        finally:
            self.ctx = self.page = None
            self._ready.set()
            while not self._q.empty():               # việc còn chờ: báo lỗi thay vì treo
                job = self._q.get_nowait()
                if job is not None:
                    job.error = BrowserError("trình duyệt đã đóng (Browser closed)")
                    job.done.set()

    # ------------------------------------------------------------ mở trình duyệt (trên luồng riêng)
    def _channels(self) -> list[str | None]:
        pref = self.channel_pref
        if pref is None:
            pref = getattr(self.get_cfg(), "browser_channel", "auto") or "auto"
        if pref not in ("auto", ""):
            return [None if pref == "chromium" else pref]
        return ["msedge", "chrome", None] if IS_WIN else [None, "msedge", "chrome"]

    def _launch(self, p) -> None:
        cfg = self.get_cfg()
        headless = self.headless if self.headless is not None else False
        args = ["--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows",
                "--disable-renderer-backgrounding", "--autoplay-policy=no-user-gesture-required",
                "--disable-blink-features=AutomationControlled", "--no-first-run", "--no-default-browser-check",
                "--disable-features=Translate,TranslateUI,msEdgeTranslate"]
        if getattr(cfg, "browser_mute", True):
            args.append("--mute-audio")
        if not headless:
            args += [f"--window-position={HIDDEN_AT[0]},{HIDDEN_AT[1]}", f"--window-size={WINDOW[0]},{WINDOW[1]}"]
        errors = []
        for ch in self._channels():
            prof = os.path.join(self.profile_root, ch or "chromium")
            os.makedirs(prof, exist_ok=True)
            try:
                opts = dict(headless=headless, args=args, ignore_default_args=["--enable-automation"],
                            accept_downloads=True)
                if headless:
                    opts["viewport"] = {"width": WINDOW[0], "height": WINDOW[1] - 110}
                else:
                    opts["no_viewport"] = True
                if ch:
                    opts["channel"] = ch
                self.ctx = p.chromium.launch_persistent_context(prof, **opts)
                self.channel = ch or "chromium"
                break
            except Exception as e:  # noqa: BLE001
                errors.append(f"{ch or 'chromium'}: {str(e).splitlines()[0][:120]}")
                self.log(f"   ✗ không mở được {ch or 'chromium'}: {str(e)[:1500]}")   # đủ chi tiết để tìm lỗi
        if self.ctx is None:
            raise BrowserError("không mở được trình duyệt (" + "; ".join(errors) + ")")
        self.ctx.on("close", lambda _ctx: self._mark_closed())   # bạn bấm ✕ trên cửa sổ, trình duyệt bị tắt…
        self.ctx.add_init_script(AUDIO_HOOK_JS)
        self.ctx.set_default_timeout(15000)
        self.ctx.on("page", self._on_new_page)
        pages = [pg for pg in self.ctx.pages if not pg.is_closed()]
        self.page = pages[0] if pages else self.ctx.new_page()
        self.visible = False
        self.hidden_how = "headless" if headless else ""
        if not headless:
            self._hide_window(self.page)
        self.log(f"   🌐 trình duyệt của AI: {self.channel} ({'ẩn' if headless else self.hidden_how})")

    def _on_new_page(self, pg) -> None:
        """Trang mới (bấm link mở tab / cửa sổ bật lên) → chuyển sang làm ở đó, cửa sổ mới cũng ra ngoài màn hình."""
        self.page = pg
        if not self.visible and self.hidden_how in ("offscreen", "minimized"):
            self._to_hide.append(pg)          # làm ở pump(): không gọi Playwright ngay trong lúc đang phát sự kiện

    # ------------------------------------------------------------ hiện / ẩn cửa sổ (trên luồng riêng)
    def _window_bounds(self, page, bounds: dict | None = None) -> dict:
        s = self.ctx.new_cdp_session(page)
        try:
            wid = s.send("Browser.getWindowForTarget")["windowId"]
            if bounds is not None:
                if "windowState" not in bounds:
                    s.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
                s.send("Browser.setWindowBounds", {"windowId": wid, "bounds": bounds})
            return s.send("Browser.getWindowBounds", {"windowId": wid})["bounds"]
        finally:
            try:
                s.detach()
            except Exception:  # noqa: BLE001
                pass

    def _hide_window(self, page) -> None:
        b = self._window_bounds(page, {"left": HIDDEN_AT[0], "top": HIDDEN_AT[1],
                                       "width": WINDOW[0], "height": WINDOW[1]})
        if b.get("left", 0) <= -10000 or b.get("top", 0) <= -10000:
            self.hidden_how = "offscreen"
        else:   # Windows / trình duyệt không cho ra ngoài màn hình → thu nhỏ (vẫn chạy, đã tắt chế độ tiết kiệm)
            self._window_bounds(page, {"windowState": "minimized"})
            self.hidden_how = "minimized"

    def _show(self, on: bool) -> bool:
        if self.hidden_how == "headless":
            return False
        page = self._active()
        if on:
            sl, st, sw, sh = _screen_area()
            w, h = min(WINDOW[0], sw - 40), min(WINDOW[1], sh - 40)
            self._window_bounds(page, {"left": sl + max(0, (sw - w) // 2), "top": st + max(0, (sh - h) // 3),
                                       "width": w, "height": h})
            try:
                page.bring_to_front()
            except Exception:  # noqa: BLE001
                pass
        else:
            self._hide_window(page)
        self.visible = on
        if self.on_change:
            try:
                self.on_change(on)
            except Exception:  # noqa: BLE001
                pass
        return True

    def show(self, on: bool = True) -> bool:
        """Kéo cửa sổ trình duyệt của AI vào giữa màn hình (để bạn đăng nhập, gõ captcha…) hoặc đưa ra lại."""
        return self.call(self._show, on, timeout=60, reopen=True)

    # ------------------------------------------------------------ trang & ảnh chụp (trên luồng riêng)
    def _active(self):
        pages = [pg for pg in self.ctx.pages if not pg.is_closed()]
        if self.page is None or self.page.is_closed():
            self.page = pages[-1] if pages else self.ctx.new_page()
        return self.page

    def _settle(self, page, ms: int = 2500) -> None:
        try:
            page.wait_for_load_state("domcontentloaded", timeout=ms)
        except Exception:  # noqa: BLE001
            pass

    def _frames(self, page):
        """(khung, độ lệch x, y) của trang và các iframe nhìn thấy được. bounding_box của iframe đã tính theo khung
        nhìn của trang chính (kể cả iframe lồng nhau)."""
        out = [(page.main_frame, 0.0, 0.0)]
        for fr in page.frames[1:]:
            try:
                box = fr.frame_element().bounding_box()
            except Exception:  # noqa: BLE001
                continue
            if not box or box["width"] < 20 or box["height"] < 20:
                continue
            out.append((fr, box["x"], box["y"]))
        return out

    def pump(self, ms: int = 120) -> None:
        """Cho Playwright xử lý sự kiện đang chờ (tab mới mở, trang vừa chuyển) — time.sleep thì không."""
        try:
            self._active().wait_for_timeout(ms)
        except Exception:  # noqa: BLE001
            time.sleep(ms / 1000)
        while self._to_hide:
            pg = self._to_hide.pop(0)
            try:
                if not pg.is_closed() and not self.visible:
                    self._hide_window(pg)
            except Exception:  # noqa: BLE001
                pass

    def _snapshot(self, with_elements: bool = True, quality: int = 80) -> Snapshot:
        self.pump(80)
        page = self._active()
        self._settle(page, 1500)
        try:
            vw, vh = page.evaluate("[innerWidth, innerHeight]")
        except Exception:  # noqa: BLE001 — đang chuyển trang
            time.sleep(0.6)
            vw, vh = page.evaluate("[innerWidth, innerHeight]")
        jpeg = page.screenshot(type="jpeg", quality=quality, scale="css", animations="allow", timeout=15000)
        elements: list[Element] = []
        if with_elements:
            next_id = 1
            for fi, (fr, ox, oy) in enumerate(self._frames(page)):
                try:
                    items = fr.evaluate(ELEMENTS_JS, [next_id, MAX_ELEMENTS - len(elements)])
                except Exception:  # noqa: BLE001 — khung đang tải / bị chặn
                    continue
                for it in items:
                    x, y = it["x"] + ox, it["y"] + oy
                    if x > vw or y > vh or x + it["w"] < 0 or y + it["h"] < 0:
                        continue
                    elements.append(Element(it["id"], it["kind"], it.get("name", ""), (x, y, it["w"], it["h"]),
                                            fi, it.get("value", ""), it.get("checked"), bool(it.get("disabled")),
                                            bool(it.get("password")), bool(it.get("focused")),
                                            it.get("options") or []))
                if items:
                    next_id = max(i["id"] for i in items) + 1
                if len(elements) >= MAX_ELEMENTS:
                    break
        pages = [pg for pg in self.ctx.pages if not pg.is_closed()]
        tabs = []
        for pg in pages:
            try:
                tabs.append((pg.title() or pg.url)[:60])
            except Exception:  # noqa: BLE001
                tabs.append(pg.url[:60])
        try:
            sy, sh = page.evaluate("[scrollY, document.documentElement.scrollHeight]")
            scroll = ("top of page" if sy < 5 else "bottom of page" if sy + vh >= sh - 5 else
                      f"scrolled {round(100 * sy / max(1, sh - vh))}%")
        except Exception:  # noqa: BLE001
            scroll = ""
        try:
            title = page.title()
        except Exception:  # noqa: BLE001
            title = ""
        return Snapshot(jpeg, (int(vw), int(vh)), page.url, title, tabs,
                        pages.index(page) if page in pages else 0, elements, scroll)

    def snapshot(self, with_elements: bool = True) -> Snapshot:
        return self.call(self._snapshot, with_elements, timeout=60, reopen=True)

    def _locator(self, page, el: Element):
        frames = self._frames(page)
        fr = frames[el.frame][0] if el.frame < len(frames) else page.main_frame
        return fr.locator(f'[data-fy="{el.id}"]').first

    def _page_text(self, limit: int = 6000) -> str:
        page = self._active()
        parts = []
        for fr, _x, _y in self._frames(page):
            try:
                t = fr.evaluate(PAGE_TEXT_JS, limit)
            except Exception:  # noqa: BLE001
                continue
            if t:
                parts.append(t)
            if sum(map(len, parts)) >= limit:
                break
        return "\n---\n".join(parts)[:limit]

    def page_text(self, limit: int = 6000) -> str:
        return self.call(self._page_text, limit)

    def _goto(self, url: str) -> str:
        u = url.strip()
        if not u:
            raise ValueError("thiếu địa chỉ trang")
        if "://" not in u:
            u = "https://" + u
        if urlparse(u).scheme not in ("http", "https"):
            raise ValueError("chỉ mở được trang http / https")
        page = self._active()
        page.goto(u, wait_until="domcontentloaded", timeout=45000)
        return page.url

    def goto(self, url: str) -> str:
        return self.call(self._goto, url, timeout=60, reopen=True)

    # ------------------------------------------------------------ âm thanh (trên luồng riêng)
    def _record(self, max_seconds: float, silence_after: float, wait_start: float, threshold: float,
                play=None, stop_event: threading.Event | None = None) -> AudioResult:
        """Thu tiếng trong trang. play(): bấm nút phát (gọi khi chưa có tiếng)."""
        page = self._active()
        res = AudioResult()
        page.evaluate(RECORD_START_JS, [max_seconds, silence_after, wait_start, threshold])
        time.sleep(0.7)
        st = page.evaluate(RECORD_POLL_JS) or {}
        if play is not None and not st.get("heard"):
            play()
        else:
            res.note = "already playing"
        while True:
            if stop_event is not None and stop_event.is_set():
                page.evaluate("() => window.__fyRec && window.__fyRec.stop()")
                raise Cancelled()
            st = page.evaluate(RECORD_POLL_JS) or {}
            errs = [e for e in st.get("errors", []) if e.startswith("SecurityError|")]
            if not st.get("heard") and errs:       # file ở tên miền khác: trình duyệt không cho thu → tải thẳng
                page.evaluate("() => window.__fyRec && window.__fyRec.stop()")
                src = errs[0].split("|", 1)[1]
                res.reason = "download"
                data = self._download(src)
                if data:
                    res.file, res.filename, res.heard = data, os.path.basename(urlparse(src).path) or "audio", True
                    res.note = "downloaded the media file directly (cross-origin)"
                    return res
                res.note = "could not capture or download the media (cross-origin)"
            if st.get("state") != "recording":
                break
            time.sleep(0.3)
        res.reason = st.get("reason") or res.reason or "stop"
        res.peak = float(st.get("peak") or 0)
        res.heard = bool(st.get("heard"))
        b64 = page.evaluate(RECORD_DATA_JS) or ""
        res.pcm = base64.b64decode(b64) if b64 else b""
        res.seconds = len(res.pcm) / 32000
        return res

    def _download(self, url: str, limit: int = 15 * 1024 * 1024) -> bytes:
        if urlparse(url).scheme not in ("http", "https"):
            return b""
        try:
            r = self.ctx.request.get(url, timeout=60000, headers={"Referer": self._active().url})
            if not r.ok:
                return b""
            body = r.body()
            return body if 2000 < len(body) <= limit else b""
        except Exception:  # noqa: BLE001
            return b""

    def media(self) -> list[dict]:
        return self.call(lambda: self._active().evaluate(MEDIA_JS))


def _screen_area() -> tuple[int, int, int, int]:
    if IS_WIN:
        try:
            import winutil
            left, top, w, h = winutil.work_areas((0, 0, 1920, 1080))[0]
            return int(left), int(top), int(w), int(h)
        except Exception:  # noqa: BLE001
            pass
    return 0, 0, 1920, 1080
