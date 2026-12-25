"""Lawyers whose licence a person has checked, and which of them fit a case."""
import json
import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..directory_data import PLACES
from ..enums import ApplicationStatus
from ..models import Case, LawyerApplication, LegalReferral, User
from .directory import km

COURTS = {"LOWER": "Subordinate (lower) courts", "HIGH": "High Court", "SUPREME": "Supreme Court"}
AREAS = {"BONDED_LABOUR": "Bonded labour", "LABOUR": "Labour and wages", "HUMAN_RIGHTS": "Human rights", "CRIMINAL": "Criminal", "CHILDREN": "Child protection", "FAMILY": "Family", "LAND": "Land and tenancy", "CIVIL": "Civil", "IDENTITY": "Identity papers"}
COUNCILS = ["Sindh Bar Council", "Punjab Bar Council", "Khyber Pakhtunkhwa Bar Council", "Balochistan Bar Council", "Islamabad Bar Council", "Pakistan Bar Council"]
CHECKS = {"LICENCE": "I looked at the licence. The name and number match the form.", "COUNCIL": "I asked the bar council, or checked its roll, and the licence is valid.", "IDENTITY": "The name and CNIC number match.", "REFERENCE": "I spoke to at least one of the referees.",
          "CONFLICT": "I read the answers on complaints and conflicts of interest."}


def approved(db: Session) -> dict[uuid.UUID, LawyerApplication]:
    return {x.user_id: x for x in db.scalars(select(LawyerApplication).where(LawyerApplication.status == ApplicationStatus.APPROVED, LawyerApplication.user_id.is_not(None))).unique()}


def open_cases(db: Session) -> dict[uuid.UUID, int]:
    return dict(db.execute(select(LegalReferral.current_lawyer_id, func.count()).where(LegalReferral.closed_at.is_(None), LegalReferral.current_lawyer_id.is_not(None)).group_by(LegalReferral.current_lawyer_id)).all())


def problem_with(app: LawyerApplication | None, today: date) -> str | None:
    if app is None:
        return "The licence of this lawyer has not been checked. Ask them to apply on the lawyer page."
    if app.licence_valid_until and app.licence_valid_until < today:
        return f"The licence ended on {app.licence_valid_until:%d %b %Y}. Ask for the new one first."
    return None


def card(u: User, app: LawyerApplication | None, load: int, today: date) -> dict:
    d = json.loads(app.details) if app else {}
    return {"id": str(u.id), "name": u.full_name, "role": u.role.code.value, "role_name": u.role.name, "organisation": u.organisation.name if u.organisation else None, "open_cases": load, "active": u.is_active, "synthetic": u.is_synthetic,
            "application_id": str(app.id) if app else None, "district": app.district if app else None, "districts": app.districts_served if app else [], "areas": [AREAS.get(x, x) for x in app.practice_areas] if app else [], "languages": app.languages if app else [],
            "years": app.years_in_practice if app else None, "capacity": app.capacity if app else None, "licence_no": d.get("licence_no"), "bar_council": d.get("bar_council"), "licence_valid_until": app.licence_valid_until.isoformat() if app and app.licence_valid_until else None,
            "checked_by": app.decided_by.full_name if app and app.decided_by else None, "checked_at": app.decided_at.isoformat() if app and app.decided_at else None, "problem": problem_with(app, today)}


def matches(db: Session, case: Case, lawyers: list[User], today: date) -> list[dict]:
    """In order of fit, each with its reasons. A person chooses."""
    apps, load, a = approved(db), open_cases(db), dict(case.complaint.structured) if case.complaint else {}
    out = []
    for u in lawyers:
        app = apps.get(u.id)
        c = card(u, app, load.get(u.id, 0), today)
        pts, why, warn = 0, [], []
        if app:
            if case.district and app.district == case.district:
                pts, why = pts + 30, [*why, f"Office in {case.district}"]
            elif case.district and ("ALL" in app.districts_served or case.district in app.districts_served):
                pts, why = pts + 20, [*why, f"Works in {case.district}"]
            elif case.district in PLACES and app.district in PLACES:
                d = km(PLACES[case.district], PLACES[app.district])
                pts += max(0, 15 - d // 20)
                warn.append(f"Office about {d} km away")
            if "BONDED_LABOUR" in app.practice_areas:
                pts, why = pts + 30, [*why, "Knows bonded labour cases"]
            elif {"LABOUR", "HUMAN_RIGHTS"} & set(app.practice_areas):
                pts, why = pts + 15, [*why, "Knows labour or human rights cases"]
            if a.get("children_work") == "YES" and "CHILDREN" in app.practice_areas:
                pts, why = pts + 8, [*why, "Knows child protection"]
            if case.worker.preferred_language.value in app.languages:
                pts, why = pts + 15, [*why, "Speaks the worker's language"]
            else:
                warn.append("Needs an interpreter")
            free = app.capacity - c["open_cases"]
            pts += 10 * max(-1, min(free, 2))
            (why if free > 0 else warn).append(f"{c['open_cases']} open case(s), can take {app.capacity}")
        if c["problem"]:
            warn.insert(0, c["problem"])
        out.append({**c, "points": pts, "why": why, "take_care": warn, "can_choose": c["problem"] is None})
    return sorted(out, key=lambda x: (not x["can_choose"], -x["points"], x["name"]))
