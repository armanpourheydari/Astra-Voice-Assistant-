from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


CONFIG_PATH = Path("config.json")


@dataclass(slots=True)
class AssistantConfig:
    activation_key: str = "pause"
    wake_word_enabled: bool = False
    wake_word: str = "hey assistant"
    default_language: str = "en"
    speech_engine: str = "google"
    tts_engine: str = "edge"
    use_edge_tts_when_online: bool = True
    tts_voice_en: str = "en-US-AvaMultilingualNeural"
    tts_voice_fa: str = "fa-IR-DilaraNeural"
    tts_rate: str = "+0%"
    tts_pitch: str = "+0Hz"
    music_folder: str = r"C:\Users\Arman\Music"
    screenshots_folder: str = ""
    photos_folder: str = ""
    recordings_folder: str = ""
    app_cache_path: str = "data/app_cache.json"
    ai_url: str = "https://chatgpt.com/"
    openrouter_api_key: str = ""
    openrouter_model: str = "deepseek/deepseek-chat:free"
    openrouter_timeout: float = 45.0
    chatgpt_open_delay: float = 4.0
    shutter_sound: str = "CAME_017.wav"
    audio_ducking_volume: float = 0.28
    silent_mode: bool = False
    screen_record_fps: int = 18
    screen_record_microphone: bool = True
    screen_record_system_audio: bool = True
    screen_record_mic_device: str = ""
    screen_record_system_device: str = "virtual-audio-capturer"
    log_retention_days: int = 30
    log_max_lines: int = 1000
    reminder_check_interval: int = 30
    log_level: str = "INFO"
    destructive_system_commands: bool = False
    mic_device_index: int | None = None
    voice_model_path: dict[str, str] = field(
        default_factory=lambda: {
            "en": "data/vosk_models/vosk-model-small-en-us-0.15",
            "fa": "data/vosk_models/vosk-model-small-fa-0.4",
        }
    )

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "AssistantConfig":
        if not path.exists():
            config = cls()
            config.save(path)
            return config

        data = json.loads(path.read_text(encoding="utf-8"))
        valid_keys = cls.__dataclass_fields__.keys()
        merged: dict[str, Any] = asdict(cls())
        merged.update({key: value for key, value in data.items() if key in valid_keys})
        if merged.get("tts_engine") in {"sapi5", "auto"}:
            merged["tts_engine"] = "edge"
            merged["use_edge_tts_when_online"] = True
        if merged.get("tts_voice_en") in {"en-GB-SoniaNeural", "en-GB-RyanNeural", "en-US-AriaNeural", "en-US-JennyMultilingualNeural"}:
            merged["tts_voice_en"] = "en-US-AvaMultilingualNeural"
        if merged.get("speech_engine") == "auto":
            merged["speech_engine"] = "google"
        config = cls(**merged)

        if data != asdict(config):
            config.save(path)
        return config

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
