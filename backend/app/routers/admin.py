import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, get_voice_model
from .. import serialize as z
from ..agents.monitoring import scan
from ..clock import now, today
from ..config import get_settings
from ..db import get_db
from ..enums import RoleCode
from ..llm.client import LLMClient
from ..privacy import ALL
from ..models import AgentExecution, AuditLog, Case, DirectoryEntry, LawyerApplication, Notification, Role, SystemSetting, User
from ..ocr import engine, speech
from ..security import current_user, hash_password, require
from ..services import lawyers
from ..services.core import DEFAULT_SETTINGS
from ..services.questions import DISTRICTS

router = APIRouter(prefix="/api", tags=["Administration"])
DB = Depends(get_db)


@router.get("/notifications")
def notifications(db: Session = DB, user: User = Depends(current_user)) -> dict:
    mine = select(Notification).where(Notification.user_id == user.id)
    rows = z.rows(db, mine.order_by(Notification.read_at.is_not(None), Notification.created_at.desc()).limit(50), lambda n: {
        "id": str(n.id), "kind": n.kind, "severity": n.severity.value, "title": n.title, "body": n.body, "case_id": str(n.case_id) if n.case_id else None, "referral_id": str(n.referral_id) if n.referral_id else None,
        "at": z.iso(n.created_at), "read": bool(n.read_at)})
    return {"items": rows, "unread": db.scalar(select(func.count()).select_from(mine.where(Notification.read_at.is_(None)).subquery())) or 0}


@router.post("/notifications/read")
def mark_read(db: Session = DB, user: User = Depends(current_user)) -> dict:
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))):
        n.read_at = now()
    db.commit()
    return {"ok": True}


class Monitor(BaseModel):
    simulate_days_ahead: int = Field(default=0, ge=0, le=60)


@router.post("/monitoring/run")
def run_monitoring(body: Monitor, db: Session = DB, user: User = Depends(require("monitoring.run"))) -> dict:
    if body.simulate_days_ahead and (not get_settings().demo_mode or get_settings().is_production):
        raise HTTPException(403, "The simulated clock works only in demo mode.")
    res = scan(db, now() + timedelta(days=body.simulate_days_ahead))
    audit.record(db, "monitoring.run", user=user, simulated_days=body.simulate_days_ahead, acted=len(res["referrals_with_action"]))
    db.commit()
    return res


@router.get("/admin/agents")
def agent_log(agent: str | None = None, db: Session = DB, user: User = Depends(require("audit.read"))) -> dict:
    stmt = select(AgentExecution)
    if agent:
        stmt = stmt.where(AgentExecution.agent_code == agent)
    refs = {}
    rows = z.rows(db, stmt.order_by(AgentExecution.started_at.desc()).limit(150), z.execution)
    for cid in {r["case_id"] for r in rows if r["case_id"]}:
        refs[cid] = db.get(Case, uuid.UUID(cid)).reference
    summary = [{"agent": a, "name": n, "runs": c, "failed": f, "avg_ms": round(float(ms or 0))} for a, n, c, f, ms in db.execute(
        select(AgentExecution.agent_code, AgentExecution.agent_name, func.count(), func.count().filter(AgentExecution.status == "FAILED"), func.avg(AgentExecution.duration_ms)).group_by(AgentExecution.agent_code, AgentExecution.agent_name).order_by(AgentExecution.agent_code))]
    return {"items": [{**r, "reference": refs.get(r["case_id"])} for r in rows], "summary": summary}


@router.get("/admin/audit")
def audit_log(action: str | None = None, page: int = 1, db: Session = DB, user: User = Depends(require("audit.read"))) -> dict:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    return {"items": z.rows(db, stmt.order_by(AuditLog.id.desc()).offset((max(page, 1) - 1) * 50).limit(50), z.audit_row), "total": total, "chain": audit.verify_chain(db)}


@router.get("/admin/overview")
def admin_overview(db: Session = DB, user: User = Depends(require("admin.users"))) -> dict:
    """What is waiting for the administrator."""
    apps = {k.value: v for k, v in db.execute(select(LawyerApplication.status, func.count()).group_by(LawyerApplication.status))}
    roll, day = lawyers.approved(db), today()
    soon = [{"name": x.full_name, "until": x.licence_valid_until.isoformat()} for x in roll.values() if x.licence_valid_until and x.licence_valid_until <= day + timedelta(days=60)]
    entries = list(db.scalars(select(DirectoryEntry).where(DirectoryEntry.deleted_at.is_(None), DirectoryEntry.is_synthetic.is_(False))).unique())
    orgs = [x for x in entries if x.kind.value in ("NGO", "LEGAL_AID", "SHELTER", "HUMAN_RIGHTS")]
    covered = {x.district for x in orgs if x.district}
    return {"applications_waiting": apps.get("SUBMITTED", 0), "applications": apps, "lawyers": len(roll), "licences_ending": soon, "organisations": len({x.name for x in orgs}), "offices": len(orgs), "never_contacted": sum(x.status.value == "LISTED" for x in entries), "partners": sum(x.status.value == "ACTIVE_PARTNER" for x in entries),
            "services": len(entries) - len(orgs), "districts_without": [d for d in DISTRICTS if d not in covered], "staff": db.scalar(select(func.count()).select_from(User).where(User.is_active, User.deleted_at.is_(None))) or 0, "voice": {**get_voice_model.progress(), **({"ready": True} if get_settings().voice_in_browser else {})}, "reads_papers": engine.available()}


