"""Reads photos of papers on this computer. Nothing is sent anywhere.

First the photo is turned the right way up and the page is made flat, as if it had been scanned. Then (see docs/OCR_EVALUATION.md for the measurements):
  * PaddleOCR PP-OCRv5 finds the lines and reads English words and Western digits
  * Tesseract's best models read printed Urdu, Sindhi and Pashto words (script_reader.py)
  * CALText reads handwritten Urdu words (handwriting.py)
  * our own number reader reads numbers written in Urdu or Sindhi numerals, where PaddleOCR is unreliable
  * every number is read twice by different models. If the two disagree, the line is marked as doubtful
"""
import io
import logging
import re
import threading
from dataclasses import dataclass, field

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

from ..config import get_settings
from . import handwriting, script_reader

log = logging.getLogger("azad_ledger.ocr")
ARABIC_LETTER = re.compile(r"[^\W\d_]")
RTL = re.compile(r"[\u0590-\u08ff\ufb50-\ufdff\ufe70-\ufefc]")
EASTERN = re.compile(r"[٠-٩۰-۹]")
TO_WESTERN = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬،٫", "01234567890123456789,,.")
SYMBOLS = ["", *"0123456789", *"۰۱۲۳۴۵۶۷۸۹", "/", "-", ",", ".", "#"]  # must match tools/number_reader/train.py
SURE = 0.90
NAME = "PaddleOCR, Tesseract, CALText and our number reader"


@dataclass
class OcrResult:
    engine: str
    languages: str
    text: str
    confidence: float | None
    doubtful: frozenset[int] = field(default_factory=frozenset)  # line numbers holding a number that two readers saw differently


@dataclass
class Piece:
    x: float
    y: float
    h: float
    text: str
    sure: float
    doubt: bool = False
    ready: bool = False  # already in reading order


