"""Government offices and life after rescue: vigilance committees, what offices answered, a report without names, and the checklist of papers, money and work.

The software sends nothing to any office. People send, and write down here what they sent and what came back."""
import uuid
from collections import Counter
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..clock import now, today
from ..db import get_db
from ..enums import CaseStatus, ConsentScope, FilingStatus, FollowUpKind, FollowUpStatus, RehabCategory, TaskStatus
from ..models import Case, CaseFollowUp, CourtFilingRecord, GovernmentLetter, LegalReferral, RehabilitationPlan, RehabilitationTask, User, VigilanceCommittee
from ..security import require
from ..services import followups as fu
from ..services.pdf import EDGE, W, Pdf
from ..services.questions import BY_KEY, DISTRICTS, option_label
from .cases import get_case
from .worker import record_consent

router = APIRouter(prefix="/api", tags=["Government offices and rehabilitation"])
DB = Depends(get_db)
READ, WRITE, REHAB = Depends(require("case.read")), Depends(require("case.write")), Depends(require("rehab.write"))
CHECKED = [CaseStatus.APPROVED_FOR_LEGAL_REFERRAL, CaseStatus.REFERRED_TO_LEGAL, CaseStatus.IN_REHABILITATION]  # a person has already checked these cases
OFFICES = {"VIGILANCE_COMMITTEE": "District Vigilance Committee", "DEPUTY_COMMISSIONER": "Deputy Commissioner", "LABOUR": "Labour Department, Government of Sindh", "SHRC": "Sindh Human Rights Commission", "POLICE": "Police",
           "NADRA": "NADRA", "BISP": "Benazir Income Support Programme (BISP)", "SESSI": "Social Security (SESSI)", "OTHER": "Another office"}
STALE = 45  # days after which "active" must be checked again; our own choice
# Only what a newspaper really printed. It is no proof that the committee works today.
NEWS = {"Badin": {"on": "2025-11-11", "text": "The Deputy Commissioner of Badin led a meeting against forced labour, as head of the committee.", "url": "https://www.dailyindependent.com.pk/2025/11/11/local-authorities-in-badin-step-up-measures-against-forced-labor-call-for-public-vigilance/"}}


def work_of(code: str | None) -> str | None:
    return option_label(BY_KEY["work_type"], code, "en") if code else None


def live_cases(db: Session) -> list[Case]:
    return list(db.scalars(select(Case).where(Case.deleted_at.is_(None), Case.status != CaseStatus.CLOSED).order_by(Case.created_at)).unique())


def meeting_week(day: date) -> dict:
    """The 2021 rules ask for a meeting in the first week of every month."""
    first = day.replace(day=1)
    if day.day > 7:
        first = (first + timedelta(days=32)).replace(day=1)
    return {"from": first.isoformat(), "to": (first + timedelta(days=6)).isoformat()}


def letter_view(x: GovernmentLetter, day: date) -> dict:
    return {"id": str(x.id), "from_lawyer": False, "case_id": str(x.case_id), "reference": x.case.reference, "office": x.office, "office_name": x.office_name, "district": x.district, "sent_on": x.sent_on.isoformat(), "number": x.number, "remind_on": x.remind_on.isoformat(),
            "status": x.status, "late": x.status == "WAITING" and x.remind_on <= day, "days": (day - x.sent_on).days, "replied_on": x.replied_on.isoformat() if x.replied_on else None, "reply": x.reply, "note": x.note, "sent_by": x.sent_by.full_name}


def filing_view(f: CourtFilingRecord, r: LegalReferral, day: date) -> dict:
    """What a lawyer sent through the legal team is shown in the same list. It is managed on the legal page."""
    return {"id": str(f.id), "from_lawyer": True, "referral_id": str(r.id), "case_id": str(r.case_id), "reference": r.case.reference, "office": f.recipient_type.value, "office_name": f.recipient_name, "district": r.case.district, "sent_on": f.filed_on.isoformat(), "number": f.filing_number,
            "remind_on": None, "status": "LEGAL", "late": False, "days": (day - f.filed_on).days, "replied_on": None, "reply": None, "note": f.procedure_type, "sent_by": f.confirmed_by.full_name if f.confirmed_by else None}


