"""Nút micro trong khung trò chuyện, đọc to câu trả lời, và thẻ cài đặt Giọng nói."""
from __future__ import annotations

import copy
import threading
import time
import tkinter as tk
from tkinter import ttk

import voice
from theme import card


class VoiceMixin:
    """Gộp vào App. Dùng self.cfg, self.chat_input, self.btn_mic, self.pet, self.sprites, self.notifier…"""

    def _init_voice(self):
        self.speaker = voice.Speaker(lambda: self.cfg, self.log,
                                     on_start=lambda s: self.ui(lambda: self._speaking(s)))
        self.recorder = voice.Recorder()
        self._mic_busy = False

    # ---------------------------------------------------------------- đọc to
    def _speak(self, text: str):
        if self.cfg.voice_enabled and text:
            self.speaker.speak(text)

    def _speaking(self, seconds: float):
        """Đang phát giọng: nhân vật nhép miệng theo."""
        seconds = max(1.0, min(seconds, 40.0))
        self.pet.react("talk", seconds)
        for sp in self.sprites:
            sp.play("talk", seconds)

    # ---------------------------------------------------------------- nói thay vì gõ
    def _toggle_mic(self):
        if self._mic_busy:
            return
        if self.recorder.recording:
            self._mic_stop()
            return
        if not self.cfg.api_key:
            self.show_page("api")
            return
        if not voice.IS_WIN:
            self.notifier.notify("warning", "Micro", "Nói thay vì gõ hiện chỉ dùng được trên Windows.", force=True)
            return
        try:
            self.recorder.start()
        except voice.VoiceError as e:
            self.notifier.notify("error", "Không bật được micro", f"{e}. Kiểm tra micro trong Cài đặt Windows → "
                                 "Quyền riêng tư → Micro.", force=True)
            return
        self.speaker.stop()
        self._mood("think", hold=None)
        self._mic_tick()

    def _mic_tick(self):
        if not self.recorder.recording:
            return
        el = time.time() - self.recorder.started
        if el >= voice.MAX_RECORD:
            self._mic_stop()
            return
        if self.btn_mic.winfo_exists():
            self.btn_mic.configure(text=f"■  Xong {int(el) // 60}:{int(el) % 60:02d}", style="Danger.TButton")
        self.root.after(250, self._mic_tick)

    def _mic_stop(self):
        try:
            wav = self.recorder.stop()
        except (voice.VoiceError, OSError) as e:
            self._mic_reset()
            self.notifier.notify("error", "Ghi âm lỗi", str(e), force=True)
            return
        self._mic_busy = True
        if self.btn_mic.winfo_exists():
            self.btn_mic.configure(text="…  Đang nghe", style="Ghost.TButton")
        cfg = copy.deepcopy(self.cfg)

        def work():
            try:
                text = voice.transcribe(cfg, wav)
                self.ui(lambda: self._mic_done(text, None))
            except Exception as e:  # noqa: BLE001
                err = str(e)
                self.ui(lambda: self._mic_done("", err))
        threading.Thread(target=work, daemon=True).start()

    def _mic_reset(self):
        self._mic_busy = False
        if self.btn_mic.winfo_exists():
            self.btn_mic.configure(text="●  Nói", style="Ghost.TButton")
        self._set_base_mood()

    def _mic_done(self, text: str, err: str | None):
        self._mic_reset()
        if err:
            self.notifier.notify("error", "Không chuyển được giọng nói", err[:300], force=True)
            return
        if not text:
            self.notifier.notify("info", "Chưa nghe rõ", "Thử nói to, gần micro hơn nhé.", force=True, sound=False)
            return
        cur = self.chat_input.value()
        self.chat_input.set_value((cur + " " if cur else "") + text)
        self.chat_input.focus_set()
        if self.cfg.voice_autosend and not cur:
            self._send_chat()

    # ---------------------------------------------------------------- cài đặt
    def _voice_card(self, body):
        th = self.theme
        vc = card(body, th)
        vc.outer.pack(fill="x", pady=(0, 12))
        vc.columnconfigure(1, weight=1)
        ttk.Label(vc, text="Giọng nói", style="CardH2.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(vc, text="Trợ lý đọc to câu trả lời bằng giọng tiếng Việt tự nhiên (cần mạng; mất mạng thì dùng giọng "
                           "có sẵn của Windows). Bấm \"● Nói\" cạnh nút Gửi để nói thay vì gõ.",
                  style="CardMuted.TLabel", wraplength=640, justify="left").grid(row=1, column=0, columnspan=4,
                                                                                sticky="w", pady=(2, 6))
        self._check(vc, 2, "Đọc to câu trả lời của trợ lý", "voice_enabled")
        self._check(vc, 3, "  ↳ đọc cả lời nhắc và lời hỏi thăm", "voice_nudges")
        ttk.Label(vc, text="Giọng", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=(8, 0))
        v = tk.StringVar(value=voice.VOICES.get(self.cfg.voice_name, list(voice.VOICES.values())[0]))
        ttk.Combobox(vc, textvariable=v, values=list(voice.VOICES.values()), state="readonly", width=30
                     ).grid(row=4, column=1, columnspan=3, sticky="w", pady=(8, 0), padx=(10, 0))
        v.trace_add("write", lambda *_: self._set_voice(v.get()))
        self._spin(vc, 5, 0, "Tốc độ đọc (%)", "voice_rate", -50, 50, 10)
        self._check(vc, 6, "Nói xong thì gửi luôn (không cần bấm Gửi)", "voice_autosend")
        self._entry(vc, 7, "Model nghe (API kiểu OpenAI)", "stt_model",
                    "Để trống = tự chọn (whisper-1, Groq: whisper-large-v3-turbo). Gemini không cần điền.")
        ttk.Button(vc, text="Nghe thử", style="Ghost.TButton", command=self._voice_test
                   ).grid(row=9, column=0, sticky="w", pady=(8, 0))

    def _set_voice(self, label: str):
        self.cfg.voice_name = next((k for k, v in voice.VOICES.items() if v == label), "vi-VN-HoaiMyNeural")
        self.cfg.save()

    def _voice_test(self):
        self._read_from_ui(silent=True)
        name = self.cfg.assistant_name or "Fishyu"
        text = f"Chào {self.cfg.user_name or 'bạn'}, mình là {name}. Giọng mình nghe thế này nè!"
        if not voice.IS_WIN:
            self.notifier.notify("info", "Giọng nói", "Phát âm thanh chỉ dùng được trên Windows.", force=True)
            return
        self.speaker.speak(text)
