from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote_plus

import psutil
import pyautogui

from logger import assistant_logger


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


@dataclass(slots=True)
class CommandResult:
    success: bool
    message: str
    command_type: str = "general"
    speak: bool = True
    action: str | None = None


def _documents_child(*parts: str) -> Path:
    folder = Path.home() / "Documents" / "Astra Voice Console"
    path = folder.joinpath(*parts)
    path.mkdir(parents=True, exist_ok=True)
    return path


class AppResolver:
    def __init__(self, cache_path: str) -> None:
        self.cache_path = Path(cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache = self._load_cache()
        self.aliases = {
            "chrome": ["chrome.exe", "google chrome"],
            "edge": ["msedge.exe", "microsoft edge"],
            "vscode": ["code.exe", "visual studio code"],
            "code": ["code.exe", "visual studio code"],
            "terminal": ["wt.exe", "windows terminal"],
            "cmd": ["cmd.exe"],
            "notepad": ["notepad.exe"],
            "calculator": ["calc.exe"],
            "calc": ["calc.exe"],
            "word": ["winword.exe", "microsoft word"],
        }

    def _load_cache(self) -> dict[str, str]:
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self) -> None:
        self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=2), encoding="utf-8")

    def open(self, name: str) -> tuple[bool, str]:
        target = self.resolve(name)
        if not target:
            return False, f"I could not find {name}."
        try:
            if target.startswith("shell:"):
                subprocess.Popen(["explorer.exe", target])
            elif Path(target).exists() and target.lower().endswith((".exe", ".lnk", ".url")):
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(target, shell=True)
            self.cache[name.lower().strip()] = target
            self._save_cache()
            return True, f"Opening {name}."
        except Exception as exc:
            assistant_logger.log_error(f"App launch failed: {name}", "open", exc)
            return False, f"I found {name}, but could not open it."

    def resolve(self, name: str) -> str | None:
        key = name.lower().strip()
        if key in self.cache:
            return self.cache[key]
        for candidate in [name, *self.aliases.get(key, [])]:
            exe = candidate if candidate.lower().endswith(".exe") else f"{candidate}.exe"
            found = shutil.which(exe) or shutil.which(candidate)
            if found:
                return found
        return None


