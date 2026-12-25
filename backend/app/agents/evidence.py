"""Agent 3: Evidence Intelligence. Reads documents, never treats a reading as fact."""
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..enums import DataSource, EvidenceKind, EvidenceStatus, ReviewState, SourceType, TxnKind
from ..models import DebtRecord, DebtTransaction, EvidenceDocument, OcrExtraction
from ..ocr import engine as ocr
from ..services import textnorm as tn
from ..services.core import rs
from ..services.phrases import say, when
from ..storage import IMAGE, load
from .base import Agent, Ctx, Result

KIND_WORDS = [  # checked in this order
    (TxnKind.INTEREST_OR_CHARGE, "interest sood markup charge charges fine penalty commission سود جرمانہ وياج ڏنڊ جریمه"),
    (TxnKind.REPAYMENT, "repaid repayment returned wapsi واپسی واپس ادائیگی واپسي بېرته"),
    (TxnKind.DEDUCTION, "deduct deducted deduction cut katoti کٹوتی ڪٽوتي کمښت"),
    (TxnKind.ADVANCE, "advance advanced peshgi loan qarz پیشگی پيشگي پېشګي قرض اڌار"),
    (TxnKind.WAGE_CREDIT, "wage wages mazdoori salary pay مزدوری مزدوري اجرت پگهار"),
    (TxnKind.STATED_BALANCE, "balance baqaya total بقایا باقی باقي بقايا کل ٽوٽل"),
]
PAGE = re.compile(r"(?:page|صفحہ|صفحو)\s*(\d{1,3})\s*(?:of|/|از|مان)\s*(\d{1,3})", re.I)
NUM = re.compile(r"\d{1,3}(?:[,،٬]\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?")
DATE_CHUNK = re.compile(r"(?<!\d)\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4}(?!\d)")


SHAPES = {c: g for g in ("بپتٹثنيیىئٻڀٽٿڃپڦڻټڼۍېەۀ", "جچحخڄڇڃځڅ", "دڈذڌڏڊڍډ", "رڑزژڙړږ", "سشصضښ", "طظ", "عغ", "فقڦ", "كکڪگڳڱګ", "وؤۆ", "هہھةۃ", "مم", "لل", "اآأإ") for c in g}


def skeleton(word: str) -> str:
    """Letters without their dots, because dots are what a blurred photo or an OCR model loses first."""
    return "".join(SHAPES.get(c, c)[0] for c in word if c != "ء" and not "\u064b" <= c <= "\u065f")


def distance(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (x != y))
    return d[-1]


def kind_of(text: str) -> TxnKind:
    """What an entry is about. A word read slightly wrong still counts if only one known word is close to it."""
    words = set(re.findall(r"[^\W\d_]+", text.lower()))
    for kind, vocab in KIND_WORDS:
        if words & set(vocab.split()):
            return kind
    near = {kind for kind, vocab in KIND_WORDS for v in vocab.split() for w in words
            if len(v) >= 4 and len(w) >= 4 and abs(len(v) - len(w)) <= 2 and (w.isascii() == v.isascii()) and (not w.isascii() or w[0] == v[0]) and distance(skeleton(w), skeleton(v)) <= (1 if len(v) < 8 else 2)}
    return near.pop() if len(near) == 1 else TxnKind.UNKNOWN


