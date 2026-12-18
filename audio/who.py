"""Who is talking? Learns the owner's voice and recognises it. Runs on this PC.

This keeps other people, the TV and streams from being answered. It is not a
lock: a good recording could fool it, so risky actions still need a click.
"""
from pathlib import Path

import numpy as np
import sherpa_onnx

ROOT = Path(__file__).parent.parent
MODEL = ROOT / "models" / "wespeaker_en_voxceleb_resnet34_LM.onnx"
FILE = ROOT / "voiceprint.npy"
RATE = 16000
SAME = 0.42         # how alike two clips must be to count as the same person (tested on real speakers)
SAME_SHORT = 0.30   # a quick "yes" carries less of a voice, so ask for less
SHORT = 1.0         # seconds


class VoiceID:
    def __init__(self):
        self.model = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=2))
        self.owner = np.load(FILE) if FILE.exists() else None

    def print_of(self, audio) -> np.ndarray:
        """The voice in a clip as a list of numbers. The sound can't be rebuilt from it."""
        stream = self.model.create_stream()
        stream.accept_waveform(RATE, audio)
        stream.input_finished()
        found = np.array(self.model.compute(stream))
        return found / np.linalg.norm(found)

    def likeness(self, audio) -> float:
        return float(self.print_of(audio) @ self.owner)

    def is_owner(self, audio) -> bool:
        """True if this is the owner, or if no voice has been learned yet."""
        if self.owner is None:
            return True
        if len(audio) < 0.3 * RATE:
            return False
        return self.likeness(audio) >= (SAME_SHORT if len(audio) < SHORT * RATE else SAME)

    def learn(self, clips: list) -> bool:
        """Learn the owner from several clips. False if they don't sound like one person."""
        prints = np.array([self.print_of(c) for c in clips])
        middle = prints.mean(0) / np.linalg.norm(prints.mean(0))
        if (prints @ middle).min() < 0.5:
            return False
        self.owner = middle
        np.save(FILE, middle)
        return True

    def forget(self):
        self.owner = None
        FILE.unlink(missing_ok=True)
