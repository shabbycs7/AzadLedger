"""Agent 13: Quality Assurance and Safety. Checks what other agents produce before a person sees it."""
import re
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import ClaimStatus, ConflictStatus, DraftStatus, FilingStatus, KbStatus, ReviewStatus, ReviewType
from ..legal import retriever
from ..llm.client import CNIC, PHONE
from ..models import (Case, CaseRecord, Claim, CourtFilingRecord, DebtRecord, DebtTransaction, EvidenceConflict, FinancialAnalysis, HumanReview, LegalDraft, LegalReference, LegalReferral, WageRecord)
from ..services.textnorm import ascii_digits
from .base import Agent, Ctx, Result

JUDGEMENT = re.compile(r"\b(liar|lying|lied|untruthful|truthfulness|credibility score|dishonest|fraudster|fraudulent|is guilty|are guilty|guilty of)\b", re.I)
FALSE_FILING = re.compile(r"\b(has been|have been|was|were|is)\s+(already\s+)?(filed|lodged|submitted)\s+(in|with|before|to)\s+(the\s+)?(high court|court|magistrate|commissioner|department|minister)", re.I)
RUPEES = re.compile(r"Rs\.?\s*([\d,]+(?:\.\d+)?)")


def known_amounts(db: Session, case: Case) -> set[Decimal]:
    vals: set[Decimal] = set()

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and re.fullmatch(r"-?\d+(\.\d+)?", x):
            vals.add(abs(Decimal(x)))
        elif isinstance(x, str):
            vals.update(Decimal(m.replace(",", "")) for m in RUPEES.findall(x))

    fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
    if fin:
        walk(fin.results)
        walk(fin.discrepancies)
    for c in db.scalars(select(Claim).where(Claim.case_id == case.id)):
        vals.update(v for v in [c.value_amount, *(s.value_amount for s in c.sources)] if v is not None)
        for s in c.sources:
            walk(s.description)
    vals.update(db.scalars(select(DebtTransaction.amount).where(DebtTransaction.case_id == case.id)))
    vals.update(v for w in db.scalars(select(WageRecord).where(WageRecord.case_id == case.id)) for v in (w.rate_amount, w.amount_paid) if v is not None)
    for r in db.scalars(select(CaseRecord).where(CaseRecord.case_id == case.id)):
        walk(r.figures)
    for x in db.scalars(select(LegalReference)):  # penalties quoted from the knowledge base
        vals.update(Decimal(m.replace(",", "")) for m in RUPEES.findall(x.summary))
    return {v.normalize() for v in vals}


def check_text(db: Session, case: Case, text: str, *, share_identity: bool = False, ai_written: bool = True) -> list[dict]:
    out: list[dict] = []

    def add(level: str, check: str, message: str) -> None:
        out.append({"level": level, "check": check, "message": message})

    plain = ascii_digits(text)
    for m in {x.lower() for x in JUDGEMENT.findall(text)}:
        add("BLOCK" if ai_written else "WARN", "Neutral language", f"Uses the phrase '{m}'. Honesty and guilt are for people and courts to decide.")
    bad = retriever.unknown_citations(db, text)
    if bad:
        add("BLOCK", "Citations", f"Refers to provisions that are not in the legal knowledge base: {', '.join(bad)}.")
    for x in db.scalars(select(LegalReference).where(LegalReference.status != KbStatus.CHECKED_OFFICIAL_SOURCE)):
        if x.citation.lower() in text.lower() or (x.status == KbStatus.NOT_CITABLE and x.act_name.lower() in text.lower()):
            add("BLOCK" if x.status == KbStatus.NOT_CITABLE else "WARN", "Source status", f"{x.citation}: {x.status_note or 'compare with the official text'}")
    if CNIC.search(plain):
        add("BLOCK", "Private information", "Contains what looks like a CNIC number.")
    w = case.worker
    if not share_identity:
        if PHONE.search(plain):
            add("BLOCK", "Private information", "Contains a phone number, but the worker has not agreed to share it.")
        if w.full_name and w.full_name.lower() in text.lower():
            add("BLOCK", "Private information", "Contains the worker's real name, but the worker has not agreed to share it.")
    if w.exact_location and w.exact_location.lower() in text.lower():
        add("BLOCK", "Private information", "Contains the exact location.")
    known = known_amounts(db, case)
    strange = sorted({m for m in RUPEES.findall(plain) if Decimal(m.replace(",", "")).normalize() not in known})
    if strange:
        add("BLOCK" if ai_written else "WARN", "Amounts", f"Amounts not found in the case file: {', '.join('Rs. ' + s for s in strange)}.")
    filed = db.scalar(select(CourtFilingRecord).join(LegalReferral, LegalReferral.id == CourtFilingRecord.referral_id)
                      .where(LegalReferral.case_id == case.id, CourtFilingRecord.status == FilingStatus.CONFIRMED_SUBMITTED).limit(1))
    if FALSE_FILING.search(text) and not filed:
        add("BLOCK", "Filing status", "Says something was filed or submitted, but no confirmed filing is recorded.")
    return out


