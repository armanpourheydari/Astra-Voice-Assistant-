from __future__ import annotations

import asyncio
import hashlib
import threading
import time
from pathlib import Path
from typing import Any

from logger import assistant_logger


class VoiceTTS:
    def __init__(self, config: Any) -> None:
        self.config = config
        self.cache_dir = Path("temp/tts_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._pygame_ready = False
        self._init_audio()

    def _init_audio(self) -> None:
        try:
            import pygame
            from pygame import mixer

            if not mixer.get_init():
                mixer.init()
            self._mixer = mixer
            self._clock = pygame.time.Clock()
            self._channel = mixer.Channel(7)
            self._pygame_ready = True
        except Exception as exc:
            self._pygame_ready = False
            assistant_logger.log_warning(f"pygame mixer unavailable: {exc}", "tts")

    def speak(self, text: str, lang: str = "en") -> None:
        if not text:
            return
        assistant_logger.log_response(text, "tts")
        threading.Thread(target=self._speak_worker, args=(text, lang), daemon=True).start()

    def _speak_worker(self, text: str, lang: str) -> None:
        try:
            path = self._ensure_audio_file(text, lang)
            if path and self._pygame_ready:
                self._play_audio(path)
                return
        except Exception as exc:
            assistant_logger.log_error("mp3 TTS failed", "tts", exc)
        self._speak_sapi(text)

    def _ensure_audio_file(self, text: str, lang: str) -> Path | None:
        key = hashlib.sha256(f"{lang}:{text}".encode("utf-8")).hexdigest()[:32]
        path = self.cache_dir / f"{key}.mp3"
        if path.exists() and path.stat().st_size > 0:
            return path

        use_edge = bool(getattr(self.config, "use_edge_tts_when_online", False))
        engine = getattr(self.config, "tts_engine", "auto")
        if use_edge or engine == "edge":
            try:
                asyncio.run(self._edge_tts(text, lang, path))
                return path
            except Exception as exc:
                assistant_logger.log_warning(f"edge-tts failed: {exc}", "tts")

        from gtts import gTTS

        gTTS(text=text, lang="fa" if lang == "fa" else "en", slow=False).save(str(path))
        return path

    async def _edge_tts(self, text: str, lang: str, path: Path) -> None:
        import edge_tts

        voices = (
            [getattr(self.config, "tts_voice_fa", "fa-IR-DilaraNeural"), "fa-IR-FaridNeural"]
            if lang == "fa"
            else [
                getattr(self.config, "tts_voice_en", "en-US-AvaMultilingualNeural"),
                "en-US-JennyNeural",
                "en-US-AriaNeural",
            ]
        )
        last_error: Exception | None = None
        for voice in voices:
            try:
                communicate = edge_tts.Communicate(
                    text,
                    voice,
                    rate=getattr(self.config, "tts_rate", "+0%"),
                    pitch=getattr(self.config, "tts_pitch", "+0Hz"),
                )
                await communicate.save(str(path))
                return
            except Exception as exc:
                last_error = exc
        if last_error:
            raise last_error

    def _play_audio(self, path: Path) -> None:
        sound = self._mixer.Sound(str(path))
        self._channel.play(sound)
        while self._channel.get_busy():
            self._clock.tick(40)
            time.sleep(0.005)

    def _speak_sapi(self, text: str) -> None:
        try:
            import win32com.client

            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.Speak(text)
        except Exception as exc:
            assistant_logger.log_error("SAPI fallback failed", "tts", exc)

    def cleanup(self) -> None:
        if self._pygame_ready:
            try:
                self._mixer.quit()
            except Exception:
                pass
