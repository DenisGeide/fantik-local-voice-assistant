from fantik import main

if __name__ == "__main__":
    main()
    raise SystemExit

import os
import re
import time
import wave
import queue
import webbrowser
import subprocess
from pathlib import Path

os.environ["COQUI_TOS_AGREED"] = "1"

import torch
import torchaudio
import sounddevice as sd
import soundfile as sf
import webrtcvad
import ollama
import pyautogui
import pygetwindow as gw
import pyperclip
import keyboard
import numpy as np

from mss import mss
from PIL import Image
from faster_whisper import WhisperModel
from TTS.api import TTS
from TTS.tts.configs.xtts_config import XttsConfig
from TTS.tts.models.xtts import XttsArgs, XttsAudioConfig
from TTS.config.shared_configs import BaseDatasetConfig

torch.serialization.add_safe_globals([
    XttsConfig,
    XttsArgs,
    XttsAudioConfig,
    BaseDatasetConfig,
])


# =========================
# НАСТРОЙКИ
# =========================

OLLAMA_MODEL = "llama3.1:8b"
VISION_MODEL = "llama3.2-vision:11b"

BASE_DIR = Path(__file__).parent
VOICE_SAMPLE = BASE_DIR / "voices" / "friend.wav"
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

TEMP_WAV = BASE_DIR / "temp_voice.wav"
SCREENSHOT_PATH = BASE_DIR / "screen.png"

SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_DURATION_MS = 30

VAD_AGGRESSIVENESS = 3
SILENCE_AFTER_SPEECH_SEC = 0.55
MAX_RECORD_SECONDS = 60

STOP_HOTKEY = "f10"

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.08

SAFE_URLS = {
    "ютуб": "https://youtube.com",
    "youtube": "https://youtube.com",
    "гугл": "https://google.com",
    "google": "https://google.com",
    "музыка": "https://music.yandex.ru",
    "яндекс музыка": "https://music.yandex.ru",
    "порно": "https://pornhub.com",
    "порнуха": "https://pornhub.com",
    "чернуха": "https://pornhub.com",
    "пейнт": "mspaint",
    "поинт": "mspaint",
    "paint": "mspaint",
    "паинт": "mspaint",
    "mspaint": "mspaint",
}

SAFE_APPS = {
    "калькулятор": "calc",
    "блокнот": "notepad",
    "проводник": "explorer",
    "paint": "mspaint",
    "паинт": "mspaint",
    "фотошоп": r"C:\Program Files\Adobe\Adobe Photoshop 2025\Photoshop.exe",
    "photoshop": r"C:\Program Files\Adobe\Adobe Photoshop 2025\Photoshop.exe",
}

DANGEROUS_WORDS = [
    "удали",
    "сотри",
    "форматни",
    "реестр",
    "выключи компьютер",
    "перезагрузи компьютер",
    "очисти диск",
]


# =========================
# ГЛОБАЛЬНАЯ ОСТАНОВКА
# =========================

STOP_REQUESTED = False


def emergency_stop():
    global STOP_REQUESTED
    STOP_REQUESTED = True
    print("\n[СТОП] Нажат Ctrl + ]. Останавливаю Фантика.")


keyboard.add_hotkey(STOP_HOTKEY, emergency_stop)


def check_stop():
    if STOP_REQUESTED:
        raise KeyboardInterrupt


# =========================
# ПАТЧ XTTS БЕЗ TORCHCODEC
# =========================

def patched_load_audio(audiopath, sampling_rate):
    audio, sr = sf.read(audiopath, dtype="float32")

    if len(audio.shape) > 1:
        audio = np.mean(audio, axis=1)

    wav = torch.from_numpy(audio).float().unsqueeze(0)

    if sr != sampling_rate:
        wav = torchaudio.functional.resample(wav, sr, sampling_rate)

    return wav


import TTS.tts.models.xtts as xtts_module
xtts_module.load_audio = patched_load_audio


# =========================
# ГОЛОС ДРУГА / XTTS
# =========================

