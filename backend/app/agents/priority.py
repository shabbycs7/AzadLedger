"""Agent 8: Case Prioritisation. Explainable points; immediate danger always goes straight to a person, whatever the score."""
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import PriorityLevel, ReviewType, Severity
from ..models import Case, EmploymentHistory, HumanReview, PriorityAssessment
from ..services.core import get_setting, notify, users_with
from .base import Agent, Ctx, Result

L = PriorityLevel


def level_for(score: float) -> PriorityLevel:
    return L.CRITICAL if score >= 70 else L.HIGH if score >= 50 else L.MEDIUM if score >= 30 else L.ROUTINE


ORDER = [L.ROUTINE, L.MEDIUM, L.HIGH, L.CRITICAL]


def assess(a: dict[str, Any], *, danger: bool, years: float | None, weights: dict[str, float]) -> dict:
    """Pure scoring function. Each factor is 0 to 1 with reasons a person can read."""
    f: dict[str, tuple[float, list[str]]] = {}

    def put(key: str, parts: list[tuple[bool, float, str]], unknown: tuple[float, str] | None = None, use_max: bool = False) -> None:
        hit = [(v, t) for cond, v, t in parts if cond]
        if not hit:
            f[key] = (unknown[0], [unknown[1]]) if unknown else (0.0, ["Nothing reported."])
        else:
            f[key] = (max(v for v, _ in hit) if use_max else min(1.0, sum(v for v, _ in hit)), [t for _, t in hit])

    needs = a.get("needs") or []
    put("safety", [(danger, 1.0, "Says they are in danger now."), (a.get("threats") == "YES", 0.7, "Reports being hurt or threatened."), (a.get("can_leave") == "NO", 0.5, "Says they cannot leave.")], use_max=True)
    if years is None:
        f["duration"] = (0.5, ["Length of time is not known, so a middle value is used. Not knowing does not lower priority."])
    else:
        f["duration"] = (1.0 if years >= 10 else 0.8 if years >= 5 else 0.6 if years >= 2 else 0.4, [f"About {years:.0f} year(s)."])
    age = a.get("current_age")
    put("vulnerability", [(a.get("children_work") == "YES", 0.5, "Children under 14 are reported to be working."), ((a.get("family_size") or 0) >= 5, 0.2, "Five or more family members affected."),
                          (age is not None and (age < 18 or age >= 60), 0.3, "Worker is under 18 or over 60."), (a.get("has_cnic") == "NO", 0.2, "Has no CNIC, so services are harder to reach."),
                          ("HEALTHCARE" in needs, 0.2, "Asked for medical help.")])
    put("severity", [(a.get("can_leave") == "NO", 0.35, "Movement is restricted."), (a.get("threats") == "YES", 0.35, "Violence or threats."), (a.get("documents_held") == "YES", 0.2, "Papers are being kept."),
                     (a.get("wages_withheld") == "YES", 0.2, "Pay is cut or held back.")])
    bal = Decimal(a["balance_claimed"]) if a.get("balance_claimed") else Decimal(a["advance_amount"]) if a.get("advance_amount") else None
    f["debt"] = (0.3, ["Amount not known."]) if bal is None else (1.0 if bal >= 200_000 else 0.7 if bal >= 100_000 else 0.5 if bal >= 50_000 else 0.3, [f"Reported debt of about Rs. {bal:,.0f}. Counts for little on purpose."])
    put("intervention", [(danger, 0.5, "Needs a quick safety response."), ("SHELTER" in needs, 0.5, "Asked for a safe place to stay."), ("HEALTHCARE" in needs, 0.3, "Asked for a doctor."),
                         (a.get("safe_contact") == "DO_NOT_CONTACT", 0.2, "Cannot be contacted safely.")])
    names = {"safety": "Immediate safety risk", "duration": "How long it has gone on", "vulnerability": "Vulnerability", "severity": "Severity of exploitation", "debt": "Reported debt", "intervention": "Need for quick action"}
    factors = [{"key": k, "name": names[k], "weight": weights[k], "value": round(v, 2), "points": round(v * weights[k], 1), "reasons": why} for k, (v, why) in f.items()]
    score = round(sum(x["points"] for x in factors), 1)
    level = level_for(score)
    notes = []
    no_debt_max = 100 - weights["debt"]
    without = level_for((score - next(x["points"] for x in factors if x["key"] == "debt")) / no_debt_max * 100 if no_debt_max else 0)
    if ORDER.index(level) > ORDER.index(without):
        level = without
        notes.append("Lowered one step because only the debt amount had raised it.")
    if a.get("children_work") == "YES" and ORDER.index(level) < ORDER.index(L.HIGH):
        level = L.HIGH
        notes.append("Raised to high because children are reported to be working.")
    if danger:
        level = L.CRITICAL
        notes.append("Set to critical because the worker says they are in danger now. This does not depend on the score.")
    return {"score": score, "level": level, "urgent": danger, "factors": factors, "notes": notes}


def raise_urgent_review(db: Session, case: Case, requested_by: str) -> HumanReview | None:
    """Runs the moment a complaint arrives, before any other agent."""
    if db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.URGENT_SAFETY)):
        return None
    contact = {"PHONE_CALL": "The worker says a phone call is safe.", "MESSAGE_ONLY": "The worker says messages only, no calls."}.get(case.worker.safe_contact, "The worker asked not to be contacted. Plan another safe route.")
    row = HumanReview(case_id=case.id, review_type=ReviewType.URGENT_SAFETY, title="Possible immediate danger: act now", requested_by=requested_by,
                      reason=f"The worker reports danger right now. {contact} Never contact the employer.", context={"safe_contact": case.worker.safe_contact})
    db.add(row)
    db.flush()
    notify(db, users_with(db, "review.decide"), kind="URGENT_SAFETY", severity=Severity.URGENT, title=f"Urgent: possible danger in case {case.reference}",
           body="A worker reports danger right now. Open the case and follow the safe contact instructions.", dedupe=f"urgent:{case.id}", case_id=case.id)
    return row


class PriorityAgent(Agent):
    code, name = "PRIORITY", "Case Prioritisation Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case = ctx.db, ctx.case
        hist = db.scalar(select(EmploymentHistory).where(EmploymentHistory.case_id == case.id))
        years = None
        if hist and hist.start_earliest and hist.start_latest:
            mid = hist.start_earliest + (hist.start_latest - hist.start_earliest) / 2
            years = max(0.0, (ctx.at.date() - mid).days / 365.25)
        weights = get_setting(db, "priority_weights")
        r = assess(ctx.answers, danger=case.immediate_danger, years=years, weights=weights)
        case.priority_score, case.priority_level = Decimal(str(r["score"])), r["level"]
        text = " ".join(r["notes"]) or "Level follows the total score."
        db.add(PriorityAssessment(case_id=case.id, score=Decimal(str(r["score"])), level=r["level"], urgent_human_review=r["urgent"], factors=r["factors"], weights=weights, explanation=text))
        if r["urgent"]:
            raise_urgent_review(db, case, self.name)
        return Result({"score": r["score"], "level": r["level"].value, "urgent_human_review": r["urgent"], "explanation": text, "weights_are_provisional": True},
                      [("DOCUMENTS", f"Priority is {r['level'].value.lower()}.")])
