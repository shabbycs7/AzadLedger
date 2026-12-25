"""Load roles, real public contact details of organisations, the legal knowledge base and (in demo mode) synthetic staff and cases.

    python -m app.seed            add anything missing
    python -m app.seed --reset    wipe the demo database and start again (demo mode only)

Every person, place, amount and case here is invented. The cases go through the same intake code and agents as real ones.
"""
import json
import shutil
import sys
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import audit, storage
from .agents import intake, orchestrator
from .agents.base import Ctx, execute
from .agents.claims import human_decision
from .agents.documents import DocumentAgent
from .agents.monitoring import MonitoringAgent
from .agents.priority import raise_urgent_review
from .agents.quality import QualityAgent
from .clock import now, today
from .config import BACKEND_DIR, get_settings
from .db import Base, SessionLocal, engine
from .enums import (ActorKind, ApplicationFileKind, ApplicationStatus, CaseStatus, ClaimCategory, ClaimStatus, ConsentScope, EvidenceKind, FilingStatus, LawyerAction, Language, RecipientType, RecordKind, ReferralStatus, ReviewState, ReviewStatus, ReviewType, TaskStatus)
from .legal.kb_seed import RECORDS
from .models import (Case, CaseFollowUp, CaseNote, CaseRecord, CaseStatusHistory, Claim, Complaint, CourtFilingRecord, DebtTransaction, EvidenceDocument, HumanReview, LawyerApplication, LawyerApplicationFile, LegalDraft, LegalFollowup, LegalReference, LegalReferral, LegalReview, Organisation, Permission, RehabilitationPlan,
                     Role, SystemSetting, User, WitnessStatement, Worker)
from .permissions import PERMISSIONS, ROLES
from .routers.legal import create_referral, log_action
from .routers.worker import record_consent
from .security import hash_password
from .services import directory, followups
from .services.core import DEFAULT_SETTINGS

DEMO_PASSWORD = "Demo-Worker-2026"  # synthetic accounts only; never created outside demo mode
STAFF = [("admin", "Adeel Demo", "ADMIN", "ngo"), ("supervisor", "Sana Demo", "NGO_SUPERVISOR", "ngo"), ("caseworker", "Karim Demo", "CASEWORKER", "ngo"), ("investigator", "Iqra Demo", "INVESTIGATOR", "ngo"),
         ("coordinator", "Laila Demo", "LEGAL_COORDINATOR", "legal"), ("lawyer1", "Adv. Nadia Demo", "LAWYER", "legal"), ("lawyer2", "Adv. Bilal Demo", "LAWYER", "legal")]


def seed_access(db: Session) -> None:
    perms = {p.code: p for p in db.scalars(select(Permission))}
    for code, desc in PERMISSIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=desc)
            db.add(perms[code])
    roles = {r.code.value: r for r in db.scalars(select(Role))}
    for code, (name, desc, codes) in ROLES.items():
        r = roles.get(code)
        if r is None:
            r = Role(code=code, name=name, description=desc)
            db.add(r)
        r.permissions = [perms[c] for c in dict.fromkeys(codes)]
    for key, (value, desc) in DEFAULT_SETTINGS.items():
        if not db.get(SystemSetting, key):
            db.add(SystemSetting(key=key, value=value, description=desc))
    db.flush()


def seed_kb(db: Session) -> int:
    have = {(a, s) for a, s in db.execute(select(LegalReference.act_code, LegalReference.section))}
    new = [LegalReference(**r) for r in RECORDS if (r["act_code"], r["section"]) not in have]
    db.add_all(new)
    db.flush()
    return len(new)


def seed_staff(db: Session) -> dict[str, User]:
    orgs = {}
    for key, name, kind in (("ngo", "Demo Workers' Support NGO", "NGO"), ("legal", "Demo Legal Aid Panel", "LEGAL_AID")):
        orgs[key] = db.scalar(select(Organisation).where(Organisation.name == name)) or Organisation(name=name, kind=kind, is_synthetic=True)
        db.add(orgs[key])
    db.flush()
    out, hashed = {}, hash_password(DEMO_PASSWORD)
    for login, name, role, org in STAFF:
        email = f"{login}@azadledger.example"
        u = db.scalar(select(User).where(User.email == email))
        if not u:
            u = User(email=email, full_name=name, password_hash=hashed, role_id=db.scalar(select(Role.id).where(Role.code == role)), organisation_id=orgs[org].id, is_synthetic=True)
            db.add(u)
        out[login] = u
    db.commit()
    return {k: db.scalar(select(User).where(User.email == f"{k}@azadledger.example")) for k in out}