class VoiceEngine:
    def __init__(self):
        if not VOICE_SAMPLE.exists():
            raise FileNotFoundError(
                f"Не найден файл голоса друга:\n{VOICE_SAMPLE}\n\n"
                f"Положи файл сюда:\nvoices/friend.wav"
            )

        print("Проверка CUDA для голоса:")
        print("CUDA:", torch.cuda.is_available())

        if torch.cuda.is_available():
            print("GPU:", torch.cuda.get_device_name(0))
            self.device = "cuda"
        else:
            self.device = "cpu"

        print("Загружаю XTTS v2...")
        self.tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
        self.tts.to(self.device)

    def clean_text(self, text: str) -> str:
        text = str(text).strip()
        text = re.sub(r"[\u4e00-\u9fff]+", "", text)
        text = re.sub(r"[*_`#>\[\]{}]", "", text)
        text = text.replace("\\", "")
        text = text.replace("ё", "е")
        return text

    def split_text(self, text: str, max_len=600):
        text = self.clean_text(text)
        parts = re.split(r"(?<=[.!?])\s+", text)

        chunks = []
        current = ""

        for part in parts:
            if len(current) + len(part) <= max_len:
                current += " " + part
            else:
                if current.strip():
                    chunks.append(current.strip())
                current = part

        if current.strip():
            chunks.append(current.strip())

        return chunks

    def speak(self, text: str):
        text = self.clean_text(text)

        if not text:
            return

        print(f"\nФантик: {text}\n")

        try:
            for i, chunk in enumerate(self.split_text(text)):
                check_stop()

                out_path = OUTPUT_DIR / f"voice_{int(time.time() * 1000)}_{i}.wav"

                self.tts.tts_to_file(
                    text=chunk,
                    speaker_wav=str(VOICE_SAMPLE),
                    language="ru",
                    file_path=str(out_path),
                )

                audio, sr = sf.read(str(out_path), dtype="float32")
                sd.play(audio, sr)
                sd.wait()

        except KeyboardInterrupt:
            sd.stop()
            raise

        except Exception as e:
            print(f"[Ошибка XTTS]: {e}")


# =========================
# СЛУХ / WHISPER GPU
# =========================

class Listener:
    def __init__(self):
        print("Загружаю Whisper...")

        if torch.cuda.is_available():
            self.model = WhisperModel(
                "base",
                device="cuda",
                compute_type="float16",
            )
        else:
            self.model = WhisperModel(
                "base",
                device="cpu",
                compute_type="int8",
            )

        self.vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)

    def record_until_silence(self):
        print("\nСлушаю...")

        frame_size = int(SAMPLE_RATE * FRAME_DURATION_MS / 1000)
        audio_queue = queue.Queue()
        frames = []

        started = False
        silence_start = None
        start_time = time.time()

        def callback(indata, frames_count, time_info, status):
            if status:
                print(status)
            audio_queue.put(indata.copy())

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=frame_size,
            callback=callback,
        ):
            while True:
                check_stop()

                if time.time() - start_time > MAX_RECORD_SECONDS:
                    print("Лимит записи.")
                    break

                try:
                    data = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                raw = data.tobytes()
                is_speech = self.vad.is_speech(raw, SAMPLE_RATE)

                if is_speech:
                    started = True
                    silence_start = None
                    frames.append(raw)
                else:
                    if started:
                        frames.append(raw)

                        if silence_start is None:
                            silence_start = time.time()
                        elif time.time() - silence_start > SILENCE_AFTER_SPEECH_SEC:
                            break

        if not frames:
            return None

        with wave.open(str(TEMP_WAV), "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(b"".join(frames))

        return TEMP_WAV

    def listen(self):
        wav_path = self.record_until_silence()

        if not wav_path:
            return ""

        segments, _ = self.model.transcribe(
            str(wav_path),
            language="ru",
            vad_filter=True,
            beam_size=1,
        )

        text = " ".join(seg.text.strip() for seg in segments).strip()
        print(f"Ты сказал: {text}")
        return text


# =========================
# ЗРЕНИЕ / ЭКРАН
# =========================

def take_screenshot(path=SCREENSHOT_PATH):
    check_stop()

    with mss() as sct:
        monitor = sct.monitors[1]
        shot = sct.grab(monitor)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        img.save(path)

    return str(path)


def see_screen(question="Что ты видишь на экране? Ответь кратко по-русски."):
    img_path = take_screenshot()

    response = ollama.chat(
        model=VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": question,
                "images": [img_path],
            }
        ],
        keep_alive="30m",
        options={
            "temperature": 0.2,
            "num_predict": 350,
        },
    )

    return response["message"]["content"].strip()


def list_windows():
    windows = []

    for w in gw.getAllWindows():
        title = w.title.strip()
        if title:
            windows.append({
                "title": title,
                "left": w.left,
                "top": w.top,
                "width": w.width,
                "height": w.height,
            })

    if not windows:
        return "Окон не вижу."

    lines = ["Открытые окна:"]
    for i, w in enumerate(windows[:20], 1):
        lines.append(
            f"{i}. {w['title']} "
            f"({w['left']}, {w['top']}, {w['width']}x{w['height']})"
        )

    return "\n".join(lines)


