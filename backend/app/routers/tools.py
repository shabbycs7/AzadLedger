"""Tools used on every screen: voice to text for any box, and a photo of a paper turned into text."""
import logging
import re
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, get_voice_model, storage
from ..clock import now
from ..config import get_settings
from ..db import get_db

from ..models import IntakeSession, LawyerApplication, User
from ..ocr import engine, speech, translator
from ..security import _bearer, current_user, limiter, open_here, rate_limit, require, sha256
from ..services import english, textnorm
from ..services.word import to_docx

log = logging.getLogger("azad_ledger.tools")
router = APIRouter(prefix="/api", tags=["Tools"])
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def someone(request: Request, db: Session = Depends(get_db), authorization: str | None = Header(default=None)) -> None:
    """Voice to text costs a lot of computing. People with a form open (worker, applying lawyer, staff) may use it freely; anyone else a few times an hour."""
    token = _bearer(authorization)
    if not token and not request.cookies.get("al_session") and not open_here(request):
        limiter.check(f"speech-visitor:{request.client.host if request.client else 'unknown'}", 15, 3600)
        return
    if token:
        digest = sha256(token)
        s = db.scalar(select(IntakeSession).where(IntakeSession.token_hash == digest))
        if s and s.status == "OPEN" and s.expires_at > now():
            return
        app = db.scalar(select(LawyerApplication).where(LawyerApplication.token_hash == digest))
        if app and app.updated_at > now() - timedelta(days=60):
            return
    current_user(request, Response(), db, request.cookies.get("al_session"), request.cookies.get("al_working_as"), authorization, request.headers.get("x-azad-ledger"))


def as_field(text: str, want: str) -> str | None:
    """What was said, in the shape the box needs: 'pachaas hazaar' becomes 50000 in a money box."""
    if want in ("number", "amount"):
        n = textnorm.parse_amount(text)
        return f"{n.normalize():f}" if n is not None else None
    if want == "date":
        d, how = textnorm.parse_date(text, now().date())
        return d.isoformat() if d and how == "DAY" else None
    if want == "digits":
        digits = re.sub(r"\D", "", textnorm.ascii_digits(text))
        return digits or None
    return text


@router.post("/speech", dependencies=[Depends(rate_limit("speech", 120, 3600)), Depends(someone)])
def speech_to_text(file: UploadFile = File(), language: Literal["en", "ur", "sd", "ps"] = Form("en"), want: Literal["text", "number", "amount", "digits", "date"] = Form("text")) -> dict:
    """For any box on any form. The recording is turned into text on this computer and then forgotten: it is not saved."""
    if not speech.available():
        raise HTTPException(409, "VOICE_OFF")
    data, _ = storage.read_upload(file, storage.AUDIO)
    text, _method = speech.transcribe(data, language, short=want != "text")
    if not text:
        return {"text": None, "value": None, "note": "Nothing clear was heard. Please try again closer to the microphone, or type."}
    value = as_field(text, want)
    return {"text": text, "value": value, "note": None if value else f"Heard: “{text}”. That does not fit this box, so please type it."}


class Spoken(BaseModel):
    text: str = Field(max_length=2000)
    want: Literal["number", "amount", "digits", "date"]


@router.post("/speech/field", dependencies=[Depends(rate_limit("speech", 120, 3600)), Depends(someone)])
def spoken_field(body: Spoken) -> dict:
    """Words the browser has already written down, turned into the number or date a box needs."""
    value = as_field(body.text, body.want)
    return {"value": value, "note": None if value else f"Heard: “{body.text}”. That does not fit this box, so please type it."}


class Texts(BaseModel):
    texts: list[str] = Field(max_length=40)
    language: Literal["en", "ur", "sd", "ps"] | None = None


@router.post("/translate", dependencies=[Depends(rate_limit("translate", 600, 3600)), Depends(someone)])
def translate(body: Texts) -> dict:
    """English for any words in Urdu, Sindhi or Pashto. Runs on this computer. `ready` is false until the translation files have been downloaded."""
    if sum(map(len, body.texts)) > 40_000:
        raise HTTPException(413, "This is too much text at once.")
    return {"ready": translator.available(), "items": [english.english(t, body.language) for t in body.texts]}


# ---------------------------------------------------------------- the speech model


@router.get("/voice-model")
def voice_model(user: User = Depends(current_user)) -> dict:
    return {**get_voice_model.progress(), "in_browser": get_settings().voice_in_browser}


@router.post("/voice-model")
def fetch_voice_model(what: Literal["voice", "translate", "all"] = "all", user: User = Depends(require("admin.settings")), db: Session = Depends(get_db)) -> dict:
    """Downloads voice to text, the translation into English, or both, in the background. Only what is missing."""
    if get_settings().voice_in_browser:
        raise HTTPException(409, "The models do not fit on this website.")
    if get_voice_model.start(what):
        audit.record(db, "voice_model.download_started", user=user, what=what)
        db.commit()
    return get_voice_model.progress()


# ---------------------------------------------------------------- a photo of a paper -> text


def paper_text(data: bytes, mime: str, language: str, handwritten: bool) -> dict:
    if not engine.available():
        raise HTTPException(503, "Reading papers is switched off on this computer.")
    try:
        r = engine.run(data, mime, language, handwritten=handwritten)
    except Exception as exc:
        log.exception("a paper could not be read")
        raise HTTPException(422, "This file could not be read. Try a sharper photo in good light.") from exc
    return {"text": r.text, "engine": r.engine, "confidence": round(r.confidence) if r.confidence is not None else None, "handwritten": handwritten}


@router.post("/paper-to-text", dependencies=[Depends(rate_limit("paper-text", 30, 3600))])
def paper_to_text(file: UploadFile = File(), language: Literal["en", "ur", "sd", "ps"] = Form("en"), handwritten: bool = Form(False)) -> dict:
    """Open to everyone in the worker portal. Nothing is saved: the text goes straight back to the person who sent the photo."""
    data, mime = storage.read_upload(file, storage.IMAGE | storage.DOCS)
    return paper_text(data, mime, language, handwritten)


class TextFile(BaseModel):
    text: str = Field(min_length=1, max_length=60_000)
    title: str = Field(default="Text of the paper", max_length=120)


@router.post("/text-to-word", dependencies=[Depends(rate_limit("text-word", 60, 3600))])
def text_to_word(body: TextFile) -> Response:
    """The corrected text as a Word file. Lines are kept as they are; nothing is saved."""
    clean = "\n".join(re.sub(r"^([#>|@-])", r" \1", x) for x in body.text.splitlines())
    return Response(to_docx(body.title, f"# {body.title}\n{clean}", "Text read from a photo by computer. Compare it with the paper before you rely on it."), media_type=WORD, headers={"Content-Disposition": 'attachment; filename="paper-text.docx"'})