LAWYERS = {  # invented lawyers with every field filled in, so the profile, matching and legal document can be seen
    "lawyer1": dict(ref="L26-NADA23", name="Nadia Demo", district="Hyderabad", served=["Hyderabad", "Matiari", "Tando Allahyar", "Jamshoro", "Sanghar", "Mirpur Khas"], areas=["BONDED_LABOUR", "LABOUR", "HUMAN_RIGHTS", "CHILDREN"], languages=["sd", "ur", "en"], years=11, capacity=6, licence="EXAMPLE-1101",
                    since="2015-03-10", address="Example Chambers 4, Hyderabad"),
    "lawyer2": dict(ref="L26-BLAL45", name="Bilal Demo", district="Karachi", served=["ALL"], areas=["LABOUR", "CRIMINAL"], languages=["ur", "ps", "en"], years=6, capacity=4, licence="EXAMPLE-2202", since="2020-09-01", address="Example Chambers 9, Karachi"),
    "waiting": dict(ref="L26-FARH67", name="Farah Demo", district="Mirpur Khas", served=["Mirpur Khas", "Umerkot", "Tharparkar", "Sanghar"], areas=["BONDED_LABOUR", "FAMILY", "IDENTITY"], languages=["sd", "ur"], years=9, capacity=3, licence="EXAMPLE-3303", since="2017-05-22", address="Example Chambers 2, Mirpurkhas"),
}


def seed_lawyers(db: Session, staff: dict[str, User]) -> None:
    from .security import random_code, sha256

    for login, x in LAWYERS.items():
        u = staff.get(login)
        if db.scalar(select(LawyerApplication.id).where(LawyerApplication.reference == x["ref"])) or (u and db.scalar(select(LawyerApplication.id).where(LawyerApplication.user_id == u.id))):
            continue
        d = {"full_name": x["name"], "father_name": "Example Name", "cnic": "00000-0000000-0", "about": "An invented lawyer for the demonstration.", "email": f"{login}@azadledger.example", "mobile": "0300 0000000", "whatsapp": "", "office_address": x["address"], "district": x["district"], "links": "",
             "bar_council": "Sindh Bar Council", "licence_no": x["licence"], "enrolled_on": x["since"], "licence_valid_until": f"{today().year + 1}-12-31", "courts": ["LOWER", "HIGH"], "bar_association": f"{x['district']} District Bar Association (example)", "years_in_practice": x["years"],
             "practice_areas": x["areas"], "languages": x["languages"], "districts_served": x["served"], "bonded_labour_work": "Invented example: helped 14 families prepare statements and wage claims.", "capacity": x["capacity"], "free_of_charge": "YES", "can_travel": "YES",
             "education": [{"degree": "LL.B.", "place": "Example Law College", "year": x["since"][:4]}], "experience": [{"role": "Advocate", "place": "Example Legal Aid Office", "start": x["since"][:4], "end": "now", "what": "Wage claims, bail for detained workers, talks with district offices."}],
             "referees": [{"name": "Senior Example", "role": "Senior advocate", "phone": "0300 0000000"}], "complaint_before": "NO", "complaint_details": "", "works_for_owners": "NO", "owners_details": ""}
        a = LawyerApplication(reference=x["ref"], token_hash=sha256(random_code(32)), email=d["email"], password_hash=hash_password(DEMO_PASSWORD), full_name=x["name"], district=x["district"], districts_served=x["served"], practice_areas=x["areas"], languages=x["languages"], years_in_practice=x["years"], capacity=x["capacity"],
                              licence_valid_until=date(today().year + 1, 12, 31), details=json.dumps(d, ensure_ascii=False), submitted_at=now() - timedelta(days=60 if u else 1), is_synthetic=True, status=ApplicationStatus.SUBMITTED)
        if u:
            a.status, a.user_id, a.decided_by_id, a.decided_at, a.decision_note = ApplicationStatus.APPROVED, u.id, staff["admin"].id, now() - timedelta(days=55), "Invented example of an approved lawyer."
            a.checks = {"ticked": ["LICENCE", "COUNCIL", "IDENTITY", "REFERENCE", "CONFLICT"], "council_note": "Invented example: roll checked by phone."}
        db.add(a)
        db.flush()
        picture = BACKEND_DIR / "demo_data" / "licence_example.png"
        if not u and picture.exists():
            data = picture.read_bytes()
            key, digest = storage.save(data)
            db.add(LawyerApplicationFile(application_id=a.id, kind=ApplicationFileKind.LICENCE, original_filename="licence_example.png", storage_key=key, mime_type="image/png", size_bytes=len(data), sha256=digest, text_read=f"INVENTED EXAMPLE\nName: {x['name']}\nEnrolment number: {x['licence']}"))
    db.commit()


