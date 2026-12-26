"""Reads handwritten Urdu, inside this program.

The model is CALText (Anjum and Khan, Punjab University College of Information Technology), trained on lines written by 100 people. It was converted
from their published file. See models/NOTICE.md for the licence and docs/OCR_EVALUATION.md for what it can and cannot do.

  1. every pen stroke on the page is given to the line of writing it belongs to, so that tails and dots of the neighbours do not disturb
  2. ruled lines, shadow and paper colour are taken away
  3. the model looks along the line and writes letter by letter; the best few readings are kept
  4. the reading with the most real Urdu words wins, and words that differ from a real word only in dots, or that were joined or torn apart, are put right
"""
import re
import threading
from functools import lru_cache

import cv2
import numpy as np
import onnxruntime as ort

from ..config import get_settings
from . import script_reader

LETTERS = {1: "و", 2: "س", 3: "ط", 4: " ", 5: "ا", 6: "ی", 7: "ش", 8: "ئ", 9: "م", 10: "ل", 11: "ک", 12: "ت", 13: "ں", 14: "ز", 15: "ب", 16: "ن", 17: "ے", 18: "پ", 19: "ف", 20: "ر", 21: "ہ", 22: "د", 23: "ع", 24: "ق", 25: "۔", 26: "،",
           27: "خ", 28: "ص", 29: "ث", 30: "ح", 31: "ج", 33: "ض", 34: "چ", 35: "ظ", 36: "گ", 38: "ھ", 39: "ٹ", 41: "ڈ", 42: "ذ", 43: "غ", 44: "4", 46: "1", 47: "7", 48: "ؤ", 49: "آ", 50: "؟", 53: "ڑ", 58: "9", 67: ":",
           45: "؟", 54: "؟", 56: "؟", 57: "؟", 70: "؟"}  # figures whose value could not be confirmed: shown as "؟", never guessed and never left out
BEAMS = 3
INK = 226  # after the light is evened out, paper is 255
TASTE = 0.15  # how much real words weigh against what the model saw
_lock = threading.Lock()


def available(language: str) -> bool:
    return language == "ur" and (get_settings().models_dir / "ocr" / "hand_write.onnx").exists()


@lru_cache(1)
def _models() -> tuple[ort.InferenceSession, ort.InferenceSession]:
    o = ort.SessionOptions()
    o.log_severity_level = 3
    o.enable_cpu_mem_arena = False
    d = get_settings().models_dir / "ocr"
    return tuple(ort.InferenceSession(str(d / f"hand_{k}.onnx"), o, providers=["CPUExecutionProvider"]) for k in ("see", "write"))  # type: ignore[return-value]


# ------------------------------------------------------------------ words


def known(word: str) -> int | None:
    """How common an Urdu word is (a small number is common), or None."""
    return script_reader._words()[0].get(word)


def _bare(word: str) -> str:
    return re.sub(r"[^\u0621-\u06d3]", "", word)


def real_share(text: str) -> float:
    """The share of the letters that stand in real Urdu words."""
    words = [w for w in (_bare(x) for x in text.split()) if w]
    return sum(len(w) for w in words if known(w) is not None) / max(1, sum(len(w) for w in words))


def mend(text: str) -> str:
    """Puts right what a reader of Urdu sees at once: wrong dots, two words run together, one word torn apart. A word that is already real is never touched."""
    if not script_reader._words()[0]:
        return text
    out: list[str] = []
    for w in text.split():
        b = _bare(w)
        if len(b) < 2 or known(b) is not None or re.search(r"\d", w):
            out.append(w)
            continue
        fixed = script_reader.known_word(w, careful=True)
        if known(_bare(fixed)) is not None:
            out.append(fixed)
            continue
        cuts = [(known(b[:i]) + known(b[i:]), i) for i in range(2, len(b) - 1) if (known(b[:i]) or 9999) < 330 and (known(b[i:]) or 9999) < 330] if len(b) >= 5 and b == w.strip("۔،؟:") else []
        if cuts:
            i = min(cuts)[1]
            out += [b[:i], w[w.index(b) + i:]]
            continue
        out.append(w)
    joined: list[str] = []
    for w in out:
        if joined and w and re.fullmatch(r"[\u0621-\u06d3]+[۔،؟]?", w) and re.fullmatch(r"[\u0621-\u06d3]+", joined[-1]):
            a, b = joined[-1], _bare(w)
            if (known(a) is None or known(b) is None or len(b) == 1 and b not in "و") and known(a + b) is not None:
                joined[-1] = a + w
                continue
        joined.append(w)
    return " ".join(joined)


# ------------------------------------------------------------------ one line


