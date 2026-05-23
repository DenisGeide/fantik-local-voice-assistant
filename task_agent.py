import json
import re
import webbrowser

import ollama

from config import DANGEROUS_WORDS
from tools_files import find_file_answer, open_found_file
from tools_pc import (
    find_app_key,
    keyboard_hotkey,
    keyboard_press,
    keyboard_send_message,
    keyboard_write,
    launch_app,
    launch_app_and_maybe_focus,
    launch_unknown_app,
    normalize_text,
    run_pc_action,
    is_placeholder_message_payload,
)
from tools_screen import click_text_on_screen, list_windows, see_screen, take_screenshot


AGENT_SYSTEM = """
Ты внутренний планировщик локального голосового агента для Windows.
Твоя задача — подумать молча и превратить просьбу пользователя в короткий JSON-план из реальных инструментов.

Правила:
- Верни только JSON. Никакого markdown, пояснений или текста вокруг.
- Не подтверждай успех. Ты только планируешь.
- Если пользователь хочет написать сообщение, но не продиктовал сам текст, обязательно используй ask_message_text.
- Не отправляй placeholder вроде "кое-какое сообщение", "какое-нибудь сообщение", "сообщение", "текст".
- Если нужно открыть программу, игру или приложение, используй open_app с названием, а не open_file.
- Если пользователь назвал только сайт/программу в рабочем режиме, открывай это.
- Если пользователь показывает экран, просит разобраться, выбрать, нажать, прочитать — используй screen/read_screen/click_text.
- Опасные действия удаления, оплаты, покупки и системных изменений не планируй.
- Не выдумывай результат, путь к файлу, окно или ошибку.

Доступные действия:
- open_app: {"action":"open_app","target":"Telegram"}
- open_url: {"action":"open_url","url":"https://example.com"}
- find_file: {"action":"find_file","query":"steam"}
- open_file: {"action":"open_file","query":"steam"}
- read_screen: {"action":"read_screen","question":"что видно и что делать"}
- click_text: {"action":"click_text","label":"Play"}
- write_text: {"action":"write_text","text":"Привет"}
- send_message: {"action":"send_message","text":"Привет"}
- ask_message_text: {"action":"ask_message_text"}
- press_key: {"action":"press_key","key":"enter"}
- hotkey: {"action":"hotkey","keys":["ctrl","l"]}
- screenshot: {"action":"screenshot"}
- list_windows: {"action":"list_windows"}

Примеры:
Пользователь: "давай напишем кое-какое сообщение"
Ответ: {"steps":[{"action":"ask_message_text"}]}

Пользователь: "открой телеграм и напиши сообщение привет как дела"
Ответ: {"steps":[{"action":"open_app","target":"Telegram"},{"action":"send_message","text":"привет как дела","app":"Telegram"}]}

Пользователь: "запусти игру Doom"
Ответ: {"steps":[{"action":"open_app","target":"Doom"}]}

Пользователь: "помоги разобраться что тут"
Ответ: {"steps":[{"action":"read_screen","question":"Опиши, что видно на экране, и предложи следующий шаг. Не выдумывай."}]}

Пользователь: "выбери Элайра"
Ответ: {"steps":[{"action":"click_text","label":"Элайра"}]}

Формат ответа:
{"steps":[{"action":"...","target":"..."}]}
"""


ALLOWED_ACTIONS = {
    "open_app",
    "open_url",
    "find_file",
    "open_file",
    "read_screen",
    "click_text",
    "write_text",
    "send_message",
    "ask_message_text",
    "press_key",
    "hotkey",
    "screenshot",
    "list_windows",
    "launch_unknown",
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
    "бекспейс": "backspace",
    "назад": "backspace",
}


def _strip_model_noise(text):
    text = str(text).strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"[\u4e00-\u9fff]+", "", text)
    return text.strip()


def _extract_json(text):
    text = _strip_model_noise(text)
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None

    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def _compact_windows():
    try:
        windows = list_windows()
    except Exception:
        return ""

    lines = [line for line in windows.splitlines() if line.strip()]
    if len(lines) <= 1:
        return ""
    return "\n".join(lines[:8])[:900]


def _safe_steps(steps):
    clean = []
    for step in steps:
        action = normalize_text(step.get("action", ""))
        if action not in ALLOWED_ACTIONS:
            continue

        step = dict(step)
        step["action"] = action
        clean.append(step)

    return clean[:5]


def _normalize_key_name(key):
    key = normalize_text(str(key))
    return KEY_ALIASES.get(key, key)