def parse_ledger(text: str, today: date, doubtful: frozenset[int] = frozenset()) -> dict:
    """Pull dated money lines out of OCR text. Lines it cannot read are listed for a person, not guessed."""
    rows, unread = [], []
    clean = tn.ascii_digits(text)
    # a heading row such as "Date | Description | Amount | Balance" has the word for balance and no numbers
    has_balance_column = any(kind_of(x) == TxnKind.STATED_BALANCE and not re.search(r"\d", x) for x in clean.splitlines())
    page = PAGE.search(clean)
    for no, line in enumerate(clean.splitlines(), start=1):
        if not line.strip() or PAGE.search(line):
            continue
        d, precision = tn.parse_date(line, today)
        body = DATE_CHUNK.sub(" ", line)
        if precision == "MONTH" or (precision == "DAY" and body == line):
            body = re.sub(r"\b\d{1,2}\b(?=\s*[^\W\d]+\s*\d{4})", " ", body)
            body = re.sub(r"(?<!\d)(?:19|20)\d\d(?!\d)", " ", body, count=1)
        nums = [Decimal(re.sub(r"[,،٬]", "", n)) for n in NUM.findall(body)]
        nums = [n for n in nums if n >= 10]
        kind = kind_of(body)
        if not nums:
            continue
        if d is None and kind == TxnKind.UNKNOWN:
            if len(nums) >= 1 and any(n >= 100 for n in nums):
                unread.append({"line": no, "text": line.strip()[:160]})
            continue
        m = re.search(r"\S*/\S*|\d{1,2}[.\-]\d{1,2}[.\-]\d{2,4}", line)
        label = re.sub(r"\s{2,}", " ", NUM.sub(" ", body)).strip(" |.-:،") or "(no description)"
        base = dict(line=no, date=d.isoformat() if d and precision == "DAY" else None, date_text=(m[0] if m else (d.isoformat()[:7] if d else None)), description=label[:200], doubt=no in doubtful)
        if precision == "UNREADABLE":
            base["date_text"] = f"{m[0] if m else ''} (not a real date)".strip()
        if len(nums) >= 2 and has_balance_column and kind != TxnKind.STATED_BALANCE:
            rows.append({**base, "kind": kind.value, "amount": str(nums[-2])})
            rows.append({**base, "kind": TxnKind.STATED_BALANCE.value, "amount": str(nums[-1]), "description": "Balance written in the record"})
        elif len(nums) == 1:
            rows.append({**base, "kind": kind.value, "amount": str(nums[0])})
        else:
            unread.append({"line": no, "text": line.strip()[:160]})
    return {"rows": rows, "unread_lines": unread, "page": int(page[1]) if page else None, "total_pages": int(page[2]) if page else None}


@dataclass
class Issue:
    code: str
    params: dict = field(default_factory=dict)

    def text(self, lang: str = "staff") -> str:
        return say(self.code, lang, **self.params)


def find_issues(parsed: dict, confidence: float | None) -> list[Issue]:
    """Things a person should look at. None of them says the record or the worker is wrong."""
    issues = []
    dates = [date.fromisoformat(r["date"]) for r in parsed["rows"] if r["date"] and r["kind"] != "STATED_BALANCE"]
    if any(b < a for a, b in zip(dates, dates[1:], strict=False)):
        issues.append(Issue("ORDER"))
    for a, b in zip(sorted(dates), sorted(dates)[1:], strict=False):
        if (b - a).days > 270:
            issues.append(Issue("GAP", {"a": f"{a:%d/%m/%Y}", "b": f"{b:%d/%m/%Y}"}))
    if any("not a real date" in (r["date_text"] or "") for r in parsed["rows"]):
        issues.append(Issue("BAD_DATE"))
    if parsed["unread_lines"]:
        issues.append(Issue("UNREAD", {"n": len(parsed["unread_lines"])}))
    running = None
    for r in parsed["rows"]:
        amount, kind = Decimal(r["amount"]), r["kind"]
        if kind == "STATED_BALANCE":
            if running is not None and running >= 0 and amount != running:
                issues.append(Issue("BALANCE", {"line": r["line"], "x": rs(amount), "y": rs(running)}))
            running = amount
        elif kind in ("ADVANCE", "INTEREST_OR_CHARGE"):
            running = (running or 0) + amount
        elif kind in ("REPAYMENT", "DEDUCTION") and running is not None:
            running -= amount
    doubt = sum(1 for r in parsed["rows"] if r.get("doubt"))
    if doubt:
        issues.append(Issue("DOUBT", {"n": doubt}))
    if confidence is not None and confidence < 65:
        issues.append(Issue("LOW_CONF"))
    return issues


def missing_pages(pages: list[tuple[int | None, int | None]]) -> list[Issue]:
    """`pages` holds (page number, total pages) as printed on each document."""
    out = []
    for total in sorted({t for _, t in pages if t and t < 200}):
        gone = sorted(set(range(1, total + 1)) - {p for p, t in pages if t == total})
        if gone:
            out.append(Issue("PAGES", {"total": total, "pages": ", ".join(map(str, gone))}))
    return out


