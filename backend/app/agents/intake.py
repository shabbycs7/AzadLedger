"""Agent 1: Worker Intake. Leads the conversation and turns answers into a structured case, without adding facts.

What it understands from a free story is shown back to the worker with the words it came from, and is used only if they say it is right.
"""

import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..clock import now
from ..enums import ActorKind, ClaimCategory, ClaimStatus, ConsentScope, DataSource, EvidenceKind, IdentityStatus, Language, SourceRelation, SourceType
from ..models import (Case, CaseStatusHistory, Claim, ClaimSource, ClaimVerificationAssessment, Complaint, ConsentRecord, DebtRecord, EvidenceDocument,
                      IntakeAnswer, IntakeSession, WageRecord, Worker)
from ..security import hash_password, random_code
from ..services import english, facts
from ..services import textnorm as tn
from ..services.core import consent, rs
from ..services.phrases import say, when
from ..services.questions import BY_KEY, DONT_KNOW, QUESTIONS, STEP_OF, STEPS, Question, in_order, option_label, visible
from .base import Agent, Ctx, Result
from .employment import build_timeline


def answers_map(session: IntakeSession) -> dict[str, Any]:
    return {a.question_key: a.normalised.get("value") for a in session.answers if not a.superseded}


def answered_keys(session: IntakeSession) -> set[str]:
    return {a.question_key for a in session.answers if not a.superseded}


def next_question(session: IntakeSession, from_step: int = 1) -> Question | None:
    """The next useful question. Follow-ups appear only when an earlier answer calls for them."""
    values, done = answers_map(session), answered_keys(session)
    urgent = {"safe_contact", "phone"} if values.get("danger_now") == "YES" else set()
    for q in in_order(values):
        if q.key in done or (STEP_OF[q.key] < from_step and q.key not in urgent) or not visible(q, values):
            continue
        if q.kind == "facts" and not facts.pending(values, now().date()):
            continue
        return q
    return None


def progress(session: IntakeSession, q: Question | None) -> dict:
    """Where the worker is in the four steps, and how far through this one."""
    values, done = answers_map(session), answered_keys(session)
    step = STEP_OF[q.key] if q else len(STEPS)
    todo = [x for x in QUESTIONS if STEP_OF[x.key] == step and visible(x, values) and (x.kind != "facts" or x.key in done or facts.pending(values, now().date()))]
    return {"step": step, "steps": len(STEPS), "answered": len([x for x in todo if x.key in done]), "total": len(todo)}


def render_question(q: Question, lang: str, answers: dict[str, Any]) -> dict:
    out = {"key": q.key, "step": STEP_OF[q.key], "kind": q.kind, "text": q.text[lang], "help": q.help[lang] if q.help else None, "options": [{"code": c, "label": lab[lang]} for c, lab in q.options]}
    if q.kind == "facts":
        out["facts"] = [describe_fact(f, lang) for f in facts.pending(answers, now().date())]
    return out


def describe_fact(f: dict, lang: str) -> dict:
    """What was understood, in words, next to the sentence it came from."""
    q = BY_KEY[f["key"]]
    v = rs(f["value"]) if q.kind == "amount" else option_label(q, f["value"], lang) if q.options else say("about", lang, y=f["value"]) if q.kind == "year" else str(f["value"])
    if f.get("unit"):
        v += f" / {option_label(BY_KEY['wage_unit'], f['unit'], lang)}"
    return {"key": f["key"], "label": q.summary[lang] if q.summary else q.text[lang], "value": v, "quote": f["quote"]}


