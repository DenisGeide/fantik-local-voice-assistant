import os
from pathlib import Path


def _env_list(name, default):
    value = os.environ.get(name)
    if not value:
        return list(default)

    return [
        item.strip()
        for item in value.replace(";", ",").split(",")
        if item.strip()
    ]


BASE_DIR = Path(__file__).parent
VOICE_SAMPLE = BASE_DIR / "voices" / "friend.wav"
OUTPUT_DIR = BASE_DIR / "output"
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

TEMP_WAV = BASE_DIR / "temp_voice.wav"
TEMP_INTERRUPT_WAV = BASE_DIR / "temp_interrupt.wav"
SCREENSHOT_PATH = BASE_DIR / "screen.png"
DB_PATH = DATA_DIR / "fantik_index.db"

OLLAMA_MODEL = os.environ.get("FANTIK_MODEL", "qwen3.6:35b")
DEFAULT_MODEL_ORDER = (
    f"{OLLAMA_MODEL},qwen3.6:35b,qwen3.6:35b-a3b,qwen3:32b,qwen3:30b,qwen3:14b,llama3.1:8b"
    if "FANTIK_MODEL" in os.environ
    else "qwen3.6:35b,qwen3.6:35b-a3b,qwen3:32b,qwen3:30b,qwen3:14b,llama3.1:8b"
)
PREFERRED_OLLAMA_MODELS = [
    model.strip()
    for model in os.environ.get(
        "FANTIK_MODELS",
        DEFAULT_MODEL_ORDER,
    ).split(",")
    if model.strip()
]
VISION_MODEL = os.environ.get("FANTIK_VISION_MODEL", "llama3.2-vision:11b")
WHISPER_MODEL = os.environ.get("FANTIK_WHISPER_MODEL", "large-v3")
INPUT_DEVICE_INDEX = os.environ.get("FANTIK_INPUT_DEVICE")
INPUT_DEVICE_KEYWORDS = [
    word.strip().lower()
    for word in os.environ.get(
        "FANTIK_INPUT_KEYWORDS",
        "nvidia broadcast,nvidia",
    ).split(",")
    if word.strip()
]
FILE_INDEX_ROOTS = tuple(_env_list("FANTIK_INDEX_ROOTS", ("C:/", "D:/")))
LARGEST_FILES_ROOT = os.environ.get("FANTIK_LARGEST_ROOT", "D:/")

SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_DURATION_MS = 30

VAD_AGGRESSIVENESS = 3
SILENCE_AFTER_SPEECH_SEC = 0.85
MAX_RECORD_SECONDS = 60

STOP_HOTKEY = "ctrl+shift+q"

PRIMARY_WAKE_WORD = os.environ.get("FANTIK_WAKE_WORD", "компьютер").lower().strip() or "компьютер"
PRIMARY_WAKE_TITLE = PRIMARY_WAKE_WORD[:1].upper() + PRIMARY_WAKE_WORD[1:]

WAKE_WORDS = [
    "окей компьютер",
    PRIMARY_WAKE_WORD,
    "компьютер",
    "компьютерик",
    "ассистент",
    "помощник",
    "фантик",
    "фанти",
    "фонтик",
    "фанич",
    "пантик",
    "бантик",
    "ванчик",
    "антик",
]

CHAT_START_PHRASES = [
    "давай поговорим",
    "поговорим",
    "хочу поговорить",
    "давай обсудим",
    "поболтаем",
]

WORK_START_PHRASES = [
    "начать работу",
    "начинаем работу",
    "давай работать",
    "работаем",
    "рабочий режим",
    "в работу",
]

WORK_STOP_PHRASES = [
    "закончить работу",
    "хватит работать",
    "пауза",
    "уйди в сон",
    "уйти в сон",
    "спящий режим",
]

SAFE_URLS = {
    "ютуб": "https://youtube.com",
    "youtube": "https://youtube.com",
    "ютюб": "https://youtube.com",
    "ютубчик": "https://youtube.com",
    "гугл": "https://google.com",
    "google": "https://google.com",
    "яндекс музыка": "https://music.yandex.ru",
    "яндекс музыку": "https://music.yandex.ru",
    "музыка": "https://music.yandex.ru",
    "яндекс": "https://ya.ru",
    "ya": "https://ya.ru",
    "вк": "https://vk.com",
    "вконтакте": "https://vk.com",
    "телеграм веб": "https://web.telegram.org",
    "telegram web": "https://web.telegram.org",
    "ватсап": "https://web.whatsapp.com",
    "whatsapp": "https://web.whatsapp.com",
    "порнхаб": "https://pornhub.com",
    "порн хаб": "https://pornhub.com",
    "pornhub": "https://pornhub.com",
    "порно": "https://pornhub.com",
    "порнуха": "https://pornhub.com",
    "твитч": "https://twitch.tv",
    "twitch": "https://twitch.tv",
    "рутьюб": "https://rutube.ru",
    "рутуб": "https://rutube.ru",
    "rutube": "https://rutube.ru",
    "кино поиск": "https://kinopoisk.ru",
    "кинопоиск": "https://kinopoisk.ru",
    "нейросеть": "https://chatgpt.com",
    "чат gpt": "https://chatgpt.com",
    "chatgpt": "https://chatgpt.com",
}

