"""Agent 6: Debt Reconstruction. Exact decimal arithmetic only; no AI model touches the numbers.

It never calls a debt fraudulent, false or legally invalid. It shows figures side by side and where they differ.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from ..enums import DataSource, ReviewState, TxnKind
from ..models import DebtRecord, DebtTransaction, FinancialAnalysis, WageRecord
from ..services.core import rs
from .base import Agent, Ctx, Result

VERSION = "1.0"
ADDS = {TxnKind.ADVANCE, TxnKind.INTEREST_OR_CHARGE}
REDUCES = {TxnKind.REPAYMENT, TxnKind.DEDUCTION}
CHECKED = {ReviewState.CONFIRMED, ReviewState.CORRECTED}


@dataclass
class Row:
    kind: TxnKind
    amount: Decimal
    when: date | None
    label: str
    checked: bool
    source: str
    order: int = 0
    id: str | None = None


def totals(rows: list[Row]) -> dict[str, Decimal]:
    out = {k.value: Decimal(0) for k in TxnKind if k not in (TxnKind.STATED_BALANCE, TxnKind.UNKNOWN)}
    for r in rows:
        if r.kind.value in out:
            out[r.kind.value] += r.amount
    return out


def closing(rows: list[Row]) -> Decimal:
    return sum((r.amount if r.kind in ADDS else -r.amount if r.kind in REDUCES else Decimal(0) for r in rows), Decimal(0))


def analyse(rows: list[Row], reported_advance: Decimal | None, reported_balance: Decimal | None, wages: list[dict]) -> tuple[dict, list[dict]]:
    """Pure function: same input, same answer. Covered by unit tests."""
    rows = sorted(rows, key=lambda r: (r.when is None, r.when or date.max, r.order))
    moves = [r for r in rows if r.kind != TxnKind.STATED_BALANCE]
    disc: list[dict] = []
    running, timeline, start_stated = Decimal(0), [], None
    for r in rows:
        if r.kind == TxnKind.STATED_BALANCE:
            gap = r.amount - running
            timeline.append(dict(date=r.when, label=r.label, kind=r.kind.value, amount=r.amount, calculated=running, stated=r.amount, gap=gap, checked=r.checked, id=r.id))
            if gap != start_stated and gap != 0:
                disc.append(dict(type="BALANCE_DOES_NOT_ADD_UP", where=r.when.isoformat() if r.when else "undated line", figure_a=r.amount, figure_b=running, difference=gap,
                                 text=f"The record says {rs(r.amount)} is owed" + (f" on {r.when:%d %b %Y}" if r.when else " (undated)") + f". The entries before it add up to {rs(running)}. "
                                      f"Difference: {rs(abs(gap))}."))
            start_stated = gap
        else:
            running += r.amount if r.kind in ADDS else -r.amount if r.kind in REDUCES else 0
            timeline.append(dict(date=r.when, label=r.label, kind=r.kind.value, amount=r.amount, calculated=running, stated=None, gap=None, checked=r.checked, id=r.id))
    stated = [r for r in rows if r.kind == TxnKind.STATED_BALANCE]
    last_stated = stated[-1].amount if stated else None
    advances = [r for r in moves if r.kind == TxnKind.ADVANCE]
    first_advance = advances[0].amount if advances else None
    if reported_advance is not None and first_advance is not None and reported_advance != first_advance:
        disc.append(dict(type="FIRST_ADVANCE_DIFFERS", figure_a=reported_advance, figure_b=first_advance, difference=first_advance - reported_advance,
                         text=f"The worker reports a first advance of {rs(reported_advance)}. The earliest advance in the record is {rs(first_advance)}."))
    if reported_balance is not None and moves and reported_balance != closing(moves):
        disc.append(dict(type="CLAIMED_DEBT_DIFFERS", figure_a=reported_balance, figure_b=closing(moves), difference=reported_balance - closing(moves),
                         text=f"The debt the worker says is claimed now is {rs(reported_balance)}. The recorded entries add up to {rs(closing(moves))}."))
    t = totals(moves)
    if t["INTEREST_OR_CHARGE"] > 0:
        disc.append(dict(type="CHARGES_RECORDED", figure_a=t["INTEREST_OR_CHARGE"], figure_b=None, difference=None,
                         text=f"The record includes {rs(t['INTEREST_OR_CHARGE'])} described as interest or charges. Ask what was agreed and ask a lawyer about its legal effect."))
    missing = []
    if not rows:
        missing.append("No ledger, receipt or wage record has been provided. That is common and does not weaken the complaint.")
    if any(r.when is None for r in rows):
        missing.append("Some entries have no readable date.")
    if any(r.kind == TxnKind.UNKNOWN for r in moves):
        missing.append("Some entries do not say what they were for. They are left out of the calculation.")
    if moves and t["REPAYMENT"] == 0 and t["DEDUCTION"] == 0:
        missing.append("The record shows no repayments or deductions. Ask the worker what was cut from pay.")
    if not wages or not any(w["units"] for w in wages):
        missing.append("How many days, weeks or months were worked is not recorded, so unpaid wages cannot be calculated yet.")
    wage_out = []
    for w in wages:
        due = w["rate"] * w["units"] if w["units"] else None
        wage_out.append(dict(rate=w["rate"], unit=w["unit"], units=w["units"], due=due, paid=w["paid"], shortfall=(due - w["paid"]) if due is not None and w["paid"] is not None else None, source=w["source"]))
        if wage_out[-1]["shortfall"]:
            disc.append(dict(type="WAGES_DUE_VS_PAID", figure_a=due, figure_b=w["paid"], difference=wage_out[-1]["shortfall"],
                             text=f"At the reported rate, {rs(due)} would be due and {rs(w['paid'])} was paid. Difference: {rs(wage_out[-1]['shortfall'])}."))
    checked = [r for r in moves if r.checked]
    return dict(worker_reported=dict(first_advance=reported_advance, claimed_debt=reported_balance), from_documents=dict(totals=t, first_advance=first_advance, last_written_balance=last_stated,
                rows=len(rows), rows_checked=sum(r.checked for r in rows)),
                calculated=dict(balance_all_rows=closing(moves) if moves else None, balance_checked_rows=closing(checked) if checked else None),
                disputed=dict(written_minus_calculated=(last_stated - closing(moves)) if last_stated is not None and moves else None,
                              claimed_minus_calculated=(reported_balance - closing(moves)) if reported_balance is not None and moves else None),
                wages=wage_out, timeline=timeline, missing=missing, provisional=not rows or any(not r.checked for r in rows),
                method="advances + interest or charges - repayments - wage deductions. Wages earned are shown but not subtracted.",
                notice="This is arithmetic on the entries available. It does not decide whether any debt is valid."), disc


def _json(x):
    if isinstance(x, Decimal):
        return str(x.quantize(Decimal(1)) if x == x.to_integral() else x)
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: _json(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_json(v) for v in x]
    return x


class DebtAgent(Agent):
    code, name = "DEBT", "Debt Reconstruction Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case = ctx.db, ctx.case
        debt = db.scalar(select(DebtRecord).where(DebtRecord.case_id == case.id))
        txns = list(db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id, DebtTransaction.review_state != ReviewState.REJECTED)
                               .order_by(DebtTransaction.created_at, DebtTransaction.line_no)))
        rows = [Row(x.kind, x.amount, x.txn_date, x.description, x.review_state in CHECKED or x.source == DataSource.STAFF_ENTERED, x.source.value,
                    (x.line_no or 0) * 2 + (x.kind == TxnKind.STATED_BALANCE), str(x.id)) for x in txns]
        wages = [dict(rate=w.rate_amount, unit=w.rate_unit, units=w.units_worked, paid=w.amount_paid, source=w.source.value)
                 for w in db.scalars(select(WageRecord).where(WageRecord.case_id == case.id).order_by(WageRecord.created_at))]
        results, disc = analyse(rows, debt.worker_reported_advance if debt else None, debt.worker_reported_balance if debt else None, wages)
        results, disc = _json(results), _json(disc)
        db.add(FinancialAnalysis(case_id=case.id, method_version=VERSION, inputs={"rows": len(rows), "wage_records": len(wages)}, results=results, discrepancies=disc, has_discrepancy=bool(disc)))
        return Result({"rows_used": len(rows), "calculated_balance": results["calculated"]["balance_all_rows"], "discrepancies": [d["text"] for d in disc], "missing": results["missing"],
                       "legal_conclusion": None}, [("CLAIMS", f"{len(disc)} figure difference(s) found."), ("CONFLICTS", "Calculated figures are ready to compare.")])
