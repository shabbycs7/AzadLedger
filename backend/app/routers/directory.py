"""Organisations, shelters, jobs and services by place; recommendations for a case; follow-ups."""
import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..clock import now, today
from ..db import get_db
from ..enums import ConsentScope, ContactChannel, DirectoryKind, DirectoryStatus, FollowUpKind, FollowUpStatus, RehabCategory
from ..models import CaseFollowUp, DirectoryContact, DirectoryEntry, RehabilitationPlan, RehabilitationTask, User
from ..privacy import current_entry, entry_to_change
from ..security import rate_limit, require
from ..services import directory as d
from ..services import followups as fu
from ..services.questions import DISTRICTS
from .cases import get_case
from .worker import record_consent

router = APIRouter(prefix="/api", tags=["Organisations and follow-ups"])
DB = Depends(get_db)
SEE, MANAGE, CONTACT, WRITE = Depends(require("directory.read")), Depends(require("directory.manage")), Depends(require("directory.contact")), Depends(require("rehab.write"))
ST = DirectoryStatus


@router.get("/public/help", dependencies=[Depends(rate_limit("help", 240, 3600))])
def public_help(district: str | None = None, need: str | None = None, db: Session = DB) -> dict:
    """For workers, without any sign-in: real public contact details only, never the invented examples."""
    rows = d.find(db, district=district if district in DISTRICTS else None, need=need, public=True)
    return {"districts": DISTRICTS, "items": [d.view(e, district) for e in rows]}


@router.get("/directory")
def directory(district: str | None = None, kind: str | None = None, need: str | None = None, q: str | None = None, db: Session = DB, user: User = SEE) -> dict:
    kinds = set(kind.split(",")) if kind else None
    rows = d.find(db, district=district or None, kinds=kinds, need=need or None, q=q or None)
    everything = d.find(db, kinds=kinds)
    return {"items": [d.view(e, district, staff=True) for e in rows], "districts": DISTRICTS, "kinds": d.KIND_NAME, "needs": d.TITLES,
            "counts": {"organisations": len({e.name for e in everything if not e.is_synthetic}), "offices": sum(not e.is_synthetic for e in everything), "spoken_to": sum(e.status != ST.LISTED and not e.is_synthetic for e in everything), "partners": sum(e.status == ST.ACTIVE_PARTNER and not e.is_synthetic for e in everything),
                       "by_district": {x: sum(e.district == x and not e.is_synthetic for e in everything) for x in DISTRICTS}}}


class EntryIn(BaseModel):
    kind: DirectoryKind
    name: str = Field(min_length=3, max_length=200)
    office: str | None = Field(default=None, max_length=160)
    district: str | None = Field(default=None, max_length=80)
    taluka: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=20, le=40)
    longitude: float | None = Field(default=None, ge=60, le=80)
    districts_served: list[str] = Field(default_factory=list, max_length=30)
    needs: list[str] = Field(default_factory=list, max_length=10)
    about: str = Field(default="", max_length=2000)
    who_for: str | None = Field(default=None, max_length=300)
    conditions: str | None = Field(default=None, max_length=1000)
    phones: list[str] = Field(default_factory=list, max_length=6)
    email: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=300)
    hours: str | None = Field(default=None, max_length=160)
    pay: str | None = Field(default=None, max_length=120)
    last_day: date | None = None
    skills: list[str] = Field(default_factory=list, max_length=8)
    source_name: str = Field(min_length=3, max_length=200)  # who said this, or which page it is from
    source_url: str | None = Field(default=None, max_length=400)
    caution: str | None = Field(default=None, max_length=500)
    is_public: bool = True
    no_advance: bool = False  # for a job: a person confirmed that no advance is given and no papers are kept


def clean(body: EntryIn) -> dict:
    v = body.model_dump()
    pay, last, skills, ok = v.pop("pay"), v.pop("last_day"), v.pop("skills"), v.pop("no_advance")
    if body.district and body.district not in DISTRICTS:
        raise HTTPException(400, "Choose a district from the list.")
    if bad := [x for x in body.districts_served if x != "ALL" and x not in DISTRICTS]:
        raise HTTPException(400, f"Unknown district: {', '.join(bad)}.")
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(400, "Give both map numbers, or none.")
    for k in ("website", "source_url"):
        if v[k] and not v[k].lower().startswith(("http://", "https://")):
            v[k] = "https://" + v[k]
    if not (body.phones or body.email or body.website or body.address):
        raise HTTPException(400, "Give at least one way to reach them: phone, email, website or address.")
    if body.kind == DirectoryKind.JOB:
        if not ok:
            raise HTTPException(400, "A job can be listed only after you have confirmed that it has no advance and that nobody keeps the worker's papers.")
        v["needs"] = list({*v["needs"], "EMPLOYMENT"})
    v["details"] = {k: x for k, x in {"pay": pay, "last_day": last.isoformat() if last else None, "skills": skills, "no_advance": ok or None}.items() if x}
    v["districts_served"] = v["districts_served"] or ([body.district] if body.district else ["ALL"])
    v["phones"] = [p.strip() for p in v["phones"] if p.strip()]
    return v


