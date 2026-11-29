from __future__ import annotations

import json
import hashlib
import threading
from pathlib import Path
from typing import Any, Callable

import speech_recognition as sr

from logger import assistant_logger


VoiceCallback = Callable[[str, str], None]
WakeCallback = Callable[[], None]
FinishedCallback = Callable[[], None]


class VoiceListener:
    def __init__(self, config: Any) -> None:
        self.config = config
        self.callback: VoiceCallback | None = None
        self.wake_word_callback: WakeCallback | None = None
        self.finished_callback: FinishedCallback | None = None
        self.activation_key = getattr(config, "activation_key", "shift_r").lower()
        self.is_listening = False
        self.last_reject_reason = ""
        self.wake_word_enabled = bool(getattr(config, "wake_word_enabled", False))
        self.wake_word = getattr(config, "wake_word", "hey assistant").lower()
        self._lock = threading.Lock()
        self._vosk_models: dict[str, Any] = {}
        self._cache_path = Path(getattr(config, "voice_cache_path", "fast_voice_cache.json"))
        self._recognition_cache = self._load_cache()

        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = 2500
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.45
        self.recognizer.phrase_threshold = 0.2
        self.recognizer.non_speaking_duration = 0.25

        self.microphone = self._create_microphone()
        self._load_vosk_models()

    def _create_microphone(self) -> sr.Microphone | None:
        try:
            mic_index = getattr(self.config, "mic_device_index", None)
            microphone = sr.Microphone(device_index=mic_index) if mic_index is not None else sr.Microphone()
            with microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.25)
            assistant_logger.log_audio_event("microphone_ready", f"index={mic_index}")
            return microphone
        except Exception as exc:
            assistant_logger.log_error("microphone initialization failed", "audio", exc)
            return None

    def _load_vosk_models(self) -> None:
        paths = getattr(self.config, "voice_model_path", {}) or {}
        try:
            from vosk import Model, SetLogLevel

            SetLogLevel(-1)
            for lang, model_path in paths.items():
                path = Path(model_path)
                if path.exists():
                    self._vosk_models[lang] = Model(str(path))
                    assistant_logger.log_audio_event("vosk_model_loaded", f"{lang}:{path}")
        except Exception as exc:
            assistant_logger.log_warning(f"Vosk unavailable: {exc}", "audio")

    def set_callback(self, callback: VoiceCallback) -> None:
        self.callback = callback

    def set_wake_word_callback(self, callback: WakeCallback) -> None:
        self.wake_word_callback = callback

    def set_finished_callback(self, callback: FinishedCallback) -> None:
        self.finished_callback = callback

    def enable_wake_word(self, enabled: bool) -> None:
        self.wake_word_enabled = enabled

    def key_pressed(self, key: str) -> None:
        if key.lower() == self.activation_key:
            self.start_listening()

    def key_released(self, key: str) -> None:
        return

    def start_listening(self) -> bool:
        if not self.microphone:
            assistant_logger.log_warning("No microphone available", "audio")
            self.last_reject_reason = "unavailable"
            return False
        with self._lock:
            if self.is_listening:
                self.last_reject_reason = "busy"
                return False
            self.is_listening = True
            self.last_reject_reason = ""
        threading.Thread(target=self._listen_once, daemon=True).start()
        return True

    def stop_listening(self) -> None:
        with self._lock:
            self.is_listening = False

    def _listen_once(self) -> None:
        try:
            audio = self._record_audio()
            if not audio:
                return

            text, lang, source = self._recognize(audio)
            if not text:
                assistant_logger.log_audio_event("recognition_empty")
                return

            assistant_logger.log_voice_input(text, lang, source)
            lowered = text.lower()
            if self.wake_word_enabled and self.wake_word in lowered and self.wake_word_callback:
                self.wake_word_callback()
                return

            if self.callback:
                self.callback(text, lang)
        except Exception as exc:
            assistant_logger.log_error("listening failed", "audio", exc)
        finally:
            with self._lock:
                self.is_listening = False
            if self.finished_callback:
                self.finished_callback()

    def _record_audio(self) -> sr.AudioData | None:
        try:
            with self.microphone as source:
                timeout = float(getattr(self.config, "listen_timeout", 4.0))
                limit = float(getattr(self.config, "phrase_time_limit", 4.5))
                return self.recognizer.listen(source, timeout=timeout, phrase_time_limit=limit)
        except sr.WaitTimeoutError:
            assistant_logger.log_audio_event("listen_timeout")
            return None

    def _recognize(self, audio: sr.AudioData) -> tuple[str, str, str]:
        engine = getattr(self.config, "speech_engine", "google")
        default_lang = getattr(self.config, "default_language", "en")
        languages = [default_lang] + [lang for lang in ("en", "fa") if lang != default_lang]
        audio_hash = hashlib.sha1(audio.get_raw_data(convert_rate=16000, convert_width=2)).hexdigest()
        cached = self._recognition_cache.get(audio_hash)
        if cached:
            return cached["text"], cached["lang"], "cache"

        if engine in {"vosk", "auto"}:
            for lang in languages:
                text = self._recognize_vosk(audio, lang)
                if text:
                    self._remember(audio_hash, text, lang)
                    return text, lang, "vosk"

        google_locales = {"en": "en-US", "fa": "fa-IR"}
        for lang in languages:
            try:
                text = self.recognizer.recognize_google(
                    audio,
                    language=google_locales.get(lang, "en-US"),
                    show_all=False,
                )
                if text:
                    text = text.strip()
                    self._remember(audio_hash, text, lang)
                    return text, lang, "google"
            except Exception:
                continue
        return "", getattr(self.config, "default_language", "en"), "none"

    def _recognize_vosk(self, audio: sr.AudioData, lang: str) -> str:
        model = self._vosk_models.get(lang)
        if not model:
            return ""
        try:
            from vosk import KaldiRecognizer

            raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
            recognizer = KaldiRecognizer(model, 16000)
            recognizer.AcceptWaveform(raw)
            data = json.loads(recognizer.FinalResult())
            return (data.get("text") or "").strip()
        except Exception as exc:
            assistant_logger.log_warning(f"Vosk recognition failed for {lang}: {exc}", "audio")
            return ""

    def _load_cache(self) -> dict[str, dict[str, str]]:
        try:
            if self._cache_path.exists():
                data = json.loads(self._cache_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
        return {}

    def _remember(self, audio_hash: str, text: str, lang: str) -> None:
        self._recognition_cache[audio_hash] = {"text": text, "lang": lang}
        if len(self._recognition_cache) > 300:
            keys = list(self._recognition_cache.keys())[-250:]
            self._recognition_cache = {key: self._recognition_cache[key] for key in keys}
        try:
            self._cache_path.write_text(json.dumps(self._recognition_cache, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def cleanup(self) -> None:
        self.stop_listening()