class MusicService:
    supported_extensions = ("*.mp3", "*.wav", "*.flac", "*.m4a", "*.ogg")

    def __init__(self, music_folder: str) -> None:
        self.music_folder = Path(music_folder).expanduser()
        self.playlist: list[Path] = []
        self.current_index = -1
        self.is_playing = False
        self.is_paused = False
        self.total_duration = 0.0
        self.start_offset = 0.0
        self.started_at = 0.0
        self._mixer_ready = False
        self._init_mixer()
        self.refresh()

    def _init_mixer(self) -> None:
        try:
            from pygame import mixer

            if not mixer.get_init():
                mixer.init()
            self.mixer = mixer
            self._mixer_ready = True
        except Exception as exc:
            assistant_logger.log_warning(f"music mixer unavailable: {exc}", "music")

    def refresh(self) -> list[Path]:
        files: list[Path] = []
        if self.music_folder.exists():
            for ext in self.supported_extensions:
                files.extend(Path(p) for p in glob.glob(str(self.music_folder / "**" / ext), recursive=True))
        self.playlist = sorted(files, key=lambda item: item.name.lower())
        if self.playlist and self.current_index == -1:
            self.current_index = 0
        if not self.playlist:
            self.current_index = -1
        return self.playlist

    def tracks(self) -> list[str]:
        return [track.stem for track in self.playlist]

    def play(self, index: int | None = None) -> CommandResult:
        if not self._mixer_ready:
            return CommandResult(False, "Audio engine is not available.", "music", speak=False)
        if index is not None:
            self.current_index = index
        if self.current_index < 0 or self.current_index >= len(self.playlist):
            self.refresh()
        if self.current_index < 0 or self.current_index >= len(self.playlist):
            return CommandResult(False, "No music files found.", "music", speak=False)
        track = self.playlist[self.current_index]
        try:
            self.mixer.music.stop()
            self.mixer.music.load(str(track))
            self.mixer.music.play()
            self.is_playing = True
            self.is_paused = False
            self.start_offset = 0.0
            self.started_at = time.monotonic()
            self.total_duration = self._duration(track)
            return CommandResult(True, f"Playing {track.stem}", "music", speak=False)
        except Exception as exc:
            assistant_logger.log_error(f"Could not play {track}", "music", exc)
            return CommandResult(False, "Could not play this track.", "music", speak=False)

    def pause(self) -> CommandResult:
        if self._mixer_ready and self.is_playing:
            self.start_offset = self.position()
            self.mixer.music.pause()
            self.is_playing = False
            self.is_paused = True
            return CommandResult(True, "Music paused.", "music", speak=False)
        if self._mixer_ready and self.is_paused:
            self.mixer.music.unpause()
            self.started_at = time.monotonic()
            self.is_playing = True
            self.is_paused = False
            return CommandResult(True, "Music resumed.", "music", speak=False)
        return CommandResult(False, "Nothing is playing.", "music", speak=False)

    def stop(self) -> CommandResult:
        if self._mixer_ready:
            self.mixer.music.stop()
        self.is_playing = False
        self.is_paused = False
        self.start_offset = 0.0
        return CommandResult(True, "Music stopped.", "music", speak=False)

    def next(self) -> CommandResult:
        if not self.playlist:
            self.refresh()
        if not self.playlist:
            return CommandResult(False, "No tracks found.", "music", speak=False)
        self.current_index = (self.current_index + 1) % len(self.playlist)
        return self.play()

    def status(self) -> dict[str, Any]:
        path = self.playlist[self.current_index] if 0 <= self.current_index < len(self.playlist) else None
        return {
            "current_index": self.current_index,
            "is_playing": self.is_playing,
            "is_paused": self.is_paused,
            "position": self.position(),
            "duration": self.total_duration,
            "track": path.stem if path else "",
            "path": str(path) if path else "",
        }

    def position(self) -> float:
        if not self._mixer_ready or self.current_index < 0:
            return 0.0
        return self.start_offset + (time.monotonic() - self.started_at) if self.is_playing else self.start_offset

    def seek(self, seconds: float) -> CommandResult:
        if self.current_index < 0 or self.current_index >= len(self.playlist):
            return CommandResult(False, "No track selected.", "music", speak=False)
        seconds = max(0.0, min(seconds, self.total_duration or seconds))
        track = self.playlist[self.current_index]
        try:
            self.mixer.music.stop()
            self.mixer.music.load(str(track))
            self.mixer.music.play(start=seconds)
            self.start_offset = seconds
            self.started_at = time.monotonic()
            self.is_playing = True
            self.is_paused = False
            return CommandResult(True, f"Seeked to {seconds:.0f} seconds.", "music", speak=False)
        except Exception as exc:
            assistant_logger.log_error(f"Could not seek {track}", "music", exc)
            return CommandResult(False, "Could not seek this track.", "music", speak=False)

    def skip(self, delta_seconds: float) -> CommandResult:
        return self.seek(self.position() + delta_seconds)

    def _duration(self, path: Path) -> float:
        try:
            from mutagen import File

            audio = File(path)
            if audio and audio.info:
                return float(audio.info.length)
        except Exception:
            pass
        return 0.0

    def cleanup(self) -> None:
        if self._mixer_ready:
            self.mixer.music.stop()


