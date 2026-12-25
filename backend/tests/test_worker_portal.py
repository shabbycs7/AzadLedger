from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import BACKEND_DIR
from app.models import AgentExecution, Case, Claim, Complaint, ConsentRecord, EvidenceDocument, HumanReview, IntakeAnswer, IntakeSession, Notification, WorkflowRun
from app.services.questions import QUESTIONS

from .conftest import must

PNG = (BACKEND_DIR / "demo_data" / "kiln_ledger_en.png").read_bytes()


def test_register_without_cnic_name_or_documents(client, complain, db):
    c = complain(name_choice="NO_NAME", has_cnic="NO")
    assert c["ledger_id"].startswith("AL-") and len(c["secret_code"]) == 8
    case = db.get(Case, c["id"])
    assert case.worker.identity_status.value == "IDENTITY_NOT_PROVIDED" and case.worker.full_name is None and case.worker.is_pseudonymous
    assert case.status.value == "AWAITING_HUMAN_REVIEW"  # not rejected


def test_a_complaint_with_only_the_starred_answers_is_accepted(client, db):
    r = client.post("/api/intake/sessions", json={"language": "sd"})
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.post("/api/intake/submit", json={"confirmed": True}, headers=h).status_code == 422
    must(client, h)
    r = client.post("/api/intake/submit", json={"confirmed": True}, headers=h)
    assert r.status_code == 200
    case = db.scalar(select(Case).where(Case.reference == r.json()["reference"]))
    assert case.status.value == "AWAITING_HUMAN_REVIEW" and len(case.complaint.missing_information) > 5


def test_pseudonym_is_used_and_real_name_is_not_asked_again(complain, db):
    case = db.get(Case, complain(name_choice="NICKNAME", name="Sooraj")["id"])
    assert case.worker.alias == "Sooraj" and case.worker.full_name is None


@pytest.mark.parametrize("lang,story,amount,expect", [
    ("ur", "وہ ہمیں باہر نہیں جانے دیتے۔ بچے بھی کام کرتے ہیں۔", "پچاس ہزار", 50000), ("sd", "اسان کي وڃڻ نٿا ڏين.", "ٽيهه هزار", 30000), ("ps", "موږ تلو ته نه پرېږدي.", "پنځوس زره", 50000), ("en", "They do not let us leave.", "50 thousand", 50000)])
def test_multilingual_intake_keeps_the_original_words(complain, db, lang, story, amount, expect):
    case = db.get(Case, complain(lang=lang, story=story, advance_amount=amount)["id"])
    comp = case.complaint
    assert comp.original_statement == story and comp.language.value == lang
    claim = db.scalar(select(Claim).where(Claim.case_id == case.id, Claim.category == "ADVANCE_AMOUNT"))
    assert claim.value_amount == expect and amount in claim.original_wording
    if lang != "en":
        assert comp.translation_en is None and comp.translation_status == "WAITING_FOR_TRANSLATION"  # nothing is made up in mock mode


def test_every_question_exists_in_four_languages():
    for q in QUESTIONS:
        for t in (q.text, *(lab for _, lab in q.options), *([q.summary] if q.summary else []), *([q.help] if q.help else [])):
            assert set(t) == {"en", "ur", "sd", "ps"} and all(t.values()), q.key


def test_worker_can_correct_before_sending_and_both_versions_are_kept(client, complain, db):
    h = complain(submit=False, advance_amount="50,000")
    client.post("/api/intake/answer", json={"key": "advance_amount", "text": "60,000"}, headers=h)
    line = next(x for x in client.get("/api/intake/summary", headers=h).json()["lines"] if x["key"] == "advance_amount")
    assert line["value"] == "Rs. 60,000" and line["corrected"]
    ref = client.post("/api/intake/submit", json={"confirmed": True, "correction_note": "It was sixty."}, headers=h).json()["reference"]
    case = db.scalar(select(Case).where(Case.reference == ref))
    sid = db.scalar(select(IntakeSession.id).where(IntakeSession.case_id == case.id))
    versions = db.scalars(select(IntakeAnswer).where(IntakeAnswer.session_id == sid, IntakeAnswer.question_key == "advance_amount")).all()
    assert sorted((v.original_answer, v.superseded) for v in versions) == [("50,000", True), ("60,000", False)]
    assert db.scalar(select(Complaint.worker_correction_note).where(Complaint.case_id == case.id)) == "It was sixty."


def test_nothing_is_created_without_worker_confirmation(client, complain):
    h = complain(submit=False)
    assert client.post("/api/intake/submit", json={"confirmed": False}, headers=h).status_code == 422


def test_immediate_danger_goes_to_a_person_at_once(complain, db):
    c = complain(danger_now="YES", safe_contact="DO_NOT_CONTACT")
    rv = db.scalar(select(HumanReview).where(HumanReview.case_id == c["id"], HumanReview.review_type == "URGENT_SAFETY"))
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.case_id == c["id"]))
    assert rv and rv.created_at < run.updated_at and "asked not to be contacted" in rv.reason
    assert db.scalar(select(Case.priority_level).where(Case.id == c["id"])).value == "CRITICAL"
    assert db.scalar(select(Notification).where(Notification.case_id == c["id"], Notification.kind == "URGENT_SAFETY"))


