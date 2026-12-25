"""Agent 4: Claim Verification. Looks at one claim at a time, never at the person.

There is no truthfulness score anywhere in this system. The agent can only PROPOSE a status, and it can never propose
DISPROVED: only a named person can record that, with a written reason (also enforced by a database constraint).
"""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, select

from ..enums import ActorKind, ClaimCategory, ClaimStatus, DataSource, RecordKind, ReviewState, SourceRelation, SourceType, TxnKind
from ..models import CaseRecord, Claim, ClaimSource, ClaimVerificationAssessment, DebtTransaction, FinancialAnalysis, WitnessStatement
from ..services import textnorm as tn
from ..services.core import rs
from .base import Agent, Ctx, Result
from .compare import CATEGORY_OF

C, R, ST = ClaimCategory, SourceRelation, SourceType


@dataclass
class Src:
    relation: SourceRelation
    independent: bool
    confirmed: bool


def propose(sources: list[Src]) -> tuple[ClaimStatus, str]:
    """The whole decision rule, in one place."""
    sup = [s for s in sources if s.relation == R.SUPPORTS]
    con = [s for s in sources if s.relation == R.CONTRADICTS]
    if sup and con:
        return ClaimStatus.CONFLICTING, "Some information supports this claim and some differs from it. A person needs to clarify it."
    if con:
        return ClaimStatus.CONFLICTING, "Another source gives different information. That is a question to clarify, not proof that anyone is dishonest."
    if any(s.independent and s.confirmed for s in sup):
        return ClaimStatus.SUPPORTED, "At least one separate source, checked by a person, agrees with this claim."
    if sup:
        return ClaimStatus.PARTIALLY_SUPPORTED, "Something agrees with this claim, but it is not yet checked by a person or not fully separate from the worker."
    return ClaimStatus.UNVERIFIED, "No other information yet. Unverified means not checked; missing documents do not count against the worker."


def _amount_relation(claimed: Decimal, found: Decimal) -> SourceRelation:
    return R.SUPPORTS if abs(claimed - found) <= claimed * Decimal("0.01") else R.CONTRADICTS


