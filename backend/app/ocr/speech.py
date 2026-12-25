"""Voice to text on this computer (Whisper Turbo and Omnilingual ASR). Recordings never leave it.

If the speech model has not been downloaded, or nothing clear is heard, the recording is kept and a person writes it down. Words are never made up:
silence is removed first, because speech models tend to invent words when nobody is speaking.
"""
import io
import json
import logging
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import numpy as np

from ..config import BACKEND_DIR, get_settings

log = logging.getLogger("azad_ledger.speech")
RATE = 16000
MAX_SECONDS = 300
FILES = ("turbo-encoder.int8.onnx", "turbo-decoder.int8.onnx", "turbo-tokens.txt")
BETTER = ("sounds.int8.onnx", "sounds-tokens.txt")  # the second model, which makes Urdu much more accurate
WAITING = "AWAITING_HUMAN_TRANSCRIPTION"
_one_at_a_time = threading.Lock()  # the model needs up to 3 GB of memory while it runs


def available() -> bool:
    return get_settings().stt_provider != "off" and all((get_settings().models_dir / "speech" / f).exists() for f in FILES)


def better() -> bool:
    return available() and all((get_settings().models_dir / "speech" / f).exists() for f in BETTER)


def decode(data: bytes) -> np.ndarray:
    """Any browser recording (webm, mp4, ogg, wav) to 16 kHz mono."""
    import av

    parts = []
    with av.open(io.BytesIO(data)) as box:
        to_mono = av.AudioResampler(format="flt", layout="mono", rate=RATE)
        for frame in box.decode(audio=0):
            parts += [f.to_ndarray().reshape(-1) for f in to_mono.resample(frame)]
            if sum(map(len, parts)) > MAX_SECONDS * RATE:
                break
        parts += [f.to_ndarray().reshape(-1) for f in to_mono.resample(None)]
    return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)


def transcribe(data: bytes, language: str, *, short: bool = False) -> tuple[str | None, str]:
    """Returns (text or None, method). The text is a draft for the worker to check."""
    if not available():
        return None, WAITING
    try:
        sound = decode(data)
        if len(sound) < RATE // 2:
            return None, WAITING
        with tempfile.TemporaryDirectory() as d, _one_at_a_time:
            f = Path(d) / "sound.npy"
            np.save(f, sound)
            # A separate process gives the memory back afterwards and keeps the two model runtimes apart on Windows.
            done = subprocess.run([sys.executable, "-m", "app.ocr.speech_worker", str(f), language, str(get_settings().models_dir / "speech"), *(["short"] if short else [])], cwd=BACKEND_DIR, capture_output=True, timeout=600)
        if done.returncode:
            log.error("speech worker failed: %s", done.stderr.decode("utf-8", "replace")[-400:])
            return None, WAITING
        text = json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])["text"].strip()
        return (text, "AUTOMATIC_UNVERIFIED") if text else (None, WAITING)
    except Exception:
        log.exception("voice to text failed; a person will listen")
        return None, WAITING