def confirm_facts(db: Session, session: IntakeSession, right: list[str]) -> None:
    """Store only what the worker said is right. Everything else is asked in the normal way."""
    for f in facts.pending(answers_map(session), now().date()):
        if f["key"] not in right:
            continue
        keep = [(f["key"], f["value"])]
        if f["key"] == "advance_amount":
            keep.append(("advance_taken", "YES"))
        if f.get("unit"):
            keep.append(("wage_unit", f["unit"]))
        for key, value in keep:
            q = BY_KEY[key]
            if key in answered_keys(session):
                continue
            db.add(IntakeAnswer(session=session, question_key=key, question_shown=q.text[session.language.value], original_answer=f["quote"], choice=value if q.options else None,
                                normalised={"value": value, "from_story": True}, input_method="STORY"))
    db.flush()


def normalise(q: Question, text: str | None, choice: str | list[str] | None) -> dict[str, Any]:
    """Turn an answer into a value. If it cannot be read with certainty, value stays None and the original words are kept."""
    codes = {c for c, _ in q.options}
    if q.kind in ("choice", "select"):
        return {"value": choice if choice in codes else None}
    if q.kind in ("multi", "facts"):
        codes = codes or set(BY_KEY)
        picked = choice if isinstance(choice, list) else [choice] if choice else []
        return {"value": [c for c in picked if c in codes]}
    if not text or not text.strip():
        return {"value": None}
    if q.kind == "amount":
        v = tn.parse_amount(text)
        return {"value": str(v) if v is not None else None, "unclear": v is None}
    if q.kind == "number":
        v = tn.parse_small_int(text)
        return {"value": v, "unclear": v is None}
    if q.kind == "year":
        v = tn.parse_year(text)
        return {"value": v, "unclear": v is None}
    if q.kind == "story":
        return {"value": text, "topics": sorted(tn.find_topics(text))}
    return {"value": text.strip()}


def record_answer(db: Session, session: IntakeSession, key: str, *, text: str | None = None, choice: str | list[str] | None = None,
                  method: str = "TEXT", correction: bool = False) -> IntakeAnswer:
    q = BY_KEY[key]
    for old in session.answers:
        if old.question_key == key and not old.superseded:
            old.superseded = True  # the earlier answer is kept
            correction = True
    if method in ("SKIPPED", "DONT_KNOW"):
        text, choice = None, None
    norm = normalise(q, text, choice) if method not in ("SKIPPED", "DONT_KNOW") else {"value": None}
    chosen = ",".join(choice) if isinstance(choice, list) else choice
    row = IntakeAnswer(session=session, question_key=key, question_shown=q.text[session.language.value], original_answer=text, choice=chosen,
                       normalised=norm, input_method=method, is_correction=correction)
    db.add(row)
    if key == "story":  # a changed story may say something new
        for old in session.answers:
            if old.question_key == "story_facts" and not old.superseded:
                old.superseded = True
    if key == "story_facts":
        confirm_facts(db, session, norm["value"] or [])
    if key == "danger_now" and norm["value"] == "YES" or "IMMEDIATE_DANGER" in norm.get("topics", []):
        session.danger_flag = True
    if key == "danger_now" and norm["value"] == "NO" and correction:
        session.danger_flag = "IMMEDIATE_DANGER" in tn.find_topics(answers_map(session).get("story") or "")
    db.flush()
    return row


def display(q: Question, a: IntakeAnswer, lang: str) -> str:
    v = a.normalised.get("value")
    if a.input_method in ("SKIPPED", "DONT_KNOW"):
        return DONT_KNOW[lang]
    if q.kind == "multi":
        return "، ".join(option_label(q, c, lang) for c in v or []) if lang != "en" else ", ".join(option_label(q, c, lang) for c in v or [])
    if q.kind in ("choice", "select"):
        return option_label(q, v, lang) if v else (a.original_answer or "")
    if q.kind == "amount" and v is not None:
        return rs(v)
    return str(v) if v is not None else (a.original_answer or "")


