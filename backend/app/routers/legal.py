"""Legal dashboard API: a separate workspace with its own access rules.

Lawyers see only referrals assigned to them. Nothing here sends anything outside Azad Ledger Agent.
"""
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, storage
from .. import serialize as z
from ..agents import legal as legal_agent
from ..agents.base import Ctx
from ..agents.casefile import BANNER as FILE_BANNER
from ..agents.casefile import case_document
from ..agents.documents import BANNER, compile_brief, complaint_text
from ..agents.monitoring import active_assignment, record_meaningful_action
from ..agents.quality import check_text
from ..clock import now, today
from ..db import get_db
from ..enums import (ActorKind, CaseStatus, ConsentScope, DraftKind, DraftStatus, EscalationStatus, FilingStatus, KbStatus, LawyerAction, RecipientType, ReferralStatus, ReviewStatus, ReviewType, Severity)
from ..legal import retriever
from ..llm.client import LLMClient
from ..models import (Case, CourtFilingRecord, EscalationRecord, EvidenceDocument, HumanReview, LawyerActionLog, LawyerAssignment, LegalDocument, LegalDraft, LegalFollowup, LegalReference, LegalReferral, LegalReview, User)
from ..security import current_user, rate_limit, require
from ..services import followups
from ..services import lawyers as roll
from ..services.core import consent, get_setting, notify, set_status, users_in_role, users_with
from ..services.word import to_docx
from .cases import get_case
from .worker import record_consent

router = APIRouter(prefix="/api", tags=["Legal dashboard"])
DB = Depends(get_db)
A, RS = LawyerAction, ReferralStatus
COURTS = {RecipientType.LABOUR_COURT, RecipientType.MAGISTRATE, RecipientType.SESSIONS_COURT, RecipientType.HIGH_COURT}


def get_ref(db: Session, ref_id: uuid.UUID, user: User) -> LegalReferral:
    r = db.get(LegalReferral, ref_id)
    if not r or r.case.deleted_at or not (user.can("referral.read_all") or r.current_lawyer_id == user.id):
        raise HTTPException(404, "Referral not found.")
    return r


def acting(db: Session, ref_id: uuid.UUID, user: User) -> LegalReferral:
    """The person must be the assigned lawyer, or a legal coordinator."""
    r = get_ref(db, ref_id, user)
    if r.closed_at:
        raise HTTPException(409, "This referral is closed.")
    if not ((user.can("legal.act") and r.current_lawyer_id == user.id) or user.can("referral.assign")):
        raise HTTPException(403, "Only the assigned lawyer or a legal coordinator can do this.")
    if not consent(db, r.case_id, ConsentScope.SHARE_WITH_LEGAL_TEAM):
        raise HTTPException(409, "The worker has withdrawn consent for legal sharing. Speak to the caseworker.")
    return r


def log_action(db: Session, r: LegalReferral, user: User, action: LawyerAction, details: str, *, meaningful: bool = True, at: datetime | None = None) -> None:
    at = at or now()
    is_lawyer = user.id == r.current_lawyer_id
    db.add(LawyerActionLog(referral_id=r.id, actor_id=user.id, action=action, is_meaningful=meaningful and is_lawyer, details=details, at=at))
    if meaningful and is_lawyer:
        if r.acknowledged_at is None:  # any real action also counts as acknowledgement
            r.acknowledged_at = at
            asg = active_assignment(db, r)
            if asg:
                asg.acknowledged_at = at
        record_meaningful_action(db, r, at)
        if r.status in (RS.OVERDUE, RS.ESCALATION_RECOMMENDED, RS.NEW_REFERRAL, RS.AWAITING_LAWYER_ACKNOWLEDGEMENT, RS.REASSIGNED):
            r.status = RS.UNDER_LEGAL_REVIEW


def finish(db: Session, user: User, r: LegalReferral, action: str, entity=None, **details) -> dict:
    audit.record(db, action, user=user, entity=entity or r, case_id=r.case_id, **details)
    db.commit()
    return {"ok": True, "status": r.status.value}


def lawyer_or_400(db: Session, lawyer_id: uuid.UUID) -> User:
    u = db.get(User, lawyer_id)
    if not u or not u.is_active or u.deleted_at or not u.can("legal.act"):
        raise HTTPException(400, "Choose an authorised lawyer.")
    if bad := roll.problem_with(roll.approved(db).get(u.id), today()):  # only lawyers whose licence a person has checked
        raise HTTPException(400, bad)
    return u


def assign_to(db: Session, r: LegalReferral, lawyer: User, by: User, at: datetime) -> None:
    db.add(LawyerAssignment(referral_id=r.id, lawyer_id=lawyer.id, assigned_by_id=by.id, assigned_at=at))
    r.current_lawyer_id, r.acknowledged_at, r.last_meaningful_action_at, r.overdue_since, r.escalation_level = lawyer.id, None, None, None, 0
    r.due_at = at + timedelta(days=r.sla_days)
    notify(db, lawyer, kind="REFERRAL_ASSIGNED", severity=Severity.URGENT if r.case.immediate_danger else Severity.INFO, title=f"New case for you: {r.case.reference}", body=f"Please accept it or ask for more information within {r.sla_days} days.",
           dedupe=f"ref:{r.id}:{at.isoformat()}", case_id=r.case_id, referral_id=r.id)


