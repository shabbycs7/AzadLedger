"""Agent 5: Evidence Conflict Detection. Lists differing accounts side by side. It never picks a winner."""
from sqlalchemy import select

from ..enums import ClaimCategory, ConflictStatus, SourceRelation, SourceType
from ..models import Claim, EvidenceConflict
from ..services.core import rs
from .base import Agent, Ctx, Result

WHO = {SourceType.WORKER_INTERVIEW: "Worker", SourceType.FAMILY_STATEMENT: "Family member", SourceType.WITNESS_STATEMENT: "Witness", SourceType.EMPLOYER_RECORD: "Employer side",
       SourceType.LEDGER_OCR: "Uploaded record", SourceType.RECEIPT_OCR: "Receipt", SourceType.DATED_DOCUMENT: "Dated document", SourceType.CALCULATION: "Calculation",
       SourceType.PREVIOUS_CASE: "Earlier case file", SourceType.NGO_RECORD: "NGO record", SourceType.WAGE_RECORD: "Wage record", SourceType.HISTORICAL_EVENT: "Known event"}
TITLES = {ClaimCategory.ADVANCE_AMOUNT: "First advance: different amounts", ClaimCategory.DEBT_BALANCE: "Debt claimed now: different figures", ClaimCategory.EMPLOYMENT_START: "Start of work: different dates",
          ClaimCategory.WAGE_RATE: "Rate of pay: different figures"}
EXPLAIN = {
    ClaimCategory.ADVANCE_AMOUNT: ["Later advances may have been added to the first one in the record.", "People may be remembering different payments.", "Something may have been deducted before the money was handed over.",
                                   "The record may have been misread by OCR or written later."],
    ClaimCategory.DEBT_BALANCE: ["Interest or charges may have been added.", "Some repayments may not have been written down.", "Pages may be missing.", "The worker may have been told a rounded figure."],
    ClaimCategory.EMPLOYMENT_START: ["Dates remembered from years ago are often off by a year or two.", "The worker may have stopped and returned.", "Family members may have started before the worker."],
}
ASK = {
    ClaimCategory.ADVANCE_AMOUNT: ["Was the advance given once or several times?", "Who received the money, and who was there?", "Was anything taken off before you got it?", "What was it used for? That can help recall the amount."],
    ClaimCategory.DEBT_BALANCE: ["When did they last tell you the amount, and how did they explain it?", "What was cut from your pay, and how often?", "Did you or anyone else pay back cash?"],
    ClaimCategory.EMPLOYMENT_START: ["Which was closer to that time: your marriage, a birth or a flood?", "Did you leave and come back at any time?"],
}
SAFE = ["Speak to each person separately and in private.", "Do not tell one person what another said.", "Do not contact the employer or show them the figures.",
        "Check the original page before relying on an OCR reading."]


class ConflictAgent(Agent):
    code, name = "CONFLICTS", "Evidence Conflict Detection Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case = ctx.db, ctx.case
        existing = {x.topic: x for x in db.scalars(select(EvidenceConflict).where(EvidenceConflict.case_id == case.id))}
        found = []
        for c in db.scalars(select(Claim).where(Claim.case_id == case.id).order_by(Claim.created_at)):
            against = [s for s in c.sources if s.relation == SourceRelation.CONTRADICTS]
            if not against:
                continue
            accounts = []
            for s in c.sources:
                if s.relation in (SourceRelation.ORIGIN, SourceRelation.SUPPORTS, SourceRelation.CONTRADICTS):
                    value = rs(s.value_amount) if s.value_amount is not None else s.value_text
                    if value is None and s.relation == SourceRelation.ORIGIN and c.date_earliest and c.date_latest:
                        value = f"{c.date_earliest.year} to {c.date_latest.year}"
                    accounts.append({"who": WHO.get(s.source_type, s.source_type.value), "value": value or s.description, "detail": s.description, "checked_by_person": s.human_confirmed,
                                     "evidence_id": str(s.evidence_id) if s.evidence_id else None})
            amounts = [s.value_amount for s in c.sources if s.value_amount is not None and s.relation != SourceRelation.CONTEXT]
            spread = f" The figures range from {rs(min(amounts))} to {rs(max(amounts))}." if len(set(amounts)) > 1 else ""
            data = dict(title=TITLES.get(c.category, f"{c.category.value.replace('_', ' ').capitalize()}: different accounts"), accounts=accounts,
                        summary=f"{len(accounts)} accounts do not agree.{spread} None has been chosen as correct.",
                        possible_explanations=EXPLAIN.get(c.category, ["People may be describing different times or events.", "Words may have been translated or understood differently."]),
                        questions=ASK.get(c.category, ["Can you tell me more about when and how this happened?"]), safe_steps=SAFE)
            row = existing.get(c.category)
            if row is None:
                row = EvidenceConflict(case_id=case.id, topic=c.category, **data)
                db.add(row)
            elif row.accounts != accounts:
                for k, v in data.items():
                    setattr(row, k, v)
                if row.status == ConflictStatus.CLARIFIED:
                    row.status = ConflictStatus.OPEN
                    row.resolution_note = f"{row.resolution_note or ''}\n[Reopened: new information was added.]".strip()
            found.append({"title": data["title"], "accounts": [{"who": x["who"], "value": x["value"]} for x in accounts], "chosen_value": None})
        return Result({"conflicts": found, "action": "clarification and human review" if found else "none needed"}, [("QUALITY", f"{len(found)} open question(s) must appear in any brief.")])