def seed_records(db: Session, staff: dict[str, User]) -> None:
    """Gives the main demo case all seven sources, and every approved demo case its check-ins. Also run when an older copy is updated."""
    case = db.scalar(select(Case).where(Case.reference == "C26-KLN234", Case.is_synthetic))
    inv = staff["investigator"]
    if case and not db.scalar(select(CaseRecord.id).where(CaseRecord.case_id == case.id).limit(1)):
        db.add(CaseRecord(case_id=case.id, kind=RecordKind.EMPLOYER_RECORD, title="Page of the clerk's register, seen by a co-worker", recorded_on=date(2024, 2, 10), taken_by=inv.full_name, text="Invented example. The register gives the family one line: advance 80,000, balance 200,000, joined 2018.",
                          figures={"advance": "80000", "balance": "200000", "start_year": "2018"}, added_by_id=inv.id))
        db.add(CaseRecord(case_id=case.id, kind=RecordKind.PREVIOUS_INTERVIEW, title="Interview by another NGO", recorded_on=date(2021, 6, 5), taken_by="Example field worker", text="Invented example. The worker said they came in 2016, took 50,000 and were told the debt was 120,000. Five people of the family were working.",
                          figures={"advance": "50000", "balance": "120000", "start_year": "2016", "family_working": "5", "may_leave": "NO"}, added_by_id=inv.id))
        db.flush()
        orchestrator.refresh(db, case, inv.full_name)
    db.commit()
    db.expire_all()
    moved_on = [CaseStatus.APPROVED_FOR_LEGAL_REFERRAL, CaseStatus.REFERRED_TO_LEGAL, CaseStatus.IN_REHABILITATION]
    for i, c in enumerate(db.scalars(select(Case).where(Case.is_synthetic, Case.status.in_(moved_on)).order_by(Case.reference)).unique()):
        if not db.scalar(select(CaseFollowUp.id).where(CaseFollowUp.case_id == c.id, CaseFollowUp.auto_key == "checkin-1")):
            followups.plan(db, c, "VERIFIED", today() - timedelta(days=(4, 3, 1, 0)[i % 4]))
    db.commit()


