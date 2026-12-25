"""Joins two models into one Urdu sentence.

The sound model hears Urdu very well but usually writes it in Hindi letters. Whisper writes Urdu, but mishears more often. So the sounds come from the first,
the spelling from a list of 23,000 Urdu words, and Whisper's sentences decide between words that sound alike. Measured in docs/OCR_EVALUATION.md.
"""
import math
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

# One letter for each sound. Capitals: A I U E are the long vowels, T D R the hard sounds, H the breath after a letter (kh, bh), N the nasal.
URDU = {"ب": "b", "پ": "p", "ت": "t", "ط": "t", "ٹ": "T", "ث": "s", "س": "s", "ص": "s", "ج": "j", "چ": "c", "ح": "h", "ہ": "h", "ه": "h", "خ": "x", "د": "d", "ڈ": "D", "ذ": "z", "ز": "z", "ض": "z", "ظ": "z", "ژ": "z", "ر": "r", "ڑ": "R", "ش": "S", "غ": "G", "ف": "f", "ق": "q", "ک": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n", "ں": "N", "و": "U", "ی": "I", "ے": "E", "ا": "A", "آ": "A", "ع": "'", "ئ": "i", "ء": "", "ؤ": "U", "ۂ": "h", "أ": "A", "ھ": "H"}
HINDI = {"क": "k", "ख": "kH", "ग": "g", "घ": "gH", "ङ": "n", "च": "c", "छ": "cH", "ज": "j", "झ": "jH", "ञ": "n", "ट": "T", "ठ": "TH", "ड": "D", "ढ": "DH", "ण": "n", "त": "t", "थ": "tH", "द": "d", "ध": "dH", "न": "n", "प": "p", "फ": "pH", "ब": "b", "भ": "bH", "म": "m", "य": "I", "र": "r", "ल": "l", "व": "U", "श": "S", "ष": "S", "स": "s", "ह": "h", "ळ": "l",
"क़": "q", "ख़": "x", "ग़": "G", "ज़": "z", "ड़": "R", "ढ़": "RH", "फ़": "f", "अ": "", "आ": "A", "इ": "i", "ई": "I", "उ": "u", "ऊ": "U", "ऋ": "ri", "ए": "E", "ऐ": "E", "ओ": "U", "औ": "U", "ऑ": "A", "ा": "A", "ि": "i", "ी": "I", "ु": "u", "ू": "U", "ृ": "ri", "े": "E", "ै": "E", "ो": "U", "ौ": "U", "ॉ": "A", "ं": "N", "ँ": "N", "ः": "h", "्": "", "़": "", "ऍ": "E", "ॅ": "E"}
VOWELS = set("AIEUiu'")
NEAR = {("k", "q"): .12, ("x", "k"): .25, ("G", "g"): .2, ("j", "z"): .2, ("f", "p"): .3, ("s", "S"): .6, ("t", "T"): .6, ("d", "D"): .6, ("r", "R"): .35, ("D", "R"): .5, ("n", "N"): .1, ("I", "E"): .35, ("I", "i"): .3, ("i", "E"): .4, ("U", "u"): .35, ("A", "'"): .15,
        ("U", "A"): .8, ("I", "A"): .9, ("E", "A"): .9, ("h", "A"): .5, ("h", "E"): .7, ("h", "I"): .8, ("b", "p"): .7, ("d", "t"): .7, ("g", "k"): .7, ("j", "c"): .7, ("h", "x"): .6, ("m", "n"): .7}
NEAR.update({(b, a): c for (a, b), c in list(NEAR.items())})
FAINT = {"H": .15, "i": .12, "u": .12, "'": .2, "N": .3, "A": .6, "I": .6, "E": .6, "U": .65, "h": .55}  # sounds that are easily missed or added
MERGE = str.maketrans({"q": "k", "x": "k", "G": "g", "z": "j", "f": "p", "S": "s", "T": "t", "D": "d", "R": "r", "N": "n", **{c: None for c in "H'iuIUEAh"}})
AFTER = set("نے کو کا کی کے سے میں پر ہی تک بھی والا والی والے گا گی گے".split())  # Hindi writes these together with the word before them
WRITE = {"b": "ب", "p": "پ", "t": "ت", "T": "ٹ", "s": "س", "j": "ج", "c": "چ", "h": "ہ", "x": "خ", "d": "د", "D": "ڈ", "z": "ز", "r": "ر", "R": "ڑ", "S": "ش", "G": "غ", "f": "ف", "q": "ق", "k": "ک", "g": "گ", "l": "ل", "m": "م", "n": "ن", "N": "ن", "U": "و", "I": "ی", "E": "ے", "A": "ا", "H": "ھ"}
SPLIT, CROSS, COMMON, AGREE, UNKNOWN, WORD, JOINED, LONGEST = 0.55, 0.75, 0.136, 0.56, 1.01, 0.25, 0.068, 9  # weights, tuned on 24 recordings and checked on others
SHORT = {"کہ": "ki", "نہ": "n", "یہ": "Ih", "وہ": "Uh", "اللہ": "AlAh"}
TRUST = 0.8  # when Whisper is very sure of its sentence, its words weigh more
SUBJECT = "پیشگی بھٹہ بھٹے بھٹی اینٹ اینٹیں اینٹوں زمیندار ہاری جمعدار منشی مالک کھاتہ کھاتے رسید مزدور مزدوری مزدوروں قرض قرضہ تنخواہ اجرت روپے پیسے ہزار لاکھ شناختی کارڈ کاغذات کاغذ انگوٹھا دھمکی مارا مارتے بچے بچوں خاندان وکیل پولیس فصل کھیت سیلاب".split()


def of_hindi(word: str) -> str:
    word, out, i = unicodedata.normalize("NFC", word), [], 0
    while i < len(word):
        c = word[i] + "़" if i + 1 < len(word) and word[i + 1] == "़" else word[i]
        i += len(c)
        if c == "्" and out and i < len(word) and HINDI.get(word[i], "")[:1] == out[-1][:1] != "":
            out.pop()  # a doubled letter (पक्का) is written once in Urdu (پکا). Two of the same with a short vowel between them (मदद) stay two (مدد)
            continue
        out.append(HINDI[c] if c in HINDI else URDU.get(c, HINDI.get(unicodedata.normalize("NFD", c), "")))
    return re.sub(r"([AIUEiuN])\1+", r"\1", "".join(out))


def of_urdu(word: str) -> str:
    if word in SHORT:
        return SHORT[word]
    s = re.sub(r"^A(?=[IUE])", "", "".join(URDU.get(c, "") for c in word))
    if len(s) > 2 and s.endswith("h") and s[-2] not in "AIEU":
        s = s[:-1] + "A"
    return s


def skeleton(sounds: str) -> str:
    return re.sub(r"(.)\1+", r"\1", sounds.translate(MERGE))


@lru_cache(300_000)
def apart(a: str, b: str) -> float:
    """How different two words sound. 0 is the same."""
    d = [0.0]
    for y in b:
        d.append(d[-1] + FAINT.get(y, 1.0))
    for x in a:
        gone, before = FAINT.get(x, 1.0), d[0]
        d[0] = before + gone
        for j, y in enumerate(b, 1):
            here = d[j]
            swap = 0.0 if x == y else NEAR.get((x, y), 1.2 if (x in VOWELS) == (y in VOWELS) else 1.6)
            d[j] = min(here + gone, d[j - 1] + FAINT.get(y, 1.0), before + swap)
            before = here
    return d[-1]


def close(a: str, b: str) -> bool:
    if len(a) > len(b):
        a, b = b, a
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    return len(b) - len(a) == 1 and any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def syllables(sounds: str) -> list[str]:
    out: list[str] = []
    for c in sounds:
        if out and (c in VOWELS or c in "HN" or c == out[-1][-1]):
            out[-1] += c
        else:
            out.append(c)
    return out


class Joiner:
    def __init__(self, words: Path) -> None:
        self.rare: dict[str, float] = {}
        self.like: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for line in words.read_text(encoding="utf-8").splitlines():
            word, _, cost = line.partition("\t")
            if cost:
                self.add(word, int(cost) / 100)
        for word in SUBJECT:
            self.add(word, 3.4)

    def add(self, word: str, cost: float) -> None:
        if word not in self.rare:
            sounds = of_urdu(word)
            self.like[skeleton(sounds)].append((word, sounds))
        self.rare[word] = min(cost, self.rare.get(word, 99))

    def join(self, heard: str, written: list[tuple[float, str]]) -> str:
        """`heard`: what the sound model wrote. `written`: Whisper's sentences, the most likely one first, each with its score."""
        raw = re.sub(r"[^\w\s\u0900-\u097f]", " ", heard).split()
        parts: list[str] = []
        edges = {0}
        for r in raw:
            s = [r] if r.isdigit() else syllables(of_hindi(r))
            if s:
                parts += s
                edges.add(len(parts))
        n = len(parts)
        if not n:
            return written[0][1] if written else ""
        votes: dict[str, list[tuple[float, float]]] = defaultdict(list)
        weight = [math.exp(8 * (s - written[0][0])) for s, _ in written]
        for (_, sentence), q in zip(written, weight):
            ws = re.sub(r"[^\w\s]", " ", sentence).split()
            for i, w in enumerate(ws):
                votes[w].append(((i + .5) / len(ws), q / sum(weight)))
        agree = AGREE + TRUST * math.exp(9 * written[0][0]) if written else AGREE
        seen: dict[str, dict[str, str]] = defaultdict(dict)
        for w in votes:
            if re.fullmatch("[\u0621-\u06d3]+", w):
                seen[skeleton(of_urdu(w))][w] = of_urdu(w)
        best: list[tuple[float, int, str]] = [(0.0, 0, "")] + [(1e9, 0, "")] * n
        for i in range(n):
            if best[i][0] >= 1e9:
                continue
            for j in range(i + 1, min(n, i + LONGEST) + 1):
                sounds = "".join(parts[i:j])
                k = skeleton(sounds)
                base = best[i][0] + WORD + CROSS * sum(1 for b in range(i + 1, j) if b in edges)
                at = (i + j) / 2 / n
                options = {**dict(self.like.get(k, ())), **seen.get(k, {})}
                if len(k) >= 2:  # one sound heard differently
                    for other, words in seen.items():
                        if other != k and close(other, k):
                            options.update(words)
                if not options and len(k) >= 3:
                    for a in range(len(k)):
                        for x in ("", *"kgcjtdnpbmrls"):
                            options.update(self.like.get(k[:a] + x + k[a + 1:], ()))
                for w, s in options.items():
                    c = apart(sounds, s)
                    if c > 1.6 + .25 * len(s):
                        continue
                    c += COMMON * self.rare.get(w, 7.5) + (0 if i in edges else JOINED if w in AFTER else SPLIT)
                    if w in votes:
                        c -= agree * min(1.0, sum(q for place, q in votes[w] if abs(place - at) < .18))
                    if base + c < best[j][0]:
                        best[j] = (base + c, i, w)
                if j - i <= 5:  # a word that is in no list: write it as it sounds
                    c = UNKNOWN + COMMON * 8 + (0 if i in edges else SPLIT)
                    if base + c < best[j][0]:
                        best[j] = (base + c, i, sounds if sounds.isdigit() else re.sub("ے(?=.)", "ی", "".join(WRITE.get(x, "") for x in sounds)))
        out, j = [], n
        while j:
            _, i, w = best[j]
            out.append(w)
            j = i
        return stops(out[::-1], written[0][1] if written else "")


def stops(words: list[str], sentence: str) -> str:
    """Full stops and commas come from Whisper's sentence, where both have the same word."""
    marked = sentence.split()
    bare = [re.sub(r"[^\w]", "", w) for w in marked]
    for m in SequenceMatcher(a=words, b=bare, autojunk=False).get_matching_blocks():
        for x in range(m.size):
            if marked[m.b + x][-1:] in "۔؟،!":
                words[m.a + x] += marked[m.b + x][-1]
    return " ".join(w for w in words if w)