# ---------------------------------------------------------------- referral from operations


class Refer(BaseModel):
    lawyer_id: uuid.UUID | None = None
    note: str = Field(min_length=5, max_length=2000)


def create_referral(db: Session, case: Case, by: User, lawyer: User | None, note: str, at: datetime | None = None) -> LegalReferral:
    at = at or now()
    if case.status != CaseStatus.APPROVED_FOR_LEGAL_REFERRAL:
        raise HTTPException(409, "A person must review and approve this case before it can go to the legal team.")
    if not consent(db, case.id, ConsentScope.SHARE_WITH_LEGAL_TEAM):
        raise HTTPException(409, "The worker has not agreed to share the case with lawyers.")
    if db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.QUALITY_CHECK, HumanReview.status == ReviewStatus.PENDING)):
        raise HTTPException(409, "A quality check is still open on this case. Decide it first.")
    if db.scalar(select(LegalReferral).where(LegalReferral.case_id == case.id, LegalReferral.closed_at.is_(None))):
        raise HTTPException(409, "This case is already with the legal team.")
    share = bool(consent(db, case.id, ConsentScope.SHARE_IDENTITY_WITH_LAWYER))
    r = LegalReferral(case_id=case.id, referred_at=at, referred_by_id=by.id, share_identity=share, sla_days=get_setting(db, "lawyer_followup")["sla_days"], brief=compile_brief(Ctx(db=db, case=case, at=at), share_identity=share))
    r.case, r.referred_by = case, by
    r.due_at = at + timedelta(days=r.sla_days)
    db.add(r)
    db.flush()
    for d in db.scalars(select(LegalDraft).where(LegalDraft.case_id == case.id, LegalDraft.status == DraftStatus.DRAFT)):
        d.referral_id = r.id
    set_status(db, case, CaseStatus.REFERRED_TO_LEGAL, by.full_name, note)
    if lawyer:
        assign_to(db, r, lawyer, by, at)
        r.status = RS.AWAITING_LAWYER_ACKNOWLEDGEMENT
        followups.plan(db, case, "WITH_LAWYER", at.date())
    notify(db, users_with(db, "referral.assign"), kind="NEW_REFERRAL", title=f"New legal referral: {case.reference}", body="Assign a lawyer." if not lawyer else f"Assigned to {lawyer.full_name}.", dedupe=f"newref:{r.id}", case_id=case.id, referral_id=r.id)
    return r


@router.post("/cases/{case_id}/refer")
def refer(case_id: uuid.UUID, body: Refer, db: Session = DB, user: User = Depends(require("referral.create"))) -> dict:
    c = get_case(db, case_id)
    lawyer = lawyer_or_400(db, body.lawyer_id) if body.lawyer_id else None
    r = create_referral(db, c, user, lawyer, body.note)
    audit.record(db, "referral.created", user=user, entity=r, case_id=c.id, lawyer=lawyer.full_name if lawyer else None, identity_shared=r.share_identity)
    db.commit()
    return {"ok": True, "referral_id": str(r.id)}


@router.get("/legal/lawyers")
def lawyers(db: Session = DB, user: User = Depends(require("referral.create", "referral.assign"))) -> list[dict]:
    apps, load = roll.approved(db), roll.open_cases(db)
    return [roll.card(u, apps.get(u.id), load.get(u.id, 0), today()) for u in users_with(db, "legal.act")]


@router.get("/legal/overview")
def overview(db: Session = DB, user: User = Depends(require("referral.read_all", "case.read_assigned_legal"))) -> dict:
    stmt = select(LegalReferral).join(Case, Case.id == LegalReferral.case_id).where(Case.deleted_at.is_(None))
    if not user.can("referral.read_all"):
        stmt = stmt.where(LegalReferral.current_lawyer_id == user.id)
    at = now()
    items = z.rows(db, stmt.order_by(LegalReferral.referred_at.desc()), lambda r: z.referral_row(r, at))
    counts: dict[str, int] = {}
    for x in items:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    ids = [uuid.UUID(x["id"]) for x in items]
    ups = db.execute(select(LegalFollowup, LegalReferral).join(LegalReferral, LegalReferral.id == LegalFollowup.referral_id).where(LegalFollowup.referral_id.in_(ids), LegalFollowup.completed_at.is_(None)).order_by(LegalFollowup.due_on).limit(20)).all()
    waiting = db.scalars(select(CourtFilingRecord).where(CourtFilingRecord.referral_id.in_(ids), CourtFilingRecord.status == FilingStatus.PROPOSED)).all()
    return {"items": items, "counts": counts, "overdue": sum(1 for x in items if x["overdue_since"]), "unassigned": sum(1 for x in items if not x["lawyer"]), "open": sum(1 for x in items if not x["closed_at"]),
            "follow_ups": [{"id": str(f.id), "referral_id": str(r.id), "reference": r.case.reference, "due_on": z.iso(f.due_on), "purpose": f.purpose, "late": f.due_on < at.date()} for f, r in ups], "filings_waiting": len(waiting)}


