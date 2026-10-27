"""Giọng nói: đọc to lời trợ lý (giọng tiếng Việt tự nhiên của Microsoft Edge, hoặc giọng có sẵn của Windows khi
mất mạng) và ghi âm câu bạn nói để chuyển thành chữ (Gemini hoặc mô hình Whisper của nhà cung cấp kiểu OpenAI).

Phát / ghi âm dùng MCI của Windows (winmm) — không cần cài thêm gì. Mọi việc chạy ở luồng riêng, không làm đơ app.
"""
from __future__ import annotations

import asyncio
import ctypes
import os
import re
import sys
import threading
import time

from config import config_dir

IS_WIN = sys.platform == "win32"
VOICES = {
    "vi-VN-HoaiMyNeural": "Hoài My (nữ, tiếng Việt)",
    "vi-VN-NamMinhNeural": "Nam Minh (nam, tiếng Việt)",
    "en-US-AnaNeural": "Ana (nữ, tiếng Anh — giọng trẻ)",
    "ja-JP-NanamiNeural": "Nanami (nữ, tiếng Nhật)",
}
MAX_SPEAK = 600          # ký tự tối đa mỗi lần đọc
MAX_RECORD = 60          # giây ghi âm tối đa


class VoiceError(Exception):
    pass


# --------------------------------------------------------------------------- MCI (winmm)
def _mci(cmd: str) -> str:
    if not IS_WIN:
        raise VoiceError("Giọng nói chỉ hỗ trợ trên Windows")
    buf = ctypes.create_unicode_buffer(256)
    err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 255, 0)
    if err:
        msg = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciGetErrorStringW(err, msg, 255)
        raise VoiceError(msg.value or f"MCI lỗi {err}")
    return buf.value


def clean_for_speech(text: str) -> str:
    """Bỏ emoji, ký hiệu markdown, đường link — để giọng đọc không đọc mấy thứ đó."""
    t = re.sub(r"https?://\S+", "", text or "")
    t = re.sub(r"[*_`#>|~\[\]]", " ", t)
    t = "".join(ch for ch in t if ord(ch) < 0x2190 or 0x3000 <= ord(ch) < 0xFFF0)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:MAX_SPEAK]


def _voice_dir() -> str:
    d = os.path.join(config_dir(), "voice")
    os.makedirs(d, exist_ok=True)
    return d


