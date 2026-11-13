"""Kiểm tra tính năng nghe âm thanh máy phát: tự dừng khi phát xong, đổi định dạng, trợ lý dùng bản chép lời,
nghe file ghi âm trong Làm với file, gửi âm thanh đi chuyển thành chữ (giả lập mạng)."""
from __future__ import annotations

import array
import io
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import wave
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="fishyu-listen-")

import listen  # noqa: E402
import tasks  # noqa: E402
import voice  # noqa: E402
from config import Config  # noqa: E402
from prompts import STUDY_PROMPT, with_listening  # noqa: E402

LOUD = array.array("h", [8000, -8000] * 512).tobytes()
QUIET = bytes(2048)


def sine_pcm(rate: int, channels: int, seconds: float, freq: float = 440.0) -> bytes:
    a = array.array("h")
    for i in range(int(rate * seconds)):
        v = int(9000 * math.sin(2 * math.pi * freq * i / rate))
        a.extend([v] * channels)
    return a.tobytes()


class GateTests(unittest.TestCase):
    def test_stops_after_audio_finishes(self):
        g = listen.SilenceGate(60, silence_after=3, wait_start=10, start=0)
        g.feed(QUIET, 0.5)
        self.assertEqual(g.done(5), "")              # chưa có tiếng nhưng chưa quá 10 s
        g.feed(LOUD, 6)
        g.feed(QUIET, 7)
        self.assertEqual(g.done(8), "")              # mới im 2 s
        self.assertEqual(g.done(9.1), "silence")     # im 3 s sau khi đã có tiếng → phát xong
        self.assertTrue(g.heard)

    def test_nothing_heard_and_max_time(self):
        g = listen.SilenceGate(60, wait_start=10, start=0)
        g.feed(QUIET, 4)
        self.assertEqual(g.done(10.5), "nothing")
        g2 = listen.SilenceGate(20, start=0)
        for t in range(21):
            g2.feed(LOUD, t)
        self.assertEqual(g2.done(20), "max")

    def test_rms(self):
        self.assertEqual(listen.SilenceGate.rms(QUIET), 0)
        self.assertGreater(listen.SilenceGate.rms(LOUD), listen.SILENCE_RMS)
        self.assertEqual(listen.SilenceGate.rms(b""), 0)

    def test_to_wav_downmixes_and_resamples(self):
        wav, rate = listen.to_wav(sine_pcm(48000, 2, 1.0), 48000, 2)
        self.assertEqual(rate, 16000)
        with wave.open(io.BytesIO(wav)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 16000))
            self.assertAlmostEqual(w.getnframes(), 16000, delta=50)
        wav6, _ = listen.to_wav(sine_pcm(44100, 6, 0.5), 44100, 6)     # loa 5.1
        with wave.open(io.BytesIO(wav6)) as w:
            self.assertEqual(w.getnchannels(), 1)
            self.assertAlmostEqual(w.getnframes() / w.getframerate(), 0.5, delta=0.02)

    def test_prompt_keeps_original_text(self):
        p = with_listening(STUDY_PROMPT, 120)
        self.assertTrue(p.startswith(STUDY_PROMPT))
        self.assertIn('"type": "listen"', p)
        self.assertIn("max 120", p)

    @unittest.skipIf(listen.IS_WIN, "chỉ kiểm tra máy không phải Windows")
    def test_not_windows(self):
        self.assertFalse(listen.available())
        with self.assertRaises(listen.ListenError):
            listen.record(5)

    @unittest.skipUnless(listen.IS_WIN, "chỉ chạy trên Windows")
    def test_windows_loopback_device(self):
        if not listen.available():
            self.skipTest("máy không có loa / tai nghe (máy chạy kiểm tra thường không có)")
        rec = listen.record(3, wait_start=1.5, silence_after=1)
        self.assertIn(rec.stopped_by, ("nothing", "silence", "max"))
        self.assertTrue(rec.wav.startswith(b"RIFF"))


# ------------------------------------------------------------------ ghi âm với thư viện âm thanh giả (nhiều loa)
class FakeStream:
    def __init__(self, script, callback):
        self.script, self.callback = script, callback
        self.active = False

    def start_stream(self):
        self.active = True
        t0 = time.time()

        def run():
            while self.active:
                chunk = self.script(time.time() - t0)
                if chunk is not None:          # loopback thật: im lặng thì không gửi gì
                    self.callback(chunk, 1024, {}, 0)
                time.sleep(0.02)
        threading.Thread(target=run, daemon=True).start()

    def stop_stream(self):
        self.active = False

    def close(self):
        self.active = False

    def is_active(self):
        return self.active