def summary_lines(session: IntakeSession, lang: str) -> list[dict]:
    """The structured record. Every line is one of the worker's own answers and can be changed before sending."""
    latest = {a.question_key: a for a in session.answers if not a.superseded}
    out = []
    for q in QUESTIONS:
        a = latest.get(q.key)
        if not a or not q.summary or a.input_method == "SKIPPED":
            continue
        out.append({"key": q.key, "step": STEP_OF[q.key], "label": q.summary[lang], "value": display(q, a, lang), "corrected": a.is_correction, "unclear": bool(a.normalised.get("unclear")),
                    "unknown": a.input_method == "DONT_KNOW", "from_story": a.input_method == "STORY"})
    return out


def narrative(session: IntakeSession, lang: str, files: int = 0) -> list[str]:
    """A short summary to read or listen to. Fixed sentences filled with the worker's answers, so nothing can be added."""
    a = answers_map(session)
    out: list[str] = []

    def add(code: str, **kw) -> None:
        out.append(say(code, lang, **kw))

    def names(key: str) -> str:
        return ("، " if lang != "en" else ", ").join(option_label(BY_KEY[key], c, lang) for c in a.get(key) or [])

    if a.get("danger_now") == "YES":
        add("danger")
    work = option_label(BY_KEY["work_type"], a["work_type"], lang) if a.get("work_type") else None
    if work and a.get("district"):
        add("work_in", work=work, district=a["district"])
    elif work:
        add("work", work=work)
    elif a.get("district"):
        add("district", district=a["district"])
    t = build_timeline(a, now().date(), lang=lang)
    if t["clues"]:
        add("began", when=when(t["low"], t["high"], lang))
    if a.get("advance_amount"):
        add("advance", x=rs(a["advance_amount"]))
    elif a.get("advance_taken"):
        add("advance_unknown" if a["advance_taken"] == "YES" else "no_advance")
    if a.get("balance_claimed"):
        add("balance", x=rs(a["balance_claimed"]))
    if a.get("wage_amount"):
        unit = a.get("wage_unit")
        add("wage" if unit else "wage_only", x=rs(a["wage_amount"]), **({"unit": option_label(BY_KEY["wage_unit"], unit, lang).lower()} if unit else {}))
    if a.get("wages_withheld") == "YES":
        add("withheld_x", x=rs(a["withheld_amount"])) if a.get("withheld_amount") else add("withheld")
    if a.get("can_leave") in ("NO", "SOMETIMES"):
        add("cannot_leave" if a["can_leave"] == "NO" else "sometimes_leave")
    if a.get("threats") == "YES":
        add("threats")
    if a.get("documents_held") == "YES":
        add("papers_held_x", list=names("documents_which")) if a.get("documents_which") else add("papers_held")
    if a.get("children_work") == "YES":
        add("children_x", n=a["children_count"]) if a.get("children_count") else add("children")
    if a.get("family_size"):
        add("family", n=a["family_size"])
    if files:
        add("files", n=files)
    if a.get("needs"):
        add("needs", list=names("needs"))
    forgot = [q.summary[lang] for q in QUESTIONS if q.summary and any(x.question_key == q.key and not x.superseded and x.input_method == "DONT_KNOW" for x in session.answers)]
    if forgot:
        add("forgot", list=("، " if lang != "en" else ", ").join(forgot))
    return out


MISSING = {"advance_amount": "Size of the advance", "balance_claimed": "Debt the employer claims now", "wage_amount": "Rate of pay", "start_year": "Approximate start year",
           "start_age": "Age when work began", "district": "District", "work_type": "Type of work", "can_leave": "Whether the worker is free to leave",
           "documents_held": "Whether papers are being kept", "children_work": "Whether children under 14 work there", "story": "The worker's own account"}


def missing_information(answers: dict[str, Any], lang: str | None = None) -> list[dict]:
    """What is still not known. It never blocks a complaint. `lang` gives the worker's wording; staff see English."""
    skip = {"advance_amount"} if answers.get("advance_taken") == "NO" else set()
    if answers.get("start_year"):
        skip.add("start_age")
    return [{"key": k, "label": BY_KEY[k].summary[lang] if lang else v} for k, v in MISSING.items() if answers.get(k) in (None, "", []) and k not in skip]


