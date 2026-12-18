"""Download the speech models (about 2 GB). setup.bat runs this; running it again only gets what is missing."""
import hashlib
import subprocess
import sys
import urllib.request
from pathlib import Path

from faster_whisper import download_model

MODELS = Path(__file__).parent / "models"
VOICE = "en_GB-jenny_dioco-medium"
SPEAKER = "wespeaker_en_voxceleb_resnet34_LM.onnx"
SPEAKER_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/{SPEAKER}"
SPEAKER_SHA256 = "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"

MODELS.mkdir(exist_ok=True)

print("1/3 Sally's voice")
if not (MODELS / f"{VOICE}.onnx.json").exists():
    subprocess.run([sys.executable, "-m", "piper.download_voices", VOICE, "--data-dir", str(MODELS)], check=True)

print("2/3 Voice recognition")
if not (MODELS / SPEAKER).exists():
    data = urllib.request.urlopen(SPEAKER_URL, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != SPEAKER_SHA256:
        sys.exit("The voice recognition file doesn't match what was expected, so it was not saved.")
    (MODELS / SPEAKER).write_bytes(data)

print("3/3 Hearing (the biggest one, be patient)")
for name in ("base.en", "large-v3-turbo"):
    download_model(name, cache_dir=str(MODELS))
print("All models are ready.")
