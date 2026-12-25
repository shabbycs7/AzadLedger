"""Agent 9: Complaint and Documentation. Compiles the case brief and a draft complaint from stored records only."""
from sqlalchemy import select

from ..enums import ActorKind, ClaimCategory, ClaimStatus, ConflictStatus, DraftKind, DraftStatus
from ..models import (Claim, EmploymentHistory, EmploymentTimelineEvent, EvidenceConflict, EvidenceDocument, FinancialAnalysis, LegalDraft, PriorityAssessment)
from ..services.core import rs
from ..services.english import beside
from ..services.questions import BY_KEY, option_label
from .base import Agent, Ctx, Result
from .legal import NOTICE, evidence_checklist, referral_pathways, relevant_provisions

BANNER = "DRAFT. Not filed. Not legal advice. An authorised lawyer must review and approve this before any use outside Azad Ledger Agent."
STATUS_WORDS = {ClaimStatus.SUPPORTED: "Supported", ClaimStatus.PARTIALLY_SUPPORTED: "Partly supported", ClaimStatus.UNVERIFIED: "Not checked yet", ClaimStatus.CONFLICTING: "Accounts differ",
                ClaimStatus.DISPROVED: "Found not to be correct by a reviewer"}


def span(lo, hi) -> str:
    if not lo and not hi:
        return "date not known"
    if lo and hi and lo == hi:
        return f"{lo:%d %b %Y}"
    if lo and hi:
        return f"about {lo.year}" if lo.year == hi.year else f"between {lo.year} and {hi.year}"
    return f"after {lo.year}" if lo else f"before {hi.year}"


def compile_brief(ctx: Ctx, *, share_identity: bool = False, approved_only: bool = True) -> dict:
    """Everything a lawyer needs, with uncertainty kept visible. Identity is included only with consent."""
    db, case, a = ctx.db, ctx.case, ctx.answers
    w, comp = case.worker, case.complaint
    docs = [d for d in db.scalars(select(EvidenceDocument).where(EvidenceDocument.case_id == case.id, EvidenceDocument.deleted_at.is_(None)).order_by(EvidenceDocument.created_at))]
    shared = [d for d in docs if d.approved_for_legal or not approved_only]
    fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
    hist = db.scalar(select(EmploymentHistory).where(EmploymentHistory.case_id == case.id))
    claims = sorted(db.scalars(select(Claim).where(Claim.case_id == case.id)).unique(), key=lambda c: list(ClaimCategory).index(c.category))
    conflicts = list(db.scalars(select(EvidenceConflict).where(EvidenceConflict.case_id == case.id)))
    pr = db.scalar(select(PriorityAssessment).where(PriorityAssessment.case_id == case.id).order_by(PriorityAssessment.created_at.desc()).limit(1))
    open_items = [m["label"] for m in comp.missing_information] + [x.title for x in conflicts if x.status != ConflictStatus.CLARIFIED]
    return {
        "reference": case.reference, "prepared_at": ctx.at.isoformat(), "banner": BANNER, "notice": NOTICE,
        "worker": {"ledger_id": w.ledger_id, "name": (w.full_name or w.alias) if share_identity else None, "identity_shared": share_identity, "identity_status": w.identity_status.value,
                   "language": w.preferred_language.value, "safe_contact": w.safe_contact, "district": case.district, "work_type": option_label(BY_KEY["work_type"], case.work_type, "en") if case.work_type else None},
        "summary": comp.ai_summary_en, "statement_language": comp.language.value, "translation_status": comp.translation_status, "worker_correction": comp.worker_correction_note, "worker_correction_en": beside(comp.worker_correction_note, comp.language.value),
        "timeline": [{"what": ev.description, "when": span(ev.date_earliest, ev.date_latest), "status": ev.verification_status.value, "source": ev.source_type.value, "uncertainty": ev.uncertainty}
                     for ev in db.scalars(select(EmploymentTimelineEvent).where(EmploymentTimelineEvent.case_id == case.id).order_by(EmploymentTimelineEvent.date_earliest.nulls_last()))],
        "timeline_note": hist.uncertainty if hist else None,
        "claims": [{"text": c.normalised_text, "status": c.status.value, "status_words": STATUS_WORDS[c.status], "reviewed_by_person": bool(c.reviewed_by_id), "rationale": c.reviewer_comment or c.rationale,
                    "unknowns": c.unknowns} for c in claims],
        "conflicts": [{"title": x.title, "summary": x.summary, "accounts": x.accounts, "status": x.status.value, "note": x.resolution_note, "questions": x.questions} for x in conflicts],
        "debt": {"results": fin.results, "discrepancies": [d["text"] for d in fin.discrepancies]} if fin else None,
        "evidence": [{"id": str(d.id), "kind": d.kind.value, "status": d.status.value, "issues": d.issues, "sha256": d.sha256} for d in shared], "evidence_held_back": len(docs) - len(shared),
        "provisions": relevant_provisions(db, a), "checklist": evidence_checklist(a, {d.kind.value for d in docs} | ({"STATEMENT"} if comp.original_statement else set())),
        "pathways": referral_pathways(a, case.immediate_danger), "open_questions": open_items, "assistance_requested": [option_label(BY_KEY["needs"], n, "en") for n in a.get("needs") or []],
        "priority": {"level": pr.level.value, "explanation": pr.explanation} if pr else None,
    }