@router.get("/admin/system")
def system(db: Session = DB, user: User = Depends(require("admin.settings"))) -> dict:
    s = get_settings()
    saved = {x.key: x.value for x in db.scalars(select(SystemSetting))}
    return {"settings": [{"key": k, "value": saved.get(k, v), "description": d} for k, (v, d) in DEFAULT_SETTINGS.items()],
            "services": {"language_model": LLMClient().mode, "reading_papers": "On this computer (PaddleOCR, Tesseract and number reader)" if engine.available() else "Off: a person reads every paper", "voice_to_text": "In the visitor's browser (Google Chrome), Urdu and English" if s.voice_in_browser else "On this computer (Whisper Turbo and Omnilingual ASR)" if speech.available() else "Speech model not downloaded: a person writes recordings down", "dashboards": "Open without a password" if s.open_dashboards else "Sign-in needed", "demo_mode": s.demo_mode, "environment": s.app_env}}


class SettingIn(BaseModel):
    value: dict


@router.put("/admin/settings/{key}")
def put_setting(key: str, body: SettingIn, db: Session = DB, user: User = Depends(require("admin.settings"))) -> dict:
    if key not in DEFAULT_SETTINGS:
        raise HTTPException(404, "Unknown setting.")
    default = DEFAULT_SETTINGS[key][0]
    if set(body.value) != set(default):
        raise HTTPException(400, f"Expected exactly these fields: {', '.join(default)}.")
    v = body.value
    if key == "priority_weights":
        if any(isinstance(x, bool) or not isinstance(x, int | float) or x < 0 for x in v.values()) or abs(sum(v.values()) - 100) > 0.001:
            raise HTTPException(400, "The weights must be zero or more and add up to 100.")
        if v["debt"] > 25:
            raise HTTPException(400, "Debt may count for 25 at most, so it can never decide priority on its own.")
    if key == "lawyer_followup" and (any(isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= 60 for x in v.values()) or v["reminder_day"] >= v["sla_days"]):
        raise HTTPException(400, "Use whole days from 1 to 60. The reminder must come before the target day.")
    if key == "retention" and not (isinstance(v["review_after_months"], int) and 1 <= v["review_after_months"] <= 240):
        raise HTTPException(400, "Use 1 to 240 months.")
    row = db.get(SystemSetting, key)
    before = row.value if row else default
    if row:
        row.value, row.updated_by_id = v, user.id
    else:
        db.add(SystemSetting(key=key, value=v, description=DEFAULT_SETTINGS[key][1], updated_by_id=user.id))
    audit.record(db, "settings.changed", user=user, key=key, before=before, after=v)
    db.commit()
    return {"ok": True}


@router.get("/admin/users")
def users(db: Session = DB, user: User = Depends(require("admin.users"))) -> list[dict]:
    return z.rows(db, select(User).where(User.deleted_at.is_(None)).order_by(User.full_name), lambda u: {**z.user(u), "email": u.email, "active": u.is_active, "last_login": z.iso(u.last_login_at), "synthetic": u.is_synthetic})


class UserIn(BaseModel):
    email: str = Field(max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=160)
    role: RoleCode
    password: str = Field(min_length=12, max_length=200)


@router.post("/admin/users")
def create_user(body: UserIn, db: Session = DB, user: User = Depends(require("admin.users"))) -> dict:
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower()), execution_options=ALL):
        raise HTTPException(409, "An account with this email exists.")
    if body.role == RoleCode.LAWYER:
        raise HTTPException(400, "Lawyers join through the lawyer page, so that a person checks the licence first.")
    role = db.scalar(select(Role).where(Role.code == body.role))
    u = User(email=body.email.lower(), full_name=body.full_name, role_id=role.id, password_hash=hash_password(body.password), organisation_id=user.organisation_id)
    db.add(u)
    db.flush()
    audit.record(db, "user.created", user=user, entity=u, role=body.role.value)
    db.commit()
    return {"ok": True, "id": str(u.id)}


class UserPatch(BaseModel):
    active: bool | None = None
    role: RoleCode | None = None


@router.patch("/admin/users/{uid}")
def patch_user(uid: uuid.UUID, body: UserPatch, db: Session = DB, user: User = Depends(require("admin.users"))) -> dict:
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found.")
    if u.id == user.id:
        raise HTTPException(400, "You cannot change your own access.")
    if body.role == RoleCode.LAWYER and u.role.code != RoleCode.LAWYER:
        raise HTTPException(400, "Lawyers join through the lawyer page, so that a person checks the licence first.")
    if body.active is not None:
        u.is_active = body.active
    if body.role:
        u.role_id = db.scalar(select(Role.id).where(Role.code == body.role))
    u.token_version += 1
    audit.record(db, "user.changed", user=user, entity=u, active=u.is_active, role=body.role.value if body.role else None)
    db.commit()
    return {"ok": True}
