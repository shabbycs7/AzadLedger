"""Seven sources side by side. Shows where they differ. It never says who is right.

Worker statement, employer records, family statements, witness accounts, earlier interviews, papers read by OCR, and calculated figures.
"""
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import ClaimCategory, RecordKind, ReviewState, TxnKind
from ..models import Case, CaseRecord, DebtTransaction, EmploymentHistory, FinancialAnalysis, WitnessStatement
from ..services.core import rs

SOURCES = [("WORKER", "Worker"), ("EMPLOYER", "Employer's records"), ("FAMILY", "Family"), ("WITNESS", "Witnesses"), ("EARLIER", "Earlier interviews"), ("PAPERS", "Papers read (OCR)"), ("CALCULATED", "Calculated")]
# topic -> (label, kind, what to ask when the accounts differ)
TOPICS: dict[str, tuple[str, str, str]] = {
    "start_year": ("Work began", "year", "Ask what else happened that year: a birth, a wedding, a flood. Did they stop and come back?"),
    "advance": ("First advance", "money", "Ask if the money came once or in parts, and who received it."),
    "balance": ("Debt claimed now", "money", "Ask when they last heard this figure and who said it."),
    "wage": ("Rate of pay", "money", "Ask what the rate is for: a day, a week, or 1,000 bricks."),
    "repaid": ("Paid back or cut from pay", "money", "Ask what was cut from pay, how often, and whether anyone paid cash."),
    "wages_held": ("Pay held back", "money", "Ask for which weeks or months pay is missing."),
    "family_working": ("People of the family who work", "number", "Ask who works, and from what age."),
    "may_leave": ("Free to leave", "yesno", "Ask what happens when someone tries to leave."),
}
TOPIC_OF = {ClaimCategory.ADVANCE_AMOUNT: "advance", ClaimCategory.DEBT_BALANCE: "balance", ClaimCategory.EMPLOYMENT_START: "start_year", ClaimCategory.WAGE_RATE: "wage", ClaimCategory.WAGES_WITHHELD: "wages_held", ClaimCategory.MOVEMENT_RESTRICTION: "may_leave"}
CATEGORY_OF = {v: k for k, v in TOPIC_OF.items()}
CHECKED = (ReviewState.CONFIRMED, ReviewState.CORRECTED)


def _show(kind: str, v: Any) -> str:
    return rs(v) if kind == "money" else {"YES": "Yes", "NO": "No", "SOMETIMES": "Sometimes"}.get(str(v), str(v)) if kind == "yesno" else str(v)


def _number(v: Any) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def differ(kind: str, cells: list[dict]) -> bool:
    """Years may be one apart (memory), money must match to the rupee, a span of years counts as agreeing with any year inside it."""
    if kind == "yesno":
        return len({c["raw"] for c in cells}) > 1
    lo = [_number(c.get("low", c["raw"])) for c in cells]
    hi = [_number(c.get("high", c["raw"])) for c in cells]
    if None in lo or None in hi:
        return False
    slack = Decimal(1 if kind == "year" else 0)
    return max(lo) - min(hi) > slack  # type: ignore[type-var]


