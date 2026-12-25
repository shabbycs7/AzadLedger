"""The full legal document of a case: parties, facts, past record, accounts and liabilities, differences, law, evidence and draft requests.

It is written the way a lawyer lays out a case file, but it is a draft prepared from the stored record. Fixed sentences and stored values only,
so nothing can be made up. The lawyer changes, approves and signs it. Square brackets mark what only the lawyer can fill in.
"""
import json
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import PAKISTAN
from ..enums import ConflictStatus, FilingStatus, KbStatus, LawyerAction, RecordKind, ReviewStatus, ReviewType
from ..models import (Case, CaseRecord, CourtFilingRecord, DebtTransaction, EmploymentTimelineEvent, EvidenceConflict, EvidenceDocument, FinancialAnalysis, HumanReview, LawyerActionLog, LawyerApplication, LawyerAssignment, LegalFollowup, LegalReference,
                      LegalReferral, LegalReview, User, WitnessStatement)
from ..services.core import rs
from ..services.english import beside, foreign, language_of
from ..services.lawyers import COURTS
from .base import Ctx
from .compare import CATEGORY_OF, CHECKED, SOURCES, seven_sources
from .documents import compile_brief, span
from .legal import as_dict

BANNER = "DRAFT prepared from the case record. Not filed and not legal advice. A lawyer must check, complete and sign it before any use."
KIND = {"LEDGER": "Page of the ledger", "RECEIPT": "Receipt", "WAGE_RECORD": "Wage record", "IDENTITY": "Identity paper", "PHOTO": "Photo", "VOICE": "Voice recording", "LEGAL": "Legal paper", "OTHER": "Paper"}
STATE = {"SAME": "The accounts agree", "DIFFERENT": "Accounts differ", "ONE_SOURCE": "One account only", "NOTHING": "Nothing recorded"}
WORDS = {"WORKER_INTERVIEW": "Worker", "FAMILY_STATEMENT": "Family", "WITNESS_STATEMENT": "Witness", "EMPLOYER_RECORD": "Employer's record", "LEDGER_OCR": "Ledger, read by computer", "RECEIPT_OCR": "Receipt, read by computer", "WAGE_RECORD": "Wage record", "PREVIOUS_CASE": "Earlier case or interview",
         "NGO_RECORD": "NGO record", "DATED_DOCUMENT": "Dated paper", "HISTORICAL_EVENT": "Known public event", "CALCULATION": "Calculated", "WORKER_REPORTED": "Worker's word", "DOCUMENT_SUPPORTED": "A paper supports it", "CORROBORATED": "Another source agrees", "DISPUTED": "Accounts differ",
         "UNVERIFIED": "Not checked", "HUMAN_CONFIRMED": "Confirmed by a person"}
MOVE = {"ADVANCE": "Advance given", "REPAYMENT": "Paid back", "DEDUCTION": "Cut from pay", "WAGE_CREDIT": "Wages written as earned", "INTEREST_OR_CHARGE": "Interest or charge", "STATED_BALANCE": "Balance written on the page"}
# reported fact -> (ground, provisions it leans on). Every ground says "if this is proved".
GROUNDS = [
    (lambda a: a.get("advance_taken") == "YES" or a.get("advance_amount"), "The worker reports that an advance is tied to the work of the family. If this is proved to be bonded labour, the duty to work it off has ended and an agreement that demands it has no effect.", [("SBLSA2015", "section 4"), ("SBLSA2015", "section 5")]),
    (lambda a: a.get("balance_claimed") or a.get("advance_amount"), "A debt is still claimed from the worker. If it is found to be a bonded debt, the duty to repay it has ended, and nobody may accept payment for it.", [("SBLSA2015", "section 6"), ("SBLSA2015", "section 8")]),
    (lambda a: a.get("can_leave") in ("NO", "SOMETIMES"), "The worker reports that the family may not leave freely. If this is proved, it touches the freedom of movement and the ban on forced labour, and compelling bonded labour is an offence.", [("CONST", "Article 11"), ("CONST", "Article 15"), ("SBLSA2015", "section 11")]),
    (lambda a: a.get("threats") == "YES", "The worker reports threats or violence. This needs careful evidence, taken in private.", [("CONST", "Article 14"), ("CONST", "Article 9")]),
    (lambda a: a.get("children_work") == "YES", "Children under 14 are reported to be working. Their employment is prohibited, whatever the parents agreed to.", [("SPECA2017", "section 3"), ("SPECA2017", "section 14")]),
    (lambda a: a.get("wages_withheld") == "YES", "Pay is reported as cut or held back. Whether this work is covered by the wage law must be checked.", [("SPWA2015", "section 15")]),
    (lambda a: a.get("documents_held") == "YES", "The worker reports that papers are kept by the employer. Their return should be asked for in a safe way.", [("SBLSA2015", "section 7"), ("SBLSA2015", "section 13")]),
]


