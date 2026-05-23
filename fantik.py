import re

import sounddevice as sd
import pyautogui

from config import PRIMARY_WAKE_TITLE, WAKE_WORDS, CHAT_START_PHRASES, WORK_START_PHRASES, WORK_STOP_PHRASES
from runtime_stop import setup_hotkey, check_stop
from tools_voice import VoiceEngine
from tools_listen import Listener
from brain import Brain
from ui import FantikUI, install_ui_logging


SLEEP_PHRASES = ["стоп", "хватит", "молчи", "тихо", "спать", "уйди в сон", "не слушай"]
SHUTDOWN_PHRASES = ["отключись полностью", "выключись полностью", "закройся", "завершись"]


def normalize(text):
    return " ".join(text.lower().replace("ё", "е").split())


def extract_wake_command(text):
    lower = normalize(text)
    original = " ".join(text.strip().split())

    for wake in sorted(WAKE_WORDS, key=len, reverse=True):
        index = lower.find(wake)
        if index != -1:
            command = original[index + len(wake):].strip(" ,.:;!-")
            return True, command

    return False, original


def is_chat_start(text):
    return any(phrase in text for phrase in CHAT_START_PHRASES)


def has_phrase(text, phrases):
    return any(phrase in text for phrase in phrases)


def remove_phrases(text, phrases):
    result = text
    for phrase in phrases:
        result = re.sub(re.escape(phrase), "", result, flags=re.IGNORECASE)
    return result.strip(" ,.:;!-")


def main():
    ui = FantikUI()
    ui.start()
    install_ui_logging(ui)

    print("Фантик Ultimate Bro Mode запускается...")
    ui.status("загрузка")
    setup_hotkey()

    voice = VoiceEngine()
    listener = Listener()
    brain = Brain()

    chat_mode = False
    work_mode = False
    ui.status(f"сплю. скажи: {PRIMARY_WAKE_TITLE}")
    print(f"Фантик спит. Скажи '{PRIMARY_WAKE_TITLE}' и команду.")

    while True:
        try:
            check_stop()

            if chat_mode:
                ui.status("разговор")
            elif work_mode:
                ui.status("работаю")
            else:
                ui.status("сплю")

            user_text = listener.listen()

            if not user_text:
                continue

            woke, command = extract_wake_command(user_text)
            lower = normalize(command if woke else user_text)

            if not woke and not chat_mode and not work_mode:
                print("[Сон] Без имени не отвечаю.")
                continue

            if woke and not command:
                ui.status("слушаю команду")
                voice.speak("Слушаю.", interrupt_listener=listener)
                continue

            if any(x in lower for x in SHUTDOWN_PHRASES):
                ui.status("отключаюсь")
                voice.speak("Окей, отключаюсь.", interrupt_listener=listener)
                break

            if has_phrase(lower, WORK_STOP_PHRASES) or any(x in lower for x in SLEEP_PHRASES):
                chat_mode = False
                work_mode = False
                ui.status("сплю")
                print("[Сон] Ушел в спящий режим.")
                continue

            if woke and has_phrase(lower, WORK_START_PHRASES):
                work_mode = True
                chat_mode = False
                ui.status("работаю")
                rest = remove_phrases(command, WORK_START_PHRASES)
                if not rest:
                    voice.speak("В работе. Дальше можно без имени.", interrupt_listener=listener)
                    continue
                command = rest

            if is_chat_start(lower):
                chat_mode = True
                work_mode = True
                rest = command if woke else user_text
                rest = remove_phrases(rest, CHAT_START_PHRASES)
                ui.status("разговор")
                if not rest:
                    voice.speak("Давай. Я в разговоре.", interrupt_listener=listener)
                    continue
                command = rest

            print("Фантик выполняет...")
            ui.status("думаю")
            answer = brain.answer(command, allow_chat=chat_mode)
            ui.status("говорю")
            voice.speak(answer, interrupt_listener=listener)

        except KeyboardInterrupt:
            sd.stop()
            print("\nФантик остановлен.")
            break

        except pyautogui.FailSafeException:
            sd.stop()
            print("\nPyAutoGUI fail-safe: мышка в левом верхнем углу. Остановлено.")
            break

        except Exception as e:
            print(f"[Ошибка]: {e}")

    ui.stop()

if __name__ == "__main__":
    main()
