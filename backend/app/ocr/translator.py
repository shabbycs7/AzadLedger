"""Urdu, Sindhi and Pashto to English on this computer (NLLB-200, 600M). Nothing is sent to the internet.

A translation is only ever a help for reading. The original words are always kept and shown with it.
"""
import gc
import heapq
import logging
import re
import threading
import time
import unicodedata
from pathlib import Path

import numpy as np

from ..config import get_settings

log = logging.getLogger("azad_ledger.translate")
FILES = ("encoder.onnx", "decoder.onnx", "cache_initializer.onnx", "embed_and_lm_head.onnx", "words.model")
FROM = {"ur": "urd_Arab", "sd": "snd_Arab", "ps": "pbt_Arab"}
CODES = {"eng_Latn": 256047, "pbt_Arab": 256143, "snd_Arab": 256158, "urd_Arab": 256190}  # places in the model's word list
END, UNKNOWN, LAYERS, IDLE = 2, 3, 12, 300


def folder() -> Path:
    return get_settings().models_dir / "translate"


def available() -> bool:
    return get_settings().translate_provider != "off" and all((folder() / f).exists() for f in FILES)


class Words:
    """Splits text into the pieces the model knows (byte-pair encoding, same result as the SentencePiece library)."""

    def __init__(self, path: Path) -> None:
        data, i = path.read_bytes(), 0

        def number(buf: bytes, at: int) -> tuple[int, int]:
            n = shift = 0
            while True:
                b = buf[at]
                n |= (b & 127) << shift
                at, shift = at + 1, shift + 7
                if b < 128:
                    return n, at

        self.pieces: list[str] = []
        self.score: dict[str, float] = {}
        self.place: dict[str, int] = {}
        while i < len(data):
            tag, i = number(data, i)
            if tag & 7 != 2:
                break
            size, i = number(data, i)
            if tag >> 3 == 1:
                item, j, text, score, kind = data[i: i + size], 0, "", 0.0, 1
                while j < len(item):
                    t, j = number(item, j)
                    if t >> 3 == 1:
                        n, j = number(item, j)
                        text, j = item[j: j + n].decode("utf-8"), j + n
                    elif t >> 3 == 2:
                        score, j = float(np.frombuffer(item[j: j + 4], "<f4")[0]), j + 4
                    else:
                        kind, j = number(item, j)
                if kind == 1:
                    self.place[text], self.score[text] = len(self.pieces), score
                self.pieces.append(text)
            i += size

    def split(self, text: str) -> list[int]:
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", " ", text))).strip()
        s: list[str | None] = list("▁" + text.replace(" ", "▁"))
        after, before = list(range(1, len(s) + 1)), list(range(-1, len(s) - 1))
        queue: list[tuple[float, int, int, str]] = []

        def look(a: int, b: int) -> None:
            if a >= 0 and b < len(s) and (v := self.score.get(s[a] + s[b])) is not None:  # type: ignore[operator]
                heapq.heappush(queue, (-v, a, b, s[a] + s[b]))  # type: ignore[operator]

        for k in range(len(s) - 1):
            look(k, k + 1)
        while queue:
            _, a, b, joined = heapq.heappop(queue)
            if s[a] is None or b >= len(s) or s[b] is None or after[a] != b or s[a] + s[b] != joined:  # type: ignore[operator]
                continue
            s[a], s[b] = joined, None
            after[a] = after[b]
            if after[a] < len(s):
                before[after[a]] = a
            look(before[a], a)
            look(a, after[a])
        return [self.place[x] + 1 if x in self.place else UNKNOWN for x in s if x is not None]

    def join(self, ids: list[int]) -> str:
        return "".join(self.pieces[i - 1] for i in ids if 3 < i <= len(self.pieces)).replace("▁", " ").strip()


