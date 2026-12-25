"""Runs one transcription and exits:  python -m app.ocr.speech_worker sound.npy ur models/speech

Two models listen. The sound model (Omnilingual ASR) hears which language is spoken and which sounds; Whisper writes sentences. For Urdu both are joined.
If only Whisper has been downloaded, it works alone. The models are loaded one after the other, so a laptop with 8 GB of memory can run them.
"""
import gc
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np
import sherpa_onnx

RATE = 16000
CHUNK = 20  # seconds. Whisper looks at 30 at most
SOUND_MODEL = "sounds.int8.onnx"


def pieces(sound: np.ndarray, folder: Path) -> list[np.ndarray]:
    """Only the parts where someone speaks, joined into chunks of up to 20 seconds."""
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(folder / "silero_vad.onnx")
    cfg.silero_vad.threshold = 0.35
    cfg.silero_vad.min_silence_duration = 0.5
    cfg.silero_vad.min_speech_duration = 0.2
    cfg.silero_vad.max_speech_duration = CHUNK - 2
    cfg.sample_rate = RATE
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=400)
    for i in range(0, len(sound), 512):
        chunk = sound[i: i + 512]
        vad.accept_waveform(np.pad(chunk, (0, 512 - len(chunk))))
    vad.flush()
    spans = []
    while not vad.empty():
        s = vad.front
        spans.append((max(0, s.start - RATE // 4), min(len(sound), s.start + len(s.samples) + RATE // 3)))
        vad.pop()
    out: list[list[int]] = []
    for a, b in spans:
        if out and b - out[-1][0] <= CHUNK * RATE and a - out[-1][1] < 3 * RATE:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [sound[a: b] for a, b in out]


def loop(text: str) -> bool:
    """A model that repeats itself has stopped listening."""
    w = text.split()
    return len(w) >= 12 and len(set(w)) / len(w) < 0.25


def louder(sound: np.ndarray) -> np.ndarray:
    """Quiet microphones: bring normal speech, not one loud knock, to a good level."""
    level = float(np.percentile(np.abs(sound), 99.5)) if len(sound) else 0.0
    return np.clip(sound * min(0.5 / level, 15), -1, 1) if 0 < level < 0.25 else sound


def hear(parts: list[np.ndarray], folder: Path) -> list[str]:
    """What the sound model hears, in whatever script it chooses (Urdu often comes out in Hindi letters)."""
    import onnxruntime as ort

    o = ort.SessionOptions()
    o.enable_cpu_mem_arena = False
    o.intra_op_num_threads = max(1, min(8, os.cpu_count() or 2))
    o.log_severity_level = 3
    model = ort.InferenceSession(str(folder / SOUND_MODEL), o, providers=["CPUExecutionProvider"])
    letter = {}
    for line in (folder / "sounds-tokens.txt").read_text(encoding="utf-8").split("\n"):
        if line:
            a, _, b = line.rpartition(" ")
            letter[int(b)] = a or " "
    out = []
    for p in parts:
        p = (p - p.mean()) / (p.std() + 1e-7)
        best = model.run(None, {model.get_inputs()[0].name: p[None].astype(np.float32)})[0][0].argmax(1)
        keep = (best != 0) & np.r_[True, best[1:] != best[:-1]]
        out.append(re.sub(r"\s+", " ", "".join(letter.get(int(i), "") for i in best[keep]).replace("▁", " ")).strip())
    return out


def share(text: str, script: str) -> float:
    letters = [c for c in text if c.isalpha()]
    return sum(script in unicodedata.name(c, "") for c in letters) / len(letters) if letters else 0.0


def run(sound: np.ndarray, language: str, folder: Path, short: bool = False) -> dict:
    """`short`: a number, a date or a phone number. The sound model alone is enough for these and answers sooner."""
    parts = pieces(louder(sound), folder)
    if not parts:
        return {"text": "", "language": language}
    heard = hear(parts, folder) if (folder / SOUND_MODEL).exists() else []
    gc.collect()
    if heard and any(heard):
        english = share(" ".join(heard), "LATIN") > 0.5
        language = "en" if english else "ur" if language == "en" else language  # people often speak another language than the one on the screen
    if language in ("sd", "ps") and heard and share(" ".join(heard), "ARABIC") > 0.7:
        return {"text": " ".join(x for x in heard if x), "language": language}  # Whisper hardly knows these two
    if short and heard and any(heard):
        if language != "ur":
            return {"text": " ".join(heard), "language": language}
        from .urdu_sounds import Joiner

        return {"text": " ".join(Joiner(folder / "urdu_words.txt").join(x, []) for x in heard if x), "language": language}

    from .whisper import Whisper

    model = Whisper(folder)
    looks = [model.look(p) for p in parts]
    model.encoder = None  # its memory is needed for the next step
    gc.collect()
    if not heard and language in ("en", "ur"):
        likely = np.mean([model.language(x)["en"] for x in looks])
        language = "en" if likely > (0.9 if language == "en" else 0.97) else "ur"
    joiner = None
    if language == "ur" and heard:
        from .urdu_sounds import Joiner

        joiner = Joiner(folder / "urdu_words.txt")
    texts = []
    for n, x in enumerate(looks):
        written = [(s, t) for s, t in model.write(x, language, width=4 if language != "en" else 3) if t and not loop(t)]
        t = joiner.join(heard[n], written) if joiner and heard[n] else written[0][1] if written else ""
        if t:
            texts.append(t)
    return {"text": " ".join(texts), "language": language}


def main() -> None:
    out = run(np.load(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), "short" in sys.argv[4:])
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
