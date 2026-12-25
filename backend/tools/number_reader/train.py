"""Train the small number reader used by the Evidence Agent.

Why it exists: PaddleOCR, EasyOCR and Tesseract read few numbers written in Urdu or Sindhi numerals (see docs/OCR_EVALUATION.md).

Training data is public or generated. No worker record is ever used:
  * UHaT, handwritten Urdu digits by 900+ writers (Hazrat Ali et al., CC BY 4.0, zenodo.org/records/3670611) - training split only
  * MNIST handwritten digits (npm package "mnist") - samples 0-799 of each digit
  * open fonts from the @fontsource npm packages. Noto Naskh Arabic, Noto Nastaliq Urdu, Lora and Caveat are left out for testing.

    python train.py --uhat uhat.npz --mnist node_modules/mnist/src/digits --fonts node_modules/@fontsource --out number_reader.onnx --minutes 75
"""
import argparse
import glob
import json
import os
import random
import time

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from torch import nn

SYMBOLS = ["", *"0123456789", *"۰۱۲۳۴۵۶۷۸۹", "/", "-", ",", ".", "#"]  # index 0 is the CTC blank; # means "this is not a number"
IDX = {s: i for i, s in enumerate(SYMBOLS)}
UR, AR = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"), str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
HELD_OUT = {"noto-naskh-arabic", "noto-nastaliq-urdu", "lora", "caveat"}
H = 32


def fonts(root: str) -> dict:
    out = {"arabic": [], "latin": []}
    for d in sorted(glob.glob(root + "/*")):
        name = os.path.basename(d)
        if name in HELD_OUT:
            continue
        for script in out:
            for w in ("400", "700"):
                f = glob.glob(f"{d}/files/{name}-{script}-{w}-normal.woff")
                if f and not (script == "latin" and glob.glob(f"{d}/files/{name}-arabic-400-normal.woff")):
                    out[script].append(f[0])
    return out


