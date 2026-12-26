"""Turn database rows into API responses. Worker identity is masked everywhere except the audited unmask endpoint."""
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .agents.identity import LABELS
from .enums import ClaimCategory, TxnKind
from .relabel import deep, plain

CLAIM_ORDER = [c.value for c in ClaimCategory]


def iso(x) -> str | None:
    return x.isoformat() if x else None


def num(x) -> str | None:
    return None if x is None else f"{x.normalize():f}"


def user(u: m.User | None) -> dict | None:
    return {"id": str(u.id), "name": u.full_name, "role": u.role.code.value, "role_name": u.role.name, "organisation": u.organisation.name if u.organisation else None} if u else None


def worker(w: m.Worker, *, sealed: bool = False) -> dict:
    return {"id": str(w.id), "ledger_id": w.ledger_id, "display_name": "Name protected" if sealed and (w.alias or w.full_name) else w.alias or ("Name on file (hidden)" if w.full_name else "Name not given"), "pseudonymous": w.is_pseudonymous, "has_name": bool(w.full_name),
            "has_phone": bool(w.phone), "safe_contact": w.safe_contact, "language": w.preferred_language.value, "approx_age": w.approx_age, "identity_status": w.identity_status.value,
            "identity_label": LABELS[w.identity_status], "identity_note": w.identity_note}


def case_row(c: m.Case) -> dict:
    return {"id": str(c.id), "reference": c.reference, "worker": worker(c.worker, sealed=bool(c.protected_at)), "protected": bool(c.protected_at), "status": c.status.value, "priority": c.priority_level.value, "score": num(c.priority_score), "immediate_danger": c.immediate_danger,
            "work_type": c.work_type, "district": c.district, "wants_legal_help": c.wants_legal_help, "submitted_at": iso(c.submitted_at), "updated_at": iso(c.updated_at), "assigned_to": user(c.assigned_to),
            "is_synthetic": c.is_synthetic, "closed_at": iso(c.closed_at), "closure_reason": c.closure_reason}


def claim(c: m.Claim) -> dict:
    return {"id": str(c.id), "category": c.category.value, "original_wording": c.original_wording, "original_language": c.original_language.value, "normalised_text": c.normalised_text, "amount": num(c.value_amount),
            "reported_by": c.reported_by.value, "reported_at": iso(c.reported_at), "status": c.status.value, "proposed_status": c.proposed_status.value if c.proposed_status else None, "rationale": c.rationale,
            "unknowns": c.unknowns, "next_steps": c.next_steps, "reviewed_by": user(c.reviewed_by), "reviewed_at": iso(c.reviewed_at), "reviewer_comment": c.reviewer_comment,
            "sources": [{"id": str(s.id), "type": s.source_type.value, "relation": s.relation.value, "independent": s.is_independent, "checked": s.human_confirmed, "text": s.description, "amount": num(s.value_amount),
                         "evidence_id": str(s.evidence_id) if s.evidence_id else None} for s in c.sources],
            "history": [{"at": iso(h.at), "by": h.actor_label, "from": h.previous_status, "to": h.new_status, "proposal": h.is_proposal, "methods": h.methods, "rationale": h.rationale} for h in c.assessments]}


def evidence(d: m.EvidenceDocument, *, with_text: bool = True) -> dict:
    x = d.extractions[-1] if d.extractions else None
    return {"id": str(d.id), "kind": d.kind.value, "filename": d.original_filename, "mime": d.mime_type, "size": d.size_bytes, "sha256": d.sha256, "uploaded_by": d.uploaded_by_kind.value, "uploaded_at": iso(d.created_at),
            "status": d.status.value, "issues": d.issues, "page": d.page_number, "pages": d.total_pages, "handwritten": d.is_handwritten, "approved_for_legal": d.approved_for_legal, "transcript": d.transcript, "transcript_method": d.transcript_method,
            "ocr": {"id": str(x.id), "engine": x.engine, "mock": x.is_mock, "confidence": num(x.mean_confidence), "text": x.raw_text if with_text else None, "corrected_text": x.corrected_text, "review_state": x.review_state.value,
                    "unread_lines": x.parsed.get("unread_lines", [])} if x else None}


def txn(t: m.DebtTransaction) -> dict:
    return {"id": str(t.id), "date": iso(t.txn_date), "date_text": t.date_text, "kind": t.kind.value, "amount": num(t.amount), "description": t.description, "source": t.source.value, "review_state": t.review_state.value,
            "evidence_id": str(t.evidence_id) if t.evidence_id else None, "original": t.original_values, "worker_says": t.worker_says, "needs_check": t.needs_check}


def event(ev: m.EmploymentTimelineEvent) -> dict:
    return {"id": str(ev.id), "type": ev.event_type, "description": ev.description, "from": iso(ev.date_earliest), "to": iso(ev.date_latest), "precision": ev.date_precision.value, "source": ev.source_type.value,
            "source_detail": ev.source_detail, "uncertainty": ev.uncertainty, "status": ev.verification_status.value, "reviewer_notes": ev.reviewer_notes, "reviewed": bool(ev.reviewer_id), "by_agent": ev.generated_by_agent}