def letters_of(db: Session) -> list[GovernmentLetter]:
    return list(db.scalars(select(GovernmentLetter).join(Case, Case.id == GovernmentLetter.case_id).where(Case.deleted_at.is_(None)).order_by(GovernmentLetter.sent_on.desc())).unique())


def filings_of(db: Session) -> list[tuple[CourtFilingRecord, LegalReferral]]:
    return list(db.execute(select(CourtFilingRecord, LegalReferral).join(LegalReferral, LegalReferral.id == CourtFilingRecord.referral_id).join(Case, Case.id == LegalReferral.case_id)
                           .where(CourtFilingRecord.status == FilingStatus.CONFIRMED_SUBMITTED, CourtFilingRecord.filed_on.is_not(None), Case.deleted_at.is_(None))).unique().tuples())


@router.get("/government")
def government(db: Session = DB, user: User = READ) -> dict:
    day = today()
    cases, letters = live_cases(db), letters_of(db)
    known = {c.district: c for c in db.scalars(select(VigilanceCommittee).order_by(VigilanceCommittee.updated_at)).unique()}
    told = {x.case_id for x in letters if x.office in ("VIGILANCE_COMMITTEE", "DEPUTY_COMMISSIONER")} | {r.case_id for f, r in filings_of(db) if f.recipient_type.value in ("VIGILANCE_COMMITTEE", "DEPUTY_COMMISSIONER")}
    out = []
    for d in DISTRICTS:
        c = known.get(d)
        here = [x for x in cases if x.district == d]
        out.append({"district": d, "standing": c.standing if c else "UNKNOWN", "complaint_cell": c.complaint_cell if c else "UNKNOWN", "ngo_seat": c.ngo_seat if c else "UNKNOWN", "contact": c.contact if c else None, "next_meeting": c.next_meeting.isoformat() if c and c.next_meeting else None,
                    "note": c.note if c else None, "checked_on": c.checked_on.isoformat() if c and c.checked_on else None, "checked_by": c.checked_by.full_name if c and c.checked_by else None, "old": bool(c and c.checked_on and (day - c.checked_on).days > STALE), "news": NEWS.get(d),
                    "ready": [{"id": str(x.id), "reference": x.reference, "work": work_of(x.complaint.structured.get("work_type")) if x.complaint else None, "danger": x.immediate_danger, "protected": x.protected_at is not None} for x in here if x.status in CHECKED and x.id not in told],
                    "sent": sum(x.district == d for x in letters if x.office in ("VIGILANCE_COMMITTEE", "DEPUTY_COMMISSIONER")), "open_cases": len(here)})
    rows = [letter_view(x, day) for x in letters] + [filing_view(f, r, day) for f, r in filings_of(db)]
    rows.sort(key=lambda x: x["sent_on"], reverse=True)
    rows.sort(key=lambda x: (not x["late"], x["status"] != "WAITING"))
    return {"districts": out, "week": meeting_week(day), "letters": rows, "offices": OFFICES, "cases": [{"id": str(c.id), "reference": c.reference, "district": c.district, "checked": c.status in CHECKED} for c in cases]}


@router.get("/government/count")
def count(db: Session = DB, user: User = READ) -> dict:
    return {"late": db.scalar(select(func.count()).select_from(GovernmentLetter).where(GovernmentLetter.status == "WAITING", GovernmentLetter.remind_on <= today())) or 0}


class CommitteeIn(BaseModel):
    standing: Literal["UNKNOWN", "ACTIVE", "NOT_ACTIVE"]
    complaint_cell: Literal["UNKNOWN", "YES", "NO"] = "UNKNOWN"
    ngo_seat: Literal["UNKNOWN", "YES", "NO"] = "UNKNOWN"
    contact: str | None = Field(default=None, max_length=300)
    next_meeting: date | None = None
    note: str = Field(min_length=5, max_length=1500)  # how do you know?


