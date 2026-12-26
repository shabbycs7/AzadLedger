import re

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.agents import orchestrator
from app.agents.base import Agent
from app.agents.debt import DebtAgent
from app.config import BACKEND_DIR
from app.models import AgentExecution, AuditLog, Case, Claim, HumanReview, LegalDraft, RehabilitationTask, WorkflowRun

PNG = (BACKEND_DIR / "demo_data" / "kiln_ledger_en.png").read_bytes()
W = dict(alias="Relative", relationship="FAMILY", independent=False, consent_given=True, safety_assessed=True, statement="It was about sixty thousand.", topic="ADVANCE_AMOUNT", amount=60000)


def detail(client, staff, cid):
    return client.get(f"/api/cases/{cid}", headers=staff("caseworker")).json()


def test_brief_example_three_accounts_no_winner(client, complain, staff):
    """Worker 50,000, ledger 80,000, family member 60,000."""
    c = complain(files=[("ledger.png", PNG, "LEDGER")], advance_amount="50,000")
    assert client.post(f"/api/cases/{c['id']}/witnesses", json=W, headers=staff("investigator")).status_code == 200
    d = detail(client, staff, c["id"])
    x = next(k for k in d["conflicts"] if k["topic"] == "ADVANCE_AMOUNT")
    assert {a["value"] for a in x["accounts"]} == {"Rs. 50,000", "Rs. 80,000", "Rs. 60,000"}
    assert "None has been chosen as correct" in x["summary"] and x["questions"] and x["safe_steps"]
    assert next(k for k in d["claims"] if k["category"] == "ADVANCE_AMOUNT")["amount"] == "50000"  # the claim itself is unchanged


def test_witness_needs_consent_and_safety_check(client, complain, staff):
    c = complain()
    for k in ("consent_given", "safety_assessed"):
        assert client.post(f"/api/cases/{c['id']}/witnesses", json={**W, k: False}, headers=staff("investigator")).status_code == 422


def test_missing_documents_never_disprove_or_reject(client, complain, staff):
    c = complain()
    d = detail(client, staff, c["id"])
    assert d["status"] == "AWAITING_HUMAN_REVIEW" and {x["status"] for x in d["claims"]} == {"UNVERIFIED"}
    cl = d["claims"][0]
    r = client.post(f"/api/cases/{c['id']}/claims/{cl['id']}/review", json={"status": "DISPROVED", "comment": "There are no documents."}, headers=staff("investigator"))
    assert r.status_code == 409 and "not enough" in r.json()["detail"]


def test_human_claim_decision_is_recorded_and_not_overwritten_by_agents(client, complain, staff):
    c = complain()
    cl = next(x for x in detail(client, staff, c["id"])["claims"] if x["category"] == "MOVEMENT_RESTRICTION")
    r = client.post(f"/api/cases/{c['id']}/claims/{cl['id']}/review", json={"status": "PARTIALLY_SUPPORTED", "comment": "A neighbour confirmed part of this."}, headers=staff("investigator"))
    assert r.status_code == 200
    client.post(f"/api/cases/{c['id']}/refresh", headers=staff("caseworker"))
    after = next(x for x in detail(client, staff, c["id"])["claims"] if x["id"] == cl["id"])
    assert after["status"] == "PARTIALLY_SUPPORTED" and after["proposed_status"] == "UNVERIFIED" and after["reviewed_by"]["name"] == "Iqra Laghari"
    assert after["original_wording"] and [h["proposal"] for h in after["history"]].count(False) >= 2


def test_database_itself_blocks_a_disproved_claim_without_a_reviewer(complain, db):
    c = complain()
    with pytest.raises(DBAPIError):
        db.execute(update(Claim).where(Claim.case_id == c["id"]).values(status="DISPROVED"))
        db.flush()
    db.rollback()


def test_one_disproved_claim_leaves_the_complaint_standing(client, complain, staff):
    c = complain(files=[("l.png", PNG, "LEDGER")])
    d = detail(client, staff, c["id"])
    ev = d["evidence"][0]["id"]
    assert client.post(f"/api/cases/{c['id']}/evidence/{ev}/confirm-rows", headers=staff("investigator")).status_code == 200
    cl = next(x for x in d["claims"] if x["category"] == "ADVANCE_AMOUNT")
    assert client.post(f"/api/cases/{c['id']}/claims/{cl['id']}/review", json={"status": "DISPROVED", "comment": "The worker agreed the first advance was 80,000."}, headers=staff("investigator")).status_code == 200
    d = detail(client, staff, c["id"])
    assert d["status"] == "AWAITING_HUMAN_REVIEW" and sum(x["status"] == "DISPROVED" for x in d["claims"]) == 1


def test_corrected_ocr_row_keeps_the_original_reading(client, complain, staff):
    c = complain(files=[("l.png", PNG, "LEDGER")])
    t = next(x for x in detail(client, staff, c["id"])["transactions"] if x["kind"] == "ADVANCE")
    client.patch(f"/api/cases/{c['id']}/transactions/{t['id']}", json={"action": "CORRECT", "amount": 50000}, headers=staff("investigator"))
    d = detail(client, staff, c["id"])
    t2 = next(x for x in d["transactions"] if x["id"] == t["id"])
    assert (t2["amount"], t2["original"]["amount"], t2["review_state"]) == ("50000", "80000", "CORRECTED")
    assert next(x for x in d["claims"] if x["category"] == "ADVANCE_AMOUNT")["status"] == "SUPPORTED"