def conflict(x: m.EvidenceConflict) -> dict:
    return {"id": str(x.id), "topic": x.topic.value, "title": x.title, "summary": x.summary, "accounts": x.accounts, "possible_explanations": x.possible_explanations, "questions": x.questions, "safe_steps": x.safe_steps,
            "status": x.status.value, "resolution_note": x.resolution_note, "resolved_at": iso(x.resolved_at)}


def review(r: m.HumanReview) -> dict:
    return {"id": str(r.id), "case_id": str(r.case_id), "reference": r.case.reference, "priority": r.case.priority_level.value, "type": r.review_type.value, "status": r.status.value, "title": r.title, "reason": r.reason,
            "requested_by": r.requested_by, "created_at": iso(r.created_at), "decided_by": user(r.decided_by), "decided_at": iso(r.decided_at), "comment": r.comment, "context": r.context}


def task(t: m.RehabilitationTask) -> dict:
    return {"id": str(t.id), "category": t.category.value, "title": t.title, "description": t.description, "status": t.status.value, "due_on": iso(t.due_on), "outcome_note": t.outcome_note, "assigned_to": user(t.assigned_to), "organisation": {"id": str(t.entry.id), "name": t.entry.name, "phones": t.entry.phones, "source_url": t.entry.source_url} if t.entry else None,
            "completed_at": iso(t.completed_at)}


def draft(d: m.LegalDraft, *, body: bool = True) -> dict:
    return {"id": str(d.id), "kind": d.kind.value, "title": d.title, "version": d.version, "status": d.status.value, "body": d.body if body else None, "citations": d.citations, "findings": d.quality_findings,
            "created_by": d.created_by_kind.value, "created_at": iso(d.created_at), "approved_by": user(d.approved_by), "approved_at": iso(d.approved_at), "approval_comment": d.approval_comment}


def referral_row(r: m.LegalReferral, now) -> dict:
    # due_at restarts on every lawyer action and on every new assignment, so count back from it
    base = r.due_at - timedelta(days=r.sla_days) if r.due_at else r.referred_at
    return {"id": str(r.id), "case_id": str(r.case_id), "reference": r.case.reference, "status": r.status.value, "priority": r.case.priority_level.value, "immediate_danger": r.case.immediate_danger, "district": r.case.district,
            "work_type": r.case.work_type, "referred_at": iso(r.referred_at), "lawyer": user(r.current_lawyer), "acknowledged_at": iso(r.acknowledged_at), "last_action_at": iso(r.last_meaningful_action_at),
            "due_at": iso(r.due_at), "overdue_since": iso(r.overdue_since), "escalation_level": r.escalation_level, "sla_days": r.sla_days, "days_without_action": max(0, (now - base).days), "identity_shared": r.share_identity,
            "closed_at": iso(r.closed_at)}


def filing(f: m.CourtFilingRecord) -> dict:
    return {"id": str(f.id), "draft_id": str(f.draft_id), "recipient_type": f.recipient_type.value, "recipient_name": f.recipient_name, "procedure_type": f.procedure_type, "status": f.status.value, "determinations": f.determinations,
            "has_consent": bool(f.consent_id), "proposed_by": user(f.proposed_by), "created_at": iso(f.created_at), "approved_by": user(f.approved_by), "approved_at": iso(f.approved_at), "approval_comment": f.approval_comment,
            "confirmed_by": user(f.confirmed_by), "confirmed_at": iso(f.confirmed_at), "filed_on": iso(f.filed_on), "filing_number": f.filing_number}


def escalation(x: m.EscalationRecord) -> dict:
    return {"id": str(x.id), "level": x.level, "raised_at": iso(x.raised_at), "reason": x.reason, "recommendations": x.recommendations, "brief": x.brief, "status": x.status.value, "chosen_pathway": x.chosen_pathway,
            "decided_by": user(x.decided_by), "decided_at": iso(x.decided_at), "decision_note": x.decision_note}


def execution(x: m.AgentExecution) -> dict:
    return {"id": str(x.id), "case_id": str(x.case_id) if x.case_id else None, "agent": x.agent_code, "name": x.agent_name, "mode": x.mode, "attempt": x.attempt, "status": x.status.value, "at": iso(x.started_at),
            "duration_ms": x.duration_ms, "output": x.output, "error": x.error}


def audit_row(a: m.AuditLog) -> dict:
    return {"id": a.id, "at": iso(a.at), "actor": plain(a.actor_label), "actor_kind": a.actor_kind.value, "action": a.action.replace("demo.", "view."), "entity": a.entity_type, "case_id": str(a.case_id) if a.case_id else None, "details": deep(a.details)}


def rows(db: Session, stmt, fn) -> list[Any]:
    return [fn(x) for x in db.scalars(stmt).unique()]