class Source:
    def __init__(self, a, seed: int):
        self.r = random.Random(seed)
        z = np.load(a.uhat)
        self.ur = [[t for t in z["x_digits_train"][z["y_digits_train"] == k] if t.max() > 120] for k in range(10)]
        self.junk = [t for t in z["x_chars_train"] if t.max() > 120]
        self.en = []
        for k in range(10):
            x = (np.array(json.load(open(f"{a.mnist}/{k}.json"))["data"]).reshape(-1, 28, 28) * 255).astype(np.uint8)
            self.en.append([t for t in x[:800] if t.max() > 120])
        self.files = fonts(a.fonts)
        from fontTools.ttLib import TTFont

        self.has = {f: set(TTFont(f).getBestCmap()) for v in self.files.values() for f in v}
        self.files["arabic"] = [f for f in self.files["arabic"] if {0x06F4, 0x0664} <= self.has[f]]
        self.cache: dict = {}
        self.words = "پیشگی مزدوری کٹوتی بقایا رقم تاریخ تفصیل جرمانہ سود واپسی قرض اڌار پيشگي مزدوري ڪٽوتي رقم تاريخ جنوری فروری Advance Balance Wages Cut Paid Date Rs Page Loan صفحہ".split()

    def text(self) -> str:
        r = self.r
        n = r.choice([r.randint(1, 99) * 1000, r.randint(1, 400) * 500, r.randint(100, 999999), r.randint(1, 60) * 100, r.randint(10, 9999), r.randint(1, 30) * 100000])
        d, m, y = r.randint(1, 31), r.randint(1, 12), r.randint(1980, 2027)
        sep = r.choice("///--.")
        k = r.random()
        if k < 0.30:
            return f"{n:,}"
        if k < 0.52:
            return str(n)
        if k < 0.58 and n >= 100000:
            s = str(n)
            return f"{s[:-5]},{s[-5:-3]},{s[-3:]}"
        if k < 0.64:
            return f"{n:,}" + r.choice(["/-", "/-", ".00"])
        if k < 0.80:
            return f"{d:02}{sep}{m:02}{sep}{y}"
        if k < 0.88:
            return f"{d}{sep}{m}{sep}{y % 100:02}"
        if k < 0.93:
            return str(y)
        return "".join(r.choice("0123456789") for _ in range(r.randint(1, 7)))

    def font(self, path: str, size: int):
        key = (path, size)
        if key not in self.cache:
            if len(self.cache) > 600:
                self.cache.clear()
            self.cache[key] = ImageFont.truetype(path, size)
        return self.cache[key]

    def printed(self, s: str, script: str) -> tuple[np.ndarray, str]:
        r = self.r
        path = r.choice(self.files["arabic" if script == "ur" else "latin"])
        f = self.font(path, r.randint(26, 40))
        other = self.font(r.choice(self.files["latin"]), f.size)
        mark_style = r.choice([",", ",", "٬", "٬", "،", "'", "‘", "’"])  # one style per number, as a person or printer would
        if mark_style in "٬،" and ord(mark_style) not in self.has[path]:
            mark_style = "‘"
        shown = s.translate(r.choice([UR, UR, AR])) if script == "ur" else s
        im = Image.new("L", (40 + f.size * (len(s) + 2), f.size * 3), 0)
        dr, x = ImageDraw.Draw(im), 20.0
        gap = r.uniform(-0.5, 3)
        lang = r.choice(["ur", "fa", "sd"])
        for ch in shown:
            mark = ch in "/-,."
            g = other if mark and script == "ur" else f
            up = 0
            if script == "ur" and ch == ",":
                ch = mark_style
                g = f if ch in "٬،" else other
                up = r.randint(-2, f.size // 4) if ch in "'‘’" else 0
            try:
                dr.text((x, f.size * 2 + up), ch, font=g, fill=255, anchor="ls", language=lang if script == "ur" else None)
                x += dr.textlength(ch, font=g) + gap
            except (KeyError, ValueError, OSError):
                dr.text((x, f.size * 2), ch, font=other, fill=255, anchor="ls")
                x += dr.textlength(ch, font=other) + gap
        return np.array(im), s

    def written(self, s: str, script: str) -> tuple[np.ndarray, str]:
        r = self.r
        bank = self.ur if script == "ur" else self.en
        im = np.zeros((60, 34 * len(s) + 40), np.uint8)
        x, slope = 12.0, r.uniform(-0.05, 0.05)
        size = r.uniform(0.75, 1.2)
        for ch in s:
            y0 = 30 + slope * x
            if ch in "/-,.":
                w = r.randint(1, 3)
                if ch == "/":
                    a = r.randint(4, 9)
                    cv2.line(im, (int(x), int(y0 + 13 + r.randint(-2, 3))), (int(x + a), int(y0 - 13 + r.randint(-3, 2))), 255, w, cv2.LINE_AA)
                    x += a + 2
                elif ch == "-":
                    a = r.randint(6, 11)
                    cv2.line(im, (int(x), int(y0 + r.randint(-2, 2))), (int(x + a), int(y0 + r.randint(-2, 2))), 255, w, cv2.LINE_AA)
                    x += a + 2
                else:
                    top = script == "ur" and ch == "," and r.random() < 0.4
                    yy = int(y0 + (-9 if top else 9))
                    cv2.line(im, (int(x + 2), yy), (int(x + 2 - (r.randint(1, 3) if ch == "," else 0)), yy + (r.randint(3, 6) if ch == "," else 1)), 255, w, cv2.LINE_AA)
                    x += 5
                continue
            t = r.choice(bank[int(ch)])
            c = np.where(t.max(0) > 60)[0]
            t = t[:, c[0]: c[-1] + 1]
            k = size * r.uniform(0.88, 1.12)
            t = cv2.resize(t, (max(2, round(t.shape[1] * k * r.uniform(0.85, 1.1))), max(4, round(28 * k))), interpolation=cv2.INTER_LINEAR)
            y = int(np.clip(y0 - t.shape[0] / 2 + r.uniform(-2, 2), 0, 60 - t.shape[0]))
            xi = int(x)
            roi = im[y: y + t.shape[0], xi: xi + t.shape[1]]
            np.maximum(roi, t[:, : roi.shape[1]], out=roi)
            x += t.shape[1] + r.uniform(1, 6)
        if r.random() < 0.5:
            k = np.ones((2, 2), np.uint8)
            im = cv2.dilate(im, k) if r.random() < 0.6 else cv2.erode(im, k)
        return im, s

    def nothing(self) -> tuple[np.ndarray, str]:
        r = self.r
        if r.random() < 0.5:
            word = r.choice(self.words)
            f = self.font(r.choice(self.files["latin" if word.isascii() else "arabic"]), r.randint(24, 38))
            im = Image.new("L", (260, 110), 0)
            ImageDraw.Draw(im).text((15, 25), word, font=f, fill=255)
            return np.array(im), "#"
        return np.hstack([cv2.resize(r.choice(self.junk), None, fx=1.4, fy=1.4) for _ in range(r.randint(1, 5))]), "#"

    def sample(self) -> tuple[np.ndarray, list[int]]:
        r = self.r
        script = "ur" if r.random() < 0.62 else "en"
        k = r.random()
        im, s = self.nothing() if k < 0.1 else self.printed(self.text(), script) if k < 0.5 else self.written(self.text(), script)
        ys, xs = np.where(im > 50)
        if len(xs) < 4:
            return self.sample()
        im = im[max(0, ys.min() - 1): ys.max() + 2, max(0, xs.min() - 1): xs.max() + 2]
        label = [IDX[c] for c in (s.translate(UR) if script == "ur" else s)] if s != "#" else [IDX["#"]]
        return spoil(im, r), label


def spoil(im: np.ndarray, r: random.Random) -> np.ndarray:
    """Turn clean strokes into something like a crop from a phone photo of paper."""
    h, w = im.shape
    t, b, lft, rgt = (int(h * r.uniform(0.05, 0.5)) + 1 for _ in range(4))
    im = cv2.copyMakeBorder(im, t, b, lft, rgt, cv2.BORDER_CONSTANT, value=0)
    h, w = im.shape
    if r.random() < 0.6:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), r.uniform(-3, 3), 1)
        m[0, 1] += r.uniform(-0.2, 0.2)
        m[0, 2] -= m[0, 1] * h / 2 if abs(m[0, 1]) > 0.06 else 0
        im = cv2.warpAffine(im, m, (w, h))
    im = prepare(255 - im, invert=False).astype(np.float32)
    ink = (255 - im) / 255
    paper, dark = r.uniform(165, 255), r.uniform(5, 110)
    out = paper - ink * (paper - dark)
    if r.random() < 0.25:
        y = r.randint(0, H - 1)
        out[y: y + 1] -= r.uniform(15, 60)
    if r.random() < 0.15:
        x = r.choice([0, out.shape[1] - 1])
        out[:, x: x + 1] -= 70
    if r.random() < 0.5:
        out += np.linspace(0, r.uniform(-35, 35), out.shape[1], dtype=np.float32)[None]
    out = np.clip(out + np.random.randn(*out.shape).astype(np.float32) * r.uniform(0, 9), 0, 255).astype(np.uint8)
    if r.random() < 0.55:
        out = cv2.GaussianBlur(out, (0, 0), r.uniform(0.4, 1.1))
    if r.random() < 0.3:
        out = cv2.imdecode(cv2.imencode(".jpg", out, [1, r.randint(30, 80)])[1], 0)
    return out


