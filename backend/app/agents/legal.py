"""Agent 7: Legal Assistance. Retrieval-grounded: it can only cite records that exist in the knowledge base."""
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import ConsentScope, KbStatus
from ..legal import retriever
from ..llm.client import LLMClient
from ..models import Case, LegalReference
from ..services.core import consent
from .base import Agent, Ctx, Result

NOTICE = "This is legal information to help a qualified lawyer. It is not legal advice or a decision."
S, P, T_, K, C_ = "SBLSA2015", "PPC1860", "PTPA2018", "SPECA2017", "CONST"

# reported fact -> provisions that MAY be relevant, and why. A lawyer decides whether they apply.
RELEVANCE: list[tuple[str, Any, list[tuple[str, str]]]] = [
    ("An advance or debt is linked to the work", lambda a: a.get("advance_taken") == "YES" or a.get("advance_amount") or a.get("balance_claimed"),
     [(S, "section 2"), (S, "section 4"), (S, "section 5"), (S, "section 6"), (S, "section 8"), (S, "section 11"), (C_, "Article 11")]),
    ("The worker says they cannot leave", lambda a: a.get("can_leave") in ("NO", "SOMETIMES"),
     [(C_, "Article 9"), (C_, "Article 15"), (S, "section 11"), (P, "section 343"), (P, "section 344"), (P, "section 374"), ("CRPC1898", "section 491")]),
    ("Children under 14 are reported to be working", lambda a: a.get("children_work") == "YES", [(K, "section 2"), (K, "section 3"), (K, "section 14"), (K, "section 17"), (C_, "Article 11"), (C_, "Article 25A")]),
    ("Pay is cut or held back", lambda a: a.get("wages_withheld") == "YES", [("SPWA2015", "section 15")]),
    ("Debt together with restricted movement or threats", lambda a: (a.get("advance_taken") == "YES" or a.get("balance_claimed")) and (a.get("can_leave") == "NO" or a.get("threats") == "YES"),
     [(T_, "section 3"), (T_, "section 6"), (T_, "section 12"), (T_, "section 13")]),
    ("Threats or violence are reported", lambda a: a.get("threats") == "YES", [(C_, "Article 14")]),
    ("Local bodies with a role", lambda a: True, [(S, "section 10"), (S, "section 15"), (S, "section 16"), (S, "section 17"), ("SPHRA2011", "section 4")]),
    ("Identity papers are missing or kept", lambda a: a.get("has_cnic") != "YES" or a.get("documents_held") == "YES", [("NADRA", "fresh registration")]),
]


def as_dict(x: LegalReference, why: list[str] | None = None) -> dict:
    return {"id": str(x.id), "citation": x.citation, "act_code": x.act_code, "act_name": x.act_name, "section": x.section, "heading": x.heading, "summary": x.summary, "exact_text": x.exact_text,
            "text_status": x.text_status.value, "status": x.status.value, "status_note": x.status_note, "source_url": x.source_url, "alt_source_urls": x.alt_source_urls,
            "issuing_authority": x.issuing_authority, "jurisdiction": x.jurisdiction, "effective_date": x.effective_date.isoformat() if x.effective_date else None, "document_version": x.document_version,
            "amendment_history": x.amendment_history, "last_verified_on": x.last_verified_on.isoformat() if x.last_verified_on else None, "retrieved_at": x.retrieved_at.isoformat() if x.retrieved_at else None,
            "topics": x.topics, "why": why or []}


def relevant_provisions(db: Session, answers: dict[str, Any]) -> list[dict]:
    refs = {(x.act_code, x.section): x for x in db.scalars(select(LegalReference).where(LegalReference.status != KbStatus.NOT_CITABLE))}
    why: dict[tuple[str, str], list[str]] = {}
    for reason, test, keys in RELEVANCE:
        if test(answers):
            for k in keys:
                if k in refs:
                    why.setdefault(k, []).append(reason)
    return [as_dict(refs[k], r) for k, r in why.items()]


def evidence_checklist(answers: dict[str, Any], kinds_present: set[str]) -> list[dict]:
    items = [("Worker's own statement, in the original language", True, "STATEMENT"), ("Ledger pages, receipts or thumb-printed papers", bool(answers.get("advance_taken") == "YES"), "LEDGER"),
             ("Wage notes or slips", answers.get("wages_withheld") == "YES", "WAGE_RECORD"), ("Photos of the workplace, only if it is safe", False, "PHOTO"),
             ("Medical record, if someone was hurt and agrees", answers.get("threats") == "YES", "MEDICAL"), ("Statement from a co-worker or relative, with consent and a safety check", False, "WITNESS"),
             ("Names and ages of children who work there (aliases are fine)", answers.get("children_work") == "YES", "CHILDREN")]
    return [{"item": t, "helpful_now": bool(h), "have": k in kinds_present} for t, h, k in items]


