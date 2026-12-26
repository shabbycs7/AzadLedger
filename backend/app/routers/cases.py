"""Operations dashboard API."""
import io
import uuid
import zipfile
from datetime import date as Date
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import audit, storage
from .. import serialize as z
from ..agents import evidence as evidence_agent
from ..agents import orchestrator
from ..agents.casefile import BANNER as FILE_BANNER
from ..agents.casefile import case_document
from ..agents.claims import human_decision
from ..agents.compare import TOPICS, seven_sources
from ..agents.legal import legal_overview
from ..agents.summary import as_text, complaint_summary
from ..clock import now, today
from ..db import SessionLocal, get_db
from ..enums import (ActorKind, CaseStatus, ClaimCategory, ClaimStatus, ConflictStatus, ConsentScope, DataSource, DatePrecision, EventVerification, EvidenceKind, EvidenceStatus, IdentityStatus, PriorityLevel, RecordKind, ReviewState,
                     ReviewStatus, ReviewType, SourceRelation, SourceType, TaskStatus, TxnKind, RehabCategory)
from ..models import (AgentExecution, AgentMessage, AuditLog, Case, CaseNote, CaseRecord, Claim, DebtRecord, DebtTransaction, EmploymentTimelineEvent, EvidenceConflict, EvidenceDocument, FinancialAnalysis, HumanReview, LegalDocument, LegalReferral, OcrExtraction,
                      PriorityAssessment, RehabilitationPlan, RehabilitationTask, SafetyAlert, User, WageRecord, WitnessStatement, WorkflowRun)
from ..security import require
from ..services import followups, lawyers
from ..services.core import get_setting, notify, rs, set_status, users_with
from ..services.questions import QUESTIONS, STEP_OF, option_label
from ..services.word import to_docx
from .worker import record_consent, store_upload

router = APIRouter(prefix="/api", tags=["Operations dashboard"])
READ, WRITE = Depends(require("case.read")), Depends(require("case.write"))
DB = Depends(get_db)


def get_case(db: Session, case_id: uuid.UUID) -> Case:
    c = db.get(Case, case_id)
    if not c or c.deleted_at:
        raise HTTPException(404, "Case not found.")
    return c


def child(db: Session, model, row_id: uuid.UUID, case_id: uuid.UUID):
    row = db.get(model, row_id)
    if not row or row.case_id != case_id:
        raise HTTPException(404, "Not found in this case.")
    return row


def done(db: Session, user: User, action: str, case: Case, entity=None, *, refresh: bool = False, **details) -> dict:
    audit.record(db, action, user=user, entity=entity or case, case_id=case.id, **details)
    if refresh:
        db.flush()
        db.expire_all()
        orchestrator.refresh(db, case, user.full_name)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- overview and list


@router.get("/stats")
def stats(db: Session = DB, user: User = READ) -> dict:
    live = Case.deleted_at.is_(None)

    def count(*cond) -> int:
        return db.scalar(select(func.count()).select_from(Case).where(live, *cond)) or 0

    def group(col, *cond) -> dict:
        return {str(getattr(k, "value", k)): v for k, v in db.execute(select(col, func.count()).select_from(Case).where(live, *cond).group_by(col)) if k is not None}

    latest = select(FinancialAnalysis.case_id, FinancialAnalysis.has_discrepancy, FinancialAnalysis.results).join(Case, Case.id == FinancialAnalysis.case_id).where(live).distinct(FinancialAnalysis.case_id).order_by(
        FinancialAnalysis.case_id, FinancialAnalysis.created_at.desc())
    fins = db.execute(latest).all()
    gaps = [abs(Decimal(r.results["disputed"]["claimed_minus_calculated"])) for r in fins if r.results["disputed"]["claimed_minus_calculated"] not in (None, "0")]
    claims = {k.value: v for k, v in db.execute(select(Claim.status, func.count()).join(Case, Case.id == Claim.case_id).where(live).group_by(Claim.status))}
    waiting = db.scalar(select(func.count(func.distinct(Claim.case_id))).join(Case, Case.id == Claim.case_id).where(live, Claim.reviewed_by_id.is_(None), Case.status != CaseStatus.CLOSED)) or 0
    month = func.date_trunc("month", Case.submitted_at)
    ev = EmploymentTimelineEvent
    return {
        "total": count(), "open": count(Case.status != CaseStatus.CLOSED), "pending_review": count(Case.status == CaseStatus.AWAITING_HUMAN_REVIEW), "critical": count(Case.priority_level == PriorityLevel.CRITICAL, Case.status != CaseStatus.CLOSED),
        "high": count(Case.priority_level == PriorityLevel.HIGH, Case.status != CaseStatus.CLOSED), "awaiting_verification": waiting, "need_legal": count(Case.status == CaseStatus.APPROVED_FOR_LEGAL_REFERRAL),
        "with_lawyers": count(Case.status == CaseStatus.REFERRED_TO_LEGAL), "overdue_followups": db.scalar(select(func.count()).select_from(LegalReferral).where(LegalReferral.overdue_since.is_not(None))) or 0,
        "rehabilitation": db.scalar(select(func.count(func.distinct(RehabilitationPlan.case_id))).join(RehabilitationTask).join(Case, Case.id == RehabilitationPlan.case_id).where(
            live, Case.status != CaseStatus.CLOSED, RehabilitationTask.status.in_([TaskStatus.IN_PROGRESS, TaskStatus.WAITING_ON_SERVICE]))) or 0,
        "reviews_pending": db.scalar(select(func.count()).select_from(HumanReview).where(HumanReview.status == ReviewStatus.PENDING)) or 0,
        "start_dates_unconfirmed": db.scalar(select(func.count(func.distinct(ev.case_id))).where(ev.event_type == "WORK_STARTED", ev.reviewer_id.is_(None))) or 0,
        "debt": {"cases_with_records": sum(1 for r in fins if r.results["from_documents"]["rows"]), "cases_with_differences": sum(r.has_discrepancy for r in fins), "total_difference": str(sum(gaps, Decimal(0)))},
        "claims": claims, "by_status": group(Case.status), "by_priority": group(Case.priority_level, Case.status != CaseStatus.CLOSED), "by_district": group(Case.district), "by_work": group(Case.work_type),
        "by_month": [{"month": k.strftime("%Y-%m"), "count": v} for k, v in db.execute(select(month, func.count()).select_from(Case).where(live).group_by(month).order_by(month))],
    }