def prepare(g: np.ndarray, invert: bool = False) -> np.ndarray:
    """Same resize as app/ocr/engine.py uses."""
    w = int(np.clip(round(g.shape[1] * H / g.shape[0]), 16, 320))
    return cv2.resize(g, (w, H), interpolation=cv2.INTER_AREA if g.shape[0] > H else cv2.INTER_LINEAR)


def normal(g: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(g, (1, 95))
    return np.clip((hi - g.astype(np.float32)) / max(hi - lo, 25), 0, 1.3)


class Net(nn.Module):
    def __init__(self):
        super().__init__()

        def c(i, o, s=(1, 1)):
            return nn.Sequential(nn.Conv2d(i, o, 3, s, 1, bias=False), nn.BatchNorm2d(o), nn.ReLU(True))

        self.cnn = nn.Sequential(c(1, 24), nn.MaxPool2d(2), c(24, 48), c(48, 48), nn.MaxPool2d((2, 1)), c(48, 96), c(96, 96), nn.MaxPool2d((2, 1)), c(96, 128), nn.MaxPool2d((2, 1)))
        self.squeeze = nn.Sequential(nn.Conv1d(256, 128, 1, bias=False), nn.BatchNorm1d(128), nn.ReLU(True), nn.Dropout(0.1))
        self.rnn = nn.GRU(128, 96, bidirectional=True, batch_first=True)
        self.out = nn.Linear(192, len(SYMBOLS))

    def forward(self, x):
        y = self.cnn(x)
        y = self.squeeze(y.flatten(1, 2)).transpose(1, 2)
        return self.out(self.rnn(y)[0])


def batch(src: Source, n: int):
    items = [src.sample() for _ in range(n)]
    wide = max(max(i.shape[1] for i, _ in items), 32)
    wide = (wide + 7) // 8 * 8
    x = np.zeros((n, 1, H, wide), np.float32)
    for k, (im, _) in enumerate(items):
        x[k, 0, :, : im.shape[1]] = normal(im)
    return torch.from_numpy(x), torch.tensor([v for _, y in items for v in y]), torch.tensor([len(y) for _, y in items]), torch.tensor([min(wide // 2, im.shape[1] // 2 + 2) for im, _ in items])


def feed(a, seed, q):
    cv2.setNumThreads(1)
    np.random.seed(seed)
    s = Source(a, seed)
    while True:
        q.put(batch(s, 48))


def greedy(p) -> str:
    out, last = [], 0
    for i in p:
        if i != last and i:
            out.append(SYMBOLS[i])
        last = i
    return "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    for k in ("uhat", "mnist", "fonts", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--minutes", type=float, default=75)
    a = ap.parse_args()
    import multiprocessing as mp

    torch.set_num_threads(2)
    torch.manual_seed(1)
    ctx = mp.get_context("spawn")
    q = ctx.Queue(8)
    ctx.Process(target=feed, args=(a, 11, q), daemon=True).start()
    net = Net()
    print("parameters", sum(p.numel() for p in net.parameters()), {k: len(v) for k, v in fonts(a.fonts).items()}, flush=True)
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4)
    ctc = nn.CTCLoss(zero_infinity=True)
    start, end, step, avg = time.time(), a.minutes * 60, 0, None
    while (t := time.time() - start) < end:
        f = t / end
        for g in opt.param_groups:
            g["lr"] = 2.5e-3 * min(1, step / 200 + 0.05) * (0.5 * (1 + np.cos(np.pi * f)) + 0.01)
        x, y, yl, xl = q.get()
        p = net(x).log_softmax(2).transpose(0, 1)
        loss = ctc(p, y, xl, yl)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 5)
        opt.step()
        avg = loss.item() if avg is None else avg * 0.98 + loss.item() * 0.02
        step += 1
        if step % 200 == 0:
            net.eval()
            with torch.no_grad():
                x, y, yl, xl = q.get()
                got = [greedy(r[: n].tolist()) for r, n in zip(net(x).argmax(2), xl, strict=True)]
            want, k = [], 0
            for n in yl.tolist():
                want.append("".join(SYMBOLS[i] for i in y[k: k + n].tolist()))
                k += n
            print(f"{step} {t / 60:.1f} min loss {avg:.3f} exact {sum(g == w for g, w in zip(got, want, strict=True))}/48", flush=True)
            net.train()
            if step % 1000 == 0:
                torch.save(net.state_dict(), a.out + ".pt")
    net.eval()
    torch.save(net.state_dict(), a.out + ".pt")
    torch.onnx.export(net, (torch.zeros(1, 1, H, 128),), a.out, input_names=["x"], output_names=["y"], dynamic_axes={"x": {0: "n", 3: "w"}, "y": {0: "n", 1: "t"}}, opset_version=17, dynamo=False)
    print("done", step, flush=True)


if __name__ == "__main__":
    main()
