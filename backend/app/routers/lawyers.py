"""Lawyers apply here. An administrator checks the licence and decides. Until then the lawyer has no account and sees nothing."""
import json
import logging
import re
import secrets
import uuid
from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, guard, privacy, storage
from ..clock import now, today
from ..config import get_settings
from ..db import get_db
from ..enums import ActorKind, ApplicationFileKind, ApplicationStatus
from ..models import LawyerApplication, LawyerApplicationFile, Organisation, Role, User
from ..ocr import engine
from ..security import _bearer, hash_password, limiter, public_link, random_code, rate_limit, require, sha256, verify_password
from ..services import textnorm
from ..services.core import notify, users_with
from ..services.lawyers import AREAS, CHECKS, COUNCILS, COURTS, approved, card, open_cases
from ..services.questions import DISTRICTS

log = logging.getLogger("azad_ledger.lawyers")
router = APIRouter(prefix="/api", tags=["Lawyer applications"])
DB = Depends(get_db)
ST = ApplicationStatus
Short, Long = Field(default=None, max_length=200), Field(default=None, max_length=3000)


class Study(BaseModel):
    degree: str = Field(default="", max_length=120)
    place: str = Field(default="", max_length=160)
    year: str = Field(default="", max_length=10)


class Work(BaseModel):
    role: str = Field(default="", max_length=120)
    place: str = Field(default="", max_length=160)
    start: str = Field(default="", max_length=20)
    end: str = Field(default="", max_length=20)
    what: str = Field(default="", max_length=1500)


class Referee(BaseModel):
    name: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)


class Details(BaseModel):
    # personal
    full_name: str | None = Short
    father_name: str | None = Short
    cnic: str | None = Field(default=None, max_length=20)
    about: str | None = Long
    # contact
    email: str | None = Field(default=None, max_length=200)
    mobile: str | None = Field(default=None, max_length=40)
    whatsapp: str | None = Field(default=None, max_length=40)
    office_address: str | None = Field(default=None, max_length=400)
    district: str | None = Field(default=None, max_length=80)
    links: str | None = Field(default=None, max_length=400)
    # licence
    bar_council: str | None = Short
    licence_no: str | None = Field(default=None, max_length=60)
    enrolled_on: str | None = Field(default=None, max_length=20)
    licence_valid_until: date | None = None
    courts: list[str] = Field(default_factory=list, max_length=5)
    bar_association: str | None = Short
    # practice
    years_in_practice: int | None = Field(default=None, ge=0, le=70)
    practice_areas: list[str] = Field(default_factory=list, max_length=12)
    languages: list[str] = Field(default_factory=list, max_length=8)
    districts_served: list[str] = Field(default_factory=list, max_length=30)
    bonded_labour_work: str | None = Long
    capacity: int = Field(default=3, ge=1, le=50)
    free_of_charge: Literal["YES", "SOMETIMES", "NO"] | None = None
    can_travel: Literal["YES", "NO"] | None = None
    education: list[Study] = Field(default_factory=list, max_length=8)
    experience: list[Work] = Field(default_factory=list, max_length=12)
    referees: list[Referee] = Field(default_factory=list, max_length=4)
    # declarations
    complaint_before: Literal["YES", "NO"] | None = None
    complaint_details: str | None = Long
    works_for_owners: Literal["YES", "NO"] | None = None
    owners_details: str | None = Long


COLUMNS = ("full_name", "district", "districts_served", "practice_areas", "languages", "years_in_practice", "capacity", "licence_valid_until")


def mine(db: Session = DB, authorization: str | None = Header(default=None)) -> LawyerApplication:
    token = _bearer(authorization)
    x = db.scalar(select(LawyerApplication).where(LawyerApplication.token_hash == sha256(token))) if token else None
    if not x:
        raise HTTPException(401, "Please open your application again with its number, your email and your password.")
    return x