def english_summary(answers: dict[str, Any], topics: list[str]) -> str:
    """Staff summary built from fixed sentences. 'Reported' is used throughout: nothing here is presented as proven."""
    s = []
    work = answers.get("work_type")
    where = f" in {answers['district']} district" if answers.get("district") else ""
    s.append(f"The worker reports work of this type: {option_label(BY_KEY['work_type'], work, 'en').lower() if work else 'not stated'}{where}.")
    if answers.get("start_year"):
        s.append(f"They recall starting in about {answers['start_year']}.")
    elif answers.get("start_age"):
        s.append(f"They recall being about {answers['start_age']} years old when they started.")
    if answers.get("advance_taken") == "YES" or answers.get("advance_amount"):
        s.append(f"They report an advance of {rs(answers['advance_amount'])}." if answers.get("advance_amount") else "They report taking an advance; the amount is not known.")
    if answers.get("balance_claimed"):
        s.append(f"They say the employer now claims {rs(answers['balance_claimed'])}.")
    if answers.get("wage_amount"):
        unit = option_label(BY_KEY["wage_unit"], answers.get("wage_unit") or "", "en").lower()
        s.append(f"They report pay of {rs(answers['wage_amount'])}" + (f" per {unit}." if unit else " (period not stated)."))
    for key, val, text in [("can_leave", "NO", "They say they are not free to leave."), ("threats", "YES", "They report being hurt or threatened."),
                           ("documents_held", "YES", "They say the employer is keeping identity papers."), ("wages_withheld", "YES", "They say pay is cut or held back."),
                           ("children_work", "YES", "They say children under 14 also work there."), ("danger_now", "YES", "They say they are in danger now.")]:
        if answers.get(key) == val:
            s.append(text)
    for key, text in [("leave_consequence", "If they try to leave, they say: {}."), ("documents_which", "Papers said to be kept: {}.")]:
        if answers.get(key):
            s.append(text.format(", ".join(option_label(BY_KEY[key], c, "en").lower() for c in answers[key])))
    if answers.get("withheld_amount"):
        s.append(f"They say about {rs(answers['withheld_amount'])} is cut each month.")
    if answers.get("children_count"):
        s.append(f"They count {answers['children_count']} children under 14 working there.")
    if topics:
        s.append("The written account also mentions: " + ", ".join(x.replace("_", " ").lower() for x in topics) + ".")
    return " ".join(s)


UNKNOWN_NEXT: dict[ClaimCategory, tuple[list[str], list[str]]] = {
    ClaimCategory.ADVANCE_AMOUNT: (["Exact amount and date of the first advance", "Whether later advances were added"],
                                   ["Ask who was present when the advance was given", "Ask for any ledger page, receipt or thumb-printed paper", "Ask whether anything was deducted at the start"]),
    ClaimCategory.DEBT_BALANCE: (["How the claimed balance was worked out"], ["Compare with ledger pages if they can be obtained safely", "List every repayment or deduction the worker remembers"]),
    ClaimCategory.EMPLOYMENT_START: (["The exact start date"], ["Use family events and known floods to narrow the range", "Check earlier NGO or school records"]),
    ClaimCategory.WAGE_RATE: (["Whether the rate changed over time"], ["Ask how pay was counted and by whom", "Ask a co-worker, with consent and a safety check"]),
    ClaimCategory.WAGES_WITHHELD: (["How much pay was cut or held back, and when"], ["Go through one normal month with the worker", "Look for wage slips or notes"]),
    ClaimCategory.MOVEMENT_RESTRICTION: (["Who prevents leaving and how"], ["Interview the worker in private", "Do not contact the employer about this"]),
    ClaimCategory.THREATS_OR_VIOLENCE: (["What happened, when, and who was involved"], ["Offer medical care first", "Record injuries only with consent", "Do not contact the person named"]),
    ClaimCategory.DOCUMENTS_HELD: (["Which papers are held and since when"], ["Record the document types, not copies of numbers", "Start replacement paperwork in parallel"]),
    ClaimCategory.CHILD_LABOUR: (["Ages of the children and the work they do"], ["Ask a child-protection focal person to lead", "Do not question children without a trained person"]),
    ClaimCategory.FAMILY_BOUND: (["Which relatives are covered by the same debt"], ["List family members at the site, using aliases if preferred"]),
    ClaimCategory.OTHER: ([], ["Ask the worker to explain in their own words"]),
}


