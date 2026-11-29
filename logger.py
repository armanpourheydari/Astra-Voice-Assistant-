from __future__ import annotations

import logging
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path


class AssistantLogger:
    def __init__(self, log_dir: str = "logs", level: str = "INFO") -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.level = getattr(logging, level.upper(), logging.INFO)
        self.main_logger = self._logger("assistant", "assistant.log", self.level)
        self.command_logger = self._logger("commands", "commands.log", logging.INFO)
        self.conversation_logger = self._logger("conversations", "conversations.log", logging.INFO)
        self.error_logger = self._logger("errors", "errors.log", logging.ERROR)
        self.audio_logger = self._logger("audio", "audio.log", logging.INFO)
        self.maintenance()

    def _logger(self, name: str, filename: str, level: int) -> logging.Logger:
        logger = logging.getLogger(name)
        logger.setLevel(level)
        logger.propagate = False
        if logger.handlers:
            return logger

        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler = RotatingFileHandler(
            self.log_dir / filename,
            maxBytes=512 * 1024,
            backupCount=2,
            encoding="utf-8",
        )
        handler.setFormatter(formatter)
        handler.setLevel(level)
        logger.addHandler(handler)
        return logger

    def log_info(self, message: str, category: str = "app") -> None:
        self.main_logger.info("[%s] %s", category, message)

    def log_warning(self, message: str, category: str = "app") -> None:
        self.main_logger.warning("[%s] %s", category, message)

    def log_error(self, message: str, category: str = "app", exception: Exception | None = None) -> None:
        if exception:
            self.error_logger.exception("[%s] %s", category, message)
        else:
            self.error_logger.error("[%s] %s", category, message)

    def log_voice_input(self, text: str, lang: str, source: str = "voice") -> None:
        self.conversation_logger.info("INPUT [%s][%s]: %s", source, lang, text)

    def log_response(self, text: str, response_type: str = "tts") -> None:
        self.conversation_logger.info("OUTPUT [%s]: %s", response_type, text)

    def log_command(self, command: str, status: str, message: str = "") -> None:
        self.command_logger.info("%s | %s | %s", status.upper(), command, message)

    def log_audio_event(self, event: str, details: str = "") -> None:
        self.audio_logger.info("%s | %s", event, details)

    def maintenance(self, max_lines: int = 1000, retention_days: int = 30) -> None:
        cutoff = datetime.now() - timedelta(days=retention_days)
        for path in self.log_dir.glob("*.log*"):
            try:
                if datetime.fromtimestamp(path.stat().st_mtime) < cutoff:
                    path.unlink(missing_ok=True)
                    continue
                if path.suffix == ".log":
                    self._trim_file(path, max_lines)
            except Exception:
                continue

    def _trim_file(self, path: Path, max_lines: int) -> None:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if len(lines) <= max_lines:
            return
        path.write_text("\n".join(lines[-max_lines:]) + "\n", encoding="utf-8")

    def get_recent_logs(self, log_type: str = "assistant", lines: int = 80) -> list[str]:
        files = {
            "assistant": "assistant.log",
            "commands": "commands.log",
            "conversations": "conversations.log",
            "errors": "errors.log",
            "audio": "audio.log",
        }
        path = self.log_dir / files.get(log_type, "assistant.log")
        if not path.exists():
            return []
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]

    def get_log_stats(self) -> dict[str, dict[str, int | float]]:
        stats: dict[str, dict[str, int | float]] = {}
        for path in self.log_dir.glob("*.log"):
            content = path.read_text(encoding="utf-8", errors="replace")
            stats[path.name] = {
                "lines": len(content.splitlines()),
                "size_kb": round(path.stat().st_size / 1024, 2),
            }
        return stats

    def shutdown(self) -> None:
        for name in ["assistant", "commands", "conversations", "errors", "audio"]:
            logger = logging.getLogger(name)
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)


assistant_logger = AssistantLogger()
