"""Public worker portal: guided complaint, status tracking, consent. No account, name or CNIC needed."""
import logging
import secrets
import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, guard, privacy, serialize, storage
from ..agents import evidence, intake, orchestrator
from ..agents.priority import raise_urgent_review
from ..agents.rehab import TEMPLATES, RehabAgent
from ..agents.base import Ctx, execute
from ..agents.employment import build_timeline
from ..clock import now
from ..config import get_settings
from ..db import get_db
from ..enums import ActorKind, CaseStatus, ConsentScope, EvidenceKind, EvidenceStatus, FilingStatus, FollowUpKind, FollowUpStatus, Language, ReferralStatus
from ..models import Case, CaseFollowUp, CaseStatusHistory, ConsentRecord, CourtFilingRecord, EvidenceDocument, IntakeSession, LegalReferral, OcrExtraction, RehabilitationPlan
from ..ocr import engine, speech
from ..ocr.speech import transcribe
from ..security import _bearer, current_worker_case, limiter, make_token, public_link, rate_limit, sha256, verify_password
from ..services import english, facts, form, safety, textnorm
from ..services.core import consent, notify, users_with
from ..services.phrases import say, when
from ..services.questions import BY_KEY, STEP_OF

from . import safety as safety_desk  # noqa: E402

log = logging.getLogger("azad_ledger.worker")
router = APIRouter(prefix="/api", tags=["Worker portal"])


class Start(BaseModel):
    language: Language
    assisted: bool = False  # a staff member is filling it in together with the worker


class Answer(BaseModel):
    key: str = Field(max_length=60)
    text: str | None = Field(default=None, max_length=8000)
    choice: str | list[str] | None = None
    method: Literal["TEXT", "CHOICE", "VOICE", "SKIPPED", "DONT_KNOW"] = "TEXT"
    from_step: int = Field(default=1, ge=1, le=4)


class Submit(BaseModel):
    confirmed: Literal[True]
    correction_note: str | None = Field(default=None, max_length=2000)
    external_ai: bool = False


def intake_session(db: Session = Depends(get_db), authorization: str | None = Header(default=None)) -> IntakeSession:
    token = _bearer(authorization)
    s = db.scalar(select(IntakeSession).where(IntakeSession.token_hash == sha256(token))) if token else None
    if not s or s.status != "OPEN" or s.expires_at < now():
        raise HTTPException(401, "This form has expired. Please start again.")
    return s


def state(s: IntakeSession, focus: str | None = None, from_step: int = 1) -> dict:
    """The conversation so far and what to ask next."""
    lang = s.language.value
    q = BY_KEY[focus] if focus else intake.next_question(s, from_step)
    values = intake.answers_map(s)
    live = [a for a in s.answers if not a.superseded]
    current = next((a for a in live if q and a.question_key == q.key), None)
    said = [{"key": a.question_key, "step": STEP_OF[a.question_key], "question": BY_KEY[a.question_key].text[lang], "answer": intake.display(BY_KEY[a.question_key], a, lang), "skipped": a.input_method == "SKIPPED"}
            for a in live if a.input_method != "STORY" and a.question_key not in ("story_facts", "evidence")]
    return {"language": lang, "question": intake.render_question(q, lang, values) if q else None, "progress": intake.progress(s, q), "danger": s.danger_flag, "answered": [a.question_key for a in live], "said": said, "can_finish": len(live) >= 1,
            "current_answer": {"text": current.original_answer, "choice": current.choice, "method": current.input_method} if current else None}


