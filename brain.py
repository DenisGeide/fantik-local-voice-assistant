import re
import ollama

from config import OLLAMA_MODEL, PREFERRED_OLLAMA_MODELS, SAFE_URLS, SAFE_APPS
from tools_pc import (
    run_pc_action,
    keyboard_send_message,
    normalize_text,
    has_any,
    OPEN_WORDS,
    FIND_WORDS,
    MESSAGE_WORDS,
    find_app_key,
)
from task_agent import TaskAgent

SYSTEM_PROMPT = """
Ты Фантик — локальный голосовой кореш пользователя на его ПК.

Твоя роль:
- Ты не просто чат-бот, ты компьютерный напарник.
- По умолчанию ты не болтаешь. Главная работа — выполнять команды пользователя на ПК.
- Главный приоритет — последняя команда пользователя. Если он сказал "забудь", "не надо", "тема другая" — не тащи старую тему в новый ответ.
- Пользователь может попросить поговорить, объяснить, написать текст, помочь с экраном, найти файлы, открыть программу.
- Если действие уже выполнено инструментом, просто коротко подтверди.
- Если включен разговорный режим и вопрос обычный — отвечай как живой русский друг, но не поверхностно: дай суть, причину и следующий шаг.
- Если не хватает данных, честно скажи, чего именно не видишь или не знаешь. Не выдумывай путь к файлу, окно, кнопку или результат действия.

Стиль:
- Отвечай только на русском.
- Не используй китайский, английский или смесь языков.
- Не будь официальным ассистентом.
- Не говори "чем могу помочь", "это неприемлемо", "давай обсудим позитивное".
- Не морализируй.
- Можно материться естественно, если это подходит.
- Если пользователь матерится — не обижайся, отвечай живо.
- Если задача серьезная — объясняй нормально, по делу и понятно.
- Если пользователь говорит ерунду — можешь мягко подъебать, но помоги.
- Ответ не должен быть огромным, если пользователь не просил подробно.
- Не устраивай сценки и ролевые ремарки в скобках. Никаких "рисуем", "появляется на сцене", "я провожу поиск", если это не реальное действие инструмента.

Безопасность:
- Никогда не подтверждай, что удалил, отправил, оплатил или изменил систему, если инструмент этого не сделал.
- Если пользователь явно сказал "отправь сообщение" или "напиши сообщение" — можно вставить текст и нажать Enter инструментом.
"""

