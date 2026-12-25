"""Follow-ups: one list of everything somebody promised to do, so that no family is forgotten."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import CaseStatus, FollowUpKind, FollowUpStatus, ReferralStatus, TaskStatus
from ..models import Case, CaseFollowUp, DirectoryContact, DirectoryEntry, LegalFollowup, LegalReferral, RehabilitationPlan, RehabilitationTask

K, ST = FollowUpKind, FollowUpStatus
OUTSIDE = {ReferralStatus.COURT_PROCEEDINGS, ReferralStatus.SUBMITTED_TO_COMPETENT_AUTHORITY, ReferralStatus.RESOLVED, ReferralStatus.CLOSED}
SAFE = {"DO_NOT_CONTACT": "Do not call or write. Speak only when the worker comes to you.", "MESSAGE_ONLY": "Send a message only, with nothing about the case in it. Do not call.", "PHONE_CALL": "A phone call is safe. Check who is listening before you say why you call."}

# What the software plans by itself. A person can move or cancel any of it.
PLANS: dict[str, list[tuple[str, FollowUpKind, str, int]]] = {
    "VERIFIED": [("checkin-1", K.WORKER_CHECK_IN, "Tell the worker the case was checked, and ask if they are safe", 3), ("checkin-2", K.WORKER_CHECK_IN, "Ask the worker what has changed", 14), ("checkin-3", K.WORKER_CHECK_IN, "One month: how is the family now?", 30)],
    "WITH_LAWYER": [("lawyer-1", K.LAWYER, "Has the lawyer read the case and spoken to the caseworker?", 3)],
    "FILED": [("office-1", K.LAWYER, "Ask the office for a written reply", 14)],
}


def plan(db: Session, case: Case, event: str, start: date) -> int:
    have = set(db.scalars(select(CaseFollowUp.auto_key).where(CaseFollowUp.case_id == case.id, CaseFollowUp.auto_key.is_not(None))))
    n = 0
    for key, kind, title, days in PLANS[event]:
        if key not in have:
            db.add(CaseFollowUp(case_id=case.id, kind=kind, title=title, due_on=start + timedelta(days=days), assigned_to_id=case.assigned_to_id, auto_key=key))
            n += 1
    db.flush()
    return n


def when(due: date, today: date) -> str:
    return "LATE" if due < today else "TODAY" if due == today else "WEEK" if due <= today + timedelta(days=7) else "LATER"


def own(f: CaseFollowUp, today: date, *, with_case: bool = True) -> dict:
    out = {"id": str(f.id), "from": "CASE", "kind": f.kind.value, "title": f.title, "due_on": f.due_on.isoformat(), "when": when(f.due_on, today) if f.status == ST.OPEN else "DONE", "status": f.status.value, "case_id": str(f.case_id),
           "assigned_to": f.assigned_to.full_name if f.assigned_to else None, "assigned_to_id": str(f.assigned_to_id) if f.assigned_to_id else None, "outcome": f.outcome, "done_at": f.done_at.isoformat() if f.done_at else None, "done_by": f.done_by.full_name if f.done_by else None, "planned_by_software": f.created_by_id is None,
           "organisation": {"id": str(f.entry.id), "name": f.entry.name, "phones": f.entry.phones} if f.entry else None}
    if with_case:
        out |= {"reference": f.case.reference, "danger": f.case.immediate_danger, "how": SAFE.get(f.case.worker.safe_contact) if f.kind == K.WORKER_CHECK_IN else None}
    return out


def everything(db: Session, today: date) -> list[dict]:
    """Case follow-ups, lawyer dates, the lawyer's 7-day target, support tasks and organisations to call back, in one list by date."""
    out = [own(f, today) for f in db.scalars(select(CaseFollowUp).join(Case, Case.id == CaseFollowUp.case_id).where(CaseFollowUp.status == ST.OPEN, Case.deleted_at.is_(None), Case.status != CaseStatus.CLOSED)).unique()]
    for f, r in db.execute(select(LegalFollowup, LegalReferral).join(LegalReferral, LegalReferral.id == LegalFollowup.referral_id).where(LegalFollowup.completed_at.is_(None), LegalReferral.closed_at.is_(None))).unique():
        out.append({"id": str(f.id), "from": "LEGAL_DATE", "kind": "LAWYER", "title": f.purpose, "due_on": f.due_on.isoformat(), "when": when(f.due_on, today), "status": "OPEN", "case_id": str(r.case_id), "referral_id": str(r.id), "reference": r.case.reference, "danger": r.case.immediate_danger,
                    "assigned_to": r.current_lawyer.full_name if r.current_lawyer else None, "how": None, "organisation": None, "outcome": None})
    for r in db.scalars(select(LegalReferral).where(LegalReferral.closed_at.is_(None), LegalReferral.status.not_in(OUTSIDE), LegalReferral.due_at.is_not(None))).unique():
        due = r.due_at.date()
        out.append({"id": str(r.id), "from": "LAWYER_TARGET", "kind": "LAWYER", "title": "Lawyer must act on the case" if r.current_lawyer else "Choose a lawyer for this case", "due_on": due.isoformat(), "when": when(due, today), "status": "OPEN", "case_id": str(r.case_id), "referral_id": str(r.id),
                    "reference": r.case.reference, "danger": r.case.immediate_danger, "assigned_to": r.current_lawyer.full_name if r.current_lawyer else None, "how": f"Our own target of {r.sla_days} days. Not a legal deadline.", "organisation": None, "outcome": None})
    tasks = db.execute(select(RehabilitationTask, Case).join(RehabilitationPlan, RehabilitationPlan.id == RehabilitationTask.plan_id).join(Case, Case.id == RehabilitationPlan.case_id).where(
        Case.deleted_at.is_(None), Case.status.in_([CaseStatus.IN_REHABILITATION, CaseStatus.APPROVED_FOR_LEGAL_REFERRAL, CaseStatus.REFERRED_TO_LEGAL]), RehabilitationTask.status.not_in([TaskStatus.DONE, TaskStatus.NOT_POSSIBLE]), RehabilitationTask.due_on.is_not(None))).unique()
    for t, c in tasks:
        out.append({"id": str(t.id), "from": "SUPPORT_TASK", "kind": "SUPPORT", "title": t.title, "due_on": t.due_on.isoformat(), "when": when(t.due_on, today), "status": "OPEN", "case_id": str(c.id), "reference": c.reference, "danger": c.immediate_danger,
                    "assigned_to": t.assigned_to.full_name if t.assigned_to else None, "how": None, "organisation": {"id": str(t.entry.id), "name": t.entry.name, "phones": t.entry.phones} if t.entry else None, "outcome": None})
    latest: dict = {}
    for c in db.scalars(select(DirectoryContact).join(DirectoryEntry).where(DirectoryEntry.deleted_at.is_(None)).order_by(DirectoryContact.at.desc())).unique():
        latest.setdefault(c.entry_id, c)
    for c in latest.values():
        if c.next_on:
            out.append({"id": str(c.id), "from": "ORGANISATION", "kind": "ORGANISATION", "title": f"Call back: {c.entry.name}", "due_on": c.next_on.isoformat(), "when": when(c.next_on, today), "status": "OPEN", "case_id": None, "reference": None, "danger": False, "assigned_to": c.by.full_name, "how": c.outcome[:160],
                        "organisation": {"id": str(c.entry_id), "name": c.entry.name, "phones": c.entry.phones}, "outcome": None})
    return sorted(out, key=lambda x: (x["due_on"], not x["danger"], x["title"]))