class ClaimAgent(Agent):
    code, name = "CLAIMS", "Claim Verification Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case, a = ctx.db, ctx.case, ctx.answers
        claims = list(db.scalars(select(Claim).where(Claim.case_id == case.id).order_by(Claim.created_at)))
        db.execute(delete(ClaimSource).where(ClaimSource.claim_id.in_([c.id for c in claims]), ClaimSource.added_by_kind == ActorKind.AGENT))
        db.flush()
        txns = list(db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id, DebtTransaction.review_state != ReviewState.REJECTED)
                               .order_by(DebtTransaction.txn_date.nulls_last(), DebtTransaction.line_no)))
        witnesses = list(db.scalars(select(WitnessStatement).where(WitnessStatement.case_id == case.id)))
        records = list(db.scalars(select(CaseRecord).where(CaseRecord.case_id == case.id).order_by(CaseRecord.created_at)))
        fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
        story_amounts = tn.find_amounts(case.complaint.original_statement or "") if case.complaint else []
        summary = []
        for c in claims:
            db.expire(c, ["sources"])
            methods = ["Interview consistency"]
            for s in self._sources(c, txns, witnesses, records, fin, story_amounts, a, methods):
                db.add(s)
            db.flush()
            db.expire(c, ["sources"])
            srcs = [Src(s.relation, s.is_independent, s.human_confirmed) for s in c.sources]
            proposed, why = propose(srcs)
            if c.proposed_status != proposed or c.rationale is None:
                db.add(ClaimVerificationAssessment(claim_id=c.id, actor_kind=ActorKind.AGENT, actor_label=self.name, previous_status=c.status.value, new_status=proposed.value,
                                                   is_proposal=True, methods=methods, rationale=why))
            c.proposed_status, c.rationale = proposed, why
            if c.reviewed_by_id is None:
                c.status = proposed  # shown in the interface as "suggested, waiting for a person"
            summary.append({"claim": c.normalised_text, "proposed": proposed.value, "waiting_for_person": c.reviewed_by_id is None})
        counts = {s.value: sum(1 for x in summary if x["proposed"] == s.value) for s in ClaimStatus}
        return Result({"claims": summary, "counts": counts, "judgement_about_worker": None, "complaint_rejected": False},
                      [("CONFLICTS", f"{counts['CONFLICTING']} claim(s) have differing accounts."), ("LEGAL", "Claim statuses are ready.")])

    def _sources(self, c: Claim, txns, witnesses, records, fin, story_amounts, a, methods) -> list[ClaimSource]:
        out: list[ClaimSource] = []

        def add(stype, rel, text, *, indep=False, conf=False, amount=None, value=None, ev=None, wit=None):
            out.append(ClaimSource(claim_id=c.id, source_type=stype, relation=rel, is_independent=indep, human_confirmed=conf, description=text, value_amount=amount, value_text=value,
                                   evidence_id=ev, witness_id=wit, added_by_kind=ActorKind.AGENT))

        q = {C.ADVANCE_AMOUNT: "advance_amount", C.DEBT_BALANCE: "balance_claimed", C.EMPLOYMENT_START: "start_year", C.WAGE_RATE: "wage_amount"}.get(c.category)
        if q and q in a.get("corrected_answers", []):
            add(ST.WORKER_INTERVIEW, R.CONTEXT, "The worker corrected this answer before sending. Both versions are kept. A correction is not a contradiction.")
        if c.category in (C.ADVANCE_AMOUNT, C.DEBT_BALANCE) and c.value_amount and story_amounts:
            if c.value_amount in story_amounts:
                add(ST.WORKER_INTERVIEW, R.CONTEXT, "The worker's own account mentions the same amount.", amount=c.value_amount)
            elif c.category == C.ADVANCE_AMOUNT:
                add(ST.WORKER_INTERVIEW, R.CONTEXT, f"The worker's own account mentions other amounts ({', '.join(rs(x) for x in story_amounts)}). Ask what each one refers to.")
        if c.category in (C.ADVANCE_AMOUNT, C.DEBT_BALANCE) and c.value_amount:
            kind = TxnKind.ADVANCE if c.category == C.ADVANCE_AMOUNT else TxnKind.STATED_BALANCE
            hits = [x for x in txns if x.kind == kind and x.source == DataSource.DOCUMENT_EXTRACTED]
            if hits:
                methods.append("Document comparison")
                x = hits[0] if kind == TxnKind.ADVANCE else hits[-1]
                ok = x.review_state in (ReviewState.CONFIRMED, ReviewState.CORRECTED)
                add(ST.LEDGER_OCR, _amount_relation(c.value_amount, x.amount), f"The uploaded record shows {rs(x.amount)}" + (f" on {x.txn_date:%d %b %Y}" if x.txn_date else "")
                    + (". Reading checked by a person." if ok else ". Read by OCR, not yet checked by a person."), indep=True, conf=ok, amount=x.amount, ev=x.evidence_id)
            calc = fin and fin.results["calculated"]["balance_all_rows"]
            if c.category == C.DEBT_BALANCE and calc is not None:
                methods.append("Mathematical check")
                same = Decimal(calc) == c.value_amount
                add(ST.CALCULATION, R.CONTEXT, f"The recorded entries add up to {rs(calc)}." + ("" if same else f" That is {rs(abs(Decimal(calc) - c.value_amount))} different from the claimed debt."), amount=Decimal(calc))
        for w in witnesses:
            if w.topic != c.category:
                continue
            methods.append("Witness corroboration")
            stype = ST.FAMILY_STATEMENT if w.relationship_to_worker == "FAMILY" else ST.EMPLOYER_RECORD if w.relationship_to_worker == "EMPLOYER_SIDE" else ST.WITNESS_STATEMENT
            rel, text = w.relation or R.CONTEXT, f"{w.witness_alias} spoke about this, with consent."
            if w.value_amount is not None and c.value_amount:
                rel, text = _amount_relation(c.value_amount, w.value_amount), f"{w.witness_alias} recalls {rs(w.value_amount)}."
            elif w.value_year and c.date_earliest and c.date_latest:
                rel = R.SUPPORTS if c.date_earliest.year <= w.value_year <= c.date_latest.year else R.CONTRADICTS
                text = f"{w.witness_alias} recalls about {w.value_year}."
            add(stype, rel, text, indep=w.is_independent, conf=True, amount=w.value_amount, value=str(w.value_year) if w.value_year else None, wit=w.id)
        for r in records:
            for topic, v in r.figures.items():
                if CATEGORY_OF.get(topic) != c.category:
                    continue
                employer = r.kind == RecordKind.EMPLOYER_RECORD
                stype, who = (ST.EMPLOYER_RECORD, "The employer's record") if employer else (ST.PREVIOUS_CASE, "An earlier interview")
                methods.append("Employer record" if employer else "Earlier interviews")
                if c.category == C.EMPLOYMENT_START and c.date_earliest and c.date_latest:
                    rel = R.SUPPORTS if c.date_earliest.year - 1 <= int(v) <= c.date_latest.year + 1 else R.CONTRADICTS
                    add(stype, rel, f"{who} ({r.title}) says about {v}.", indep=employer, conf=True, value=str(v), ev=r.evidence_id)
                elif c.value_amount and c.category in (C.ADVANCE_AMOUNT, C.DEBT_BALANCE, C.WAGE_RATE):
                    add(stype, _amount_relation(c.value_amount, Decimal(str(v))), f"{who} ({r.title}) says {rs(v)}.", indep=employer, conf=True, amount=Decimal(str(v)), ev=r.evidence_id)
        if c.category == C.EMPLOYMENT_START:
            first = next((x for x in txns if x.txn_date and x.source == DataSource.DOCUMENT_EXTRACTED), None)
            if first:
                methods.append("Document comparison")
                ok = first.review_state in (ReviewState.CONFIRMED, ReviewState.CORRECTED)
                early = c.date_earliest and first.txn_date < c.date_earliest
                add(ST.DATED_DOCUMENT, R.CONTRADICTS if early else R.CONTEXT, f"The earliest dated entry is {first.txn_date:%d %b %Y}" + (", before the remembered start." if early else ". Work may have started before the first entry."),
                    indep=True, conf=ok, ev=first.evidence_id)
        methods[:] = list(dict.fromkeys(methods))
        return out


def human_decision(db, claim: Claim, user, status: ClaimStatus, comment: str) -> None:
    db.add(ClaimVerificationAssessment(claim_id=claim.id, actor_kind=ActorKind.STAFF, actor_id=user.id, actor_label=f"{user.full_name} ({user.role.name})", previous_status=claim.status.value,
                                       new_status=status.value, is_proposal=False, methods=["Human review"], rationale=comment))
    from ..clock import now

    claim.status, claim.reviewed_by_id, claim.reviewed_at, claim.reviewer_comment = status, user.id, now(), comment


