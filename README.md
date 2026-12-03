# BIT — Personal Windows 11 AI Desktop Assistant

**BIT** is a modular, privacy-conscious personal desktop AI assistant built for **Windows 11** in Python 3.11+. It combines always-listening `"Hey BIT"` voice interaction, a Hybrid AI Brain (Cloud OpenAI + Local Ollama), safe Windows 11 desktop control, Playwright browser automation, persistent SQLite memory, and a futuristic PySide6 desktop GUI.

---

## Key Capabilities

- **Voice Interaction (`"Hey BIT"`)**:
  - Continuous wake-word detection (`openWakeWord` with custom ONNX model or built-in local `Faster-Whisper` phrase spotting for `"Hey BIT"`).
  - Speech-to-text via `Faster-Whisper`.
  - Natural speech output via `pyttsx3` (Windows SAPI5) or `Piper` TTS with immediate **barge-in interruption**.
  - Visible microphone activity indicator, live audio level bar, mute toggle, push-to-talk, and emergency stop.
- **Hybrid AI Brain**:
  - Routes private or simple local commands to **Ollama** and complex reasoning tasks to **OpenAI** (when configured).
  - Graceful automatic failover between providers, plus a deterministic offline fallback parser for core commands.
  - API keys loaded exclusively from environment variables (`.env`) and automatically redacted from logs.
- **Windows 11 Desktop Control (Allowlisted & Safe)**:
  - Open/close approved applications (`notepad`, `calc`, `mspaint`, `explorer`, `msedge`, `chrome`, `code`, etc.).
  - Search files, open folders, create folders, and write text files strictly within allowlisted directories.
  - Type text into applications (requires user confirmation).
  - Control Windows system volume (`pycaw` CoreAudio) and capture screenshots.
  - Perform bounded keyboard and mouse actions.
- **Browser Automation (Playwright)**:
  - Open validated `http://`/`https://` websites, search the web, extract readable page summaries, and fill forms with explicit confirmation before submissions or consequential actions.
- **Persistent SQLite Memory**:
  - Stores user preferences, important notes, task history, frequently used apps, and custom shortcut commands.
  - Full GUI Memory Manager to inspect, add, edit, and delete records.
- **Security & Reliability**:
  - Zero arbitrary AI-generated shell command execution.
  - Path traversal and sensitive file protection (`.env`, `.pem`, `.key`, etc.).
  - Thread-safe confirmation dialogs for sensitive operations.
  - Reliable **Emergency Stop** button that halts TTS, voice capture, browser automation, and running tasks immediately.

---

## Project Structure

```text
Bit/
├── bit/
│   ├── ai/                 # Hybrid AI router, OpenAI & Ollama clients, schemas
│   ├── config/             # Pydantic Settings + python-dotenv configuration
│   ├── core/               # Central BitAssistant orchestrator
│   ├── gui/                # Futuristic PySide6 UI, animated orb, panels, dialogs
│   ├── memory/             # SQLite persistent memory models & store
│   ├── security/           # Allowlists, path/URL validation, confirmation & emergency stop
│   ├── tools/              # Desktop automation, Playwright browser, structured registry
│   ├── utils/              # EventBus, AssistantState, secret-redacting logging
│   ├── voice/              # AudioCapture, WakeWordDetector, Faster-Whisper STT, TTS, pipeline
│   └── main.py             # Application entry point
├── scripts/
│   ├── setup.ps1           # Windows 11 environment & Playwright setup script
│   └── launch.ps1          # Launch BIT
├── tests/                  # Unit, integration, and PySide6 GUI tests
├── .env.example
├── pyproject.toml
└── requirements.txt
```

---

## Setup on Windows 11

### 1. Run Automated Setup

```powershell
.\scripts\setup.ps1
```

Or manually:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
Copy-Item .env.example .env
```

### 2. Configure `.env`

Edit `.env` to configure your providers (neither is strictly required to launch BIT, though at least one is recommended for full conversational AI):

- **Cloud AI (Optional)**: Set `OPENAI_API_KEY=your_key_here`
- **Local AI (Optional)**: Install [Ollama](https://ollama.com/) and pull a model (e.g., `ollama pull llama3.2`)
- **Custom `"Hey BIT"` openWakeWord model (Optional)**: Set `BIT_WAKE_WORD_MODEL_PATH=models/hey_bit.onnx`; otherwise BIT automatically uses its local `Faster-Whisper` `"Hey BIT"` phrase detector.

---

## Launching BIT

```powershell
.\scripts\launch.ps1
```

Optional CLI flags:

```powershell
# Launch without microphone/voice pipeline
.\.venv\Scripts\python.exe -m bit.main --no-voice

# Launch with verbose debug logging
.\.venv\Scripts\python.exe -m bit.main --debug
```

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