def test_timeline_stays_approximate(client, complain, staff):
    c = complain(start_year="2015", current_age="35", start_age="24")
    d = detail(client, staff, c["id"])
    start = next(x for x in d["timeline"] if x["type"] == "WORK_STARTED")
    assert start["precision"] == "RANGE" and start["from"] < start["to"] and start["status"] == "WORKER_REPORTED" and "not a confirmed date" in start["uncertainty"]
    client.patch(f"/api/cases/{c['id']}/timeline/{start['id']}", json={"status": "HUMAN_CONFIRMED", "reviewer_notes": "Fits the family's account."}, headers=staff("investigator"))
    again = next(x for x in detail(client, staff, c["id"])["timeline"] if x["id"] == start["id"])
    assert again["precision"] == "RANGE" and (again["from"], again["to"]) == (start["from"], start["to"])
    r = client.post(f"/api/cases/{c['id']}/timeline", json={"description": "Started work", "date_from": "2015-03-01", "date_to": "2015-03-01", "precision": "EXACT_DOCUMENTED", "source": "WORKER_INTERVIEW", "status": "HUMAN_CONFIRMED"}, headers=staff("investigator"))
    assert r.status_code == 422 and "stays approximate" in r.json()["detail"]


def test_human_approval_resumes_the_saved_workflow(complain, approve, db):
    c = complain()
    approve(c["id"])
    assert db.get(Case, c["id"]).status.value == "APPROVED_FOR_LEGAL_REFERRAL"
    assert db.scalar(select(WorkflowRun.status).where(WorkflowRun.case_id == c["id"])).value == "COMPLETED"


def test_workflow_state_survives_a_restart(complain, approve, db):
    c = complain()
    orchestrator.shutdown()  # as if the server had been stopped
    approve(c["id"])
    assert db.get(Case, c["id"]).status.value == "APPROVED_FOR_LEGAL_REFERRAL"


def test_urgent_safety_review_comes_first(client, complain, db, staff):
    c = complain(danger_now="YES")
    rv = {r.review_type.value: r.id for r in db.scalars(select(HumanReview).where(HumanReview.case_id == c["id"]))}
    r = client.post(f"/api/reviews/{rv['CASE_APPROVAL']}/decide", json={"decision": "APPROVED", "comment": "fine"}, headers=staff("supervisor"))
    assert r.status_code == 409


def test_a_failing_agent_is_retried_logged_and_does_not_stop_the_case(complain, db, monkeypatch):
    def boom(self, ctx):
        raise ValueError("secret worker text")

    monkeypatch.setattr(DebtAgent, "run", boom)
    c = complain()
    fails = db.scalars(select(AgentExecution).where(AgentExecution.case_id == c["id"], AgentExecution.agent_code == "DEBT")).all()
    assert len(fails) == 3 and all(f.status.value == "FAILED" and "secret" not in f.error for f in fails)
    rv = db.scalar(select(HumanReview).where(HumanReview.case_id == c["id"], HumanReview.review_type == "CASE_APPROVAL"))
    assert "DEBT" in rv.reason and db.get(Case, c["id"]).status.value == "AWAITING_HUMAN_REVIEW"


def test_rehabilitation_tasks_follow_needs_and_promise_nothing(client, complain, db, staff):
    c = complain(needs=["CNIC", "EDUCATION", "SHELTER", "HEALTHCARE"], has_cnic="NO", children_work="YES")
    cats = set(x.value for x in db.scalars(select(RehabilitationTask.category).join(RehabilitationTask.plan).where(text("rehabilitation_plans.case_id = :c")).params(c=c["id"])))
    assert {"CNIC", "BIRTH_CERTIFICATE", "EDUCATION", "SHELTER", "HEALTHCARE"} <= cats
    plan = detail(client, staff, c["id"])["rehabilitation"]
    assert "guaranteed" in plan["disclaimer"] and not re.search(r"will (be approved|receive|get)", str(plan))


def test_generated_texts_never_accuse_anyone(complain, db):
    c = complain(files=[("l.png", PNG, "LEDGER")], balance_claimed="200000", threats="YES")
    body = db.scalar(select(LegalDraft.body).where(LegalDraft.case_id == c["id"]))
    outs = " ".join(str(x) for x in db.scalars(select(AgentExecution.output).where(AgentExecution.case_id == c["id"])))
    assert not re.search(r"\b(liar|lying|lied|fraudulent|guilty|untruthful|probably false)\b", body + outs, re.I)
    assert "DRAFT. Not filed." in body


def test_audit_log_is_append_only_and_chained(client, complain, staff, db):
    c = complain()
    detail(client, staff, c["id"])
    assert client.get("/api/admin/audit", headers=staff("admin")).json()["chain"]["intact"]
    for sql in ("UPDATE audit_logs SET action='x'", "DELETE FROM audit_logs"):
        with pytest.raises(DBAPIError, match="append-only"):
            db.execute(text(sql))
        db.rollback()
    assert db.scalar(select(AuditLog).where(AuditLog.case_id == c["id"], AuditLog.action == "case.viewed"))


def test_thirteen_agents_exist():
    def walk(cls):
        for s in cls.__subclasses__():
            yield s
            yield from walk(s)

    assert len({a.code for a in walk(Agent) if a.__module__.startswith("app.")}) == 13
