"""Test the number reader on real handwriting it was not trained on.

    python tools/number_reader/evaluate.py --uhat uhat.npz --mnist node_modules/mnist/src/digits

200 amounts per script are built from single handwritten digits: the UHaT test split (Urdu numerals) and MNIST samples 800 and up (Western numerals).
Each digit in an amount comes from a different writer, which is harder than a real page written by one person. The images are saved so other engines can read the same ones.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def build(a, out: Path) -> dict:
    z = np.load(a.uhat)
    bank = {"ur": [[t for t in z["x_digits_test"][z["y_digits_test"] == k] if t.max() > 120] for k in range(10)], "en": []}
    for k in range(10):
        x = (np.array(json.loads(Path(a.mnist, f"{k}.json").read_text())["data"]).reshape(-1, 28, 28) * 255).astype(np.uint8)
        bank["en"].append([t for t in x[800:] if t.max() > 120])
    rnd, truth = random.Random(7), {}
    out.mkdir(parents=True, exist_ok=True)
    for lang, src in bank.items():
        for i in range(200):
            n = str(rnd.choice([rnd.randint(1, 99) * 1000, rnd.randint(2, 200) * 500, rnd.randint(1000, 99999)]))
            tiles = []
            for ch in n:
                t = rnd.choice(src[int(ch)])
                c = np.where(t.max(0) > 60)[0]
                tiles.append(t[:, max(0, c[0] - 2): c[-1] + 3])
            row = cv2.copyMakeBorder(255 - np.hstack(tiles), 14, 14, 24, 24, cv2.BORDER_CONSTANT, value=255)
            cv2.imwrite(str(out / f"{lang}_{i:03}.png"), cv2.GaussianBlur(cv2.resize(row, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC), (0, 0), 1))
            truth[f"{lang}_{i:03}"] = n
    (out / "truth.json").write_text(json.dumps(truth))
    return truth


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uhat", required=True)
    ap.add_argument("--mnist", required=True)
    ap.add_argument("--out", type=Path, default=Path("handwritten_amounts"))
    a = ap.parse_args()
    truth = build(a, a.out)
    from app.ocr import engine

    for lang, name in (("ur", "Urdu numerals"), ("en", "Western numerals")):
        right = sure = sure_wrong = 0
        for key, n in truth.items():
            if key.startswith(lang):
                text, conf, doubt = engine.reader().page(cv2.imread(str(a.out / f"{key}.png")), lang, True)
                got = re.sub(r"\D", "", text.translate(engine.TO_WESTERN))
                right += got == n
                sure += not doubt and bool(got)
                sure_wrong += not doubt and bool(got) and got != n
        print(f"{name}: {right} of 200 right. Not marked as doubtful: {sure}, of which wrong: {sure_wrong}")


if __name__ == "__main__":
    main()