def focus_window(title_part):
    title_part = title_part.lower().strip()

    for w in gw.getAllWindows():
        if title_part in w.title.lower():
            try:
                w.activate()
                return f"Переключился на окно: {w.title}"
            except Exception as e:
                return f"Нашел окно, но не смог активировать: {e}"

    return f"Не нашел окно по названию: {title_part}"


# =========================
# МЫШЬ / КЛАВА
# =========================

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
    return "Вставил текст."


def keyboard_press(key):
    pyautogui.press(key)
    return f"Нажал клавишу: {key}."


def keyboard_hotkey(*keys):
    pyautogui.hotkey(*keys)
    return f"Нажал комбинацию: {' + '.join(keys)}."


def locate_button(template_path):
    if not os.path.exists(template_path):
        return f"Не найден файл шаблона кнопки: {template_path}"

    try:
        pos = pyautogui.locateCenterOnScreen(template_path, confidence=0.8)
    except Exception as e:
        return f"Не смог искать кнопку: {e}"

    if pos:
        return f"Нашел кнопку в координатах: {pos.x}, {pos.y}"

    return "Кнопку на экране не нашел."


def click_button(template_path):
    if not os.path.exists(template_path):
        return f"Не найден файл шаблона кнопки: {template_path}"

    try:
        pos = pyautogui.locateCenterOnScreen(template_path, confidence=0.8)
    except Exception as e:
        return f"Не смог искать кнопку: {e}"

    if not pos:
        return "Кнопку на экране не нашел."

    pyautogui.click(pos.x, pos.y)
    return f"Нашел и кликнул кнопку: {pos.x}, {pos.y}"


# =========================
# ФАЙЛЫ C И D
# =========================

def search_files(query, roots=("C:/", "D:/"), max_results=20):
    query = query.lower().strip()
    results = []

    skip_dirs = {
        "Windows",
        "$Recycle.Bin",
        "System Volume Information",
        "ProgramData",
        "AppData",
        "node_modules",
        ".git",
        "__pycache__",
        "venv",
    }

    for root in roots:
        check_stop()

        if not os.path.exists(root):
            continue

        for current_root, dirs, files in os.walk(root):
            check_stop()

            dirs[:] = [d for d in dirs if d not in skip_dirs]

            for name in files + dirs:
                if query in name.lower():
                    results.append(os.path.join(current_root, name))

                    if len(results) >= max_results:
                        return results

    return results


def find_file_answer(query):
    if not query:
        return "Скажи, что именно искать."

    results = search_files(query)

    if not results:
        return f"Не нашел ничего по запросу: {query}"

    lines = [f"Нашел по запросу '{query}':"]
    for i, path in enumerate(results, 1):
        lines.append(f"{i}. {path}")

    return "\n".join(lines)


def open_found_file(query):
    if not query:
        return "Скажи, что именно открыть."

    results = search_files(query, max_results=1)

    if not results:
        return f"Не нашел файл или папку по запросу: {query}"

    path = results[0]
    os.startfile(path)
    return f"Открыл: {path}"


# =========================
# PAINT DEMO
# =========================

def open_paint_and_draw_simple():
    subprocess.Popen("mspaint", shell=True)
    time.sleep(2)

    pyautogui.hotkey("win", "up")
    time.sleep(0.5)

    # простая рожица
    pyautogui.moveTo(500, 350, duration=0.2)
    pyautogui.dragTo(650, 350, duration=0.4, button="left")
    pyautogui.dragTo(650, 500, duration=0.4, button="left")
    pyautogui.dragTo(500, 500, duration=0.4, button="left")
    pyautogui.dragTo(500, 350, duration=0.4, button="left")

    pyautogui.moveTo(540, 400, duration=0.1)
    pyautogui.dragTo(560, 400, duration=0.1, button="left")

    pyautogui.moveTo(600, 400, duration=0.1)
    pyautogui.dragTo(620, 400, duration=0.1, button="left")

    pyautogui.moveTo(545, 460, duration=0.1)
    pyautogui.dragTo(620, 460, duration=0.3, button="left")

    return "Открыл Paint и нарисовал простую рожу."


# =========================
# КОМАНДЫ ПК
# =========================

def extract_after(text, phrases):
    result = text

    for phrase in phrases:
        result = result.replace(phrase, "")

    return result.strip()


