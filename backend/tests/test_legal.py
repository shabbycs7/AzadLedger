import io
import re
from datetime import date, timedelta

import pytest
from sqlalchemy import select, update

from app.agents.legal import answer_question
from app.agents.monitoring import scan
from app.agents.quality import check_text
from app.clock import now
from app.config import BACKEND_DIR
from app.legal import retriever
from app.legal.import_official import import_pdf
from app.legal.kb_seed import RECORDS
from app.models import Case, CourtFilingRecord, EscalationRecord, LegalReference, LegalReferral, Notification

PNG = (BACKEND_DIR / "demo_data" / "kiln_ledger_en.png").read_bytes()
DET = dict(remedy_available="Checked: this route is open.", other_remedies="Magistrate complaint considered.", jurisdiction="District of the workplace", procedure="Written complaint", recipient_is_appropriate="Has a role under the Act")


# ---------------------------------------------------------------- knowledge base


def test_every_record_has_a_source_and_no_ai_typed_statute_text(db):
    rows = db.scalars(select(LegalReference)).all()
    assert len(rows) >= len(RECORDS)
    for x in rows:
        assert x.source_url.startswith("https://") and x.issuing_authority and x.document_version and x.last_verified_on and x.jurisdiction
        assert (x.text_status.value == "SUMMARY_ONLY") == (x.exact_text is None)


@pytest.mark.parametrize("q,act,section", [("Do I have to repay the peshgi?", "SBLSA2015", "section 6"), ("قرض واپس کرنا ضروری ہے؟", "SBLSA2015", "section 6"), ("who can file a complaint about children working", "SPECA2017", "section 17"),
                                           ("my wages were not paid", "SPWA2015", "section 15"), ("is bonded labour a bailable offence", "SBLSA2015", "section 17")])
def test_legal_retrieval_finds_the_right_provision(db, q, act, section):
    r = answer_question(db, q)
    assert r["answered"] and (r["sources"][0]["act_code"], r["sources"][0]["section"]) == (act, section)
    assert "[1]" in r["answer"] and r["sources"][0]["source_url"]


@pytest.mark.parametrize("q", ["What is the minimum wage in Sindh?", "landlord eviction notice period", "recipe for biryani"])
def test_no_source_means_no_answer(db, q):
    r = answer_question(db, q)
    assert not r["answered"] and r["sources"] == []


def test_unconfirmed_2021_rules_are_disclosed_but_never_cited(db):
    r = answer_question(db, "What do the bonded labour rules 2021 say?")
    assert not any(s["act_code"] == "SBLSR2021" for s in r["sources"]) and r["not_citable"][0]["act_code"] == "SBLSR2021"


def test_invented_provisions_are_caught(db):
    assert retriever.unknown_citations(db, "Under section 499 and Article 11 of the Constitution") == ["section 499"]


def test_generated_drafts_cite_only_known_provisions(complain, db):
    from app.models import LegalDraft

    d = db.scalar(select(LegalDraft).where(LegalDraft.case_id == complain(children_work="YES", threats="YES", wages_withheld="YES")["id"]))
    assert retriever.unknown_citations(db, d.body) == [] and "Rules, 2021" not in d.body
    known = {f"{a}, {s}" for a, s in db.execute(select(LegalReference.act_name, LegalReference.section))}
    assert d.citations and set(d.citations) <= known
    assert not [f for f in d.quality_findings if f["level"] == "BLOCK"]


def test_quality_agent_blocks_bad_text(complain, db):
    case = db.get(Case, complain(name_choice="REAL_NAME", name="Karam Ali Testwala", safe_contact="PHONE_CALL", phone="0301 7654321")["id"])
    text = "Karam Ali Testwala (0301 7654321, CNIC 41301-1234567-1) is lying. Under section 777 he owes Rs. 123,456. The case has been filed in the High Court."
    checks = {f["check"] for f in check_text(db, case, text) if f["level"] == "BLOCK"}
    assert checks == {"Neutral language", "Citations", "Private information", "Amounts", "Filing status"}