class TaskAgent:
    def __init__(self, model):
        self.model = model

    def is_dangerous(self, user_text):
        text = normalize_text(user_text)
        return any(word in text for word in DANGEROUS_WORDS)

    def plan(self, user_text):
        context = _compact_windows()
        prompt = (
            f"{AGENT_SYSTEM}\n\n"
            f"Контекст открытых окон, если полезно:\n{context or 'нет данных'}\n\n"
            f"Просьба пользователя: {user_text}\n\n"
            "Составь план максимум из 5 шагов. JSON:"
        )
        response = ollama.chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            keep_alive="30m",
            options={
                "temperature": 0.05,
                "top_p": 0.8,
                "num_ctx": 8192,
                "num_predict": 500,
            },
        )
        raw = _strip_model_noise(response["message"]["content"])
        data = _extract_json(raw)

        if not data or not isinstance(data.get("steps"), list):
            print(f"[Агент] Не смог прочитать JSON-план: {raw}")
            return []

        steps = _safe_steps([step for step in data["steps"] if isinstance(step, dict)])
        print("[Агент] План:")
        for i, step in enumerate(steps, 1):
            print(f"[Агент] {i}. {step}")
        return steps

    def run(self, user_text):
        if self.is_dangerous(user_text):
            return "Это опасная команда. Такое без отдельного подтверждения не делаю."

        steps = self.plan(user_text)
        if not steps:
            return "Не смог составить план действия."

        results = []
        for step in steps:
            result = self.execute_step(step, user_text)
            if result:
                results.append(result)
                print(f"[Агент] Результат: {result}")
            if result == "Диктуй сообщение.":
                return result

        if not results:
            return "План был пустой, ничего не сделал."

        return self.summarize_results(results)

    def execute_step(self, step, user_text=""):
        action = normalize_text(step.get("action", ""))
        user_lower = normalize_text(user_text)

        if action == "open_app":
            target = step.get("target") or step.get("app") or step.get("name") or ""
            if not target:
                return "Не понял, какую программу открыть."
            target_text = normalize_text(str(target))
            site_result = run_pc_action("открой " + target_text)
            if site_result:
                return site_result
            app_key = find_app_key(target_text)
            if app_key:
                return launch_app(app_key)
            return launch_unknown_app(target_text)

        if action == "open_url":
            url = str(step.get("url") or step.get("target") or "").strip()
            if not url:
                return "Не понял, какой сайт открыть."
            if not re.match(r"^https?://", url, flags=re.IGNORECASE):
                url = "https://" + url
            webbrowser.open(url)
            return f"Открыл сайт {url}."

        if action == "find_file":
            query = step.get("query") or step.get("target") or ""
            return find_file_answer(str(query))

        if action == "open_file":
            query = step.get("query") or step.get("target") or ""
            if not query:
                return "Не понял, какой файл открыть."
            if "игр" in user_lower and "файл" not in user_lower:
                return launch_unknown_app(str(query))
            return open_found_file(str(query))

        if action == "read_screen":
            question = step.get("question") or "Опиши экран и что с этим делать. Не выдумывай."
            return see_screen(str(question))

        if action == "click_text":
            label = step.get("label") or step.get("target") or ""
            if not label:
                return "Не понял, куда нажать."
            return click_text_on_screen(str(label))

        if action == "write_text":
            text = step.get("text") or ""
            if not text or is_placeholder_message_payload(str(text)):
                return "Не понял, какой текст написать."
            return keyboard_write(str(text))

        if action == "send_message":
            text = step.get("text") or ""
            if not text or is_placeholder_message_payload(str(text)):
                return "Диктуй сообщение."
            app = step.get("app") or step.get("target") or ""
            app_key = find_app_key(normalize_text(str(app))) if app else None
            if app_key:
                launch_app_and_maybe_focus(app_key)
            return keyboard_send_message(str(text), app_key=app_key)

        if action == "ask_message_text":
            return "Диктуй сообщение."

        if action == "press_key":
            key = step.get("key") or step.get("target") or ""
            if not key:
                return "Не понял, какую клавишу нажать."
            return keyboard_press(_normalize_key_name(key))

        if action == "hotkey":
            keys = step.get("keys") or []
            if isinstance(keys, str):
                keys = [part.strip().lower() for part in re.split(r"[+, ]+", keys) if part.strip()]
            if not keys:
                return "Не понял сочетание клавиш."
            keys = [_normalize_key_name(key) for key in keys]
            return keyboard_hotkey(*keys)

        if action == "screenshot":
            path = take_screenshot()
            return f"Скриншот сделал: {path}."

        if action == "list_windows":
            return list_windows()

        if action == "launch_unknown":
            target = step.get("target") or step.get("query") or ""
            return launch_unknown_app(str(target))

        return f"Неизвестный шаг плана: {action}."

    def summarize_results(self, results):
        important = [r for r in results if r and not r.startswith("Неизвестный шаг")]
        if not important:
            return "Не смог выполнить план."

        last = important[-1]
        if len(important) == 1:
            return last

        return "Готово. " + last