BASE = dict(safe_contact="MESSAGE_ONLY", phone="0300 0000000", name_choice="NICKNAME")
CASES: list[dict] = [
    dict(key="kiln_conflict", lang="ur", age_days=16, file=("kiln_ledger_en", "LEDGER", "en"), ref="C26-KLN234", code="DEMK2345",
         a=dict(BASE, danger_now="NO", name="Bashir", story="میں نے 2016 میں بھٹے کے مالک سے پچاس ہزار روپے پیشگی لی تھی۔ وہ کہتے ہیں اب قرض دو لاکھ ہے۔ وہ ہمیں باہر نہیں جانے دیتے۔ میرے بچے بھی کام کرتے ہیں۔ ہر ہفتے مزدوری سے کٹوتی ہوتی ہے۔",
                work_type="BRICK_KILN", district="Hyderabad", can_leave="NO", threats="YES", documents_held="YES", children_work="YES", family_size="6", advance_taken="YES", advance_amount="پچاس ہزار", balance_claimed="2 lakh", wage_amount="900",
                wage_unit="1000_BRICKS", wages_withheld="YES", current_age="36", start_age="26", start_year="2016", start_vs_marriage="AFTER", marriage_years_ago="13", start_vs_first_child="AFTER", first_child_age="12", start_vs_flood="AFTER",
                advance_at_start="YES", leave_consequence=["GUARDS", "DEBT_FIRST"], threat_when="THIS_YEAR", documents_which=["CNIC"], children_count="2", withheld_amount="4,000", family_before="NO", stopped_returned="YES", stopped_year="2019", returned_year="2020", others_remember="CO_WORKER", others_year="2016", ngo_before="NO", has_cnic="NO", needs=["LEGAL", "CNIC", "EDUCATION"], consent_legal="YES", consent_identity="YES"),
         translation="In 2016 I took an advance of fifty thousand rupees from the kiln owner. They say the debt is now two lakh. They do not let us go outside. My children also work. Every week there is a deduction from our wages."),
    dict(key="danger", lang="sd", age_days=1, a=dict(danger_now="YES", safe_contact="DO_NOT_CONTACT", name_choice="NO_NAME", story="اسان کي وڃڻ نٿا ڏين. ڪالهه منهنجي ڀاءُ کي ماريو ويو. اسان کي ڊپ آهي.", work_type="FARM", district="Umerkot", can_leave="NO", threats="YES",
         documents_held="YES", children_work="YES", family_size="8", advance_taken="YES", advance_amount="DONT_KNOW", balance_claimed="٣ لک", current_age="28", start_age="DONT_KNOW", family_before="YES", has_cnic="NO", needs=["SHELTER", "HEALTHCARE", "LEGAL"],
         consent_legal="YES", consent_identity="NO")),
    dict(key="no_documents", lang="sd", age_days=3, a=dict(BASE, danger_now="NO", name="Sakina", story="اسان ٻني تي ڪم ڪريون ٿا. مزدوري نه ملي ٿي.", work_type="FARM", district="Badin", can_leave="SOMETIMES", threats="NO", documents_held="NO", children_work="NO", family_size="4",
         advance_taken="YES", advance_amount="30 hazar", balance_claimed="DONT_KNOW", wages_withheld="YES", current_age="45", start_age="DONT_KNOW", start_year="DONT_KNOW", start_vs_flood="BEFORE", family_before="YES", has_cnic="NO", needs=["CNIC", "BIRTH_CERTIFICATE", "FINANCIAL"],
         consent_legal="NO")),
    dict(key="overdue", lang="ur", age_days=14, referred_days=8, lawyer="lawyer2", a=dict(BASE, danger_now="NO", name="Rehana", story="میرے شوہر نے 80,000 روپے لیے تھے۔ اب ہم سب کام کرتے ہیں اور اجرت نہیں ملتی۔", work_type="BRICK_KILN", district="Matiari", can_leave="NO", threats="NO",
         documents_held="NO", children_work="NO", family_size="5", advance_taken="YES", advance_amount="80,000", balance_claimed="1 lakh 40 hazar", wage_amount="700", wage_unit="DAY", wages_withheld="YES", current_age="33", start_age="29", start_year="2022", has_cnic="YES",
         needs=["LEGAL"], consent_legal="YES", consent_identity="YES")),
    dict(key="second_escalation", lang="ps", age_days=20, referred_days=13, lawyer="lawyer2", a=dict(BASE, danger_now="NO", name="Gul", story="موږ په بټۍ کې کار کوو. مزدوري نه راکوي او تلو ته نه پرېږدي.", work_type="BRICK_KILN", district="Karachi", can_leave="NO", threats="YES", documents_held="YES",
         children_work="YES", family_size="7", advance_taken="YES", advance_amount="شپېته زره", balance_claimed="180000", wages_withheld="YES", current_age="40", start_age="34", start_vs_flood="AFTER", has_cnic="OTHER_PAPERS", needs=["LEGAL", "HEALTHCARE"], consent_legal="YES",
         consent_identity="NO")),
    dict(key="filing_waiting", lang="en", age_days=25, referred_days=12, lawyer="lawyer1", file=("matching_ledger_en", "LEDGER", "en"), a=dict(BASE, danger_now="NO", name="Danish", story="I took Rs 35,000 from the kiln owner in 2021. They cut money from our wages every week. I cannot leave until I pay.",
         work_type="BRICK_KILN", district="Tando Allahyar", can_leave="NO", threats="NO", documents_held="NO", children_work="NO", family_size="3", advance_taken="YES", advance_amount="35000", balance_claimed="95000", wage_amount="5000", wage_unit="WEEK", wages_withheld="YES",
         current_age="27", start_age="21", start_year="2021", has_cnic="YES", needs=["LEGAL"], consent_legal="YES", consent_identity="YES")),
    dict(key="submitted", lang="ur", age_days=60, referred_days=48, lawyer="lawyer1", a=dict(BASE, danger_now="NO", name="Yaqoob", story="ہم نے 2 لاکھ قرض لیا تھا اور دس سال سے زمین پر کام کر رہے ہیں۔ وہ شناختی کارڈ رکھ کر بیٹھے ہیں۔", work_type="FARM", district="Sanghar", can_leave="NO", threats="NO",
         documents_held="YES", children_work="NO", family_size="9", advance_taken="YES", advance_amount="2 لاکھ", balance_claimed="5 لاکھ", current_age="52", start_age="42", start_year="2016", has_cnic="NO", needs=["LEGAL", "CNIC", "EMPLOYMENT"], consent_legal="YES", consent_identity="YES")),
    dict(key="new_referral", lang="ps", age_days=6, referred_days=0, a=dict(BASE, danger_now="NO", name="Zarmina", story="زموږ معاش نه راکوي او پور هره ورځ زیاتېږي.", work_type="FACTORY", district="Karachi", can_leave="SOMETIMES", threats="NO", documents_held="NO", children_work="NO", family_size="2",
         advance_taken="YES", advance_amount="25 زره", balance_claimed="70 زره", wage_amount="15000", wage_unit="MONTH", wages_withheld="YES", current_age="24", start_age="22", has_cnic="YES", needs=["LEGAL"], consent_legal="YES", consent_identity="YES")),
    dict(key="ready_to_refer", lang="ur", age_days=9, approve=True, file=("farm_ledger_ur", "LEDGER", "ur"), a=dict(BASE, danger_now="NO", name="Haleema", story="ہم نے 2016 میں 40,000 روپے پیشگی لی۔ ہر فصل پر کٹوتی ہوتی ہے مگر قرض بڑھتا ہے۔", work_type="FARM", district="Mirpur Khas", can_leave="NO",
         threats="NO", documents_held="NO", children_work="YES", family_size="6", advance_taken="YES", advance_amount="40,000", balance_claimed="1 lakh 10 hazar", wages_withheld="YES", current_age="38", start_age="28", start_year="2015", has_cnic="YES", needs=["LEGAL", "EDUCATION"],
         consent_legal="YES", consent_identity="NO")),
    dict(key="rehabilitation", lang="sd", age_days=75, approve=True, rehab=True, a=dict(BASE, danger_now="NO", name="Ghulam", story="اسان هاڻي آزاد آهيون پر اسان وٽ شناختي ڪارڊ ناهي ۽ ٻارن کي اسڪول گهرجي.", work_type="FARM", district="Tharparkar", can_leave="YES", threats="NO", documents_held="NO",
         children_work="NO", family_size="5", advance_taken="YES", advance_amount="60000", current_age="41", start_age="30", has_cnic="NO", needs=["CNIC", "BIRTH_CERTIFICATE", "EDUCATION", "EMPLOYMENT", "HEALTHCARE"], consent_legal="NO")),
    dict(key="closed", lang="en", age_days=140, approve=True, closed=True, a=dict(BASE, danger_now="NO", name="Meena", story="My employer held back my pay for three months. I now have another job.", work_type="HOUSE", district="Karachi", can_leave="YES", threats="NO", documents_held="NO", children_work="NO",
         family_size="1", advance_taken="NO", wage_amount="18000", wage_unit="MONTH", wages_withheld="YES", current_age="30", start_age="28", has_cnic="YES", needs=["EMPLOYMENT"], consent_legal="NO")),
    dict(key="ocr_sindhi", lang="sd", age_days=5, file=("farm_ledger_sd", "LEDGER", "sd"), a=dict(BASE, danger_now="NO", name="Allah Dino", story="مون 2019 ۾ ٽيهه هزار پيشگي ورتي هئي. هر مهيني ڪٽوتي ٿئي ٿي.", work_type="FARM", district="Sujawal", can_leave="SOMETIMES", threats="NO", documents_held="NO",
         children_work="NO", family_size="4", advance_taken="YES", advance_amount="ٽيهه هزار", balance_claimed="85000", wages_withheld="YES", current_age="35", start_age="27", start_year="2019", start_vs_first_child="BEFORE", first_child_age="5", has_cnic="YES", needs=["LEGAL"],
         consent_legal="YES", consent_identity="YES")),
]