def test_official_text_import_from_a_pdf(db):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in ["SYNTHETIC TEST ACT", "3. This Act shall apply in this synthetic test document only and nowhere else.", "4. (1) Synthetic sentence one for the importer test.", "(2) Synthetic sentence two for the importer test.",
                 "5. Synthetic section five follows here for the importer test document."]:
        pdf.drawString(60, y, line)
        y -= 22
    pdf.save()
    res = import_pdf(db, "SBLSA2015", buf.getvalue(), "https://example.org/act.pdf")
    assert "section 4" in res["imported"] and "section 6" in res["not_found"]
    x = db.scalar(select(LegalReference).where(LegalReference.act_code == "SBLSA2015", LegalReference.section == "section 4"))
    assert "Synthetic sentence two" in x.exact_text and x.source_sha256 == res["sha256"] and x.retrieved_at
    db.execute(update(LegalReference).where(LegalReference.act_code == "SBLSA2015").values(exact_text=None, text_status="SUMMARY_ONLY", source_sha256=None, retrieved_at=None))
    db.commit()


# ---------------------------------------------------------------- referral


def test_referral_needs_human_approval_and_consent(client, complain, approve, staff):
    c = complain()
    body = {"note": "Please review"}
    r = client.post(f"/api/cases/{c['id']}/refer", json=body, headers=staff("supervisor"))
    assert r.status_code == 409 and "review and approve" in r.json()["detail"]
    approve(c["id"])
    h = {"Authorization": "Bearer " + client.post("/api/worker/login", json={"reference": c["reference"], "code": c["secret_code"]}).json()["token"]}
    client.post("/api/worker/consent", json={"scope": "SHARE_WITH_LEGAL_TEAM", "granted": False}, headers=h)
    r = client.post(f"/api/cases/{c['id']}/refer", json=body, headers=staff("supervisor"))
    assert r.status_code == 409 and "not agreed" in r.json()["detail"]


def test_lawyer_gets_a_compiled_brief_without_identity_unless_agreed(client, referred, staff):
    r = referred(name_choice="REAL_NAME", name="Hidden Person", consent_identity="NO")
    d = client.get(f"/api/legal/referrals/{r['referral']}", headers=staff("lawyer1"))
    b = d.json()["brief"]
    assert "Hidden Person" not in d.text and b["worker"]["name"] is None and d.json()["contact"] is None
    assert b["claims"] and b["provisions"] and b["timeline"] and "open_questions" in b and b["pathways"]
    r2 = referred(name_choice="REAL_NAME", name="Shared Person", consent_identity="YES")
    assert client.get(f"/api/legal/referrals/{r2['referral']}", headers=staff("lawyer1")).json()["brief"]["worker"]["name"] == "Shared Person"


def test_lawyers_see_only_their_own_cases_and_only_approved_evidence(client, referred, staff):
    r = referred(files=[("l.png", PNG, "LEDGER")])
    assert client.get(f"/api/legal/referrals/{r['referral']}", headers=staff("lawyer2")).status_code == 404
    assert client.get(f"/api/cases/{r['id']}", headers=staff("lawyer1")).status_code == 403
    d = client.get(f"/api/legal/referrals/{r['referral']}", headers=staff("lawyer1")).json()
    assert d["evidence"] == []
    ev = client.get(f"/api/cases/{r['id']}", headers=staff("caseworker")).json()["evidence"][0]["id"]
    assert client.get(f"/api/legal/referrals/{r['referral']}/evidence/{ev}", headers=staff("lawyer1")).status_code == 404
    client.patch(f"/api/cases/{r['id']}/evidence/{ev}", json={"approved_for_legal": True}, headers=staff("caseworker"))
    f = client.get(f"/api/legal/referrals/{r['referral']}/evidence/{ev}", headers=staff("lawyer1"))
    assert f.status_code == 200 and f.content == PNG


def act(client, staff, ref, action, who="lawyer1", details="Reviewed the file"):
    return client.post(f"/api/legal/referrals/{ref}/actions", json={"action": action, "details": details}, headers=staff(who))


def get(client, staff, ref, who="coordinator"):
    return client.get(f"/api/legal/referrals/{ref}", headers=staff(who)).json()


# ---------------------------------------------------------------- the 7-day follow-up