def cell(x) -> str:
    return str(x if x not in (None, "") else "not recorded").replace("|", "/").replace("\n", " ")


def table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(cell(c) for c in r) + " |" for r in rows), ""]


def counsel(db: Session, lawyer: User | None) -> list[list[str]]:
    app = db.scalar(select(LawyerApplication).where(LawyerApplication.user_id == lawyer.id)) if lawyer else None
    d = json.loads(app.details) if app else {}
    return [["Name", lawyer.full_name if lawyer else "[lawyer not chosen yet]"], ["Bar council", d.get("bar_council") or "[to be filled in]"], ["Licence or enrolment number", d.get("licence_no") or "[to be filled in]"], ["Enrolled since", f"{date.fromisoformat(d['enrolled_on']):%d %B %Y}" if d.get("enrolled_on") else "[to be filled in]"],
            ["Courts", ", ".join(COURTS.get(c, c) for c in d.get("courts") or []) or "[to be filled in]"], ["Office", d.get("office_address") or "[to be filled in]"], ["Years in practice", str(app.years_in_practice) if app and app.years_in_practice is not None else "[to be filled in]"]]


def case_document(db: Session, case: Case, ref: LegalReferral | None, at: datetime, *, share_identity: bool = False, approved_only: bool = True) -> str:
    at = at.astimezone(PAKISTAN)
    b = compile_brief(Ctx(db=db, case=case, at=at), share_identity=share_identity, approved_only=approved_only)
    a = dict(case.complaint.structured)
    q = lambda m: list(db.scalars(select(m).where(m.case_id == case.id).order_by(m.created_at)))  # noqa: E731
    fin = db.scalar(select(FinancialAnalysis).where(FinancialAnalysis.case_id == case.id).order_by(FinancialAnalysis.created_at.desc()).limit(1))
    r = fin.results if fin else None
    cmp, moves = seven_sources(db, case), q(DebtTransaction)
    prov = {(x.act_code, x.section): as_dict(x) for x in db.scalars(select(LegalReference).where(LegalReference.status != KbStatus.NOT_CITABLE))}
    who = b["worker"]["name"] or f"The worker (name withheld, {b['worker']['ledger_id']})"
    n = 0

    def head(title: str) -> str:
        nonlocal n
        n += 1
        return f"## {n}. {title}"

    L = [f"# Case file and draft complaint, {case.reference}", f"> {BANNER}", "", "**Before:** [the lawyer names the competent court, District Vigilance Committee, Deputy Commissioner or other authority]", "**Under:** [the lawyer confirms the law and the section relied on. See the parts on law and grounds below]", f"**Date prepared:** {at:%d %B %Y}", ""]
    L += [head("The parties")]
    L += table(["Party", "Details"], [["Complainant", who], ["Family members affected", a.get("family_size") and f"{a['family_size']} people in the household, by the worker's count"], ["Work and district", f"{b['worker']['work_type'] or 'not stated'}, {case.district or 'district not stated'}"],
                                      ["Other side", "[name and address of the employer or manager, added by the lawyer. The worker portal does not ask for it, to keep the family safe]"]])
    L += ["**Lawyer for the complainant**", *table(["Item", "Details"], counsel(db, ref.current_lawyer if ref else None))]

    L += [head("Summary of the complaint"), b["summary"] or "No summary.", ""]
    if b["worker_correction"]:
        L += [f"The worker added: {b['worker_correction']}", *([f"In English: {en}"] if (en := beside(b["worker_correction"], case.complaint.language.value)) else []), ""]
    comp = case.complaint
    if comp.original_statement:
        L += ["**In the worker's own words (original, unchanged)**", f"@{language_of(comp.original_statement, comp.language.value) if foreign(comp.original_statement) else 'en'} " + comp.original_statement.replace("\n", " "), ""]
        if comp.language.value != "en" or foreign(comp.original_statement):
            L += ["**In English**", (comp.translation_en or "[A person still has to translate this statement]") + ("" if comp.translation_status == "HUMAN_TRANSLATED" else " (translation not yet checked by a person)" if comp.translation_en else ""), ""]

    L += [head("Facts, and how far each has been checked"), "Each fact is stated as reported. The last column shows whether a person has decided on it."]
    L += table(["No.", "Fact", "How far checked", "Decided by a person"], [[i, c["text"], c["status_words"], "Yes" if c["reviewed_by_person"] else "No, suggested by software"] for i, c in enumerate(b["claims"], 1)]) if b["claims"] else ["No separate facts recorded.", ""]

    L += [head("Work history"), b["timeline_note"] or "Dates remembered after many years are approximate and are shown that way."]
    events = list(db.scalars(select(EmploymentTimelineEvent).where(EmploymentTimelineEvent.case_id == case.id).order_by(EmploymentTimelineEvent.date_earliest.nulls_last())))
    L += table(["When", "What happened", "Where this comes from", "Support"], [[span(x.date_earliest, x.date_latest), x.description, WORDS.get(x.source_type.value, x.source_type.value.replace('_', ' ').capitalize()), WORDS.get(x.verification_status.value, x.verification_status.value.replace('_', ' ').capitalize())] for x in events]) if events else ["No events recorded.", ""]

    # ---- everything that happened before today, including what the lawyers did
    past: list[list] = [[case.submitted_at, "The worker reported the case", "Worker" if comp.channel != "STAFF_ASSISTED" else "Worker, with a staff member"]]
    if a.get("ngo_before") == "YES":
        past.append([None, f"The worker told an NGO about this before{', about ' + str(a['ngo_year']) if a.get('ngo_year') else ''}", "Worker"])
    for x in q(CaseRecord):
        past.append([x.recorded_on or x.created_at, ("Earlier interview: " if x.kind == RecordKind.PREVIOUS_INTERVIEW else "Employer's record seen: ") + x.title, x.taken_by or "Staff"])
    for x in q(WitnessStatement):
        past.append([x.created_at, f"Statement by {x.witness_alias} ({x.relationship_to_worker.replace('_', ' ').lower()}), with consent and a safety check", "Staff"])
    for x in q(HumanReview):
        if x.status in (ReviewStatus.APPROVED, ReviewStatus.CHANGES_REQUESTED) and x.review_type in (ReviewType.CASE_APPROVAL, ReviewType.URGENT_SAFETY):
            past.append([x.decided_at, ("Case checked and approved by a person" if x.status == ReviewStatus.APPROVED else "Case sent back for more work") if x.review_type == ReviewType.CASE_APPROVAL else "Urgent safety review finished", x.decided_by.full_name if x.decided_by else ""])
    lawyer_rows: list[list] = []
    refs = list(db.scalars(select(LegalReferral).where(LegalReferral.case_id == case.id).order_by(LegalReferral.referred_at)).unique())
    for rf in refs:
        lawyer_rows.append([rf.referred_at, "Case referred to the legal team", rf.referred_by.full_name])
        for x in db.scalars(select(LawyerAssignment).where(LawyerAssignment.referral_id == rf.id).order_by(LawyerAssignment.assigned_at)).unique():
            lawyer_rows.append([x.assigned_at, f"Given to {x.lawyer.full_name}" + (f". Accepted {x.acknowledged_at:%d %b %Y}" if x.acknowledged_at else ". Not accepted yet") + (f". Moved on {x.ended_at:%d %b %Y}: {x.end_reason}" if x.ended_at else ""), "Legal team"])
        for x in db.scalars(select(LawyerActionLog).where(LawyerActionLog.referral_id == rf.id, LawyerActionLog.action != LawyerAction.VIEWED).order_by(LawyerActionLog.at)).unique():
            lawyer_rows.append([x.at, x.details if x.details.lower().startswith(x.action.value.split("_")[0].lower()) else f"{x.action.value.replace('_', ' ').capitalize()}: {x.details}", x.actor.full_name])
        for x in db.scalars(select(LegalReview).where(LegalReview.referral_id == rf.id).order_by(LegalReview.at)).unique():
            lawyer_rows.append([x.at, f"{'Advice' if x.review_type == 'ADVICE' else 'Recommended proceedings'}: {x.conclusion}", x.lawyer.full_name])
        for x in db.scalars(select(LegalFollowup).where(LegalFollowup.referral_id == rf.id).order_by(LegalFollowup.due_on)):
            lawyer_rows.append([x.due_on, f"Follow-up {'done' if x.completed_at else 'planned'}: {x.purpose}", "Lawyer"])
        for x in db.scalars(select(CourtFilingRecord).where(CourtFilingRecord.referral_id == rf.id).order_by(CourtFilingRecord.created_at)).unique():
            word = {FilingStatus.CONFIRMED_SUBMITTED: f"Handed in on {x.filed_on:%d %b %Y}{f', number {x.filing_number}' if x.filing_number else ''}" if x.filed_on else "", FilingStatus.PROPOSED: "Proposed, not handed in", FilingStatus.APPROVED_FOR_SUBMISSION: "Approved, not handed in yet", FilingStatus.DECLINED: "Not approved"}[x.status]
            lawyer_rows.append([x.filed_on or x.created_at, f"{x.procedure_type} to {x.recipient_name}. {word}", x.proposed_by.full_name])

    def ordered(rows: list[list]) -> list[list]:
        local = lambda d: d.astimezone(PAKISTAN) if isinstance(d, datetime) else d  # noqa: E731
        return [[f"{local(d):%d %b %Y}" if d else "date not known", *rest] for d, *rest in sorted(rows, key=lambda x: x[0].isoformat()[:19] if x[0] else "")]

    L += [head("Past record of this matter"), *table(["Date", "What was done", "By"], ordered(past)), "**Past work by the lawyers on this case**"]
    L += table(["Date", "What was done", "By"], ordered(lawyer_rows)) if lawyer_rows else ["None yet. The case has not been with a lawyer.", ""]

    # ---- money
    L += [head("Statement of account"), "Taken line by line from the papers and from entries added by staff. The running total adds advances and charges and takes off repayments and cuts from pay."]
    if r and r["timeline"]:
        ids = {str(x.id): x for x in moves}
        L += table(["Date", "Entry", "Amount", "Running total", "Checked"], [[f"{date.fromisoformat(x['date']):%d %b %Y}" if x["date"] else (ids[x["id"]].date_text if x.get("id") in ids else None) or "no date", MOVE.get(x["kind"], "Not clear"), rs(x["amount"]), rs(x["calculated"]), "Yes" if x["checked"] else "Not yet"] for x in r["timeline"]])
    else:
        L += ["No ledger, receipt or wage record has been given. That is common and does not weaken the complaint.", ""]

    L += [head("Liabilities"), "**A. What is claimed from the worker**"]
    if r:
        dis = r["disputed"]
        L += table(["Item", "Figure", "Where it comes from"], [["First advance", rs(r["worker_reported"]["first_advance"]), "Worker"], ["First advance", rs(r["from_documents"]["first_advance"]), "Papers"], ["Debt said to be owed now", rs(r["worker_reported"]["claimed_debt"]), "Worker, repeating what they were told"],
                                                                  ["Last balance written", rs(r["from_documents"]["last_written_balance"]), "Papers"], ["Balance when the entries are added up", rs(r["calculated"]["balance_all_rows"]), "Calculated"],
                                                                  ["Claimed debt less calculated balance", rs(dis["claimed_minus_calculated"]), "Calculated. This part has no entry behind it" if dis["claimed_minus_calculated"] not in (None, "0") else "Calculated"],
                                                                  ["Interest or charges written", rs(r["from_documents"]["totals"]["INTEREST_OR_CHARGE"]), "Papers"]])
        L += ["**B. What may be owed to the worker**"]
        rows = [["Paid back so far", rs(r["from_documents"]["totals"]["REPAYMENT"]), "Papers"], ["Cut from pay so far", rs(r["from_documents"]["totals"]["DEDUCTION"]), "Papers"]]
        for w in r["wages"]:
            rows.append([f"Pay due at {rs(w['rate'])} per {str(w['unit']).replace('_', ' ').lower()}", rs(w["due"]), "Calculated from the time worked" if w["due"] else "Time worked is not recorded yet"])
            rows.append(["Pay received", rs(w["paid"]), "Worker or staff entry"])
            rows.append(["Pay still due", rs(w["shortfall"]), "Calculated"])
        if a.get("withheld_amount"):
            rows.append(["Pay said to be held back each month", rs(a["withheld_amount"]), "Worker"])
        L += table(["Item", "Figure", "Where it comes from"], rows)
        L += [f"- {m}" for m in r["missing"]] + ([""] if r["missing"] else [])
        L += [r["notice"], ""]
    else:
        L += ["The debt report is not ready.", ""]
    duties = [[text, "; ".join(prov[k]["citation"] for k in keys if k in prov) or "[lawyer to confirm the provision]"] for test, text, keys in GROUNDS if test(a)]
    L += ["**C. Duties of the other side that a court or authority may have to decide**"]
    L += table(["Point", "Provision to check"], duties) if duties else ["None listed from the answers given.", ""]

    # ---- differences
    L += [head("Where the sources agree and differ"), cmp["note"]]
    used = [x for x in cmp["rows"] if x["state"] != "NOTHING"]
    if used:
        have = [(s, name) for s, name in SOURCES if any(x["cells"][s] for x in used)]
        L += table(["Point", *(name for _, name in have), "Result"], [[x["label"], *("; ".join(c["value"] + ("" if c["checked"] or s in ("WORKER", "CALCULATED") else " (not checked)") for c in x["cells"][s]) or "-" for s, _ in have), STATE[x["state"]]] for x in used])
        L += [f"- {x['label']}: {x['gap']} {x['ask'] or ''}" for x in used if x["state"] == "DIFFERENT"] + [""]
    shown = {CATEGORY_OF.get(x["topic"]) for x in used if x["state"] == "DIFFERENT"}
    for x in q(EvidenceConflict):
        if x.topic in shown and x.status != ConflictStatus.CLARIFIED:
            continue
        L += [f"- {x.title}: {x.summary}" + (f" Cleared up: {x.resolution_note}" if x.status == ConflictStatus.CLARIFIED and x.resolution_note else "")]
    L += [""]

    # ---- law
    L += [head("Grounds (draft)")]
    L += [f"{i}. {text} {' '.join('**' + prov[k]['citation'] + '.**' for k in keys if k in prov)}" for i, (test, text, keys) in enumerate([g for g in GROUNDS if g[0](a)], 1)] or ["[The lawyer writes the grounds]"]
    L += ["", head("Law that may apply"), "From the app's law library. The lawyer decides what applies and checks the current text."]
    L += table(["Provision", "What it says, in short", "Source"], [[p["citation"], f"{p['heading']}. {p['summary']}", "Official text seen" if p["status"] == "CHECKED_OFFICIAL_SOURCE" else "Must be compared with the official text"] for p in b["provisions"] if p["act_code"] != "NADRA"])

    # ---- evidence
    docs = [d for d in q(EvidenceDocument) if d.deleted_at is None and (d.approved_for_legal or not approved_only)]
    L += [head("List of evidence")]
    if docs:
        L += table(["Mark", "What it is", "Given by, on", "Reading", "File fingerprint (SHA-256)"], [[f"Annexure {chr(65 + i) if i < 26 else i + 1}", KIND.get(d.kind.value, "Paper") + (f", page {d.page_number} of {d.total_pages}" if d.page_number and d.total_pages else ""), f"{'Worker' if d.uploaded_by_kind.value == 'WORKER' else 'Staff'}, {d.created_at:%d %b %Y}",
                                                                                                                "Read by computer, then checked by a person" if d.status.value == "REVIEWED" or (lines := [t for t in moves if t.evidence_id == d.id]) and all(t.review_state in CHECKED for t in lines) else "Read by computer, not checked" if d.extractions else "Not read", d.sha256] for i, d in enumerate(docs)])
        L += ["The originals are kept unchanged in the app. The fingerprint shows whether a file is still the same.", ""]
    else:
        L += ["No paper has been approved for sharing yet. Missing papers do not weaken the complaint.", ""]
    if b["evidence_held_back"]:
        L += [f"{b['evidence_held_back']} file(s) are held back until a person approves them.", ""]

    ok = db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.CASE_APPROVAL, HumanReview.status == ReviewStatus.APPROVED).order_by(HumanReview.decided_at.desc()).limit(1))
    L += [head("Checked by a person before it reached the lawyer")]
    if ok:
        L += [f"{ok.decided_by.full_name} checked this case on {ok.decided_at.astimezone(PAKISTAN):%d %B %Y}. Comment: {ok.comment}", *(f"- {x}" for x in ok.context.get("checked", [])), ""]
    else:
        L += ["Not yet. This case must be checked and approved before it goes to a lawyer.", ""]
    L += [head("Points still open"), *([f"- {x}" for x in b["open_questions"]] or ["- None listed."]), ""]

    asks = ["[Free movement and safety of the worker and family, if the lawyer finds that a direction is needed]"]
    if a.get("advance_taken") == "YES" or a.get("balance_claimed"):
        asks.append("A finding on whether the debt described above is a bonded debt and, if so, that no part of it may be collected")
    if a.get("wages_withheld") == "YES" or (r and any(w.get("shortfall") for w in r["wages"])):
        asks.append("An account of all pay earned, cut and paid, and payment of what is due")
    if a.get("documents_held") == "YES":
        asks.append("Safe return of the family's papers and property")
    if a.get("children_work") == "YES":
        asks.append("Protection of the children and their admission to school")
    asks += ["Help with identity papers, shelter and work through the proper office", "Any other order the authority finds just"]
    L += [head("What is asked for (draft requests)"), "The lawyer keeps, changes or removes each one after speaking to the worker.", *(f"{i}. {x}" for i, x in enumerate(asks, 1)), ""]
    L += [head("Statement of truth and signatures"), "[To be read aloud to the worker in their own language before signing.] I have heard this document in my language. What it says about me is true as far as I know. Where I am not sure, it says so.", "",
          *table(["Worker", "Lawyer"], [["Signature or thumb print: ____________________", "Signature and seal: ____________________"], ["Read to the worker by: ____________________", "Licence number: ____________________"], ["Date and place: ____________________", "Date and place: ____________________"]])]
    return "\n".join(L)

