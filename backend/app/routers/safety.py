"""Safety alerts from families, the "I am safe" timer, and the desk where people answer them."""
import secrets
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, privacy, storage
from .. import serialize as z
from ..clock import now
from ..db import get_db
from ..enums import ActorKind, Language
from ..models import Case, SafetyAlert, SafetyCheckIn, SafetyStep, User
from ..security import _bearer, current_worker_case, public_link, rate_limit, require, sha256
from ..services import directory
from ..services import safety as s
from ..services.questions import DISTRICTS

router = APIRouter(prefix="/api", tags=["Family safety"])
DB = Depends(get_db)
READ, WRITE = Depends(require("case.read")), Depends(require("case.write"))
HOW = {"PHONE_CALL": "A phone call is safe. Check first who is answering.", "MESSAGE_ONLY": "Send a message only, with nothing about the case in it. Do not call.", "DO_NOT_CONTACT": "Do not call or write. Speak only when the family comes to you, or through a person they trust."}


class Position(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    metres: float | None = Field(default=None, ge=0, le=1_000_000)

    def saved(self) -> dict:
        return {"lat": round(self.lat, 6), "lng": round(self.lng, 6), "metres": round(self.metres) if self.metres is not None else None, "at": now().isoformat()}


class AlertIn(BaseModel):
    language: Language
    danger_now: bool
    threats: list[str] = Field(default_factory=list, max_length=8)
    words: str | None = Field(default=None, max_length=3000)
    who: str | None = Field(default=None, max_length=300)
    place: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=40)
    safe_contact: Literal["PHONE_CALL", "MESSAGE_ONLY", "DO_NOT_CONTACT"] = "DO_NOT_CONTACT"
    safe_time: str | None = Field(default=None, max_length=120)
    district: str | None = Field(default=None, max_length=80)
    position: Position | None = None  # only if the person said yes


@router.post("/safety/alert", dependencies=[Depends(rate_limit("safety-alert", 40, 3600))])
def send_alert(body: AlertIn, request: Request, response: Response, db: Session = DB, authorization: str | None = Header(default=None)) -> dict:
    """Open for everybody, also without a case. Nothing is mandatory except yes or no to "in danger now"."""
    case: Case | None = None
    if _bearer(authorization):
        try:
            case = current_worker_case(db, authorization)
        except HTTPException:
            case = None  # an old ticket must not stop somebody who asks for help
    if body.district and body.district not in DISTRICTS:
        body.district = None
    if any(t not in s.THREATS for t in body.threats):
        raise HTTPException(400, "Unknown kind of threat.")
    text = {k: (v or "").strip() or None for k, v in body.model_dump(include={"words", "who", "place", "phone", "safe_time"}).items()}
    if case:
        text["phone"] = text["phone"] or case.worker.phone
    key = privacy.remember(request, response) if public_link(request) else None
    token = secrets.token_urlsafe(32)
    a = s.raise_alert(db, SafetyAlert(case_id=case.id if case else None, case=case, language=body.language, danger_now=body.danger_now, threats=body.threats, safe_contact=body.safe_contact, district=body.district or (case.district if case else None), visitor_key=key, is_synthetic=False,
                                      position=body.position.saved() if body.position else None, token_hash=sha256(token), **text))
    db.commit()
    return {"reference": a.reference, "with_case": bool(case), "token": token}


def alert_by_token(db: Session, token: str) -> SafetyAlert:
    a = db.scalar(select(SafetyAlert).where(SafetyAlert.token_hash == sha256(token), SafetyAlert.created_at > now() - timedelta(hours=24), SafetyAlert.status != "CLOSED"))
    if not a:
        raise HTTPException(404, "This alert is closed.")
    return a


class PositionIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    position: Position | None  # nothing: stop sharing, and forget what was shared


@router.post("/safety/alert/location", dependencies=[Depends(rate_limit("safety-location", 600, 3600))])
def newer_position(body: PositionIn, db: Session = DB) -> dict:
    """While the page stays open, the phone sends its newer position. Only the last one is kept."""
    a = alert_by_token(db, body.token)
    a.position = body.position.saved() if body.position else None
    db.commit()
    return {"ok": True}


@router.post("/safety/alert/voice", dependencies=[Depends(rate_limit("safety-voice", 30, 3600))])
def add_voice(token: str = Form(min_length=20, max_length=100), file: UploadFile = File(), db: Session = DB) -> dict:
    """The recording, for languages that cannot be written down automatically. Encrypted like every other file."""
    a = alert_by_token(db, token)
    data, mime = storage.read_upload(file, storage.AUDIO)
    a.voice_key, a.voice_mime = storage.save(data)[0], mime
    db.commit()
    return {"ok": True}


class CheckInIn(BaseModel):
    every_hours: Literal[0, 6, 12, 24, 72]