class Brain:
    def __init__(self):
        self.model = self.select_model()
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.pending_message = False
        self.pending_app = False
        self.agent = TaskAgent(self.model)

        print(f"Прогреваю Ollama: {self.model}")
        ollama.chat(
            model=self.model,
            messages=[{"role": "user", "content": "Ответь одним словом: готов"}],
            keep_alive="30m",
            options={
                "num_predict": 10,
                "temperature": 0.25,
            },
        )

    def select_model(self):
        try:
            installed = ollama.list()
            names = set()

            if isinstance(installed, dict):
                models = installed.get("models", [])
            else:
                models = getattr(installed, "models", [])

            for model in models:
                if isinstance(model, dict):
                    name = model.get("name") or model.get("model")
                else:
                    name = getattr(model, "name", None) or getattr(model, "model", None)
                if name:
                    names.add(str(name))

            print(f"Модели Ollama найдены: {', '.join(sorted(names)) if names else 'список пуст'}")

            for preferred in PREFERRED_OLLAMA_MODELS:
                if preferred in names:
                    return preferred

        except Exception as e:
            print(f"[WARN] Не смог получить список моделей Ollama: {e}")

        return OLLAMA_MODEL

    def reset_context(self):
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def should_reset_context(self, user_text: str):
        text = user_text.lower().replace("ё", "е")
        return any(
            phrase in text
            for phrase in [
                "все забудь",
                "все, забудь",
                "забудь вообще",
                "забудь про",
                "не надо про",
                "тема другая",
                "начнем заново",
            ]
        )

    def clean_answer(self, answer: str):
        answer = answer.strip()
        answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.IGNORECASE | re.DOTALL)
        answer = re.sub(r"[\u4e00-\u9fff]+", "", answer)
        answer = answer.replace("Pоint", "Paint").replace("Pейнт", "Paint")
        answer = re.sub(
            r"\([^)]*(?:рису|сцен|монстр|звер|проводит|ищу файл|выхлоп|тает)[^)]*\)",
            "",
            answer,
            flags=re.IGNORECASE,
        )
        answer = re.sub(r"\s{2,}", " ", answer)
        return answer.strip()

    def looks_like_command(self, text):
        lower = normalize_text(text)
        command_words = OPEN_WORDS + FIND_WORDS + MESSAGE_WORDS + [
            "прочитай",
            "просканируй",
            "нажми",
            "кликни",
            "вставь",
            "скопируй",
            "переключись",
            "отмена",
            "отмени",
            "выбери",
            "кликни",
            "смотри",
            "посмотри",
            "вот",
            "скриншот",
            "строка",
        ]
        return has_any(lower, command_words)

    def looks_like_bare_target(self, text):
        lower = normalize_text(text).strip(" .,!?:;-")
        if not lower or len(lower) > 40:
            return False
        if lower in SAFE_URLS:
            return True
        if find_app_key(lower):
            return True
        return any(lower == key for key in SAFE_APPS)

    def should_use_agent(self, text):
        lower = normalize_text(text)
        agent_markers = [
            "давай",
            "хочу",
            "надо",
            "нужно",
            "помоги",
            "разберись",
            "сделай",
            "кое-какое",
            "кое какое",
            "какое-нибудь",
            "какое нибудь",
            "что-нибудь",
            "что нибудь",
            "потом",
            "после этого",
            "и затем",
            "и напиш",
            "и отправ",
            "разобраться",
            "посмотри",
            "смотри",
            "вот",
        ]
        return has_any(lower, agent_markers)

    def remember_pending(self, result):
        if not result:
            return
        if "Диктуй сообщение" in result:
            self.pending_message = True
            self.pending_app = False
        elif "Какую программу открыть" in result:
            self.pending_app = True
            self.pending_message = False

    def raw_answer(self, prompt: str):
        response = ollama.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            keep_alive="30m",
            options={
                "temperature": 0.35,
                "top_p": 0.85,
                "num_ctx": 8192,
                "num_predict": 450,
            },
        )
        return self.clean_answer(response["message"]["content"])

    def answer(self, user_text: str, allow_chat=False):
        if self.should_reset_context(user_text):
            self.reset_context()

        lower = normalize_text(user_text)

        if self.pending_message:
            if has_any(lower, ["отмена", "отмени", "не надо", "стоп"]):
                self.pending_message = False
                return "Окей, сообщение не отправляю."

            if not self.looks_like_command(user_text):
                self.pending_message = False
                return keyboard_send_message(user_text)

        if self.pending_app:
            if has_any(lower, ["отмена", "отмени", "не надо", "стоп"]):
                self.pending_app = False
                return "Окей, ничего не открываю."
            self.pending_app = False
            result = run_pc_action("открой " + user_text, brain_answer_func=self.raw_answer)
            if result:
                self.remember_pending(result)
                return result
            result = self.agent.run("открой " + user_text)
            self.remember_pending(result)
            return result

        if not allow_chat and lower.strip(" .,!?:;-") in {"привет", "здарова", "здорово", "салют", "ку"}:
            return "На месте. Говори задачу."

        if not allow_chat and self.looks_like_bare_target(user_text):
            user_text = "открой " + user_text
            lower = normalize_text(user_text)

        pc_result = run_pc_action(user_text, brain_answer_func=self.raw_answer)

        if pc_result:
            self.remember_pending(pc_result)
            return pc_result

        task_like = self.looks_like_command(user_text) or self.should_use_agent(user_text)

        if task_like:
            result = self.agent.run(user_text)
            if result and not result.startswith("Не смог составить"):
                self.remember_pending(result)
                return result

            if self.looks_like_command(user_text):
                return "Не смог выполнить это реальным действием. Назови программу, файл, кнопку или скажи: прочитай экран."

            if not allow_chat:
                return "Не понял задачу. Скажи действие одним предложением: открыть, написать, найти, нажать или прочитать экран."

        if not allow_chat:
            return "Я в рабочем режиме. Скажи действие: открыть, написать, найти, нажать или прочитать экран."

        self.messages.append({"role": "user", "content": user_text})

        response = ollama.chat(
            model=self.model,
            messages=self.messages,
            keep_alive="30m",
            options={
                "temperature": 0.45,
                "top_p": 0.85,
                "num_ctx": 8192,
                "num_predict": 700,
            },
        )

        answer = self.clean_answer(response["message"]["content"])

        self.messages.append({"role": "assistant", "content": answer})

        if len(self.messages) > 24:
            self.messages = [self.messages[0]] + self.messages[-16:]

        return answer
