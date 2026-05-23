import sounddevice as sd
import keyboard
from config import STOP_HOTKEY

STOP_REQUESTED = False

def emergency_stop():
    global STOP_REQUESTED
    STOP_REQUESTED = True
    try:
        sd.stop()
    except Exception:
        pass
    print(f"\n[СТОП] Нажат {STOP_HOTKEY}. Останавливаю Фантика.")

def setup_hotkey():
    try:
        keyboard.add_hotkey(STOP_HOTKEY, emergency_stop)
        print(f"Аварийная остановка: {STOP_HOTKEY}")
    except Exception as e:
        print(f"[WARN] Не смог повесить hotkey {STOP_HOTKEY}: {e}")

def check_stop():
    if STOP_REQUESTED:
        raise KeyboardInterrupt