def _submit(db: Session, spec: dict) -> tuple[Case, str]:
    from .services.questions import BY_KEY

    s = intake.new_session(db, Language(spec["lang"]), intake.random_code(32))
    for key, val in spec["a"].items():
        q = BY_KEY[key]
        if val == "DONT_KNOW":
            intake.record_answer(db, s, key, method="DONT_KNOW")
        elif q.kind in ("choice", "select", "multi"):
            intake.record_answer(db, s, key, choice=val, method="CHOICE")
        else:
            intake.record_answer(db, s, key, text=val)
    db.flush()
    db.refresh(s)
    if spec.get("file"):
        name, kind, lang = spec["file"]
        data = (BACKEND_DIR / "demo_data" / f"{name}.png").read_bytes()
        key, digest = storage.save(data)
        db.add(EvidenceDocument(intake_session_id=s.id, kind=EvidenceKind(kind), original_filename=f"{name}.png", storage_key=key, mime_type="image/png", size_bytes=len(data), sha256=digest, uploaded_by_kind=ActorKind.WORKER, language_hint=lang,
                                is_synthetic=True, issues=[]))
        db.flush()
    case, code = intake.submit(db, s, consents={}, synthetic=True)
    if spec.get("ref"):
        case.reference, code = spec["ref"], spec["code"]
        case.access_code_hash = hash_password(code)
    case.submitted_at = now() - timedelta(days=spec["age_days"])
    for h in db.scalars(select(CaseStatusHistory).where(CaseStatusHistory.case_id == case.id)):
        h.at = case.submitted_at
    if case.immediate_danger:
        raise_urgent_review(db, case, "Worker Intake Agent")
    db.commit()
    return case, code


def _approve(db: Session, case: Case, user: User, comment: str) -> None:
    rv = db.scalar(select(HumanReview).where(HumanReview.case_id == case.id, HumanReview.review_type == ReviewType.CASE_APPROVAL, HumanReview.status == ReviewStatus.PENDING))
    rv.status, rv.decided_by_id, rv.decided_at, rv.comment = ReviewStatus.APPROVED, user.id, now(), comment
    db.commit()
    orchestrator.resume(rv.workflow_run_id, {"status": "APPROVED", "by": user.full_name, "comment": comment})
    db.expire_all()