def get_entry(db: Session, entry_id: uuid.UUID, *, change: bool = False) -> DirectoryEntry:
    e = current_entry(db, entry_id)
    if not e or e.deleted_at:
        raise HTTPException(404, "This entry was not found.")
    return entry_to_change(db, e) if change else e


@router.post("/directory")
def add_entry(body: EntryIn, db: Session = DB, user: User = MANAGE) -> dict:
    e = DirectoryEntry(**clean(body), checked_on=today(), added_by_id=user.id)
    db.add(e)
    db.flush()
    audit.record(db, "directory.added", user=user, entity=e, name=e.name, district=e.district)
    db.commit()
    return d.view(e, staff=True)


@router.put("/directory/{entry_id}")
def change_entry(entry_id: uuid.UUID, body: EntryIn, db: Session = DB, user: User = MANAGE) -> dict:
    e = get_entry(db, entry_id, change=True)
    data = clean(body)
    data["details"] = {**{k: v for k, v in e.details.items() if k in ("needs_cnic", "age_from", "age_to")}, **data["details"]}
    for k, v in data.items():
        setattr(e, k, v)
    e.checked_on = today()
    audit.record(db, "directory.changed", user=user, entity=e, name=e.name)
    db.commit()
    return d.view(e, staff=True)


class StatusIn(BaseModel):
    status: DirectoryStatus
    note: str = Field(min_length=5, max_length=500)


@router.post("/directory/{entry_id}/status")
def set_status(entry_id: uuid.UUID, body: StatusIn, db: Session = DB, user: User = MANAGE) -> dict:
    e = get_entry(db, entry_id, change=True)
    if body.status in (ST.AGREED, ST.ACTIVE_PARTNER) and not e.contacts and not e.is_synthetic:
        raise HTTPException(409, "First record that someone has spoken to them. An organisation is a partner only after it has agreed.")
    before, e.status = e.status.value, body.status
    audit.record(db, "directory.status", user=user, entity=e, name=e.name, before=before, after=body.status.value, note=body.note)
    db.commit()
    return d.view(e, staff=True)


@router.delete("/directory/{entry_id}")
def remove_entry(entry_id: uuid.UUID, db: Session = DB, user: User = MANAGE) -> dict:
    e = get_entry(db, entry_id, change=True)
    e.deleted_at = now()
    audit.record(db, "directory.removed", user=user, entity=e, name=e.name)
    db.commit()
    return {"ok": True}


class ContactIn(BaseModel):
    channel: ContactChannel
    spoke_to: str | None = Field(default=None, max_length=160)
    outcome: str = Field(min_length=3, max_length=1500)
    next_on: date | None = None


@router.post("/directory/{entry_id}/contacts")
def add_contact(entry_id: uuid.UUID, body: ContactIn, db: Session = DB, user: User = CONTACT) -> dict:
    """Records what a person did. Nothing is sent from here."""
    e = get_entry(db, entry_id, change=True)
    db.add(DirectoryContact(entry_id=e.id, by_id=user.id, at=now(), **body.model_dump()))
    if e.status == ST.LISTED:
        e.status = ST.CONTACTED
    audit.record(db, "directory.contacted", user=user, entity=e, name=e.name, channel=body.channel.value)
    db.commit()
    db.refresh(e)
    return d.view(e, staff=True)


@router.get("/directory/{entry_id}/letter")
def letter(entry_id: uuid.UUID, db: Session = DB, user: User = CONTACT) -> dict:
    return d.invitation(get_entry(db, entry_id), user.full_name)


# ---------------------------------------------------------------- recommendations for one case


@router.get("/cases/{case_id}/recommendations")
def recommendations(case_id: uuid.UUID, db: Session = DB, user: User = Depends(require("case.read"))) -> dict:
    c = get_case(db, case_id)
    return d.recommend(db, dict(c.complaint.structured), c.district, danger=c.immediate_danger, today=today())


class UseIn(BaseModel):
    need: Literal["SHELTER", "HEALTHCARE", "CNIC", "BIRTH_CERTIFICATE", "EDUCATION", "FINANCIAL", "EMPLOYMENT", "LEGAL"]
    worker_agrees: Literal[True]
    share_details: bool = False  # may the organisation hear who the family is?
    note: str = Field(default="", max_length=500)
    days: int = Field(default=2, ge=0, le=60)