# --------------------------------------------------------------------------- đọc to
class Speaker:
    """Đọc lần lượt từng câu; câu mới thì ngắt câu cũ. on_start(seconds) để nhân vật nhép miệng."""

    def __init__(self, get_cfg, log=None, on_start=None):
        self.get_cfg = get_cfg
        self.log = log or (lambda *_a: None)
        self.on_start = on_start or (lambda _s: None)
        self._lock = threading.Lock()
        self._gen = 0
        self._alias = "fishyu_tts"
        self._open = False

    def speak(self, text: str) -> None:
        text = clean_for_speech(text)
        if not text or not IS_WIN:
            return
        self._gen += 1
        gen = self._gen
        threading.Thread(target=self._run, args=(text, gen), daemon=True).start()

    def stop(self) -> None:
        self._gen += 1
        self._close()

    def _close(self) -> None:
        with self._lock:
            if self._open:
                try:
                    _mci(f"close {self._alias}")
                except VoiceError:
                    pass
                self._open = False

    def _run(self, text: str, gen: int) -> None:
        cfg = self.get_cfg()
        voice = getattr(cfg, "voice_name", "") or "vi-VN-HoaiMyNeural"
        rate = int(getattr(cfg, "voice_rate", 0) or 0)
        path = os.path.join(_voice_dir(), f"say-{gen % 4}.mp3")
        try:
            synth_edge(text, voice, rate, path)
        except Exception as e:  # noqa: BLE001 — mất mạng / bị chặn: dùng giọng có sẵn của Windows
            if gen != self._gen:
                return
            self.log(f"   (giọng Edge không dùng được: {e} — chuyển sang giọng của Windows)")
            self._sapi(text, rate, gen)
            return
        if gen != self._gen:
            return
        self._play(path, gen)

    def _play(self, path: str, gen: int) -> None:
        self._close()
        with self._lock:
            if gen != self._gen:
                return
            _mci(f'open "{path}" type mpegvideo alias {self._alias}')
            self._open = True
            try:
                length = int(_mci(f"status {self._alias} length") or 0) / 1000
            except (VoiceError, ValueError):
                length = 3.0
            _mci(f"play {self._alias}")
        self.on_start(length)
        end = time.time() + length + 0.5
        while time.time() < end and gen == self._gen:
            time.sleep(0.1)
        if gen == self._gen:
            self._close()

    def _sapi(self, text: str, rate: int, gen: int) -> None:
        try:
            import comtypes.client  # noqa: PLC0415
            try:
                import comtypes
                comtypes.CoInitialize()
            except Exception:  # noqa: BLE001
                pass
            sp = comtypes.client.CreateObject("SAPI.SpVoice")
            voices = sp.GetVoices()
            for i in range(voices.Count):   # ưu tiên giọng tiếng Việt (mã 42A) nếu máy có cài
                v = voices.Item(i)
                if "42a" in (v.GetAttribute("Language") or "").lower():
                    sp.Voice = v
                    break
            sp.Rate = max(-10, min(10, rate // 10))
            self.on_start(max(1.5, len(text) / 14))
            sp.Speak(text, 1)          # SVSFlagsAsync
            while gen == self._gen and not sp.WaitUntilDone(100):
                pass
            if gen != self._gen:
                sp.Speak("", 2)        # SVSFPurgeBeforeSpeak: ngắt
        except Exception as e:  # noqa: BLE001
            self.log(f"   (không đọc được: {e})")


def synth_edge(text: str, voice: str, rate: int, path: str) -> None:
    import edge_tts  # noqa: PLC0415

    async def go():
        comm = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%")
        await comm.save(path)

    asyncio.run(go())
    if not os.path.exists(path) or os.path.getsize(path) < 200:
        raise VoiceError("không nhận được âm thanh")


# --------------------------------------------------------------------------- ghi âm
class Recorder:
    """Ghi âm từ micro mặc định ra file WAV 16 kHz mono."""

    def __init__(self):
        self.alias = "fishyu_rec"
        self.recording = False
        self.started = 0.0
        self.path = ""

    def start(self) -> None:
        if self.recording:
            return
        self.path = os.path.join(_voice_dir(), "nghe.wav")
        try:
            _mci(f"close {self.alias}")
        except VoiceError:
            pass
        _mci(f"open new type waveaudio alias {self.alias}")
        try:
            _mci(f"set {self.alias} time format ms bitspersample 16 channels 1 samplespersec 16000 "
                 "bytespersec 32000 alignment 2")
        except VoiceError:
            pass   # vài máy không cho đặt định dạng: dùng mặc định
        _mci(f"record {self.alias}")
        self.recording = True
        self.started = time.time()

    def stop(self) -> bytes:
        if not self.recording:
            return b""
        self.recording = False
        try:
            _mci(f"stop {self.alias}")
            if os.path.exists(self.path):
                os.remove(self.path)
            _mci(f'save {self.alias} "{self.path}"')
        finally:
            try:
                _mci(f"close {self.alias}")
            except VoiceError:
                pass
        with open(self.path, "rb") as f:
            return f.read()

    def cancel(self) -> None:
        if self.recording:
            self.recording = False
            try:
                _mci(f"close {self.alias}")
            except VoiceError:
                pass


# --------------------------------------------------------------------------- chuyển giọng nói thành chữ
def stt_model(cfg) -> str:
    if getattr(cfg, "stt_model", ""):
        return cfg.stt_model
    return "whisper-large-v3-turbo" if "groq.com" in (cfg.base_url or "") else "whisper-1"


def transcribe(cfg, wav: bytes, timeout: float = 90) -> str:
    """Gemini: gửi âm thanh kèm lời nhắc. Kiểu OpenAI: /audio/transcriptions (Whisper)."""
    import base64

    import requests

    from llm import GeminiClient, LLMError, _raise_for
    if len(wav) < 2000:
        raise VoiceError("Chưa nghe thấy gì — giữ nút lâu hơn một chút nhé")
    if cfg.provider == "gemini":
        c = GeminiClient(cfg.api_key, cfg.model)
        body = {"contents": [{"role": "user", "parts": [
            {"text": "Transcribe this voice message exactly as spoken (usually Vietnamese), with correct diacritics "
                     "and punctuation. Reply with the transcript only, nothing else. If it is silent, reply with "
                     "an empty string."},
            {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(wav).decode()}}]}]}
        r = requests.post(f"{c.BASE}/models/{c.model}:generateContent", json=body, timeout=timeout,
                          headers={"x-goog-api-key": c.api_key})
        _raise_for(r)
        parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip().strip('"')
    url = cfg.base_url.rstrip("/") + "/audio/transcriptions"
    r = requests.post(url, headers={"Authorization": f"Bearer {cfg.api_key.strip()}"}, timeout=timeout,
                      files={"file": ("voice.wav", wav, "audio/wav")},
                      data={"model": stt_model(cfg), "language": "vi", "response_format": "json"})
    if r.status_code == 404:
        raise LLMError("Nhà cung cấp này không có API chuyển giọng nói thành chữ. Dùng Gemini, hoặc điền tên model "
                       "Whisper ở Cài đặt → Giọng nói.")
    _raise_for(r)
    try:
        return str(r.json().get("text", "")).strip()
    except ValueError:
        return r.text.strip()