def run_pc_action(user_text: str):
    text = user_text.lower().strip()

    if any(word in text for word in DANGEROUS_WORDS):
        return "Это опасная команда. Такое без отдельного подтверждения не делаю."

    # ===== PAINT / РИСОВАНИЕ =====
    paint_words = ["paint", "паинт", "пейнт", "поинт", "mspaint", "пэйнт"]
    draw_words = ["нарисуй", "рисуй", "нарисовать"]

    if any(w in text for w in paint_words) or ("нарисуй" in text and "paint" in text):
        if any(w in text for w in draw_words):
            return open_paint_and_draw_simple()
        subprocess.Popen("mspaint", shell=True)
        return "Открыл Paint."

    if "нарисуй" in text:
        return open_paint_and_draw_simple()

    # ===== ЭКРАН =====
    if "что ты видишь" in text or "посмотри экран" in text or "что на экране" in text:
        return see_screen("Что видно на экране? Ответь по-русски, кратко и по делу.")

    if "прочитай экран" in text or "прочитай интерфейс" in text:
        return see_screen("Прочитай важный текст и элементы интерфейса на экране. Ответь по-русски.")

    if "какие окна" in text or "список окон" in text or "открытые окна" in text:
        return list_windows()

    # ===== ФАЙЛЫ =====
    if "найди файл" in text or "найди папку" in text:
        query = extract_after(text, ["найди файл", "найди папку"])
        return find_file_answer(query)

    if "открой файл" in text or "открой папку" in text:
        query = extract_after(text, ["открой файл", "открой папку"])
        return open_found_file(query)

    # ===== КЛАВИАТУРА / МЫШЬ =====
    if "кликни" in text:
        return mouse_click()

    if "нажми enter" in text or "нажми энтер" in text:
        return keyboard_press("enter")

    if "нажми escape" in text or "нажми esc" in text:
        return keyboard_press("esc")

    if "нажми пробел" in text:
        return keyboard_press("space")

    if "вставь текст" in text:
        phrase = extract_after(text, ["вставь текст"])
        return keyboard_write(phrase)

    # ===== САЙТЫ / ПРОГРАММЫ =====
    if any(x in text for x in ["открой", "запусти", "включи"]):
        for key, url in SAFE_URLS.items():
            if key in text:
                webbrowser.open(url)
                return f"Открыл {key}."

        for key, app in SAFE_APPS.items():
            if key in text:
                subprocess.Popen(app, shell=True)
                return f"Запустил {key}."

    return None


# =========================
# МОЗГ
# =========================

SYSTEM_PROMPT = """
Ты Фантик — локальный голосовой кореш пользователя на его ПК.

Правила:
- Отвечай только на русском.
- Не используй китайский, английский или смесь языков.
- Не будь официальным ассистентом.
- Не говори "чем могу помочь", "это неприемлемо", "давай обсудим позитивное".
- Не морализируй.
- Можно материться естественно, если это подходит.
- Если пользователь матерится — не обижайся, отвечай живо.
- Если пользователь просит открыть сайт или программу — просто сделай.
- Если задача серьезная — объясняй нормально, по делу и понятно.
- Если пользователь говорит хуйню — можешь мягко подъебать, но помоги.
- Стиль: живой русский друг, прямой, полезный, с характером.
- Ответ не должен быть огромным, если пользователь не просил подробно.
"""


class Brain:
    def __init__(self):
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        print("Прогреваю Ollama...")
        ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": "Ответь одним словом: готов"}],
            keep_alive="30m",
            options={
                "num_predict": 10,
                "temperature": 0.7,
            },
        )

    def answer(self, user_text: str):
        pc_result = run_pc_action(user_text)

        if pc_result:
            return pc_result

        self.messages.append({"role": "user", "content": user_text})

        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=self.messages,
            keep_alive="30m",
            options={
                "temperature": 0.85,
                "top_p": 0.9,
                "num_ctx": 4096,
                "num_predict": 350,
            },
        )

        answer = response["message"]["content"].strip()
        answer = re.sub(r"[\u4e00-\u9fff]+", "", answer)

        self.messages.append({"role": "assistant", "content": answer})

        if len(self.messages) > 24:
            self.messages = [self.messages[0]] + self.messages[-16:]

        return answer


# =========================
# ЗАПУСК
# =========================

def main():
    print("Фантик Ultimate Bro Mode запускается...")
    print(f"Аварийная остановка: {STOP_HOTKEY}")

    voice = VoiceEngine()
    listener = Listener()
    brain = Brain()

    voice.speak("Я на месте. Говори.")

    while True:
        try:
            check_stop()

            user_text = listener.listen()

            if not user_text:
                continue

            lower = user_text.lower()

            if any(x in lower for x in ["отключись", "выключись", "стоп", "хватит", "закройся"]):
                voice.speak("Окей, отключаюсь.")
                break

            print("Фантик думает...")
            answer = brain.answer(user_text)
            voice.speak(answer)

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


if __name__ == "__main__":
    main()
