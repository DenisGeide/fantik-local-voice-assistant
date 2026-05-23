# Fantik Local Voice Assistant

Fantik is an experimental local Windows voice assistant prototype for PC automation, Russian voice commands, Ollama-based reasoning, speech recognition, text-to-speech, screen reading and file search.

This project was created, tuned and optimized by Denis Geide for a personal Windows workstation. The public version is intended as a base that users can download, study, fork and adapt to their own PC, devices, models, paths and workflow.

> Experimental project notice: Fantik is not a finished product. It is an unfinished personal experiment/prototype that was built with limited development time. Some parts are rough, some features may break, and the project is published as-is so users can study it, reuse ideas, fork it and adapt it for their own setup.

> The repository should not include personal voice samples, generated audio, screenshots, virtual environments, local file indexes, secrets, private data or machine-specific runtime artifacts.

## What This Project Does

- listens for a wake word and Russian voice commands;
- runs local LLM requests through Ollama;
- uses Whisper/faster-whisper for speech recognition;
- uses Coqui TTS/XTTS for voice output from a local reference sample;
- can open configured apps and websites;
- can type, paste, press keys and work with active windows;
- can inspect the screen through a vision model;
- can index local files and search them by voice;
- includes a small desktop UI with status and logs;
- supports an emergency stop hotkey: `Ctrl + Shift + Q`.

## Personal Optimization Notice

This project was built and optimized around a specific personal Windows PC and daily workflow.

The default configuration reflects that local setup:

- Windows-first automation through PyAutoGUI and pygetwindow;
- RTX/NVIDIA-oriented local AI workflow;
- optional CUDA 12.8 PyTorch setup for newer NVIDIA GPUs;
- Ollama model priority optimized for local high-performance hardware;
- microphone auto-selection tuned for NVIDIA Broadcast;
- file indexing defaults for `C:/` and `D:/`;
- app launch aliases for frequently used programs;
- Russian wake words and command phrases;
- local XTTS voice sample expected at `voices/friend.wav`.

If you use this project on another machine, treat it as a customizable foundation. You should review `config.py`, environment variables, app paths, model names, microphone settings and file indexing roots before running it for real work.

Developer workspace and PC setup context: [DenisGeide/denis-geide-workspace](https://github.com/DenisGeide/denis-geide-workspace)

## Repository

Public repository: [DenisGeide/fantik-local-voice-assistant](https://github.com/DenisGeide/fantik-local-voice-assistant)

Workspace/setup reference: [DenisGeide/denis-geide-workspace](https://github.com/DenisGeide/denis-geide-workspace)

This Fantik project is better as a separate public repo, because it contains runnable source code, dependencies and setup instructions. The workspace repository above is linked as context for the machine and workflow this prototype was built around.

## Project Structure

```text
fantik/
├── fantik.py              # main entry point
├── fantik_ultimate.py     # legacy compatibility launcher/snapshot
├── config.py              # models, wake words, apps, paths and env settings
├── brain.py               # Ollama brain and command routing
├── task_agent.py          # multi-step task planning/execution
├── tools_voice.py         # XTTS voice output
├── tools_listen.py        # microphone, VAD and Whisper recognition
├── tools_pc.py            # PC automation commands
├── tools_screen.py        # screenshots, vision model and window helpers
├── tools_files.py         # file index and file search
├── ui.py                  # small desktop UI
├── runtime_stop.py        # emergency stop
├── install_notes.ps1      # local install/GPU notes
├── requirements.txt
└── voices/
    └── friend.wav         # local file, not committed
```

Runtime folders such as `data/`, `output/`, `venv/`, generated `.wav` files and screenshots are ignored by git.

## Requirements

- Windows 10/11;
- Python 3.11 recommended;
- Git;
- Ollama installed and running;
- microphone access;
- optional NVIDIA GPU/CUDA for faster Whisper and TTS;
- local voice reference file for XTTS.

## Installation

```powershell
git clone https://github.com/DenisGeide/fantik-local-voice-assistant.git
cd fantik-local-voice-assistant

python -m venv venv
.\venv\Scripts\activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Install Ollama models:

```powershell
ollama pull llama3.1:8b
ollama pull llama3.2-vision:11b
```

For a stronger local setup, install one of the preferred larger models:

```powershell
ollama pull qwen3.6:35b
```

## Optional CUDA 12.8 Setup

This project can work with CUDA-enabled PyTorch builds. The original local setup was tuned around a newer NVIDIA GPU workflow where CUDA 12.8/nightly PyTorch may be needed.

Use this only if your GPU, drivers and PyTorch build require it:

```powershell
python -m pip uninstall torch torchvision torchaudio -y
python -m pip install --pre torch torchvision torchaudio --index-url https://download.pytorch.org/whl/nightly/cu128
```

Check GPU availability:

```powershell
python -c "import torch; print(torch.__version__); print(torch.version.cuda); print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU only')"
```

If CUDA is not available, Fantik can still run parts of the pipeline on CPU, but speech recognition/TTS will be slower and you may need smaller models.

## Voice Sample

Put your own local voice reference here:

```text
voices/friend.wav
```

Do not publish someone else's voice sample or private audio files in the repository.

## Configuration

Most personal settings can be changed without editing code by setting environment variables before launch.

```powershell
$env:FANTIK_MODEL="llama3.1:8b"
$env:FANTIK_VISION_MODEL="llama3.2-vision:11b"
$env:FANTIK_WHISPER_MODEL="small"
$env:FANTIK_WAKE_WORD="компьютер"
$env:FANTIK_INPUT_DEVICE="3"
$env:FANTIK_INPUT_KEYWORDS="nvidia broadcast,nvidia"
$env:FANTIK_INDEX_ROOTS="C:/,D:/"
$env:FANTIK_LARGEST_ROOT="D:/"
python fantik.py
```

If you do not know the microphone index, leave `FANTIK_INPUT_DEVICE` empty and adjust `FANTIK_INPUT_KEYWORDS`.

For app aliases, websites and command phrases, edit `config.py`.

## Run

```powershell
.\venv\Scripts\activate
python fantik.py
```

By default Fantik sleeps and waits for the wake word:

```text
Компьютер, ...
```

Examples:

- `Компьютер, начать работу`
- `Компьютер, закончить работу`
- `Компьютер, давай поговорим`
- `Компьютер, что ты видишь на экране?`
- `Компьютер, прочитай интерфейс`
- `Компьютер, какие окна открыты?`
- `Компьютер, открой Paint`
- `Компьютер, включи VS Code`
- `Компьютер, открой Telegram`
- `Компьютер, найди файл диплом`
- `Компьютер, обнови индекс файлов`
- `Компьютер, напиши ответ, но не отправляй`

## Safety

Emergency stop:

```text
Ctrl + Shift + Q
```

PyAutoGUI also stops if you move the mouse quickly into the top-left corner of the screen.

Potentially destructive commands are blocked in code through `DANGEROUS_WORDS`. Still, this is a local automation prototype, so review the code before giving it control over your desktop.

## Before Publishing

Check that these files are not committed:

- `venv/`;
- `data/`;
- `output/`;
- `screen.png`;
- `temp_voice.wav`;
- `temp_interrupt.wav`;
- `voices/friend.wav`;
- local databases;
- generated audio;
- `.env`;
- private screenshots or documents.

Recommended first git commands:

```powershell
git init
git add .
git status
git commit -m "Initial public release"
git branch -M main
git remote add origin https://github.com/DenisGeide/fantik-local-voice-assistant.git
git push -u origin main
```

Run `git status` before pushing and make sure only source code, docs and safe config examples are included.
