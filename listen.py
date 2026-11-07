"""Nghe âm thanh máy tính đang phát (loa / tai nghe) cho những việc cần nghe: bài nghe, video, tin nhắn thoại…

- Chỉ ghi khi trợ lý yêu cầu (thao tác "listen"), chỉ ghi tiếng MÁY phát ra (WASAPI loopback) — không bật micro.
- Tự dừng khi đoạn âm thanh đã phát xong (im lặng vài giây) hoặc hết thời gian tối đa; bấm Dừng (F8) là dừng ngay.
- Âm thanh được chuyển thành chữ (Gemini, hoặc Whisper với API kiểu OpenAI) rồi đưa cho trợ lý; file ghi tạm bị
  xoá ngay, không lưu lại.
Không cần cài gì thêm: thư viện PyAudioWPatch (đã gói trong Fishyu.exe) đọc thẳng âm thanh đầu ra của Windows.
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
SILENCE_RMS = 260          # dưới mức này (thang 0–32767) coi như im lặng
SILENCE_AFTER = 3.0        # đã nghe thấy tiếng, rồi im lặng ngần này giây → coi như phát xong
WAIT_START = 10.0          # sau ngần này giây vẫn chưa có tiếng gì → báo "không có âm thanh"
TARGET_RATE = 16000        # đủ cho nhận dạng giọng nói, file nhỏ


class ListenError(Exception):
    pass


@dataclass
class Recording:
    wav: bytes
    seconds: float          # thời lượng có âm thanh thật sự ghi được
    heard: bool             # có nghe thấy tiếng nào không
    stopped_by: str         # "silence" | "max" | "nothing" | "stop"


class SilenceGate:
    """Theo dõi các đoạn âm thanh tới để biết lúc nào nên dừng ghi (không phụ thuộc thiết bị, kiểm tra được)."""

    def __init__(self, max_seconds: float, silence_after: float = SILENCE_AFTER, wait_start: float = WAIT_START,
                 threshold: int = SILENCE_RMS, start: float | None = None):
        self.max_seconds, self.silence_after, self.wait_start = max_seconds, silence_after, wait_start
        self.threshold = threshold
        self.start = time.time() if start is None else start
        self.heard = False
        self.last_loud = self.start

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
        if self.rms(chunk) >= self.threshold:
            self.heard = True
            self.last_loud = now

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


def available() -> bool:
    if not IS_WIN:
        return False
    try:
        import pyaudiowpatch as pyaudio  # noqa: PLC0415
        p = pyaudio.PyAudio()
        try:
            p.get_default_wasapi_loopback()
            return True
        finally:
            p.terminate()
    except Exception:  # noqa: BLE001
        return False


def record(max_seconds: float, stop_event: threading.Event | None = None, on_start=None,
           silence_after: float = SILENCE_AFTER, wait_start: float = WAIT_START) -> Recording:
    """Ghi tiếng máy đang phát. on_start() được gọi ngay sau khi bắt đầu ghi (vd. bấm nút phát)."""
    if not IS_WIN:
        raise ListenError("chỉ nghe được âm thanh máy trên Windows")
    try:
        import pyaudiowpatch as pyaudio  # noqa: PLC0415
    except ImportError as e:
        raise ListenError("thiếu thư viện PyAudioWPatch") from e
    try:
        p = pyaudio.PyAudio()
    except Exception as e:  # noqa: BLE001
        raise ListenError(f"không mở được âm thanh của Windows ({e})") from e
    try:
        try:
            dev = p.get_default_wasapi_loopback()
        except (OSError, LookupError) as e:
            raise ListenError(f"không tìm thấy loa / tai nghe đang dùng để nghe ({e})") from e
        rate = int(dev["defaultSampleRate"])
        channels = max(1, int(dev["maxInputChannels"]))
        chunks: list[bytes] = []
        lock = threading.Lock()
        gate = SilenceGate(max_seconds, silence_after, wait_start)

        def cb(in_data, _frames, _time_info, _status):
            # loopback chỉ gửi dữ liệu khi có tiếng phát ra; lúc im lặng hoàn toàn thì không gọi tới đây
            with lock:
                chunks.append(in_data)
                gate.feed(in_data, time.time())
            return (None, pyaudio.paContinue)

        try:
            stream = p.open(format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
                            input_device_index=dev["index"], frames_per_buffer=1024, stream_callback=cb)
        except OSError as e:
            raise ListenError(f"không bắt đầu nghe được ({e}) — thử đổi loa / tai nghe mặc định rồi làm lại") from e
        reason = ""
        try:
            stream.start_stream()
            gate.start = gate.last_loud = time.time()
            if on_start:
                on_start()
            while True:
                if stop_event is not None and stop_event.is_set():
                    reason = "stop"
                    break
                with lock:
                    reason = gate.done(time.time())
                if reason:
                    break
                time.sleep(0.1)
        finally:
            stream.stop_stream()
            stream.close()
        with lock:
            pcm = b"".join(chunks)
        wav, _rate = to_wav(pcm, rate, channels)
        seconds = len(pcm) / (2 * channels * rate) if rate else 0.0
        return Recording(wav, seconds, gate.heard, reason)
    finally:
        p.terminate()