def can_edit(x: LawyerApplication) -> None:
    if x.status not in (ST.DRAFT, ST.MORE_NEEDED):
        raise HTTPException(409, "This application has been sent. It can be changed only if the administrator asks for more.")


def missing(x: LawyerApplication) -> list[str]:
    d = json.loads(x.details)
    need = [("full_name", "Full name"), ("father_name", "Father's name"), ("cnic", "CNIC number"), ("email", "Email"), ("mobile", "Mobile number"), ("office_address", "Office address"), ("district", "District"), ("bar_council", "Bar council"), ("licence_no", "Licence number"), ("enrolled_on", "Date of enrolment"),
            ("courts", "Courts you may appear in"), ("practice_areas", "Areas of law"), ("languages", "Languages"), ("complaint_before", "Question about complaints"), ("works_for_owners", "Question about work for owners")]
    out = [name for k, name in need if not d.get(k)]
    if d.get("cnic") and len(re.sub(r"\D", "", textnorm.ascii_digits(d["cnic"]))) != 13:
        out.append("CNIC number with 13 digits")
    if d.get("years_in_practice") is None:
        out.append("Years in practice")
    if not any(w.get("role") and w.get("place") for w in d.get("experience") or []):
        out.append("At least one job or chamber in your work experience")
    if not any(w.get("name") and w.get("phone") for w in d.get("referees") or []):
        out.append("At least one referee with a phone number")
    if not any(f.kind == ApplicationFileKind.LICENCE for f in x.files):
        out.append("Photo of your bar licence")
    if d.get("complaint_before") == "YES" and not d.get("complaint_details"):
        out.append("What the complaint was about")
    if d.get("works_for_owners") == "YES" and not d.get("owners_details"):
        out.append("Which owners you work for")
    return out


def licence_reading(x: LawyerApplication) -> dict | None:
    """Helps the administrator: is the number that was typed also on the photo? It decides nothing."""
    f = next((f for f in reversed(x.files) if f.kind == ApplicationFileKind.LICENCE), None)
    if not f or f.text_read is None:
        return None
    d = json.loads(x.details)
    squeeze = lambda s: re.sub(r"[^a-z0-9]", "", textnorm.ascii_digits(s or "").lower())  # noqa: E731
    page, number = squeeze(f.text_read), squeeze(d.get("licence_no"))
    words = [w for w in re.findall(r"[a-z]{3,}", (d.get("full_name") or "").lower())]
    return {"text": f.text_read, "number_found": bool(number) and number in page, "name_found": bool(words) and all(w in f.text_read.lower() for w in words)}


def view(x: LawyerApplication, *, admin: bool = False) -> dict:
    d = json.loads(x.details)
    out: dict[str, Any] = {"id": str(x.id), "reference": x.reference, "status": x.status.value, "details": d, "missing": missing(x) if x.status in (ST.DRAFT, ST.MORE_NEEDED) or admin else [], "note": x.decision_note, "has_password": bool(x.password_hash),
                           "submitted_at": x.submitted_at.isoformat() if x.submitted_at else None, "decided_at": x.decided_at.isoformat() if x.decided_at else None, "is_example": x.is_synthetic,
                           "files": [{"id": str(f.id), "kind": f.kind.value, "name": f.original_filename, "mime": f.mime_type, "size": f.size_bytes, "at": f.created_at.isoformat()} for f in x.files]}
    if admin:
        out |= {"decided_by": x.decided_by.full_name if x.decided_by else None, "checks": x.checks, "licence_reading": licence_reading(x), "check_list": [{"code": k, "label": v} for k, v in CHECKS.items()], "user_id": str(x.user_id) if x.user_id else None}
    return out


@router.get("/lawyers/form")
def form() -> dict:
    s = get_settings()
    return {"districts": DISTRICTS, "courts": COURTS, "areas": AREAS, "councils": COUNCILS, "reads_licence": engine.available(), "demonstration": s.demo_mode and not s.is_production}