def fake_pyaudio(scripts: dict):
    devs = [{"index": i, "name": f"Loa {i} [Loopback]", "defaultSampleRate": 48000, "maxInputChannels": 2}
            for i in sorted(scripts)]

    class PA:
        def get_default_wasapi_loopback(self):
            return devs[0]

        def get_loopback_device_info_generator(self):
            yield from devs

        def open(self, input_device_index=None, stream_callback=None, **kw):
            return FakeStream(scripts[input_device_index], stream_callback)

        def terminate(self):
            pass
    return types.SimpleNamespace(PyAudio=PA, paInt16=8, paContinue=0)


def loud_between(a, b):
    return lambda t: LOUD if a <= t < b else None


class RecordTests(unittest.TestCase):
    def test_hears_the_device_that_actually_plays(self):
        started = []
        pa = fake_pyaudio({0: lambda t: None, 1: loud_between(1.0, 2.0)})
        rec = listen.record(10, on_start=lambda: started.append(1), silence_after=0.5, wait_start=3, _pyaudio=pa)
        self.assertEqual(started, [1])                 # chưa có tiếng → bấm phát
        self.assertTrue(rec.heard)
        self.assertEqual(rec.stopped_by, "silence")
        self.assertEqual(rec.device, "Loa 1")          # loa thứ hai, không phải loa mặc định
        self.assertEqual(rec.devices, 2)
        self.assertGreater(rec.seconds, 0.3)
        self.assertGreater(rec.peak, listen.SILENCE_RMS)

    def test_already_playing_is_not_clicked(self):
        started = []
        pa = fake_pyaudio({0: loud_between(0, 1.6)})
        rec = listen.record(10, on_start=lambda: started.append(1), silence_after=0.5, wait_start=3, _pyaudio=pa)
        self.assertEqual(started, [])                  # bấm nữa là thành tạm dừng
        self.assertTrue(rec.already_playing)
        self.assertTrue(rec.heard)

    def test_nothing_and_stop(self):
        pa = fake_pyaudio({0: lambda t: None})
        rec = listen.record(10, silence_after=0.5, wait_start=1.0, _pyaudio=pa)
        self.assertEqual((rec.heard, rec.stopped_by), (False, "nothing"))
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        rec = listen.record(10, stop_event=stop, _pyaudio=fake_pyaudio({0: loud_between(0, 9)}))
        self.assertEqual(rec.stopped_by, "stop")

    def test_quiet_audio_still_counts(self):
        quiet = array.array("h", [120, -120] * 512).tobytes()     # nhạc / giọng rất nhỏ
        pa = fake_pyaudio({0: lambda t: quiet if 1.0 <= t < 1.8 else None})
        rec = listen.record(10, silence_after=0.4, wait_start=3, _pyaudio=pa)
        self.assertTrue(rec.heard)


# ------------------------------------------------------------------ trợ lý dùng thao tác "listen" (AI & màn hình giả)
class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts, self.systems = [], []
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system, user_text, image=None, json_mode=True):
        self.systems.append(system)
        self.prompts.append(user_text)
        self.usage["calls"] += 1
        return json.dumps(self.replies.pop(0))


class FakeExecutor:
    def __init__(self, *a, **kw):
        import random
        self.rng = random.Random(0)
        self.done = []
        self.allow_apps = kw.get("allow_apps", False)
        self.elements = {}
        self.focus_point = None

    def _sleep(self, s):
        pass

    def run(self, a):
        self.done.append(a)
        ORDER.append(("run", a.get("x")))
        return a.get("type")

    def click(self, nx, ny, double=False, right=False):
        ORDER.append(("click", nx, ny))


ORDER: list = []


def fake_record(heard=True, stopped_by="silence"):
    calls = []

    def record(max_seconds, stop_event=None, on_start=None, **kw):
        calls.append({"max": max_seconds, "busy": AGENT[0].input_busy.is_set()})
        ORDER.append(("record-start",))
        if on_start:
            on_start()
        return listen.Recording(b"RIFF" + bytes(8000), 12.0, heard, stopped_by)
    return record, calls


AGENT: list = []