def _confirm_rows(db: Session, case: Case, user: User, fixes: dict[tuple[str, str], str] | None = None) -> None:
    for t in db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id)):
        fixed = (fixes or {}).get((str(t.txn_date), t.kind.value))
        if fixed and f"{t.amount.normalize():f}" != fixed:
            t.original_values = {"date": str(t.txn_date), "kind": t.kind.value, "amount": f"{t.amount.normalize():f}", "description": t.description}
            t.amount, t.review_state = fixed, ReviewState.CORRECTED
        else:
            t.review_state = ReviewState.CONFIRMED
        t.reviewed_by_id = user.id


def _claim(db: Session, case: Case, cat: ClaimCategory) -> Claim | None:
    return db.scalar(select(Claim).where(Claim.case_id == case.id, Claim.category == cat))


def seed_cases(db: Session, staff: dict[str, User]) -> list[tuple[str, str, str]]:
    made = []
    sup, cw, inv = staff["supervisor"], staff["caseworker"], staff["investigator"]
    for spec in CASES:
        case, code = _submit(db, spec)
        run = orchestrator.create_run(db, case, "Worker submission")
        db.commit()
        orchestrator.start(run.id, case.id)
        db.expire_all()
        case = db.get(Case, case.id)
        k = spec["key"]
        case.assigned_to_id = inv.id if k in ("ready_to_refer", "ocr_sindhi", "kiln_conflict") else None if k in ("danger", "no_documents") else cw.id
        if spec.get("translation"):
            case.complaint.translation_en, case.complaint.translation_status = spec["translation"], "HUMAN_TRANSLATED"
        if k == "kiln_conflict":  # the example in the project brief: 50,000 / 80,000 / 60,000
            _confirm_rows(db, case, inv)
            db.add(WitnessStatement(case_id=case.id, witness_alias="Relative A", relationship_to_worker="FAMILY", is_independent=False, consent_given=True, safety_assessed=True, statement="I remember it was about sixty thousand. It was a long time ago.",
                                    topic=ClaimCategory.ADVANCE_AMOUNT, value_amount=60000, recorded_by_id=inv.id))
            db.add(WitnessStatement(case_id=case.id, witness_alias="Co-worker B", relationship_to_worker="CO_WORKER", is_independent=True, consent_given=True, safety_assessed=True, statement="A man sits at the gate. Families do not go out without asking him.",
                                    topic=ClaimCategory.MOVEMENT_RESTRICTION, relation="SUPPORTS", recorded_by_id=inv.id))
            db.add(CaseNote(case_id=case.id, author_id=inv.id, body="Page 1 of 3 only. Ask the worker whether anyone has photos of the other two pages. Do not approach the kiln."))
            db.flush()
            orchestrator.refresh(db, case, inv.full_name)
            db.expire_all()
            cl = _claim(db, case, ClaimCategory.MOVEMENT_RESTRICTION)
            human_decision(db, cl, inv, ClaimStatus.SUPPORTED, "A co-worker who is not related described the same restriction in a separate, private interview.")
        if k == "filing_waiting":
            _confirm_rows(db, case, cw)
            db.flush()
            orchestrator.refresh(db, case, cw.full_name)
            db.expire_all()
            human_decision(db, _claim(db, case, ClaimCategory.ADVANCE_AMOUNT), cw, ClaimStatus.SUPPORTED, "The ledger page and the worker's account give the same amount.")
        for ev in db.scalars(select(EvidenceDocument).where(EvidenceDocument.case_id == case.id)):
            if k in ("kiln_conflict", "filing_waiting"):
                ev.approved_for_legal, ev.approved_by_id = True, sup.id
        if k in ("kiln_conflict", "filing_waiting"):  # rebuild the draft now that evidence and claims have been reviewed
            db.flush()
            db.expire_all()
            execute(DocumentAgent(), Ctx(db=db, case=case))
            execute(QualityAgent(), Ctx(db=db, case=case))
        db.commit()
        if spec.get("approve") or "referred_days" in spec or k == "kiln_conflict":
            _approve(db, case, sup, "Checked. Open questions stay visible in the brief.")
            case = db.get(Case, case.id)
        if k == "kiln_conflict":
            spec = {**spec, "referred_days": 5, "lawyer": "lawyer1"}
        if "referred_days" in spec:
            at = now() - timedelta(days=spec["referred_days"], hours=2)
            ref = create_referral(db, case, sup, staff[spec["lawyer"]] if spec.get("lawyer") else None, "Please review and advise.", at)
            db.commit()
            _legal_story(db, k, case, ref, staff, at)
        if spec.get("rehab"):
            plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == case.id))
            progress = {"health_visit": (TaskStatus.DONE, "Family seen at the taluka hospital."), "birth_cert": (TaskStatus.WAITING_ON_SERVICE, "Form given to the Union Council."), "school": (TaskStatus.IN_PROGRESS, None), "cnic_check": (TaskStatus.IN_PROGRESS, None)}
            for t in plan.tasks:
                if t.template_key in progress:
                    t.status, t.outcome_note = progress[t.template_key]
                    t.assigned_to_id = cw.id
                    t.completed_at = now() if t.status == TaskStatus.DONE else None
        if spec.get("closed"):
            case.status, case.closed_at, case.closure_reason = CaseStatus.CLOSED, now() - timedelta(days=30), "The worker has a new job and asked us to close the case."
            case.retention_review_on = (now() + timedelta(days=690)).date()
            db.add(CaseStatusHistory(case_id=case.id, from_status="IN_REHABILITATION", to_status="CLOSED", actor_label=sup.full_name, note=case.closure_reason))
        db.commit()
        made.append((k, case.reference, code))
        print(f"  {k:<18} {case.reference}  secret code {code}  {case.status.value}")
    return made