def test_day_seven_without_action(client, referred, staff, db):
    r = referred()
    scan(db, now() + timedelta(days=6))
    assert get(client, staff, r["referral"])["status"] == "AWAITING_LAWYER_ACKNOWLEDGEMENT"
    get(client, staff, r["referral"], "lawyer1")  # only looking at the case is not an action
    res = scan(db, now() + timedelta(days=7, hours=1))
    mine = next(x for x in res["referrals_with_action"] if x["referral"] == r["referral"])
    assert mine["actions"] == ["MARKED_OVERDUE"] and mine["statutory_deadline"] is False and mine["sent_outside"] is False
    d = get(client, staff, r["referral"])
    assert d["status"] == "OVERDUE" and d["escalations"][0]["level"] == 1 and "not a legal deadline" in d["escalations"][0]["brief"]
    assert not any("HIGH_COURT" in x["code"] for x in d["escalations"][0]["recommendations"])
    who = {n.user_id for n in db.scalars(select(Notification).where(Notification.referral_id == r["referral"], Notification.kind == "REFERRAL_OVERDUE"))}
    from app.models import User

    assert {u.role.code.value for u in db.scalars(select(User).where(User.id.in_(who)))} == {"LAWYER", "LEGAL_COORDINATOR", "NGO_SUPERVISOR"}
    before = len(db.scalars(select(Notification)).all())
    scan(db, now() + timedelta(days=7, hours=2))  # running again does not repeat alerts
    assert len(db.scalars(select(Notification).where(Notification.referral_id == r["referral"], Notification.kind == "REFERRAL_OVERDUE")).all()) == len(who) and before


def test_second_level_lists_options_for_a_lawyer_and_files_nothing(client, referred, staff, db):
    r = referred()
    scan(db, now() + timedelta(days=7, hours=1))
    scan(db, now() + timedelta(days=10, hours=1))
    d = get(client, staff, r["referral"])
    assert d["status"] == "ESCALATION_RECOMMENDED" and d["filings"] == [] and [e["status"] for e in d["escalations"]] == ["RECOMMENDED", "SUPERSEDED"]
    recs = {x["code"]: x for x in d["escalations"][0]["recommendations"]}
    assert recs["HIGH_COURT_REVIEW"]["automatic"] is False and "does not by itself open this route" in recs["HIGH_COURT_REVIEW"]["explanation"]
    # even an approved High Court route creates no filing and no court status
    eid = d["escalations"][0]["id"]
    assert client.post(f"/api/legal/escalations/{eid}/decide", json={"decision": "APPROVED", "pathway": "HIGH_COURT_REVIEW", "note": "Ask counsel for an opinion."}, headers=staff("coordinator")).status_code == 200
    d = get(client, staff, r["referral"])
    assert d["filings"] == [] and d["status"] not in ("COURT_PROCEEDINGS", "SUBMITTED_TO_COMPETENT_AUTHORITY")


def test_lawyer_action_stops_and_restarts_the_clock(client, referred, staff, db):
    r = referred()
    scan(db, now() + timedelta(days=7, hours=1))
    assert act(client, staff, r["referral"], "ACCEPT").status_code == 200
    d = get(client, staff, r["referral"])
    assert d["status"] == "UNDER_LEGAL_REVIEW" and d["overdue_since"] is None and d["escalation_level"] == 0 and d["escalations"][0]["status"] == "ACTIONED"
    scan(db, now() + timedelta(days=6))
    assert get(client, staff, r["referral"])["status"] == "UNDER_LEGAL_REVIEW"


def test_reassignment_moves_access_and_restarts_the_clock(client, referred, staff, db):
    r = referred()
    db.execute(update(LegalReferral).where(LegalReferral.id == r["referral"]).values(referred_at=now() - timedelta(days=9), due_at=now() - timedelta(days=2)))
    db.commit()
    assert get(client, staff, r["referral"])["days_without_action"] == 9
    scan(db, now() + timedelta(days=7, hours=1))
    lid = r["lawyers"]["Adv. Bilal Achakzai"]
    assert client.post(f"/api/legal/referrals/{r['referral']}/assign", json={"lawyer_id": lid, "reason": "No reply"}, headers=staff("lawyer1")).status_code == 403
    assert client.post(f"/api/legal/referrals/{r['referral']}/assign", json={"lawyer_id": lid, "reason": "No reply in 7 days"}, headers=staff("coordinator")).status_code == 200
    assert client.get(f"/api/legal/referrals/{r['referral']}", headers=staff("lawyer1")).status_code == 404
    d = get(client, staff, r["referral"], "lawyer2")
    assert d["status"] == "REASSIGNED" and d["overdue_since"] is None and len(d["assignments"]) == 2 and d["days_without_action"] == 0


# ---------------------------------------------------------------- external submission


def approved_draft(client, staff, ref):
    act(client, staff, ref, "ACCEPT")
    d = client.post(f"/api/legal/referrals/{ref}/drafts", json={"title": "Complaint to the district office"}, headers=staff("lawyer1")).json()["draft"]
    r = client.post(f"/api/legal/drafts/{d['id']}/approve", json={"comment": "Read and approved"}, headers=staff("lawyer1"))
    assert r.status_code == 200, r.text
    return d["id"]