class Reader:
    def __init__(self) -> None:
        d = get_settings().models_dir / "ocr"
        o = ort.SessionOptions()
        o.intra_op_num_threads = 0
        o.log_severity_level = 3
        o.enable_cpu_mem_arena = False  # gives the memory back after every page; the online copy has only 2 GB

        def load(name: str) -> ort.InferenceSession:
            return ort.InferenceSession(str(d / name), o, providers=["CPUExecutionProvider"])

        self.flat = load("flatten.onnx") if (d / "flatten.onnx").exists() else None
        self.detect, self.numbers = load("detect.onnx"), load("read_numbers.onnx")
        self.words = {k: (load(f"read_{k}.onnx"), (d / f"{k}.txt").read_text(encoding="utf-8").rstrip("\n").split("\n") + [" "]) for k in ("arabic", "english")}

    # ---- get the photo ready
    @staticmethod
    def crooked(boxes: list[np.ndarray]) -> bool:
        """Slanted or bent lines. A straight page is left alone, because every change costs a little sharpness."""
        long = [q for q in boxes if np.ptp(q[:, 0]) > 5 * np.ptp(q[:, 1]) or len(q) > 4]
        if not long:
            return False
        slant = [abs(float(q[1, 1] - q[0, 1]) / max(1.0, float(q[1, 0] - q[0, 0]))) for q in long if len(q) == 4]
        return sum(len(q) > 4 for q in long) >= 0.15 * len(long) or bool(slant) and float(np.median(slant)) > 0.02

    def flatten(self, img: np.ndarray) -> np.ndarray:
        """Takes away the table around the page, the slant and most of the bend of the paper (UVDoc). It needs to see the edges of the page, so a scan or a tight photo is not touched."""
        if self.flat is None:
            return img
        h, w = img.shape[:2]
        small = cv2.resize(img, (488, 712), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        grid = self.flat.run(None, {self.flat.get_inputs()[0].name: small.transpose(2, 0, 1)[None]})[0][0]
        rows, cols = grid.shape[1:]
        inside = [1 + float(np.median(grid[0][:, 0])), 1 - float(np.median(grid[0][:, -1])), 1 + float(np.median(grid[1][0])), 1 - float(np.median(grid[1][-1]))]  # empty space left, right, above, below
        if sum(x > 0.045 for x in inside) < 3 or min(inside) < -0.02:
            return img
        across, down = np.meshgrid(np.linspace(1, cols, w, dtype=np.float32), np.linspace(1, rows, h, dtype=np.float32))
        x, y = ((cv2.remap(cv2.copyMakeBorder(g.astype(np.float32), 1, 1, 1, 1, cv2.BORDER_REPLICATE), across, down, cv2.INTER_LINEAR) + 1) / 2 * (n - 1) for g, n in ((grid[0], w), (grid[1], h)))
        return cv2.remap(img, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def upright(self, img: np.ndarray, language: str) -> np.ndarray:
        """A photo taken sideways: the lines of writing run up and down."""
        small = cv2.resize(img, None, fx=(f := min(1.0, 1300 / max(img.shape[:2]))), fy=f, interpolation=cv2.INTER_AREA)
        sides = [(float(np.linalg.norm(q[1] - q[0])), float(np.linalg.norm(q[3] - q[0]))) for q in self.find(small, bent=False)]
        whole = sum(max(s) for s in sides)
        if not whole or sum(h for w, h in sides if h > 1.5 * w) < 0.6 * whole:
            return img
        ways = [np.ascontiguousarray(np.rot90(small, k)) for k in (1, 3)]
        scores = [self.makes_sense(x) for x in ways]
        if max(scores) < 0.6 and script_reader.available(language):  # Urdu in Nastaliq: ask the reader that knows it
            scores = [script_reader.certainty(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), language) for x in ways]
        return np.ascontiguousarray(np.rot90(img, 1 if scores[0] >= scores[1] else 3))

    def makes_sense(self, img: np.ndarray) -> float:
        longest = sorted(self.find(img, bent=False), key=lambda q: -float(np.linalg.norm(q[1] - q[0])))[:6]
        read = [max((self.read(self.cut(img, q), k) for k in ("english", "arabic")), key=lambda x: x[1] * min(len(x[0]), 12)) for q in longest]
        return float(np.mean([sure * min(len(text), 12) / 12 for text, sure in read])) if read else 0.0

    # ---- PaddleOCR: find the text, then read each piece
    def find(self, img: np.ndarray, *, bent: bool = True) -> list[np.ndarray]:
        """The corners of every piece of writing: four, or more where a long line is still bent."""
        h, w = img.shape[:2]
        f = min(1.0, 1920 / max(h, w))
        hh, ww = (max(32, round(v * f / 32) * 32) for v in (h, w))
        x = (cv2.resize(img, (ww, hh)).astype(np.float32) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
        p = self.detect.run(None, {self.detect.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
        boxes = []
        for c in cv2.findContours((p > 0.3).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
            (cx, cy), (bw, bh), angle = cv2.minAreaRect(c)
            if min(bw, bh) < 3:
                continue
            m = np.zeros(p.shape, np.uint8)
            cv2.drawContours(m, [c], -1, 1, -1)
            if cv2.mean(p, m)[0] < 0.55:
                continue
            grow = 2 * 1.5 * bw * bh / (2 * (bw + bh))
            q = cv2.boxPoints(((cx, cy), (bw + grow, bh + grow), angle)) * (w / ww, h / hh)
            s, d = q.sum(1), np.diff(q, axis=1)[:, 0]
            box = np.array([q[s.argmin()], q[d.argmin()], q[s.argmax()], q[d.argmax()]], np.float32)
            along = self.bend(m) if bent and max(bw, bh) > 8 * min(bw, bh) and np.ptp(c[:, 0, 0]) > 4 * np.ptp(c[:, 0, 1]) else None
            boxes.append(box if along is None else along * np.float32([w / ww, h / hh]))
        return boxes

    @staticmethod
    def bend(m: np.ndarray) -> np.ndarray | None:
        """Follows a bent line of writing. None if it is straight."""
        x0, y0, wide, high = cv2.boundingRect(m)
        part = m[y0: y0 + high, x0: x0 + wide]
        thick = part.sum(0).astype(np.float32)
        ok = np.where(thick > 0.5 * np.median(thick))[0]
        if len(ok) < 40:
            return None
        middle = (part * np.arange(high, dtype=np.float32)[:, None]).sum(0)[ok] / thick[ok]
        curve = np.polyfit(ok, middle, 3)
        at = np.linspace(0, wide - 1, 9)
        y, t = np.polyval(curve, at), float(np.median(thick[ok]))
        if np.abs(y - np.linspace(y[0], y[-1], 9)).max() < 0.15 * t:
            return None
        half = (t + 2 * 1.5 * wide * t / (2 * (wide + t))) / 2
        at[0], at[-1] = at[0] - half + t / 2, at[-1] + half - t / 2
        return np.float32(np.concatenate([np.column_stack([at + x0, y - half + y0]), np.column_stack([at + x0, y + half + y0])[::-1]]))

    @staticmethod
    def cut(img: np.ndarray, q: np.ndarray) -> np.ndarray:
        if len(q) > 4:
            n = len(q) // 2
            top, low = q[:n], q[n:][::-1]
            w, h = max(2, int(top[-1, 0] - top[0, 0])), max(2, int(np.median(low[:, 1] - top[:, 1])))
            xs = np.linspace(top[0, 0], top[-1, 0], w, dtype=np.float32)
            up, down = (np.polyval(np.polyfit(side[:, 0], side[:, 1], 3), xs) for side in (top, low))
            share = np.linspace(0, 1, h, dtype=np.float32)[:, None]
            return cv2.remap(img, np.repeat(xs[None], h, 0), (up[None] * (1 - share) + down[None] * share).astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        w = max(2, int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[2] - q[3]))))
        h = max(2, int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2]))))
        return cv2.warpPerspective(img, cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]])), (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def read(self, piece: np.ndarray, which: str) -> tuple[str, float]:
        model, chars = self.words[which]
        h, w = piece.shape[:2]
        rw = int(np.clip(np.ceil(48 * w / h), 8, 3200))
        x = np.zeros((1, 3, 48, max(320, rw)), np.float32)
        x[0, :, :, :rw] = (cv2.resize(piece, (rw, 48)).astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)
        p = model.run(None, {model.get_inputs()[0].name: x})[0][0]
        best, sure = p.argmax(1), p.max(1)
        keep = (best != 0) & np.r_[True, best[1:] != best[:-1]]
        return "".join(chars[i] for i in best[keep]).strip(), float(sure[keep].mean()) if keep.any() else 0.0

    # ---- our number reader
    def number(self, piece: np.ndarray) -> tuple[str, float]:
        """Read it twice, tightly cut and with a little more paper around it. Two different answers lower the certainty."""
        m = max(2, round(piece.shape[0] * 0.14))
        a, b = self._number(piece), self._number(cv2.copyMakeBorder(piece, m, m, m, m, cv2.BORDER_REPLICATE))
        best, other = (a, b) if a[1] >= b[1] else (b, a)
        same = re.sub(r"[,.]", "", best[0]) == re.sub(r"[,.]", "", other[0])
        return best if same or not best[0] else (best[0], min(best[1], 0.85))

    def _number(self, piece: np.ndarray) -> tuple[str, float]:
        g = cv2.cvtColor(piece, cv2.COLOR_BGR2GRAY)
        w = int(np.clip(round(g.shape[1] * 32 / g.shape[0]), 16, 320))
        g = cv2.resize(g, (w, 32), interpolation=cv2.INTER_AREA if g.shape[0] > 32 else cv2.INTER_LINEAR).astype(np.float32)
        lo, hi = np.percentile(g, (1, 95))
        g = np.clip((hi - g) / max(hi - lo, 25), 0, 1.3)
        g = np.pad(g, ((0, 0), (0, (8 - w % 8) % 8 + 8)))
        y = self.numbers.run(None, {"x": g[None, None].astype(np.float32)})[0][0]
        p = np.exp(y - y.max(1, keepdims=True))
        p /= p.sum(1, keepdims=True)
        best, sure = p.argmax(1), p.max(1)
        keep = (best != 0) & np.r_[True, best[1:] != best[:-1]]
        text = "".join(SYMBOLS[i] for i in best[keep])
        return ("", 0.0) if "#" in text else (text, float(sure[keep].min()) if keep.any() else 0.0)

    @staticmethod
    def widen(gray: np.ndarray, q: np.ndarray) -> np.ndarray:
        """Zeros in Urdu numerals are tiny dots that line finders cut off (۸۷٬۰۰۰ would become ۸). Grow the box while ink continues."""
        x0, x1, y0, y1 = int(q[:, 0].min()), int(q[:, 0].max()), int(max(q[:, 1].min(), 0)), int(q[:, 1].max())
        h, w = max(y1 - y0, 6), gray.shape[1]
        a, b = max(0, x0 - 5 * h), min(w, x1 + 5 * h)
        band = gray[y0: y1 + 1, a: b]
        if band.size == 0:
            return q
        paper = np.median(band)
        dark = band < paper - max(28, 0.35 * (paper - np.percentile(band, 0.5)))
        rows = dark.mean(1) < 0.7  # a ruled line is not ink
        ink = np.where((dark & rows[:, None]).sum(0) >= max(1, h // 22))[0] + a
        gap = 0.62 * h
        left, right = float(x0), float(x1)
        for i in ink[ink < x0][::-1]:
            if left - i > gap:
                break
            left = float(i)
        for i in ink[ink > x1]:
            if i - right > gap:
                break
            right = float(i)
        left, right = max(0.0, left - 0.12 * h) if left < x0 else left, min(w - 1.0, right + 0.12 * h) if right > x1 else right
        return np.float32([[left, y0], [right, y0], [right, y1], [left, y1]])

    def is_arabic_script(self, img: np.ndarray, boxes: list[np.ndarray]) -> bool:
        """Look at up to 16 pieces spread over the page."""
        some = boxes[:: max(1, len(boxes) // 16)]
        hits = sum(sure > 0.6 and len(RTL.findall(text)) >= 2 for text, sure in (self.read(self.cut(img, q), "arabic") for q in some))
        return hits >= max(1, 0.2 * len(some))

    def words_again(self, img: np.ndarray, gray: np.ndarray, language: str, boxes: list[np.ndarray], pieces: list[Piece], words_at: list[int], kept: list[np.ndarray]) -> tuple[str, float | None, frozenset[int]] | None:
        """Printed Urdu, Sindhi or Pashto: the words come from the reader made for them. In a table, PaddleOCR's boxes keep the columns apart and our own number reader keeps the figures.
        A page of running text is taken over whole, and this returns it."""
        rows = in_lines([Piece(float(q[:, 0].mean()), float(q[:, 1].mean()), float(np.ptp(q[:, 1])), str(n), 1.0) for n, q in enumerate(boxes)])
        seen = []
        for row in rows:
            corners = np.concatenate([boxes[int(p.text)] for p in row])
            seen.append((int(max(0, corners[:, 0].min())), int(max(0, corners[:, 1].min())), int(corners[:, 0].max()), int(corners[:, 1].max())))
        lines = script_reader.read(gray, language, seen)
        words = [w for line in lines for w in line]
        if not words:
            return None
        within = lambda w, q: q[:, 0].min() - 4 < (w.x0 + w.x1) / 2 < q[:, 0].max() + 4 and q[:, 1].min() < (w.y0 + w.y1) / 2 < q[:, 1].max()  # noqa: E731
        figures = lambda t: sorted(re.findall(r"\d+", re.sub(r"(?<=\d)[,٬](?=\d)", "", t.translate(TO_WESTERN))))  # noqa: E731
        latin = {n for n in words_at if len(re.findall("[A-Za-z]", pieces[n].text)) >= 4 and not RTL.search(pieces[n].text)}
        for n in latin:  # a line in English on an Urdu page
            text, sure = self.read(self.cut(img, kept[n]), "english")
            if sure > 0.8:
                pieces[n].text, pieces[n].sure, pieces[n].ready = text, sure, True
        if len(words_at) >= 0.8 * len(pieces) or len(pieces) <= 3:
            for n in latin:
                if pieces[n].ready:
                    q = kept[n]
                    lines = [x for x in ([w for w in line if not within(w, q)] for line in lines) if x]
                    lines.append([script_reader.Word(pieces[n].text, pieces[n].sure, int(q[:, 0].min()), int(q[:, 1].min()), int(q[:, 0].max()), int(q[:, 1].max()), -1)])
            lines.sort(key=lambda line: float(np.median([(w.y0 + w.y1) / 2 for w in line])))
            words = [w for line in lines for w in line]
            letters = sum(len(w.text) for w in words)
            return "\n".join(" ".join(w.text for w in line) for line in lines), round(100 * sum(w.sure * len(w.text) for w in words) / letters, 1), frozenset()
        for n in words_at:
            old, inside = pieces[n], [w for w in words if within(w, kept[n])]
            new = " ".join(w.text for w in inside)
            if old.ready or not new or figures(old.text) != figures(new) or len(new) < 0.7 * len(old.text):
                continue  # figures and cut-off words: what is already there is better
            if (sure := sum(w.sure for w in inside) / len(inside)) > old.sure - 0.03:
                pieces[n].text, pieces[n].sure, pieces[n].ready = new, sure, True
        return None

    @staticmethod
    def looks_handwritten(gray: np.ndarray, sure: float, kept: list[np.ndarray], words_at: list[int]) -> bool:
        """Nobody ticked "handwritten". If the reader of print is very unsure of the page, up to three lines are tried with the reader of handwriting."""
        if sure >= 55:  # printed pages scored 60 and more, handwritten ones less than 46
            return False
        rows = sorted(_rows(kept, words_at), key=lambda r: -sum(float(np.ptp(kept[n][:, 0])) for n in r))[:3]
        some = [handwriting.read_line(pic) for pic in handwriting.lines(gray, [[kept[n] for n in r] for r in rows])]
        letters = sum(len(t) for t, _ in some)
        return letters > 12 and sum(len(t) * c for t, c in some) / letters > 0.6

    @staticmethod
    def by_hand(gray: np.ndarray, pieces: list[Piece], words_at: list[int], kept: list[np.ndarray]) -> None:
        """Pieces of writing that stand next to each other are read as one line. Figures stay with the number reader."""
        rows = _rows(kept, words_at)
        for row, pic in zip(rows, handwriting.lines(gray, [[kept[n] for n in r] for r in rows]), strict=True):
            text, sure = handwriting.read_line(pic)
            if not text:
                for n in row:
                    pieces[n].text = pieces[n].text.replace("؟", "")
                continue
            first = max(row, key=lambda n: pieces[n].x)
            for n in row:
                pieces[n].text = ""
            p = pieces[first]
            p.text, p.sure, p.ready, p.doubt = text, min(sure, 0.95), True, sure < 0.6 or bool(re.search(r"[0-9؟]", text))  # a figure inside a line of handwriting is always to be checked

    def page(self, img: np.ndarray, language: str, handwritten: bool) -> tuple[str, float | None, frozenset[int]]:
        img = self.upright(img, language if language != "en" else "ur")
        boxes = self.find(img)
        if self.crooked(boxes):
            img = self.flatten(img)
            boxes = self.find(img)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if language == "en" and self.is_arabic_script(img, boxes):
            language = "ur"  # the paper is not always in the language the worker chose for the screen
        main, other = ("english", "arabic") if language == "en" else ("arabic", "english")
        pieces: list[Piece] = []
        words_at: list[int] = []
        kept: list[np.ndarray] = []
        hand = handwritten and handwriting.available(language)
        for q in boxes:
            crop = self.cut(img, q)
            text, sure = self.read(crop, main)
            doubt = False
            plain = text.translate(TO_WESTERN)
            letters = len(ARABIC_LETTER.findall(text))
            digits = sum(ch.isdigit() for ch in plain)
            # Urdu numerals often come back from the word model as Latin letters: ۱۲۵۰۰ as "INW."
            foreign = language != "en" and not RTL.search(text) and len(text) <= 12
            found = q  # as it was found; the wider box below is only for figures
            long, short = sorted((float(np.linalg.norm(q[1] - q[0])), float(np.linalg.norm(q[3] - q[0]))), reverse=True)
            line_of_words = hand and long > 4.5 * short and (not digits or 2 * digits < len(text.strip())) # too long for a figure
            if line_of_words:
                text = text if text and not is_number(text) else "؟"  # the reader of handwriting will read it
            elif digits and letters <= 1 or not text or foreign or (handwritten and sure < 0.8):
                q = self.widen(gray, q)
                crop = self.cut(img, q)
                num, num_sure = self.number(crop)
                again, again_sure = self.read(crop, main)
                eastern = bool(EASTERN.search(num)) or (bool(EASTERN.search(text)) and not re.search(r"[0-9]", text))
                enough = 0.35 if handwritten and (foreign or not text) and len(num) >= 3 else SURE
                if not digits and not (num and num_sure >= enough):
                    pass  # not a number after all
                elif eastern:  # PaddleOCR is not reliable here, so our reader decides and anything short of sure is marked
                    text, sure = (num, num_sure) if num else (again, 0.4)
                    doubt = num_sure < SURE
                elif num or digits:
                    # Western digits: the page is read with and without the wider box and by two PaddleOCR models. Most votes win.
                    votes = [(text, sure), (again, again_sure), self.read(crop, other), *([(num, num_sure)] if handwritten else [])]
                    votes = [(v, c) for v, c in votes if any(ch.isdigit() for ch in v)]
                    if votes:
                        plain_of = [re.sub(r"\D", "", v.translate(TO_WESTERN)) for v, _ in votes]
                        text, sure = max(votes, key=lambda v: (plain_of.count(re.sub(r"\D", "", v[0].translate(TO_WESTERN))), v[1]))
                        doubt = len(set(plain_of)) > 1 or sure < SURE
            if text and not is_number(text):
                words_at.append(len(pieces))
                q = found if hand else q
            if text:
                pieces.append(Piece(float(q[:, 0].mean()), float(q[:, 1].mean()), float(np.ptp(q[:, 1])), text, sure, doubt))
                kept.append(q)
        if hand and words_at:  # a flat scribble between the lines is not a figure
            usual = float(np.median([short_side(kept[n]) for n in words_at]))
            for n, p in enumerate(pieces):
                if n not in words_at and short_side(kept[n]) < 0.3 * usual:
                    p.text = ""
        better = None
        if language != "en" and script_reader.available(language) and (not handwritten or hand):
            better = self.words_again(img, gray, language, boxes, pieces, words_at, kept)
            if hand and better and (better[1] or 0) >= 75:
                return better  # ticked as handwritten, but it is a clearly printed page
        if handwriting.available(language) and words_at and (handwritten or self.looks_handwritten(gray, better[1] or 0 if better else 100 * float(np.mean([pieces[n].sure for n in words_at])), kept, words_at)):
            better = None
            self.by_hand(gray, pieces, words_at, kept)
        if better:
            return better
        if not pieces:
            return "", None, frozenset()
        pieces = [p for p in pieces if p.text]
        lines = in_lines(pieces)
        rtl = language != "en" and sum(bool(RTL.search(p.text)) for p in pieces) >= sum(bool(re.search("[A-Za-z]", p.text)) for p in pieces)
        out, doubtful = [], set()
        for n, line in enumerate(lines, start=1):
            line.sort(key=lambda p: -p.x if rtl else p.x)
            out.append("  ".join(p.text if p.ready else spelling(logical(p.text), language) for p in line))
            if any(p.doubt for p in line):
                doubtful.add(n)
        weight = sum(len(p.text) for p in pieces)
        return "\n".join(out), round(100 * sum(p.sure * len(p.text) for p in pieces) / weight, 1), frozenset(doubtful)


def in_lines(pieces: list[Piece]) -> list[list[Piece]]:
    lines: list[list[Piece]] = []
    for p in sorted(pieces, key=lambda p: p.y):
        if lines and abs(float(np.mean([o.y for o in lines[-1]])) - p.y) < 0.55 * min(p.h, float(np.median([o.h for o in lines[-1]]))):
            lines[-1].append(p)
        else:
            lines.append([p])
    return lines


def _rows(kept: list[np.ndarray], words_at: list[int]) -> list[list[int]]:
    """The pieces with words, line by line. Something else between two pieces, such as a figure, or a wide gap (a table) keeps them apart."""
    everything = in_lines([Piece(float(q[:, 0].mean()), float(q[:, 1].mean()), float(np.ptp(q[:, 1])), str(n), 1.0) for n, q in enumerate(kept)])
    words, out = set(words_at), []
    for line in everything:
        now: list[int] = []
        for n in (int(p.text) for p in sorted(line, key=lambda p: -p.x)):
            gap = kept[now[-1]][:, 0].min() - kept[n][:, 0].max() if now else 0
            if n not in words or gap > 2.2 * np.ptp(kept[n][:, 1]):
                if now:
                    out.append(now)
                now = [n] if n in words else []
            else:
                now.append(n)
        if now:
            out.append(now)
    return out


def short_side(q: np.ndarray) -> float:
    return min(float(np.linalg.norm(q[1] - q[0])), float(np.linalg.norm(q[3] - q[0])))


def is_number(text: str) -> bool:
    plain = text.translate(TO_WESTERN)
    return any(ch.isdigit() for ch in plain) and len(ARABIC_LETTER.findall(text)) <= 1


URDU = str.maketrans("كيىةه", "کییہہ")
SINDHI = str.maketrans("یى", "يي")


def spelling(text: str, language: str) -> str:
    """The word model was trained mostly on Arabic. Use the letters of the worker's language for the same shapes."""
    return text.translate({"ur": URDU, "sd": SINDHI}.get(language, {}))


def logical(text: str) -> str:
    """The word model returns Arabic script in the order it is seen (left to right). Put it back in reading order; numbers keep theirs."""
    if not re.search(r"[\u0620-\u065f\u066e-\u06ef\u06fa-\u06ff\ufb50-\ufdff\ufe70-\ufefc]", text):
        return text
    runs = re.findall(r"[0-9٠-٩۰-۹][0-9٠-٩۰-۹/.,٬\-]*|[A-Za-z][A-Za-z0-9 .'\-]*[A-Za-z0-9]|[A-Za-z]|.", text[::1])
    return "".join(reversed(runs)).strip()


_reader: Reader | None = None
_lock = threading.Lock()


def reader() -> Reader:
    global _reader
    with _lock:
        if _reader is None:
            _reader = Reader()
    return _reader


def available() -> bool:
    return get_settings().ocr_provider != "off" and (get_settings().models_dir / "ocr" / "read_numbers.onnx").exists()


def _photo(data: bytes, formats: tuple[str, ...] | None = ("JPEG", "PNG", "WEBP")) -> np.ndarray:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data), formats=formats)).convert("RGB")
    big = max(img.size)
    if big > 2600:
        img.thumbnail((2600, 2600), Image.Resampling.LANCZOS)
    elif big < 2000:  # small print: the dots that stand for zero in Urdu numerals need enough pixels
        f = min(2.0, 2000 / big)
        img = img.resize((round(img.width * f), round(img.height * f)), Image.Resampling.BICUBIC)
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def run(data: bytes, mime: str, language: str, handwritten: bool = False) -> OcrResult:
    if mime == "application/pdf":
        from pypdf import PdfReader

        pages = PdfReader(io.BytesIO(data)).pages[:20]
        text = "\n\n".join((p.extract_text() or "") for p in pages).strip()
        if text or not available():
            return OcrResult("text inside the PDF", language, text, None)
        texts, confs, doubt, line = [], [], set(), 0
        for p in pages[:6]:  # a scanned PDF: read the picture on each page
            for picture in list(p.images)[:1]:
                t, c, d = reader().page(_photo(picture.data, None), language, handwritten)
                doubt |= {n + line for n in d}
                line += t.count("\n") + 1
                texts.append(t)
                confs += [c] if c is not None else []
        return OcrResult(NAME, language, "\n".join(texts), round(sum(confs) / len(confs), 1) if confs else None, frozenset(doubt))
    if not available():
        return OcrResult("none (a person reads it)", language, "", None)
    text, conf, doubtful = reader().page(_photo(data), language, handwritten)
    return OcrResult(NAME, language, text, conf, doubtful)
