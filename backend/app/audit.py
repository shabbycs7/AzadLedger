"""Hash-chained audit log. Never put worker names, phone numbers or statements into details."""
import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .clock import now
from .enums import ActorKind
from .models import AuditLog, User
from .privacy import ALL, NOBODY

GENESIS = "0" * 64


def _digest(prev: str, at: str, actor: str, action: str, entity: str, details: dict) -> str:
    payload = json.dumps([prev, at, actor, action, entity, details], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def record(db: Session, action: str, *, user: User | None = None, kind: ActorKind | None = None, label: str | None = None,
           entity: Any = None, case_id: uuid.UUID | None = None, **details: Any) -> AuditLog:
    kind = kind or (ActorKind.STAFF if user else ActorKind.SYSTEM)
    label = label or (f"{user.full_name} ({user.role.name})" if user else kind.value.title())
    if owner := db.info.get("owner"):  # the owner works through one of the staff views: the history says so
        label = f"{label}, for the owner {owner}"[:160]
    details = json.loads(json.dumps(details, default=str))
    db.execute(text("SELECT pg_advisory_xact_lock(727001)"))  # one writer at a time keeps the chain linear
    prev = db.scalar(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1), execution_options=ALL) or GENESIS
    at = now()
    e_type = type(entity).__name__ if entity is not None else None
    e_id = str(entity.id) if entity is not None else None
    row = AuditLog(at=at, actor_kind=kind, actor_id=user.id if user else None, actor_label=label, action=action,
                   entity_type=e_type, entity_id=e_id, case_id=case_id, visitor_key=db.info.get("visitor") if db.info.get("visitor") != NOBODY else None, details=details, prev_hash=prev,
                   entry_hash=_digest(prev, at.isoformat(), label, action, f"{e_type}:{e_id}", details))
    db.add(row)
    db.flush()
    return row


def verify_chain(db: Session) -> dict:
    prev, count = GENESIS, 0
    for r in db.scalars(select(AuditLog).order_by(AuditLog.id), execution_options=ALL).yield_per(500):
        from datetime import timezone

        at = r.at.astimezone(timezone.utc).isoformat()
        good = _digest(prev, at, r.actor_label, r.action, f"{r.entity_type}:{r.entity_id}", r.details)
        if r.prev_hash != prev or r.entry_hash != good:
            return {"intact": False, "checked": count, "first_problem_id": r.id}
        prev, count = r.entry_hash, count + 1
    return {"intact": True, "checked": count}