DET = {"remedy_available": "Synthetic example: the lawyer records here why this remedy is available.", "other_remedies": "Synthetic example: the lawyer records which other remedies were considered.", "jurisdiction": "Synthetic example: district office for the workplace.",
       "procedure": "Synthetic example: written complaint.", "recipient_is_appropriate": "Synthetic example: this office has a role under the 2015 Act."}


def _legal_story(db: Session, k: str, case: Case, ref: LegalReferral, staff: dict[str, User], at: datetime) -> None:
    law, coord = staff["lawyer1"], staff["coordinator"]
    A = LawyerAction
    if k in ("overdue", "second_escalation"):
        steps = [7] if k == "overdue" else [4.2, 7, 10.5]
        for d in steps:
            execute(MonitoringAgent(ref), Ctx(db=db, case=case, at=at + timedelta(days=d, hours=1)))
            db.flush()
    if k in ("kiln_conflict", "filing_waiting", "submitted"):
        log_action(db, ref, law, A.ACCEPTED, "Accepted. I will read the brief and speak to the caseworker.", at=at + timedelta(days=1))
        ref.status = ReferralStatus.UNDER_LEGAL_REVIEW
    if k == "kiln_conflict":
        log_action(db, ref, law, A.INFORMATION_REQUESTED, "Please ask the worker when the ledger was written and whether more advances were taken after the first.", at=at + timedelta(days=3))
        ref.status = ReferralStatus.ADDITIONAL_INFORMATION_REQUIRED
        db.add(LegalFollowup(referral_id=ref.id, due_on=today() + timedelta(days=3), purpose="Check whether pages 2 and 3 of the ledger have been found", created_by_id=law.id))
    if k in ("filing_waiting", "submitted"):
        d = db.scalar(select(LegalDraft).where(LegalDraft.case_id == case.id, LegalDraft.status == "DRAFT").order_by(LegalDraft.created_at.desc()).limit(1))
        d.referral_id, d.status, d.approved_by_id, d.approved_at, d.approval_comment = ref.id, "APPROVED", law.id, at + timedelta(days=4), "Facts and sources checked for this synthetic example."
        log_action(db, ref, law, A.DRAFT_APPROVED, f"{d.title} (version {d.version})", at=at + timedelta(days=4))
        db.add(LegalReview(referral_id=ref.id, lawyer_id=law.id, review_type="ADVICE", conclusion="Synthetic example of advice: approach the district office first; keep other options open."))
        f = CourtFilingRecord(referral_id=ref.id, draft_id=d.id, recipient_type=RecipientType.DEPUTY_COMMISSIONER, recipient_name="Deputy Commissioner (synthetic example)", procedure_type="Written complaint", determinations=DET, proposed_by_id=law.id)
        db.add(f)
        db.flush()
        log_action(db, ref, law, A.FILING_PROPOSED, "Written complaint to the Deputy Commissioner (synthetic example)", at=now() - timedelta(days=1) if k == "filing_waiting" else at + timedelta(days=5))
        ref.status = ReferralStatus.READY_FOR_HUMAN_APPROVAL
        rv = HumanReview(case_id=case.id, review_type=ReviewType.EXTERNAL_SUBMISSION, title="Approve sending the case to Deputy Commissioner (synthetic example)?", reason="Needs the worker's consent and a legal coordinator's approval.", requested_by=law.full_name,
                         context={"filing_id": str(f.id), "referral_id": str(ref.id)})
        db.add(rv)
        db.flush()
        if k == "submitted":
            record_consent(db, case, ConsentScope.EXTERNAL_SUBMISSION, True, method="IN_PERSON", purpose=f"Send the case to: {f.recipient_name} ({f.procedure_type}).", user=law, filing=f)
            f.status, f.approved_by_id, f.approved_at, f.approval_comment = FilingStatus.APPROVED_FOR_SUBMISSION, coord.id, at + timedelta(days=7), "Consent seen. Approved."
            rv.status, rv.decided_by_id, rv.decided_at, rv.comment = ReviewStatus.APPROVED, coord.id, at + timedelta(days=7), "Consent seen. Approved."
            db.flush()
            f.status, f.confirmed_by_id, f.confirmed_at, f.filed_on, f.filing_number = FilingStatus.CONFIRMED_SUBMITTED, law.id, at + timedelta(days=8), (at + timedelta(days=8)).date(), "SYNTHETIC-001"
            log_action(db, ref, law, A.FILING_CONFIRMED, "Handed in at the office. Receipt number SYNTHETIC-001.", at=at + timedelta(days=8))
            ref.status = ReferralStatus.SUBMITTED_TO_COMPETENT_AUTHORITY
            db.add(LegalFollowup(referral_id=ref.id, due_on=today() + timedelta(days=6), purpose="Ask the office for a written reply", created_by_id=law.id))
    db.commit()