@router.get("/legal/referrals/{ref_id}")
def referral(ref_id: uuid.UUID, db: Session = DB, user: User = Depends(require("referral.read_all", "case.read_assigned_legal"))) -> dict:
    r = get_ref(db, ref_id, user)
    allowed = bool(consent(db, r.case_id, ConsentScope.SHARE_WITH_LEGAL_TEAM))
    if user.id == r.current_lawyer_id:
        db.add(LawyerActionLog(referral_id=r.id, actor_id=user.id, action=A.VIEWED, is_meaningful=False, details="Opened the case.", at=now()))  # looking is logged, but does not stop the follow-up clock
    audit.record(db, "referral.viewed", user=user, entity=r, case_id=r.case_id)
    db.commit()
    s = select
    contact = None
    if r.share_identity and allowed and (user.id == r.current_lawyer_id or user.can("referral.assign")):
        contact = {"phone": r.case.worker.phone, "safe_contact": r.case.worker.safe_contact}
    comp = r.case.complaint
    return {**z.referral_row(r, now()), "consent_active": allowed, "brief": r.brief if allowed else None, "contact": contact, "referred_by": z.user(r.referred_by),
            "statement": {"language": comp.language.value, "original": comp.original_statement, "translation": comp.translation_en, "translation_status": comp.translation_status} if allowed else None,
            "evidence": z.rows(db, s(EvidenceDocument).where(EvidenceDocument.case_id == r.case_id, EvidenceDocument.approved_for_legal, EvidenceDocument.deleted_at.is_(None)), z.evidence) if allowed else [],
            "drafts": z.rows(db, s(LegalDraft).where(LegalDraft.case_id == r.case_id).order_by(LegalDraft.created_at.desc(), LegalDraft.version.desc()), z.draft) if allowed else [],
            "actions": z.rows(db, s(LawyerActionLog).where(LawyerActionLog.referral_id == r.id).order_by(LawyerActionLog.at.desc()), lambda x: {"id": str(x.id), "at": z.iso(x.at), "by": z.user(x.actor), "action": x.action.value, "details": x.details, "meaningful": x.is_meaningful}),
            "reviews": z.rows(db, s(LegalReview).where(LegalReview.referral_id == r.id).order_by(LegalReview.at.desc()), lambda x: {"id": str(x.id), "at": z.iso(x.at), "by": z.user(x.lawyer), "type": x.review_type, "conclusion": x.conclusion}),
            "follow_ups": z.rows(db, s(LegalFollowup).where(LegalFollowup.referral_id == r.id).order_by(LegalFollowup.due_on), lambda x: {"id": str(x.id), "due_on": z.iso(x.due_on), "purpose": x.purpose, "completed_at": z.iso(x.completed_at)}),
            "documents": z.rows(db, s(LegalDocument).where(LegalDocument.referral_id == r.id, LegalDocument.deleted_at.is_(None)).order_by(LegalDocument.created_at.desc()),
                                lambda x: {"id": str(x.id), "title": x.title, "kind": x.kind, "mime": x.mime_type, "size": x.size_bytes, "at": z.iso(x.created_at)}),
            "assignments": z.rows(db, s(LawyerAssignment).where(LawyerAssignment.referral_id == r.id).order_by(LawyerAssignment.assigned_at.desc()),
                                  lambda x: {"lawyer": z.user(x.lawyer), "assigned_at": z.iso(x.assigned_at), "acknowledged_at": z.iso(x.acknowledged_at), "ended_at": z.iso(x.ended_at), "end_reason": x.end_reason}),
            "escalations": z.rows(db, s(EscalationRecord).where(EscalationRecord.referral_id == r.id).order_by(EscalationRecord.raised_at.desc()), z.escalation),
            "filings": z.rows(db, s(CourtFilingRecord).where(CourtFilingRecord.referral_id == r.id).order_by(CourtFilingRecord.created_at.desc()), z.filing), "closure_note": r.closure_note}


@router.get("/legal/referrals/{ref_id}/evidence/{evidence_id}")
def legal_evidence(ref_id: uuid.UUID, evidence_id: uuid.UUID, db: Session = DB, user: User = Depends(require("referral.read_all", "case.read_assigned_legal"))) -> Response:
    r = get_ref(db, ref_id, user)
    ev = db.get(EvidenceDocument, evidence_id)
    if not ev or ev.case_id != r.case_id or not ev.approved_for_legal or not consent(db, r.case_id, ConsentScope.SHARE_WITH_LEGAL_TEAM):
        raise HTTPException(404, "This file is not shared with the legal team.")
    audit.record(db, "evidence.opened_by_legal", user=user, entity=ev, case_id=r.case_id)
    db.commit()
    return Response(storage.load(ev.storage_key, ev.sha256), media_type=ev.mime_type, headers={"Content-Disposition": f"inline; filename=evidence-{str(ev.id)[:8]}", "Cache-Control": "no-store"})


# ---------------------------------------------------------------- lawyer actions


class ActionIn(BaseModel):
    action: Literal["ACCEPT", "REQUEST_INFORMATION", "NOTE", "ADVICE", "COMPLETE_ACTION", "RECOMMEND_PROCEEDINGS", "REFER_TO_PROFESSIONAL"]
    details: str = Field(min_length=3, max_length=8000)


