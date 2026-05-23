import os
import re
import time

os.environ["COQUI_TOS_AGREED"] = "1"

import torch
import torchaudio
import soundfile as sf
import sounddevice as sd
import numpy as np

from TTS.api import TTS
from TTS.tts.configs.xtts_config import XttsConfig
from TTS.tts.models.xtts import XttsArgs, XttsAudioConfig
from TTS.config.shared_configs import BaseDatasetConfig

from config import VOICE_SAMPLE, OUTPUT_DIR
from runtime_stop import check_stop

torch.serialization.add_safe_globals([
    XttsConfig,
    XttsArgs,
    XttsAudioConfig,
    BaseDatasetConfig,
])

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

class VoiceEngine:
    def __init__(self):
        if not VOICE_SAMPLE.exists():
            raise FileNotFoundError(
                f"Не найден файл голоса друга:\n{VOICE_SAMPLE}\n\n"
                f"Положи файл сюда:\nvoices/friend.wav"
            )

        print("Проверка CUDA для голоса:")
        print("CUDA:", torch.cuda.is_available())

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cuda":
            print("GPU:", torch.cuda.get_device_name(0))

        print("Загружаю XTTS v2...")
        self.tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")
        self.tts.to(self.device)

    def clean_text(self, text: str) -> str:
        text = str(text).strip()
        text = re.sub(r"[\u4e00-\u9fff]+", "", text)
        text = re.sub(r"[*_`#>\[\]{}]", "", text)
        text = text.replace("\\", "/")
        text = text.replace("ё", "е")
        text = text.replace("Pоint", "Paint").replace("Pейнт", "Paint")
        text = re.sub(r"\s+", " ", text)
        return text

    def split_text(self, text: str, max_len=1200):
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

    def speak(self, text: str, interrupt_listener=None):
        text = self.clean_text(text)

        if not text:
            return

        print(f"\nФантик: {text}\n")

        interrupt_event = None
        try:
            if interrupt_listener is not None:
                interrupt_event = interrupt_listener.start_interrupt_watch()

            for i, chunk in enumerate(self.split_text(text)):
                check_stop()
                if interrupt_event is not None and interrupt_event.is_set():
                    sd.stop()
                    print("[Голос] Остановил речь по команде.")
                    return

                out_path = OUTPUT_DIR / f"voice_{int(time.time() * 1000)}_{i}.wav"

                try:
                    self.tts.tts_to_file(
                        text=chunk,
                        speaker_wav=str(VOICE_SAMPLE),
                        language="ru",
                        file_path=str(out_path),
                        split_sentences=False,
                    )
                except TypeError:
                    self.tts.tts_to_file(
                        text=chunk,
                        speaker_wav=str(VOICE_SAMPLE),
                        language="ru",
                        file_path=str(out_path),
                    )

                audio, sr = sf.read(str(out_path), dtype="float32")
                sd.play(audio, sr, blocking=False)

                duration = len(audio) / float(sr)
                started = time.time()
                while time.time() - started < duration:
                    check_stop()
                    if interrupt_event is not None and interrupt_event.is_set():
                        sd.stop()
                        print("[Голос] Остановил речь по команде.")
                        return
                    time.sleep(0.04)

                sd.wait()

        except KeyboardInterrupt:
            sd.stop()
            raise

        except Exception as e:
            print(f"[Ошибка XTTS]: {e}")

        finally:
            if interrupt_listener is not None:
                interrupt_listener.stop_interrupt_watch()