def _claims(ctx_answers: dict[str, Any], session: IntakeSession, case: Case, topics: dict[str, list[str]]) -> list[Claim]:
    latest = {a.question_key: a for a in session.answers if not a.superseded}
    lang = session.language
    today = now().date()
    out: list[Claim] = []

    def wording(key: str) -> str:
        a = latest[key]
        shown = a.original_answer or display(BY_KEY[key], a, lang.value)
        return f"{a.question_shown} — {shown}"

    def add(cat: ClaimCategory, key: str, original: str, text: str, **kw) -> None:
        unknowns, steps = UNKNOWN_NEXT[cat]
        out.append(Claim(case_id=case.id, category=cat, original_wording=original, original_language=lang, normalised_text=text, generated_key=key,
                         unknowns=unknowns, next_steps=steps, status=ClaimStatus.UNVERIFIED, **kw))

    a = ctx_answers
    if a.get("advance_amount"):
        add(ClaimCategory.ADVANCE_AMOUNT, "advance", wording("advance_amount"), f"The worker or family received an advance of {rs(a['advance_amount'])}.",
            value_amount=Decimal(a["advance_amount"]), value_unit="PKR")
    if a.get("balance_claimed"):
        add(ClaimCategory.DEBT_BALANCE, "balance", wording("balance_claimed"), f"The employer says the debt is now {rs(a['balance_claimed'])}.",
            value_amount=Decimal(a["balance_claimed"]), value_unit="PKR")
    if a.get("wage_amount"):
        unit = a.get("wage_unit")
        add(ClaimCategory.WAGE_RATE, "wage", wording("wage_amount"), f"Pay is {rs(a['wage_amount'])} per {option_label(BY_KEY['wage_unit'], unit, 'en').lower() if unit else 'unstated period'}.",
            value_amount=Decimal(a["wage_amount"]), value_unit=unit)
    if a.get("start_year") or (a.get("start_age") and a.get("current_age")):
        key = "start_year" if a.get("start_year") else "start_age"
        year = a.get("start_year") or today.year - (a["current_age"] - a["start_age"])
        add(ClaimCategory.EMPLOYMENT_START, "start", wording(key), f"Work for this employer began in about {year}.")
    for key, val, cat, text in [
        ("can_leave", ("NO", "SOMETIMES"), ClaimCategory.MOVEMENT_RESTRICTION, "The worker is not free to leave the workplace at will."),
        ("threats", ("YES",), ClaimCategory.THREATS_OR_VIOLENCE, "Someone has hurt or threatened the worker."),
        ("documents_held", ("YES",), ClaimCategory.DOCUMENTS_HELD, "The employer is keeping the worker's identity papers."),
        ("children_work", ("YES",), ClaimCategory.CHILD_LABOUR, "Children under 14 work at the site."),
        ("wages_withheld", ("YES",), ClaimCategory.WAGES_WITHHELD, "Pay is cut or held back."),
        ("family_before", ("YES",), ClaimCategory.FAMILY_BOUND, "The worker's family worked for the same employer before them."),
    ]:
        if a.get(key) in val:
            add(cat, key, wording(key), text)
    covered = {c.category for c in out}
    for topic, sents in topics.items():  # things said in the story but not covered by a direct answer
        if topic in ClaimCategory.__members__ and ClaimCategory(topic) not in covered:
            add(ClaimCategory(topic), f"story:{topic}", " ".join(sents), f"The worker's account mentions: {topic.replace('_', ' ').lower()}.")
    return out


