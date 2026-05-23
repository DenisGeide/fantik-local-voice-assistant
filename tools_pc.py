import os
import re
import time
import subprocess
import webbrowser
from pathlib import Path

import pyautogui
import pygetwindow as gw
import pyperclip

from config import SAFE_URLS, SAFE_APPS, DANGEROUS_WORDS
from runtime_stop import check_stop
from tools_screen import see_screen, list_windows, focus_window, take_screenshot, click_text_on_screen
from tools_files import update_file_index, find_file_answer, open_found_file, largest_files, recent_files

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.08

APP_SEARCH_ALIASES = {
    "телеграм": "telegram",
    "телега": "telegram",
    "тг": "telegram",
    "яндекс браузер": "yandexbrowser",
    "яндекс": "yandexbrowser",
    "оверватч": "overwatch",
    "батлнет": "battle.net",
    "эпик": "epicgameslauncher",
    "стим": "steam",
    "дискорд": "discord",
    "в2рей": "v2ray",
    "v2rayn": "v2ray",
    "давинчи": "davinci",
    "да винчи": "davinci",
    "дум": "doom",
    "браузер": "browser",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "вс код": "code",
    "вис код": "code",
    "код": "code",
}

WINDOW_TITLE_ALIASES = {
    "телеграм": ["telegram", "телеграм"],
    "телега": ["telegram", "телеграм"],
    "тг": ["telegram", "телеграм"],
    "telegram": ["telegram", "телеграм"],
    "steam": ["steam", "стим"],
    "стим": ["steam", "стим"],
    "discord": ["discord", "дискорд"],
    "дискорд": ["discord", "дискорд"],
    "vs code": ["visual studio code", "code", "vs code"],
    "vscode": ["visual studio code", "code", "vs code"],
    "visual studio code": ["visual studio code", "code", "vs code"],
    "вс код": ["visual studio code", "code", "vs code"],
    "давинчи": ["davinci", "resolve", "да винчи"],
    "да винчи": ["davinci", "resolve", "да винчи"],
    "davinci": ["davinci", "resolve"],
    "браузер": ["edge", "chrome", "yandex", "яндекс"],
    "яндекс браузер": ["yandex", "яндекс"],
    "яндекс": ["yandex", "яндекс"],
}

KEY_ALIASES = {
    "энтер": "enter",
    "ентер": "enter",
    "ввод": "enter",
    "эскейп": "esc",
    "escape": "esc",
    "пробел": "space",
    "таб": "tab",
    "табуляция": "tab",
    "стрелка вниз": "down",
    "вниз": "down",
    "стрелка вверх": "up",
    "вверх": "up",
    "стрелка влево": "left",
    "влево": "left",
    "стрелка вправо": "right",
    "вправо": "right",
    "удалить": "delete",
    "делит": "delete",
    "backspace": "backspace",
    "бекспейс": "backspace",
}

OPEN_WORDS = [
    "открой",
    "открыть",
    "откроем",
    "открывай",
    "запусти",
    "запустить",
    "запускай",
    "включи",
    "включить",
    "включай",
    "подними",
]

FIND_WORDS = ["найди", "найти", "найдем", "найдём", "поищи", "отыщи", "покажи где", "где лежит", "где находится"]
MESSAGE_WORDS = ["сообщение", "смс", "напиши", "написать", "напишем", "напечатай", "отправь", "отправить", "скинь", "пошли"]

PLACEHOLDER_MESSAGE_PAYLOADS = {
    "сообщение",
    "сообщения",
    "смс",
    "текст",
    "текст сообщения",
    "какое то сообщение",
    "какое-то сообщение",
    "какое нибудь сообщение",
    "какое-нибудь сообщение",
    "кое какое сообщение",
    "кое-какое сообщение",
    "кое что",
    "кое-что",
    "что нибудь",
    "что-нибудь",
}

def extract_after(text, phrases):
    result = text
    for phrase in phrases:
        result = result.replace(phrase, "")
    return result.strip()

def normalize_text(text: str):
    text = text.lower().strip()
    text = text.replace("ё", "е")
    text = re.sub(r"\s+", " ", text)
    return text