ACTIONS = {"ACCEPT": (A.ACCEPTED, RS.UNDER_LEGAL_REVIEW), "REQUEST_INFORMATION": (A.INFORMATION_REQUESTED, RS.ADDITIONAL_INFORMATION_REQUIRED), "NOTE": (A.NOTE_ADDED, None), "ADVICE": (A.ADVICE_RECORDED, None),
           "COMPLETE_ACTION": (A.ACTION_COMPLETED, None), "RECOMMEND_PROCEEDINGS": (A.PROCEEDINGS_RECOMMENDED, None), "REFER_TO_PROFESSIONAL": (A.REFERRED_TO_PROFESSIONAL, None)}


@router.post("/legal/referrals/{ref_id}/actions")
def act(ref_id: uuid.UUID, body: ActionIn, db: Session = DB, user: User = Depends(current_user)) -> dict:
    r = acting(db, ref_id, user)
    if body.action == "ACCEPT" and user.id != r.current_lawyer_id:
        raise HTTPException(403, "Only the assigned lawyer can accept the case.")
    if body.action in ("ADVICE", "RECOMMEND_PROCEEDINGS") and not user.can("legal.act"):
        raise HTTPException(403, "Only a lawyer can record legal advice or recommend proceedings.")
    code, status = ACTIONS[body.action]
    log_action(db, r, user, code, body.details)
    if status:
        r.status = status
    if body.action in ("ADVICE", "RECOMMEND_PROCEEDINGS"):
        db.add(LegalReview(referral_id=r.id, lawyer_id=user.id, review_type=body.action, conclusion=body.details))
    if body.action == "REQUEST_INFORMATION":
        who = [r.case.assigned_to] if r.case.assigned_to else users_in_role(db, "NGO_SUPERVISOR")
        notify(db, who, kind="LAWYER_NEEDS_INFORMATION", severity=Severity.WARNING, title=f"The lawyer needs more information: {r.case.reference}", body=body.details[:300], dedupe=f"info:{r.id}:{now().isoformat()}", case_id=r.case_id, referral_id=r.id)
    if body.action in ("RECOMMEND_PROCEEDINGS", "REFER_TO_PROFESSIONAL"):
        notify(db, users_with(db, "referral.assign"), kind=body.action, title=f"Lawyer recommendation: {r.case.reference}", body=body.details[:300], dedupe=f"rec:{r.id}:{now().isoformat()}", case_id=r.case_id, referral_id=r.id)
    return finish(db, user, r, f"lawyer.{body.action.lower()}")


class StatusIn(BaseModel):
    status: Literal["UNDER_LEGAL_REVIEW", "ADDITIONAL_INFORMATION_REQUIRED", "DRAFTING_IN_PROGRESS", "READY_FOR_HUMAN_APPROVAL", "FOLLOW_UP_REQUIRED", "RESOLVED"]
    note: str = Field(min_length=3, max_length=2000)


@router.post("/legal/referrals/{ref_id}/status")
def set_ref_status(ref_id: uuid.UUID, body: StatusIn, db: Session = DB, user: User = Depends(current_user)) -> dict:
    """'Submitted' and 'Court proceedings' are not in this list: only a confirmed filing can set them."""
    r = acting(db, ref_id, user)
    log_action(db, r, user, A.STATUS_CHANGED, f"{body.status.replace('_', ' ').capitalize()}: {body.note}")
    r.status = RS(body.status)
    return finish(db, user, r, "referral.status_changed", status=body.status)


class CloseIn(BaseModel):
    note: str = Field(min_length=10, max_length=4000)


@router.post("/legal/referrals/{ref_id}/close")
def close_ref(ref_id: uuid.UUID, body: CloseIn, db: Session = DB, user: User = Depends(require("referral.assign"))) -> dict:
    r = get_ref(db, ref_id, user)
    if r.closed_at:
        raise HTTPException(409, "Already closed.")
    r.status, r.closed_at, r.closure_note, r.overdue_since, r.escalation_level = RS.CLOSED, now(), body.note, None, 0
    set_status(db, r.case, CaseStatus.IN_REHABILITATION, user.full_name, "Legal work finished. Support continues.")
    log_action(db, r, user, A.STATUS_CHANGED, f"Closed: {body.note}", meaningful=False)
    return finish(db, user, r, "referral.closed")


class FollowUpIn(BaseModel):
    due_on: date
    purpose: str = Field(min_length=3, max_length=500)


@router.post("/legal/referrals/{ref_id}/follow-ups")
def add_follow_up(ref_id: uuid.UUID, body: FollowUpIn, db: Session = DB, user: User = Depends(current_user)) -> dict:
    r = acting(db, ref_id, user)
    f = LegalFollowup(referral_id=r.id, due_on=body.due_on, purpose=body.purpose, created_by_id=user.id)
    db.add(f)
    db.flush()
    log_action(db, r, user, A.FOLLOW_UP_SET, f"{body.due_on:%d %b %Y}: {body.purpose}")
    return finish(db, user, r, "followup.added", f)


@router.post("/legal/follow-ups/{fid}/complete")
def complete_follow_up(fid: uuid.UUID, db: Session = DB, user: User = Depends(current_user)) -> dict:
    f = db.get(LegalFollowup, fid)
    if not f:
        raise HTTPException(404, "Follow-up not found.")
    r = acting(db, f.referral_id, user)
    f.completed_at = now()
    if r.status == RS.FOLLOW_UP_REQUIRED:
        r.status = RS.UNDER_LEGAL_REVIEW
    log_action(db, r, user, A.ACTION_COMPLETED, f"Follow-up done: {f.purpose}")
    return finish(db, user, r, "followup.completed", f)


