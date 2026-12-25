"""Small helpers shared by agents and API routes."""
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..enums import CaseStatus, ConsentScope, Severity
from ..models import Case, CaseStatusHistory, ConsentRecord, Notification, Permission, Role, SystemSetting, User, role_permissions

DEFAULT_SETTINGS: dict[str, tuple[dict[str, Any], str]] = {
    "priority_weights": ({"safety": 25, "duration": 20, "vulnerability": 20, "severity": 15, "debt": 10, "intervention": 10},
                         "Provisional demonstration weights, not validated measures. They must add up to 100."),
    "lawyer_followup": ({"sla_days": 7, "reminder_day": 4, "second_level_days": 3},
                        "Internal service targets for lawyer follow-up. These are not legal deadlines."),
    "retention": ({"review_after_months": 24}, "Closed cases are flagged for a deletion review after this many months."),
}


def get_setting(db: Session, key: str) -> dict[str, Any]:
    row = db.get(SystemSetting, key)
    return row.value if row else DEFAULT_SETTINGS[key][0]


def users_with(db: Session, permission: str) -> list[User]:
    return list(db.scalars(
        select(User).join(Role, User.role_id == Role.id).join(role_permissions, role_permissions.c.role_id == Role.id)
        .join(Permission, Permission.id == role_permissions.c.permission_id)
        .where(Permission.code == permission, User.is_active, User.deleted_at.is_(None))).unique())


def users_in_role(db: Session, role: str) -> list[User]:
    return list(db.scalars(select(User).join(Role, User.role_id == Role.id)
                           .where(Role.code == role, User.is_active, User.deleted_at.is_(None))).unique())


def notify(db: Session, users: list[User] | User, *, kind: str, title: str, body: str, dedupe: str,
           severity: Severity = Severity.INFO, case_id: uuid.UUID | None = None, referral_id: uuid.UUID | None = None) -> int:
    """In-app notification. Text must never contain a worker's name, phone or location."""
    sent = 0
    for u in {x.id: x for x in (users if isinstance(users, list) else [users])}.values():
        res = db.execute(insert(Notification).values(
            id=uuid.uuid4(), user_id=u.id, case_id=case_id, referral_id=referral_id, kind=kind, severity=severity.value, title=title,
            body=body, dedupe_key=dedupe).on_conflict_do_nothing(index_elements=["user_id", "dedupe_key"]).returning(Notification.id))
        sent += 1 if res.first() else 0
    return sent


def set_status(db: Session, case: Case, status: CaseStatus, actor: str, note: str | None = None) -> None:
    if case.status != status:
        db.add(CaseStatusHistory(case_id=case.id, from_status=case.status.value if case.status else None, to_status=status.value,
                                 actor_label=actor, note=note))
        case.status = status


def consent(db: Session, case_id: uuid.UUID, scope: ConsentScope) -> ConsentRecord | None:
    """The latest decision for this scope, only if it is a live 'yes'."""
    row = db.scalar(select(ConsentRecord).where(ConsentRecord.case_id == case_id, ConsentRecord.scope == scope)
                    .order_by(ConsentRecord.recorded_at.desc()).limit(1))
    return row if row and row.granted and not row.withdrawn_at else None


def rs(value: Decimal | int | str | None) -> str:
    if value is None:
        return "not known"
    v = Decimal(str(value))
    return f"Rs. {v:,.0f}" if v == v.to_integral() else f"Rs. {v:,.2f}"