SORTS = {"newest": Case.submitted_at.desc(), "oldest": Case.submitted_at.asc(), "updated": Case.updated_at.desc(), "priority": Case.priority_score.desc().nulls_last()}


@router.get("/cases")
def list_cases(q: str | None = None, status: CaseStatus | None = None, priority: PriorityLevel | None = None, district: str | None = None, work_type: str | None = None, assigned: Literal["me", "nobody"] | None = None, danger: bool | None = None,
               sort: str = "newest", page: int = 1, size: int = 25, db: Session = DB, user: User = READ) -> dict:
    stmt = select(Case).where(Case.deleted_at.is_(None))
    if q:
        like = f"%{q.strip()}%"
        from ..models import Worker

        stmt = stmt.join(Worker, Worker.id == Case.worker_id).where(or_(Case.reference.ilike(like), Case.district.ilike(like), Worker.ledger_id.ilike(like), Worker.id.in_([i for i, a in db.execute(select(Worker.id, Worker.alias).where(Worker.alias.is_not(None))) if q.strip().lower() in a.lower()])))
    for col, val in ((Case.status, status), (Case.priority_level, priority), (Case.district, district), (Case.work_type, work_type), (Case.immediate_danger, danger)):
        if val is not None:
            stmt = stmt.where(col == val)
    if assigned:
        stmt = stmt.where(Case.assigned_to_id == user.id if assigned == "me" else Case.assigned_to_id.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    size, page = min(max(size, 1), 100), max(page, 1)
    order = [Case.immediate_danger.desc(), SORTS["priority"]] if sort == "priority" else [SORTS.get(sort, SORTS["newest"])]
    return {"total": total, "page": page, "size": size, "items": z.rows(db, stmt.order_by(*order, Case.id).offset((page - 1) * size).limit(size), z.case_row)}


def answers_in_english(structured: dict) -> list[dict]:
    """The structured case record: every question the worker answered, grouped by step."""
    out = []
    for q in QUESTIONS:
        v = structured.get(q.key)
        if q.key not in structured or not q.summary:
            continue
        text = "Does not know" if v in (None, "", []) else ", ".join(option_label(q, c, "en") for c in v) if isinstance(v, list) else option_label(q, v, "en") if q.options else rs(v) if q.kind == "amount" else str(v)
        out.append({"key": q.key, "step": STEP_OF[q.key], "label": q.summary["en"], "value": text})
    return out


@router.get("/cases/{case_id}")
def detail(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    c = get_case(db, case_id)
    audit.record(db, "case.viewed", user=user, entity=c, case_id=c.id)
    db.commit()
    comp = c.complaint
    kinds = {k.value for k in db.scalars(select(EvidenceDocument.kind).where(EvidenceDocument.case_id == c.id, EvidenceDocument.deleted_at.is_(None)))} | ({"STATEMENT"} if comp.original_statement else set())
    ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == c.id).order_by(LegalReferral.created_at.desc()).limit(1))
    a = db.scalars(select(SafetyAlert).where(SafetyAlert.case_id == c.id, SafetyAlert.status != "CLOSED").order_by(SafetyAlert.created_at.desc())).unique().first()
    return {**z.case_row(c), "retention_review_on": z.iso(c.retention_review_on),
            "safety": {"id": str(a.id), "reference": a.reference, "status": a.status, "has_location": bool(a.position), "accepted_by": a.seen_by.full_name if a.seen_by else None, "accepted_by_me": bool(a.seen_by_id) and a.seen_by_id == user.id} if a else None,
            "complaint": {"language": comp.language.value, "original_statement": comp.original_statement, "translation": comp.translation_en, "translation_status": comp.translation_status, "summary_worker_language": comp.ai_summary,
                          "summary_en": comp.ai_summary_en, "correction_note": comp.worker_correction_note, "confirmed_at": z.iso(comp.worker_confirmed_at), "missing": comp.missing_information, "channel": comp.channel, "answers": answers_in_english(comp.structured)},
            **z.case_children(db, c.id), "legal": legal_overview(db, c, kinds), "referral": z.referral_row(ref, now()) if ref else None}


class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/cases/{case_id}/unmask")
def unmask(case_id: uuid.UUID, body: Reason, db: Session = DB, user: User = Depends(require("worker.identity.view"))) -> dict:
    c = get_case(db, case_id)
    if c.protected_at and c.assigned_to_id != user.id and not user.can("case.assign"):
        raise HTTPException(403, "This family is being threatened. Only the person assigned to the case, or a supervisor, can open the name and the place.")
    w = c.worker
    audit.record(db, "worker.identity_unmasked", user=user, entity=w, case_id=c.id, reason=body.reason)
    db.commit()
    return {"full_name": w.full_name, "alias": w.alias, "phone": w.phone, "cnic": w.cnic, "exact_location": w.exact_location, "safe_contact": w.safe_contact}


class WorkerPatch(BaseModel):
    identity_status: IdentityStatus | None = None
    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    cnic: str | None = Field(default=None, max_length=20)
    exact_location: str | None = Field(default=None, max_length=500)
    safe_contact: Literal["PHONE_CALL", "MESSAGE_ONLY", "DO_NOT_CONTACT"] | None = None