class AgentListenTests(unittest.TestCase):
    def setUp(self):
        ORDER.clear()
        AGENT.clear()

    def _run(self, replies, cfg=None, record=None, transcript="Question 1: Where does Tom live? — In Hanoi."):
        import agent as agentmod
        from PIL import Image
        frames = iter(range(1000))

        def grab(_region):
            return Image.new("RGB", (64, 64), (next(frames) * 37 % 255, 0, 0))

        client = FakeClient(replies)
        events = []
        cfg = cfg or Config(min_interval=0, api_key="x", listen_max_seconds=120)
        task = tasks.Task(title="Bài nghe", instruction="Làm bài nghe tiếng Anh", mode="general")
        record = record or fake_record()[0]
        tr = mock.Mock(return_value=transcript)
        with mock.patch.object(agentmod, "make_client", return_value=client), \
                mock.patch.object(agentmod, "Executor", FakeExecutor), \
                mock.patch.object(agentmod.capture, "grab", grab), \
                mock.patch.object(listen, "record", record), \
                mock.patch.object(voice, "transcribe", tr):
            ag = agentmod.Agent(cfg, lambda m: None, task=task, region=(0, 0, 64, 64),
                                on_event=lambda kind, a, msg, **kw: events.append((kind, msg)))
            AGENT.append(ag)
            ag.start()
            ag.join(5)
        return ag, client, events, tr

    def test_listen_clicks_play_after_recording_starts_and_gets_transcript(self):
        record, calls = fake_record()
        replies = [
            {"thought": "bấm nghe", "status": "working",
             "actions": [{"type": "click", "x": 10, "y": 10},
                         {"type": "listen", "x": 500, "y": 400, "seconds": 999},
                         {"type": "click", "x": 20, "y": 20}]},
            {"thought": "trả lời", "status": "done", "report": "Đã chọn đáp án Hanoi", "actions": []},
        ]
        ag, client, events, tr = self._run(replies, record=record)
        self.assertEqual(ag.outcome, ("done", "Đã chọn đáp án Hanoi"))
        self.assertIn("LISTENING:", client.systems[0])
        self.assertEqual(calls[0]["max"], 120)                          # bị giới hạn theo cài đặt
        self.assertTrue(calls[0]["busy"])                               # thông báo của app chờ nghe xong
        self.assertFalse(ag.input_busy.is_set())
        # bắt đầu ghi rồi mới bấm nút phát; thao tác sau "listen" trong cùng lượt bị bỏ
        self.assertEqual(ORDER, [("run", 10), ("record-start",), ("click", 500.0, 400.0)])
        self.assertIn("TRANSCRIPT: Question 1: Where does Tom live?", client.prompts[1])
        self.assertIn("the audio finished", client.prompts[1])
        self.assertEqual(tr.call_args.kwargs.get("task"), "listen")
        self.assertIn("listening", [k for k, _ in events])

    def test_nothing_heard_tells_ai_to_press_play(self):
        replies = [
            {"thought": "nghe", "status": "working", "actions": [{"type": "listen", "seconds": 30}]},
            {"thought": "xong", "status": "done", "report": "ok", "actions": []},
        ]
        ag, client, _, tr = self._run(replies, record=fake_record(heard=False, stopped_by="nothing")[0])
        self.assertIn("NOTHING was heard", client.prompts[1])
        tr.assert_not_called()

    def test_disabled_in_settings(self):
        replies = [
            {"thought": "nghe", "status": "working", "actions": [{"type": "listen"}]},
            {"thought": "xong", "status": "done", "report": "ok", "actions": []},
        ]
        record, calls = fake_record()
        ag, client, _, _ = self._run(replies, cfg=Config(min_interval=0, api_key="x", listen_enabled=False),
                                     record=record)
        self.assertNotIn("LISTENING:", client.systems[0])
        self.assertIn("FAILED listen: listening is turned off", client.prompts[1])
        self.assertEqual(calls, [])

    def test_stop_while_listening(self):
        def record(max_seconds, stop_event=None, on_start=None, **kw):
            stop_event.set()
            return listen.Recording(b"", 0.0, False, "stop")
        replies = [{"thought": "nghe", "status": "working", "actions": [{"type": "listen"}]}]
        ag, _, _, _ = self._run(replies, record=record)
        self.assertEqual(ag.outcome[0], "stopped")

    def test_device_error_reported_to_ai(self):
        def record(*a, **kw):
            raise listen.ListenError("không tìm thấy loa / tai nghe")
        replies = [
            {"thought": "nghe", "status": "working", "actions": [{"type": "listen"}]},
            {"thought": "xem phụ đề", "status": "done", "report": "ok", "actions": []},
        ]
        ag, client, _, _ = self._run(replies, record=record)
        self.assertIn("FAILED listen: không tìm thấy loa", client.prompts[1])
        self.assertEqual(ag.outcome[0], "done")


class ToolsAudioTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ws-")
        with open(os.path.join(self.dir, "hop.mp3"), "wb") as f:
            f.write(b"ID3" + bytes(5000))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_read_audio_file_returns_transcript(self):
        import agent as agentmod

        class Client(FakeClient):
            def complete(self, system, user_text, image=None, json_mode=True):
                assert image is None
                return super().complete(system, user_text, image, json_mode)
        client = Client([
            {"thought": "nghe file", "status": "working", "actions": [{"type": "read_file", "path": "hop.mp3"}]},
            {"thought": "xong", "status": "done", "report": "Đã tóm tắt", "actions": []},
        ])
        task = tasks.Task(title="Biên bản", instruction="Nghe hop.mp3 rồi tóm tắt", mode="tools", workspace=self.dir)
        tr = mock.Mock(return_value="A: Chốt ngân sách 20 triệu.\nB: Đồng ý.")
        with mock.patch.object(agentmod, "make_client", return_value=client), \
                mock.patch.object(voice, "transcribe", tr):
            ag = agentmod.Agent(Config(min_interval=0, api_key="x"), lambda m: None, task=task)
            ag.start()
            ag.join(10)
        self.assertEqual(ag.outcome[0], "done")
        self.assertIn("AUDIO FILES", client.systems[0])
        self.assertIn("TRANSCRIPT: A: Chốt ngân sách 20 triệu.", client.prompts[1])
        args, kw = tr.call_args
        self.assertEqual(kw["task"], "listen")
        self.assertTrue(kw["filename"].endswith("hop.mp3"))
        self.assertTrue(args[1].startswith(b"ID3"))


# ------------------------------------------------------------------ gửi âm thanh đi chuyển thành chữ
class FakeResp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}
        self.text = json.dumps(self._data)
        self.headers = {}

    def json(self):
        return self._data


class TranscribeTests(unittest.TestCase):
    def test_whisper_auto_language_for_listening(self):
        cfg = Config(provider="openai", api_key="k", base_url="https://api.openai.com/v1")
        sent = {}

        def post(url, headers=None, timeout=None, files=None, data=None, **kw):
            sent.update(data=data, files=files)
            return FakeResp(200, {"text": "Hello class"})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, bytes(4000), filename="bai_nghe.mp3", task="listen"),
                             "Hello class")
        self.assertNotIn("language", sent["data"])
        self.assertEqual(sent["files"]["file"][0], "bai_nghe.mp3")
        self.assertEqual(sent["files"]["file"][2], "audio/mpeg")
        with mock.patch("requests.post", post):
            voice.transcribe(cfg, bytes(4000))                    # micro: vẫn tiếng Việt như cũ
        self.assertEqual(sent["data"]["language"], "vi")

    def test_proxy_without_whisper_falls_back_to_chat_audio(self):
        cfg = Config(provider="openai", api_key="k", base_url="https://proxy.example/v1", model="gemini-x")
        bodies = []

        def post(url, json=None, **kw):
            if url.endswith("/audio/transcriptions"):
                return FakeResp(404, {"error": {"message": "not found"}})
            bodies.append(json)
            return FakeResp(200, {"choices": [{"message": {"content": "Xin chào các bạn"}}]})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, bytes(4000), filename="listen.wav", task="listen"),
                             "Xin chào các bạn")
        part = bodies[0]["messages"][0]["content"][1]
        self.assertEqual(part["type"], "input_audio")
        self.assertEqual(part["input_audio"]["format"], "wav")
        self.assertEqual(bodies[0]["model"], "gemini-x")

    def test_empty_whisper_result_asks_chat_model(self):
        cfg = Config(provider="openai", api_key="k", base_url="https://proxy.example/v1", model="gemini-x")

        def post(url, json=None, **kw):
            if url.endswith("/audio/transcriptions"):
                return FakeResp(200, {"text": ""})
            return FakeResp(200, {"choices": [{"message": {"content": "Listen and repeat."}}]})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, bytes(80000), filename="listen.wav", task="listen"),
                             "Listen and repeat.")

    def test_gemini_mime_and_unsupported_format(self):
        cfg = Config(provider="gemini", api_key="k", model="gemini-flash-latest")
        sent = {}

        def post(url, json=None, timeout=None, headers=None, **kw):
            sent.update(body=json)
            return FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "Good morning"}]}}]})
        with mock.patch("requests.post", post):
            self.assertEqual(voice.transcribe(cfg, bytes(4000), filename="a.mp3", task="listen"), "Good morning")
        parts = sent["body"]["contents"][0]["parts"]
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "audio/mp3")
        self.assertIn("do not translate", parts[0]["text"])
        with self.assertRaises(voice.VoiceError):
            voice.transcribe(cfg, bytes(4000), filename="a.m4a", task="listen")
        with self.assertRaises(voice.VoiceError):
            voice.transcribe(cfg, bytes(16 * 1024 * 1024), filename="a.mp3", task="listen")


@unittest.skipUnless(listen.IS_WIN, "chỉ chạy trên Windows")
class WindowsLibraryTests(unittest.TestCase):
    def test_library_installed(self):
        import pyaudiowpatch
        self.assertTrue(hasattr(pyaudiowpatch.PyAudio, "get_default_wasapi_loopback"))


if __name__ == "__main__":
    unittest.main()
