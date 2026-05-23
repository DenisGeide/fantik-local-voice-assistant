from mss import mss
from PIL import Image
import ollama
import pygetwindow as gw
import pyautogui
import re

from config import SCREENSHOT_PATH, VISION_MODEL
from runtime_stop import check_stop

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

def click_text_on_screen(label):
    img_path = take_screenshot()
    prompt = (
        f"Найди на скриншоте элемент с текстом или названием: {label}. "
        "Если видишь, ответь строго в формате: x=123 y=456. "
        "Если не видишь, ответь: not_found. Координаты нужны для клика мышью."
    )

    response = ollama.chat(
        model=VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt,
                "images": [img_path],
            }
        ],
        keep_alive="30m",
        options={
            "temperature": 0.1,
            "num_predict": 80,
        },
    )

    answer = response["message"]["content"].strip().lower()
    match = re.search(r"x\s*=\s*(\d+)\D+y\s*=\s*(\d+)", answer)
    if not match:
        return f"Не увидел на экране элемент: {label}."

    x = int(match.group(1))
    y = int(match.group(2))
    pyautogui.click(x, y)
    return f"Кликнул по {label}."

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