def compare(rows: list[dict], a: dict, start: tuple[int | None, int | None], lang: str) -> list[dict]:
    """What the worker said next to what the paper says. Differences are questions for a person, never a verdict."""
    rows = [r for r in rows if r.get("worker_says") != "WRONG"]
    dated = sorted((r for r in rows if r["date"]), key=lambda r: r["date"])
    out = []

    def add(topic: str, you: str, paper: str, same: bool, note: str) -> None:
        out.append({"topic": topic, "title": say(f"cmp_{topic}", lang), "you": you, "paper": paper, "same": same, "note": say(note, lang)})

    advances = [r for r in dated or rows if r["kind"] == "ADVANCE"] or [r for r in rows if r["kind"] == "ADVANCE"]
    if advances and a.get("advance_amount"):
        same = Decimal(a["advance_amount"]) == Decimal(advances[0]["amount"])
        add("ADVANCE", rs(a["advance_amount"]), rs(advances[0]["amount"]), same, "cmp_same" if same else "cmp_differ")
    balances = [r for r in dated or rows if r["kind"] == "STATED_BALANCE"] or [r for r in rows if r["kind"] == "STATED_BALANCE"]
    if balances and a.get("balance_claimed"):
        same = Decimal(a["balance_claimed"]) == Decimal(balances[-1]["amount"])
        add("BALANCE", rs(a["balance_claimed"]), rs(balances[-1]["amount"]), same, "cmp_same" if same else "cmp_differ")
    if dated and any(start):
        first = date.fromisoformat(dated[0]["date"])
        early = bool(start[0] and first.year < start[0])
        add("START", when(*start, lang), f"{first:%d/%m/%Y}", not early, "cmp_start_early" if early else "cmp_start_ok")
    charges = sum((Decimal(r["amount"]) for r in rows if r["kind"] == "INTEREST_OR_CHARGE"), Decimal(0))
    if charges:
        out.append({"topic": "CHARGES", "title": say("INTEREST_OR_CHARGE", lang), "you": None, "paper": rs(charges), "same": None, "note": say("cmp_charges", lang, x=rs(charges))})
    return out