def referral_pathways(answers: dict[str, Any], danger: bool) -> list[dict]:
    out = []
    if danger:
        out.append({"to": "Emergency safety response", "why": "The worker reports danger now.", "who_decides": "NGO supervisor with the worker, straight away"})
    out.append({"to": "Lawyer on the legal team", "why": "To advise on the options below.", "who_decides": "NGO supervisor, with the worker's consent"})
    out.append({"to": "Deputy Commissioner or District Vigilance Committee", "why": "Both have a role under the 2015 Act. Check first that the district committee is active and safe to approach.", "who_decides": "Lawyer, with the worker's consent"})
    if answers.get("children_work") == "YES":
        out.append({"to": "Labour inspector or child protection body", "why": "Children are reported to be working.", "who_decides": "Lawyer and child-protection focal person"})
    if answers.get("wages_withheld") == "YES":
        out.append({"to": "Payment of wages authority", "why": "Pay is reported as cut or held back. A lawyer must check whether this work is covered.", "who_decides": "Lawyer"})
    out.append({"to": "Sindh Human Rights Commission", "why": "It can look into human rights violations and official negligence.", "who_decides": "Lawyer, with the worker's consent"})
    return out


def answer_question(db: Session, question: str, llm: LLMClient | None = None) -> dict:
    """Answer only from retrieved records. If nothing relevant is found, say so instead of guessing."""
    hits = [(x, s) for x, s in retriever.search(db, question, limit=6) if s >= retriever.MIN_SCORE and retriever.coverage(question, x) >= 0.5]
    if hits and max(retriever.coverage(question, x) for x, _ in hits) < 0.6:
        hits = []
    if hits:
        best = hits[0][1]
        hits = [(x, s) for x, s in hits if s >= best * 0.45]
        hits.sort(key=lambda p: (-round(retriever.coverage(question, p[0]), 2), -p[1]))
        hits = hits[:4]
    asked_rules = re.search(r"\brules?\b", question, re.I) and re.search(r"2021|bonded", question, re.I)
    not_citable = [as_dict(x) for x, _ in retriever.search(db, question, limit=8, include_not_citable=True) if x.status == KbStatus.NOT_CITABLE] if asked_rules else []
    if not hits:
        return {"answered": False, "answer": "No verified source in the knowledge base answers this. Please ask a qualified lawyer.", "sources": [], "not_citable": not_citable, "notice": NOTICE, "method": "retrieval"}
    text = "\n\n".join(f"[{i}] {x.citation}: {x.summary}" for i, (x, _) in enumerate(hits, 1))
    method, body = "retrieval", text
    if llm and llm.enabled:
        try:
            out = llm.complete("Answer the question using only the numbered records. Cite them like [1]. If they do not answer it, say so. Do not mention any other law.\n\n"
                               f"Question: {question}\n\nRecords:\n{text}")
            cited = {int(n) for n in re.findall(r"\[(\d+)\]", out)}
            if cited and max(cited) <= len(hits) and not retriever.unknown_citations(db, out):
                body, method = out, llm.mode
        except Exception:  # model unavailable or rejected: the retrieved records are still a complete answer
            pass
    warn = [x.citation for x, _ in hits if x.status == KbStatus.SECONDARY_SOURCE_ONLY]
    return {"answered": True, "answer": body, "sources": [as_dict(x) for x, _ in hits], "not_citable": not_citable, "needs_checking": warn, "notice": NOTICE, "method": method}


def legal_overview(db: Session, case: Case, kinds: set[str]) -> dict:
    a = dict(case.complaint.structured) if case.complaint else {}
    return {"provisions": relevant_provisions(db, a), "checklist": evidence_checklist(a, kinds), "pathways": referral_pathways(a, case.immediate_danger),
            "worker_agreed_to_lawyers": bool(consent(db, case.id, ConsentScope.SHARE_WITH_LEGAL_TEAM)), "notice": NOTICE}


class LegalAgent(Agent):
    code, name = "LEGAL", "Legal Assistance Agent"

    def run(self, ctx: Ctx) -> Result:
        prov = relevant_provisions(ctx.db, ctx.answers)
        flagged = [p["citation"] for p in prov if p["status"] != KbStatus.CHECKED_OFFICIAL_SOURCE.value]
        return Result({"possibly_relevant": [{"citation": p["citation"], "why": p["why"]} for p in prov], "needs_lawyer_source_check": flagged,
                       "pathways": [p["to"] for p in referral_pathways(ctx.answers, ctx.case.immediate_danger)], "verdict": None, "notice": NOTICE},
                      [("DOCUMENTS", f"{len(prov)} provision(s) may be relevant; {len(flagged)} need a source check.")])
