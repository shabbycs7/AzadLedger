"""Retrieval over the legal knowledge base (BM25, pure Python, runs on any CPU).

Answers are assembled only from retrieved records, so a provision that is not in the database cannot be cited.
"""
import math
import re
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import KbStatus
from ..models import LegalReference

STOP = set("a an the of to in on for and or is are was be been by with at from it its this that they he she we i my me our us you your do does did can may how what "
           "when where which who whom whose if not no have has had there their them any all as will about under after before into say says tell explain mean means law laws act acts legal section article rule sindh pakistan get go going want need allowed ask please there کیا ہے ہیں میں کا کی کے کو سے پر کرنا کرنے ضروری اور یہ وہ ہم آپ مجھے مجھ نہیں ڇا آهي ۾ جو جي کي سان ڪرڻ ضروري مون اسان ایا دی ده په کې د ته نه باید".split())
# Everyday words, including Urdu/Sindhi/Pashto, mapped to the vocabulary used in the records.
SYNONYMS = {
    "loan": "debt repay", "owe": "debt repay", "qarz": "debt repay", "قرض": "debt repay", "پور": "debt repay", "peshgi": "advance bonded debt", "پیشگی": "advance bonded debt",
    "پيشگي": "advance bonded debt", "پېشګي": "advance bonded debt", "salary": "wages pay", "pay": "wages", "paid": "wages", "unpaid": "wages delay", "مزدوری": "wages", "مزدوري": "wages",
    "اجرت": "wages", "locked": "confined confinement", "trapped": "confined confinement", "leave": "freedom movement confined", "بچے": "child children", "ٻار": "child children",
    "ماشومان": "child children", "child": "children", "kids": "child children", "beaten": "violence dignity", "cnic": "identity card birth certificate", "شناختی": "cnic identity", "شناختي": "cnic identity",
    "وکیل": "lawyer court", "عدالت": "court", "habeas": "confinement release", "punishment": "penalty prison", "jail": "prison penalty", "sold": "trafficking slave", "bonded": "bonded labour",
    "واپس": "repay", "واپسي": "repay", "پولیس": "cognizable police", "پوليس": "cognizable police", "کٹوتی": "deduction wages", "ڪٽوتي": "deduction wages",
    "سزا": "penalty prison", "زبردستی": "forced labour", "زبردستي": "forced labour", "police": "cognizable fir", "bail": "bailable",
}


def tokens(text: str) -> list[str]:
    raw = [w for w in re.findall(r"[^\W_]+", text.lower()) if w not in STOP]
    out = []
    for w in raw:
        out.append(w)
        out.extend(SYNONYMS.get(w, "").split())
    return [w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in out]


def _doc(x: LegalReference) -> list[str]:
    return tokens(" ".join([x.act_name, x.section, x.heading, x.heading, x.summary, x.keywords, x.keywords, " ".join(x.topics).replace("_", " "), x.exact_text or ""]))


def search(db: Session, query: str, *, limit: int = 5, include_not_citable: bool = False, topics: list[str] | None = None) -> list[tuple[LegalReference, float]]:
    rows = list(db.scalars(select(LegalReference)))
    if not include_not_citable:
        rows = [x for x in rows if x.status != KbStatus.NOT_CITABLE]
    if not rows:
        return []
    docs = [Counter(_doc(x)) for x in rows]
    lengths = [sum(d.values()) for d in docs]
    avg = sum(lengths) / len(lengths)
    q = set(tokens(query))
    df = {w: sum(1 for d in docs if w in d) for w in q}
    out = []
    for x, d, n in zip(rows, docs, lengths, strict=True):
        s, matched = 0.0, 0
        for w in q:
            if w in d:
                matched += 1
                idf = math.log(1 + (len(rows) - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * d[w] * 2.5 / (d[w] + 1.5 * (0.25 + 0.75 * n / avg))
        sec = re.search(r"(?:section|article|sec\.?|art\.?)\s*(\d+[a-z]?)", query.lower())
        if sec and re.search(rf"\b{sec[1]}\b", x.section.lower()):
            s += 6
        if topics:
            s += 1.5 * len(set(topics) & set(x.topics))
        if s > 0:
            out.append((x, round(s, 3)))
    out.sort(key=lambda p: -p[1])
    return out[:limit]


MIN_SCORE = 3.2  # below this the honest answer is "no verified source found"


def coverage(query: str, ref: LegalReference) -> float:
    """Share of the question's own words that the record covers, directly or through a synonym. A question about the
    'minimum wage' must not be answered with a record that only mentions 'wage'."""
    doc = set(_doc(ref))
    words = [w for w in re.findall(r"[^\W_]+", query.lower()) if w not in STOP]
    if not words:
        return 1.0
    return sum(1 for w in words if doc & set(tokens(w))) / len(words)


def by_topics(db: Session, wanted: list[str]) -> list[LegalReference]:
    rows = db.scalars(select(LegalReference).where(LegalReference.status != KbStatus.NOT_CITABLE))
    scored = [(len(set(wanted) & set(x.topics)), x) for x in rows]
    return [x for n, x in sorted(scored, key=lambda p: (-p[0], p[1].act_code, p[1].section)) if n]


CITATION = re.compile(r"\b(?:section|sections|article|articles|rule|rules|s\.|art\.)\s*(\d+[A-Z]?)(?:\s*\(\w+\))?", re.I)


def unknown_citations(db: Session, text: str, allowed_ids: list[str] | None = None) -> list[str]:
    """Any 'section 12' / 'Article 11' in a text that does not exist as a citable record is reported."""
    rows = db.scalars(select(LegalReference).where(LegalReference.status != KbStatus.NOT_CITABLE))
    known = {m.lower() for x in rows for m in re.findall(r"\d+[A-Z]?", x.section)}
    return sorted({m[0] for m in CITATION.finditer(text) if m[1].lower() not in known})