@router.post("/legal/referrals/{ref_id}/documents")
def upload_document(ref_id: uuid.UUID, file: UploadFile = File(), title: str = Form(min_length=2, max_length=200), kind: str = Form("LEGAL_DOCUMENT", max_length=60), db: Session = DB, user: User = Depends(current_user)) -> dict:
    r = acting(db, ref_id, user)
    data, mime = storage.read_upload(file, storage.DOCS | storage.IMAGE)
    key, digest = storage.save(data)
    d = LegalDocument(referral_id=r.id, title=title, kind=kind, storage_key=key, mime_type=mime, size_bytes=len(data), sha256=digest, uploaded_by_id=user.id)
    db.add(d)
    db.flush()
    log_action(db, r, user, A.DOCUMENT_UPLOADED, title)
    return finish(db, user, r, "legal_document.uploaded", d)


@router.get("/legal/documents/{doc_id}")
def get_document(doc_id: uuid.UUID, db: Session = DB, user: User = Depends(current_user)) -> Response:
    d = db.get(LegalDocument, doc_id)
    if not d or d.deleted_at:
        raise HTTPException(404, "Document not found.")
    get_ref(db, d.referral_id, user)
    return Response(storage.load(d.storage_key, d.sha256), media_type=d.mime_type, headers={"Content-Disposition": f"inline; filename=document-{str(d.id)[:8]}", "Cache-Control": "no-store"})


# ---------------------------------------------------------------- brief and drafts


@router.post("/legal/referrals/{ref_id}/refresh-brief")
def refresh_brief(ref_id: uuid.UUID, db: Session = DB, user: User = Depends(current_user)) -> dict:
    r = acting(db, ref_id, user)
    r.share_identity = bool(consent(db, r.case_id, ConsentScope.SHARE_IDENTITY_WITH_LAWYER))
    r.brief = compile_brief(Ctx(db=db, case=r.case), share_identity=r.share_identity)
    return finish(db, user, r, "brief.refreshed")


class DraftIn(BaseModel):
    kind: DraftKind = DraftKind.LEGAL_COMPLAINT
    title: str = Field(min_length=3, max_length=200)
    body: str | None = Field(default=None, max_length=100_000)
    parent_id: uuid.UUID | None = None


@router.post("/legal/referrals/{ref_id}/drafts")
def save_draft(ref_id: uuid.UUID, body: DraftIn, db: Session = DB, user: User = Depends(current_user)) -> dict:
    """New draft or a new version. Old versions are kept."""
    r = acting(db, ref_id, user)
    if body.kind == DraftKind.PETITION_FOR_LAWYER_REVIEW and not user.can("legal.act"):
        raise HTTPException(403, "Only a lawyer can start a petition draft.")
    parent = db.get(LegalDraft, body.parent_id) if body.parent_id else None
    if body.parent_id and (not parent or parent.case_id != r.case_id):
        raise HTTPException(404, "Draft not found.")
    if parent and parent.status == DraftStatus.DRAFT:
        parent.status = DraftStatus.SUPERSEDED
    text = body.body or complaint_text(r.brief)
    d = LegalDraft(case_id=r.case_id, referral_id=r.id, kind=parent.kind if parent else body.kind, title=body.title, body=text, version=(parent.version + 1) if parent else 1, parent_id=parent.id if parent else None,
                   citations=sorted({m[0] for m in retriever.CITATION.finditer(text)}), quality_findings=check_text(db, r.case, text, share_identity=r.share_identity, ai_written=False), created_by_kind=ActorKind.STAFF, created_by_id=user.id)
    db.add(d)
    db.flush()
    log_action(db, r, user, A.DRAFT_REVISED if parent else A.DRAFT_CREATED, f"{d.title} (version {d.version})")
    if r.status in (RS.UNDER_LEGAL_REVIEW, RS.ADDITIONAL_INFORMATION_REQUIRED, RS.FOLLOW_UP_REQUIRED):
        r.status = RS.DRAFTING_IN_PROGRESS
    return {**finish(db, user, r, "draft.saved", d, version=d.version), "draft": z.draft(d)}


