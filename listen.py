"""Nghe âm thanh máy tính đang phát (loa / tai nghe) cho những việc cần nghe: bài nghe, video, tin nhắn thoại…

- Chỉ ghi khi trợ lý yêu cầu (thao tác "listen"), chỉ ghi tiếng MÁY phát ra (WASAPI loopback) — không bật micro.
- Tự dừng khi đoạn âm thanh đã phát xong (im lặng vài giây) hoặc hết thời gian tối đa; bấm Dừng (F8) là dừng ngay.
- Âm thanh được chuyển thành chữ (Gemini, hoặc Whisper với API kiểu OpenAI) rồi đưa cho trợ lý; file ghi tạm bị
  xoá ngay, không lưu lại.
Không cần cài gì thêm: thư viện PyAudioWPatch (đã gói trong FishyuHoshi.exe) đọc thẳng âm thanh đầu ra của Windows.
"""
from __future__ import annotations

import array
import io
import sys
import threading
import time
import warnings
import wave
from dataclasses import dataclass

IS_WIN = sys.platform == "win32"
SILENCE_RMS = 40           # loopback là tín hiệu số: im lặng thật = 0; trên mức này (thang 0–32767) là có tiếng
SILENCE_AFTER = 5.0        # đã có tiếng, rồi im ngần này giây → coi như phát xong (bài nghe hay ngừng 3–4 s giữa câu)
WAIT_START = 10.0          # sau ngần này giây vẫn chưa có tiếng gì → báo "không có âm thanh"
PRECHECK = 0.7             # nghe thử trước khi bấm phát: đang có tiếng sẵn thì KHÔNG bấm (bấm sẽ thành tạm dừng)
TARGET_RATE = 16000        # đủ cho nhận dạng giọng nói, file nhỏ
MAX_DEVICES = 4


class ListenError(Exception):
    pass


@dataclass
class Recording:
    wav: bytes
    seconds: float          # thời lượng có âm thanh thật sự ghi được
    heard: bool             # có nghe thấy tiếng nào không
    stopped_by: str         # "silence" | "max" | "nothing" | "stop"
    device: str = ""        # loa / tai nghe đã thu được tiếng
    peak: float = 0.0       # độ to lớn nhất đo được (để chẩn đoán)
    already_playing: bool = False   # lúc bắt đầu đã có tiếng sẵn → không bấm nút phát
    devices: int = 0        # số thiết bị đã nghe cùng lúc