@router.post("/intake/sessions", dependencies=[Depends(rate_limit("intake", 30, 3600))])
def start(body: Start, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    token = secrets.token_urlsafe(32)
    s = intake.new_session(db, body.language, sha256(token), "STAFF_ASSISTED" if body.assisted else "WEB")
    if public_link(request):
        s.visitor_key = privacy.remember(request, response)
    db.commit()
    return {"token": token, **state(s)}


@router.post("/intake/language")
def switch_language(body: Start, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """Carry on in another language. Answers already given stay in the worker's original words."""
    s.language = body.language
    db.commit()
    return state(s)


@router.get("/intake/question")
def question(key: str | None = None, from_step: int = 1, s: IntakeSession = Depends(intake_session)) -> dict:
    if key and key not in BY_KEY:
        raise HTTPException(404, "No such question.")
    return state(s, key, from_step)


@router.post("/intake/answer")
def answer(body: Answer, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    if body.key not in BY_KEY:
        raise HTTPException(404, "No such question.")
    row = intake.record_answer(db, s, body.key, text=body.text, choice=body.choice, method=body.method)
    db.commit()
    db.refresh(s)
    return {"unclear": bool(row.normalised.get("unclear")), **state(s, from_step=body.from_step)}


class FormAnswers(BaseModel):
    answers: dict[str, Answer] = Field(max_length=60)
    final: bool = False  # True: the worker pressed the button, so mandatory answers are checked too


def form_state(db: Session, s: IntakeSession, errors: dict[str, str] | None = None) -> dict:
    lang, values = s.language.value, intake.answers_map(s)
    live = {a.question_key: a for a in s.answers if not a.superseded}
    shown = {k: ",".join(a.normalised.get("value") or []) if BY_KEY[k].kind == "multi" else a.choice or a.original_answer if a.input_method != "STORY" or BY_KEY[k].options else str(values.get(k) or "") for k, a in live.items() if k in form.FIELDS}
    return {"language": lang, "danger": s.danger_flag, "errors": errors or {}, "required": form.required(values), "values": {k: v for k, v in shown.items() if v}, "unsure": [k for k, a in live.items() if a.input_method == "DONT_KNOW"], "recorded": has_recording(db, s),
            "facts": [intake.describe_fact(f, lang) for f in facts.pending(values, now().date()) if f["key"] in form.FIELDS],
            "fields": {k: {"text": BY_KEY[k].text[lang], "help": BY_KEY[k].help[lang] if BY_KEY[k].help else None, "options": [{"code": c, "label": lab[lang]} for c, lab in BY_KEY[k].options]} for k in form.FIELDS}}


def has_recording(db: Session, s: IntakeSession) -> bool:
    return bool(db.scalar(select(EvidenceDocument.id).where(EvidenceDocument.intake_session_id == s.id, EvidenceDocument.kind == EvidenceKind.VOICE).limit(1)))


@router.get("/intake/form")
def open_form(s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    return form_state(db, s)


@router.post("/intake/form")
def save_form(body: FormAnswers, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """Saves what was filled in so far. A value that cannot be right is not saved, and the box that needs attention is named."""
    errors: dict[str, str] = {}
    if any(k not in form.FIELDS for k in body.answers):
        raise HTTPException(404, "No such question.")
    for key in (k for k in form.FIELDS if k in body.answers):
        got, q = body.answers[key], BY_KEY[key]
        old = next((a for a in s.answers if a.question_key == key and not a.superseded), None)
        text = (got.text or "").strip()
        empty = not text and not got.choice
        if got.method != "DONT_KNOW" and empty:
            if old and old.input_method != "SKIPPED":
                intake.record_answer(db, s, key, method="SKIPPED")
            continue
        if text and (bad := form.wrong(key, text, intake.answers_map(s), now().date())):
            errors[key] = bad
            continue
        chosen = ",".join(got.choice) if isinstance(got.choice, list) else got.choice
        if old and got.method != "DONT_KNOW" and (old.choice == chosen if q.options else old.original_answer == text or old.input_method == "STORY" and str(old.normalised.get("value")) == text):
            continue
        intake.record_answer(db, s, key, text=text or None, choice=got.choice, method=got.method)
        db.refresh(s)
    db.commit()
    db.refresh(s)
    if body.final:
        errors = {**still_needed(db, s), **errors}
    return form_state(db, s, errors)


def still_needed(db: Session, s: IntakeSession) -> dict[str, str]:
    unsure = frozenset(a.question_key for a in s.answers if not a.superseded and a.input_method == "DONT_KNOW")
    return form.missing(intake.answers_map(s), recorded=has_recording(db, s), unsure=unsure)


def store_upload(db: Session, upload: UploadFile, allowed: set[str], *, kind: EvidenceKind, language: str | None, by: ActorKind, user_id=None, case_id=None, session_id=None, synthetic=False, handwritten: bool | None = None) -> EvidenceDocument:
    data, mime = storage.read_upload(upload, allowed)
    key, digest = storage.save(data)
    ev = EvidenceDocument(case_id=case_id, intake_session_id=session_id, kind=kind, original_filename=(upload.filename or "file")[-120:], storage_key=key, mime_type=mime, size_bytes=len(data), sha256=digest,
                          uploaded_by_kind=by, uploaded_by_id=user_id, language_hint=language, is_synthetic=synthetic, is_handwritten=handwritten, issues=[])
    db.add(ev)
    db.flush()
    return ev


def papers(db: Session, s: IntakeSession) -> list[EvidenceDocument]:
    return list(db.scalars(select(EvidenceDocument).where(EvidenceDocument.intake_session_id == s.id, EvidenceDocument.kind != EvidenceKind.VOICE).order_by(EvidenceDocument.created_at)))


@router.post("/intake/upload", dependencies=[Depends(rate_limit("upload", 90, 3600))])
def upload(file: UploadFile = File(), kind: Literal["LEDGER", "RECEIPT", "WAGE_RECORD", "PHOTO", "IDENTITY", "OTHER"] = Form("LEDGER"), handwritten: bool = Form(False), s: IntakeSession = Depends(intake_session),
           db: Session = Depends(get_db)) -> dict:
    """Keep the original file and read it straight away, so the worker can check the reading while the paper is in their hand."""
    have = papers(db, s)
    if len(have) >= 15:
        raise HTTPException(400, "You can send 15 files at most. You can give more to staff later.")
    ev = store_upload(db, file, storage.IMAGE | storage.DOCS, kind=EvidenceKind(kind), language=s.language.value, by=ActorKind.WORKER, session_id=s.id, handwritten=handwritten)
    if ev.kind in evidence.MONEY_PAPERS:
        try:
            db.add(evidence.read_document(ev, storage.load(ev.storage_key), s.language.value, now().date()))
        except Exception:
            log.exception("a paper could not be read; a person will read it")
            ev.status = EvidenceStatus.NEEDS_MANUAL_READING
    db.commit()
    db.refresh(ev)
    twice = any(x.sha256 == ev.sha256 for x in have)
    return {"id": str(ev.id), "size": ev.size_bytes, "count": len(have) + 1, "note": say("TWICE", s.language.value) if twice else None, "paper": evidence.paper_view(ev, s.language.value)}


@router.get("/intake/evidence")
def evidence_so_far(s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """Everything the Evidence Agent knows: each paper, all rows in date order, missing pages, and a comparison with the worker's answers."""
    lang, docs = s.language.value, papers(db, s)
    a = intake.answers_map(s)
    views = [evidence.paper_view(ev, lang) for ev in docs]
    rows = sorted(({**r, "paper": n + 1} for n, v in enumerate(views) for r in v["rows"] if r["date"]), key=lambda r: (r["date"], r["kind"] == "STATED_BALANCE"))
    t = build_timeline(a, now().date())
    return {"papers": views, "in_order": rows, "missing_pages": [i.text(lang) for i in evidence.missing_pages([(ev.page_number, ev.total_pages) for ev in docs])],
            "compared": evidence.compare(evidence.all_rows(docs), a, (t["low"], t["high"]) if t["fits"] else (None, None), lang)}


def own_paper(db: Session, s: IntakeSession, paper_id: uuid.UUID) -> EvidenceDocument:
    ev = db.get(EvidenceDocument, paper_id)
    if not ev or ev.intake_session_id != s.id:
        raise HTTPException(404, "This file was not found.")
    return ev


class RowCheck(BaseModel):
    line: int | None = Field(default=None, ge=0)  # None adds a line typed from the paper
    says: Literal["RIGHT", "WRONG"] | None = None
    kind: Literal["ADVANCE", "REPAYMENT", "DEDUCTION", "WAGE_CREDIT", "INTEREST_OR_CHARGE", "STATED_BALANCE"] | None = None
    amount: str | None = Field(default=None, max_length=60)
    date: str | None = Field(default=None, max_length=40)


@router.post("/intake/evidence/{paper_id}/row")
def check_row(paper_id: uuid.UUID, body: RowCheck, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """The worker says whether a line was read correctly, or types a line the computer could not read. The reading itself is kept."""
    ev = own_paper(db, s, paper_id)
    x = ev.extractions[-1] if ev.extractions else None
    if x is None:
        x = OcrExtraction(evidence_id=ev.id, engine="typed by the worker", is_mock=False, languages=s.language.value, raw_text="", parsed={"rows": [], "unread_lines": [], "page": None, "total_pages": None, "issues": []})
        db.add(x)
    rows = [dict(r) for r in x.parsed["rows"]]
    if body.line is None:
        amount = textnorm.parse_amount(body.amount or "")
        if amount is None or not body.kind:
            raise HTTPException(400, "Please write the amount as a number.")
        d, precision = textnorm.parse_date(body.date or "", now().date())
        rows.append({"line": max([r["line"] for r in rows], default=0) + 1, "date": d.isoformat() if d and precision == "DAY" else None, "date_text": body.date or None, "kind": body.kind, "amount": str(amount),
                     "description": "Typed by the worker from the paper", "typed": True, "doubt": False})
    else:
        mine = [r for r in rows if r["line"] == body.line]
        if not mine:
            raise HTTPException(404, "This line was not found.")
        for r in mine:  # an entry and the balance written beside it are one line on the paper
            r["worker_says"] = body.says
    x.parsed = {**x.parsed, "rows": rows}
    db.commit()
    db.refresh(ev)
    return evidence.paper_view(ev, s.language.value)


class PaperText(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


@router.post("/intake/evidence/{paper_id}/text")
def send_text_again(paper_id: uuid.UUID, body: PaperText, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """The worker corrects the text and sends it again: amounts and dates are read from the corrected words. The photo and the first reading stay."""
    ev = own_paper(db, s, paper_id)
    evidence.correct_text(db, ev, body.text, now().date())
    db.commit()
    db.refresh(ev)
    return evidence.paper_view(ev, s.language.value)


@router.get("/intake/evidence/{paper_id}/file")
def own_file(paper_id: uuid.UUID, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> Response:
    ev = own_paper(db, s, paper_id)
    return Response(storage.load(ev.storage_key, ev.sha256), media_type=ev.mime_type)


@router.delete("/intake/evidence/{paper_id}")
def take_back(paper_id: uuid.UUID, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """Before sending, the worker may take a file back. After sending, nothing is deleted."""
    ev = own_paper(db, s, paper_id)
    key = ev.storage_key
    db.delete(ev)
    db.commit()
    storage.remove(key)
    return {"ok": True}


@router.get("/intake/timeline")
def timeline(s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """The work history as it stands, rebuilt after every answer."""
    lang = s.language.value
    t = build_timeline(intake.answers_map(s), now().date(), first_paper=evidence.first_paper_date(papers(db, s)), lang=lang)
    return {"when": when(t["low"], t["high"], lang), "known": bool(t["clues"]), "fits": t["fits"], "sure": say("sure_pair", lang, a=t["clash"][0].text(lang), b=t["clash"][1].text(lang)) if t["clash"] else say(t["sure"][0], lang, **t["sure"][1]), "clues": [c.text(lang) for c in t["clues"]], "events": [e.view(lang) for e in t["events"]]}


@router.post("/intake/voice", dependencies=[Depends(rate_limit("voice", 60, 3600))])
def voice(file: UploadFile = File(), heard: str | None = Form(None, max_length=8000), s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    """The recording is kept. The text is a draft the worker checks before it is used."""
    ev = store_upload(db, file, storage.AUDIO, kind=EvidenceKind.VOICE, language=s.language.value, by=ActorKind.WORKER, session_id=s.id)
    if get_settings().voice_in_browser:
        text, method = (heard.strip(), "Browser speech to text, draft") if heard and heard.strip() else (None, None)
    else:
        text, method = transcribe(storage.load(ev.storage_key), s.language.value)
    ev.transcript, ev.transcript_method = text, method
    db.commit()
    return {"id": str(ev.id), "transcript": text, "method": method}


@router.get("/intake/summary")
def summary(s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    lang = s.language.value
    files = papers(db, s)
    recordings = len(list(db.scalars(select(EvidenceDocument.id).where(EvidenceDocument.intake_session_id == s.id, EvidenceDocument.kind == EvidenceKind.VOICE))))
    return {"narrative": intake.narrative(s, lang, len(files)), "story": intake.answers_map(s).get("story"), "lines": intake.summary_lines(s, lang), "missing": [m for m in intake.missing_information(intake.answers_map(s), lang) if m["key"] in form.FIELDS and not (m["key"] in form.PROBLEMS and any(intake.answers_map(s).get(p) for p in form.PROBLEMS))], "files": len(files),
            "recordings": recordings, "danger": s.danger_flag, "external_ai_available": get_settings().llm_provider != "mock"}


@router.post("/intake/submit")
def submit(body: Submit, bg: BackgroundTasks, s: IntakeSession = Depends(intake_session), db: Session = Depends(get_db)) -> dict:
    if left := still_needed(db, s):
        names = [BY_KEY[k].summary["en"] if k in BY_KEY and BY_KEY[k].summary else {"problems": "What is happening there", "phone": "A phone number"}.get(k, k) for k in left]
        raise HTTPException(422, f"Please fill in first: {', '.join(names)}.")
    case, code = intake.submit(db, s, consents={"external_ai": body.external_ai}, correction_note=body.correction_note)
    if case.immediate_danger:
        raise_urgent_review(db, case, "Worker Intake Agent")
    run = orchestrator.create_run(db, case, "Worker submission")
    db.commit()
    bg.add_task(orchestrator.start, run.id, case.id)
    bg.add_task(english.in_background, case.id)
    return {"reference": case.reference, "secret_code": code, "ledger_id": case.worker.ledger_id, "danger": case.immediate_danger, "assisted": s.channel == "STAFF_ASSISTED"}


# ---------------------------------------------------------------- tracking an existing case


class Track(BaseModel):
    reference: str = Field(max_length=24)
    code: str = Field(max_length=24)


@router.post("/worker/login", dependencies=[Depends(rate_limit("worker-login", 15, 900))])
def worker_login(body: Track, request: Request, db: Session = Depends(get_db)) -> dict:
    ref = body.reference.strip().upper()
    limiter.check(f"worker-ref:{ref}", 8, 900)
    case = db.scalar(select(Case).where(Case.reference == ref, Case.deleted_at.is_(None)))
    if not verify_password(body.code.strip().upper().replace(" ", ""), case.access_code_hash if case else None):
        guard.note(request, "BAD_CODE")
        raise HTTPException(401, "The case number or secret code is not correct.")
    audit.record(db, "worker.viewed_case", kind=ActorKind.WORKER, label="Worker", entity=case, case_id=case.id)
    db.commit()
    return {"token": make_token("worker", str(case.id), get_settings().worker_token_minutes), "language": case.worker.preferred_language.value}


STEP = {CaseStatus.SUBMITTED: 1, CaseStatus.AI_PROCESSING: 1, CaseStatus.AWAITING_HUMAN_REVIEW: 2, CaseStatus.UNDER_INVESTIGATION: 2, CaseStatus.APPROVED_FOR_LEGAL_REFERRAL: 3, CaseStatus.REFERRED_TO_LEGAL: 3,
        CaseStatus.IN_REHABILITATION: 4, CaseStatus.CLOSED: 5}


@router.get("/worker/case")
def my_case(case: Case = Depends(current_worker_case), db: Session = Depends(get_db)) -> dict:
    ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == case.id).order_by(LegalReferral.created_at.desc()).limit(1))
    plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == case.id))
    asks = []
    if ref:
        for f in db.scalars(select(CourtFilingRecord).where(CourtFilingRecord.referral_id == ref.id, CourtFilingRecord.status == FilingStatus.PROPOSED, CourtFilingRecord.consent_id.is_(None))):
            asks.append({"filing_id": str(f.id), "recipient": f.recipient_name, "procedure": f.procedure_type})
    legal = None
    if ref:
        legal = "FILED" if ref.status in (ReferralStatus.SUBMITTED_TO_COMPETENT_AUTHORITY, ReferralStatus.COURT_PROCEEDINGS) else "CLOSED" if ref.status in (ReferralStatus.RESOLVED, ReferralStatus.CLOSED) else "WITH_LAWYER" if ref.acknowledged_at else "WAITING_FOR_LAWYER"
    # neutral wording only: this screen may be seen by someone else
    return {"reference": case.reference, "step": STEP[case.status], "closed": case.status == CaseStatus.CLOSED, "submitted_at": serialize.iso(case.submitted_at), "last_change": serialize.iso(case.updated_at), "legal": legal,
            "asked_for_lawyer": case.wants_legal_help, "consent_requests": asks, "language": case.worker.preferred_language.value,
            "consents": {s.value: bool(consent(db, case.id, s)) for s in (ConsentScope.SHARE_WITH_LEGAL_TEAM, ConsentScope.SHARE_IDENTITY_WITH_LAWYER)},
            "next_check_in": serialize.iso(db.scalar(select(CaseFollowUp.due_on).where(CaseFollowUp.case_id == case.id, CaseFollowUp.kind == FollowUpKind.WORKER_CHECK_IN, CaseFollowUp.status == FollowUpStatus.OPEN).order_by(CaseFollowUp.due_on).limit(1))),
            "support": [{"category": t.category.value, "status": t.status.value} for t in plan.tasks] if plan else [], "requested": case.complaint.structured.get("needs") or [],
            "check_in": safety_desk.check_in_view(safety_desk.check_in_of(db, case)), "protected": bool(case.protected_at)}


@router.get("/worker/summary")
def my_summary(case: Case = Depends(current_worker_case)) -> dict:
    """The complaint in the worker's own language. Kept apart from the tracking screen, so it appears only when the worker asks to see it."""
    guard.closed_while_locked()
    c = case.complaint
    return {"reference": case.reference, "language": c.language.value, "lines": [x for x in (c.ai_summary or "").splitlines() if x], "said": c.original_statement, "added": c.worker_correction_note, "district": case.district}


class HelpRequest(BaseModel):
    need: str = Field(max_length=40)


@router.post("/worker/request")
def request_help(body: HelpRequest, case: Case = Depends(current_worker_case), db: Session = Depends(get_db)) -> dict:
    if body.need != "LEGAL" and body.need not in TEMPLATES:
        raise HTTPException(400, "Unknown kind of help.")
    needs = list(case.complaint.structured.get("needs") or [])
    if body.need not in needs:
        case.complaint.structured = {**case.complaint.structured, "needs": [*needs, body.need]}
        if body.need == "LEGAL":
            case.wants_legal_help = True
        else:
            execute(RehabAgent(), Ctx(db=db, case=case))
        notify(db, [case.assigned_to] if case.assigned_to else users_with(db, "review.decide"), kind="HELP_REQUESTED", title=f"New help request: case {case.reference}", body=f"The worker asked for: {body.need.replace('_', ' ').lower()}.",
               dedupe=f"need:{case.id}:{body.need}", case_id=case.id)
        db.add(CaseStatusHistory(case_id=case.id, from_status=case.status.value, to_status=case.status.value, actor_label="Worker", note=f"Asked for help: {body.need.replace('_', ' ').lower()}"))
        audit.record(db, "worker.requested_help", kind=ActorKind.WORKER, label="Worker", entity=case, case_id=case.id, need=body.need)
    db.commit()
    return {"ok": True}


class ConsentChange(BaseModel):
    scope: Literal["SHARE_WITH_LEGAL_TEAM", "SHARE_IDENTITY_WITH_LAWYER", "EXTERNAL_SUBMISSION"]
    granted: bool
    filing_id: uuid.UUID | None = None


def record_consent(db: Session, case: Case, scope: ConsentScope, granted: bool, *, method: str, purpose: str, user=None, filing: CourtFilingRecord | None = None) -> ConsentRecord:
    row = ConsentRecord(worker_id=case.worker_id, case_id=case.id, scope=scope, granted=granted, purpose=purpose, method=method, language=case.worker.preferred_language, recorded_by_id=user.id if user else None)
    if not granted:
        for old in db.scalars(select(ConsentRecord).where(ConsentRecord.case_id == case.id, ConsentRecord.scope == scope, ConsentRecord.granted, ConsentRecord.withdrawn_at.is_(None))):
            old.withdrawn_at = now()
    db.add(row)
    db.flush()
    if filing:
        if granted:
            filing.consent_id = row.id
        else:
            filing.status = FilingStatus.DECLINED
    if scope in (ConsentScope.SHARE_IDENTITY_WITH_LAWYER, ConsentScope.SHARE_WITH_LEGAL_TEAM) and not granted:
        for ref in db.scalars(select(LegalReferral).where(LegalReferral.case_id == case.id)):
            ref.share_identity = False
            if ref.brief.get("worker"):
                ref.brief = {**ref.brief, "worker": {**ref.brief["worker"], "name": None, "identity_shared": False}}
    if scope == ConsentScope.SHARE_WITH_LEGAL_TEAM and not granted:
        notify(db, users_with(db, "referral.assign"), kind="CONSENT_WITHDRAWN", title=f"Consent withdrawn: case {case.reference}", body="The worker no longer agrees to legal sharing. Stop work and speak to the caseworker.",
               dedupe=f"consent:{row.id}", case_id=case.id)
    audit.record(db, "consent.recorded", user=user, kind=None if user else ActorKind.WORKER, label=None if user else "Worker", entity=row, case_id=case.id, scope=scope.value, granted=granted, method=method)
    return row


@router.post("/worker/consent")
def change_consent(body: ConsentChange, case: Case = Depends(current_worker_case), db: Session = Depends(get_db)) -> dict:
    scope, filing = ConsentScope(body.scope), None
    purpose = {"SHARE_WITH_LEGAL_TEAM": "Lawyers on the team may see the case.", "SHARE_IDENTITY_WITH_LAWYER": "The lawyer may see name and number."}.get(body.scope, "")
    if scope == ConsentScope.EXTERNAL_SUBMISSION:
        filing = db.get(CourtFilingRecord, body.filing_id) if body.filing_id else None
        ref = db.get(LegalReferral, filing.referral_id) if filing else None
        if not filing or not ref or ref.case_id != case.id or filing.status != FilingStatus.PROPOSED:
            raise HTTPException(404, "There is nothing waiting for your permission.")
        purpose = f"Send the case to: {filing.recipient_name} ({filing.procedure_type})."
    record_consent(db, case, scope, body.granted, method="WORKER_PORTAL", purpose=purpose, filing=filing)
    db.commit()
    return {"ok": True}


@router.get("/public/info")
def public_info(bg: BackgroundTasks) -> dict:
    bg.add_task(safety.sweep)  # on Vercel nothing runs between visits, so every visit looks for families who did not check in
    return {"languages": [x.value for x in Language], "year": date.today().year, "voice_transcription": speech.available(), "voice_in_browser": get_settings().voice_in_browser, "reads_papers": engine.available()}