def seven_sources(db: Session, case: Case) -> dict:
    a = dict(case.complaint.structured) if case.complaint else {}
    cells: dict[str, dict[str, list[dict]]] = {t: {s: [] for s, _ in SOURCES} for t in TOPICS}

    def put(topic: str, source: str, raw: Any, note: str, *, checked: bool = False, evidence_id=None, or_earlier: bool = False, **span: int) -> None:
        if raw in (None, "", []):
            return
        kind = TOPICS[topic][1]
        raw = f"{n.normalize():f}" if kind in ("money", "number", "year") and (n := _number(raw)) is not None else str(raw)
        text = f"{span['low']} to {span['high']}" if span and span["low"] != span["high"] else _show(kind, raw)
        if or_earlier:  # the first date on a paper only shows that work had begun by then
            text, span = f"{raw} or earlier", {"low": 0, "high": int(raw)}
        cells[topic][source].append({"value": text, "raw": raw, "note": note, "checked": checked, "evidence_id": str(evidence_id) if evidence_id else None, **span})

    # 1. the worker
    hist = db.scalar(select(EmploymentHistory).where(EmploymentHistory.case_id == case.id))
    if hist and hist.start_earliest and hist.start_latest:
        put("start_year", "WORKER", hist.start_earliest.year, "From everything the worker remembers", low=hist.start_earliest.year, high=hist.start_latest.year)
    elif a.get("start_year"):
        put("start_year", "WORKER", a["start_year"], "What the worker said")
    for t, k in (("advance", "advance_amount"), ("balance", "balance_claimed"), ("wage", "wage_amount"), ("wages_held", "withheld_amount"), ("may_leave", "can_leave")):
        put(t, "WORKER", a.get(k), "What the worker said" + (f", per {str(a['wage_unit']).replace('_', ' ').lower()}" if t == "wage" and a.get("wage_unit") else ""))

    # 2 to 4. people who gave a statement
    for w in db.scalars(select(WitnessStatement).where(WitnessStatement.case_id == case.id).order_by(WitnessStatement.created_at)):
        topic = TOPIC_OF.get(w.topic) if w.topic else None
        src = {"FAMILY": "FAMILY", "EMPLOYER_SIDE": "EMPLOYER"}.get(w.relationship_to_worker, "WITNESS")
        if topic == "may_leave":
            told = {"SUPPORTS": a.get("can_leave"), "CONTRADICTS": "YES" if a.get("can_leave") in ("NO", "SOMETIMES") else "NO"}.get(w.relation.value if w.relation else "")
            put(topic, src, told, w.witness_alias, checked=True)
        elif topic:
            put(topic, src, w.value_year if TOPICS[topic][1] == "year" else w.value_amount, w.witness_alias, checked=True)

    # 2 and 5. employer records and earlier interviews typed in by staff
    for r in db.scalars(select(CaseRecord).where(CaseRecord.case_id == case.id).order_by(CaseRecord.recorded_on.nulls_last(), CaseRecord.created_at)):
        src = "EMPLOYER" if r.kind == RecordKind.EMPLOYER_RECORD else "EARLIER"
        for topic, v in r.figures.items():
            if topic in TOPICS:
                put(topic, src, v, r.title + (f", {r.recorded_on:%d %b %Y}" if r.recorded_on else ""), checked=True, evidence_id=r.evidence_id)

    # 6. papers
    rows = list(db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id, DebtTransaction.review_state != ReviewState.REJECTED, DebtTransaction.evidence_id.is_not(None))
                           .order_by(DebtTransaction.txn_date.nulls_last(), DebtTransaction.line_no)))
    dated = [x for x in rows if x.txn_date]
    if dated:
        put("start_year", "PAPERS", dated[0].txn_date.year, "First date on the papers", or_earlier=True, checked=dated[0].review_state in CHECKED, evidence_id=dated[0].evidence_id)
    adv = [x for x in rows if x.kind == TxnKind.ADVANCE]
    bal = [x for x in rows if x.kind == TxnKind.STATED_BALANCE]
    if adv:
        put("advance", "PAPERS", adv[0].amount, f"First advance on the paper{f', {adv[0].txn_date:%d %b %Y}' if adv[0].txn_date else ''}", checked=adv[0].review_state in CHECKED, evidence_id=adv[0].evidence_id)
    if bal:
        put("balance", "PAPERS", bal[-1].amount, f"Last balance written{f', {bal[-1].txn_date:%d %b %Y}' if bal[-1].txn_date else ''}", checked=bal[-1].review_state in CHECKED, evidence_id=bal[-1].evidence_id)

    # 7. arithmetic
    fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
    if fin and fin.results["from_documents"]["rows"]:
        t = fin.results["from_documents"]["totals"]
        put("balance", "CALCULATED", fin.results["calculated"]["balance_all_rows"], "Entries added up: advances and charges, less repayments and cuts", checked=not fin.results["provisional"])
        back = Decimal(t["REPAYMENT"]) + Decimal(t["DEDUCTION"])
        if back:
            put("repaid", "CALCULATED", back, "Repayments and cuts on the papers, added up", checked=not fin.results["provisional"])
    if fin:
        due = [w for w in fin.results["wages"] if w.get("shortfall")]
        if due:
            put("wages_held", "CALCULATED", sum((Decimal(w["shortfall"]) for w in due), Decimal(0)), "Time worked at the stated rate, less what was paid")

    out = []
    for topic, (label, kind, ask) in TOPICS.items():
        said = [(s, c) for s, _ in SOURCES for c in cells[topic][s]]
        with_value = [c for _, c in said]
        sources = {s for s, _ in said}
        state = "NOTHING" if not said else "ONE_SOURCE" if len(said) == 1 else "DIFFERENT" if differ(kind, with_value) else "SAME"
        gap = None
        if state == "DIFFERENT" and kind == "money":
            nums = [n for c in with_value if (n := _number(c["raw"])) is not None]
            gap = f"The figures run from {rs(min(nums))} to {rs(max(nums))}: {rs(max(nums) - min(nums))} apart."
        elif state == "DIFFERENT" and kind == "year":
            years = [c.get("low") or int(c["raw"]) for c in with_value]
            gap = f"The years run from {min(years)} to {max(years)}."
        elif state == "DIFFERENT":
            gap = "The accounts do not match."
        out.append({"topic": topic, "label": label, "state": state, "gap": gap, "ask": ask if state in ("DIFFERENT", "ONE_SOURCE") else None, "cells": cells[topic], "sources": len(sources)})
    missing = [name for s, name in SOURCES if not any(cells[t][s] for t in TOPICS)]
    return {"sources": [{"code": s, "name": n} for s, n in SOURCES], "rows": out, "different": sum(1 for r in out if r["state"] == "DIFFERENT"), "same": sum(1 for r in out if r["state"] == "SAME"), "missing_sources": missing,
            "topics": [{"code": t, "label": v[0], "kind": v[1]} for t, v in TOPICS.items()],
            "note": "A difference is a question to ask. It does not show that anyone is dishonest, and no figure has been chosen as the right one."}