def complaint_text(b: dict) -> str:
    """Draft complaint in plain, neutral language. Every statement is attributed; every figure comes from the brief."""
    L = [f"# Draft complaint: case {b['reference']}", f"> {BANNER}", "", "**To:** [the lawyer decides the correct authority and procedure]", f"**On behalf of:** {b['worker']['name'] or 'the worker, name withheld (' + b['worker']['ledger_id'] + ')'}",
         f"**District:** {b['worker']['district'] or 'not stated'}", "", "## 1. What the worker reports", b["summary"] or "No summary.", ""]
    if b["worker_correction"]:
        L += [f"The worker added this correction: {b['worker_correction']}", *([f"In English: {b['worker_correction_en']}"] if b.get("worker_correction_en") else []), ""]
    L += ["## 2. Work history", b["timeline_note"] or "", *(f"- {x['what']}: {x['when']} ({x['status'].replace('_', ' ').lower()})" for x in b["timeline"]), "", "## 3. Claims and how far each has been checked"]
    L += [f"- {c['text']} **{c['status_words']}**" + ("" if c["reviewed_by_person"] else " (suggested by software, not yet reviewed)") for c in b["claims"]] or ["- None recorded."]
    L += ["", "## 4. Money"]
    if b["debt"]:
        r = b["debt"]["results"]
        L += [f"- Advance the worker reports: {rs(r['worker_reported']['first_advance'])}", f"- Debt said to be claimed now: {rs(r['worker_reported']['claimed_debt'])}",
              f"- Balance from adding up the recorded entries: {rs(r['calculated']['balance_all_rows'])}", *(f"- {d}" for d in b["debt"]["discrepancies"]), *(f"- {m}" for m in r["missing"]), "", r["notice"]]
    L += ["", "## 5. Points where accounts differ"]
    L += [f"- {x['title']}. {x['summary']} " + "; ".join(f"{y['who']}: {y['value']}" for y in x["accounts"]) + "." for x in b["conflicts"]] or ["- None found so far. Different accounts would be listed here."]
    L += ["", "## 6. Provisions that may be relevant", "A lawyer must decide whether any of these apply."]
    L += [f"- **{p['citation']}** ({p['heading']}): {p['summary']}" + ("" if p["status"] == "CHECKED_OFFICIAL_SOURCE" else " *Source check needed.*") for p in b["provisions"] if p["act_code"] != "NADRA"]
    L += ["", "## 7. Evidence attached", *([f"- {e['kind'].replace('_', ' ').title()} (file fingerprint {e['sha256'][:12]})" for e in b["evidence"]] or ["- No evidence has been approved for sharing yet."])]
    if b["evidence_held_back"]:
        L.append(f"- {b['evidence_held_back']} file(s) are held back until a person approves them.")
    L += ["", "## 8. Open questions", *([f"- {q}" for q in b["open_questions"]] or ["- None listed."]), "", "## 9. Help requested", ", ".join(b["assistance_requested"]) or "Not stated.", "",
          "## 10. Approval", "Reviewed by: ____________________    Bar registration: ____________________    Date: ____________"]
    return "\n".join(L)


def save_draft(ctx: Ctx, kind: DraftKind, title: str, body: str, citations: list, referral_id=None) -> LegalDraft:
    for old in ctx.db.scalars(select(LegalDraft).where(LegalDraft.case_id == ctx.case.id, LegalDraft.kind == kind, LegalDraft.created_by_kind == ActorKind.AGENT, LegalDraft.status == DraftStatus.DRAFT)):
        old.status = DraftStatus.SUPERSEDED
    n = len(list(ctx.db.scalars(select(LegalDraft.id).where(LegalDraft.case_id == ctx.case.id, LegalDraft.kind == kind))))
    d = LegalDraft(case_id=ctx.case.id, referral_id=referral_id, kind=kind, title=title, body=body, version=n + 1, citations=citations, created_by_kind=ActorKind.AGENT)
    ctx.db.add(d)
    ctx.db.flush()
    return d


class DocumentAgent(Agent):
    code, name = "DOCUMENTS", "Complaint and Documentation Agent"

    def run(self, ctx: Ctx) -> Result:
        b = compile_brief(ctx)
        d = save_draft(ctx, DraftKind.LEGAL_COMPLAINT, f"Draft complaint {ctx.case.reference}", complaint_text(b), [p["citation"] for p in b["provisions"]])
        return Result({"draft_id": str(d.id), "version": d.version, "sections": 10, "open_questions": b["open_questions"], "human_approval_required": True, "sent_outside": False},
                      [("QUALITY", "Draft complaint is ready to be checked.")])