def check_in_view(c: SafetyCheckIn | None) -> dict | None:
    return {"every_hours": c.every_hours, "next_due": z.iso(c.next_due), "last_ok_at": z.iso(c.last_ok_at)} if c and c.is_active else None


def check_in_of(db: Session, case: Case) -> SafetyCheckIn | None:
    return db.scalar(select(SafetyCheckIn).where(SafetyCheckIn.case_id == case.id))


@router.post("/worker/check-in")
def set_check_in(body: CheckInIn, case: Case = Depends(current_worker_case), db: Session = DB) -> dict:
    c = check_in_of(db, case)
    if not body.every_hours:
        if c:
            c.is_active = False
    else:
        if not c:
            c = SafetyCheckIn(case_id=case.id, every_hours=body.every_hours, next_due=now())
            db.add(c)
        c.every_hours, c.is_active, c.next_due, c.last_ok_at = body.every_hours, True, now() + timedelta(hours=body.every_hours), now()
    audit.record(db, "safety.timer", kind=ActorKind.WORKER, label="Worker", entity=case, case_id=case.id, every_hours=body.every_hours)
    db.commit()
    return {"check_in": check_in_view(c)}


@router.post("/worker/safe")
def i_am_safe(case: Case = Depends(current_worker_case), db: Session = DB) -> dict:
    c = check_in_of(db, case)
    if not c or not c.is_active:
        raise HTTPException(409, "The timer is off.")
    c.last_ok_at, c.next_due = now(), now() + timedelta(hours=c.every_hours)
    for a in db.scalars(select(SafetyAlert).where(SafetyAlert.case_id == case.id, SafetyAlert.origin == "MISSED_CHECK_IN", SafetyAlert.status != "CLOSED")).unique():
        db.add(SafetyStep(alert_id=a.id, code="NOTE", note="The family pressed “I am safe”. Speak to them before you close this: somebody else may have pressed it."))
    audit.record(db, "safety.checked_in", kind=ActorKind.WORKER, label="Worker", entity=case, case_id=case.id)
    db.commit()
    return {"check_in": check_in_view(c)}


@router.post("/public/leave")
def leave(response: Response) -> dict:
    """"Leave quickly": this browser forgets at once what was entered in it."""
    privacy.forget(response)
    return {"ok": True}


# ------------------------------------------------------------------ the desk


def view(db: Session, a: SafetyAlert, places: dict[str | None, list[dict]], me: User) -> dict:
    if a.district not in places:
        places[a.district] = [{"id": str(e.id), "name": e.name, "who_for": e.who_for, "district": e.district, "phones": e.phones, "km": directory.distance(e, a.district)} for e in [x for x in directory.find(db, district=a.district, need="SHELTER") if not x.is_synthetic and x.phones and x.status != "DO_NOT_USE"][:3]] if a.district else []
    return {"id": str(a.id), "reference": a.reference, "origin": a.origin, "status": a.status, "danger_now": a.danger_now, "at": z.iso(a.created_at), "respond_by": z.iso(a.respond_by), "late": a.status == "NEW" and a.respond_by < now(), "language": a.language.value, "district": a.district,
            "threats": [s.THREATS[t] for t in a.threats or []], "words": a.words, "who": a.who, "has_phone": bool(a.phone), "has_place": bool(a.place), "has_location": bool(a.position), "has_voice": bool(a.voice_key), "accepted_by_me": bool(a.seen_by_id) and a.seen_by_id == me.id, "safe_contact": a.safe_contact, "how": HOW[a.safe_contact], "safe_time": a.safe_time, "is_example": a.is_synthetic,
            "case": {"id": str(a.case_id), "reference": a.case.reference, "assigned_to": a.case.assigned_to.full_name if a.case.assigned_to else None} if a.case else None, "seen_by": a.seen_by.full_name if a.seen_by else None, "seen_at": z.iso(a.seen_at), "closed_at": z.iso(a.closed_at),
            "steps": [{"id": str(x.id), "at": z.iso(x.at), "code": x.code, "label": s.STEPS.get(x.code) or s.ENDINGS.get(x.code.removeprefix("END_"), x.code), "note": x.note, "by": x.by.full_name if x.by else None} for x in a.steps], "shelters": places[a.district]}


@router.get("/safety/alerts")
def alerts(closed: bool = False, db: Session = DB, user: User = READ) -> dict:
    s.sweep()
    rows = list(db.scalars(select(SafetyAlert).where(SafetyAlert.status == "CLOSED" if closed else SafetyAlert.status != "CLOSED")).unique())
    rows.sort(key=lambda a: a.closed_at or a.created_at, reverse=True) if closed else rows.sort(key=lambda a: (a.is_synthetic, not a.danger_now, a.status != "NEW", a.respond_by))
    places: dict = {}
    return {"items": [view(db, a, places, user) for a in rows[:100]], "steps": [{"code": k, "label": v} for k, v in s.STEPS.items() if k != "SEEN"], "endings": [{"code": k, "label": v} for k, v in s.ENDINGS.items()]}