@router.patch("/cases/{case_id}/worker")
def patch_worker(case_id: uuid.UUID, body: WorkerPatch, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    data = body.model_dump(exclude_none=True)
    if data.get("identity_status") == IdentityStatus.GOVERNMENT_ID_VERIFIED and not (data.get("cnic") or c.worker.cnic):
        raise HTTPException(400, "Record the CNIC number first.")
    for k, v in data.items():
        setattr(c.worker, k, v)
    return done(db, user, "worker.updated", c, c.worker, fields=sorted(data))


class Assign(BaseModel):
    user_id: uuid.UUID | None


@router.post("/cases/{case_id}/assign")
def assign(case_id: uuid.UUID, body: Assign, db: Session = DB, user: User = Depends(require("case.assign"))) -> dict:
    c = get_case(db, case_id)
    target = db.get(User, body.user_id) if body.user_id else None
    if body.user_id and (not target or not target.is_active or not target.can("case.write")):
        raise HTTPException(400, "This person cannot be assigned to cases.")
    c.assigned_to_id = target.id if target else None
    if target:
        notify(db, target, kind="CASE_ASSIGNED", title=f"Case {c.reference} is assigned to you", body="Open the case to see the next steps.", dedupe=f"assign:{c.id}:{now():%Y%m%d%H%M%S}", case_id=c.id)
    return done(db, user, "case.assigned", c, to=target.full_name if target else None)


@router.get("/staff")
def staff(db: Session = DB, user: User = READ) -> list[dict]:
    return [z.user(u) for u in db.scalars(select(User).where(User.is_active, User.deleted_at.is_(None)).order_by(User.full_name)).unique() if u.can("case.write")]


class Text(BaseModel):
    body: str = Field(min_length=1, max_length=8000)


@router.post("/cases/{case_id}/notes")
def add_note(case_id: uuid.UUID, body: Text, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    db.add(CaseNote(case_id=c.id, author_id=user.id, body=body.body))
    return done(db, user, "case.note_added", c)


@router.put("/cases/{case_id}/translation")
def set_translation(case_id: uuid.UUID, body: Text, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    c.complaint.translation_en, c.complaint.translation_status = body.body, "HUMAN_TRANSLATED"
    return done(db, user, "complaint.translated", c, c.complaint)


class Close(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


@router.post("/cases/{case_id}/close")
def close(case_id: uuid.UUID, body: Close, db: Session = DB, user: User = Depends(require("case.close"))) -> dict:
    c = get_case(db, case_id)
    open_ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == c.id, LegalReferral.closed_at.is_(None)))
    if open_ref:
        raise HTTPException(409, "Close the legal referral first.")
    if db.scalar(select(HumanReview).where(HumanReview.case_id == c.id, HumanReview.review_type == ReviewType.URGENT_SAFETY, HumanReview.status == ReviewStatus.PENDING)):
        raise HTTPException(409, "An urgent safety review is still open. Finish it first.")
    set_status(db, c, CaseStatus.CLOSED, user.full_name, body.reason)
    c.closed_at, c.closure_reason = now(), body.reason
    c.retention_review_on = (now() + timedelta(days=30 * get_setting(db, "retention")["review_after_months"])).date()
    return done(db, user, "case.closed", c)


# ---------------------------------------------------------------- agents


@router.post("/cases/{case_id}/run-agents")
def run_agents(case_id: uuid.UUID, bg: BackgroundTasks, db: Session = DB, user: User = WRITE) -> dict:
    """Full workflow again, ending in a new human review."""
    c = get_case(db, case_id)
    if c.status not in (CaseStatus.SUBMITTED, CaseStatus.UNDER_INVESTIGATION, CaseStatus.AI_PROCESSING):
        raise HTTPException(409, "The full workflow can only be restarted while the case is under investigation.")
    if db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == c.id, WorkflowRun.status.in_(["RUNNING", "WAITING_FOR_HUMAN"]))):
        raise HTTPException(409, "The agents are already working on this case.")
    run = orchestrator.create_run(db, c, user.full_name)
    audit.record(db, "agents.started", user=user, entity=c, case_id=c.id)
    db.commit()
    bg.add_task(orchestrator.start, run.id, c.id)
    return {"ok": True, "run_id": str(run.id)}


