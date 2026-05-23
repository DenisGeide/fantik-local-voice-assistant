import time
import wave
import queue
import threading

import torch
import sounddevice as sd
import webrtcvad
from faster_whisper import WhisperModel

from config import (
    SAMPLE_RATE,
    CHANNELS,
    FRAME_DURATION_MS,
    VAD_AGGRESSIVENESS,
    SILENCE_AFTER_SPEECH_SEC,
    MAX_RECORD_SECONDS,
    TEMP_WAV,
    WHISPER_MODEL,
    INPUT_DEVICE_INDEX,
    INPUT_DEVICE_KEYWORDS,
    PRIMARY_WAKE_TITLE,
)
from runtime_stop import check_stop

class Listener:
    def __init__(self):
        print("Загружаю Whisper...")

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.compute_type = "float16" if self.device == "cuda" else "int8"
        self.model_name = WHISPER_MODEL if self.device == "cuda" else "small"
        self.model = self._load_model(self.model_name)
        self.input_device = self._select_input_device()

        self.vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)
        self.interrupt_words = {
            "стоп",
            "хватит",
            "молчи",
            "тихо",
            "погоди",
            "подожди",
            "не надо",
            "замолчи",
            "заткнись",
        }
        self._interrupt_active = threading.Event()
        self._interrupt_event = threading.Event()
        self._interrupt_thread = None
        self.initial_prompt = (
            f"{PRIMARY_WAKE_TITLE}. Окей компьютер. Компьютер. Открой VS Code. Запусти Telegram. Запусти Steam. "
            "Открой Яндекс Музыку. Открой Pornhub. Прочитай документ. "
            "Напиши сообщение. Диктуй сообщение. Найди файл. Нажми Enter. "
            "Начать работу. Помоги разобраться. Открой браузер."
        )
        self.hallucination_phrases = {
            "приятного аппетита",
            "до свидания",
            "до скорых встреч",
            "спасибо за просмотр",
            "субтитры сделал",
            "продолжение следует",
            "спасибо за внимание",
        }

    def _load_model(self, model_name):
        try:
            print(f"Whisper model: {model_name}")
            return WhisperModel(
                model_name,
                device=self.device,
                compute_type=self.compute_type,
            )
        except Exception as e:
            if model_name == "small":
                raise
            print(f"[WARN] Не смог загрузить Whisper {model_name}: {e}")
            print("Пробую Whisper small.")
            self.model_name = "small"
            return WhisperModel(
                "small",
                device=self.device,
                compute_type=self.compute_type,
            )

    def _select_input_device(self):
        if INPUT_DEVICE_INDEX not in (None, ""):
            try:
                index = int(INPUT_DEVICE_INDEX)
                print(f"Микрофон: device #{index} из FANTIK_INPUT_DEVICE")
                return index
            except ValueError:
                print(f"[WARN] FANTIK_INPUT_DEVICE должен быть числом, сейчас: {INPUT_DEVICE_INDEX}")

        try:
            devices = sd.query_devices()
        except Exception as e:
            print(f"[WARN] Не смог получить список микрофонов: {e}")
            return None

        fallback = None
        for index, device in enumerate(devices):
            if int(device.get("max_input_channels", 0)) <= 0:
                continue

            name = str(device.get("name", ""))
            name_lower = name.lower()
            if fallback is None:
                fallback = index

            if any(keyword in name_lower for keyword in INPUT_DEVICE_KEYWORDS):
                print(f"Микрофон: {name} (#{index})")
                return index

        if fallback is not None:
            print(f"Микрофон: устройство по умолчанию/первое доступное (#{fallback})")
            return fallback

        print("[WARN] Не нашел входной микрофон, использую системный default.")
        return None

    def _clean_transcript(self, text):
        text = " ".join(str(text).strip().split())
        lower = text.lower().replace("ё", "е").strip(" .,!?:;-")

        if lower in self.hallucination_phrases:
            print(f"[Слух] Отбросил похожую галлюцинацию Whisper: {text}")
            return ""

        return text

    def start_interrupt_watch(self):
        self._interrupt_event.clear()
        self._interrupt_active.set()

        if self._interrupt_thread and self._interrupt_thread.is_alive():
            return self._interrupt_event

        self._interrupt_thread = threading.Thread(target=self._interrupt_loop, daemon=True)
        self._interrupt_thread.start()
        return self._interrupt_event

    def stop_interrupt_watch(self):
        self._interrupt_active.clear()

    def _interrupt_loop(self):
        while self._interrupt_active.is_set() and not self._interrupt_event.is_set():
            try:
                text = self._record_interrupt_text()
                if text and any(word in text for word in self.interrupt_words):
                    print(f"[Прерывание] Услышал: {text}")
                    self._interrupt_event.set()
                    sd.stop()
                    return

            except Exception as e:
                print(f"[Прерывание] Не смог слушать во время речи: {e}")
                time.sleep(0.3)

    def _record_interrupt_text(self, max_seconds=2.2):
        frame_size = int(SAMPLE_RATE * FRAME_DURATION_MS / 1000)
        audio_queue = queue.Queue()
        frames = []
        started = False
        silence_start = None
        start_time = time.time()

        def callback(indata, frames_count, time_info, status):
            audio_queue.put(indata.copy())

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=frame_size,
            device=self.input_device,
            callback=callback,
        ):
            while self._interrupt_active.is_set() and not self._interrupt_event.is_set():
                if time.time() - start_time > max_seconds:
                    break

                try:
                    data = audio_queue.get(timeout=0.12)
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
                        elif time.time() - silence_start > 0.35:
                            break

        if not frames:
            return ""

        with wave.open(str(TEMP_WAV), "wb") as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(2)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(b"".join(frames))

        segments, _ = self.model.transcribe(
            str(TEMP_WAV),
            language="ru",
            vad_filter=True,
            beam_size=1,
            initial_prompt="стоп хватит молчи тихо погоди подожди",
            condition_on_previous_text=False,
        )
        return self._clean_transcript(" ".join(seg.text.strip() for seg in segments)).lower().replace("ё", "е")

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
            device=self.input_device,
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
            beam_size=5,
            initial_prompt=self.initial_prompt,
            condition_on_previous_text=False,
        )

        text = self._clean_transcript(" ".join(seg.text.strip() for seg in segments))
        print(f"Ты сказал: {text}")
        return text