class ScreenRecorder:
    def __init__(self, config: Any) -> None:
        self.config = config
        self.recording = False
        self.paused = False
        self.output_path: Path | None = None
        self.include_microphone = bool(getattr(config, "screen_record_microphone", True))
        self.include_system_audio = bool(getattr(config, "screen_record_system_audio", True))
        self._fps = int(getattr(config, "screen_record_fps", 18))
        self._process: subprocess.Popen[Any] | None = None
        self._thread: threading.Thread | None = None
        self._writer: Any = None

    def start(self) -> CommandResult:
        if self.recording:
            return CommandResult(False, "Screen recording is already running.", "recording", speak=False)
        folder = Path(getattr(self.config, "recordings_folder", "") or _documents_child("Recordings")).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        self.output_path = folder / f"screen_recording_{datetime.now():%Y-%m-%d_%H-%M-%S}.mp4"
        self.recording = True
        self.paused = False
        if shutil.which("ffmpeg") and self._start_ffmpeg():
            return CommandResult(True, f"Recording started with audio: {self.output_path}", "recording", speak=False)
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()
        return CommandResult(True, f"Recording started without audio fallback: {self.output_path}", "recording", speak=False)

    def pause(self) -> CommandResult:
        if not self.recording:
            return CommandResult(False, "No recording is running.", "recording", speak=False)
        self.paused = not self.paused
        if self._process and self._process.stdin:
            try:
                self._process.stdin.write(b"p")
                self._process.stdin.flush()
            except Exception:
                pass
        return CommandResult(True, "Recording paused." if self.paused else "Recording resumed.", "recording", speak=False)

    def resume(self) -> CommandResult:
        if self.paused:
            return self.pause()
        return CommandResult(True, "Recording is already running.", "recording", speak=False)

    def stop(self) -> CommandResult:
        if not self.recording:
            return CommandResult(False, "No recording is running.", "recording", speak=False)
        self.recording = False
        if self._process:
            try:
                self._process.communicate(input=b"q", timeout=6)
            except Exception:
                self._process.terminate()
            self._process = None
        if self._thread:
            self._thread.join(timeout=3)
        path = self.output_path
        self.output_path = None
        return CommandResult(True, f"Recording saved: {path}", "recording", speak=False)

    def set_audio_sources(self, microphone: bool | None = None, system_audio: bool | None = None) -> CommandResult:
        if microphone is not None:
            self.include_microphone = microphone
            self.config.screen_record_microphone = microphone
        if system_audio is not None:
            self.include_system_audio = system_audio
            self.config.screen_record_system_audio = system_audio
        try:
            self.config.save()
        except Exception:
            pass
        mic = "on" if self.include_microphone else "off"
        system = "on" if self.include_system_audio else "off"
        return CommandResult(True, f"Recording audio: microphone {mic}, background {system}.", "recording", speak=False)

    def _start_ffmpeg(self) -> bool:
        assert self.output_path is not None
        command = [
            "ffmpeg",
            "-y",
            "-f",
            "gdigrab",
            "-draw_mouse",
            "1",
            "-framerate",
            str(self._fps),
            "-i",
            "desktop",
        ]
        devices = self._dshow_audio_devices()
        audio_inputs: list[str] = []
        if self.include_system_audio:
            configured = getattr(self.config, "screen_record_system_device", "")
            system = configured if configured in devices else self._pick_device(devices, ["virtual", "stereo mix", "what u hear", "cable", "output"])
            if system:
                audio_inputs.append(system)
        if self.include_microphone:
            configured = getattr(self.config, "screen_record_mic_device", "")
            mic = configured if configured in devices else self._pick_device(devices, ["microphone", "mic"])
            if mic:
                audio_inputs.append(mic)
        for device in audio_inputs:
            command.extend(["-f", "dshow", "-i", f"audio={device}"])
        if len(audio_inputs) == 2:
            command.extend(["-filter_complex", "[1:a][2:a]amix=inputs=2:duration=longest[a]", "-map", "0:v", "-map", "[a]"])
        elif len(audio_inputs) == 1:
            command.extend(["-map", "0:v", "-map", "1:a"])
        command.extend(["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(self.output_path)])
        try:
            self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception as exc:
            assistant_logger.log_warning(f"ffmpeg recorder unavailable: {exc}", "recording")
            return False

    def _dshow_audio_devices(self) -> list[str]:
        try:
            result = subprocess.run(
                ["ffmpeg", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                text=True,
                capture_output=True,
                timeout=6,
            )
            devices = re.findall(r'"([^"]+)"\s+\(audio\)', result.stderr)
            return list(dict.fromkeys(devices))
        except Exception:
            return []

    def _pick_device(self, devices: list[str], keywords: list[str]) -> str:
        for keyword in keywords:
            for device in devices:
                if keyword in device.lower():
                    return device
        return ""

    def _capture_loop(self) -> None:
        import cv2
        import numpy as np

        first = pyautogui.screenshot()
        width, height = first.size
        self._writer = cv2.VideoWriter(str(self.output_path), cv2.VideoWriter_fourcc(*"mp4v"), self._fps, (width, height))
        interval = 1.0 / self._fps
        try:
            while self.recording:
                started = time.monotonic()
                if not self.paused:
                    frame = cv2.cvtColor(np.array(pyautogui.screenshot()), cv2.COLOR_RGB2BGR)
                    self._writer.write(frame)
                time.sleep(max(0.001, interval - (time.monotonic() - started)))
        finally:
            if self._writer:
                self._writer.release()


class CommandExecutor:
    def __init__(self, config: Any, database: Any | None = None) -> None:
        self.config = config
        self.database = database
        self.music = MusicService(getattr(config, "music_folder", os.path.expanduser("~/Music")))
        self.recorder = ScreenRecorder(config)
        self.app_resolver = AppResolver(getattr(config, "app_cache_path", "data/app_cache.json"))
        self.commands: list[tuple[str, Callable[[str, str], CommandResult]]] = [
            ("exit", self._exit),
            ("ask_ai", self._ask_ai),
            ("open", self._open),
            ("close", self._close),
            ("screenshot", self._screenshot),
            ("photo", self._photo),
            ("recording", self._recording),
            ("search", self._search),
            ("timer", self._timer),
            ("music", self._music),
            ("battery", self._battery),
            ("system", self._system),
            ("keyboard", self._keyboard),
            ("power", self._power),
            ("modes", self._modes),
        ]

    def execute(self, command: str, lang: str = "en") -> CommandResult:
        started = time.perf_counter()
        normalized = self._normalize(command)
        try:
            learned = self.database.get_learned_command(normalized) if self.database else None
            if learned:
                normalized = learned
            result = CommandResult(False, f"I do not know this command yet. Teach me with: learn {command} => open chrome", "unknown", speak=False)
            for _, handler in self.commands:
                result = handler(normalized, lang)
                if result.command_type != "unknown":
                    break
        except Exception as exc:
            assistant_logger.log_error(f"Command failed: {command}", "command", exc)
            result = CommandResult(False, "Command failed. Check logs for details.", "error")
        elapsed = time.perf_counter() - started
        assistant_logger.log_command(command, "success" if result.success else "failed", result.message)
        if self.database:
            self.database.log_command(command, result.command_type, elapsed, result.success)
        return result

    def _normalize(self, command: str) -> str:
        return re.sub(r"\s+", " ", command.translate(PERSIAN_DIGITS).strip().lower())

    def _unknown(self) -> CommandResult:
        return CommandResult(False, "", "unknown")

    def _exit(self, command: str, lang: str) -> CommandResult:
        if command in {"exit", "quit", "close assistant", "خروج", "بسه"}:
            return CommandResult(True, "Goodbye.", "app", action="exit")
        return self._unknown()

    def _ask_ai(self, command: str, lang: str) -> CommandResult:
        for prefix in ["ask ai question ", "ask ai ", "ask chatgpt ", "chatgpt "]:
            if command.startswith(prefix):
                question = command[len(prefix):].strip()
                if question:
                    return CommandResult(True, "Asking AI...", "ask_ai", speak=False, action=f"ask_ai:{question}")
        return self._unknown()

    def _open(self, command: str, lang: str) -> CommandResult:
        if not command.startswith("open "):
            return self._unknown()
        success, message = self.app_resolver.open(command[5:].strip())
        return CommandResult(success, message, "open")

    def _close(self, command: str, lang: str) -> CommandResult:
        if not command.startswith("close "):
            return self._unknown()
        target = command[6:].strip()
        closed = 0
        for process in psutil.process_iter(["name"]):
            name = (process.info.get("name") or "").lower()
            if target in name:
                process.terminate()
                closed += 1
        return CommandResult(bool(closed), f"Closed {closed} process(es)." if closed else f"I could not find {target}.", "close")

    def _screenshot(self, command: str, lang: str) -> CommandResult:
        if not any(token in command for token in ["screenshot", "screen shot", "اسکرین شات"]):
            return self._unknown()
        folder = Path(getattr(self.config, "screenshots_folder", "") or _documents_child("Screenshots")).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"screenshot_{datetime.now():%Y-%m-%d_%H-%M-%S}.png"
        pyautogui.screenshot().save(path)
        return CommandResult(True, f"Screenshot saved: {path}", "screenshot", speak=False)

    def _photo(self, command: str, lang: str) -> CommandResult:
        if not any(token in command for token in ["take photo", "take picture", "photo", "picture"]):
            return self._unknown()
        return CommandResult(False, "Camera capture is not available in this build.", "camera")

    def _recording(self, command: str, lang: str) -> CommandResult:
        if "screen recording" not in command and "record screen" not in command:
            return self._unknown()
        if command.startswith(("start ", "record ")):
            return self.recorder.start()
        if command.startswith("pause "):
            return self.recorder.pause()
        if command.startswith(("resume ", "continue ")):
            return self.recorder.resume()
        if command.startswith("stop "):
            return self.recorder.stop()
        return self._unknown()

    def _search(self, command: str, lang: str) -> CommandResult:
        if not (command.startswith("search ") or command.startswith("google ")):
            return self._unknown()
        query = command.split(" ", 1)[1].strip()
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")
        return CommandResult(True, f"Searching for {query}.", "search")

    def _timer(self, command: str, lang: str) -> CommandResult:
        if "timer" not in command and "تایمر" not in command:
            return self._unknown()
        match = re.search(r"(\d+)\s*(seconds?|secs?|s|minutes?|mins?|m|ثانیه|دقیقه)", command)
        if not match:
            return CommandResult(False, "Tell me the timer duration.", "timer")
        amount = int(match.group(1))
        seconds = amount * 60 if match.group(2).startswith(("m", "د")) else amount
        return CommandResult(True, f"Timer set for {amount} {match.group(2)}.", "timer", action=f"timer:{seconds}")

    def _music(self, command: str, lang: str) -> CommandResult:
        if "music" not in command and "موزیک" not in command:
            return self._unknown()
        if "pause" in command:
            return self.music.pause()
        if "stop" in command:
            return self.music.stop()
        if "next" in command or "بعدی" in command:
            return self.music.next()
        if "refresh" in command or "reload" in command:
            return CommandResult(True, f"Loaded {len(self.music.refresh())} tracks.", "music", speak=False)
        if "play" in command or "پخش" in command:
            return self.music.play()
        return self._unknown()

    def _battery(self, command: str, lang: str) -> CommandResult:
        if "battery" not in command and "باتری" not in command:
            return self._unknown()
        battery = psutil.sensors_battery()
        if not battery:
            return CommandResult(True, "No battery detected. The system is plugged in.", "system")
        plugged = "charging" if battery.power_plugged else "not charging"
        return CommandResult(True, f"Battery is {battery.percent:.0f} percent and {plugged}.", "system")

    def _system(self, command: str, lang: str) -> CommandResult:
        if command not in {"system", "system status", "status", "وضعیت سیستم"}:
            return self._unknown()
        return CommandResult(True, f"CPU {psutil.cpu_percent(interval=0.2):.0f} percent. RAM {psutil.virtual_memory().percent:.0f} percent.", "system")

    def _keyboard(self, command: str, lang: str) -> CommandResult:
        if command.startswith("type text "):
            pyautogui.write(command[10:], interval=0.01)
            return CommandResult(True, "Typed.", "keyboard")
        if command.startswith("type "):
            pyautogui.write(command[5:], interval=0.01)
            return CommandResult(True, "Typed.", "keyboard")
        repeat = re.match(r"repeat\s+(\d+)\s+times?\s+(.+)", command)
        if repeat:
            count = max(1, min(50, int(repeat.group(1))))
            for _ in range(count):
                pyautogui.write(repeat.group(2), interval=0.01)
            return CommandResult(True, f"Repeated {count} times.", "keyboard")
        return self._unknown()

    def _power(self, command: str, lang: str) -> CommandResult:
        if command in {"lock system", "lock computer", "قفل سیستم"}:
            subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
            return CommandResult(True, "System locked.", "power")
        return self._unknown()

    def _modes(self, command: str, lang: str) -> CommandResult:
        if command in {"silent mode", "quiet mode", "حالت بیصدا"}:
            self.config.silent_mode = True
            self.config.save()
            return CommandResult(True, "Silent mode enabled.", "mode", speak=False)
        if command in {"voice mode", "talk mode", "حالت صدا"}:
            self.config.silent_mode = False
            self.config.save()
            return CommandResult(True, "Voice mode enabled.", "mode")
        if command == "track my time":
            return CommandResult(True, "Opening activity report.", "tracking", speak=False, action="show_tracking")
        if command in {"remote mode", "phone remote", "start remote", "ریموت با گوشی"}:
            return CommandResult(True, "Starting phone remote.", "remote", speak=False, action="start_remote")
        if command.startswith("translate selected") or command in {"translate to persian", "ترجمه کن فارسی"}:
            try:
                import pyperclip

                pyautogui.hotkey("ctrl", "c")
                time.sleep(0.2)
                text = pyperclip.paste().strip()
                if not text:
                    return CommandResult(False, "No selected text found.", "translate")
                return CommandResult(True, "Translating selected text...", "translate", speak=False, action=f"translate:{text}")
            except Exception as exc:
                assistant_logger.log_error("Selected text translation failed", "translate", exc)
                return CommandResult(False, "Could not read selected text.", "translate")
        learn = re.match(r"learn\s+(.+?)\s*=>\s*(.+)", command)
        if learn and self.database:
            self.database.learn_command(learn.group(1), learn.group(2))
            return CommandResult(True, f"Learned: {learn.group(1)} => {learn.group(2)}", "learning")
        if "microphone off" in command or "disable microphone" in command:
            return self.recorder.set_audio_sources(microphone=False)
        if "microphone on" in command or "enable microphone" in command:
            return self.recorder.set_audio_sources(microphone=True)
        if "background audio off" in command or "system audio off" in command:
            return self.recorder.set_audio_sources(system_audio=False)
        if "background audio on" in command or "system audio on" in command:
            return self.recorder.set_audio_sources(system_audio=True)
        return self._unknown()

    def cleanup(self) -> None:
        if self.recorder.recording:
            self.recorder.stop()
        self.music.cleanup()