@router.post("/legal/referrals/{ref_id}/case-file")
def make_case_file(ref_id: uuid.UUID, db: Session = DB, user: User = Depends(current_user)) -> dict:
    """The full legal document, laid out as a lawyer would: parties, facts, past record, account, liabilities, differences, grounds, evidence, requests."""
    r = acting(db, ref_id, user)
    share = bool(consent(db, r.case_id, ConsentScope.SHARE_IDENTITY_WITH_LAWYER))
    text = case_document(db, r.case, r, now(), share_identity=share)
    old = list(db.scalars(select(LegalDraft).where(LegalDraft.case_id == r.case_id, LegalDraft.kind == DraftKind.FULL_CASE_FILE).order_by(LegalDraft.version)))
    for x in old:
        if x.status == DraftStatus.DRAFT:
            x.status = DraftStatus.SUPERSEDED
    d = LegalDraft(case_id=r.case_id, referral_id=r.id, kind=DraftKind.FULL_CASE_FILE, title=f"Case file and draft complaint, {r.case.reference}", body=text, version=old[-1].version + 1 if old else 1, parent_id=old[-1].id if old else None,
                   citations=sorted({m[0] for m in retriever.CITATION.finditer(text)}), quality_findings=check_text(db, r.case, text, share_identity=share, ai_written=False), created_by_kind=ActorKind.STAFF, created_by_id=user.id)
    db.add(d)
    db.flush()
    log_action(db, r, user, A.DRAFT_CREATED, f"{d.title} (version {d.version}), prepared from the case record")
    if r.status in (RS.UNDER_LEGAL_REVIEW, RS.ADDITIONAL_INFORMATION_REQUIRED, RS.FOLLOW_UP_REQUIRED):
        r.status = RS.DRAFTING_IN_PROGRESS
    return {**finish(db, user, r, "draft.case_file", d, version=d.version), "draft": z.draft(d)}


class Approve(BaseModel):
    comment: str = Field(min_length=5, max_length=2000)
    checked_flags: bool = False


@router.post("/legal/drafts/{draft_id}/approve")
def approve_draft(draft_id: uuid.UUID, body: Approve, db: Session = DB, user: User = Depends(require("legal.act"))) -> dict:
    d = db.get(LegalDraft, draft_id)
    if not d or not d.referral_id:
        raise HTTPException(404, "Draft not found.")
    r = acting(db, d.referral_id, user)
    if d.status != DraftStatus.DRAFT:
        raise HTTPException(409, "Only an open draft can be approved.")
    findings = check_text(db, r.case, d.body, share_identity=r.share_identity, ai_written=False)
    d.quality_findings = findings
    private = [f["message"] for f in findings if f["check"] == "Private information"]
    if private:
        db.commit()
        raise HTTPException(409, "Remove private information first: " + " ".join(private))
    if any(f["level"] == "BLOCK" for f in findings) and not body.checked_flags:
        db.commit()
        raise HTTPException(409, "The quality check raised problems. Read them, then confirm that you have checked each one.")
    d.status, d.approved_by_id, d.approved_at, d.approval_comment = DraftStatus.APPROVED, user.id, now(), body.comment
    log_action(db, r, user, A.DRAFT_APPROVED, f"{d.title} (version {d.version}): {body.comment}")
    r.status = RS.READY_FOR_HUMAN_APPROVAL
    return finish(db, user, r, "draft.approved", d, flags_confirmed=body.checked_flags)


@router.get("/legal/drafts/{draft_id}/docx")
def draft_docx(draft_id: uuid.UUID, db: Session = DB, user: User = Depends(current_user)) -> Response:
    d = db.get(LegalDraft, draft_id)
    if not d or not d.referral_id:
        raise HTTPException(404, "Draft not found.")
    r = get_ref(db, d.referral_id, user)
    audit.record(db, "draft.downloaded", user=user, entity=d, case_id=r.case_id)
    db.commit()
    header = f"Approved by {d.approved_by.full_name}. Not proof of filing." if d.status == DraftStatus.APPROVED and d.approved_by else FILE_BANNER if d.kind == DraftKind.FULL_CASE_FILE else BANNER
    data = to_docx(d.title, d.body, header)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="draft-{r.case.reference}-v{d.version}.docx"', "Cache-Control": "no-store"})


# ---------------------------------------------------------------- reassignment and escalation


class Reassign(BaseModel):
    lawyer_id: uuid.UUID
    reason: str = Field(min_length=5, max_length=1000)


@router.post("/legal/referrals/{ref_id}/assign")
def reassign(ref_id: uuid.UUID, body: Reassign, db: Session = DB, user: User = Depends(require("referral.assign"))) -> dict:
    r = acting(db, ref_id, user)
    lawyer = lawyer_or_400(db, body.lawyer_id)
    if lawyer.id == r.current_lawyer_id:
        raise HTTPException(400, "This lawyer already has the case.")
    old, at = active_assignment(db, r), now()
    if old:
        old.ended_at, old.end_reason = at, body.reason
        notify(db, old.lawyer, kind="REFERRAL_MOVED", title=f"Case {r.case.reference} has moved to another lawyer", body="You no longer have access to it.", dedupe=f"moved:{old.id}")
        db.flush()
    for esc in db.scalars(select(EscalationRecord).where(EscalationRecord.referral_id == r.id, EscalationRecord.status == EscalationStatus.RECOMMENDED)):
        esc.status, esc.chosen_pathway, esc.decided_by_id, esc.decided_at, esc.decision_note = EscalationStatus.ACTIONED, "REASSIGN_LAWYER", user.id, at, body.reason
    assign_to(db, r, lawyer, user, at)
    r.status = RS.REASSIGNED if old else RS.AWAITING_LAWYER_ACKNOWLEDGEMENT
    log_action(db, r, user, A.STATUS_CHANGED, f"Assigned to {lawyer.full_name}: {body.reason}", meaningful=False)
    return finish(db, user, r, "referral.assigned", to=lawyer.full_name, previous=old.lawyer.full_name if old else None)


class EscalationDecision(BaseModel):
    decision: Literal["APPROVED", "DECLINED"]
    pathway: str | None = Field(default=None, max_length=60)
    note: str = Field(min_length=5, max_length=2000)