class Translator:
    def __init__(self) -> None:
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.log_severity_level = 3
        o.enable_cpu_mem_arena = False

        def load(name: str) -> "ort.InferenceSession":
            return ort.InferenceSession(str(folder() / name), o, providers=["CPUExecutionProvider"])

        self.words = Words(folder() / "words.model")
        self.encoder, self.decoder, self.start, self.table = load("encoder.onnx"), load("decoder.onnx"), load("cache_initializer.onnx"), load("embed_and_lm_head.onnx")
        self.past = [f"past_key_values.{n}.decoder.{x}" for n in range(LAYERS) for x in ("key", "value")]
        self.fixed = [f"past_key_values.{n}.encoder.{x}" for n in range(LAYERS) for x in ("key", "value")]

    def _look_up(self, ids: np.ndarray) -> np.ndarray:
        return self.table.run(["embed_matrix"], {"input_ids": ids, "pre_logits": np.zeros((ids.shape[0], 1, 1024), np.float32), "use_lm_head": np.array([False])})[0]

    def _choose(self, state: np.ndarray) -> np.ndarray:
        y = self.table.run(["logits"], {"input_ids": np.zeros((state.shape[0], 2), np.int64), "pre_logits": state, "use_lm_head": np.array([True])})[0][:, 0]
        y = y - y.max(1, keepdims=True)
        return y - np.log(np.exp(y).sum(1, keepdims=True))

    def sentence(self, text: str, language: str, width: int = 4) -> str:
        ids = np.array([[CODES[FROM[language]], *self.words.split(text)[:400], END]], np.int64)
        mask = np.ones_like(ids)
        seen = self.encoder.run(None, {"input_ids": ids, "attention_mask": mask, "embed_matrix": self._look_up(ids)})[0]
        fixed = dict(zip(self.fixed, self.start.run([n.replace("past_key_values", "present") for n in self.fixed], {"encoder_hidden_states": seen})))

        def step(last: list[int], past: list[np.ndarray]) -> tuple[np.ndarray, list[np.ndarray]]:
            n, x = len(last), np.array(last, np.int64)[:, None]
            wide = {k: np.repeat(v, n, 0) for k, v in fixed.items()}
            out = self.decoder.run(None, {"input_ids": x, "embed_matrix": self._look_up(x), "encoder_attention_mask": np.repeat(mask, n, 0), **wide, **dict(zip(self.past, past))})
            return self._choose(out[0]), out[1:]

        empty = [np.zeros((1, 16, 0, 64), np.float32) for _ in self.past]
        _, past = step([END], empty)
        p, past = step([CODES["eng_Latn"]], past)
        first = np.argsort(-p[0])[:width]
        lines, scores = [[int(i)] for i in first], [float(p[0, i]) for i in first]
        past = [np.repeat(x, len(lines), 0) for x in past]
        done: list[tuple[float, list[int]]] = []
        for _ in range(min(300, 20 + 2 * ids.shape[1])):
            p, past = step([x[-1] for x in lines], past)
            for n, x in enumerate(lines):  # the same three pieces never twice: stops a model that repeats itself
                for k in range(len(x) - 2):
                    if x[k: k + 2] == x[-2:]:
                        p[n, x[k + 2]] = -1e9
            total = p + np.array(scores)[:, None]
            best = np.argsort(-total, axis=None)[: 2 * width]
            lines2, scores2, keep = [], [], []
            for b in best:
                n, i = divmod(int(b), p.shape[1])
                if i == END:
                    done.append((float(total[n, i]) / (len(lines[n]) + 1), lines[n]))
                elif len(lines2) < width:
                    lines2.append([*lines[n], i])
                    scores2.append(float(total[n, i]))
                    keep.append(n)
            lines, scores, past = lines2, scores2, [x[keep] for x in past]
            if len(done) >= width or not lines:
                break
        done = done or [(s / len(x), x) for s, x in zip(scores, lines)]
        return self.words.join(max(done, key=lambda d: d[0])[1])


_now: Translator | None = None
_used = 0.0
_lock = threading.Lock()


def _rest() -> None:
    """Give the memory back when nobody has needed a translation for five minutes."""
    global _now
    with _lock:
        left = IDLE - (time.monotonic() - _used)
        if _now is not None and left <= 0:
            _now = None
            gc.collect()
            return
    if _now is not None:
        t = threading.Timer(max(left, 5), _rest)
        t.daemon = True
        t.start()


def sentences(text: str) -> list[str]:
    """Short pieces translate better. Line breaks stay where they were."""
    out = []
    for x in re.split(r"(?<=[۔؟!?.])\s+|\n+", text):
        x = x.strip()
        while len(x) > 260:  # speech turned into text has few full stops
            cut = max(x.rfind(m, 60, 240) for m in ("،", " اور ", " ۽ ", " او ", " "))
            cut = cut if cut > 0 else 240
            out.append(x[:cut].strip(" ،"))
            x = x[cut:].strip(" ،")
        if x:
            out.append(x)
    return out


def to_english(text: str, language: str) -> str | None:
    """Best effort. None means: no translation, a person has to do it."""
    global _now, _used
    if not text.strip() or language not in FROM or not available():
        return None
    try:
        with _lock:
            if _now is None:
                _now = Translator()
                t = threading.Timer(IDLE, _rest)
                t.daemon = True
                t.start()
            _used = time.monotonic()
            out = [_now.sentence(x, language) for x in sentences(text)]
            _used = time.monotonic()
        return " ".join(x for x in out if x) or None
    except Exception:
        log.exception("translation failed; a person will translate")
        return None