def propose(client, staff, ref, draft, kind="DEPUTY_COMMISSIONER", who="lawyer1"):
    return client.post(f"/api/legal/referrals/{ref}/filings", json=dict(draft_id=draft, recipient_type=kind, recipient_name="District office", procedure_type="Complaint", determinations=DET), headers=staff(who))


def test_external_submission_needs_draft_consent_and_second_person(client, referred, staff, db):
    r = referred()
    ref = r["referral"]
    d = client.post(f"/api/legal/referrals/{ref}/drafts", json={"title": "Complaint"}, headers=staff("lawyer1")).json()["draft"]
    assert propose(client, staff, ref, d["id"]).status_code == 409  # not approved yet
    assert client.post(f"/api/legal/drafts/{d['id']}/approve", json={"comment": "Approve"}, headers=staff("coordinator")).status_code == 403  # only a lawyer
    draft = approved_draft(client, staff, ref)
    fid = propose(client, staff, ref, draft).json()["filing_id"]
    ok = {"decision": "APPROVED", "comment": "All in order"}
    assert client.post(f"/api/legal/filings/{fid}/decide", json=ok, headers=staff("lawyer1")).status_code == 403
    r1 = client.post(f"/api/legal/filings/{fid}/decide", json=ok, headers=staff("coordinator"))
    assert r1.status_code == 409 and "not agreed" in r1.json()["detail"]
    h = {"Authorization": "Bearer " + client.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    assert client.get("/api/worker/case", headers=h).json()["consent_requests"][0]["filing_id"] == fid
    assert client.post("/api/worker/consent", json={"scope": "EXTERNAL_SUBMISSION", "granted": True, "filing_id": fid}, headers=h).status_code == 200
    conf = {"filed_on": date.today().isoformat(), "i_confirm_it_was_actually_filed": True}
    assert client.post(f"/api/legal/filings/{fid}/confirm", json=conf, headers=staff("lawyer1")).status_code == 409  # not approved yet
    assert client.post(f"/api/legal/filings/{fid}/decide", json=ok, headers=staff("coordinator")).status_code == 200
    assert get(client, staff, ref)["status"] == "READY_FOR_HUMAN_APPROVAL"  # approved is not the same as filed
    assert client.post(f"/api/legal/filings/{fid}/confirm", json={**conf, "i_confirm_it_was_actually_filed": False}, headers=staff("lawyer1")).status_code == 422
    assert client.post(f"/api/legal/filings/{fid}/confirm", json=conf, headers=staff("lawyer1")).status_code == 200
    d = get(client, staff, ref)
    f = d["filings"][0]
    assert d["status"] == "SUBMITTED_TO_COMPETENT_AUTHORITY" and f["approved_by"]["name"] == "Laila Qazi" and f["approved_at"] and f["confirmed_by"]["name"] == "Adv. Nadia Mirbahar"


def test_worker_refusal_stops_the_submission(client, referred, staff):
    r = referred()
    fid = propose(client, staff, r["referral"], approved_draft(client, staff, r["referral"])).json()["filing_id"]
    client.post(f"/api/legal/filings/{fid}/consent", json={"granted": False, "method": "PHONE", "explained": True, "note": "Worker is afraid"}, headers=staff("lawyer1"))
    assert client.post(f"/api/legal/filings/{fid}/decide", json={"decision": "APPROVED", "comment": "go ahead"}, headers=staff("coordinator")).status_code == 409


def test_court_status_cannot_be_set_by_hand(client, referred, staff):
    r = referred()
    act(client, staff, r["referral"], "ACCEPT")
    for s in ("COURT_PROCEEDINGS", "SUBMITTED_TO_COMPETENT_AUTHORITY"):
        assert client.post(f"/api/legal/referrals/{r['referral']}/status", json={"status": s, "note": "done"}, headers=staff("lawyer1")).status_code == 422


def test_high_court_needs_a_lawyers_written_determinations(client, referred, staff, db):
    r = referred()
    draft = approved_draft(client, staff, r["referral"])
    assert propose(client, staff, r["referral"], draft, "HIGH_COURT", who="coordinator").status_code == 403
    bad = client.post(f"/api/legal/referrals/{r['referral']}/filings", json=dict(draft_id=draft, recipient_type="HIGH_COURT", recipient_name="High Court", procedure_type="Petition", determinations={**DET, "other_remedies": ""}), headers=staff("lawyer1"))
    assert bad.status_code == 422
    assert db.scalar(select(CourtFilingRecord).join(LegalReferral, LegalReferral.id == CourtFilingRecord.referral_id).where(LegalReferral.id == r["referral"])) is None


def test_withdrawn_consent_locks_the_legal_file(client, referred, staff):
    r = referred()
    h = {"Authorization": "Bearer " + client.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    client.post("/api/worker/consent", json={"scope": "SHARE_WITH_LEGAL_TEAM", "granted": False}, headers=h)
    d = get(client, staff, r["referral"], "lawyer1")
    assert d["brief"] is None and d["statement"] is None and d["consent_active"] is False
    assert act(client, staff, r["referral"], "NOTE").status_code == 409


def test_draft_versions_and_word_download(client, referred, staff):
    r = referred()
    ref = r["referral"]
    d1 = client.post(f"/api/legal/referrals/{ref}/drafts", json={"title": "Complaint"}, headers=staff("lawyer1")).json()["draft"]
    d2 = client.post(f"/api/legal/referrals/{ref}/drafts", json={"title": "Complaint", "body": "# Complaint\nThe worker reports an advance of Rs. 50,000.", "parent_id": d1["id"]}, headers=staff("lawyer1")).json()["draft"]
    assert d2["version"] == 2 and {x["id"]: x["status"] for x in get(client, staff, ref)["drafts"]}[d1["id"]] == "SUPERSEDED"
    from docx import Document

    f = client.get(f"/api/legal/drafts/{d2['id']}/docx", headers=staff("lawyer1"))
    doc = Document(io.BytesIO(f.content))
    assert "Not filed" in doc.sections[0].header.paragraphs[0].text and "Rs. 50,000" in "\n".join(p.text for p in doc.paragraphs)


def test_flagged_draft_needs_explicit_check(client, referred, staff):
    r = referred()
    d = client.post(f"/api/legal/referrals/{r['referral']}/drafts", json={"title": "Complaint", "body": "Relying on section 999 of an Act."}, headers=staff("lawyer1")).json()["draft"]
    assert d["findings"][0]["check"] == "Citations"
    assert client.post(f"/api/legal/drafts/{d['id']}/approve", json={"comment": "Approve it"}, headers=staff("lawyer1")).status_code == 409
    assert client.post(f"/api/legal/drafts/{d['id']}/approve", json={"comment": "I checked this section myself", "checked_flags": True}, headers=staff("lawyer1")).status_code == 200


def test_escalation_texts_do_not_present_a_minister_as_a_court():
    from app.agents.monitoring import LEVEL_2

    t = next(x for x in LEVEL_2 if x["code"] == "GOVERNMENT_REPRESENTATION")["explanation"]
    assert "not a court" in t and not re.search(r"next judicial", t)


def test_a_second_silence_escalates_again(client, referred, staff, db):
    """The lawyer acts after the first escalation, then goes quiet for another week."""
    r = referred()
    scan(db, now() + timedelta(days=7, hours=1))
    act(client, staff, r["referral"], "NOTE")
    res = scan(db, now() + timedelta(days=7, hours=2))
    assert res["could_not_check"] == []
    d = get(client, staff, r["referral"])
    assert d["status"] == "OVERDUE" and [e["status"] for e in d["escalations"]] == ["RECOMMENDED", "ACTIONED"]


def test_one_broken_case_does_not_stop_monitoring(referred, db, monkeypatch):
    from app.agents.monitoring import MonitoringAgent

    bad, good = referred(), referred()
    original = MonitoringAgent.run

    def sometimes(self, ctx):
        if str(self.ref.id) == bad["referral"]:
            raise RuntimeError("broken record")
        return original(self, ctx)

    monkeypatch.setattr(MonitoringAgent, "run", sometimes)
    res = scan(db, now() + timedelta(days=7, hours=1))
    assert res["could_not_check"] == [bad["reference"]] and good["reference"] in {x["case"] for x in res["referrals_with_action"]}


def test_one_escalation_per_level(referred, db):
    r = referred()
    for h in (1, 2, 3):
        scan(db, now() + timedelta(days=7, hours=h))
    assert len(db.scalars(select(EscalationRecord).where(EscalationRecord.referral_id == r["referral"])).all()) == 1
