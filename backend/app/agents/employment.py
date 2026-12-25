"""Agent 2: Employment History. Builds an approximate timeline from what people remember. It never produces an exact date from memory.

`build_timeline` works on answers alone, so the worker sees the timeline grow while they answer. After sending, the same function feeds the staff timeline.
"""
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select

from ..enums import ClaimCategory, DatePrecision, EventVerification, ReviewState, SourceType, TxnKind
from ..models import Claim, DebtTransaction, EmploymentHistory, EmploymentTimelineEvent, EvidenceDocument, WitnessStatement
from ..services.phrases import say, when
from ..services.questions import BY_KEY, option_label
from .base import Agent, Ctx, Result

FLOODS = {"start_vs_flood": 2010, "start_vs_flood22": 2022}
MEMORY = 1  # a remembered year is read as "that year, give or take one"


@dataclass
class Clue:
    code: str
    low: int | None
    high: int | None
    params: dict = field(default_factory=dict)

    def text(self, lang: str = "staff") -> str:
        return say(self.code, lang, **self.params)

    def as_dict(self) -> dict:
        return {"label": self.text(), "low": self.low, "high": self.high}


def build_clues(a: dict, year_now: int) -> list[Clue]:
    clues: list[Clue] = []
    if a.get("start_year"):
        y = int(a["start_year"])
        clues.append(Clue("clue_year", y - MEMORY, min(y + MEMORY, year_now), {"y": y}))
    if a.get("start_age") is not None and a.get("current_age") is not None and a["current_age"] >= a["start_age"]:
        y = year_now - (a["current_age"] - a["start_age"])
        clues.append(Clue("clue_age", y - 2, min(y + 2, year_now), {"a": a["start_age"], "b": a["current_age"]}))
    for key, ago, name in (("start_vs_marriage", "marriage_years_ago", "marriage"), ("start_vs_first_child", "first_child_age", "child")):
        if a.get(key) in ("BEFORE", "AFTER") and a.get(ago) is not None:
            y = year_now - a[ago]
            clues.append(Clue(f"clue_{a[key].lower()}_{name}", *((None, y + MEMORY) if a[key] == "BEFORE" else (y - MEMORY, None)), {"y": y}))
    for key, y in FLOODS.items():
        if a.get(key) in ("BEFORE", "AFTER"):
            clues.append(Clue(f"clue_{a[key].lower()}_flood", *((None, y) if a[key] == "BEFORE" else (y, None)), {"y": y}))
    if a.get("others_year") and a.get("others_remember") in ("FAMILY", "CO_WORKER"):
        y = int(a["others_year"])
        clues.append(Clue("clue_family" if a["others_remember"] == "FAMILY" else "clue_coworker", y - MEMORY, min(y + MEMORY, year_now), {"y": y}))
    return clues


def combine(clues: list[Clue], year_now: int) -> tuple[int | None, int | None, bool]:
    """Overlap of all clues. If they do not overlap, return the widest span and flag it, instead of choosing a winner."""
    if not clues:
        return None, None, True
    lows, highs = [c.low for c in clues if c.low is not None], [c.high for c in clues if c.high is not None]
    low, high = max(lows, default=None), min(highs, default=None)
    if low is not None and high is None:
        high = year_now
    if low is not None and high is not None and low > high:
        return min(lows + highs), max(lows + highs), False
    return low, high, True


def clash(clues: list[Clue]) -> tuple[Clue, Clue] | None:
    """The two memories that are furthest apart, so the worker can be asked about exactly those."""
    pairs = [(a.low - b.high, a, b) for a in clues for b in clues if a.low is not None and b.high is not None and a.low > b.high]
    return max(pairs, key=lambda p: p[0])[1:] if pairs else None


@dataclass
class Event:
    """One line of the timeline: what happened, when (as a range), who says so, how sure it is, and whether anyone has checked it."""
    code: str
    low: date | None
    high: date | None
    precision: DatePrecision
    source: SourceType
    status: EventVerification
    sure: tuple[str, dict]
    source_code: str = "src_you"
    detail: str = ""  # extra words, already the worker's own or a proper name

    def view(self, lang: str) -> dict:
        exact = self.precision == DatePrecision.EXACT_DOCUMENTED
        shown = self.low.strftime("%d/%m/%Y") if exact and self.low else str(self.low.year) if self.precision == DatePrecision.MONTH and self.low else when(self.low.year if self.low else None, self.high.year if self.high else None, lang)
        return {"code": self.code, "text": say(self.code, lang), "detail": self.detail, "when": shown, "from": self.low.isoformat() if self.low else None, "to": self.high.isoformat() if self.high else None,
                "exact_on_paper": exact, "source": say(self.source_code, lang), "sure": say(self.sure[0], lang, **self.sure[1]), "status": self.status.value, "marker": self.code.startswith("FLOOD")}


def _years(low: int | None, high: int | None) -> tuple[date | None, date | None]:
    return date(low, 1, 1) if low else None, date(high, 12, 31) if high else None