@router.post("/lawyers/applications", dependencies=[Depends(rate_limit("lawyer-apply", 10, 3600))])
def begin(request: Request, response: Response, db: Session = DB) -> dict:
    token = secrets.token_urlsafe(32)
    x = LawyerApplication(reference=f"L{now().year % 100}-{random_code(6)}", token_hash=sha256(token), details="{}", visitor_key=privacy.remember(request, response) if public_link(request) else None)
    db.add(x)
    db.commit()
    db.refresh(x)
    return {"token": token, **view(x)}


class Reopen(BaseModel):
    reference: str = Field(max_length=24)
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@router.post("/lawyers/applications/open", dependencies=[Depends(rate_limit("lawyer-open", 15, 900))])
def reopen(body: Reopen, request: Request, db: Session = DB) -> dict:
    ref = body.reference.strip().upper()
    limiter.check(f"lawyer-ref:{ref}", 8, 900)
    x = db.scalar(select(LawyerApplication).where(LawyerApplication.reference == ref, func.lower(LawyerApplication.email) == body.email.strip().lower()))
    if not verify_password(body.password, x.password_hash if x else None):
        guard.note(request, "BAD_PASSWORD")
        raise HTTPException(401, "The number, email or password is not correct.")
    token = secrets.token_urlsafe(32)
    x.token_hash = sha256(token)
    db.commit()
    return {"token": token, **view(x)}


@router.get("/lawyers/application")
def mine_now(x: LawyerApplication = Depends(mine)) -> dict:
    return view(x)


@router.put("/lawyers/application")
def save(body: Details, x: LawyerApplication = Depends(mine), db: Session = DB) -> dict:
    can_edit(x)
    if body.district and body.district not in DISTRICTS:
        raise HTTPException(400, "Choose a district from the list.")
    x.details = json.dumps(body.model_dump(mode="json"), ensure_ascii=False)
    x.email = (body.email or "").strip().lower() or None
    for k in COLUMNS:
        setattr(x, k, getattr(body, k))
    db.commit()
    db.refresh(x)
    return view(x)


@router.post("/lawyers/application/files", dependencies=[Depends(rate_limit("lawyer-files", 60, 3600))])
def add_file(file: UploadFile = File(), kind: ApplicationFileKind = Form(), x: LawyerApplication = Depends(mine), db: Session = DB) -> dict:
    can_edit(x)
    if len(x.files) >= 20:
        raise HTTPException(400, "You can add 20 files at most.")
    data, mime = storage.read_upload(file, storage.IMAGE | storage.DOCS)
    key, digest = storage.save(data)
    f = LawyerApplicationFile(application_id=x.id, kind=kind, original_filename=(file.filename or "file")[-120:], storage_key=key, mime_type=mime, size_bytes=len(data), sha256=digest)
    if kind == ApplicationFileKind.LICENCE and engine.available():
        try:
            f.text_read = engine.run(data, mime, "en").text
        except Exception:
            log.exception("the licence could not be read by computer; the administrator reads it")
    db.add(f)
    db.commit()
    db.refresh(x)
    return view(x)


def _file(x: LawyerApplication, file_id: uuid.UUID) -> LawyerApplicationFile:
    f = next((f for f in x.files if f.id == file_id), None)
    if not f:
        raise HTTPException(404, "File not found.")
    return f