def _ready(line: np.ndarray) -> np.ndarray:
    """The shape the model was trained on: about eight times as wide as high, dark ink on white. Short lines get empty paper on the left."""
    ink = line < 170
    rows, cols = np.where(ink.any(1))[0], np.where(ink.any(0))[0]
    if len(rows) < 4 or len(cols) < 4:
        return np.zeros((0, 0), np.float32)
    m = max(3, (rows[-1] - rows[0]) // 9)
    line = cv2.copyMakeBorder(line[rows[0]: rows[-1] + 1, cols[0]: cols[-1] + 1], m, m, m, m, cv2.BORDER_CONSTANT, value=255)
    h, w = line.shape
    if w < 5.5 * h:
        line = cv2.copyMakeBorder(line, 0, 0, round(5.5 * h) - w, 0, cv2.BORDER_CONSTANT, value=255)
    g = cv2.resize(line, (800, 100), interpolation=cv2.INTER_AREA).astype(np.float32)
    return (g - g.min()) / max(1.0, float(g.max() - g.min()))


def _write(x: np.ndarray) -> list[tuple[str, float]]:
    """The best few readings, each with how sure the model is (0 to 1)."""
    see, write = _models()
    ann, ann2, h0 = see.run(None, {see.get_inputs()[0].name: x[None]})
    names = {k: next(i.name for i in write.get_inputs() if i.name.split(":")[0] == k) for k in ("y", "h", "past", "ann", "ann2")}
    live: list[tuple[list[int], float, np.ndarray, np.ndarray]] = [([], 0.0, h0[0], np.zeros(ann.shape[1:3], np.float32))]
    done: list[tuple[list[int], float]] = []
    for _ in range(120):
        n = len(live)
        p, h, past, _a = write.run(None, {names["y"]: np.array([b[0][-1] if b[0] else -1 for b in live], np.int64), names["h"]: np.stack([b[2] for b in live]), names["past"]: np.stack([b[3] for b in live]),
                                          names["ann"]: np.repeat(ann, n, 0), names["ann2"]: np.repeat(ann2, n, 0)})
        cost = np.array([b[1] for b in live])[:, None] - p
        new = []
        for i in np.argsort(cost.ravel())[: BEAMS - len(done)]:
            b, k = divmod(int(i), p.shape[1])
            if k == 0:
                done.append((live[b][0], float(cost[b, k]) / (len(live[b][0]) + 1)))
            else:
                new.append(([*live[b][0], k], float(cost[b, k]), h[b], past[b]))
        live = new
        if not live or len(done) >= BEAMS:
            break
    done = done or [(b[0], b[1] / len(b[0])) for b in live]
    word = lambda s: "".join(LETTERS.get(k, "") for k in reversed(s)).replace("ئی", "ئ")  # noqa: E731  # the training text wrote this letter as two
    return [(" ".join(word(s).split()), float(np.exp(-c))) for s, c in done]


def read_line(line: np.ndarray) -> tuple[str, float]:
    """One line of handwriting, grey, upright. A long line is read in two or three parts, cut where the paper is empty."""
    ink = line < 170
    cols, rows = np.where(ink.any(0))[0], np.where(ink.any(1))[0]
    if len(cols) < 4:
        return "", 0.0
    wide, high = cols[-1] - cols[0], max(1, rows[-1] - rows[0])
    if wide > 11.5 * high:
        free = ~ink.any(0)
        best, at = 0, None
        start = None
        for x in range(cols[0] + int(0.3 * wide), cols[0] + int(0.7 * wide)):
            start = (x if start is None else start) if free[x] else None
            if start is not None and x - start + 1 > best:
                best, at = x - start + 1, (x + start) // 2
        if at and best > 0.08 * high:
            (a, sa), (b, sb) = read_line(line[:, at:]), read_line(line[:, :at])
            return f"{a} {b}".strip(), (sa * len(a) + sb * len(b)) / max(1, len(a) + len(b))
    x = _ready(line)
    if not x.size:
        return "", 0.0
    with _lock:
        options = _write(x)
    if script_reader._words()[0]:
        text, sure = max(((t, s) for t, s in options), key=lambda o: o[1] + TASTE * real_share(o[0]))
        text = mend(text)
    else:
        text, sure = options[0]
    return text, sure * (0.6 + 0.4 * real_share(text))


# ------------------------------------------------------------------ the page


def clean(gray: np.ndarray) -> np.ndarray:
    """White paper and dark ink, without shadow and without the ruled lines of a notebook. A pen stroke that crosses a ruled line stays whole."""
    g = script_reader.even_light(gray)
    ink = (g < INK).astype(np.uint8)
    h, w = g.shape
    long = max(40, w // 22)
    straight = np.zeros_like(ink)
    for rise in (-3, -1.5, 0, 1.5, 3):  # paper is rarely perfectly level
        k = np.zeros((2 * round(long * np.tan(np.radians(abs(rise))) / 2) + 1, long), np.uint8)
        cv2.line(k, (0, k.shape[0] - 1 if rise > 0 else 0), (long - 1, 0 if rise > 0 else k.shape[0] - 1), 1, 1)
        straight |= cv2.morphologyEx(ink, cv2.MORPH_OPEN, k)
    count, label, stats, _c = cv2.connectedComponentsWithStats(cv2.dilate(straight, np.ones((3, max(9, w // 25)), np.uint8)))
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_WIDTH] < 0.4 * w:  # the long tail of a letter is not a ruled line
            continue
        ys, xs = np.where((label == i) & (straight > 0))
        curve = np.polyfit(xs, ys, 2)
        off = ys - np.polyval(curve, xs)
        if np.percentile(np.abs(off), 80) > max(4, h // 250):
            continue
        thick = float(np.clip(np.percentile(np.abs(off), 85) + 1.5, 2, max(5, h // 220)))
        at = np.arange(w)
        middle = np.clip(np.round(np.polyval(curve, at)).astype(int), 0, h - 1)
        print_ = float(np.median(np.minimum.reduce([g[np.clip(middle + d, 0, h - 1), at] for d in (-1, 0, 1)])))  # how dark the printed line itself is
        for x, y in zip(at, np.polyval(curve, at), strict=True):
            a, b = max(1, round(y - thick)), min(h - 1, round(y + thick) + 1)
            if b - a < 1 or a >= h or b <= 0:
                continue
            band = g[a:b, x]
            if ink[max(0, a - 3): a, x].sum() >= 2 and ink[b: b + 3, x].sum() >= 2:
                continue  # a stroke goes right through
            band[band > print_ - 0.16 * (255 - print_)] = 255  # the pen is darker than the print
    return g


def lines(gray: np.ndarray, rows: list[list[np.ndarray]]) -> list[np.ndarray]:
    """A clean picture of every line. `rows`: for each line, the corners of the pieces of writing that were found in it."""
    g = clean(gray)
    ink = (g < INK).astype(np.uint8)
    count, label, stats, centre = cv2.connectedComponentsWithStats(ink, connectivity=8)
    middles, tops = [], []
    for boxes in rows:
        pts = np.array(sorted(((q[:, 0].min() * a + q[:, 0].max() * (1 - a), np.interp(q[:, 0].min() * a + q[:, 0].max() * (1 - a), *_edge(q))) for q in boxes for a in (1.0, 0.5, 0.0)), key=lambda p: p[0]))
        middles.append(pts)
        tops.append(float(np.median([_height(q) for q in boxes])))
    owner = np.full(count, -1)
    for i in range(1, count):
        x, y = centre[i]
        if stats[i, cv2.CC_STAT_AREA] < 4:
            continue
        far = [abs(y - np.interp(x, m[:, 0], m[:, 1])) / h + 0.4 * max(0.0, m[0, 0] - x, x - m[-1, 0]) / h for m, h in zip(middles, tops, strict=True)]
        k = int(np.argmin(far))
        if far[k] < 1.15:
            owner[i] = k
    out = []
    for k, (m, h) in enumerate(zip(middles, tops, strict=True)):
        mine = np.isin(label, np.where(owner == k)[0]) & (label > 0)
        if not mine.any():
            out.append(np.full((8, 8), 255, np.uint8))
            continue
        near = cv2.dilate(mine.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        dark = float(np.percentile(g[mine], 25))
        pic = np.where(near, np.clip((g.astype(np.float32) - dark) * 255 / max(20.0, 240 - dark), 0, 255), 255).astype(np.uint8)  # faint ink becomes as dark as strong ink
        slope = float(np.polyfit(m[:, 0], m[:, 1], 1)[0]) if np.ptp(m[:, 0]) > 4 * h else 0.0
        ys, xs = np.where(mine)
        if abs(slope) > 0.012:  # a line that climbs or falls is made level
            at = cv2.getRotationMatrix2D((float(xs.mean()), float(ys.mean())), float(np.degrees(np.arctan(slope))), 1)
            pic = cv2.warpAffine(pic, at, (pic.shape[1], pic.shape[0]), flags=cv2.INTER_CUBIC, borderValue=255)
            ys, xs = np.where(pic < 170)
            if not len(ys):
                ys, xs = np.array([0, 7]), np.array([0, 7])
        out.append(pic[max(0, ys.min() - 3): ys.max() + 4, max(0, xs.min() - 3): xs.max() + 4])
    return out


def _edge(q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The middle of a box from left to right."""
    n = len(q) // 2
    top, low = q[:n], q[n:][::-1]
    return (top[:, 0] + low[:, 0]) / 2, (top[:, 1] + low[:, 1]) / 2


def _height(q: np.ndarray) -> float:
    n = len(q) // 2
    return max(6.0, float(np.median(np.linalg.norm(q[n:][::-1] - q[:n], axis=1))))
