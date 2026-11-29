from __future__ import annotations

import socket
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import psutil
from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication

from ai_chat import OpenRouterChat
from app_config import AssistantConfig
from command_executor import CommandExecutor, CommandResult
from database import Database
from gui.main_window import MainWindow, SystemTrayIcon
from logger import assistant_logger
from voice_listener import VoiceListener
from voice_tts import VoiceTTS


class AssistantBridge(QObject):
    chat_message = pyqtSignal(str, str)
    ai_response = pyqtSignal(str, str)
    status_changed = pyqtSignal(str)
    playlist_changed = pyqtSignal()
    stats_changed = pyqtSignal()
    activity_changed = pyqtSignal()


class ActivityTracker:
    FRIENDLY_NAMES = {
        "code.exe": "VS Code",
        "opera.exe": "Opera",
        "chrome.exe": "Google Chrome",
        "msedge.exe": "Microsoft Edge",
        "python.exe": "Astra",
        "pythonw.exe": "Astra",
        "windowsterminal.exe": "Windows Terminal",
        "cmd.exe": "Command Prompt",
        "powershell.exe": "PowerShell",
        "explorer.exe": "File Explorer",
        "claude.exe": "Claude",
    }

    def __init__(self) -> None:
        self.data: dict[str, float] = defaultdict(float)
        self.current_app = "System"
        self._last_tick = time.monotonic()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            now = time.monotonic()
            self.data[self.current_app] += max(0.0, now - self._last_tick)
            self._last_tick = now
            self.current_app = self._active_app_name()
            time.sleep(3)

    def _active_app_name(self) -> str:
        try:
            import win32gui
            import win32process

            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return "System"
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            process_name = psutil.Process(pid).name().lower()
            return self.FRIENDLY_NAMES.get(process_name, Path(process_name).stem.title())
        except Exception:
            return "System"

    def summary(self) -> list[tuple[str, float]]:
        return [(name, seconds) for name, seconds in sorted(self.data.items(), key=lambda item: item[1], reverse=True) if seconds >= 1]

    def total_seconds(self) -> float:
        return sum(self.data.values())

    def stop(self) -> None:
        self._running = False


class RemoteControlServer:
    def __init__(self, assistant: "Assistant") -> None:
        self.assistant = assistant
        self._thread: threading.Thread | None = None
        self.url = f"http://{self._local_ip()}:5055"

    def _local_ip(self) -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                return sock.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    def start(self) -> str:
        if self._thread and self._thread.is_alive():
            return self.url

        def run() -> None:
            from flask import Flask, request

            app = Flask("astra_remote")

            @app.get("/")
            def index() -> str:
                return """
                <html><head><meta name="viewport" content="width=device-width, initial-scale=1">
                <style>body{font-family:Segoe UI,sans-serif;background:#101315;color:#eef7f5;padding:18px}
                textarea{width:100%;height:130px;background:#171a1d;color:#fff;border:1px solid #50ddc4;border-radius:8px;padding:10px}
                button{width:100%;margin-top:10px;padding:13px;border-radius:8px;border:0;background:#50ddc4;color:#06100e;font-weight:700}</style></head>
                <body><h2>Astra Remote</h2><form method="post" action="/command">
                <textarea name="command" placeholder="Type a command..."></textarea><button>Send</button></form></body></html>
                """

            @app.post("/command")
            def command() -> str:
                text = request.form.get("command", "").strip()
                if text:
                    self.assistant.process_command(text, "en")
                return "<body style='font-family:Segoe UI;background:#101315;color:#eef7f5;padding:18px'>Sent.<br><a style='color:#50ddc4' href='/'>Back</a></body>"

            app.run(host="0.0.0.0", port=5055, debug=False, use_reloader=False)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        return self.url


class AudioDucker:
    def __init__(self, assistant: "Assistant") -> None:
        self.assistant = assistant
        self._music_volume = None
        self._active = False

    def duck(self) -> None:
        if self._active:
            return
        self._active = True
        try:
            mixer = self.assistant.executor.music.mixer
            self._music_volume = mixer.music.get_volume()
            mixer.music.set_volume(min(self._music_volume, self.assistant.config.audio_ducking_volume))
        except Exception:
            pass

    def restore(self) -> None:
        if not self._active:
            return
        self._active = False
        if self._music_volume is not None:
            try:
                self.assistant.executor.music.mixer.music.set_volume(self._music_volume)
            except Exception:
                pass
        self._music_volume = None