def _send(f: LawyerApplicationFile) -> Response:
    return Response(storage.load(f.storage_key, f.sha256), media_type=f.mime_type, headers={"Content-Disposition": f"inline; filename={f.kind.value.lower()}-{str(f.id)[:8]}", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"})


@router.get("/lawyers/application/files/{file_id}")
def own_file(file_id: uuid.UUID, x: LawyerApplication = Depends(mine)) -> Response:
    return _send(_file(x, file_id))


@router.delete("/lawyers/application/files/{file_id}")
def drop_file(file_id: uuid.UUID, x: LawyerApplication = Depends(mine), db: Session = DB) -> dict:
    can_edit(x)
    f = _file(x, file_id)
    key = f.storage_key
    x.files.remove(f)
    db.commit()
    storage.remove(key)
    db.refresh(x)
    return view(x)


class Send(BaseModel):
    everything_is_true: Literal[True]
    may_check: Literal[True]
    password: str | None = Field(default=None, min_length=10, max_length=200)


@router.post("/lawyers/application/submit")
def submit(body: Send, x: LawyerApplication = Depends(mine), db: Session = DB) -> dict:
    can_edit(x)
    if gaps := missing(x):
        raise HTTPException(400, "Still needed: " + "; ".join(gaps) + ".")
    if not x.password_hash and not body.password:
        raise HTTPException(400, "Choose a password of 10 characters or more. You need it to open this application again.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", x.email or ""):
        raise HTTPException(400, "Please check the email address.")
    if db.scalar(select(LawyerApplication.id).where(LawyerApplication.email == x.email, LawyerApplication.id != x.id, LawyerApplication.status.in_([ST.SUBMITTED, ST.MORE_NEEDED, ST.APPROVED]))) or db.scalar(select(User.id).where(func.lower(User.email) == x.email)):
        raise HTTPException(409, "There is already an application or an account with this email.")
    if body.password:
        x.password_hash = hash_password(body.password)
    again = x.status == ST.MORE_NEEDED
    x.status, x.submitted_at = ST.SUBMITTED, now()
    notify(db, users_with(db, "lawyer.review"), kind="LAWYER_APPLIED", title="A lawyer sent more information" if again else "A new lawyer has applied", body=f"Application {x.reference} is waiting. Check the licence before you decide.", dedupe=f"lawyer:{x.id}:{x.submitted_at.isoformat()}")
    audit.record(db, "lawyer.applied", kind=ActorKind.SYSTEM, label=f"Applicant {x.reference}", entity=x)
    db.commit()
    db.refresh(x)
    return view(x)


# ---------------------------------------------------------------- the administrator decides

REVIEW = Depends(require("lawyer.review"))


def get_app(db: Session, app_id: uuid.UUID) -> LawyerApplication:
    x = db.get(LawyerApplication, app_id)
    if not x or x.status == ST.DRAFT:  # drafts are private to the applicant
        raise HTTPException(404, "Application not found.")
    return x


@router.get("/admin/lawyer-applications")
def applications(db: Session = DB, user: User = REVIEW) -> dict:
    rows = list(db.scalars(select(LawyerApplication).where(LawyerApplication.status != ST.DRAFT).order_by(LawyerApplication.submitted_at.desc().nulls_last())).unique())
    return {"items": [{"id": str(x.id), "reference": x.reference, "status": x.status.value, "name": x.full_name, "district": x.district, "years": x.years_in_practice, "areas": [AREAS.get(a, a) for a in x.practice_areas], "submitted_at": x.submitted_at.isoformat() if x.submitted_at else None,
                       "decided_at": x.decided_at.isoformat() if x.decided_at else None, "is_example": x.is_synthetic, "files": len(x.files)} for x in rows], "waiting": sum(x.status == ST.SUBMITTED for x in rows)}


@router.get("/admin/lawyer-applications/{app_id}")
def application(app_id: uuid.UUID, db: Session = DB, user: User = REVIEW) -> dict:
    x = get_app(db, app_id)
    audit.record(db, "lawyer.application_viewed", user=user, entity=x)
    db.commit()
    return view(x, admin=True)


@router.get("/admin/lawyer-applications/{app_id}/files/{file_id}")
def application_file(app_id: uuid.UUID, file_id: uuid.UUID, db: Session = DB, user: User = REVIEW) -> Response:
    x = get_app(db, app_id)
    f = _file(x, file_id)
    audit.record(db, "lawyer.file_opened", user=user, entity=x, paper=f.kind.value)
    db.commit()
    return _send(f)


class Decide(BaseModel):
    decision: Literal["APPROVED", "MORE_NEEDED", "REJECTED"]
    checks: list[str] = Field(default_factory=list)
    council_note: str | None = Field(default=None, max_length=500)  # who was asked at the bar council, and when
    note: str = Field(min_length=5, max_length=2000)


@router.post("/admin/lawyer-applications/{app_id}/decide")
def decide(app_id: uuid.UUID, body: Decide, db: Session = DB, user: User = REVIEW) -> dict:
    x = get_app(db, app_id)
    if x.status != ST.SUBMITTED:
        raise HTTPException(409, "This application has already been decided." if x.status in (ST.APPROVED, ST.REJECTED) else "Waiting for the lawyer to send more.")
    if body.decision == "APPROVED":
        if left := [CHECKS[c] for c in CHECKS if c not in body.checks]:
            raise HTTPException(400, "Finish every check first: " + " ".join(left))
        if not body.council_note or len(body.council_note.strip()) < 5:
            raise HTTPException(400, "Write who you asked at the bar council, or how you checked its roll, and when.")
        if x.licence_valid_until and x.licence_valid_until < today():
            raise HTTPException(400, "This licence has ended. Ask for the new one.")
        if db.scalar(select(User.id).where(func.lower(User.email) == x.email), execution_options=privacy.ALL):
            raise HTTPException(409, "An account with this email already exists.")
        s = get_settings()
        # In the password-free demonstration the new lawyer appears under "View as", like the other invented people.
        demo = s.demo_mode and s.open_dashboards and not s.is_production and not db.info.get("owner")
        org = db.scalar(select(Organisation).where(Organisation.kind == "LEGAL_AID").order_by(Organisation.created_at).limit(1))
        u = User(email=x.email, full_name=f"Adv. {x.full_name}" if not (x.full_name or "").lower().startswith("adv") else x.full_name, password_hash=x.password_hash, role_id=db.scalar(select(Role.id).where(Role.code == "LAWYER")), organisation_id=org.id if org else None, is_synthetic=demo, visitor_key=db.info.get("visitor"))
        db.add(u)
        db.flush()
        x.user_id = u.id
        audit.record(db, "user.created", user=user, entity=u, role="LAWYER", application=x.reference)
    x.status, x.decided_at, x.decided_by_id, x.decision_note = ST(body.decision), now(), user.id, body.note
    x.checks = {"ticked": [c for c in body.checks if c in CHECKS], "council_note": body.council_note}
    audit.record(db, "lawyer.decided", user=user, entity=x, decision=body.decision, checks=x.checks["ticked"])
    db.commit()
    return {"ok": True, "user_id": str(x.user_id) if x.user_id else None}


@router.get("/admin/lawyers")
def lawyers(db: Session = DB, user: User = REVIEW) -> list[dict]:
    apps, load = approved(db), open_cases(db)
    rows = db.scalars(select(User).join(Role, User.role_id == Role.id).where(Role.code == "LAWYER", User.deleted_at.is_(None)).order_by(User.full_name)).unique()
    return [card(u, apps.get(u.id), load.get(u.id, 0), today()) for u in rows]


class Renew(BaseModel):
    licence_valid_until: date | None = None
    capacity: int | None = Field(default=None, ge=1, le=50)
    note: str = Field(min_length=5, max_length=500)


@router.patch("/admin/lawyers/{user_id}")
def renew(user_id: uuid.UUID, body: Renew, db: Session = DB, user: User = REVIEW) -> dict:
    x = approved(db).get(user_id)
    if not x:
        raise HTTPException(404, "This lawyer has no approved application.")
    for k in body.model_fields_set & {"licence_valid_until", "capacity"}:
        setattr(x, k, getattr(body, k))
    audit.record(db, "lawyer.updated", user=user, entity=x, note=body.note)
    db.commit()
    return {"ok": True}