def build_timeline(a: dict, today: date, *, first_paper: tuple[date, SourceType, bool] | None = None, lang: str = "en") -> dict:
    """Pure function. `first_paper` is the earliest date read from a document, its type, and whether a person has checked the reading."""
    clues = build_clues(a, today.year)
    low, high, fits = combine(clues, today.year)
    told, unchecked = EventVerification.WORKER_REPORTED, EventVerification.UNVERIFIED
    sure = ("sure_none", {}) if not clues else ("sure_clash", {}) if not fits else ("sure_clues", {"n": len(clues)})
    precision = DatePrecision.UNKNOWN if not (low or high) else DatePrecision.YEAR if low == high else DatePrecision.RANGE
    events = [Event("WORK_STARTED", *_years(low, high), precision, SourceType.WORKER_INTERVIEW, told if clues else unchecked, sure)]

    def remembered(code: str, y: int, **kw) -> None:
        lo, hi = _years(y - MEMORY, min(y + MEMORY, today.year))
        events.append(Event(code, lo, hi, DatePrecision.RANGE, kw.pop("source", SourceType.WORKER_INTERVIEW), kw.pop("status", told), kw.pop("sure", ("sure_year", {})), **kw))

    if a.get("advance_at_start") == "YES":
        events.append(Event("ADVANCE_AT_START", *_years(low, high), precision, SourceType.WORKER_INTERVIEW, told, sure))
    elif a.get("advance_at_start") == "LATER":
        events.append(Event("ADVANCE_LATER", *_years(low, None), DatePrecision.RANGE if low else DatePrecision.UNKNOWN, SourceType.WORKER_INTERVIEW, told, sure))
    for key, code in (("marriage_years_ago", "MARRIAGE"), ("first_child_age", "FIRST_CHILD")):
        if a.get(key) is not None:
            remembered(code, today.year - a[key])
    if a.get("family_before") == "YES":
        who = ", ".join(option_label(BY_KEY["family_who"], c, lang) for c in a.get("family_who") or [])
        if a.get("family_since"):
            remembered("FAMILY_BEFORE", int(a["family_since"]), detail=who)
        else:
            events.append(Event("FAMILY_BEFORE", None, date(low, 12, 31) if low else None, DatePrecision.UNKNOWN, SourceType.WORKER_INTERVIEW, told, ("sure_year", {}) if low else ("sure_none", {}), detail=who))
    for key, code in (("stopped_year", "STOPPED"), ("returned_year", "RETURNED")):
        if a.get(key):
            remembered(code, int(a[key]))
    if a.get("others_year") and a.get("others_remember") in ("FAMILY", "CO_WORKER"):
        family = a["others_remember"] == "FAMILY"
        remembered("OTHERS_RECALL", int(a["others_year"]), source=SourceType.FAMILY_STATEMENT if family else SourceType.WITNESS_STATEMENT, status=unchecked, sure=("sure_others", {}),
                   source_code="src_family" if family else "src_coworker")
    if a.get("ngo_year"):
        remembered("EARLIER_NGO", int(a["ngo_year"]), sure=("sure_ngo", {}))
    for key, y in FLOODS.items():
        if a.get(key) in ("BEFORE", "AFTER"):
            events.append(Event(f"FLOOD_{y}", date(y, 7, 1), date(y, 9, 30), DatePrecision.MONTH, SourceType.HISTORICAL_EVENT, EventVerification.CORROBORATED, ("sure_marker", {}), "src_history"))
    if first_paper:
        d, src, checked = first_paper
        events.append(Event("FIRST_LEDGER_ENTRY", d, d, DatePrecision.EXACT_DOCUMENTED, src, EventVerification.DOCUMENT_SUPPORTED if checked else unchecked, ("sure_paper", {}), "src_paper"))
    events.sort(key=lambda e: (e.low or e.high or date.max, e.high or date.max))
    return {"low": low, "high": high, "fits": fits, "precision": precision, "clues": clues, "sure": sure, "clash": None if fits else clash(clues), "events": events}


def open_questions(a: dict, pair: tuple[Clue, Clue] | None) -> list[str]:
    ask = []
    if pair:
        ask.append(f"Two memories do not line up yet: “{pair[0].text()}” and “{pair[1].text()}”. Can we go through them slowly together?")
    for missing, q in (("start_year", "Do you remember about which year you started?"), ("start_vs_marriage", "Did you start before or after your marriage? About how many years ago was that?"),
                       ("start_vs_first_child", "Was it before or after your first child was born? How old is that child now?"), ("start_vs_flood", "Was it before or after the 2010 floods?")):
        if a.get(missing) is None:
            ask.append(q)
    if a.get("advance_taken") != "NO" and a.get("advance_at_start") is None:
        ask.append("Do you remember receiving an advance when you started?")
    if a.get("stopped_returned") == "YES":
        ask.append("When you stopped, how long were you away, and why did you go back?")
    if a.get("family_before") == "YES":
        ask.append("Did the person in your family who worked there first take an advance?")
    if a.get("ngo_before") == "YES":
        ask.append("Which organisation did you ask before? May we ask them for their record?")
    return ask


