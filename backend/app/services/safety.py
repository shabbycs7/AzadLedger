"""Families who are being threatened. The software never calls anybody and never writes to the other side: it makes sure that people see the alert and act."""
import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..agents.priority import raise_urgent_review
from ..clock import now
from ..db import SessionLocal
from ..enums import ActorKind, CaseStatus, Language, PriorityLevel, Severity
from ..models import Case, CaseStatusHistory, SafetyAlert, SafetyCheckIn, SafetyStep
from .core import notify, users_in_role, users_with

log = logging.getLogger("azad_ledger.safety")
THREATS = {"VIOLENCE": "Someone threatens to hurt them", "LOCKED_IN": "They are locked in or guarded", "TAKEN": "Someone was taken away or is missing", "FOUND_OUT": "The owner knows about the complaint", "WITHDRAW": "They are told to take the complaint back",
           "FOLLOWED": "They are being followed or watched", "EVICTION": "They are being thrown out of their home", "OTHER": "Something else"}
STEPS = {"SEEN": "Took responsibility for this alert", "SPOKE": "Spoke to the family in the safe way", "POLICE": "The police were called on 15", "SHELTER": "Asked a shelter for a place", "MOVED": "The family reached a safe place", "LAWYER": "Told the lawyer", "NOTE": "Note"}
ENDINGS = {"FAMILY_SAFE": "The family itself said it is safe", "MOVED": "The family is in a safe place", "WITH_POLICE": "The police are dealing with it", "MISTAKE": "Sent by mistake or as a test"}
ANSWER_MINUTES = {True: 30, False: 240}  # our own targets, not a promise to the family
GRACE = timedelta(hours=1)
CHECK_EVERY = (6, 12, 24, 72)
_last = 0.0


def reference() -> str:
    from ..security import random_code

    return f"S{now().year % 100}-{random_code(6)}"


def protect(db: Session, case: Case, why: str) -> None:
    """The case goes to the top, and from now on names and places open only for the people who act on it."""
    case.immediate_danger, case.priority_level = True, PriorityLevel.CRITICAL
    case.protected_at = case.protected_at or now()
    raise_urgent_review(db, case, "Family safety")
    db.add(CaseStatusHistory(case_id=case.id, from_status=case.status.value, to_status=case.status.value, actor_label="Family safety", note=why))


def tell(db: Session, a: SafetyAlert, *, late: bool = False) -> None:
    people = {u.id: u for u in [*users_with(db, "review.decide"), *(users_in_role(db, "ADMIN") if late or a.danger_now else []), *([a.case.assigned_to] if a.case and a.case.assigned_to else [])]}
    title = f"Nobody has answered a safety alert: {a.reference}" if late else f"A family is being threatened: {a.reference}" if a.origin != "MISSED_CHECK_IN" else f"A family did not check in: {a.reference}"
    notify(db, list(people.values()), kind="SAFETY", severity=Severity.URGENT, title=title, body="Open Family safety and take responsibility. Follow the safe contact instructions. Never contact the employer.", dedupe=f"safety:{a.id}:{'late' if late else 'new'}", case_id=a.case_id)


def raise_alert(db: Session, a: SafetyAlert) -> SafetyAlert:
    a.reference = reference()
    a.respond_by = now() + timedelta(minutes=ANSWER_MINUTES[bool(a.danger_now)])
    db.add(a)
    db.flush()
    if a.case:
        protect(db, a.case, "The family pressed the safety button" if a.origin == "BUTTON" else "The family did not press “I am safe” in time")
    tell(db, a)
    audit.record(db, "safety.alert", kind=ActorKind.WORKER if a.origin == "BUTTON" else ActorKind.SYSTEM, label="Worker" if a.origin == "BUTTON" else "Safety timer", entity=a, case_id=a.case_id, danger_now=a.danger_now)
    return a


def sweep(*, force: bool = False) -> dict:
    """Looks for families who did not check in and for alerts that nobody has answered. Runs with every use of the app, at most once a minute."""
    global _last
    if not force and time.monotonic() - _last < 60:
        return {"missed": 0, "late": 0}
    _last = time.monotonic()
    out = {"missed": 0, "late": 0}
    try:
        with SessionLocal() as db:
            for c in db.scalars(select(SafetyCheckIn).where(SafetyCheckIn.is_active, SafetyCheckIn.next_due < now() - GRACE).with_for_update(skip_locked=True, of=SafetyCheckIn)).unique():
                case = c.case
                c.next_due = now() + timedelta(hours=c.every_hours)
                if case.deleted_at or case.status == CaseStatus.CLOSED:
                    c.is_active = False
                    continue
                if db.scalar(select(SafetyAlert.id).where(SafetyAlert.case_id == case.id, SafetyAlert.status != "CLOSED", SafetyAlert.origin == "MISSED_CHECK_IN").limit(1)):
                    continue
                raise_alert(db, SafetyAlert(case_id=case.id, case=case, origin="MISSED_CHECK_IN", language=case.worker.preferred_language, district=case.district, threats=[], phone=case.worker.phone, safe_contact=case.worker.safe_contact,
                                            danger_now=False, is_synthetic=case.is_synthetic, visitor_key=case.visitor_key))
                out["missed"] += 1
            for a in db.scalars(select(SafetyAlert).where(SafetyAlert.status == "NEW", SafetyAlert.respond_by < now(), SafetyAlert.overdue_told.is_(False))).unique():
                a.overdue_told = True
                tell(db, a, late=True)
                out["late"] += 1
            db.commit()
    except Exception:
        log.exception("the safety check failed; it runs again soon")
    return out


def example(db: Session) -> None:
    """One sample alert, already being answered, so that the page can be understood before a real one arrives."""
    if db.scalar(select(SafetyAlert.id).where(SafetyAlert.is_synthetic, SafetyAlert.visitor_key.is_(None)).limit(1)):
        return
    case = db.scalars(select(Case).where(Case.is_synthetic, Case.deleted_at.is_(None), Case.immediate_danger, Case.status != CaseStatus.CLOSED).order_by(Case.reference).limit(1)).first()
    if not case:
        return
    worker = next((u for u in users_in_role(db, "CASEWORKER") if u.is_synthetic and not u.visitor_key), None)
    a = SafetyAlert(reference="S26-KTM4WQ", case_id=case.id, origin="BUTTON", language=Language("en"), district=case.district, danger_now=False, threats=["FOUND_OUT", "WITHDRAW"], phone="0300-0000000", safe_contact="MESSAGE_ONLY", safe_time="After 9 at night",
                    words="The owner heard that we complained. His man said we must take it back by Friday.", who="The owner's man", place="Third row of houses near the kiln", respond_by=now() + timedelta(days=3650), is_synthetic=True, status="ACTING", seen_at=now(), seen_by_id=worker.id if worker else None)
    db.add(a)
    db.flush()
    case.protected_at = case.protected_at or now()
    db.add(SafetyStep(alert_id=a.id, code="NOTE", note="Message sent after 9. The mother will answer tomorrow."))
    db.flush()
