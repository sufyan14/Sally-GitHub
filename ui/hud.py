"""The HUD window. The page asks poll() for news; there is no web server or open port."""
import os
import threading
import time
import traceback
from pathlib import Path

import psutil
import webview

from brain.prompts import NAME
from tools import reminders

PAGE = Path(__file__).parent / "hud.html"


class Bridge:
    """The only things the page can do."""

    def __init__(self, sally):
        self._sally = sally  # underscore: hidden from the page
        self._stats = {}
        threading.Thread(target=self._measure, daemon=True).start()

    def _measure(self):
        while True:  # one steady thread: psutil measures processor use between calls on the same thread
            battery = psutil.sensors_battery()
            soon = sorted(reminders._load(), key=lambda r: r["due"])[:4]
            self._stats = {"cpu": psutil.cpu_percent(1), "ram": psutil.virtual_memory().percent,
                           "disk": psutil.disk_usage("C:\\").percent,
                           "battery": battery.percent if battery else None,
                           "reminders": [[r["due"][5:16].replace("T", " "), r["text"]] for r in soon]}
            time.sleep(1)

    def poll(self, seen: int) -> dict:
        s = self._sally
        return {"state": s.state(), "level": s.level(), "log": s.log[seen:], "seen": len(s.log),
                "question": s.question, "name": NAME,
                "knows_me": not s.who or s.who.owner is not None, "brain": s.brain.active, "muted": bool(s.ears and s.ears.muted),
                "mic": bool(s.ears and s.ears.working), "stats": self._stats}

    def send(self, text: str):
        if str(text).strip():
            self._sally.events.put(("typed", str(text).strip(), time.time()))

    def answer(self, question_id: int, allowed: bool):
        self._sally.events.put(("button", "y" if allowed is True else "n", question_id))

    def learn(self):
        self._sally.events.put(("learn", "", time.time()))

    def mute(self):
        if self._sally.ears:
            self._sally.ears.muted = not self._sally.ears.muted

    def hush(self):
        self._sally.hush()


def show(sally, work):
    """Open the window and run work() beside it. Returns when the window closes."""
    window = webview.create_window(NAME, str(PAGE), js_api=Bridge(sally), width=1280, height=800,
                                   min_size=(760, 560), background_color="#04090f")

    def run():
        try:
            work()
        except Exception:
            traceback.print_exc()
        window.destroy()

    # Closing the window must end everything at once, above all the microphone.
    window.events.closed += lambda: os._exit(0)
    webview.start(run)