def submit(db: Session, session: IntakeSession, *, consents: dict[str, bool], correction_note: str | None = None, synthetic: bool = False) -> tuple[Case, str]:
    """Create the case after the worker has checked the summary. Returns the case and the one-time secret code."""
    a = answers_map(session)
    lang = session.language
    story = a.get("story")
    topics = tn.find_topics(story) if story else {}
    named = a.get("name_choice")
    has_id = {"YES": IdentityStatus.SELF_REPORTED_IDENTITY, "OTHER_PAPERS": IdentityStatus.ALTERNATIVE_DOCUMENTATION_AVAILABLE}.get(a.get("has_cnic") or "")
    status = has_id or (IdentityStatus.SELF_REPORTED_IDENTITY if named == "REAL_NAME" and a.get("name") else IdentityStatus.IDENTITY_NOT_PROVIDED)
    worker = Worker(ledger_id=f"AL-{random_code(4)}-{random_code(4)}", is_pseudonymous=named != "REAL_NAME", alias=a.get("name") if named == "NICKNAME" else None,
                    full_name=a.get("name") if named == "REAL_NAME" else None, phone=a.get("phone"), safe_contact=a.get("safe_contact") or "DO_NOT_CONTACT",
                    approx_age=a.get("current_age"), preferred_language=lang, identity_status=status, is_synthetic=synthetic)
    db.add(worker)
    db.flush()
    code = random_code(8)
    case = Case(reference=f"C{now().year % 100}-{random_code(6)}", access_code_hash=hash_password(code), worker_id=worker.id, immediate_danger=session.danger_flag,
                work_type=a.get("work_type"), district=a.get("district"), wants_legal_help="LEGAL" in (a.get("needs") or []), is_synthetic=synthetic, visitor_key=session.visitor_key, submitted_at=now())
    db.add(case)
    db.flush()
    case.worker = worker
    db.add(CaseStatusHistory(case_id=case.id, to_status=case.status.value, actor_label="Worker", note="Complaint submitted"))
    files = len([1 for k in db.scalars(select(EvidenceDocument.kind).where(EvidenceDocument.intake_session_id == session.id)) if k != EvidenceKind.VOICE])
    corrections = [{"question": x.question_key, "earlier": True} for x in session.answers if x.superseded]
    structured = {k: v for k, v in a.items() if k not in ("name", "phone", "story", "story_facts", "evidence")} | {"corrected_answers": sorted({c["question"] for c in corrections})}
    complaint = Complaint(case_id=case.id, language=lang, channel=session.channel, original_statement=story, translation_status="NOT_NEEDED" if not story or lang == Language("en") and not english.foreign(story) else "WAITING_FOR_TRANSLATION",
                          ai_summary="\n".join(narrative(session, lang.value, files)), ai_summary_en=english_summary(a, sorted(topics)),
                          worker_correction_note=correction_note, worker_confirmed_at=now(), structured=structured, missing_information=missing_information(a))
    db.add(complaint)
    case.complaint = complaint
    db.add(DebtRecord(case_id=case.id, worker_reported_advance=Decimal(a["advance_amount"]) if a.get("advance_amount") else None,
                      worker_reported_balance=Decimal(a["balance_claimed"]) if a.get("balance_claimed") else None))
    if a.get("wage_amount"):
        db.add(WageRecord(case_id=case.id, rate_amount=Decimal(a["wage_amount"]), rate_unit=a.get("wage_unit") or "NOT_STATED", source=DataSource.WORKER_REPORTED))
    for c in _claims(a, session, case, topics):
        db.add(c)
        db.flush()
        db.add(ClaimSource(claim_id=c.id, source_type=SourceType.WORKER_INTERVIEW, relation=SourceRelation.ORIGIN, description="Reported by the worker during intake.",
                           value_amount=c.value_amount, added_by_kind=ActorKind.WORKER))
        db.add(ClaimVerificationAssessment(claim_id=c.id, actor_kind=ActorKind.WORKER, actor_label="Worker intake", new_status=ClaimStatus.UNVERIFIED.value,
                                           is_proposal=False, methods=[], rationale="Recorded as reported. Unverified means not checked yet; it says nothing about honesty."))
    shown = {q: BY_KEY[q].text[lang.value] for q in ("consent_legal", "consent_identity")}
    for scope, granted, purpose in [
        (ConsentScope.STORE_AND_PROCESS_CASE, True, "Keep and work on this complaint."),
        (ConsentScope.SHARE_WITH_LEGAL_TEAM, a.get("consent_legal") == "YES", shown["consent_legal"]),
        (ConsentScope.SHARE_IDENTITY_WITH_LAWYER, a.get("consent_identity") == "YES", shown["consent_identity"]),
        (ConsentScope.EXTERNAL_AI_PROCESSING, bool(consents.get("external_ai")), "Use an outside AI service to translate or summarise, with names and numbers removed."),
    ]:
        db.add(ConsentRecord(worker_id=worker.id, case_id=case.id, scope=scope, granted=granted, purpose=purpose, method="WORKER_PORTAL", language=lang))
    for ev in db.scalars(select(EvidenceDocument).where(EvidenceDocument.intake_session_id == session.id)):
        ev.case_id = case.id
    session.case_id, session.status = case.id, "SUBMITTED"
    db.flush()
    audit.record(db, "case.submitted", kind=ActorKind.WORKER, label="Worker", entity=case, case_id=case.id, language=lang.value, pseudonymous=worker.is_pseudonymous)
    return case, code