PAPER_SOURCE = {"WAGE_RECORD": SourceType.WAGE_RECORD, "RECEIPT": SourceType.RECEIPT_OCR}


class EmploymentAgent(Agent):
    code, name = "EMPLOYMENT", "Employment History Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case, a = ctx.db, ctx.case, ctx.answers
        today = ctx.at.date()
        first = db.execute(select(DebtTransaction, EvidenceDocument.kind).join(EvidenceDocument, DebtTransaction.evidence_id == EvidenceDocument.id, isouter=True)
                           .where(DebtTransaction.case_id == case.id, DebtTransaction.txn_date.is_not(None), DebtTransaction.kind != TxnKind.STATED_BALANCE, DebtTransaction.review_state != ReviewState.REJECTED)
                           .order_by(DebtTransaction.txn_date).limit(1)).first()
        paper = (first[0].txn_date, PAPER_SOURCE.get(first[1].value if first[1] else "", SourceType.LEDGER_OCR), first[0].review_state in (ReviewState.CONFIRMED, ReviewState.CORRECTED)) if first else None
        built = build_timeline(a, today, first_paper=paper)
        low, high, clues, fits = built["low"], built["high"], built["clues"], built["fits"]

        hist = db.scalar(select(EmploymentHistory).where(EmploymentHistory.case_id == case.id)) or EmploymentHistory(case_id=case.id)
        db.add(hist)
        hist.work_type, (hist.start_earliest, hist.start_latest), hist.start_precision = case.work_type, _years(low, high), built["precision"]
        hist.clues, hist.suggested_questions = [c.as_dict() for c in clues], open_questions(a, built["clash"])
        hist.uncertainty = ("The worker does not remember when they started. That is common and does not weaken the complaint." if not clues
                            else "The remembered clues do not fit together exactly. This is normal when recalling events from years ago. The full span is shown until a person clarifies it." if not fits
                            else f"Estimated from {len(clues)} remembered clue(s): {when(low, high, 'en')}. This is not a confirmed date.")
        db.flush()

        # events a person has reviewed are never replaced
        mine = (EmploymentTimelineEvent.case_id == case.id, EmploymentTimelineEvent.generated_by_agent)
        db.execute(delete(EmploymentTimelineEvent).where(*mine, EmploymentTimelineEvent.reviewer_id.is_(None)))
        reviewed = set(db.scalars(select(EmploymentTimelineEvent.event_type).where(*mine)))
        made = 0

        def add(kind: str, text: str, lo, hi, precision, src, detail, unsure, status) -> None:
            nonlocal made
            if kind not in reviewed:
                made += 1
                db.add(EmploymentTimelineEvent(case_id=case.id, history_id=hist.id, generated_by_agent=True, event_type=kind, description=text, date_earliest=lo, date_latest=hi, date_precision=precision, source_type=src,
                                               source_detail=detail, uncertainty=unsure, verification_status=status))

        for ev in built["events"]:
            v = ev.view("staff")
            detail = "; ".join(c.text() for c in clues) if ev.code == "WORK_STARTED" and clues else ". ".join(x for x in (v["source"], ev.detail) if x)
            sure = hist.uncertainty if ev.code == "WORK_STARTED" else v["sure"] + (" A person has checked the reading." if ev.status == EventVerification.DOCUMENT_SUPPORTED else " A person still needs to check the reading." if ev.code == "FIRST_LEDGER_ENTRY" else "")
            add(ev.code, v["text"], ev.low, ev.high, ev.precision, ev.source, detail, sure, ev.status)
        for n, w in enumerate(db.scalars(select(WitnessStatement).where(WitnessStatement.case_id == case.id, WitnessStatement.value_year.is_not(None)))):
            inside = bool(low and high and low <= w.value_year <= high)
            add(f"WITNESS_START_{n + 1}", f"{w.witness_alias} recalls the work starting in about {w.value_year}", *_years(w.value_year, w.value_year), DatePrecision.YEAR,
                SourceType.FAMILY_STATEMENT if w.relationship_to_worker == "FAMILY" else SourceType.WITNESS_STATEMENT, "Recorded with consent", "Another person's memory, also approximate.",
                EventVerification.CORROBORATED if inside else EventVerification.DISPUTED)
        add("REPORT_SUBMITTED", "Complaint sent to Azad Ledger Agent", case.submitted_at.date(), case.submitted_at.date(), DatePrecision.EXACT_DOCUMENTED, SourceType.NGO_RECORD, "System record", "", EventVerification.HUMAN_CONFIRMED)
        claim = db.scalar(select(Claim).where(Claim.case_id == case.id, Claim.category == ClaimCategory.EMPLOYMENT_START))
        if claim:
            claim.date_earliest, claim.date_latest = hist.start_earliest, hist.start_latest
        return Result({"start_from": low, "start_to": high, "precision": hist.start_precision.value, "clues": [c.text() for c in clues], "clues_fit_together": fits, "events": made, "exact_date_confirmed": False},
                      [("CLAIMS", f"Estimated start range: {low or 'unknown'} to {high or 'unknown'}.")])
