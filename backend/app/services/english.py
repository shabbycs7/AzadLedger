"""English beside every word that was written or spoken in Urdu, Sindhi or Pashto, for the people who work on a case.

The computer translates on this machine, once, and the result is kept. It is always marked as a computer translation and never replaces the original.
"""
import hashlib
import hmac
import logging
import re
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import SessionLocal
from ..models import Case, CaseNote, CaseRecord, Claim, Complaint, EvidenceDocument, Translation, WitnessStatement
from ..ocr import translator
from . import textnorm as tn

log = logging.getLogger("azad_ledger.english")
LETTER = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06d5\u06ee\u06ef\u06fa-\u06ff\u0750-\u077f]")
SINDHI, PASHTO = set("ٻڀٺٽڦڄڃڇڊڍڏڌڙڪڳڱڻ۾۽"), set("ټځڅډړږښګڼېۍ")
SMALL = "zero one two three four five six seven eight nine ten eleven twelve".split()
VERSION = "nllb-600m-2"


def foreign(text: str | None) -> bool:
    """Words in Arabic script, not just a name or a number inside an English sentence."""
    if not text:
        return False
    n = len(LETTER.findall(text))
    return n >= 2 and n > 0.3 * sum(ch.isalpha() for ch in text)


def language_of(text: str, hint: str | None = None) -> str:
    """The letters give Sindhi and Pashto away. Everything else in Arabic script is read as Urdu."""
    sd, ps = sum(ch in SINDHI for ch in text), sum(ch in PASHTO for ch in text)
    if max(sd, ps) >= max(1, 0.02 * len(text)):
        return "sd" if sd >= ps else "ps"
    return hint if hint in ("ur", "sd", "ps") and not re.search("[ںےہھٹڈڑ]", text) else "ur"


def fingerprint(text: str, language: str) -> str:
    return hmac.new(get_settings().data_encryption_key.split(",")[0].encode(), f"{VERSION}|{language}|{text}".encode(), hashlib.sha256).hexdigest()


def same_numbers(source: str, english: str) -> bool:
    there = set(re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", english)))
    low = english.lower()
    return all(n in there or n.isdigit() and int(n) < len(SMALL) and SMALL[int(n)] in low for n in re.findall(r"\d+", re.sub(r"(?<=\d)[,٬](?=\d)", "", source)))


def known(db: Session, text: str, language: str) -> Translation | None:
    return db.scalar(select(Translation).where(Translation.digest == fingerprint(text, language)))


def english(text: str | None, hint: str | None = None) -> dict | None:
    """The kept translation, or a new one. None if nothing needs translating or the translation files are not on this computer."""
    text = (text or "").strip()
    if not foreign(text):
        return None
    lang = language_of(text, hint)
    with SessionLocal() as db:
        if row := known(db, text, lang):
            return {"english": row.english, "language": lang, "numbers_match": row.numbers_match}
    lines, match = [], True
    for line in text.splitlines():
        if not foreign(line):
            lines.append(tn.ascii_digits(line))
            continue
        plain = tn.plain_numbers(line)
        out = translator.to_english(plain, lang)
        if out is None:
            return None
        out = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", ",", out)  # 50 000 -> 50,000
        match = match and same_numbers(plain, out)
        lines.append(out)
    result = "\n".join(lines).strip()
    if not result:
        return None
    with SessionLocal() as db:
        if not known(db, text, lang):
            db.add(Translation(digest=fingerprint(text, lang), language=lang, english=result, numbers_match=match))
            try:
                db.commit()
            except Exception:  # another request was faster
                db.rollback()
    return {"english": result, "language": lang, "numbers_match": match}


def beside(text: str | None, hint: str | None = None) -> str:
    """For documents: the English of a text, or an empty string."""
    x = english(text, hint)
    return (x["english"] + ("" if x["numbers_match"] else " [compare the numbers with the original]")) if x else ""


# ---------------------------------------------------------------- the whole case, ahead of time

_busy = threading.Lock()


def translate_statement(db: Session, comp: Complaint) -> bool:
    """Fills the empty translation of the worker's own statement. A person's translation is never touched."""
    if comp.translation_en or not foreign(comp.original_statement):
        return False
    x = english(comp.original_statement, comp.language.value)
    if not x:
        return False
    comp.translation_en, comp.translation_status = x["english"], "MACHINE_UNVERIFIED"  # the language of the words, not of the screen, decides
    return True


def words_of(db: Session, case: Case) -> list[tuple[str | None, str]]:
    lang = case.complaint.language.value
    q = lambda m: db.scalars(select(m).where(m.case_id == case.id)).unique()  # noqa: E731
    out: list[str | None] = [case.complaint.worker_correction_note]
    out += [c.original_wording for c in q(Claim)] + [w.statement for w in q(WitnessStatement)] + [r.text for r in q(CaseRecord)] + [n.body for n in q(CaseNote)]
    for ev in q(EvidenceDocument):
        out.append(ev.transcript)
        if ev.extractions:
            x = ev.extractions[-1]
            out.append(x.corrected_text or x.raw_text)
    return [(t, lang) for t in out]


def prepare(case_id=None) -> None:
    """Translates ahead of time, in the background, so the dashboards open with the English already there."""
    if not translator.available() or not _busy.acquire(blocking=case_id is not None):
        return
    try:
        with SessionLocal() as db:
            ids = [case_id] if case_id else list(db.scalars(select(Case.id).where(Case.deleted_at.is_(None)).order_by(Case.submitted_at.desc())))
        for i in ids:
            with SessionLocal() as db:
                case = db.get(Case, i)
                if not case or not case.complaint:
                    continue
                if translate_statement(db, case.complaint):
                    db.commit()
                for text, lang in words_of(db, case):
                    english(text, lang)
    except Exception:
        log.exception("translating ahead of time stopped; pages translate when they are opened")
    finally:
        _busy.release()


def in_background(case_id=None, after: float = 0) -> None:
    if translator.available():
        t = threading.Timer(after, prepare, args=(case_id,))
        t.daemon, t.name = True, "english"
        t.start()