class SilenceGate:
    """Theo dõi các đoạn âm thanh tới để biết lúc nào nên dừng ghi (không phụ thuộc thiết bị, kiểm tra được)."""

    def __init__(self, max_seconds: float, silence_after: float = SILENCE_AFTER, wait_start: float = WAIT_START,
                 threshold: int = SILENCE_RMS, start: float | None = None):
        self.max_seconds, self.silence_after, self.wait_start = max_seconds, silence_after, wait_start
        self.threshold = threshold
        self.start = time.time() if start is None else start
        self.heard = False
        self.last_loud = self.start
        self.peak = 0.0
        self.loud_chunks = 0

    @staticmethod
    def rms(chunk: bytes) -> float:
        a = array.array("h")
        a.frombytes(chunk[: len(chunk) - len(chunk) % 2])
        if not a:
            return 0.0
        step = max(1, len(a) // 4000)          # lấy mẫu thưa cho nhanh, đủ để đo độ to
        s = a[::step]
        return (sum(x * x for x in s) / len(s)) ** 0.5

    def feed(self, chunk: bytes, now: float) -> None:
        level = self.rms(chunk)
        self.peak = max(self.peak, level)
        if level >= self.threshold:
            self.heard = True
            self.last_loud = now
            self.loud_chunks += 1

    def done(self, now: float) -> str:
        """"" = ghi tiếp; còn lại là lý do dừng."""
        if now - self.start >= self.max_seconds:
            return "max"
        if self.heard and now - self.last_loud >= self.silence_after:
            return "silence"
        if not self.heard and now - self.start >= self.wait_start:
            return "nothing"
        return ""


def to_wav(pcm: bytes, rate: int, channels: int) -> tuple[bytes, int]:
    """PCM 16-bit nhiều kênh → WAV mono ~16 kHz (nhỏ gọn để gửi đi nhận dạng). Trả về (wav, sample rate)."""
    pcm = pcm[: len(pcm) - len(pcm) % (2 * max(1, channels))]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            import audioop  # noqa: PLC0415 — có trong Python ≤ 3.12 (bản exe dùng 3.12)
        mono = audioop.tomono(pcm, 2, 0.5, 0.5) if channels == 2 else pcm
        if channels > 2:   # nhiều kênh: chỉ lấy kênh đầu
            a = array.array("h")
            a.frombytes(pcm)
            mono = a[0::channels].tobytes()
        out, _ = audioop.ratecv(mono, 2, 1, rate, TARGET_RATE, None)
        out_rate = TARGET_RATE
    except ImportError:
        a = array.array("h")
        a.frombytes(pcm)
        mono = a[0::channels] if channels > 1 else a
        k = max(1, rate // TARGET_RATE)
        out, out_rate = mono[0::k].tobytes(), rate // k
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(out_rate)
        w.writeframes(out)
    return buf.getvalue(), out_rate


def _loopback_devices(p) -> list[dict]:
    """Mọi thiết bị phát (loa, tai nghe, HDMI…) có thể nghe lén đầu ra; thiết bị mặc định đứng đầu.
    Nghe tất cả cùng lúc: trình duyệt / app có thể đang phát ra thiết bị khác thiết bị mặc định."""
    out: list[dict] = []
    try:
        out.append(p.get_default_wasapi_loopback())
    except (OSError, LookupError):
        pass
    gen = getattr(p, "get_loopback_device_info_generator", None)
    if gen is not None:
        try:
            for d in gen():
                if all(d.get("index") != o.get("index") for o in out):
                    out.append(d)
        except (OSError, LookupError):
            pass
    return out[:MAX_DEVICES]


def available() -> bool:
    if not IS_WIN:
        return False
    try:
        import pyaudiowpatch as pyaudio  # noqa: PLC0415
        p = pyaudio.PyAudio()
        try:
            return bool(_loopback_devices(p))
        finally:
            p.terminate()
    except Exception:  # noqa: BLE001
        return False


class _Tap:
    """Một luồng nghe trên một thiết bị."""

    def __init__(self, dev: dict, gate: SilenceGate, paContinue):
        self.dev = dev
        self.name = str(dev.get("name", "?")).replace(" [Loopback]", "")
        self.rate = int(dev.get("defaultSampleRate") or 48000)
        self.channels = max(1, int(dev.get("maxInputChannels") or 2))
        self.gate = gate
        self.chunks: list[bytes] = []
        self.lock = threading.Lock()
        self.stream = None
        self._cont = paContinue

    def callback(self, in_data, _frames, _time_info, _status):
        # loopback chỉ gửi dữ liệu khi có tiếng phát ra; lúc im lặng hoàn toàn thì không gọi tới đây
        with self.lock:
            self.chunks.append(in_data)
            self.gate.feed(in_data, time.time())
        return (None, self._cont)


def record(max_seconds: float, stop_event: threading.Event | None = None, on_start=None,
           silence_after: float = SILENCE_AFTER, wait_start: float = WAIT_START, _pyaudio=None,
           log=None) -> Recording:
    """Ghi tiếng máy đang phát. on_start() (vd. bấm nút phát) được gọi sau khi đã bắt đầu ghi — trừ khi lúc đó
    đã có tiếng sẵn (đang phát rồi; bấm nữa sẽ thành tạm dừng)."""
    if _pyaudio is None:
        if not IS_WIN:
            raise ListenError("chỉ nghe được âm thanh máy trên Windows")
        try:
            import pyaudiowpatch as _pyaudio  # noqa: PLC0415
        except ImportError as e:
            raise ListenError("thiếu thư viện PyAudioWPatch") from e
    pyaudio = _pyaudio
    try:
        p = pyaudio.PyAudio()
    except Exception as e:  # noqa: BLE001
        raise ListenError(f"không mở được âm thanh của Windows ({e})") from e
    taps: list[_Tap] = []
    try:
        devs = _loopback_devices(p)
        if not devs:
            raise ListenError("không tìm thấy loa / tai nghe nào để nghe")
        t0 = time.time()
        errors = []
        for dev in devs:
            tap = _Tap(dev, SilenceGate(max_seconds, silence_after, wait_start, start=t0), pyaudio.paContinue)
            try:
                tap.stream = p.open(format=pyaudio.paInt16, channels=tap.channels, rate=tap.rate, input=True,
                                    input_device_index=dev["index"], frames_per_buffer=1024,
                                    stream_callback=tap.callback)
                taps.append(tap)
            except OSError as e:
                errors.append(f"{tap.name}: {e}")
        if not taps:
            raise ListenError("không bắt đầu nghe được (" + "; ".join(errors)[:300] + ") — thử đổi loa / tai nghe "
                              "mặc định rồi làm lại")
        for tap in taps:
            tap.stream.start_stream()
        start = time.time()
        for tap in taps:
            tap.gate.start = tap.gate.last_loud = start
        if log:
            log("   ♪ nghe: " + ", ".join(t.name for t in taps))
        reason, already = "", False
        # nghe thử một chút: đã có tiếng sẵn thì không bấm nút phát
        while time.time() - start < PRECHECK:
            if stop_event is not None and stop_event.is_set():
                reason = "stop"
                break
            time.sleep(0.05)
        if not reason:
            already = any(t.gate.heard for t in taps)
            if on_start and not already:
                on_start()
        while not reason:
            if stop_event is not None and stop_event.is_set():
                reason = "stop"
                break
            now = time.time()
            active = _best(taps)
            with active.lock:
                reason = active.gate.done(now)
            if reason == "nothing" and any(t.gate.heard for t in taps):
                reason = ""                      # thiết bị khác vừa có tiếng
            if not reason:
                time.sleep(0.1)
        for tap in taps:
            try:
                tap.stream.stop_stream()
                tap.stream.close()
            except Exception:  # noqa: BLE001
                pass
        best = _best(taps)
        with best.lock:
            pcm = b"".join(best.chunks)
        wav, _rate = to_wav(pcm, best.rate, best.channels)
        seconds = len(pcm) / (2 * best.channels * best.rate) if best.rate else 0.0
        return Recording(wav, seconds, best.gate.heard, reason, device=best.name,
                         peak=max(t.gate.peak for t in taps), already_playing=already, devices=len(taps))
    finally:
        for tap in taps:
            try:
                if tap.stream is not None and tap.stream.is_active():
                    tap.stream.stop_stream()
            except Exception:  # noqa: BLE001
                pass
        p.terminate()


def _best(taps: list[_Tap]) -> _Tap:
    """Thiết bị đang thật sự có tiếng (nhiều đoạn to nhất); chưa ai có tiếng thì thiết bị mặc định."""
    return max(taps, key=lambda t: (t.gate.loud_chunks, -taps.index(t)))