class QualityAgent(Agent):
    code, name = "QUALITY", "Quality Assurance and Safety Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case = ctx.db, ctx.case
        findings: list[dict] = []
        if case.complaint and case.complaint.ai_summary_en:
            findings += [{**f, "where": "Staff summary"} for f in check_text(db, case, case.complaint.ai_summary_en)]
        for d in db.scalars(select(LegalDraft).where(LegalDraft.case_id == case.id, LegalDraft.status == DraftStatus.DRAFT)):
            res = check_text(db, case, d.body, ai_written=d.created_by_kind.value == "AGENT")
            d.quality_findings = res
            findings += [{**f, "where": d.title} for f in res]
            unresolved = db.scalar(select(EvidenceConflict).where(EvidenceConflict.case_id == case.id, EvidenceConflict.status != ConflictStatus.CLARIFIED).limit(1))
            if unresolved and "do not agree" not in d.body and "different" not in d.body.lower():
                findings.append({"level": "BLOCK", "check": "Open conflicts", "message": "Differing accounts are not mentioned.", "where": d.title})
        # recalculate the debt figures independently of the stored result
        fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
        if fin and fin.results["timeline"]:
            total = sum((Decimal(x["amount"]) * (1 if x["kind"] in ("ADVANCE", "INTEREST_OR_CHARGE") else -1 if x["kind"] in ("REPAYMENT", "DEDUCTION") else 0) for x in fin.results["timeline"]), Decimal(0))
            stored = fin.results["calculated"]["balance_all_rows"]
            if stored is not None and Decimal(stored) != total:
                findings.append({"level": "BLOCK", "check": "Arithmetic", "message": "The stored balance does not match a fresh calculation.", "where": "Debt report"})
        debt = db.scalar(select(DebtRecord).where(DebtRecord.case_id == case.id))
        checks = ["Neutral language", "Citations", "Source status", "Private information", "Amounts", "Filing status", "Open conflicts", "Arithmetic", "Human-only decisions"]
        for c in db.scalars(select(Claim).where(Claim.case_id == case.id, Claim.status == ClaimStatus.DISPROVED, Claim.reviewed_by_id.is_(None))):
            findings.append({"level": "BLOCK", "check": "Human-only decisions", "message": "A claim was marked disproved without a reviewer.", "where": c.normalised_text})
        blocks = [f for f in findings if f["level"] == "BLOCK"]
        if blocks and not db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.QUALITY_CHECK, HumanReview.status == ReviewStatus.PENDING)):
            db.add(HumanReview(case_id=case.id, review_type=ReviewType.QUALITY_CHECK, title="Quality check found a problem", requested_by=self.name, reason="; ".join(f["message"] for f in blocks)[:1500],
                               context={"findings": blocks}))
        return Result({"checks_run": checks, "findings": findings, "blocking": len(blocks), "debt_record_present": bool(debt), "ready_for_person": True},
                      [("ORCHESTRATOR", f"{len(blocks)} blocking and {len(findings) - len(blocks)} advisory finding(s).")])