@router.get("/safety/count")
def count(db: Session = DB, user: User = READ) -> dict:
    s.sweep()
    rows = list(db.scalars(select(SafetyAlert).where(SafetyAlert.status != "CLOSED")).unique())
    return {"open": len(rows), "new": sum(a.status == "NEW" and not a.is_synthetic for a in rows), "late": sum(a.status == "NEW" and a.respond_by < now() for a in rows)}


def get_alert(db: Session, alert_id: uuid.UUID) -> SafetyAlert:
    a = db.scalar(select(SafetyAlert).where(SafetyAlert.id == alert_id))
    if not a:
        raise HTTPException(404, "This alert was not found.")
    return a


@router.post("/safety/alerts/{alert_id}/contact")
def contact(alert_id: uuid.UUID, db: Session = DB, user: User = Depends(require("worker.identity.view"))) -> dict:
    """Phone and place are hidden in the list. Whoever opens them is written into the history."""
    a = get_alert(db, alert_id)
    if a.status == "NEW":
        raise HTTPException(409, "First press “I take responsibility”, so that two people do not call the family at the same time.")
    mine = a.seen_by_id == user.id  # where the family is right now opens only for the person who accepted the alert
    audit.record(db, "safety.contact_opened", user=user, entity=a, case_id=a.case_id, location=mine and bool(a.position))
    db.commit()
    p = a.position if mine else None
    return {"phone": a.phone, "place": a.place, "how": HOW[a.safe_contact], "safe_time": a.safe_time, "location": {"url": f"https://www.google.com/maps?q={p['lat']},{p['lng']}", "metres": p["metres"], "at": p["at"]} if p else None}


@router.get("/safety/alerts/{alert_id}/voice")
def listen(alert_id: uuid.UUID, db: Session = DB, user: User = Depends(require("worker.identity.view"))) -> Response:
    a = get_alert(db, alert_id)
    if not a.voice_key:
        raise HTTPException(404, "There is no recording.")
    if a.status == "NEW":
        raise HTTPException(409, "First press “I take responsibility”.")
    audit.record(db, "safety.recording_opened", user=user, entity=a, case_id=a.case_id)
    db.commit()
    return Response(storage.load(a.voice_key), media_type=a.voice_mime or "audio/webm", headers={"Cache-Control": "no-store"})


class StepIn(BaseModel):
    code: str = Field(max_length=40)
    note: str | None = Field(default=None, max_length=1500)


@router.post("/safety/alerts/{alert_id}/steps")
def add_step(alert_id: uuid.UUID, body: StepIn, db: Session = DB, user: User = WRITE) -> dict:
    a = get_alert(db, alert_id)
    if a.status == "CLOSED":
        raise HTTPException(409, "This alert is closed.")
    if body.code not in s.STEPS:
        raise HTTPException(400, "Unknown step.")
    if body.code == "NOTE" and len((body.note or "").strip()) < 3:
        raise HTTPException(400, "Write the note first.")
    if a.status == "NEW" or body.code == "SEEN":  # accepting, or taking over from somebody else
        a.seen_at, a.seen_by_id = now(), user.id
    a.status = "SEEN" if body.code == "SEEN" and a.status == "NEW" else "ACTING"
    db.add(SafetyStep(alert_id=a.id, code=body.code, note=(body.note or "").strip() or None, by_id=user.id))
    audit.record(db, "safety.step", user=user, entity=a, case_id=a.case_id, step=body.code)
    db.commit()
    db.expire_all()
    return view(db, get_alert(db, alert_id), {}, user)


class CloseIn(BaseModel):
    ending: Literal["FAMILY_SAFE", "MOVED", "WITH_POLICE", "MISTAKE"]
    note: str = Field(min_length=10, max_length=1500)


@router.post("/safety/alerts/{alert_id}/close")
def close(alert_id: uuid.UUID, body: CloseIn, db: Session = DB, user: User = WRITE) -> dict:
    """Only a person can close an alert, and only with what they know. The case stays protected."""
    a = get_alert(db, alert_id)
    if a.status == "CLOSED":
        raise HTTPException(409, "This alert is closed already.")
    if body.ending == "FAMILY_SAFE" and not any(x.code == "SPOKE" for x in a.steps):
        raise HTTPException(409, "First record that somebody spoke to the family in the safe way.")
    if a.status == "NEW":
        a.seen_at, a.seen_by_id = now(), user.id
    a.status, a.closed_at, a.closed_by_id = "CLOSED", now(), user.id
    db.add(SafetyStep(alert_id=a.id, code=f"END_{body.ending}", note=body.note.strip(), by_id=user.id))
    audit.record(db, "safety.closed", user=user, entity=a, case_id=a.case_id, ending=body.ending)
    db.commit()
    return {"ok": True}