class Assistant:
    def __init__(self) -> None:
        self.config = AssistantConfig.load()
        assistant_logger.maintenance(self.config.log_max_lines, self.config.log_retention_days)
        self.app = QApplication(sys.argv)
        app_font = self.app.font()
        if app_font.pointSize() <= 0:
            app_font.setPointSize(10)
            self.app.setFont(app_font)
        self.app.setQuitOnLastWindowClosed(False)
        self.bridge = AssistantBridge()

        self.db = Database()
        self.tts = VoiceTTS(self.config)
        self.executor = CommandExecutor(self.config, self.db)
        self.ai = OpenRouterChat(self.config, self.db)
        self.listener = VoiceListener(self.config)
        self.listener.set_callback(self.on_voice_command)
        self.listener.set_wake_word_callback(self.on_wake_word)
        self.listener.set_finished_callback(self.on_listening_finished)
        self.audio_ducker = AudioDucker(self)
        self.activity_tracker = ActivityTracker()
        self.remote_server = RemoteControlServer(self)

        self.main_window = MainWindow(self)
        self.main_window.command_submitted.connect(lambda command: self.process_command(command, "en"))
        self.main_window.voice_requested.connect(self.start_voice_input)
        self.main_window.app_exit_requested.connect(self.close_app)

        self.tray_icon = SystemTrayIcon(self.main_window)
        self.tray_icon.show()
        self._keyboard_listener = None
        self._start_keyboard_listener()

        self.bridge.chat_message.emit("System", f"Astra is ready. Press {self.config.activation_key} or click Mic.")
        self.bridge.status_changed.emit("ready")
        assistant_logger.log_info("Assistant initialized", "startup")

    def _start_keyboard_listener(self) -> None:
        try:
            from pynput import keyboard

            def on_press(key: object) -> None:
                name = getattr(key, "name", "") or str(key).replace("Key.", "")
                if name.lower() == self.config.activation_key.lower():
                    self.start_voice_input()

            self._keyboard_listener = keyboard.Listener(on_press=on_press)
            self._keyboard_listener.daemon = True
            self._keyboard_listener.start()
        except Exception as exc:
            assistant_logger.log_error("Keyboard listener failed", "input", exc)

    def start_voice_input(self) -> None:
        if self.listener.start_listening():
            self.audio_ducker.duck()
            self.bridge.status_changed.emit("listening")
            self.bridge.chat_message.emit("System", "Listening...")
            return
        reason = getattr(self.listener, "last_reject_reason", "")
        message = "Already listening..." if reason == "busy" else "Microphone is unavailable."
        self.bridge.chat_message.emit("System", message)

    def on_wake_word(self) -> None:
        self.bridge.chat_message.emit("System", "Wake word detected.")
        if not self.config.silent_mode:
            self.tts.speak("Yes?", "en")
        self.start_voice_input()

    def on_voice_command(self, command: str, lang: str) -> None:
        self.bridge.chat_message.emit("Voice", command)
        self.bridge.status_changed.emit("processing")
        self.process_command(command, lang)

    def on_listening_finished(self) -> None:
        self.audio_ducker.restore()
        self.bridge.status_changed.emit("ready")

    def process_command(self, command: str, lang: str = "en") -> CommandResult:
        result = self.executor.execute(command, lang)
        self._handle_result(result, lang)
        self.bridge.stats_changed.emit()
        self.bridge.activity_changed.emit()
        return result

    def _handle_result(self, result: CommandResult, lang: str) -> None:
        self.bridge.chat_message.emit("Astra", result.message)
        if result.speak and not self.config.silent_mode:
            self.tts.speak(result.message, lang if lang in {"en", "fa"} else "en")
        if result.action:
            self._dispatch_action(result.action)
        self.bridge.status_changed.emit("ready")

    def _dispatch_action(self, action: str) -> None:
        if action == "exit":
            QTimer.singleShot(350, self.close_app)
            return
        if action.startswith("timer:"):
            threading.Thread(target=self._timer_worker, args=(int(action.split(":", 1)[1]),), daemon=True).start()
            return
        if action.startswith("ask_ai:"):
            prompt = action.split(":", 1)[1]
            self.main_window.show_ai_panel(prompt)
            threading.Thread(target=self._ai_worker, args=(prompt,), daemon=True).start()
            return
        if action.startswith("translate:"):
            text = action.split(":", 1)[1]
            prompt = f"Translate this text to Persian and keep it natural:\n\n{text}"
            self.main_window.show_ai_panel(prompt)
            threading.Thread(target=self._ai_worker, args=(prompt,), daemon=True).start()
            return
        if action == "show_tracking":
            self.main_window.show_tracking_panel()
            return
        if action == "start_remote":
            self.bridge.chat_message.emit("Remote", f"Phone remote is running at {self.remote_server.start()}")

    def _ai_worker(self, prompt: str) -> None:
        try:
            response = self.ai.ask(prompt)
            self.bridge.ai_response.emit(prompt, response.text)
        except Exception as exc:
            assistant_logger.log_error("OpenRouter request failed", "ask_ai", exc)
            self.bridge.ai_response.emit(prompt, f"AI request failed: {exc}")

    def _timer_worker(self, seconds: int) -> None:
        time.sleep(seconds)
        self.bridge.chat_message.emit("Timer", "Time is up.")
        if not self.config.silent_mode:
            self.tts.speak("Time is up.", "en")

    def close_app(self) -> None:
        try:
            if self._keyboard_listener:
                self._keyboard_listener.stop()
        except Exception:
            pass
        self.activity_tracker.stop()
        self.listener.cleanup()
        self.executor.cleanup()
        self.tts.cleanup()
        self.tray_icon.hide()
        self.app.quit()

    def run(self) -> int:
        self.main_window.show()
        return self.app.exec()


def main() -> int:
    return Assistant().run()


if __name__ == "__main__":
    raise SystemExit(main())
