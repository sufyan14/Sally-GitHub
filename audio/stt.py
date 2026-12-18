"""Ears: listen to the microphone, cut out each sentence, turn it into text.

All of this runs on this PC. Nothing heard here is sent anywhere by this file.
"""
import os
import queue
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from faster_whisper.vad import get_vad_model

from brain.prompts import NAME

MODELS = Path(__file__).parent.parent / "models"
RATE = 16000          # what Whisper and the speech detector expect
FRAME = 512           # samples per speech check (32 ms)
END_SILENCE = 0.8     # seconds of quiet that end a sentence
MAX_SENTENCE = 20     # seconds
# Without this, "Sally" is often heard as "Sadly" or dropped. Keep commands out of it:
# on noise, Whisper can repeat its hint as if it had been said.
HINT = f"{NAME} is my assistant. Hey {NAME}. {NAME}, hello."


def _small_whisper() -> WhisperModel:
    return WhisperModel("base.en", device="cpu", compute_type="int8", download_root=str(MODELS))


def _load_whisper() -> WhisperModel:
    """The strong model on the graphics card, or the small one on the processor if that fails."""
    try:
        for folder in (Path(sys.prefix) / "Lib/site-packages/nvidia").glob("*/bin"):
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"  # where CUDA's files are
        model = WhisperModel(os.getenv("WHISPER_MODEL", "large-v3-turbo"), device="cuda",
                             compute_type="int8_float16", download_root=str(MODELS))
        list(model.transcribe(np.zeros(RATE, "float32"), language="en")[0])  # fails here if CUDA is missing
        return model
    except Exception as e:
        print(f"[voice] Graphics card not available for hearing ({str(e)[:80]}), using the processor.")
        return _small_whisper()


class Ears:
    """Calls on_text(text, started_at, speech) for every sentence heard.

    accept(speech) can turn a voice away before its words are even worked out.
    """

    def __init__(self, on_text, light: bool = False, accept=lambda speech: True):
        self.on_text, self.accept = on_text, accept
        self.model = _small_whisper() if light else _load_whisper()
        self.vad = get_vad_model().session
        self.audio = queue.Queue()
        self.level = 0.0       # loudness, for the HUD
        self.hearing = False   # someone is talking right now
        self.working = True    # the microphone is delivering sound
        self.muted = False
        self.paused = False    # let go of the microphone completely

    def start(self, microphone: bool = True):
        threading.Thread(target=self._split_sentences, daemon=True).start()
        if microphone:
            threading.Thread(target=self._record, daemon=True).start()

    def _record(self):
        while True:
            if self.paused:
                time.sleep(0.2)
                continue
            try:
                with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=FRAME) as mic:
                    if not self.working:
                        print("[voice] Microphone is back.")
                    self.working = True
                    while not self.paused:
                        sound = mic.read(FRAME)[0][:, 0].copy()
                        self.audio.put(sound * 0 if self.muted else sound)
            except Exception as e:  # unplugged, or blocked in Windows privacy settings
                if self.working:
                    print(f"[voice] Microphone problem: {e}. Typing still works; I'll keep retrying.")
                self.working = False
                time.sleep(3)

    def _split_sentences(self):
        h = c = np.zeros((1, 1, 128), dtype="float32")
        tail = np.zeros(64, dtype="float32")
        before = deque(maxlen=int(0.5 * RATE / FRAME))  # keeps the first syllable
        sentence, voiced, loud, quiet, started = [], [], 0, 0, 0.0
        while True:
            frame = self.audio.get()
            self.level = min(1.0, float(np.sqrt(np.mean(frame ** 2))) * 9)
            self.hearing = bool(sentence)
            out, h, c = self.vad.run(None, {"input": np.concatenate([tail, frame])[None], "h": h, "c": c})
            tail = frame[-64:]
            talking = float(np.ravel(out)[0]) > (0.35 if sentence else 0.5)
            if not sentence:
                before.append(frame)
                loud = loud + 1 if talking else 0
                if loud >= 3:
                    sentence, voiced, quiet, started = list(before), list(before)[-3:], 0, time.time()
                continue
            sentence.append(frame)
            quiet = 0 if talking else quiet + 1
            if talking:
                voiced.append(frame)
            if quiet * FRAME >= END_SILENCE * RATE or len(sentence) * FRAME >= MAX_SENTENCE * RATE:
                speech = np.concatenate(voiced)
                text = self.transcribe(np.concatenate(sentence)) if self.accept(speech) else ""
                sentence, loud = [], 0
                before.clear()
                h = c = np.zeros((1, 1, 128), dtype="float32")
                if text:
                    self.on_text(text, started, speech)

    def transcribe(self, audio) -> str:
        segments, _ = self.model.transcribe(audio, language="en", beam_size=2, vad_filter=False,
                                            initial_prompt=HINT, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.7).strip()
