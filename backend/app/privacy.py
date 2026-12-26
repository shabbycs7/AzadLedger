"""Who may see what. One lock for every page: it sits under all database reads, so no page can forget to check.

On the public link the dashboards open without a password for the demonstration. Such a visitor gets a small world of their own:
the invented examples, plus what their own browser entered. Real entries by other people do not exist for them, not even as a number.
Only somebody who signed in with a real account sees those. Background work (the agents) is not limited."""
import hashlib
import hmac
import secrets
import uuid

from fastapi import HTTPException, Request, Response
from sqlalchemy import String, and_, cast, event, false, literal, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

from . import models as m
from .config import get_settings
from .db import Base

COOKIE = "al_visitor"
HOURS = 3  # after this a browser no longer shows what was entered in it; "Leave quickly" ends it at once
NOBODY = "-"
ALL = {"see_everything": True}  # execution option for the few reads that must not be limited (audit chain, unique emails)
SHARED = "This part is the same for everyone who uses the link, so only a signed-in owner can change it."


def fingerprint(value: str) -> str:
    """One-way, and useless without the secret key, which is not in the database."""
    return hmac.new(get_settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def visitor_of(request: Request) -> str:
    raw = request.cookies.get(COOKIE)
    return fingerprint(raw) if raw and 20 <= len(raw) <= 100 else NOBODY


def remember(request: Request, response: Response) -> str:
    """Called when a visitor enters something, so that this browser, and no other, can find it in the dashboards."""
    raw = request.cookies.get(COOKIE)
    if not raw or not 20 <= len(raw) <= 100:
        raw = secrets.token_urlsafe(32)
    response.set_cookie(COOKIE, raw, max_age=HOURS * 3600, httponly=True, samesite="strict", secure=get_settings().cookie_secure, path="/api")
    return fingerprint(raw)


def forget(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api")


# ------------------------------------------------------------------ the rules

T = {k: v.__table__ for k, v in {"case": m.Case, "ref": m.LegalReferral, "app": m.LawyerApplication, "entry": m.DirectoryEntry}.items()}
PARENTS = {"evidence_id": m.EvidenceDocument, "plan_id": m.RehabilitationPlan, "claim_id": m.Claim, "draft_id": m.LegalDraft, "execution_id": m.AgentExecution}


def _own(table, v: str):
    return or_(table.c.is_synthetic, table.c.visitor_key == v)


def _rules(v: str) -> list:
    if v == NOBODY:  # a browser that entered nothing: it must not match what another such browser left behind
        v = "nothing-was-entered"
    cases = select(T["case"].c.id).where(_own(T["case"], v))
    out = []

    def rule(cls, condition) -> None:
        out.append(with_loader_criteria(cls, condition, include_aliases=True))

    for mapper in Base.registry.mappers:
        cls = mapper.class_
        cols = cls.__table__.c
        if cls in (m.Case, m.LawyerApplication, m.SafetyAlert):
            rule(cls, or_(cls.is_synthetic, cls.visitor_key == v))
        elif cls is m.User:
            rule(cls, and_(cls.is_synthetic, or_(cls.visitor_key.is_(None), cls.visitor_key == v)))
        elif cls is m.Worker:
            rule(cls, or_(cls.is_synthetic, cls.id.in_(select(T["case"].c.worker_id).where(_own(T["case"], v)))))
        elif cls is m.Notification:
            mine = select(literal(1)).where(_own(T["app"], v), cls.dedupe_key.like("lawyer:" + cast(T["app"].c.id, String) + ":%")).exists()
            alerts = m.SafetyAlert.__table__
            called = select(literal(1)).where(_own(alerts, v), cls.dedupe_key.like("safety:" + cast(alerts.c.id, String) + ":%")).exists()
            rule(cls, or_(cls.case_id.in_(cases), and_(cls.case_id.is_(None), or_(and_(cls.kind == "LAWYER_APPLIED", mine), and_(cls.kind == "SAFETY", called)))))
        elif cls is m.AuditLog:
            rule(cls, or_(cls.case_id.in_(cases), cls.visitor_key == v))
        elif cls is m.DirectoryContact:
            rule(cls, or_(cls.visitor_key == v, cls.entry_id.in_(select(T["entry"].c.id).where(T["entry"].c.is_synthetic, T["entry"].c.visitor_key.is_(None)))))
        elif cls is m.DirectoryEntry:
            rule(cls, or_(cls.visitor_key.is_(None), cls.visitor_key == v))
        elif cls is m.VigilanceCommittee:
            rule(cls, cls.visitor_key == v)
        elif cls is m.SafetyStep:
            alerts = m.SafetyAlert.__table__
            rule(cls, cls.alert_id.in_(select(alerts.c.id).where(_own(alerts, v))))
        elif cls is m.LawyerApplicationFile:
            rule(cls, cls.application_id.in_(select(T["app"].c.id).where(_own(T["app"], v))))
        elif cls in (m.IntakeSession, m.IntakeAnswer, m.Translation, m.SecurityEvent, m.BlockedSource, m.RateHit):
            rule(cls, false())
        elif "case_id" in cols:
            rule(cls, cls.case_id.in_(cases))
        elif "referral_id" in cols:
            rule(cls, cls.referral_id.in_(select(T["ref"].c.id).where(T["ref"].c.case_id.in_(cases))))
        elif key := next((k for k in PARENTS if k in cols), None):
            parent = PARENTS[key].__table__
            rule(cls, getattr(cls, key).in_(select(parent.c.id).where(parent.c.case_id.in_(cases))))
    return out


FREE = {"Organisation", "Permission", "Role", "LegalReference", "SystemSetting"}  # public law, public roles, our own settings: nothing a person entered


@event.listens_for(Session, "do_orm_execute")
def _only_what_is_allowed(state) -> None:
    if not state.is_select or state.is_column_load or state.execution_options.get("see_everything"):
        return
    v = state.session.info.get("visitor")
    if v is None:  # signed in with a real account, or the program itself: everything except visitors' own copies of the directory
        state.statement = state.statement.options(with_loader_criteria(m.DirectoryEntry, m.DirectoryEntry.visitor_key.is_(None), include_aliases=True), with_loader_criteria(m.VigilanceCommittee, m.VigilanceCommittee.visitor_key.is_(None), include_aliases=True))
    else:
        state.statement = state.statement.options(*_rules(v))


# ------------------------------------------------------------------ writing

COUNTERS = {"failed_logins", "locked_until", "last_login_at", "token_version", "updated_at"}


@event.listens_for(Session, "before_flush")
def _only_own_changes(session: Session, *_) -> None:
    """A visitor may work on the examples and on their own entries. Staff accounts, settings, the law library and the directory of real places are protected."""
    v = session.info.get("visitor")
    if v is None:
        return
    for x in session.new:
        if isinstance(x, m.SystemSetting | m.LegalReference | m.Organisation | m.Role | m.Permission):
            raise HTTPException(403, SHARED)
        if isinstance(x, m.Case | m.LawyerApplication | m.User | m.DirectoryEntry | m.DirectoryContact | m.SafetyAlert | m.VigilanceCommittee) and not x.visitor_key and not (isinstance(x, m.SafetyAlert) and x.is_synthetic):
            x.visitor_key = v
        if isinstance(x, m.User):
            x.is_synthetic = True  # an account made without a password can never open real entries
    for x in session.dirty:
        if not session.is_modified(x):
            continue
        shared = isinstance(x, m.SystemSetting | m.LegalReference | m.Organisation | m.Role | m.Permission)
        shared |= isinstance(x, m.DirectoryEntry) and x.visitor_key != v
        if isinstance(x, m.User) and x.visitor_key != v:
            shared |= any(a.history.has_changes() for a in session_state(x) if a.key not in COUNTERS)
        if shared:
            raise HTTPException(403, SHARED)


def session_state(x):
    from sqlalchemy import inspect

    return inspect(x).attrs


# ------------------------------------------------------------------ the directory: a visitor's change makes a private copy


def entry_to_change(db: Session, e: m.DirectoryEntry) -> m.DirectoryEntry:
    v = db.info.get("visitor")
    if v is None or e.visitor_key == v:
        return e
    values = {c.key: getattr(e, c.key) for c in m.DirectoryEntry.__table__.c if c.key not in ("id", "seed_key", "visitor_key", "copy_of", "created_at", "updated_at")}
    twin = m.DirectoryEntry(id=uuid.uuid4(), **values, visitor_key=v, copy_of=e.id)
    db.add(twin)
    db.flush()
    return twin


def current_entry(db: Session, entry_id: uuid.UUID) -> m.DirectoryEntry | None:
    if db.info.get("visitor") and (twin := db.scalar(select(m.DirectoryEntry).where(m.DirectoryEntry.copy_of == entry_id))):
        return twin
    return db.get(m.DirectoryEntry, entry_id)


def without_originals(db: Session, rows: list[m.DirectoryEntry]) -> list[m.DirectoryEntry]:
    if not db.info.get("visitor"):
        return rows
    replaced = set(db.scalars(select(m.DirectoryEntry.copy_of).where(m.DirectoryEntry.copy_of.is_not(None))))
    return [e for e in rows if e.id not in replaced]
