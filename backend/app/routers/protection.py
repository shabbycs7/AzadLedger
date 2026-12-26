"""The protection page: what the system noticed, the emergency lock and the locked backup."""
from collections import Counter
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, backup, guard, privacy
from .. import serialize as z
from ..clock import now
from ..config import get_settings
from ..db import engine, get_db
from ..models import BlockedSource, SecurityEvent, User
from ..security import limiter, require, verify_password
from ..upgrade import locked_columns

router = APIRouter(prefix="/api/admin/protection", tags=["Protection"])
DB = Depends(get_db)
ADMIN = Depends(require("admin.settings"))


def owner_only(db: Session, user: User) -> None:
    if db.info.get("visitor") is not None and not db.info.get("owner") and user.is_synthetic:
        raise HTTPException(403, "Only the signed-in owner can do this. Sign in with the lock button at the top.")


def check_password(request: Request, db: Session, user: User, password: str | None) -> None:
    """Asked again for the strongest actions, so that an open laptop or a stolen ticket is not enough."""
    me = db.get(User, db.info["owner_id"], execution_options=privacy.ALL) if db.info.get("owner") else user
    if me.is_synthetic:
        return  # on the owner's own computer, without accounts
    limiter.check(f"step-up:{me.id}", 8, 900)
    if not verify_password(password or "", me.password_hash):
        guard.note(request, "BAD_PASSWORD")
        raise HTTPException(400, "The password is not correct.")


@router.get("")
def status(db: Session = DB, user: User = ADMIN) -> dict:
    day = now() - timedelta(days=1)
    events = list(db.scalars(select(SecurityEvent).where(SecurityEvent.at > day).order_by(SecurityEvent.id.desc()).limit(2000), execution_options=privacy.ALL))
    can = db.info.get("visitor") is None or bool(db.info.get("owner")) or not user.is_synthetic
    return {"lock": guard.lock_state(db), "can_control": can, "password_needed": bool(db.info.get("owner")) or not user.is_synthetic, "blocked_now": db.scalar(select(func.count()).select_from(BlockedSource).where(BlockedSource.until > now()), execution_options=privacy.ALL) or 0,
            "stopped_today": len(events), "kinds": [{"label": guard.NAMES.get(k, k), "count": n} for k, n in Counter(e.kind for e in events).most_common()],
            "recent": [{"at": z.iso(e.at), "label": guard.NAMES.get(e.kind, e.kind), "source": e.source[:6]} for e in events[:15]] if can else [],
            "facts": {"encrypted_fields": len(locked_columns()), "history_intact": audit.verify_chain(db)["intact"], "private_link": bool(get_settings().share_host)}}


class LockIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/lock")
def lock(body: LockIn, db: Session = DB, user: User = ADMIN) -> dict:
    owner_only(db, user)
    guard.set_lock(db, True, db.info.get("owner") or user.full_name, body.reason.strip())
    audit.record(db, "protection.locked", user=user)
    db.commit()
    return guard.lock_state(db)


class PasswordIn(BaseModel):
    password: str | None = Field(default=None, max_length=200)


@router.post("/unlock")
def unlock(body: PasswordIn, request: Request, db: Session = DB, user: User = ADMIN) -> dict:
    owner_only(db, user)
    check_password(request, db, user, body.password)
    db.info["visitor"] = None
    guard.set_lock(db, False, db.info.get("owner") or user.full_name, "Opened again")
    audit.record(db, "protection.unlocked", user=user)
    db.commit()
    return guard.lock_state(db)


class BackupIn(PasswordIn):
    part: int = Field(default=0, ge=0)


@router.post("/backup")
def locked_backup(body: BackupIn, request: Request, db: Session = DB, user: User = ADMIN) -> Response:
    owner_only(db, user)
    if body.part == 0:
        check_password(request, db, user, body.password)
        audit.record(db, "protection.backup", user=user)
        db.commit()
    with engine.connect() as c:
        parts = backup.plan(c)
        if body.part >= len(parts):
            raise HTTPException(404, "There is no such part.")
        return Response(backup.part(c, *parts[body.part]) + "\n", media_type="text/plain", headers={"X-Parts": str(len(parts))})