@router.post("/cases/{case_id}/refresh")
def refresh(case_id: uuid.UUID, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    res = orchestrator.refresh(db, c, user.full_name)
    db.commit()
    return res


@router.get("/cases/{case_id}/activity")
def activity(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    c = get_case(db, case_id)
    ex = z.rows(db, select(AgentExecution).where(AgentExecution.case_id == c.id).order_by(AgentExecution.started_at.desc()).limit(80), z.execution)
    msgs = z.rows(db, select(AgentMessage).where(AgentMessage.case_id == c.id).order_by(AgentMessage.at.desc()).limit(80), lambda x: {"at": z.iso(x.at), "from": x.from_agent, "to": x.to_agent, "content": x.content})
    logs = z.rows(db, select(AuditLog).where(AuditLog.case_id == c.id).order_by(AuditLog.id.desc()).limit(100), z.audit_row)
    return {"executions": ex, "messages": msgs, "audit": logs}


# ---------------------------------------------------------------- human review


@router.get("/reviews")
def reviews(status: ReviewStatus = ReviewStatus.PENDING, db: Session = DB, user: User = READ) -> list[dict]:
    order = HumanReview.created_at.asc() if status == ReviewStatus.PENDING else HumanReview.decided_at.desc()
    rows = z.rows(db, select(HumanReview).join(Case, Case.id == HumanReview.case_id).where(HumanReview.status == status, Case.deleted_at.is_(None)).order_by(order).limit(100), z.review)
    return sorted(rows, key=lambda r: r["type"] != "URGENT_SAFETY")


# A person ticks these before a case can move on. The words are stored with the decision.
CASE_CHECKS = {"STORY": "I read the worker's own words and the summary.", "PAPERS": "I compared the papers with what the computer read.", "DIFFERENCES": "I looked at the points where the sources differ.", "CONSENT": "I checked what the worker agreed to.",
               "SAFETY": "I checked that the next steps are safe for the family."}


class Decision(BaseModel):
    decision: Literal["APPROVED", "CHANGES_REQUESTED"]
    comment: str = Field(min_length=3, max_length=2000)
    checked: list[str] = Field(default_factory=list)
    lawyer_id: uuid.UUID | None = None  # chosen by the person who verified the case


@router.get("/case-checks")
def case_checks(user: User = READ) -> list[dict]:
    return [{"code": k, "label": v} for k, v in CASE_CHECKS.items()]


@router.post("/reviews/{review_id}/decide")
def decide(review_id: uuid.UUID, body: Decision, bg: BackgroundTasks, db: Session = DB, user: User = Depends(require("review.decide"))) -> dict:
    from .legal import lawyer_or_400

    r = db.get(HumanReview, review_id, with_for_update={"of": HumanReview})
    if not r:
        raise HTTPException(404, "Review not found.")
    if r.status != ReviewStatus.PENDING:
        raise HTTPException(409, "This review has already been decided.")
    if r.review_type == ReviewType.CASE_APPROVAL and db.scalar(select(HumanReview).where(HumanReview.case_id == r.case_id, HumanReview.review_type == ReviewType.URGENT_SAFETY, HumanReview.status == ReviewStatus.PENDING)):
        raise HTTPException(409, "Decide the urgent safety review first.")
    approving = r.review_type == ReviewType.CASE_APPROVAL and body.decision == "APPROVED"
    if approving:
        if left := [CASE_CHECKS[c] for c in CASE_CHECKS if c not in body.checked]:
            raise HTTPException(400, "Finish every check first: " + " ".join(left))
        r.context = {**r.context, "checked": [CASE_CHECKS[c] for c in CASE_CHECKS]}
    if body.lawyer_id:
        if not approving:
            raise HTTPException(400, "A case goes to a lawyer only after it has been checked and approved.")
        lawyer_or_400(db, body.lawyer_id)
    r.status, r.decided_by_id, r.decided_at, r.comment = ReviewStatus(body.decision), user.id, now(), body.comment
    audit.record(db, "review.decided", user=user, entity=r, case_id=r.case_id, type=r.review_type.value, decision=body.decision, checked=len(body.checked))
    run = db.get(WorkflowRun, r.workflow_run_id) if r.workflow_run_id else None
    if run:
        run.status = "RUNNING"
    db.commit()
    if run:
        bg.add_task(finish_review, run.id, r.case_id, {"status": body.decision, "by": user.full_name, "comment": body.comment}, user.id, body.lawyer_id)
    return {"ok": True}


def finish_review(run_id: uuid.UUID, case_id: uuid.UUID, decision: dict, user_id: uuid.UUID, lawyer_id: uuid.UUID | None) -> None:
    """After a person has decided: let the workflow continue, plan the check-ins, and hand the case to the lawyer that person chose."""
    from .legal import create_referral

    orchestrator.resume(run_id, decision)
    if decision["status"] != "APPROVED":
        return
    with SessionLocal() as db:
        case, user = db.get(Case, case_id), db.get(User, user_id)
        followups.plan(db, case, "VERIFIED", today())
        db.commit()
        if not lawyer_id:
            return
        try:
            ref = create_referral(db, case, user, db.get(User, lawyer_id), decision["comment"])
            audit.record(db, "referral.created", user=user, entity=ref, case_id=case.id, lawyer=ref.current_lawyer.full_name if ref.current_lawyer else None, identity_shared=ref.share_identity)
            db.commit()
        except HTTPException as exc:  # for example: the worker has not agreed to lawyers, or a quality check is open
            db.rollback()
            notify(db, users_with(db, "referral.create"), kind="REFERRAL_WAITING", title=f"Case {case.reference} is approved but not yet with a lawyer", body=str(exc.detail), dedupe=f"refwait:{run_id}", case_id=case_id)
            db.commit()


@router.get("/cases/{case_id}/lawyer-matches")
def lawyer_matches(case_id: uuid.UUID, db: Session = DB, user: User = Depends(require("referral.create"))) -> list[dict]:
    return lawyers.matches(db, get_case(db, case_id), users_with(db, "legal.act"), today())


# ---------------------------------------------------------------- summary, comparison, full legal document

WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def word_file(name: str, title: str, text: str, header: str) -> Response:
    return Response(to_docx(title, text, header), media_type=WORD, headers={"Content-Disposition": f'attachment; filename="{name}.docx"', "Cache-Control": "no-store"})


@router.get("/cases/{case_id}/summary")
def summary(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    return complaint_summary(db, get_case(db, case_id))


@router.get("/cases/{case_id}/summary.docx")
def summary_word(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> Response:
    c = get_case(db, case_id)
    audit.record(db, "summary.downloaded", user=user, entity=c, case_id=c.id)
    db.commit()
    return word_file(f"summary-{c.reference}", f"Complaint summary {c.reference}", as_text(complaint_summary(db, c)), "Private. Keep this away from the workplace.")


@router.get("/cases/{case_id}/compare")
def compare(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    return seven_sources(db, get_case(db, case_id))


@router.get("/cases/{case_id}/legal-document")
def legal_document(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> dict:
    """Staff preview. Names stay hidden here; the lawyer's own copy follows the worker's consent."""
    c = get_case(db, case_id)
    ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == c.id).order_by(LegalReferral.created_at.desc()).limit(1))
    return {"text": case_document(db, c, ref, now(), approved_only=False)}


@router.get("/cases/{case_id}/legal-document.docx")
def legal_document_word(case_id: uuid.UUID, db: Session = DB, user: User = READ) -> Response:
    c = get_case(db, case_id)
    ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == c.id).order_by(LegalReferral.created_at.desc()).limit(1))
    audit.record(db, "legal_document.previewed", user=user, entity=c, case_id=c.id)
    db.commit()
    return word_file(f"case-file-{c.reference}", f"Case file {c.reference}", case_document(db, c, ref, now(), approved_only=False), FILE_BANNER)


class RecordIn(BaseModel):
    kind: RecordKind
    title: str = Field(min_length=3, max_length=200)
    recorded_on: Date | None = None
    taken_by: str | None = Field(default=None, max_length=160)
    text: str = Field(min_length=3, max_length=8000)
    figures: dict[str, str] = Field(default_factory=dict)
    evidence_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _figures(self):
        out = {}
        for k, v in self.figures.items():
            v = str(v).strip()
            if not v:
                continue
            if k not in TOPICS:
                raise ValueError("Unknown point to compare.")
            if TOPICS[k][1] == "yesno":
                if v not in ("YES", "NO", "SOMETIMES"):
                    raise ValueError(f"{TOPICS[k][0]}: choose yes, no or sometimes.")
            else:
                try:
                    n = Decimal(v)
                except ArithmeticError as exc:
                    raise ValueError(f"{TOPICS[k][0]}: write a number.") from exc
                if not n.is_finite() or not 0 <= n <= 1_000_000_000 or (TOPICS[k][1] == "year" and not 1940 <= n <= 2100):
                    raise ValueError(f"{TOPICS[k][0]}: this number does not look right.")
                v = f"{n.normalize():f}"
            out[k] = v
        self.figures = out
        return self


@router.post("/cases/{case_id}/records")
def add_record(case_id: uuid.UUID, body: RecordIn, db: Session = DB, user: User = WRITE) -> dict:
    """An employer's record or an earlier interview. It is compared with the other sources at once."""
    c = get_case(db, case_id)
    if body.evidence_id:
        child(db, EvidenceDocument, body.evidence_id, case_id)
    r = CaseRecord(case_id=c.id, added_by_id=user.id, **body.model_dump())
    db.add(r)
    db.flush()
    return done(db, user, "record.added", c, r, refresh=True, record=body.kind.value)


@router.delete("/cases/{case_id}/records/{record_id}")
def drop_record(case_id: uuid.UUID, record_id: uuid.UUID, db: Session = DB, user: User = WRITE) -> dict:
    c, r = get_case(db, case_id), child(db, CaseRecord, record_id, case_id)
    audit.record(db, "record.removed", user=user, entity=r, case_id=c.id, title=r.title)
    db.delete(r)
    db.flush()
    return done(db, user, "case.compared_again", c, refresh=True)


# ---------------------------------------------------------------- claims, witnesses, conflicts


class ClaimDecision(BaseModel):
    status: ClaimStatus
    comment: str = Field(min_length=10, max_length=2000)


@router.post("/cases/{case_id}/claims/{claim_id}/review")
def review_claim(case_id: uuid.UUID, claim_id: uuid.UUID, body: ClaimDecision, db: Session = DB, user: User = Depends(require("claim.review"))) -> dict:
    c, cl = get_case(db, case_id), child(db, Claim, claim_id, case_id)
    if body.status == ClaimStatus.DISPROVED and not any(s.relation == SourceRelation.CONTRADICTS and s.human_confirmed for s in cl.sources):
        raise HTTPException(409, "A claim can be marked disproved only when a checked source contradicts it. Missing documents are not enough.")
    human_decision(db, cl, user, body.status, body.comment)
    return done(db, user, "claim.reviewed", c, cl, status=body.status.value)


class NewWitness(BaseModel):
    alias: str = Field(min_length=1, max_length=120)
    relationship: Literal["FAMILY", "CO_WORKER", "NEIGHBOUR", "EMPLOYER_SIDE", "OTHER"]
    independent: bool
    consent_given: Literal[True]
    safety_assessed: Literal[True]
    statement: str = Field(min_length=3, max_length=8000)
    topic: ClaimCategory | None = None
    relation: Literal["SUPPORTS", "CONTRADICTS", "CONTEXT"] | None = None
    amount: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    year: int | None = Field(default=None, ge=1940, le=2100)


@router.post("/cases/{case_id}/witnesses")
def add_witness(case_id: uuid.UUID, body: NewWitness, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    w = WitnessStatement(case_id=c.id, witness_alias=body.alias, relationship_to_worker=body.relationship, is_independent=body.independent and body.relationship != "FAMILY", consent_given=True, safety_assessed=True,
                         statement=body.statement, topic=body.topic, relation=SourceRelation(body.relation) if body.relation else None, value_amount=body.amount, value_year=body.year, recorded_by_id=user.id)
    db.add(w)
    db.flush()
    return done(db, user, "witness.added", c, w, refresh=True)


class ConflictPatch(BaseModel):
    status: ConflictStatus
    note: str = Field(min_length=5, max_length=2000)


@router.patch("/cases/{case_id}/conflicts/{conflict_id}")
def patch_conflict(case_id: uuid.UUID, conflict_id: uuid.UUID, body: ConflictPatch, db: Session = DB, user: User = WRITE) -> dict:
    c, x = get_case(db, case_id), child(db, EvidenceConflict, conflict_id, case_id)
    x.status, x.resolution_note, x.resolved_by_id = body.status, body.note, user.id
    x.resolved_at = now() if body.status == ConflictStatus.CLARIFIED else None
    return done(db, user, "conflict.updated", c, x, status=body.status.value)


# ---------------------------------------------------------------- timeline


class EventIn(BaseModel):
    description: str = Field(min_length=3, max_length=500)
    date_from: Date | None = None
    date_to: Date | None = None
    precision: DatePrecision
    source: SourceType
    source_detail: str | None = Field(default=None, max_length=500)
    uncertainty: str = Field(default="", max_length=500)
    status: EventVerification
    reviewer_notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _honest_dates(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("The first date must be before the second.")
        if self.precision == DatePrecision.EXACT_DOCUMENTED and (self.date_from != self.date_to or self.source in (SourceType.WORKER_INTERVIEW, SourceType.FAMILY_STATEMENT, SourceType.WITNESS_STATEMENT)):
            raise ValueError("An exact date needs a dated document. A remembered date stays approximate.")
        return self


@router.post("/cases/{case_id}/timeline")
def add_event(case_id: uuid.UUID, body: EventIn, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    ev = EmploymentTimelineEvent(case_id=c.id, event_type="STAFF_ENTRY", description=body.description, date_earliest=body.date_from, date_latest=body.date_to, date_precision=body.precision, source_type=body.source,
                                 source_detail=body.source_detail, uncertainty=body.uncertainty, verification_status=body.status, reviewer_id=user.id, reviewer_notes=body.reviewer_notes)
    db.add(ev)
    db.flush()
    return done(db, user, "timeline.added", c, ev)


class EventReview(BaseModel):
    status: EventVerification
    reviewer_notes: str = Field(min_length=3, max_length=1000)


@router.patch("/cases/{case_id}/timeline/{event_id}")
def review_event(case_id: uuid.UUID, event_id: uuid.UUID, body: EventReview, db: Session = DB, user: User = WRITE) -> dict:
    """Confirms how well an event is supported. Dates and precision are never sharpened by a review."""
    c, ev = get_case(db, case_id), child(db, EmploymentTimelineEvent, event_id, case_id)
    ev.verification_status, ev.reviewer_notes, ev.reviewer_id = body.status, body.reviewer_notes, user.id
    return done(db, user, "timeline.reviewed", c, ev, status=body.status.value)


# ---------------------------------------------------------------- evidence and money


@router.post("/cases/{case_id}/evidence")
def add_evidence(case_id: uuid.UUID, file: UploadFile = File(), kind: EvidenceKind = Form(EvidenceKind.LEDGER), language: str = Form("en"), handwritten: bool = Form(False), db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    allowed = storage.AUDIO if kind == EvidenceKind.VOICE else storage.IMAGE | storage.DOCS
    ev = store_upload(db, file, allowed, kind=kind, language=language if language in ("en", "ur", "sd", "ps") else None, by=ActorKind.STAFF, user_id=user.id, case_id=c.id, handwritten=handwritten)
    return done(db, user, "evidence.added", c, ev, refresh=True, paper=kind.value)


@router.get("/cases/{case_id}/evidence/{evidence_id}/file")
def evidence_file(case_id: uuid.UUID, evidence_id: uuid.UUID, db: Session = DB, user: User = READ) -> Response:
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    audit.record(db, "evidence.opened", user=user, entity=ev, case_id=c.id)
    db.commit()
    return Response(storage.load(ev.storage_key, ev.sha256), media_type=ev.mime_type, headers={"Content-Disposition": f"inline; filename=evidence-{str(ev.id)[:8]}", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"})


class EvidencePatch(BaseModel):
    approved_for_legal: bool | None = None
    corrected_text: str | None = Field(default=None, max_length=20000)
    transcript: str | None = Field(default=None, max_length=20000)
    kind: EvidenceKind | None = None


@router.patch("/cases/{case_id}/evidence/{evidence_id}")
def patch_evidence(case_id: uuid.UUID, evidence_id: uuid.UUID, body: EvidencePatch, db: Session = DB, user: User = WRITE) -> dict:
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    if body.approved_for_legal is not None:
        ev.approved_for_legal, ev.approved_by_id = body.approved_for_legal, user.id if body.approved_for_legal else None
    if body.corrected_text is not None and ev.extractions:
        x: OcrExtraction = ev.extractions[-1]
        x.corrected_text, x.review_state, x.reviewed_by_id, x.reviewed_at = body.corrected_text, ReviewState.CORRECTED, user.id, now()  # raw OCR text is kept
        ev.status = EvidenceStatus.REVIEWED
    if body.transcript is not None:
        ev.transcript, ev.transcript_method = body.transcript, "HUMAN_TRANSCRIBED"
        if not c.complaint.original_statement:
            c.complaint.original_statement = body.transcript
    if body.kind:
        ev.kind = body.kind
    return done(db, user, "evidence.updated", c, ev, fields=sorted(body.model_dump(exclude_none=True)))


class ReadAgain(BaseModel):
    language: Literal["en", "ur", "sd", "ps"]
    handwritten: bool = False


@router.post("/cases/{case_id}/evidence/{evidence_id}/read")
def read_paper(case_id: uuid.UUID, evidence_id: uuid.UUID, body: ReadAgain, db: Session = DB, user: User = WRITE) -> dict:
    """Turn the photo into text, or read it again with another language. Earlier readings and corrections are kept."""
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    if ev.mime_type not in storage.IMAGE | storage.DOCS:
        raise HTTPException(400, "Only photos and PDF files can be read.")
    ev.language_hint, ev.is_handwritten = body.language, body.handwritten
    try:
        x = evidence_agent.read_document(ev, storage.load(ev.storage_key, ev.sha256), body.language, now().date())
    except Exception as exc:
        raise HTTPException(422, "This file could not be read. A person must type it.") from exc
    db.add(x)
    db.flush()
    db.refresh(ev)
    _rows_again(db, c, ev)
    return done(db, user, "evidence.read_again", c, ev, refresh=True, language=body.language)


def _rows_again(db: Session, c: Case, ev: EvidenceDocument) -> int:
    """Rows nobody has checked are replaced by the new reading. Rows a person confirmed or corrected stay."""
    for t in list(db.scalars(select(DebtTransaction).where(DebtTransaction.evidence_id == ev.id, DebtTransaction.review_state == ReviewState.UNREVIEWED))):
        db.delete(t)
    db.flush()
    if ev.kind not in evidence_agent.MONEY_PAPERS:
        return 0
    kept = {(t.line_no, t.kind) for t in db.scalars(select(DebtTransaction).where(DebtTransaction.evidence_id == ev.id))}
    return evidence_agent.rows_to_transactions(db, c, ev, ev.extractions[-1], skip=kept)


@router.post("/cases/{case_id}/evidence/{evidence_id}/use-text")
def use_text(case_id: uuid.UUID, evidence_id: uuid.UUID, body: Text, db: Session = DB, user: User = WRITE) -> dict:
    """The corrected text is sent back through the Evidence Agent, so the amounts and dates are taken from the corrected words."""
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    evidence_agent.correct_text(db, ev, body.body, now().date())
    x = ev.extractions[-1]
    x.review_state, x.reviewed_by_id, x.reviewed_at = ReviewState.CORRECTED, user.id, now()
    ev.status = EvidenceStatus.REVIEWED
    n = _rows_again(db, c, ev)
    return {**done(db, user, "evidence.text_sent_again", c, ev, refresh=True, rows=n), "rows": n}


@router.get("/cases/{case_id}/evidence/{evidence_id}/text.docx")
def evidence_text_word(case_id: uuid.UUID, evidence_id: uuid.UUID, db: Session = DB, user: User = READ) -> Response:
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    x = ev.extractions[-1] if ev.extractions else None
    text = ev.transcript or (x and (x.corrected_text or x.raw_text))
    if not text:
        raise HTTPException(404, "This file has not been turned into text yet.")
    checked = bool(x and x.corrected_text) or ev.transcript_method == "HUMAN_TRANSCRIBED"
    audit.record(db, "evidence.text_downloaded", user=user, entity=ev, case_id=c.id)
    db.commit()
    return word_file(f"text-{c.reference}-{str(ev.id)[:8]}", f"Text of a file, case {c.reference}", f"# Text of a file, case {c.reference}\n**Original kept with fingerprint** {ev.sha256}\n\n" + "\n".join(f" {t}" if t[:1] in "#>|@-" else t for t in text.splitlines()),
                     "Corrected by a person. Compare with the original." if checked else "Read by computer, not checked by a person.")


# ---------------------------------------------------------------- every original file, in one place


def original(kind: str, x, case: Case, title: str, url: str) -> dict:
    return {"id": str(x.id), "group": kind, "title": title, "mime": x.mime_type, "size": x.size_bytes, "sha256": x.sha256, "at": z.iso(x.created_at), "case_id": str(case.id), "reference": case.reference, "url": url}


def original_rows(db: Session, case: Case | None = None) -> list[tuple[dict, str]]:
    """(what to show, storage key) for each file as it was first received."""
    ev = select(EvidenceDocument, Case).join(Case, Case.id == EvidenceDocument.case_id).where(EvidenceDocument.deleted_at.is_(None), Case.deleted_at.is_(None))
    ld = select(LegalDocument, Case).join(LegalReferral, LegalReferral.id == LegalDocument.referral_id).join(Case, Case.id == LegalReferral.case_id).where(LegalDocument.deleted_at.is_(None), Case.deleted_at.is_(None))
    if case:
        ev, ld = ev.where(Case.id == case.id), ld.where(Case.id == case.id)
    out = []
    for x, c in db.execute(ev).unique():
        page = f", page {x.page_number} of {x.total_pages}" if x.page_number and x.total_pages else ""
        out.append(({**original("VOICE" if x.kind == EvidenceKind.VOICE else "PAPER", x, c, x.kind.value.replace("_", " ").capitalize() + page, f"/api/cases/{c.id}/evidence/{x.id}/file"), "by": "Worker" if x.uploaded_by_kind == ActorKind.WORKER else "Staff", "has_text": bool(x.extractions or x.transcript)}, x.storage_key))
    for x, c in db.execute(ld).unique():
        out.append(({**original("LEGAL", x, c, x.title, f"/api/legal/documents/{x.id}"), "by": "Lawyer", "has_text": False}, x.storage_key))
    return sorted(out, key=lambda r: r[0]["at"], reverse=True)


def intact(row: dict, key: str) -> str:
    try:
        storage.load(key, row["sha256"])
        return "OK"
    except FileNotFoundError:
        return "MISSING"
    except Exception:
        return "CHANGED"


@router.get("/originals")
def originals(q: str | None = None, group: Literal["PAPER", "VOICE", "LEGAL"] | None = None, db: Session = DB, user: User = READ) -> dict:
    rows = [r for r, _ in original_rows(db)]
    total = {"files": len(rows), "bytes": sum(r["size"] for r in rows), "cases": len({r["case_id"] for r in rows}), "groups": {g: sum(r["group"] == g for r in rows) for g in ("PAPER", "VOICE", "LEGAL")}}
    if q:
        rows = [r for r in rows if q.strip().lower() in f"{r['reference']} {r['title']} {r['sha256']}".lower()]
    return {"items": [r for r in rows if not group or r["group"] == group][:300], "total": total, "where": "One encrypted folder on this computer: backend/storage"}


@router.post("/originals/check")
def check_originals(db: Session = DB, user: User = Depends(require("originals.check"))) -> dict:
    """Opens every file and compares it with the fingerprint taken when it arrived."""
    bad = [{**r, "state": st} for r, key in original_rows(db) if (st := intact(r, key)) != "OK"]
    n = len(original_rows(db))
    audit.record(db, "originals.checked", user=user, files=n, problems=len(bad))
    db.commit()
    return {"files": n, "problems": bad, "at": now().isoformat()}


@router.get("/cases/{case_id}/originals.zip")
def originals_zip(case_id: uuid.UUID, db: Session = DB, user: User = WRITE) -> Response:
    """All original files of one case, unchanged, with a list of their fingerprints."""
    c = get_case(db, case_id)
    rows = list(reversed(original_rows(db, c)))
    if not rows:
        raise HTTPException(404, "This case has no files.")
    buf, listing = io.BytesIO(), [f"Original files of case {c.reference}", f"Copied on {now():%d %b %Y %H:%M} UTC by {user.full_name}", "The fingerprint (SHA-256) shows whether a file is still exactly as it was received.", ""]
    ends = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf", "audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/mpeg": "mp3", "audio/mp4": "m4a"}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as f:
        for i, (r, key) in enumerate(rows, 1):
            name = f"{i:02d}-{r['group'].lower()}-{r['id'][:8]}.{ends.get(r['mime'], 'bin')}"
            state = intact(r, key)
            if state == "OK":
                f.writestr(name, storage.load(key))
            listing.append(f"{name}  {r['title']}  received {r['at'][:10]}  sha256 {r['sha256']}" + ("" if state == "OK" else f"  PROBLEM: file is {state.lower()}"))
        f.writestr("list.txt", "\r\n".join(listing))
    audit.record(db, "originals.copied", user=user, entity=c, case_id=c.id, files=len(rows))
    db.commit()
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="originals-{c.reference}.zip"', "Cache-Control": "no-store"})


class TxnIn(BaseModel):
    date: Date | None = None
    kind: TxnKind
    amount: Decimal = Field(ge=0, le=1_000_000_000, decimal_places=2)
    description: str = Field(min_length=2, max_length=200)


@router.post("/cases/{case_id}/transactions")
def add_txn(case_id: uuid.UUID, body: TxnIn, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    debt = db.scalar(select(DebtRecord).where(DebtRecord.case_id == c.id))
    t = DebtTransaction(case_id=c.id, debt_record_id=debt.id, txn_date=body.date, kind=body.kind, amount=body.amount, description=body.description, source=DataSource.STAFF_ENTERED, review_state=ReviewState.CONFIRMED, reviewed_by_id=user.id)
    db.add(t)
    db.flush()
    return done(db, user, "debt.row_added", c, t, refresh=True)


class TxnReview(BaseModel):
    action: Literal["CONFIRM", "CORRECT", "REJECT"]
    date: Date | None = None
    kind: TxnKind | None = None
    amount: Decimal | None = Field(default=None, ge=0, le=1_000_000_000, decimal_places=2)
    description: str | None = Field(default=None, max_length=200)


def _review_txn(t: DebtTransaction, body: TxnReview, user: User) -> None:
    if body.action == "CORRECT":
        if t.original_values is None:
            t.original_values = {"date": z.iso(t.txn_date), "kind": t.kind.value, "amount": z.num(t.amount), "description": t.description}
        t.txn_date = body.date if "date" in body.model_fields_set else t.txn_date
        t.kind, t.amount, t.description = body.kind or t.kind, body.amount if body.amount is not None else t.amount, body.description or t.description
    t.review_state = {"CONFIRM": ReviewState.CONFIRMED, "CORRECT": ReviewState.CORRECTED, "REJECT": ReviewState.REJECTED}[body.action]
    t.reviewed_by_id = user.id


@router.patch("/cases/{case_id}/transactions/{txn_id}")
def review_txn(case_id: uuid.UUID, txn_id: uuid.UUID, body: TxnReview, db: Session = DB, user: User = WRITE) -> dict:
    c, t = get_case(db, case_id), child(db, DebtTransaction, txn_id, case_id)
    _review_txn(t, body, user)
    return done(db, user, "debt.row_reviewed", c, t, refresh=True, action_taken=body.action)


@router.post("/cases/{case_id}/evidence/{evidence_id}/confirm-rows")
def confirm_rows(case_id: uuid.UUID, evidence_id: uuid.UUID, db: Session = DB, user: User = WRITE) -> dict:
    """For when a person has compared every row with the original page."""
    c, ev = get_case(db, case_id), child(db, EvidenceDocument, evidence_id, case_id)
    for t in db.scalars(select(DebtTransaction).where(DebtTransaction.evidence_id == ev.id, DebtTransaction.review_state == ReviewState.UNREVIEWED)):
        _review_txn(t, TxnReview(action="CONFIRM"), user)
    ev.status = EvidenceStatus.REVIEWED
    return done(db, user, "evidence.rows_confirmed", c, ev, refresh=True)


class WagePatch(BaseModel):
    units_worked: Decimal | None = Field(default=None, ge=0, le=100000)
    amount_paid: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    note: str | None = Field(default=None, max_length=500)


@router.patch("/cases/{case_id}/wages/{wage_id}")
def patch_wage(case_id: uuid.UUID, wage_id: uuid.UUID, body: WagePatch, db: Session = DB, user: User = WRITE) -> dict:
    c, w = get_case(db, case_id), child(db, WageRecord, wage_id, case_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(w, k, v)
    return done(db, user, "wages.updated", c, w, refresh=True)


class PriorityOverride(BaseModel):
    level: Literal["CRITICAL", "HIGH", "MEDIUM", "ROUTINE"]
    reason: str = Field(min_length=10, max_length=1000)


@router.post("/cases/{case_id}/priority")
def override_priority(case_id: uuid.UUID, body: PriorityOverride, db: Session = DB, user: User = Depends(require("case.assign"))) -> dict:
    c = get_case(db, case_id)
    pr = db.scalar(select(PriorityAssessment).where(PriorityAssessment.case_id == c.id).order_by(PriorityAssessment.created_at.desc()).limit(1))
    if pr:
        pr.overridden_by_id, pr.override_reason = user.id, body.reason
        pr.level, pr.explanation = PriorityLevel(body.level), f"Set by {user.full_name}: {body.reason}"
    c.priority_level = PriorityLevel(body.level)
    return done(db, user, "priority.overridden", c, level=body.level)


# ---------------------------------------------------------------- consent and rehabilitation


class StaffConsent(BaseModel):
    scope: Literal["SHARE_WITH_LEGAL_TEAM", "SHARE_IDENTITY_WITH_LAWYER", "CONTACT_WITNESSES", "EXTERNAL_AI_PROCESSING"]
    granted: bool
    method: Literal["IN_PERSON", "PHONE"]
    purpose: str = Field(min_length=5, max_length=500)


@router.post("/cases/{case_id}/consents")
def staff_consent(case_id: uuid.UUID, body: StaffConsent, db: Session = DB, user: User = WRITE) -> dict:
    c = get_case(db, case_id)
    record_consent(db, c, ConsentScope(body.scope), body.granted, method=body.method, purpose=body.purpose, user=user)
    if body.scope == "SHARE_WITH_LEGAL_TEAM" and body.granted:
        c.wants_legal_help = True
        if c.status == CaseStatus.IN_REHABILITATION:
            set_status(db, c, CaseStatus.APPROVED_FOR_LEGAL_REFERRAL, user.full_name, "The worker has now agreed to legal help.")
    db.commit()
    return {"ok": True}


class TaskPatch(BaseModel):
    status: TaskStatus | None = None
    outcome_note: str | None = Field(default=None, max_length=1000)
    due_on: Date | None = None
    assigned_to_id: uuid.UUID | None = None


@router.patch("/cases/{case_id}/tasks/{task_id}")
def patch_task(case_id: uuid.UUID, task_id: uuid.UUID, body: TaskPatch, db: Session = DB, user: User = Depends(require("rehab.write"))) -> dict:
    c = get_case(db, case_id)
    t = db.get(RehabilitationTask, task_id)
    if not t or t.plan.case_id != c.id:
        raise HTTPException(404, "Task not found.")
    if body.status in (TaskStatus.DONE, TaskStatus.NOT_POSSIBLE) and not (body.outcome_note or t.outcome_note):
        raise HTTPException(400, "Add a short note about what happened.")
    for k in body.model_fields_set:
        setattr(t, k, getattr(body, k))
    t.completed_at = now() if t.status == TaskStatus.DONE else None
    return done(db, user, "rehabilitation.updated", c, t, status=t.status.value)


class TaskIn(BaseModel):
    category: RehabCategory
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=1000)
    due_on: Date | None = None


@router.post("/cases/{case_id}/tasks")
def add_task(case_id: uuid.UUID, body: TaskIn, db: Session = DB, user: User = Depends(require("rehab.write"))) -> dict:
    c = get_case(db, case_id)
    plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == c.id))
    if not plan:
        raise HTTPException(409, "The rehabilitation plan is not ready yet.")
    t = RehabilitationTask(plan_id=plan.id, template_key=f"staff:{uuid.uuid4().hex[:12]}", **body.model_dump())
    db.add(t)
    db.flush()
    return done(db, user, "rehabilitation.added", c, t)
