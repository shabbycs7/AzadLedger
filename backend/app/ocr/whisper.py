"""Whisper with a careful search. Same model files as before, but it hears far more than the simple reader did:

  * it can tell which language is spoken, instead of trusting the language of the screen
  * it follows several possible sentences at once and keeps the most likely one (beam search)
  * for Urdu, Sindhi and Pashto it can only answer in that script
"""
import base64
import os
import re
import unicodedata
from pathlib import Path

import numpy as np
import onnxruntime as ort

RATE, HOP, WINDOW, MELS = 16000, 160, 400, 128
START, END, TRANSCRIBE, NO_TIMES = 50258, 50257, 50360, 50364
LANGUAGE = {"en": 50259, "ur": 50290, "hi": 50276, "sd": 50332, "ps": 50340, "pa": 50321}


def mel_filters() -> np.ndarray:
    """The Slaney mel scale that Whisper was trained with."""
    def to_mel(f: np.ndarray) -> np.ndarray:
        return np.where(f >= 1000, 15 + np.log(np.maximum(f, 1) / 1000) / (np.log(6.4) / 27), f / (200 / 3))

    def to_hz(m: np.ndarray) -> np.ndarray:
        return np.where(m >= 15, 1000 * np.exp((np.log(6.4) / 27) * (m - 15)), m * 200 / 3)

    freqs = np.linspace(0, RATE / 2, WINDOW // 2 + 1)
    edges = to_hz(np.linspace(to_mel(np.array(0.0)), to_mel(np.array(RATE / 2)), MELS + 2))
    ramps = edges[:, None] - freqs[None]
    width = np.diff(edges)
    return (np.maximum(0, np.minimum(-ramps[:-2] / width[:-1, None], ramps[2:] / width[1:, None])) * (2 / (edges[2:] - edges[:-2]))[:, None]).astype(np.float32)


def picture(sound: np.ndarray, seconds: int = 30) -> np.ndarray:
    """The log-mel picture of the sound, which is what the model looks at."""
    x = np.zeros(seconds * RATE, np.float32)
    x[: min(len(sound), len(x))] = sound[: len(x)]
    x = np.pad(x, WINDOW // 2, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(x, WINDOW)[::HOP][:-1]
    window = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(WINDOW) / WINDOW)
    power = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
    m = np.log10(np.maximum(mel_filters() @ power.T.astype(np.float32), 1e-10))
    return ((np.maximum(m, m.max() - 8) + 4) / 4).astype(np.float32)[None]


def free_length(file: bytes) -> tuple[bytes, bool]:
    """The published file fixes the length of the decoder's memory at 448 steps, and copies all of it at every step. Naming that length instead of fixing it
    changes three bytes in four places and nothing in the results, and makes each step almost twice as fast."""
    b, n = bytearray(file), 0
    for m in re.finditer(rb"n_layer_self_[kv]_cache", file):
        at = file.find(b"\x08\xc0\x03", m.end(), m.end() + 40)
        if at > 0:
            b[at: at + 3] = b"\x12\x01x"
            n += 1
    return (bytes(b), True) if n == 4 else (file, False)


def log_share(y: np.ndarray) -> np.ndarray:
    y = y - y.max(-1, keepdims=True)
    return y - np.log(np.exp(y).sum(-1, keepdims=True))


class Whisper:
    def __init__(self, folder: Path, name: str = "turbo", threads: int = 0) -> None:
        o = ort.SessionOptions()
        o.intra_op_num_threads = threads or max(1, min(8, os.cpu_count() or 2))
        o.log_severity_level = 3
        self.encoder = ort.InferenceSession(str(folder / f"{name}-encoder.int8.onnx"), o, providers=["CPUExecutionProvider"])
        file, self.grows = free_length((folder / f"{name}-decoder.int8.onnx").read_bytes())
        self.decoder = ort.InferenceSession(file, o, providers=["CPUExecutionProvider"])
        del file
        self.token = {}
        for line in (folder / f"{name}-tokens.txt").read_text(encoding="utf-8").splitlines():
            if " " in line:
                a, b = line.rsplit(" ", 1)
                self.token[int(b)] = base64.b64decode(a)
        self.size = 51866
        self.layers = self.encoder.get_outputs()[0].shape[0]
        quiet = np.zeros(self.size, bool)
        quiet[NO_TIMES - 107:] = True  # everything that is not text
        quiet[END] = False
        meta = self.encoder.get_modelmeta().custom_metadata_map
        quiet[[int(i) for i in meta["non_speech_tokens"].split(",") if i]] = True
        foreign = quiet.copy()
        for i, b in self.token.items():
            try:
                if any(ch.isalpha() and "ARABIC" not in unicodedata.name(ch, "") for ch in b.decode("utf-8")):
                    foreign[i] = True
            except UnicodeDecodeError:
                if b[:1] and b.lstrip(b" ")[:1] in (b"\xe0", b"\xe3", b"\xe4", b"\xe5", b"\xe6", b"\xe7", b"\xe8", b"\xe9", b"\xd0", b"\xd1", b"\xce", b"\xc3"):  # Devanagari, Chinese, Cyrillic, Greek ...
                    foreign[i] = True
        self.closed = {"en": quiet, "arabic": foreign}
        self.first_only = [220, END]

    def look(self, sound: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return tuple(self.encoder.run(None, {"mel": picture(sound)}))  # type: ignore[return-value]

    def step(self, tokens: np.ndarray, own: tuple[np.ndarray, np.ndarray], heard: tuple[np.ndarray, np.ndarray], at: int) -> tuple[np.ndarray, tuple[np.ndarray, np.ndarray]]:
        y, k, v = self.decoder.run(None, {"tokens": tokens, "in_n_layer_self_k_cache": own[0], "in_n_layer_self_v_cache": own[1], "n_layer_cross_k": heard[0], "n_layer_cross_v": heard[1], "offset": np.array([at], np.int64)})
        return y, (k, v)

    def _empty(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        size = 64 if self.grows else 448
        return np.zeros((self.layers, n, size, 1280), np.float32), np.zeros((self.layers, n, size, 1280), np.float32)

    def language(self, heard: tuple[np.ndarray, np.ndarray]) -> dict[str, float]:
        """How likely each language is, judged by the sound alone."""
        y, _ = self.step(np.array([[START]]), self._empty(1), heard, 0)
        y = log_share(y[0, -1][list(LANGUAGE.values())])
        return dict(zip(LANGUAGE, np.exp(y).tolist()))

    def words(self, ids: list[int]) -> str:
        return re.sub(r"\s+", " ", b"".join(self.token.get(i, b"") for i in ids).decode("utf-8", "ignore")).strip()

    def write(self, heard: tuple[np.ndarray, np.ndarray], language: str, *, width: int = 4, limit: int = 220) -> list[tuple[float, str]]:
        """The most likely sentences, best first, each with its score."""
        closed = self.closed["en" if language == "en" else "arabic"]
        begin = [START, LANGUAGE[language], TRANSCRIBE, NO_TIMES]
        y, own = self.step(np.array([begin], np.int64), self._empty(1), heard, 0)
        p = log_share(np.where(closed, -1e9, y[0, -1]))
        p[self.first_only] = -1e9
        first = np.argsort(-p)[:width]
        lines, scores = [[int(i)] for i in first], np.array([p[i] for i in first])
        own = tuple(np.repeat(x, len(lines), 1) for x in own)  # type: ignore[assignment]
        wide = tuple(np.repeat(x, len(lines), 1) for x in heard)
        done: list[tuple[float, list[int]]] = []
        at = len(begin)
        for _ in range(limit):
            if at >= own[0].shape[2]:
                own = tuple(np.pad(x, ((0, 0), (0, 0), (0, 64), (0, 0))) for x in own)  # type: ignore[assignment]
            y, own = self.step(np.array([[x[-1]] for x in lines], np.int64), own, wide, at)  # type: ignore[arg-type]
            at += 1
            p = log_share(np.where(closed, -1e9, y[:, -1]))
            for n, x in enumerate(lines):  # never the same four pieces again
                for k in range(len(x) - 3):
                    if x[k: k + 3] == x[-3:]:
                        p[n, x[k + 3]] = -1e9
            total = p + scores[:, None]
            lines2, scores2, keep = [], [], []
            top = np.argpartition(-total, 2 * width, axis=None)[: 2 * width]
            for b in top[np.argsort(-total.ravel()[top])]:
                n, i = divmod(int(b), p.shape[1])
                if i == END:
                    done.append((float(total[n, i]) / (len(lines[n]) + 1), lines[n]))
                elif len(lines2) < width:
                    lines2.append([*lines[n], i])
                    scores2.append(total[n, i])
                    keep.append(n)
            if len(done) >= width or not lines2 or at >= 446:
                break
            if done and max(scores2) / (len(lines2[0]) + 1) < max(d[0] for d in done) - 0.12:  # nothing still open can win
                break
            lines, scores = lines2, np.array(scores2)
            if keep != list(range(len(keep))) or len(keep) != own[0].shape[1]:
                own = tuple(x[:, keep] for x in own)  # type: ignore[assignment]
            wide = wide if wide[0].shape[1] == len(keep) else tuple(x[:, : len(keep)] for x in wide)
        done = done or [(float(s) / len(x), x) for s, x in zip(scores, lines)]
        return [(s, self.words(x)) for s, x in sorted(done, key=lambda d: -d[0])]
