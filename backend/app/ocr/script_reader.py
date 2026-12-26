"""Reads printed Urdu, Sindhi and Pashto words with Tesseract's best models, inside this program. Nothing has to be installed on the computer.

The page is read twice with the light evened out, once as one block and once by columns, and each line is taken from the reading that is more certain.
Lines that both readings passed over, but where PaddleOCR saw writing, are read once more on their own.
Urdu words that are in no word list are compared with the 22,000 most common words: if only the dots or one small stroke differ, the known word is used.
"""
import logging
import re
import threading
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from ..config import get_settings

log = logging.getLogger("azad_ledger.ocr")
CODE = {"ur": "urd", "sd": "snd", "ps": "pus"}
_lock = threading.Lock()
_engines: dict = {}


@dataclass
class Word:
    text: str
    sure: float  # 0 to 1
    x0: int
    y0: int
    x1: int
    y1: int
    line: int


def available(language: str) -> bool:
    if language not in CODE or not (get_settings().models_dir / "ocr" / "tessdata" / f"{CODE[language]}.traineddata").exists():
        return False
    try:
        import tesserocr  # noqa: F401
    except ImportError:
        return False
    return True


def even_light(gray: np.ndarray) -> np.ndarray:
    """Takes shadows out: the paper becomes white everywhere."""
    paper = cv2.medianBlur(cv2.dilate(gray, np.ones((7, 7), np.uint8)), min(255, max(21, (min(gray.shape) // 25) | 1)))
    return np.clip(255 - (paper.astype(np.int16) - gray), 0, 255).astype(np.uint8)


def in_order(text: str) -> str:
    """The library gives the letters of one word from left to right. Numbers already read that way, Urdu does not."""
    if not re.search(r"[\u0620-\u06d3]", text):
        return text
    return "".join(reversed(re.findall(r"[0-9٠-٩۰-۹][0-9٠-٩۰-۹/.,٬\-]*|[A-Za-z]+|.", text)))


def _read(gray: np.ndarray, language: str, *, block: bool = False, only: tuple[int, int, int, int] | None = None) -> list[Word]:
    import tesserocr as t

    if language not in _engines:
        _engines[language] = t.PyTessBaseAPI(path=str(get_settings().models_dir / "ocr" / "tessdata"), lang=CODE[language], psm=t.PSM.AUTO, oem=t.OEM.LSTM_ONLY)
    api = _engines[language]
    api.SetPageSegMode(t.PSM.RAW_LINE if only else t.PSM.SINGLE_BLOCK if block else t.PSM.AUTO)
    x, y = (only[0], only[1]) if only else (0, 0)
    if only:  # the line finder sometimes refuses a clear line, so this way goes around it
        gray = gray[only[1]: only[3], only[0]: only[2]].copy()
    api.SetImage(Image.fromarray(gray))
    api.Recognize()
    it, out, line = api.GetIterator(), [], -1
    if it is None:
        return []
    for w in t.iterate_level(it, t.RIL.WORD):
        try:
            text = w.GetUTF8Text(t.RIL.WORD)
        except RuntimeError:
            continue
        if w.IsAtBeginningOf(t.RIL.TEXTLINE):
            line += 1
        box = w.BoundingBox(t.RIL.WORD)
        if text and text.strip() and box:
            out.append(Word(in_order(text.strip()), w.Confidence(t.RIL.WORD) / 100, box[0] + x, box[1] + y, box[2] + x, box[3] + y, line))
    api.Clear()
    return out


def certainty(gray: np.ndarray, language: str) -> float:
    """How well a page can be read this way up."""
    with _lock:
        words = _read(even_light(gray), language)
    return sum(w.sure * len(w.text) for w in words) / max(200, sum(len(w.text) for w in words))


def lines_of(words: list[Word]) -> list[list[Word]]:
    out: dict[int, list[Word]] = defaultdict(list)
    for w in words:
        out[w.line].append(w)
    return list(out.values())


def _sure(line: list[Word]) -> float:
    n = sum(len(w.text) for w in line)
    return sum(w.sure * len(w.text) for w in line) / n * min(1.0, 0.7 + n / 60) if n else 0.0


def read(gray: np.ndarray, language: str, seen: list[tuple[int, int, int, int]] = []) -> list[list[Word]]:
    """Lines from top to bottom, each with its words in reading order. `seen`: boxes (x0, y0, x1, y1) of lines where another reader found writing."""
    gray = even_light(gray)
    with _lock:
        first, second = lines_of(_read(gray, language, block=True)), lines_of(_read(gray, language))
    middle = lambda ln: float(np.median([(w.y0 + w.y1) / 2 for w in ln]))  # noqa: E731
    high = lambda ln: float(np.median([w.y1 - w.y0 for w in ln]))  # noqa: E731
    out, used = [], set()
    for a in first:
        same = [i for i, b in enumerate(second) if i not in used and abs(middle(b) - middle(a)) < 0.5 * max(high(a), high(b)) and min(max(w.x1 for w in a), max(w.x1 for w in b)) > max(min(w.x0 for w in a), min(w.x0 for w in b))]
        used.update(same)
        other = [w for i in same for w in second[i]]
        out.append(other if other and _sure(other) > _sure(a) + 0.01 else a)
    out += [b for i, b in enumerate(second) if i not in used]
    out = [x for x in out if _sure(x) > 0.25]
    for x0, y0, x1, y1 in seen:
        here = lambda w: y0 < (w.y0 + w.y1) / 2 < y1 and x0 - 9 < (w.x0 + w.x1) / 2 < x1 + 9  # noqa: B023, E731
        have = [w for ln in out for w in ln if here(w)]
        if sum(w.x1 - w.x0 for w in have) > 0.45 * (x1 - x0) and _sure(have) > 0.86:
            continue
        with _lock:
            again = _read(gray, language, only=(max(0, x0), max(0, y0), min(gray.shape[1], x1), min(gray.shape[0], y1)))
        if again and _sure(again) > max(0.3, _sure(have) + 0.02 if sum(w.x1 - w.x0 for w in have) > 0.45 * (x1 - x0) else 0):
            out = [ln for ln in ([w for w in ln if not here(w)] for ln in out) if ln] + [again]
    out.sort(key=middle)
    if language == "ur":
        for ln in out:
            for w in ln:
                if w.sure < 0.85:
                    w.text = known_word(w.text)
    return out


# ---------------------------------------------------------------- Urdu words that differ only in dots or a small stroke

SHAPE = {**dict.fromkeys("بپتٹثنیئ", "ب"), **dict.fromkeys("جچحخ", "ح"), **dict.fromkeys("دڈذ", "د"), **dict.fromkeys("رڑزژ", "ر"), **dict.fromkeys("سش", "س"), **dict.fromkeys("صض", "ص"), **dict.fromkeys("طظ", "ط"),
         **dict.fromkeys("عغ", "ع"), **dict.fromkeys("فق", "ف"), **dict.fromkeys("کگ", "ک"), **dict.fromkeys("ہھۂۃ", "ہ"), **dict.fromkeys("وؤ", "و"), **dict.fromkeys("اآأ", "ا"), "ں": "ب", "ے": "ے", "ل": "ل", "م": "م"}


@lru_cache(1)
def _words() -> tuple[dict[str, int], dict[str, list[str]]]:
    common: dict[str, int] = {}
    shape: dict[str, list[str]] = defaultdict(list)
    f = get_settings().models_dir / "speech" / "urdu_words.txt"
    for row in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
        w, _, c = row.partition("\t")
        common[w] = int(c or 700)
        shape["".join(SHAPE.get(x, x) for x in w)].append(w)
    return common, shape


@lru_cache(20_000)
def known_word(word: str, careful: bool = False) -> str:
    """careful: only wrong dots, or one small stroke in a long and common word. For handwriting, where the letters themselves are less certain."""
    m = re.fullmatch(r"([^\w]*)([\u0621-\u06d3]{3,})([^\w]*)", word)
    if not m:
        return word
    common, shape = _words()
    w = m[2].translate(str.maketrans("يىكةه", "ییکہہ"))
    if w in common:
        return m[1] + w + m[3]
    s = "".join(SHAPE.get(x, x) for x in w)
    options = [(sum(a != b for a, b in zip(w, o)) * 0.6 + common[o] / 400, o) for o in shape.get(s, ())]
    if len(s) >= 4:
        for i in range(len(s) + 1):  # one stroke too many, missing or different
            for t in {s[:i] + s[i + 1:], *(s[:i] + x + s[i:] for x in "ابحدرسکلموہے"), *(s[:i] + x + s[i + 1:] for x in "ابحدرسکلموہے")}:
                options += [(1.6 + (0.6 * sum(a != b for a, b in zip(w, o)) if len(o) == len(w) else 0.3) + common[o] / 400, o) for o in shape.get(t, ())]
    best = min(options, default=(9, w))
    limit = (2.0 if len(w) >= 4 else 1.5) if careful else 3.6 if len(w) >= 5 else 2.7
    return m[1] + (best[1] if best[0] < limit else w) + m[3]