@router.put("/government/committees/{district}")
def save_committee(district: str, body: CommitteeIn, db: Session = DB, user: User = Depends(require("directory.contact"))) -> dict:
    if district not in DISTRICTS:
        raise HTTPException(404, "District not found.")
    if body.next_meeting and body.next_meeting < today():
        raise HTTPException(400, "The next meeting must be today or later.")
    c = db.scalar(select(VigilanceCommittee).where(VigilanceCommittee.district == district).order_by(VigilanceCommittee.updated_at.desc()).limit(1))
    if not c:
        c = VigilanceCommittee(district=district)
        db.add(c)
    for k, v in body.model_dump().items():
        setattr(c, k, v or None if isinstance(v, str) and k == "contact" else v)
    c.checked_on, c.checked_by_id = today(), user.id
    db.flush()
    audit.record(db, "government.committee_checked", user=user, entity=c, district=district, standing=c.standing)
    db.commit()
    return {"ok": True}


class LetterIn(BaseModel):
    case_id: uuid.UUID
    office: Literal["VIGILANCE_COMMITTEE", "DEPUTY_COMMISSIONER", "LABOUR", "SHRC", "POLICE", "NADRA", "BISP", "SESSI", "OTHER"]
    office_name: str = Field(default="", max_length=200)
    sent_on: date
    number: str | None = Field(default=None, max_length=120)
    remind_days: int = Field(default=14, ge=1, le=120)
    note: str | None = Field(default=None, max_length=1500)
    worker_agreed: Literal[True]


@router.post("/government/letters")
def add_letter(body: LetterIn, db: Session = DB, user: User = WRITE) -> dict:
    c, day = get_case(db, body.case_id), today()
    if c.status not in CHECKED:
        raise HTTPException(409, "This case has not been checked and approved by a person yet. Finish the review first.")
    if body.sent_on > day:
        raise HTTPException(400, "The day it was sent cannot be in the future.")
    if body.office == "OTHER" and len(body.office_name.strip()) < 3:
        raise HTTPException(400, "Write the name of the office.")
    name = body.office_name.strip() or (f"{OFFICES[body.office]}, {c.district}" if body.office in ("VIGILANCE_COMMITTEE", "DEPUTY_COMMISSIONER") and c.district else OFFICES[body.office])
    x = GovernmentLetter(case_id=c.id, office=body.office, office_name=name, district=c.district, sent_on=body.sent_on, number=(body.number or "").strip() or None, worker_agreed=True, remind_on=max(day, body.sent_on + timedelta(days=body.remind_days)), note=body.note or None, sent_by_id=user.id)
    db.add(x)
    db.flush()
    record_consent(db, c, ConsentScope.EXTERNAL_SUBMISSION, True, method="IN_PERSON", purpose=f"Send the case to: {name}.", user=user)
    db.add(CaseFollowUp(case_id=c.id, kind=FollowUpKind.OTHER, title=f"Ask for a reply: {name}"[:250], due_on=x.remind_on, assigned_to_id=c.assigned_to_id or user.id, created_by_id=user.id, auto_key=f"letter:{x.id}"))
    audit.record(db, "government.sent", user=user, entity=x, case_id=c.id, office=body.office)
    db.commit()
    return {"ok": True, "id": str(x.id)}


class ReplyIn(BaseModel):
    action: Literal["REPLIED", "ASK_AGAIN", "CLOSED"]
    note: str = Field(min_length=3, max_length=2000)
    replied_on: date | None = None
    number: str | None = Field(default=None, max_length=120)
    remind_days: int = Field(default=14, ge=1, le=120)


@router.post("/government/letters/{letter_id}")
def answer(letter_id: uuid.UUID, body: ReplyIn, db: Session = DB, user: User = WRITE) -> dict:
    x, day = db.scalar(select(GovernmentLetter).where(GovernmentLetter.id == letter_id)), today()
    if not x or not x.case or x.case.deleted_at:
        raise HTTPException(404, "Not found.")
    if x.status != "WAITING":
        raise HTTPException(409, "This one is already finished.")
    f = db.scalar(select(CaseFollowUp).where(CaseFollowUp.case_id == x.case_id, CaseFollowUp.auto_key == f"letter:{x.id}", CaseFollowUp.status == FollowUpStatus.OPEN))
    if body.number and body.number.strip():
        x.number = body.number.strip()
    if body.action == "ASK_AGAIN":
        x.remind_on = day + timedelta(days=body.remind_days)
        x.note = f"{x.note + chr(10) if x.note else ''}{day:%d %b %Y}: {body.note}"
        if f:
            f.due_on = x.remind_on
    else:
        if body.action == "REPLIED":
            on = body.replied_on or day
            if not x.sent_on <= on <= day:
                raise HTTPException(400, "The day of the reply must be between the day it was sent and today.")
            x.replied_on, x.reply = on, body.note
        else:
            x.note = f"{x.note + chr(10) if x.note else ''}{day:%d %b %Y}: {body.note}"
        x.status = body.action
        if f:
            f.status, f.outcome, f.done_at, f.done_by_id = FollowUpStatus.DONE, body.note, now(), user.id
    audit.record(db, f"government.{body.action.lower()}", user=user, entity=x, case_id=x.case_id)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- the report without names


