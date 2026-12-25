"""A complaint summary anyone can read in a minute. Built from stored answers and checks; every line can be traced to one of them."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import PAKISTAN
from ..enums import ClaimStatus, ReviewStatus, ReviewType
from ..models import Case, Claim, EmploymentHistory, EvidenceDocument, FinancialAnalysis, HumanReview, LegalReferral
from ..services.core import rs
from ..services.english import beside, foreign, language_of
from ..services.questions import BY_KEY, option_label
from .compare import seven_sources
from .documents import span


def soft(x: str) -> str:
    """Small first letter inside a sentence, but CNIC stays CNIC."""
    return x if x[:2].isupper() else x[:1].lower() + x[1:]


def complaint_summary(db: Session, case: Case) -> dict:
    a, comp = dict(case.complaint.structured), case.complaint
    lab = lambda key, v: option_label(BY_KEY[key], v, "en")  # noqa: E731
    many = lambda key: ", ".join(soft(lab(key, x)) for x in a.get(key) or [])  # noqa: E731
    hist = db.scalar(select(EmploymentHistory).where(EmploymentHistory.case_id == case.id))
    fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
    claims = list(db.scalars(select(Claim).where(Claim.case_id == case.id)).unique())
    docs = list(db.scalars(select(EvidenceDocument.id).where(EvidenceDocument.case_id == case.id, EvidenceDocument.deleted_at.is_(None))))
    cmp = seven_sources(db, case)
    parts: list[dict] = []

    def part(title: str, *lines: str | None) -> None:
        keep = [x for x in lines if x]
        if keep:
            parts.append({"title": title, "lines": keep})

    if case.immediate_danger:
        part("Danger", "The worker reported danger. This comes before everything else.")
    part("Who and where", f"{lab('work_type', case.work_type) if case.work_type else 'Work not stated'}, {case.district or 'district not stated'}.", f"{a['family_size']} people in the family." if a.get("family_size") else None,
         f"About {a['current_age']} years old." if a.get("current_age") else None)
    part("Since when", f"Work began {span(hist.start_earliest, hist.start_latest)}." if hist and (hist.start_earliest or hist.start_latest) else "The worker does not remember when it began.", "This date comes from memory and is approximate." if hist and hist.start_precision.value != "EXACT_DOCUMENTED" else None)
    r = fin.results if fin else None
    part("The money", f"First advance: {rs(a['advance_amount'])}, by the worker's memory." if a.get("advance_amount") else "An advance was taken. The amount is not known." if a.get("advance_taken") == "YES" else None,
         f"Debt they are told they owe now: {rs(a['balance_claimed'])}." if a.get("balance_claimed") else None,
         f"The entries on the papers add up to {rs(r['calculated']['balance_all_rows'])}." if r and r["calculated"]["balance_all_rows"] is not None else None,
         f"That is {rs(abs(float(r['disputed']['claimed_minus_calculated'])))} apart from the debt they are told they owe." if r and r["disputed"]["claimed_minus_calculated"] not in (None, "0") else None,
         f"Pay: {rs(a['wage_amount'])}" + (f" per {lab('wage_unit', a['wage_unit']).lower()}." if a.get("wage_unit") else ".") if a.get("wage_amount") else None,
         (f"About {rs(a['withheld_amount'])} is held back each month." if a.get("withheld_amount") else "Pay is cut or held back.") if a.get("wages_withheld") == "YES" else None)
    part("Freedom and safety", {"NO": "They may not leave.", "SOMETIMES": "They may leave only sometimes.", "YES": "They are free to leave."}.get(a.get("can_leave") or ""), f"If they try to leave: {many('leave_consequence')}." if a.get("leave_consequence") else None,
         "Someone hurt or threatened them." if a.get("threats") == "YES" else None, (f"The employer keeps their papers: {many('documents_which')}." if a.get("documents_which") else "The employer keeps their papers.") if a.get("documents_held") == "YES" else None,
         (f"{a['children_count']} children under 14 work there." if a.get("children_count") else "Children under 14 work there.") if a.get("children_work") == "YES" else None)
    part("What they ask for", f"{many('needs')[:1].upper()}{many('needs')[1:]}." if a.get("needs") else "They have not asked for anything specific yet.")
    good = sum(1 for c in claims if c.status in (ClaimStatus.SUPPORTED, ClaimStatus.PARTIALLY_SUPPORTED))
    part("What has been checked", f"{good} of {len(claims)} facts have something that supports them." if claims else None, f"{len(docs)} file(s) given." if docs else "No papers. That is common and does not weaken the complaint.",
         f"The sources differ on: {', '.join(x['label'].lower() for x in cmp['rows'] if x['state'] == 'DIFFERENT')}. Nobody has been judged right or wrong." if cmp["different"] else None)
    part("Not known yet", ", ".join(m["label"] for m in comp.missing_information) + "." if comp.missing_information else None)
    ok = db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.CASE_APPROVAL).order_by(HumanReview.created_at.desc()).limit(1))
    ref = db.scalar(select(LegalReferral).where(LegalReferral.case_id == case.id).order_by(LegalReferral.created_at.desc()).limit(1))
    part("Where the case is now", f"Checked and approved by {ok.decided_by.full_name} on {ok.decided_at.astimezone(PAKISTAN):%d %b %Y}." if ok and ok.status == ReviewStatus.APPROVED else "Waiting for a person to check it.",
         (f"With {ref.current_lawyer.full_name}." if ref.current_lawyer else "Waiting for a lawyer to be chosen.") if ref and not ref.closed_at else None)
    return {"reference": case.reference, "reported_on": case.submitted_at.isoformat(), "parts": parts, "own_language": {"language": comp.language.value, "lines": [x for x in (comp.ai_summary or "").splitlines() if x]}, "worker_added": comp.worker_correction_note, "worker_added_en": beside(comp.worker_correction_note, comp.language.value),
            "statement": comp.original_statement, "translation": comp.translation_en or beside(comp.original_statement, comp.language.value) or None, "translated_by_person": comp.translation_status == "HUMAN_TRANSLATED"}


def as_text(s: dict) -> str:
    L = [f"# Complaint summary, {s['reference']}", ""]
    for p in s["parts"]:
        L += [f"## {p['title']}", *p["lines"], ""]
    if s["worker_added"]:
        L += ["## The worker added", s["worker_added"], *([f"**In English:** {s['worker_added_en']}"] if s["worker_added_en"] else []), ""]
    if s["statement"]:
        L += ["## In the worker's own words", f"@{language_of(s['statement'], s['own_language']['language']) if foreign(s['statement']) else 'en'} " + s["statement"].replace("\n", " "), ""]
    if s["translation"]:
        L += ["**In English:** " + s["translation"] + ("" if s["translated_by_person"] else " *(computer translation, compare it with the original)*"), ""]
    if s["own_language"]["language"] != "en" and s["own_language"]["lines"]:
        L += ["## Summary in the worker's language", *(f"@{s['own_language']['language']} {x}" for x in s["own_language"]["lines"])]
    return "\n".join(L)