def test_danger_in_the_story_is_noticed_too(complain, db):
    assert db.get(Case, complain(danger_now="NO", story="They have locked us in a room.")["id"]).immediate_danger


def test_tracking_needs_reference_and_secret_code(client, complain):
    c = complain()
    assert client.post("/api/worker/login", json={"reference": c["reference"], "code": "WRONG234"}).status_code == 401
    tok = client.post("/api/worker/login", json={"reference": c["reference"].lower(), "code": c["secret_code"].lower()}).json()["token"]
    body = client.get("/api/worker/case", headers={"Authorization": f"Bearer {tok}"})
    assert body.status_code == 200 and body.json()["reference"] == c["reference"]
    assert "kiln" not in body.text.lower() and "50,000" not in body.text  # safe if someone else sees the screen
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {tok}"}).status_code == 401  # a worker token is not a staff token


def test_worker_can_ask_for_help_later_and_withdraw_consent(client, complain, db):
    c = complain()
    h = {"Authorization": "Bearer " + client.post("/api/worker/login", json={"reference": c["reference"], "code": c["secret_code"]}).json()["token"]}
    assert client.post("/api/worker/request", json={"need": "SHELTER"}, headers=h).status_code == 200
    assert any(s["category"] == "SHELTER" for s in client.get("/api/worker/case", headers=h).json()["support"])
    client.post("/api/worker/consent", json={"scope": "SHARE_WITH_LEGAL_TEAM", "granted": False}, headers=h)
    assert client.get("/api/worker/case", headers=h).json()["consents"]["SHARE_WITH_LEGAL_TEAM"] is False
    assert db.scalar(select(ConsentRecord).where(ConsentRecord.case_id == c["id"], ConsentRecord.withdrawn_at.is_not(None)))


def test_ocr_reads_a_document_but_does_not_treat_it_as_verified(client, complain, db, staff):
    c = complain(files=[("ledger.png", PNG, "LEDGER")])
    ev = db.scalar(select(EvidenceDocument).where(EvidenceDocument.case_id == c["id"]))
    d = client.get(f"/api/cases/{c['id']}", headers=staff("caseworker")).json()
    assert d["evidence"][0]["ocr"]["review_state"] == "UNREVIEWED" and "80,000" in d["evidence"][0]["ocr"]["text"]
    assert d["transactions"] and all(t["review_state"] == "UNREVIEWED" for t in d["transactions"])
    assert (ev.page_number, ev.total_pages) == (1, 3)
    adv = next(x for x in d["claims"] if x["category"] == "ADVANCE_AMOUNT")
    assert adv["status"] == "CONFLICTING" and adv["reviewed_by"] is None


def test_uploads_are_checked_by_content_and_stored_encrypted(client, complain, db):
    h = complain(submit=False)
    bad = client.post("/api/intake/upload", files={"file": ("photo.png", b"<script>alert(1)</script>")}, data={"kind": "PHOTO"}, headers=h)
    assert bad.status_code == 415
    big = client.post("/api/intake/upload", files={"file": ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * (11 * 1024 * 1024))}, data={"kind": "PHOTO"}, headers=h)
    assert big.status_code == 413
    broken = client.post("/api/intake/upload", files={"file": ("a.png", PNG[:900])}, data={"kind": "PHOTO"}, headers=h)
    assert broken.status_code == 415 and "damaged" in broken.json()["detail"]
    ok = client.post("/api/intake/upload", files={"file": ("../../evil.png", PNG)}, data={"kind": "PHOTO"}, headers=h).json()
    from app.config import get_settings

    key = db.scalar(select(EvidenceDocument.storage_key).where(EvidenceDocument.id == ok["id"]))
    raw = (Path(get_settings().storage_dir) / key[:2] / f"{key}.enc").read_bytes()
    assert not raw.startswith(b"\x89PNG") and PNG[:200] not in raw


def test_voice_without_a_speech_engine_is_saved_not_invented(client, complain, db):
    h = complain(submit=False)
    r = client.post("/api/intake/voice", files={"file": ("rec.webm", b"\x1aE\xdf\xa3" + b"0" * 500)}, headers=h).json()
    assert r["transcript"] is None and r["method"] == "AWAITING_HUMAN_TRANSCRIPTION"


def test_all_agents_ran_and_the_run_waits_for_a_person(complain, db):
    c = complain()
    ran = set(db.scalars(select(AgentExecution.agent_code).where(AgentExecution.case_id == c["id"], AgentExecution.status == "SUCCEEDED")))
    assert ran == {"INTAKE", "IDENTITY", "EVIDENCE", "EMPLOYMENT", "DEBT", "CLAIMS", "CONFLICTS", "LEGAL", "PRIORITY", "REHAB", "DOCUMENTS", "QUALITY"}
    assert db.scalar(select(WorkflowRun.status).where(WorkflowRun.case_id == c["id"])).value == "WAITING_FOR_HUMAN"
