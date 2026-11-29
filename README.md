<div align="center">

# 🎙️ Astra Voice Console

**A voice-controlled desktop assistant for Windows.**
Talk to your PC in English or Persian: open apps, record your screen, play music, set timers, search the web and chat with an AI, all from a sleek slide-out panel.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![UI](https://img.shields.io/badge/UI-PyQt6-41CD52?logo=qt&logoColor=white)
![Speech](https://img.shields.io/badge/Speech-Google%20%7C%20Vosk-orange)
![TTS](https://img.shields.io/badge/TTS-Edge%20TTS-5E5CE6)

[English](README.md) · [فارسی](README.fa.md)

</div>

---

## ✨ Features

| | |
|---|---|
| 🗣️ **Voice + text control** | Press one key and speak, or just type commands in the panel |
| 🌍 **Bilingual** | English and Persian recognition and replies (`en` / `fa`) |
| 🪟 **Slide-out side panel** | Lives on the right edge of your screen and slides in when you move the mouse there |
| 🚀 **App launcher** | `open chrome`, `open vscode`, `open notepad`, and anything in your `PATH` |
| 🎬 **Screen recording** | Start, pause, resume and stop. Saves MP4, with mic and system audio when ffmpeg is installed |
| 📸 **Screenshots** | One command, saved to your Documents folder |
| 🎵 **Music player** | Plays `mp3 / wav / flac / m4a / ogg` with cover art, seek bar and skip buttons |
| ⏱️ **Timers** | `set timer for 5 minutes`, with a spoken alert when it ends |
| 🤖 **Built-in AI chat** | Ask questions through OpenRouter and read answers right in the panel |
| 🌐 **Translate selection** | Select any text, say one command, get a Persian translation |
| 🧠 **Teachable** | Add your own phrases with `learn <phrase> => <command>` |
| 🔇 **Auto audio ducking** | Music volume lowers while the mic is listening |
| 📱 **Phone remote** | Send commands from your phone over local Wi-Fi |
| 📊 **Usage tracking** | See how much time you spend in each app |

---

## 📋 Requirements

- 🪟 Windows 10 or 11
- 🐍 Python **3.10+**
- 🎤 A microphone
- 🌐 Internet for Google speech recognition, Edge TTS and the AI chat
- 🎞️ *(Optional)* [ffmpeg](https://ffmpeg.org/) in your `PATH` for screen recording with audio

---

## 🚀 Quick start

```powershell
git clone https://github.com/armanpourheydari/Astra-Voice-Assistant-
cd Astra-Voice-Assistant-

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

> 💡 If `PyAudio` fails to install, use a prebuilt wheel for your Python version, or run `conda install -c anaconda pyaudio`.

### 🤖 Enable the AI chat

Get an API key from [OpenRouter](https://openrouter.ai/) and set it as an environment variable (recommended, so the key never ends up in Git):

```powershell
setx OPENROUTER_API_KEY "your-key-here"
```

Restart the terminal, then run the app. The default model is `deepseek/deepseek-chat:free`.

### 📴 Offline speech recognition (optional)

Set `"speech_engine": "vosk"` in `config.json` and download the models into:

```text
data/vosk_models/vosk-model-small-en-us-0.15
data/vosk_models/vosk-model-small-fa-0.4
```

If a model is missing or returns nothing, Astra falls back to Google automatically.

---

## 🎮 How to use

1. ▶️ Run `python main.py`. A thin bar appears on the right edge of your screen.
2. 🖱️ Move your mouse to the right edge and the panel slides out.
3. 🎤 Press the **Pause** key (or click the mic button) **once** and speak your command.
4. ✅ Astra recognizes it, runs it and replies. You can also just type commands in the panel.

Good to know:

- 🕓 Listening is one-shot: it stops after you pause, or after about 4 seconds of silence.
- 🔔 The wake word (`hey assistant`) is checked only after listening has started. It is not an always-on hotword.
- ➖ The `-` / `x` button slides the panel back to the edge. Say `exit` to quit completely.

---

## 🗣️ Commands

Commands are in English. Some also have Persian equivalents.

### 🚀 Apps
| Command | What it does |
|---|---|
| `open chrome` | Launch an app |
| `close chrome` | Close every process whose name contains `chrome` |

Built-in names: `chrome`, `edge`, `vscode` / `code`, `terminal`, `cmd`, `notepad`, `calculator` / `calc`, `word`. Anything else works if it is in your `PATH`. Found apps are cached in `data/app_cache.json`.

### 🤖 AI
```text
ask ai explain this code
ask chatgpt write a python script
chatgpt summarize this topic
translate selected          # select text anywhere first
```

### 📸 Screenshots and recording
```text
screenshot
start screen recording
pause screen recording
resume screen recording
stop screen recording
microphone off / microphone on
system audio off / system audio on
```
Files go to `Documents\Astra Voice Console\Screenshots` and `...\Recordings`.

### 🎵 Music
```text
play music
pause music          # say it again to resume
stop music
next music
refresh music        # rescan the music folder
```

### ⏱️ Timer, search, system
```text
set timer for 30 seconds
set timer for 5 minutes
search python tutorial
system status            # CPU and RAM
battery status
lock system
```

### ⌨️ Typing
```text
type hello world
repeat 3 times hello     # up to 50 repeats
```

### 🧩 Modes and extras
| Command | What it does |
|---|---|
| `silent mode` / `voice mode` | Mute or unmute Astra's voice |
| `track my time` | Open the app-usage report |
| `remote mode` | Start the phone remote |
| `learn open my editor => open code` | Teach a custom phrase |
| `exit` / `quit` / `خروج` | Quit |

---

## ⚙️ Configuration

All settings live in `config.json`, created automatically on first run.

| Key | Default | Description |
|---|---|---|
| `activation_key` | `pause` | Key that starts listening |
| `default_language` | `en` | First language tried (`en` or `fa`) |
| `speech_engine` | `google` | `google` (online) or `vosk` (offline) |
| `mic_device_index` | `null` | Microphone index, `null` = system default |
| `wake_word_enabled` / `wake_word` | `false` / `hey assistant` | Wake word check |
| `tts_voice_en` / `tts_voice_fa` | `en-US-AvaMultilingualNeural` / `fa-IR-DilaraNeural` | Voices |
| `tts_rate` / `tts_pitch` | `+0%` / `+0Hz` | Speech speed and pitch |
| `silent_mode` | `false` | Text-only replies |
| `audio_ducking_volume` | `0.28` | Max music volume while listening |
| `music_folder` | `C:\Users\Arman\Music` | ⚠️ Change this to your own music folder |
| `screenshots_folder` / `recordings_folder` | empty | Empty = `Documents\Astra Voice Console\...` |
| `screen_record_fps` | `18` | Recording frame rate |
| `screen_record_microphone` / `screen_record_system_audio` | `true` / `true` | Audio sources for recording |
| `openrouter_model` | `deepseek/deepseek-chat:free` | AI model |
| `ai_url` | `https://chatgpt.com/` | AI site opened in the panel |
| `log_retention_days` / `log_max_lines` | `30` / `1000` | Automatic log cleanup |

---

## 🗂️ Project structure

```text
├── main.py                # App entry point, command dispatch, phone remote
├── command_executor.py    # Command parsing, app launcher, music, screen recorder
├── voice_listener.py      # Microphone input, Google / Vosk recognition, cache
├── voice_tts.py           # Edge TTS → gTTS → Windows SAPI fallback
├── ai_chat.py             # OpenRouter chat client
├── app_config.py          # Typed config loader for config.json
├── database.py            # SQLite: chat history, stats, learned commands
├── logger.py              # Rotating logs with automatic cleanup
├── gui/                   # PyQt6 main window and tray icon
├── config.json            # Settings
└── requirements.txt
```

Runtime files: `logs/` (assistant, conversations, commands, errors, audio), `data/assistant.db`, `data/app_cache.json`, `temp/tts_cache/`.

---

## 🔐 Security notes

- 🔑 **Never commit your API key.** Keep `openrouter_api_key` empty in `config.json` and use the `OPENROUTER_API_KEY` environment variable. If a key was ever pushed, revoke it and create a new one.
- 📱 The phone remote (`http://<your-ip>:5055`) has **no password** and listens on your whole local network. Use it only on a trusted network, and only when you need it.
- ⌨️ `type` writes into whatever window has focus, so make sure it is the right one.

Add these to your `.gitignore`:

```gitignore
config.json
logs/
data/
temp/
fast_voice_cache.json
.venv/
__pycache__/
```

---

## 🛠️ Troubleshooting

<details>
<summary>🎤 Astra doesn't hear me</summary>

- Check Windows `Settings > Privacy & security > Microphone`.
- Set your mic as the default recording device.
- List devices and put the right index in `mic_device_index`:
  ```powershell
  python -c "import speech_recognition as sr; print(sr.Microphone.list_microphone_names())"
  ```
- Look at `logs/audio.log` and `logs/errors.log`.
</details>

<details>
<summary>🗯️ It misrecognizes what I say</summary>

- Speak clearly and reduce background noise.
- Set `default_language` to `fa` if you speak Persian.
- Google recognition needs internet. Use Vosk for offline use.
- Delete `fast_voice_cache.json` if a bad result got cached.
</details>

<details>
<summary>🔊 Edge TTS error (403)</summary>

Run `pip install -U edge-tts`. If it still fails, Astra falls back to gTTS and then to Windows SAPI automatically.
</details>

<details>
<summary>🎬 Recording has no sound</summary>

Install ffmpeg, make sure `ffmpeg -version` works, and set the exact device names in `screen_record_system_device` / `screen_record_mic_device`. Without ffmpeg, recording still works but without audio.
</details>

---

## ⚠️ Known limitations

- 📷 Camera photo capture (`take photo`) is not available in this build.
- 🎯 The wake word is not always-on.
- 🪟 Windows only.

---

## 🤝 Contributing

Issues and pull requests are welcome. If something breaks, attach `logs/errors.log` (after removing anything personal) when you open an issue.

<div align="center">

Made with ❤️ and a lot of "hey assistant"

</div>
