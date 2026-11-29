from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import requests


@dataclass(slots=True)
class ChatResponse:
    text: str
    confidence: float = 0.5


class LocalChatBrain:
    def respond(self, message: str, lang: str = "en") -> ChatResponse:
        text = message.strip().lower()
        if not text:
            return ChatResponse("I am here.", 0.2)
        if any(word in text for word in ["hello", "hi", "hey", "سلام"]):
            return ChatResponse("Hi. I am ready for commands.", 0.8)
        if any(word in text for word in ["who are you", "چی هستی", "کی هستی"]):
            return ChatResponse("I am Astra, your local desktop voice console.", 0.8)
        return ChatResponse("I can handle desktop commands, reminders, music, search, screenshots, and typing.", 0.4)


class OpenRouterChat:
    def __init__(self, config: Any, database: Any | None = None) -> None:
        self.config = config
        self.database = database
        self.session_id = "openrouter_main"
        self.api_key = os.environ.get("OPENROUTER_API_KEY") or getattr(config, "openrouter_api_key", "")
        self.model = getattr(config, "openrouter_model", "deepseek/deepseek-chat:free")
        self.timeout = float(getattr(config, "openrouter_timeout", 45.0))

    def ask(self, prompt: str) -> ChatResponse:
        if not self.api_key:
            return ChatResponse("OpenRouter API key is not configured.", 0.0)

        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are Astra's in-app AI assistant. Answer clearly and keep useful "
                    "Markdown formatting for code blocks, tables, lists, and quotes. "
                    "Remember prior conversation context when it helps."
                ),
            }
        ]
        if self.database:
            for item in self.database.get_chat_history(self.session_id, limit=16):
                messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": prompt})

        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost/astra-voice-console",
                "X-Title": "Astra Voice Console",
            },
            json={"model": self.model, "messages": messages, "temperature": 0.35},
            timeout=self.timeout,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"].strip()
        if self.database:
            self.database.add_chat_message(self.session_id, "user", prompt)
            self.database.add_chat_message(self.session_id, "assistant", text)
        return ChatResponse(text or "No answer returned.", 0.9)
