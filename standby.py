"""Standby: waits for "wake up Sally", then starts her. Runs hidden from Windows sign-in.

Everything it hears is checked on this PC and thrown away. Nothing is saved or sent.
"""
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).parent
if sys.stdout is None:  # no terminal: keep errors, never what was heard
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
    sys.stderr = open(HERE / "standby-errors.log", "w", encoding="utf-8", buffering=1)

from audio.stt import Ears
from main import CALLED, only_one

WAKE = re.compile(r"\b(wake|woke|waking|wait) ?up\b", re.I)


def is_wake_call(text: str) -> bool:
    """"Wake up Sally" or "Sally, wake up", and little else, so chatting about it doesn't count."""
    return bool(WAKE.search(text) and CALLED.search(text)) and len(text.split()) <= 6


def main():
    if not only_one("SallyStandby"):
        return
    called = threading.Event()
    ears = Ears(lambda text, *_: called.set() if is_wake_call(text) else None, light=True)
    ears.start()
    while True:
        called.wait()
        ears.paused = True  # she listens for herself while she is open
        subprocess.run([sys.executable, str(HERE / "main.py")], cwd=HERE)
        called.clear()
        ears.paused = False


if __name__ == "__main__":
    main()