@router.post("/legal/escalations/{esc_id}/decide")
def decide_escalation(esc_id: uuid.UUID, body: EscalationDecision, db: Session = DB, user: User = Depends(require("referral.assign"))) -> dict:
    x = db.get(EscalationRecord, esc_id)
    if not x:
        raise HTTPException(404, "Escalation not found.")
    r = get_ref(db, x.referral_id, user)
    if x.status != EscalationStatus.RECOMMENDED:
        raise HTTPException(409, "This recommendation has already been decided.")
    if body.decision == "APPROVED" and body.pathway not in {p["code"] for p in x.recommendations}:
        raise HTTPException(400, "Choose one of the recommended routes.")
    x.status, x.chosen_pathway, x.decided_by_id, x.decided_at, x.decision_note = EscalationStatus(body.decision), body.pathway, user.id, now(), body.note
    # Approving a route only starts work on it. Anything sent outside still needs a lawyer's draft, consent and a filing approval.
    log_action(db, r, user, A.STATUS_CHANGED, f"Escalation {body.decision.lower()}: {body.pathway or 'none'}. {body.note}", meaningful=False)
    return finish(db, user, r, "escalation.decided", x, decision=body.decision, pathway=body.pathway)


# ---------------------------------------------------------------- external submission: proposal -> consent -> approval -> confirmation


class Determinations(BaseModel):
    remedy_available: str = Field(min_length=10, max_length=2000)
    other_remedies: str = Field(min_length=10, max_length=2000)
    jurisdiction: str = Field(min_length=5, max_length=1000)
    procedure: str = Field(min_length=5, max_length=1000)
    recipient_is_appropriate: str = Field(min_length=5, max_length=1000)


class Propose(BaseModel):
    draft_id: uuid.UUID
    recipient_type: RecipientType
    recipient_name: str = Field(min_length=3, max_length=200)
    procedure_type: str = Field(min_length=3, max_length=120)
    determinations: Determinations


@router.post("/legal/referrals/{ref_id}/filings")
def propose(ref_id: uuid.UUID, body: Propose, db: Session = DB, user: User = Depends(require("legal.act"))) -> dict:
    r = acting(db, ref_id, user)
    d = db.get(LegalDraft, body.draft_id)
    if not d or d.referral_id != r.id or d.status != DraftStatus.APPROVED:
        raise HTTPException(409, "Only a draft approved by a lawyer can be proposed for submission.")
    f = CourtFilingRecord(referral_id=r.id, draft_id=d.id, recipient_type=body.recipient_type, recipient_name=body.recipient_name, procedure_type=body.procedure_type, determinations=body.determinations.model_dump(), proposed_by_id=user.id)
    db.add(f)
    db.flush()
    log_action(db, r, user, A.FILING_PROPOSED, f"{body.procedure_type} to {body.recipient_name}")
    r.status = RS.READY_FOR_HUMAN_APPROVAL
    db.add(HumanReview(case_id=r.case_id, review_type=ReviewType.EXTERNAL_SUBMISSION, title=f"Approve sending the case to {body.recipient_name}?", reason="Needs the worker's consent and a legal coordinator's approval.", requested_by=user.full_name,
                       context={"filing_id": str(f.id), "referral_id": str(r.id)}))
    notify(db, users_with(db, "filing.approve"), kind="FILING_PROPOSED", severity=Severity.WARNING, title=f"Approval needed: {r.case.reference}", body=f"Proposed: {body.procedure_type} to {body.recipient_name}. Check the worker's consent first.", dedupe=f"filing:{f.id}",
           case_id=r.case_id, referral_id=r.id)
    return {**finish(db, user, r, "filing.proposed", f, recipient=body.recipient_type.value), "filing_id": str(f.id)}


def get_filing(db: Session, fid: uuid.UUID, user: User) -> tuple[CourtFilingRecord, LegalReferral]:
    f = db.get(CourtFilingRecord, fid)
    if not f:
        raise HTTPException(404, "Filing not found.")
    return f, get_ref(db, f.referral_id, user)


class ConsentIn(BaseModel):
    granted: bool
    method: Literal["IN_PERSON", "PHONE"]
    explained: Literal[True]
    note: str = Field(min_length=5, max_length=500)


@router.post("/legal/filings/{fid}/consent")
def filing_consent(fid: uuid.UUID, body: ConsentIn, db: Session = DB, user: User = Depends(require("legal.act", "referral.assign"))) -> dict:
    f, r = get_filing(db, fid, user)
    if f.status != FilingStatus.PROPOSED:
        raise HTTPException(409, "This proposal is no longer open.")
    record_consent(db, r.case, ConsentScope.EXTERNAL_SUBMISSION, body.granted, method=body.method, purpose=f"Send the case to: {f.recipient_name} ({f.procedure_type}). {body.note}", user=user, filing=f)
    return finish(db, user, r, "filing.consent_recorded", f, granted=body.granted)


class FilingDecision(BaseModel):
    decision: Literal["APPROVED", "DECLINED"]
    comment: str = Field(min_length=5, max_length=2000)


def _live_consent(db: Session, f: CourtFilingRecord) -> bool:
    from ..models import ConsentRecord

    c = db.get(ConsentRecord, f.consent_id) if f.consent_id else None
    return bool(c and c.granted and c.withdrawn_at is None)


