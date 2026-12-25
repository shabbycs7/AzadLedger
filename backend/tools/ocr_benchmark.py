"""Compare ways of reading the synthetic ledgers in demo_data.

    python tools/ocr_benchmark.py              what the app uses (PaddleOCR + number reader)
    python tools/ocr_benchmark.py paddleocr    PaddleOCR alone, with the same model files
    python tools/ocr_benchmark.py easyocr      (pip install easyocr)
    python tools/ocr_benchmark.py tesseract    (install Tesseract and its urd, snd and pus data; pip install pytesseract)

Two measures: how many dates and amounts are read exactly right (what matters for debt), and how many words are right.
For real handwriting see tools/number_reader/evaluate.py.
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "demo_data"
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
LETTERS = str.maketrans("كيىةه", "کییہہ")  # the same shapes, coded differently
sys.path.insert(0, str(HERE))


def app(path: Path, lang: str) -> str:
    from app.ocr import engine

    return engine.run(path.read_bytes(), "image/png", lang, "handwriting" in path.name).text


def paddleocr(path: Path, lang: str) -> str:
    import cv2

    from app.ocr import engine

    r, img = engine.reader(), cv2.imread(str(path))
    found = [(q[:, 1].mean(), q[:, 0].mean(), r.read(r.cut(img, q), "english" if lang == "en" else "arabic")[0]) for q in r.find(img)]
    return "\n".join(engine.logical(t) for _, _, t in sorted(found, key=lambda f: (round(f[0] / 20), f[1])))


def tesseract(path: Path, lang: str) -> str:
    import pytesseract
    from PIL import Image

    img = Image.open(path).convert("L")
    f = 1800 / max(img.size)
    return pytesseract.image_to_string(img.resize((round(img.width * f), round(img.height * f)), Image.Resampling.LANCZOS), lang={"en": "eng", "ur": "urd+eng", "sd": "snd+eng", "ps": "pus+eng"}[lang], config="--psm 6")


_readers: dict = {}


def easyocr(path: Path, lang: str) -> str:
    import easyocr as e

    langs = {"en": ("en",), "ur": ("ur", "en")}.get(lang)
    if langs is None:
        raise NotImplementedError("language not offered by this engine")
    if langs not in _readers:
        _readers[langs] = e.Reader(list(langs), gpu=False, verbose=False)
    return "\n".join(_readers[langs].readtext(str(path), detail=0))


def score(found: str, truth: dict) -> tuple[int, int, int, int]:
    found = found.translate(DIGITS).replace("٬", ",").replace("،", ",")
    want = Counter(c for r in truth["rows"] for c in (r[0], r[2], r[3]))
    have = Counter(re.findall(r"\d[\d/,]*\d", found))
    numbers = sum(min(n, have[k]) for k, n in want.items())
    words = Counter(w.translate(LETTERS) for w in [x for r in truth["rows"] for x in r[1].split()] + truth["head"])
    seen = Counter(found.translate(LETTERS).split())
    return numbers, sum(want.values()), sum(min(n, seen[k]) for k, n in words.items()), sum(words.values())


def main() -> None:
    engine = sys.argv[1] if len(sys.argv) > 1 else "app"
    fn = {"app": app, "tesseract": tesseract, "easyocr": easyocr, "paddleocr": paddleocr}[engine]
    print(f"| Page ({engine}) | Dates and amounts right | Words right | Seconds |\n|---|---|---|---|")
    for name, t in json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8")).items():
        start = time.perf_counter()
        try:
            a, b, c, d = score(fn(DATA / f"{name}.png", t["lang"]), t)
            print(f"| {name} ({t['lang']}) | {a}/{b} | {c}/{d} | {time.perf_counter() - start:.1f} |")
        except NotImplementedError as exc:
            print(f"| {name} ({t['lang']}) | {exc} | - | - |")


if __name__ == "__main__":
    main()