SAFE_APPS = {
    "калькулятор": "calc",
    "блокнот": "notepad",
    "проводник": "explorer",
    "эксплорер": "explorer",
    "диспетчер задач": "taskmgr",
    "панель управления": "control",
    "командная строка": "cmd",
    "терминал": "wt",
    "powershell": "powershell",
    "vs code": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "vscode": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "visual studio code": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "вс код": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "вис код": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "код": [
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"%ProgramFiles%\Microsoft VS Code\Code.exe",
        "code",
    ],
    "браузер": "msedge",
    "paint": "mspaint",
    "паинт": "mspaint",
    "пейнт": "mspaint",
    "поинт": "mspaint",
    "mspaint": "mspaint",
    "фотошоп": r"C:\Program Files\Adobe\Adobe Photoshop 2025\Photoshop.exe",
    "photoshop": r"C:\Program Files\Adobe\Adobe Photoshop 2025\Photoshop.exe",
    "дискорд": r"%LOCALAPPDATA%\Discord\Update.exe --processStart Discord.exe",
    "discord": r"%LOCALAPPDATA%\Discord\Update.exe --processStart Discord.exe",
    "телеграм": r"%APPDATA%\Telegram Desktop\Telegram.exe",
    "телега": r"%APPDATA%\Telegram Desktop\Telegram.exe",
    "тг": r"%APPDATA%\Telegram Desktop\Telegram.exe",
    "telegram": r"%APPDATA%\Telegram Desktop\Telegram.exe",
    "яндекс браузер": [
        r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe",
        r"C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe",
        r"C:\Program Files\Yandex\YandexBrowser\Application\browser.exe",
    ],
    "яндекс": [
        r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe",
        r"C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe",
    ],
    "хром": [
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
    ],
    "chrome": [
        r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
        r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
    ],
    "edge": "msedge",
    "эдж": "msedge",
    "firefox": [
        r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
        r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
    ],
    "фаерфокс": [
        r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
        r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
    ],
    "опера": [
        r"%LOCALAPPDATA%\Programs\Opera\launcher.exe",
        r"%LOCALAPPDATA%\Programs\Opera GX\launcher.exe",
    ],
    "опера gx": r"%LOCALAPPDATA%\Programs\Opera GX\launcher.exe",
    "steam": [
        r"%ProgramFiles(x86)%\Steam\steam.exe",
        r"%ProgramFiles%\Steam\steam.exe",
    ],
    "стим": [
        r"%ProgramFiles(x86)%\Steam\steam.exe",
        r"%ProgramFiles%\Steam\steam.exe",
    ],
    "epic games": [
        r"%ProgramFiles(x86)%\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
        r"%ProgramFiles%\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
    ],
    "эпик": [
        r"%ProgramFiles(x86)%\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
        r"%ProgramFiles%\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe",
    ],
    "battle net": [
        r"%ProgramFiles(x86)%\Battle.net\Battle.net.exe",
        r"%ProgramFiles%\Battle.net\Battle.net.exe",
    ],
    "батлнет": [
        r"%ProgramFiles(x86)%\Battle.net\Battle.net.exe",
        r"%ProgramFiles%\Battle.net\Battle.net.exe",
    ],
    "overwatch": [
        r"%ProgramFiles(x86)%\Overwatch\_retail_\Overwatch.exe",
        r"%ProgramFiles%\Overwatch\_retail_\Overwatch.exe",
        r"D:\Games\Overwatch\_retail_\Overwatch.exe",
    ],
    "оверватч": [
        r"%ProgramFiles(x86)%\Overwatch\_retail_\Overwatch.exe",
        r"%ProgramFiles%\Overwatch\_retail_\Overwatch.exe",
        r"D:\Games\Overwatch\_retail_\Overwatch.exe",
    ],
    "v2ray": [
        r"%LOCALAPPDATA%\Programs\v2rayN\v2rayN.exe",
        r"C:\Program Files\v2rayN\v2rayN.exe",
        r"D:\Programs\v2rayN\v2rayN.exe",
    ],
    "в2рей": [
        r"%LOCALAPPDATA%\Programs\v2rayN\v2rayN.exe",
        r"C:\Program Files\v2rayN\v2rayN.exe",
        r"D:\Programs\v2rayN\v2rayN.exe",
    ],
    "v2rayn": [
        r"%LOCALAPPDATA%\Programs\v2rayN\v2rayN.exe",
        r"C:\Program Files\v2rayN\v2rayN.exe",
        r"D:\Programs\v2rayN\v2rayN.exe",
    ],
    "davinci": [
        r"%ProgramFiles%\Blackmagic Design\DaVinci Resolve\Resolve.exe",
        r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe",
    ],
    "davinci resolve": [
        r"%ProgramFiles%\Blackmagic Design\DaVinci Resolve\Resolve.exe",
        r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe",
    ],
    "давинчи": [
        r"%ProgramFiles%\Blackmagic Design\DaVinci Resolve\Resolve.exe",
        r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe",
    ],
    "да винчи": [
        r"%ProgramFiles%\Blackmagic Design\DaVinci Resolve\Resolve.exe",
        r"C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe",
    ],
    "doom": "doom",
    "дум": "doom",
}

DANGEROUS_WORDS = [
    "удали",
    "сотри",
    "форматни",
    "реестр",
    "выключи компьютер",
    "перезагрузи компьютер",
    "очисти диск",
    "купи",
    "оплати",
]