@router.post("/legal/filings/{fid}/decide")
def decide_filing(fid: uuid.UUID, body: FilingDecision, db: Session = DB, user: User = Depends(require("filing.approve"))) -> dict:
    f, r = get_filing(db, fid, user)
    if f.status != FilingStatus.PROPOSED:
        raise HTTPException(409, "This proposal has already been decided.")
    if f.proposed_by_id == user.id:
        raise HTTPException(403, "Someone other than the proposer must approve.")
    if body.decision == "APPROVED":
        if not _live_consent(db, f):
            raise HTTPException(409, "The worker has not agreed to this submission yet.")
        f.status, f.approved_by_id, f.approved_at = FilingStatus.APPROVED_FOR_SUBMISSION, user.id, now()
    else:
        f.status = FilingStatus.DECLINED
        r.status = RS.UNDER_LEGAL_REVIEW
    f.approval_comment = body.comment
    for rv in db.scalars(select(HumanReview).where(HumanReview.case_id == r.case_id, HumanReview.review_type == ReviewType.EXTERNAL_SUBMISSION, HumanReview.status == ReviewStatus.PENDING)):
        if rv.context.get("filing_id") == str(f.id):
            rv.status, rv.decided_by_id, rv.decided_at, rv.comment = ReviewStatus.APPROVED if body.decision == "APPROVED" else ReviewStatus.REJECTED, user.id, now(), body.comment
    log_action(db, r, user, A.FILING_APPROVED if body.decision == "APPROVED" else A.STATUS_CHANGED, f"{body.decision.capitalize()}: {f.procedure_type} to {f.recipient_name}. {body.comment}", meaningful=False)
    return finish(db, user, r, "filing.decided", f, decision=body.decision)


class Confirm(BaseModel):
    filed_on: date
    filing_number: str | None = Field(default=None, max_length=120)
    i_confirm_it_was_actually_filed: Literal[True]


@router.post("/legal/filings/{fid}/confirm")
def confirm_filing(fid: uuid.UUID, body: Confirm, db: Session = DB, user: User = Depends(require("legal.act", "filing.approve"))) -> dict:
    """The only way a case can be labelled as submitted or in court: a named person confirms they filed it."""
    f, r = get_filing(db, fid, user)
    if f.status != FilingStatus.APPROVED_FOR_SUBMISSION:
        raise HTTPException(409, "This submission has not been approved.")
    if not _live_consent(db, f):
        raise HTTPException(409, "The worker has withdrawn consent.")
    if body.filed_on > now().date() + timedelta(days=1):
        raise HTTPException(400, "The filing date cannot be in the future.")
    f.status, f.confirmed_by_id, f.confirmed_at, f.filed_on, f.filing_number = FilingStatus.CONFIRMED_SUBMITTED, user.id, now(), body.filed_on, body.filing_number
    log_action(db, r, user, A.FILING_CONFIRMED, f"{f.procedure_type} to {f.recipient_name} on {body.filed_on:%d %b %Y}" + (f", number {body.filing_number}" if body.filing_number else ""))
    r.status = RS.COURT_PROCEEDINGS if f.recipient_type in COURTS else RS.SUBMITTED_TO_COMPETENT_AUTHORITY
    followups.plan(db, r.case, "FILED", body.filed_on)
    return finish(db, user, r, "filing.confirmed", f)


# ---------------------------------------------------------------- knowledge base


@router.get("/kb")
def kb_list(q: str | None = None, act: str | None = None, db: Session = DB, user: User = Depends(require("kb.read"))) -> dict:
    if q:
        rows = [x for x, _ in retriever.search(db, q, limit=20, include_not_citable=True)]
    else:
        rows = list(db.scalars(select(LegalReference)))
        rows.sort(key=lambda x: (x.act_name, [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", x.section)]))
    rows = [x for x in rows if not act or x.act_code == act]
    acts = db.execute(select(LegalReference.act_code, LegalReference.act_name, func.count()).group_by(LegalReference.act_code, LegalReference.act_name).order_by(LegalReference.act_name)).all()
    return {"items": [legal_agent.as_dict(x) for x in rows], "acts": [{"code": a, "name": n, "count": c} for a, n, c in acts]}


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@router.post("/kb/ask", dependencies=[Depends(rate_limit("kb", 60, 300))])
def kb_ask(body: Ask, db: Session = DB, user: User = Depends(require("kb.read"))) -> dict:
    return legal_agent.answer_question(db, body.question, LLMClient())


class KbCheck(BaseModel):
    status: KbStatus
    note: str = Field(min_length=10, max_length=1000)


@router.post("/kb/{ref_id}/check")
def kb_check(ref_id: uuid.UUID, body: KbCheck, db: Session = DB, user: User = Depends(require("kb.manage"))) -> dict:
    x = db.get(LegalReference, ref_id)
    if not x:
        raise HTTPException(404, "Record not found.")
    x.status, x.status_note, x.last_verified_on = body.status, f"{body.note} ({user.full_name}, {now():%d %b %Y})", now().date()
    audit.record(db, "kb.checked", user=user, entity=x, status=body.status.value)
    db.commit()
    return {"ok": True}


