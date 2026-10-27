"""Kiểm tra phần giọng nói: làm sạch chữ trước khi đọc, gửi âm thanh đi chuyển thành chữ (giả lập mạng)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-voice-")

import voice  # noqa: E402
from config import Config  # noqa: E402


class FakeResp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}
        self.text = json.dumps(self._data)
        self.headers = {}

    def json(self):
        return self._data


class VoiceTests(unittest.TestCase):
    def test_clean_for_speech(self):
        t = voice.clean_for_speech("**Xong rồi** 🎉 xem tại https://a.b/c nhé #vui")
        self.assertEqual(t, "Xong rồi xem tại nhé vui")
        self.assertLessEqual(len(voice.clean_for_speech("a " * 2000)), voice.MAX_SPEAK)

    def test_stt_model_defaults(self):
        self.assertEqual(voice.stt_model(Config(provider="openai", base_url="https://api.groq.com/openai/v1")),
                         "whisper-large-v3-turbo")
        self.assertEqual(voice.stt_model(Config(provider="openai", base_url="https://api.openai.com/v1")), "whisper-1")
        self.assertEqual(voice.stt_model(Config(stt_model="my-stt")), "my-stt")

    def test_transcribe_gemini_sends_audio_inline(self):
        cfg = Config(provider="gemini", api_key="k", model="gemini-flash-latest")
        sent = {}

        def post(url, json=None, timeout=None, headers=None, **kw):
            sent.update(url=url, body=json)
            return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "Chào Fishyu"}]}}]})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, b"RIFF" + b"\0" * 4000), "Chào Fishyu")
        part = sent["body"]["contents"][0]["parts"][1]["inline_data"]
        self.assertEqual(part["mime_type"], "audio/wav")
        self.assertIn(":generateContent", sent["url"])

    def test_transcribe_openai_whisper_and_missing_endpoint(self):
        cfg = Config(provider="openai", api_key="k", base_url="https://api.openai.com/v1")
        sent = {}

        def post(url, headers=None, timeout=None, files=None, data=None, **kw):
            sent.update(url=url, data=data, files=files)
            return FakeResp(200, {"text": "Mai 9h nhắc mình họp"})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, b"\0" * 4000), "Mai 9h nhắc mình họp")
        self.assertTrue(sent["url"].endswith("/audio/transcriptions"))
        self.assertEqual(sent["data"]["model"], "whisper-1")
        with mock.patch("requests.post", lambda *a, **k: FakeResp(404, {"error": {"message": "nope"}})):
            with self.assertRaises(Exception) as cm:
                voice.transcribe(cfg, b"\0" * 4000)
            self.assertIn("không có API chuyển giọng nói", str(cm.exception))

    def test_too_short_recording(self):
        with self.assertRaises(voice.VoiceError):
            voice.transcribe(Config(api_key="k"), b"\0" * 100)

    @unittest.skipUnless(voice.IS_WIN, "chỉ chạy trên Windows")
    def test_edge_voice_and_mci_open(self):
        path = os.path.join(tempfile.mkdtemp(), "t.mp3")
        try:
            voice.synth_edge("Xin chào, mình là Fishyu.", "vi-VN-HoaiMyNeural", 0, path)
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"không kết nối được dịch vụ giọng đọc: {e}")
        self.assertGreater(os.path.getsize(path), 1000)
        try:
            voice._mci(f'open "{path}" type mpegvideo alias t_test')
        except voice.VoiceError as e:
            self.skipTest(f"máy không có thiết bị âm thanh: {e}")
        try:
            self.assertGreater(int(voice._mci("status t_test length") or 0), 300)
        finally:
            voice._mci("close t_test")


if __name__ == "__main__":
    unittest.main()
