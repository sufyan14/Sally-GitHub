"""Mouth: Piper text-to-speech, runs on this PC."""
import re
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from piper import PiperVoice

VOICE = Path(__file__).parent.parent / "models" / "en_GB-jenny_dioco-medium.onnx"


def speakable(text: str) -> str:
    """Drop things that sound silly out loud: links, markdown, emoji."""
    text = re.sub(r"https?://\S+", "the link", text)
    text = re.sub(r"[*_`#>|\[\]]", "", text)
    return re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", text).strip()


class Speaker:
    def __init__(self):
        self.voice = PiperVoice.load(str(VOICE))
        self.ends_at = self.started_at = 0.0
        self.loudness = []

    @property
    def speaking(self) -> bool:
        return time.time() < self.ends_at

    @property
    def level(self) -> float:
        """How loud she is at this moment, for the HUD."""
        now = int((time.time() - self.started_at) * 20)
        return self.loudness[now] if self.speaking and now < len(self.loudness) else 0.0

    def synth(self, text: str):
        chunks = list(self.voice.synthesize(text))
        return np.concatenate([c.audio_int16_array for c in chunks]), chunks[0].sample_rate

    def say(self, text: str, wait: bool = False):
        """Speak in the background, so the user can interrupt."""
        text = speakable(text)
        if not re.search(r"\w", text):
            return
        try:
            audio, rate = self.synth(text)
            sd.play(audio, rate)
            self.started_at = time.time()
            self.ends_at = self.started_at + len(audio) / rate
            step = rate // 20
            self.loudness = [min(1.0, float(np.abs(audio[i:i + step]).mean()) / 5000) for i in range(0, len(audio), step)]
            if wait:
                sd.wait()
        except Exception as e:  # e.g. headphones unplugged: keep going in text
            print(f"[voice] Couldn't speak: {e}")

    def stop(self):
        self.ends_at = 0.0
        sd.stop()