def reset(db: Session) -> None:
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    db.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    for t in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
        if db.scalar(text("SELECT to_regclass(:t)"), {"t": t}):
            db.execute(text(f"TRUNCATE {t}"))
    db.commit()


def other_key(db: Session) -> bool:
    """True if the stored cases were encrypted with a key this copy does not have."""
    try:
        db.scalar(select(Complaint.original_statement).where(Complaint.original_statement.is_not(None)).order_by(Complaint.created_at.desc()).limit(1))
        return False
    except Exception:
        db.rollback()
        return True


def main() -> int:
    s = get_settings()
    demo = s.demo_mode and not s.is_production
    with SessionLocal() as db:
        if "--reset" not in sys.argv and other_key(db):
            only_invented = not db.scalar(select(func.count()).select_from(Worker).where(Worker.is_synthetic.is_(False)))
            print("\nThis database was filled by another copy of the app, in another folder. Its cases are locked with that copy's secret key and cannot be opened here.")
            print("To keep them: close this window, copy the file backend\\.env and the folder backend\\storage from the old folder into this one, and run setup again.")
            if not demo:
                return 2
            if only_invented:
                print("They are only the invented demo cases, so they will now be replaced by fresh ones.")
            elif not sys.stdin.isatty() or input("Some cases were typed in by a person. Type DELETE to erase them all and start fresh, or press Enter to stop: ").strip() != "DELETE":
                print("Nothing was changed.")
                return 2
            sys.argv += ["--reset", "--yes"]
        if "--reset" in sys.argv:
            if not demo:
                print("--reset works only in demo mode.")
                return 2
            if db.scalar(select(func.count()).select_from(Worker).where(Worker.is_synthetic.is_(False))) and "--yes" not in sys.argv:
                print("This database contains cases that are not synthetic. Nothing was deleted. Add --yes if you really want to erase everything.")
                return 2
            reset(db)
            shutil.rmtree(s.storage_dir, ignore_errors=True)  # encrypted files of the demo cases just removed
        seed_access(db)
        print(f"Legal knowledge base: {seed_kb(db)} new record(s), {len(RECORDS)} in total.")
        real, fake = directory.seed(db, examples=demo)
        print(f"Organisations and services with public contact details: {real} new.")
        db.commit()
        if not demo:
            print("Production mode: no demo accounts or cases were created. Use  python -m app.create_admin")
            return 0
        staff = seed_staff(db)
        seed_lawyers(db, staff)
        if db.scalar(select(func.count()).select_from(Case)):
            print("Cases already exist; no demo cases were added.")
        else:
            print("Creating synthetic cases (each one runs through all agents, about a minute):")
            seed_cases(db, staff)
            audit.record(db, "demo.seeded", label="Seeder", cases=len(CASES))
            db.commit()
        seed_records(db, staff)
        if s.open_dashboards:
            print("\nThe dashboards open without a password on this computer. Choose whose view to see with \"View as\".")
        else:
            print(f"\nDemo password for every account: {DEMO_PASSWORD}")
            for login, _name, role, _org in STAFF:
                print(f"  {login + '@azadledger.example':<38} {ROLES[role][0]}")
    orchestrator.shutdown()
    engine.dispose()
    return 0



if __name__ == "__main__":
    raise SystemExit(main())