def case_children(db: Session, case_id) -> dict:
    """Everything shown on the operations case page."""
    s = select
    fin = db.scalar(s(m.FinancialAnalysis).where(m.FinancialAnalysis.case_id == case_id).order_by(m.FinancialAnalysis.created_at.desc()).limit(1))
    hist = db.scalar(s(m.EmploymentHistory).where(m.EmploymentHistory.case_id == case_id))
    pr = db.scalar(s(m.PriorityAssessment).where(m.PriorityAssessment.case_id == case_id).order_by(m.PriorityAssessment.created_at.desc()).limit(1))
    plan = db.scalar(s(m.RehabilitationPlan).where(m.RehabilitationPlan.case_id == case_id))
    run = db.scalar(s(m.WorkflowRun).where(m.WorkflowRun.case_id == case_id).order_by(m.WorkflowRun.created_at.desc()).limit(1))
    ev = m.EmploymentTimelineEvent
    return {
        "claims": sorted(rows(db, s(m.Claim).where(m.Claim.case_id == case_id), claim), key=lambda c: CLAIM_ORDER.index(c["category"])),
        "conflicts": rows(db, s(m.EvidenceConflict).where(m.EvidenceConflict.case_id == case_id).order_by(m.EvidenceConflict.created_at), conflict),
        "evidence": rows(db, s(m.EvidenceDocument).where(m.EvidenceDocument.case_id == case_id, m.EvidenceDocument.deleted_at.is_(None)).order_by(m.EvidenceDocument.created_at), evidence),
        "timeline": rows(db, s(ev).where(ev.case_id == case_id).order_by(ev.date_earliest.nulls_last(), ev.created_at), event),
        "employment": {"from": iso(hist.start_earliest), "to": iso(hist.start_latest), "precision": hist.start_precision.value, "uncertainty": hist.uncertainty, "clues": hist.clues, "questions": hist.suggested_questions} if hist else None,
        "transactions": rows(db, s(m.DebtTransaction).where(m.DebtTransaction.case_id == case_id).order_by(
            m.DebtTransaction.txn_date.nulls_last(), m.DebtTransaction.line_no, m.DebtTransaction.kind == TxnKind.STATED_BALANCE), txn),
        "wages": rows(db, s(m.WageRecord).where(m.WageRecord.case_id == case_id).order_by(m.WageRecord.created_at),
                      lambda w: {"id": str(w.id), "rate": num(w.rate_amount), "unit": w.rate_unit, "units": num(w.units_worked), "paid": num(w.amount_paid), "source": w.source.value, "note": w.note}),
        "debt": {"results": fin.results, "discrepancies": fin.discrepancies, "at": iso(fin.created_at)} if fin else None,
        "assessment": {"score": num(pr.score), "level": pr.level.value, "factors": pr.factors, "explanation": pr.explanation, "urgent": pr.urgent_human_review} if pr else None,
        "rehabilitation": {"id": str(plan.id), "summary": plan.summary, "disclaimer": plan.disclaimer, "tasks": [task(t) for t in plan.tasks]} if plan else None,
        "witnesses": rows(db, s(m.WitnessStatement).where(m.WitnessStatement.case_id == case_id).order_by(m.WitnessStatement.created_at),
                          lambda w: {"id": str(w.id), "alias": w.witness_alias, "relationship": w.relationship_to_worker, "independent": w.is_independent, "statement": w.statement, "topic": w.topic.value if w.topic else None,
                                     "amount": num(w.value_amount), "year": w.value_year, "at": iso(w.created_at)}),
        "records": rows(db, s(m.CaseRecord).where(m.CaseRecord.case_id == case_id).order_by(m.CaseRecord.created_at),
                        lambda r: {"id": str(r.id), "kind": r.kind.value, "title": r.title, "recorded_on": iso(r.recorded_on), "taken_by": r.taken_by, "text": r.text, "figures": r.figures, "evidence_id": str(r.evidence_id) if r.evidence_id else None}),
        "notes": rows(db, s(m.CaseNote).where(m.CaseNote.case_id == case_id, m.CaseNote.visibility == "OPERATIONS").order_by(m.CaseNote.created_at.desc()),
                      lambda n: {"id": str(n.id), "author": user(n.author), "body": n.body, "at": iso(n.created_at)}),
        "consents": rows(db, s(m.ConsentRecord).where(m.ConsentRecord.case_id == case_id).order_by(m.ConsentRecord.recorded_at.desc()),
                         lambda c: {"id": str(c.id), "scope": c.scope.value, "granted": c.granted, "purpose": c.purpose, "method": c.method, "at": iso(c.recorded_at), "withdrawn_at": iso(c.withdrawn_at)}),
        "reviews": rows(db, s(m.HumanReview).where(m.HumanReview.case_id == case_id).order_by(m.HumanReview.created_at.desc()), review),
        "history": rows(db, s(m.CaseStatusHistory).where(m.CaseStatusHistory.case_id == case_id).order_by(m.CaseStatusHistory.at),
                        lambda h: {"at": iso(h.at), "from": h.from_status, "to": h.to_status, "by": h.actor_label, "note": h.note}),
        "run": {"id": str(run.id), "status": run.status.value, "step": run.current_step, "failed": run.failed_steps} if run else None,
    }