@router.post("/cases/{case_id}/recommendations/{entry_id}")
def use_recommendation(case_id: uuid.UUID, entry_id: uuid.UUID, body: UseIn, db: Session = DB, user: User = WRITE) -> dict:
    """Adds a task and a follow-up so that a person calls the organisation. The software contacts nobody."""
    c, e = get_case(db, case_id), get_entry(db, entry_id)
    plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == c.id))
    if not plan:
        raise HTTPException(409, "The support plan is not ready yet.")
    key = f"entry:{e.id.hex[:24]}:{body.need[:12]}"
    if db.scalar(select(RehabilitationTask.id).where(RehabilitationTask.plan_id == plan.id, RehabilitationTask.template_key == key)):
        raise HTTPException(409, "This is already in the plan.")
    if body.share_details:
        record_consent(db, c, ConsentScope.SHARE_WITH_NGO, True, method="IN_PERSON", purpose=f"Tell {e.name} who the family is, for: {d.TITLES[body.need].lower()}.", user=user)
    due = today() + timedelta(days=body.days)
    cat = RehabCategory(body.need) if body.need in RehabCategory.__members__ else RehabCategory.GOVERNMENT_SERVICES
    how = "The worker agreed that you may give their details." if body.share_details else "Do not give a name or place. Say only the district, the number of people and what they need."
    t = RehabilitationTask(plan_id=plan.id, template_key=key, category=cat, title=f"Call {e.name}: {d.TITLES[body.need].lower()}"[:250], description=" ".join(x for x in [f"Phone: {', '.join(e.phones)}." if e.phones else "Visit them: no phone number is known.", how, e.conditions, body.note] if x),
                           due_on=due, entry_id=e.id, assigned_to_id=c.assigned_to_id or user.id)
    db.add(t)
    db.flush()
    audit.record(db, "rehabilitation.organisation_chosen", user=user, entity=t, case_id=c.id, organisation=e.name, need=body.need, share_details=body.share_details)
    db.commit()
    return {"ok": True, "task_id": str(t.id)}


# ---------------------------------------------------------------- follow-ups

READ = Depends(require("case.read"))


@router.get("/followups")
def followups(db: Session = DB, user: User = READ) -> dict:
    day = today()
    items = fu.everything(db, day)
    done = [fu.own(f, day) for f in db.scalars(select(CaseFollowUp).where(CaseFollowUp.status != FollowUpStatus.OPEN).order_by(CaseFollowUp.done_at.desc().nulls_last()).limit(30)).unique()]
    return {"items": items, "done": done, "counts": {k: sum(x["when"] == k for x in items) for k in ("LATE", "TODAY", "WEEK", "LATER")}}


@router.get("/cases/{case_id}/followups")
def case_followups(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    c, day = get_case(db, case_id), today()
    rows = [fu.own(f, day) for f in db.scalars(select(CaseFollowUp).where(CaseFollowUp.case_id == c.id).order_by(CaseFollowUp.status != FollowUpStatus.OPEN, CaseFollowUp.due_on)).unique()]
    return {"items": rows, "how": fu.SAFE.get(c.worker.safe_contact)}


class FollowUpIn(BaseModel):
    kind: FollowUpKind = FollowUpKind.WORKER_CHECK_IN
    title: str = Field(min_length=3, max_length=250)
    due_on: date
    assigned_to_id: uuid.UUID | None = None


@router.post("/cases/{case_id}/followups")
def add_followup(case_id: uuid.UUID, body: FollowUpIn, db: Session = DB, user: User = Depends(require("case.write"))) -> dict:
    c = get_case(db, case_id)
    f = CaseFollowUp(case_id=c.id, created_by_id=user.id, **{**body.model_dump(), "assigned_to_id": body.assigned_to_id or c.assigned_to_id or user.id})
    db.add(f)
    db.flush()
    audit.record(db, "followup.planned", user=user, entity=f, case_id=c.id, due=body.due_on.isoformat())
    db.commit()
    return {"ok": True, "id": str(f.id)}


class FollowUpDone(BaseModel):
    action: Literal["DONE", "MOVE", "NOT_NEEDED"]
    note: str = Field(min_length=3, max_length=1500)
    due_on: date | None = None  # MOVE: the new day. DONE: when to look again, if at all


@router.post("/followups/{fid}")
def finish_followup(fid: uuid.UUID, body: FollowUpDone, db: Session = DB, user: User = Depends(require("case.write"))) -> dict:
    f = db.get(CaseFollowUp, fid)
    if not f or f.case.deleted_at:
        raise HTTPException(404, "Follow-up not found.")
    if f.status != FollowUpStatus.OPEN:
        raise HTTPException(409, "This follow-up is already finished.")
    if body.action == "MOVE":
        if not body.due_on or body.due_on < today():
            raise HTTPException(400, "Choose a new day, today or later.")
        f.due_on, f.outcome = body.due_on, f"{f.outcome + chr(10) if f.outcome else ''}Moved: {body.note}"
    else:
        f.status, f.outcome, f.done_at, f.done_by_id = FollowUpStatus(body.action), body.note, now(), user.id
        if body.action == "DONE" and body.due_on:
            db.add(CaseFollowUp(case_id=f.case_id, kind=f.kind, title=f.title, due_on=body.due_on, assigned_to_id=f.assigned_to_id or user.id, entry_id=f.entry_id, created_by_id=user.id))
    audit.record(db, f"followup.{body.action.lower()}", user=user, entity=f, case_id=f.case_id)
    db.commit()
    return {"ok": True}