def new_session(db: Session, language: Language, token_hash: str, channel: str = "WEB") -> IntakeSession:
    s = IntakeSession(id=uuid.uuid4(), token_hash=token_hash, language=language, channel=channel, expires_at=now() + timedelta(hours=24))
    db.add(s)
    db.flush()
    return s


class IntakeAgent(Agent):
    code, name = "INTAKE", "Worker Intake Agent"

    def run(self, ctx: Ctx) -> Result:
        c = ctx.case.complaint
        mode = "rules (mock mode)"
        notes = []
        if c.translation_status == "WAITING_FOR_TRANSLATION":
            if ctx.llm.allowed(bool(consent(ctx.db, ctx.case.id, ConsentScope.EXTERNAL_AI_PROCESSING))):
                w = ctx.case.worker
                try:
                    c.translation_en = ctx.llm.grounded("Translate this worker's report into plain English. Keep every detail. Add nothing.", c.original_statement or "",
                                                        names=[w.full_name or "", w.alias or ""])
                    c.translation_status, mode = "MACHINE_UNVERIFIED", ctx.llm.mode
                except Exception as exc:  # a failed or rejected translation goes to a person
                    notes.append(f"Machine translation not used: {type(exc).__name__}")
            elif english.translate_statement(ctx.db, c):
                mode = "translation on this computer"
                notes.append("Translated on this computer. A person should compare it with the original.")
            else:
                notes.append("The statement needs a human translation (the translation files are not on this computer yet).")
        c.missing_information = missing_information({**ctx.answers, "story": c.original_statement})
        out = {"language": c.language.value, "has_statement": bool(c.original_statement), "translation_status": c.translation_status,
               "missing_information": [m["label"] for m in c.missing_information], "notes": notes, "worker_confirmed": bool(c.worker_confirmed_at)}
        msgs = [("EMPLOYMENT", "Answers about age, marriage, children and floods are ready for the timeline."), ("DEBT", "Reported advance, balance and pay are ready.")]
        return Result(out, msgs, mode)