def has_gps(data: bytes) -> bool:
    try:
        from PIL import Image

        return bool(Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")).getexif().get_ifd(0x8825))
    except Exception:
        return False


MONEY_PAPERS = {EvidenceKind.LEDGER, EvidenceKind.RECEIPT, EvidenceKind.WAGE_RECORD, EvidenceKind.OTHER}


def read_document(ev: EvidenceDocument, data: bytes, language: str, today: date) -> OcrExtraction:
    """Read one paper. The original file is never changed; the reading is stored beside it, marked as unchecked."""
    res = ocr.run(data, ev.mime_type, language, handwritten=bool(ev.is_handwritten))
    parsed = parse_ledger(res.text, today, res.doubtful)
    issues = find_issues(parsed, res.confidence)
    if ev.is_handwritten:
        issues.insert(0, Issue("HANDWRITTEN"))
    if ev.mime_type in IMAGE and has_gps(data):
        issues.append(Issue("GPS"))
    if not res.text.strip():
        issues = [i for i in issues if i.code not in ("LOW_CONF",)] + [Issue("NO_TEXT")]
    parsed["issues"] = [[i.code, i.params] for i in issues]
    ev.issues = [i.text() for i in issues]
    ev.page_number, ev.total_pages = parsed["page"] or ev.page_number, parsed["total_pages"] or ev.total_pages
    low = (res.confidence is not None and res.confidence < 65) or len(parsed["unread_lines"]) > len(parsed["rows"])
    ev.status = EvidenceStatus.NEEDS_MANUAL_READING if not res.text.strip() or low or ev.is_handwritten else EvidenceStatus.PROCESSED
    return OcrExtraction(evidence_id=ev.id, engine=res.engine, is_mock=False, languages=res.languages, raw_text=res.text, mean_confidence=Decimal(str(res.confidence)) if res.confidence is not None else None, parsed=parsed)


def paper_view(ev: EvidenceDocument, lang: str) -> dict:
    """One paper as the worker sees it."""
    x = ev.extractions[-1] if ev.extractions else None
    rows = [{**r, "label": say(r["kind"], lang), "money": rs(r["amount"])} for r in x.parsed["rows"]] if x else []
    rows.sort(key=lambda r: (r["date"] is None, r["date"] or "", r["line"], r["kind"] == "STATED_BALANCE"))
    return {"id": str(ev.id), "kind": ev.kind.value, "handwritten": ev.is_handwritten, "image": ev.mime_type in IMAGE, "read": bool(x), "needs_person": ev.status == EvidenceStatus.NEEDS_MANUAL_READING, "rows": rows,
            "issues": [say(c, lang, **p) for c, p in x.parsed.get("issues", [])] if x else [], "page": ev.page_number, "pages": ev.total_pages,
            "text": (x.corrected_text or x.raw_text) if x else "", "text_corrected": bool(x and x.corrected_text)}


def all_rows(docs: list[EvidenceDocument]) -> list[dict]:
    return [r for ev in docs for r in (ev.extractions[-1].parsed["rows"] if ev.extractions else [])]


def first_paper_date(docs: list[EvidenceDocument]):
    """Earliest date read from a paper, for the timeline before the case exists."""
    found = [(date.fromisoformat(r["date"]), ev.kind) for ev in docs for r in (ev.extractions[-1].parsed["rows"] if ev.extractions else []) if r["date"] and r.get("worker_says") != "WRONG"]
    if not found:
        return None
    d, kind = min(found, key=lambda x: x[0])
    return d, {EvidenceKind.WAGE_RECORD: SourceType.WAGE_RECORD, EvidenceKind.RECEIPT: SourceType.RECEIPT_OCR}.get(kind, SourceType.LEDGER_OCR), False


def process_document(ctx: Ctx, ev: EvidenceDocument) -> dict:
    """Turn the reading into money rows for staff. Reads the paper now if that has not happened yet."""
    x = ev.extractions[-1] if ev.extractions else None
    if x is None:
        x = read_document(ev, load(ev.storage_key, ev.sha256), ev.language_hint or ctx.case.worker.preferred_language.value, ctx.at.date())
        ctx.db.add(x)
    if ev.kind in MONEY_PAPERS:
        rows_to_transactions(ctx.db, ctx.case, ev, x)
    return {"evidence_id": str(ev.id), "engine": x.engine, "confidence": float(x.mean_confidence) if x.mean_confidence is not None else None, "rows": len(x.parsed["rows"]), "issues": ev.issues}


def rows_to_transactions(db, case, ev: EvidenceDocument, x: OcrExtraction, skip: set | None = None) -> int:
    debt = db.scalar(select(DebtRecord).where(DebtRecord.case_id == case.id))
    n = 0
    if debt:
        for r in x.parsed["rows"]:
            if skip and (r["line"], TxnKind(r["kind"])) in skip:
                continue
            n += 1
            db.add(DebtTransaction(case_id=case.id, debt_record_id=debt.id, evidence_id=ev.id, line_no=r["line"], txn_date=date.fromisoformat(r["date"]) if r["date"] else None, date_text=r["date_text"],
                                       kind=TxnKind(r["kind"]), amount=Decimal(r["amount"]), description=r["description"], source=DataSource.WORKER_REPORTED if r.get("typed") else DataSource.DOCUMENT_EXTRACTED,
                                       worker_says=r.get("worker_says"), needs_check=bool(r.get("doubt") or ev.is_handwritten), review_state=ReviewState.UNREVIEWED))
    return n


def correct_text(db, ev: EvidenceDocument, text: str, today: date) -> dict:
    """A person corrected the text of a paper. The first reading stays; amounts and dates are taken again from the corrected words."""
    x = ev.extractions[-1] if ev.extractions else None
    if x is None:
        x = OcrExtraction(evidence_id=ev.id, engine="typed by a person", is_mock=False, languages=ev.language_hint or "en", raw_text="", parsed={"rows": [], "unread_lines": [], "page": None, "total_pages": None, "issues": []})
        db.add(x)
        db.flush()
        db.refresh(ev)
    parsed = parse_ledger(text, today)
    issues = [i for i in find_issues(parsed, None) if i.code != "LOW_CONF"]
    parsed["issues"] = [[i.code, i.params] for i in issues]
    x.corrected_text, x.parsed = text, {**parsed, "from_corrected_text": True}
    ev.issues = [i.text() for i in issues]
    ev.page_number, ev.total_pages = parsed["page"] or ev.page_number, parsed["total_pages"] or ev.total_pages
    db.flush()
    return x.parsed


class EvidenceAgent(Agent):
    code, name = "EVIDENCE", "Evidence Intelligence Agent"

    def run(self, ctx: Ctx) -> Result:
        docs = list(ctx.db.scalars(select(EvidenceDocument).where(EvidenceDocument.case_id == ctx.case.id, EvidenceDocument.deleted_at.is_(None))))
        have = set(ctx.db.scalars(select(DebtTransaction.evidence_id).where(DebtTransaction.case_id == ctx.case.id, DebtTransaction.evidence_id.is_not(None))))
        done = [process_document(ctx, ev) for ev in docs if ev.kind in MONEY_PAPERS and ev.id not in have and (not ev.extractions or ev.extractions[-1].parsed.get("rows"))]
        gone = [i.text() for i in missing_pages([(ev.page_number, ev.total_pages) for ev in docs])]
        out = {"documents": len(docs), "read_now": done, "missing_pages": gone, "treated_as_verified": False,
               "note": "Text read by the computer is unconfirmed until a person checks each row." if docs else "No documents were given. This does not weaken the complaint."}
        return Result(out, [("DEBT", f"{sum(d['rows'] for d in done)} money row(s) extracted, all unconfirmed."), ("CLAIMS", "Document figures are available for comparison.")])