def has_any(text, words):
    return any(word in text for word in words)

def contains_phrase(text, phrase):
    pattern = rf"(?<![a-zа-я0-9]){re.escape(phrase)}(?![a-zа-я0-9])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None

def clean_payload(text):
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^(?:пожалуйста|сюда|вот)\s+", "", text)
    text = re.sub(
        r"^(?:в|во|на)\s+(?:блокнот|окно|чат|поле|документ|сообщение)\s+",
        "",
        text,
    )
    return text.strip(" \t\r\n,:;-")

def is_placeholder_message_payload(payload):
    normalized = normalize_text(payload).strip(" .,!?:;-")
    normalized = re.sub(r"\b(?:ну|там|типа|как бы)\b", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized in PLACEHOLDER_MESSAGE_PAYLOADS

def strip_command_words(text, words):
    result = normalize_text(text)
    for word in sorted(words, key=len, reverse=True):
        result = re.sub(rf"(?<![a-zа-я0-9]){re.escape(word)}(?![a-zа-я0-9])", " ", result, flags=re.IGNORECASE)
    result = re.sub(r"\b(?:мне|пожалуйста|сейчас|давай|приложение|программу|программа|игру|игра)\b", " ", result)
    return re.sub(r"\s+", " ", result).strip(" ,.:;?!-")

def extract_text_payload(text):
    patterns = [
        r"(?:вставь|вставьте|вставил|вставила|ставь|поставь)\s+(?:сюда\s+)?текст[\s,.:;-]*(?P<payload>.+)$",
        r"(?:напечатай|введи)\s+(?:сюда\s+)?(?:текст[\s,.:;-]*)?(?P<payload>.+)$",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return clean_payload(match.group("payload"))

    return ""

def extract_message_payload(text):
    patterns = [
        r"(?:сообщение|смс)[\s,.:;-]+(?P<payload>.+)$",
        r"(?:напиши|отправь|скинь|пошли)\s+(?:в\s+чат|в\s+телеграм|в\s+telegram|в\s+дискорд)[\s,.:;-]*(?P<payload>.+)$",
        r"(?:напиши|написать|напишем|отправь|отправить|скинь|пошли)\s+(?:ему|ей|им|сюда\s+)?(?:сообщение|сообщения|смс)?[\s,.:;-]*(?P<payload>.+)$",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            payload = clean_payload(match.group("payload"))
            payload = re.sub(r"\s+и\s+отправь$", "", payload, flags=re.IGNORECASE).strip()
            if is_placeholder_message_payload(payload):
                return ""
            return payload

    return ""

def extract_file_query(text):
    cleaned = text
    cleaned = re.sub(
        r"\b(?:фантик|пожалуйста|найди|найти|поищи|отыщи|покажи|мне|сейчас|быстро|"
        r"найдем|найдём|давай|там|с|со|и|его|ее|её|"
        r"файл|файлы|файлик|папку|папка|папке|директорию|игру|игры|"
        r"где|лежит|находится|у|меня|на|компьютере|пк|открой|открыть|откроем|"
        r"запусти|запустить|запускай|включи|включить|включай)\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip(" \t\r\n,.:;?!-")

def expand_path(path: str):
    return os.path.expandvars(path)

def app_candidates(app_key):
    value = SAFE_APPS[app_key]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]

def command_executable_part(command):
    command = expand_path(str(command)).strip()
    if not command:
        return ""

    shell_commands = {
        "calc",
        "notepad",
        "explorer",
        "mspaint",
        "taskmgr",
        "control",
        "cmd",
        "wt",
        "powershell",
        "msedge",
        "code",
    }
    if command.lower() in shell_commands:
        return command

    if command.startswith('"'):
        end = command.find('"', 1)
        if end != -1:
            return command[1:end]

    lower = command.lower()
    for ext in (".exe", ".bat", ".cmd", ".lnk"):
        index = lower.find(ext)
        if index != -1:
            return command[:index + len(ext)]

    return command.split(" ", 1)[0]

def quote_command_if_needed(command):
    command = expand_path(str(command)).strip()
    exe = command_executable_part(command)

    if not exe or is_shell_command(command) or command.startswith('"'):
        return command

    if os.path.exists(exe) and " " in exe:
        return f'"{exe}"{command[len(exe):]}'

    return command

def is_shell_command(command):
    return command.lower() in {
        "calc",
        "notepad",
        "explorer",
        "mspaint",
        "taskmgr",
        "control",
        "cmd",
        "wt",
        "powershell",
        "msedge",
        "code",
    }

def find_app_key(text):
    for key in sorted(SAFE_APPS, key=len, reverse=True):
        if contains_phrase(text, key):
            return key
    return None

def app_location_answer(app_key):
    for candidate in app_candidates(app_key):
        candidate = expand_path(candidate)
        exe = command_executable_part(candidate)
        if is_shell_command(candidate) or os.path.exists(exe):
            print(f"[Приложение] {app_key}: {candidate}")
            return f"{app_key} нашел. Полный путь показал в окне."

    return find_file_answer(APP_SEARCH_ALIASES.get(app_key, app_key))

def launch_app(app_key):
    for app in app_candidates(app_key):
        app_expanded = expand_path(app)
        exe = command_executable_part(app_expanded)

        if is_shell_command(app_expanded) or os.path.exists(exe):
            subprocess.Popen(quote_command_if_needed(app_expanded), shell=True)
            return f"Запустил {app_key}."

    return launch_unknown_app(APP_SEARCH_ALIASES.get(app_key, app_key))

def focus_app_window(app_key, timeout=4.0):
    aliases = WINDOW_TITLE_ALIASES.get(app_key, [app_key])
    aliases = [normalize_text(alias) for alias in aliases if alias]
    aliases.append(normalize_text(APP_SEARCH_ALIASES.get(app_key, app_key)))

    deadline = time.time() + timeout
    while time.time() < deadline:
        for window in gw.getAllWindows():
            title = normalize_text(window.title)
            if not title:
                continue
            if any(alias and alias in title for alias in aliases):
                try:
                    window.activate()
                    time.sleep(0.2)
                    return True
                except Exception:
                    continue
        time.sleep(0.25)

    return False

def launch_unknown_app(query):
    query = strip_command_words(query, OPEN_WORDS)
    if not query:
        return "Какую программу открыть?"

    if query in {"browser", "браузер"}:
        webbrowser.open("https://ya.ru")
        return "Открыл браузер."

    print(f"[Запуск] Пробую открыть через поиск Windows: {query}")
    pyautogui.press("win")
    time.sleep(0.25)
    pyperclip.copy(query)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.35)
    pyautogui.press("enter")
    time.sleep(1.2)

    return f"Пробую запустить {query}."

def launch_app_and_maybe_focus(app_key):
    result = launch_app(app_key)
    focus_app_window(app_key)
    return result

def active_window():
    try:
        return gw.getActiveWindow()
    except Exception:
        return None

def focus_chat_input(app_key=None):
    window = active_window()
    if app_key:
        focus_app_window(app_key)
        window = active_window()

    if not window:
        return

    try:
        x = window.left + int(window.width * 0.5)
        y = window.top + int(window.height * 0.92)
        pyautogui.click(x, y)
        time.sleep(0.08)
    except Exception:
        pass

def mouse_move(x, y):
    pyautogui.moveTo(int(x), int(y), duration=0.15)
    return f"Навел мышку на {x}, {y}."

def mouse_click(x=None, y=None):
    if x is not None and y is not None:
        pyautogui.click(int(x), int(y))
        return f"Кликнул по {x}, {y}."

    pyautogui.click()
    return "Кликнул."

def keyboard_write(text):
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    return "Вставил текст. Не отправлял."

def keyboard_send_message(text, app_key=None):
    focus_chat_input(app_key)
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.08)
    pyautogui.press("enter")
    return "Вставил сообщение и нажал Enter."

def keyboard_press(key):
    key = KEY_ALIASES.get(normalize_text(str(key)), str(key).lower())
    pyautogui.press(key)
    return f"Нажал клавишу: {key}."

def keyboard_hotkey(*keys):
    pyautogui.hotkey(*keys)
    return f"Нажал комбинацию: {' + '.join(keys)}."

def open_paint_and_draw_simple():
    subprocess.Popen("mspaint", shell=True)
    return "Открыл Paint. Автоматически рисовать криво больше не буду."

def draft_reply_only(text):
    # Генерация ответа происходит в мозге, а тут только вставка уже готового текста.
    return keyboard_write(text)

def run_pc_action(user_text: str, brain_answer_func=None):
    text = normalize_text(user_text)

    app_key = find_app_key(text)
    wants_open = has_any(text, OPEN_WORDS)
    wants_message = has_any(text, MESSAGE_WORDS) or "в чат" in text or "в телеграм" in text or "в telegram" in text
    wants_find = has_any(text, FIND_WORDS)

    if app_key and has_any(text, ["где", "найди", "найти", "поищи", "лежит", "находится"]):
        return app_location_answer(app_key)

    message_payload = extract_message_payload(user_text)

    if app_key and wants_open and wants_message and message_payload:
        launch_app_and_maybe_focus(app_key)
        time.sleep(0.4)
        keyboard_send_message(message_payload, app_key=app_key)
        return f"Открыл {app_key}, вставил сообщение и нажал Enter."

    if app_key and wants_open and wants_message:
        launch_app_and_maybe_focus(app_key)
        return f"Открыл {app_key}. Диктуй сообщение."

    if message_payload and wants_message and not has_any(text, ["ответ", "что ответить", "составь"]):
        return keyboard_send_message(message_payload)
    if wants_message and not has_any(text, ["ответ", "что ответить", "составь"]):
        return "Диктуй сообщение."

    if any(word in text for word in DANGEROUS_WORDS):
        return "Это опасная команда. Такое без отдельного подтверждения не делаю."

    # ===== экран =====
    if text.strip(" .,!?:;-") in {"вот", "смотри", "посмотри"}:
        return see_screen("Пользователь показывает экран. Опиши, что видно, и что с этим делать. Не выдумывай невидимые ошибки.")

    if "что ты видишь" in text or "посмотри экран" in text or "что на экране" in text:
        return see_screen("Что видно на экране? Ответь по-русски, кратко и по делу.")

    if "прочитай экран" in text or "прочитать экран" in text or "прочитай интерфейс" in text or "прочитать интерфейс" in text or "объясни ошибку на экране" in text:
        return see_screen("Прочитай важный текст и элементы интерфейса на экране. Объясни по-русски, что делать.")

    if "почему" in text and ("не запускается" in text or "ошибка" in text or "не работает" in text):
        return see_screen("Пользователь спрашивает, почему программа не запускается или не работает. Посмотри экран и объясни только то, что видно.")

    if "просканируй документ" in text or "сканируй документ" in text or "прочитай документ" in text:
        return see_screen(
            "На экране документ или текст. Прочитай видимое, выдели главное и скажи кратко, что там написано. "
            "Если текста не видно, честно скажи, что документ не читается с экрана."
        )

    if "куда нажать" in text or "как это подключить" in text or "как с этим разобраться" in text:
        return see_screen("Пользователь просит помощи с текущим экраном. Объясни, что видно, что это значит и куда нажимать. Не выдумывай, если не видно.")

    if "помоги разобраться" in text or "разберись что тут" in text or "что тут происходит" in text:
        return see_screen("Пользователь просит разобраться с текущим экраном. Опиши только видимое и предложи конкретный следующий шаг.")

    if "сделай скриншот" in text or "сними скриншот" in text or "скриншот" in text:
        path = take_screenshot()
        return f"Скриншот сделал: {Path(path).name}."

    if "какие окна" in text or "список окон" in text or "открытые окна" in text:
        return list_windows()

    if "переключись на окно" in text:
        query = extract_after(text, ["переключись на окно"])
        return focus_window(query)

    if "выбери" in text or "нажми на" in text or "кликни по" in text:
        label = strip_command_words(text, ["выбери", "нажми на", "кликни по"])
        if label:
            return click_text_on_screen(label)

    # ===== файлы =====
    if "обнови индекс файлов" in text or "проиндексируй файлы" in text:
        return update_file_index()

    if "самые большие файлы" in text or "что больше всего весит" in text:
        if "диск c" in text or "на c" in text or "на диске c" in text:
            return largest_files("C:/")
        return largest_files()

    if "последние файлы" in text or "недавние файлы" in text:
        return recent_files()

    file_words = ["файл", "файлы", "файлик", "папк", "директор", "игр"]
    if wants_find and has_any(text, file_words):
        query = extract_file_query(text)
        if wants_open:
            if "игр" in text and "файл" not in text:
                return launch_unknown_app(query)
            return open_found_file(query)
        return find_file_answer(query)

    if ("где лежит" in text or "где находится" in text) and "интернет" not in text:
        query = extract_file_query(text)
        return find_file_answer(query)

    if wants_open and has_any(text, ["файл", "папк", "игр"]):
        query = extract_file_query(text)
        if "игр" in text and "файл" not in text:
            return launch_unknown_app(query)
        return open_found_file(query)

    # ===== Paint =====
    paint_words = ["paint", "паинт", "пейнт", "поинт", "mspaint", "пэйнт"]
    draw_words = ["нарисуй", "рисуй", "нарисовать"]

    if any(w in text for w in paint_words):
        if any(w in text for w in draw_words):
            subprocess.Popen("mspaint", shell=True)
            return "Открыл Paint. Кривую рожу больше не рисую."
        subprocess.Popen("mspaint", shell=True)
        return "Открыл Paint."

    if "нарисуй" in text and ("окно" not in text):
        subprocess.Popen("mspaint", shell=True)
        return "Открыл Paint. Для нормального рисунка скажи, что именно рисуем, и будем делать аккуратно."

    # ===== текст =====
    if "напиши ответ" in text or "что ответить" in text or "составь ответ" in text:
        if brain_answer_func is None:
            return "Мозг для ответа не передан."
        answer = brain_answer_func(
            "Составь короткий живой ответ на русском. "
            "Не отправляй, только текст для вставки. Контекст пользователя: " + user_text
        )
        keyboard_write(answer)
        return "Написал и вставил черновик ответа. Не отправлял."

    text_payload = extract_text_payload(user_text)
    if text_payload:
        return keyboard_write(text_payload)

    if has_any(text, ["вставь текст", "ставь текст", "поставь текст", "вставил текст"]):
        return "Скажи сам текст после команды. Например: вставь текст привет, я на месте."

    # ===== клавиатура / мышь =====
    if "кликни" in text:
        return mouse_click()

    if "нажми enter" in text or "нажми энтер" in text:
        return keyboard_press("enter")

    if "enter" in text or "энтер" in text or "затем enter" in text:
        return keyboard_press("enter")

    if "нажми escape" in text or "нажми esc" in text:
        return keyboard_press("esc")

    if "нажми пробел" in text:
        return keyboard_press("space")

    if "нажми tab" in text:
        return keyboard_press("tab")

    if "нажми стрелку вниз" in text:
        return keyboard_press("down")

    if "нажми стрелку вверх" in text:
        return keyboard_press("up")

    if "нажми стрелку влево" in text:
        return keyboard_press("left")

    if "нажми стрелку вправо" in text:
        return keyboard_press("right")

    if "скопируй" in text:
        return keyboard_hotkey("ctrl", "c")

    if "вставь" in text and "текст" not in text:
        return keyboard_hotkey("ctrl", "v")

    if "адресная строка" in text or "строка поиска" in text or text.strip() in {"строка", "одна строка"}:
        return keyboard_hotkey("ctrl", "l")

    # ===== сайты / программы =====
    if wants_open:
        if app_key and ("браузер" in text or app_key in {"хром", "chrome", "edge", "эдж", "firefox", "фаерфокс", "опера", "опера gx"}):
            return launch_app(app_key)

        for key, url in SAFE_URLS.items():
            if contains_phrase(text, key):
                webbrowser.open(url)
                return f"Открыл {key}."

        if app_key:
            return launch_app(app_key)

        if "приложение" in text or "программу" in text or "программа" in text:
            return "Какую программу открыть?"

        query = strip_command_words(text, OPEN_WORDS)
        if query:
            return launch_unknown_app(query)

    return None
