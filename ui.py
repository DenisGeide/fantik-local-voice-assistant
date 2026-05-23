import queue
import sys
import threading
import time


NOISY_LINES = (
    "Text splitted to sentences",
    "Processing time:",
    "Real-time factor:",
    "The attention mask is not set",
)


class FantikUI:
    def __init__(self):
        self.queue = queue.Queue()
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.thread = None
        self.root = None
        self.status_var = None
        self.log_box = None
        self.pin_var = None
        self.pinned = True

    def start(self):
        if self.thread and self.thread.is_alive():
            return

        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(timeout=3)

    def log(self, text):
        text = str(text).strip()
        if not text:
            return
        if any(noisy in text for noisy in NOISY_LINES):
            return
        self.queue.put(("log", text))

    def status(self, text):
        self.queue.put(("status", str(text)))

    def stop(self):
        self.closed.set()
        self.queue.put(("close", ""))

    def _run(self):
        try:
            import tkinter as tk
            from tkinter import font
        except Exception as e:
            print(f"[UI] Не смог запустить окно: {e}", file=sys.__stdout__)
            self.ready.set()
            return

        self.root = tk.Tk()
        self.root.title("Фантик")
        self.root.geometry("640x520+44+44")
        self.root.configure(bg="#09090d")
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.88)

        try:
            self.root.overrideredirect(True)
        except Exception:
            pass

        self._try_windows_rounded_corners()

        base_font = font.Font(family="Segoe UI", size=10)
        title_font = font.Font(family="Segoe UI Semibold", size=18)
        small_font = font.Font(family="Segoe UI", size=9)

        frame = tk.Frame(self.root, bg="#181820", bd=0, highlightthickness=1, highlightbackground="#565665")
        frame.pack(fill="both", expand=True, padx=14, pady=14)

        header = tk.Frame(frame, bg="#181820")
        header.pack(fill="x", padx=20, pady=(18, 10))

        tk.Label(header, text="Фантик", bg="#181820", fg="#f7f7fb", font=title_font).pack(side="left")

        close = tk.Label(header, text="×", bg="#181820", fg="#b8b8c4", font=("Segoe UI", 18))
        close.pack(side="right", padx=(10, 0))
        close.bind("<Button-1>", lambda event: self.root.withdraw())

        self.pin_var = tk.StringVar(value="PIN")
        pin = tk.Label(
            header,
            textvariable=self.pin_var,
            bg="#2a2a34",
            fg="#f1f1f8",
            font=small_font,
            padx=10,
            pady=4,
        )
        pin.pack(side="right")
        pin.bind("<Button-1>", self._toggle_pin)

        self.status_var = tk.StringVar(value="запускаюсь")
        tk.Label(
            frame,
            textvariable=self.status_var,
            bg="#181820",
            fg="#9ee7ff",
            font=small_font,
            anchor="w",
        ).pack(fill="x", padx=22, pady=(0, 14))

        self.log_box = tk.Text(
            frame,
            bg="#101017",
            fg="#f3f3f8",
            relief="flat",
            bd=0,
            padx=16,
            pady=14,
            wrap="word",
            height=18,
            font=base_font,
            insertbackground="#ffffff",
        )
        self.log_box.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        self.log_box.tag_configure("file", foreground="#9ee7ff")
        self.log_box.tag_configure("speech", foreground="#d7d7ff")
        self.log_box.tag_configure("error", foreground="#ffb0b0")
        self.log_box.tag_configure("muted", foreground="#8c8c98")
        self.log_box.configure(state="disabled")

        self._drag = {"x": 0, "y": 0}
        for widget in (frame, header):
            widget.bind("<ButtonPress-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._drag_window)

        self.ready.set()
        self.root.after(80, self._pump)
        self.root.mainloop()

    def _try_windows_rounded_corners(self):
        try:
            import ctypes

            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            preference = ctypes.c_int(2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                33,
                ctypes.byref(preference),
                ctypes.sizeof(preference),
            )
        except Exception:
            pass

    def _start_drag(self, event):
        self._drag["x"] = event.x
        self._drag["y"] = event.y

    def _drag_window(self, event):
        if not self.root:
            return
        x = self.root.winfo_x() + event.x - self._drag["x"]
        y = self.root.winfo_y() + event.y - self._drag["y"]
        self.root.geometry(f"+{x}+{y}")

    def _toggle_pin(self, event=None):
        self.pinned = not self.pinned
        if self.root:
            self.root.attributes("-topmost", self.pinned)
        if self.pin_var:
            self.pin_var.set("PIN" if self.pinned else "FREE")

    def _tag_for(self, text):
        if text.startswith("[Поиск файлов]") or "Подробный путь" in text:
            return "file"
        if text.startswith("Ты сказал") or text.startswith("Фантик:"):
            return "speech"
        if "Ошибка" in text or text.startswith("[WARN]"):
            return "error"
        if text.startswith("[Сон]") or text.startswith("[Голос]"):
            return "muted"
        return None

    def _append_log(self, text):
        if not self.log_box:
            return
        stamp = time.strftime("%H:%M")
        tag = self._tag_for(text)
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"{stamp}  ", "muted")
        self.log_box.insert("end", f"{text}\n", tag)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _pump(self):
        while True:
            try:
                kind, text = self.queue.get_nowait()
            except queue.Empty:
                break

            if kind == "status" and self.status_var:
                self.status_var.set(text)
            elif kind == "log":
                self._append_log(text)
            elif kind == "close" and self.root:
                self.root.destroy()
                return

        if self.root and not self.closed.is_set():
            self.root.after(80, self._pump)


class UILogStream:
    def __init__(self, ui, original):
        self.ui = ui
        self.original = original
        self._buffer = ""

    def write(self, text):
        self.original.write(text)
        self.original.flush()

        self._buffer += text
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if line:
                self.ui.log(line)

    def flush(self):
        self.original.flush()
        if self._buffer.strip():
            self.ui.log(self._buffer.strip())
            self._buffer = ""


def install_ui_logging(ui):
    sys.stdout = UILogStream(ui, sys.__stdout__)
    sys.stderr = UILogStream(ui, sys.__stderr__)