def few(n: int) -> str:
    return "under 3" if 0 < n < 3 else str(n)


@router.get("/government/report.pdf")
def report(office: Literal["LABOUR", "SHRC"] = "LABOUR", db: Session = DB, user: User = READ) -> Response:
    day, visitor = today(), bool(db.info.get("visitor"))
    cases = list(db.scalars(select(Case).where(Case.deleted_at.is_(None))).unique())
    if not visitor:
        cases = [c for c in cases if not c.is_synthetic]  # a signed-in person makes the copy for the office: real families only
    ids = {c.id for c in cases}
    sent, replied = Counter(), Counter()
    for x in letters_of(db):
        if x.case_id in ids:
            sent[x.case.district] += 1
            replied[x.case.district] += x.status == "REPLIED"
    for _, r in filings_of(db):
        if r.case_id in ids:
            sent[r.case.district] += 1
    pdf = Pdf(f"Azad Ledger Agent, {day:%d %B %Y}. " + ("Draft made without sign-in. Not for sending." if visitor else "Draft. A person must check the figures before it is sent."))
    pdf.text("Bonded labour in Sindh: cases and answers", 17, True, after=4)
    pdf.text(f"Prepared for: {OFFICES[office]}", 12, True, after=2)
    pdf.text(f"Date: {day:%d %B %Y}. Prepared by: Azad Ledger Agent.", after=10)
    pdf.text("This report has totals only. It has no names, addresses, phone numbers, case numbers or employers. The cases are what workers reported. They are not findings against anyone.", after=12)
    districts = sorted({c.district for c in cases if c.district})
    rows = []
    for d in [*districts, None]:
        here = [c for c in cases if c.district == d]
        if here:
            rows.append([d or "District not given", len(here), sum(c.status != CaseStatus.CLOSED for c in here), sum(c.status in CHECKED for c in here), sent[d], replied[d]])
    rows.append(["All districts", *(sum(r[i] for r in rows) for i in range(1, 6))])
    pdf.text("1. Cases by district", 13, True, after=7)
    wide = W - 2 * EDGE
    pdf.table(["District", "Cases", "Still open", "Checked", "Sent to an office", "Reply received"], rows, [wide - 5 * 72 - 24, 60, 68, 64, 98, 94], last_bold=True)
    pdf.text('"Checked" means that a person has reviewed the case. "Sent" counts what was sent with the worker\'s agreement.', 9, grey=0.35, after=12)
    a = [dict(c.complaint.structured) if c.complaint else {} for c in cases]
    say = lambda k, v="YES": sum(x.get(k) == v for x in a)  # noqa: E731
    pdf.text("2. What families reported, all districts together", 13, True, after=7)
    pdf.table(["Reported", "Cases"], [["Work started with an advance (peshgi)", few(say("advance_taken"))], ["Wages held back", few(say("wages_withheld"))], ["Papers kept by the employer", few(say("documents_held"))], ["Children working", few(say("children_work"))],
                                      ["Threats", few(say("threats"))], ["No CNIC", few(say("has_cnic", "NO"))], ["Danger reported", few(sum(c.immediate_danger for c in cases))]], [wide - 90, 90])
    kinds = Counter(x.get("work_type") for x in a if x.get("work_type"))
    if kinds:
        pdf.text("3. Kind of work", 13, True, after=7)
        pdf.table(["Work", "Cases"], [[work_of(k) or k, few(n)] for k, n in kinds.most_common()], [wide - 90, 90])
    pdf.text('"Under 3" is written in place of small figures in parts 2 and 3, so that nobody can be recognised.', 9, grey=0.35, after=12)
    if pdf.y < EDGE + 110:
        pdf.page()
    pdf.text(f"{'4' if kinds else '3'}. What we ask", 13, True, after=7)
    for s in (["Tell us which districts have an active Vigilance Committee, and whom to call.", "Send a written reply, with a number, to the cases already sent."] if office == "LABOUR" else ["Look into the cases that have no reply from the district office.", "Tell us whom to call when a family is threatened after a complaint."]):
        pdf.text(f"- {s}", after=2)
    audit.record(db, "government.report_made", user=user, office=office, cases=len(cases))
    db.commit()
    return Response(pdf.out("Bonded labour in Sindh: totals by district"), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="report-{office.lower()}-{day.isoformat()}.pdf"', "Cache-Control": "no-store"})


# ---------------------------------------------------------------- after rescue

R = RehabCategory
STEPS: list[tuple[str, str, RehabCategory, str, str, str, str | None]] = [  # code, key in the support plan, area, title, what to do, office, what must be done before
    ("HEALTH", "health_visit", R.HEALTHCARE, "Health check", "Offer a visit to a public health facility or partner clinic. Ask about injuries, pregnancy and children's needs in private.", "Public hospital", None),
    ("BIRTH", "birth_cert", R.BIRTH_CERTIFICATE, "Birth certificate", "The Union Council, Town or Municipal Committee gives the computerised birth certificate that NADRA and schools ask for.", "Union Council", None),
    ("CNIC", "cnic_visit", R.CNIC, "CNIC", "Go with the worker to a NADRA centre. A parent, brother or sister with a CNIC should come too. Rules change: confirm with NADRA first.", "NADRA", None),
    ("BISP", "after_bisp", R.FINANCIAL, "Cash support", "Send the CNIC number by SMS to 8171 or visit the nearest BISP office. The programme decides after a household survey. Registration is free: nobody may ask for money.", "BISP", "CNIC"),
    ("JOB", "work_options", R.EMPLOYMENT, "Registered job", "Wage work with no advance attached, at an employer who registers workers with SESSI. Use the job check on this page first.", "Employer", None),
    ("SESSI", "after_sessi", R.GOVERNMENT_SERVICES, "Social security", "Medical care and cash benefits for workers whose employer has registered them. Ask the employer for the SESSI registration.", "SESSI", "JOB"),
    ("SCHOOL", "school", R.EDUCATION, "School for the children", "Ask the nearest government or non-formal school about joining without full papers.", "School", None),
]
BY = {s[0]: s for s in STEPS}
CHECKINS = [("after-1", 30, "One month after: is the family safe, paid, and free of a new debt?"), ("after-3", 90, "Three months after: is the family safe, paid, and free of a new debt?"), ("after-6", 180, "Six months after: is the family safe, paid, and free of a new debt?")]


def steps_of(c: Case, tasks: dict[str, RehabilitationTask]) -> list[dict]:
    a = dict(c.complaint.structured) if c.complaint else {}
    state = {}
    for code, key, *_ in STEPS:
        t = tasks.get(key)
        state[code] = t.status.value if t else "NOT_STARTED"
    has = a.get("has_cnic") == "YES"
    if has and state["CNIC"] == "NOT_STARTED":
        state["CNIC"] = "DONE"
    out = []
    for code, key, _, title, what, office, before in STEPS:
        t = tasks.get(key)
        said = "The worker said they have a CNIC." if code == "CNIC" and has and not (t and t.outcome_note) else None
        out.append({"code": code, "title": title, "what": what, "office": office, "status": state[code], "note": (t.outcome_note if t else None) or said, "due_on": t.due_on.isoformat() if t and t.due_on and state[code] not in ("DONE", "NOT_POSSIBLE") else None,
                    "waits_for": BY[before][3] if before and state[before] != "DONE" else None})
    return out


@router.get("/rehab")
def rehab(db: Session = DB, user: User = READ) -> dict:
    cases = live_cases(db)
    ids = [c.id for c in cases]
    plans: dict[uuid.UUID, dict[str, RehabilitationTask]] = {}
    for t, cid in db.execute(select(RehabilitationTask, RehabilitationPlan.case_id).join(RehabilitationPlan, RehabilitationPlan.id == RehabilitationTask.plan_id).where(RehabilitationPlan.case_id.in_(ids))).unique():
        plans.setdefault(cid, {})[t.template_key] = t
    planned = Counter(db.scalars(select(CaseFollowUp.case_id).where(CaseFollowUp.case_id.in_(ids), CaseFollowUp.auto_key.in_([k for k, *_ in CHECKINS]))))
    rows = []
    for c in cases:
        if c.id in plans:
            s = steps_of(c, plans[c.id])
            rows.append({"id": str(c.id), "reference": c.reference, "district": c.district, "status": c.status.value, "danger": c.immediate_danger, "work": work_of(c.complaint.structured.get("work_type")) if c.complaint else None,
                         "how": fu.SAFE.get(c.worker.safe_contact), "steps": s, "done": sum(x["status"] == "DONE" for x in s), "check_ins": planned[c.id] > 0})
    rows.sort(key=lambda r: (r["status"] != "IN_REHABILITATION", r["status"] not in [x.value for x in CHECKED], r["reference"]))
    return {"items": rows, "totals": [{"code": s[0], "title": s[3], "done": sum(any(x["code"] == s[0] and x["status"] == "DONE" for x in r["steps"]) for r in rows)} for s in STEPS]}


class StepIn(BaseModel):
    status: TaskStatus
    note: str = Field(default="", max_length=1000)
    due_on: date | None = None


@router.post("/rehab/{case_id}/steps/{code}")
def set_step(case_id: uuid.UUID, code: str, body: StepIn, db: Session = DB, user: User = REHAB) -> dict:
    c = get_case(db, case_id)
    if code not in BY:
        raise HTTPException(404, "Step not found.")
    plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == c.id))
    if not plan:
        raise HTTPException(409, "The support plan is not ready yet.")
    _, key, cat, title, what, _, before = BY[code]
    tasks = {t.template_key: t for t in plan.tasks}
    t = tasks.get(key)
    if before and body.status in (TaskStatus.IN_PROGRESS, TaskStatus.WAITING_ON_SERVICE, TaskStatus.DONE) and next(x for x in steps_of(c, tasks) if x["code"] == code)["waits_for"]:
        raise HTTPException(409, f"First finish this step: {BY[before][3]}.")
    note = body.note.strip()
    if body.status in (TaskStatus.DONE, TaskStatus.NOT_POSSIBLE) and not (note or t and t.outcome_note):
        raise HTTPException(400, "Add a short note about what happened.")
    if not t:
        t = RehabilitationTask(plan_id=plan.id, template_key=key, category=cat, title=title, description=what, assigned_to_id=c.assigned_to_id or user.id, due_on=today() + timedelta(days=14))
        db.add(t)
    t.status, t.completed_at = body.status, now() if body.status == TaskStatus.DONE else None
    if note:
        t.outcome_note = note
    if body.due_on:
        t.due_on = body.due_on
    db.flush()
    audit.record(db, "rehabilitation.updated", user=user, entity=t, case_id=c.id, step=code, status=body.status.value)
    db.commit()
    return {"ok": True}


@router.post("/rehab/{case_id}/check-ins")
def plan_check_ins(case_id: uuid.UUID, db: Session = DB, user: User = REHAB) -> dict:
    """Three dates in the follow-up list, so that a new debt or a threat is noticed early."""
    c, n = get_case(db, case_id), 0
    have = set(db.scalars(select(CaseFollowUp.auto_key).where(CaseFollowUp.case_id == c.id, CaseFollowUp.auto_key.is_not(None))))
    for key, days, title in CHECKINS:
        if key not in have:
            db.add(CaseFollowUp(case_id=c.id, kind=FollowUpKind.WORKER_CHECK_IN, title=title, due_on=today() + timedelta(days=days), assigned_to_id=c.assigned_to_id or user.id, created_by_id=user.id, auto_key=key))
            n += 1
    audit.record(db, "rehabilitation.check_ins_planned", user=user, entity=c, case_id=c.id, count=n)
    db.commit()
    return {"ok": True, "added": n}
