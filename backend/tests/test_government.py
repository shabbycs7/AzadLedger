"""Government offices: vigilance committees, replies, the report without names, and the checklist after rescue."""
import io
from datetime import timedelta

from pypdf import PdfReader
from sqlalchemy import select

from app.clock import today
from app.db import SessionLocal
from app.enums import CaseStatus
from app.models import Case, CaseFollowUp, GovernmentLetter
from tests.test_protection import SECRET, boss, case_of, complain, link  # noqa: F401


def test_a_committee_is_not_called_active_until_a_person_checked(client, staff):
    h = staff("supervisor")
    d = client.get("/api/government", headers=h).json()
    assert len(d["districts"]) == 24 and d["week"]["from"].endswith("-01")
    x = next(i for i in d["districts"] if i["district"] == "Thatta")
    assert x["standing"] == "UNKNOWN" and x["next_meeting"] is None
    assert client.put("/api/government/committees/Thatta", headers=h, json={"standing": "ACTIVE", "note": ""}).status_code == 422, "how do you know?"
    assert client.put("/api/government/committees/Thatta", headers=h, json={"standing": "ACTIVE", "note": "I called the office", "next_meeting": "2020-01-01"}).status_code == 400
    assert client.put("/api/government/committees/Lahore", headers=h, json={"standing": "ACTIVE", "note": "I called the office"}).status_code == 404
    soon = (today() + timedelta(days=9)).isoformat()
    assert client.put("/api/government/committees/Thatta", headers=h, json={"standing": "ACTIVE", "note": "I called the office", "next_meeting": soon, "complaint_cell": "YES", "contact": "022-000"}).status_code == 200
    x = next(i for i in client.get("/api/government", headers=h).json()["districts"] if i["district"] == "Thatta")
    assert (x["standing"], x["next_meeting"], x["complaint_cell"], x["contact"]) == ("ACTIVE", soon, "YES", "022-000") and x["checked_by"]


def test_a_sent_case_waits_reminds_and_gets_its_reply(client, staff):
    h = staff("supervisor")
    ref = complain(client)["reference"]
    assert ref not in str(client.get("/api/government", headers=h).json()["districts"]), "nobody has checked this case yet"
    with SessionLocal() as s:
        s.scalar(select(Case).where(Case.reference == ref)).status = CaseStatus.APPROVED_FOR_LEGAL_REFERRAL
        s.commit()
    d = client.get("/api/government", headers=h).json()
    place = next(x for x in d["districts"] if x["ready"])
    case = place["ready"][0]
    old = (today() - timedelta(days=20)).isoformat()
    body = {"case_id": case["id"], "office": "VIGILANCE_COMMITTEE", "sent_on": old, "remind_days": 14, "worker_agreed": True}
    assert client.post("/api/government/letters", headers=h, json={**body, "worker_agreed": False}).status_code == 422, "never without the worker's yes"
    assert client.post("/api/government/letters", headers=h, json={**body, "sent_on": (today() + timedelta(days=2)).isoformat()}).status_code == 400
    assert client.post("/api/government/letters", headers=staff("admin"), json=body).status_code == 403
    before = client.get("/api/government/count", headers=h).json()["late"]
    i = client.post("/api/government/letters", headers=h, json=body).json()["id"]
    assert client.get("/api/government/count", headers=h).json()["late"] == before + 1
    d = client.get("/api/government", headers=h).json()
    x = next(r for r in d["letters"] if r["id"] == i)
    assert x["late"] and x["days"] == 20 and place["district"] in x["office_name"]
    assert case["id"] not in [c["id"] for y in d["districts"] for c in y["ready"]], "it is not waiting to be sent any more"
    assert any(f["title"].startswith("Ask for a reply") for f in client.get(f"/api/cases/{case['id']}/followups", headers=h).json()["items"])
    assert client.post(f"/api/government/letters/{i}", headers=h, json={"action": "ASK_AGAIN", "note": "Spoke to the clerk", "remind_days": 5}).status_code == 200
    assert not next(r for r in client.get("/api/government", headers=h).json()["letters"] if r["id"] == i)["late"]
    assert client.post(f"/api/government/letters/{i}", headers=h, json={"action": "REPLIED", "note": "They will visit", "number": "DC/12", "replied_on": "2020-01-01"}).status_code == 400
    assert client.post(f"/api/government/letters/{i}", headers=h, json={"action": "REPLIED", "note": "They will visit", "number": "DC/12"}).status_code == 200
    x = next(r for r in client.get("/api/government", headers=h).json()["letters"] if r["id"] == i)
    assert (x["status"], x["reply"], x["number"]) == ("REPLIED", "They will visit", "DC/12")
    with SessionLocal() as s:
        assert s.scalar(select(CaseFollowUp.status).where(CaseFollowUp.auto_key == f"letter:{i}")).value == "DONE"
        assert s.scalar(select(GovernmentLetter.worker_agreed).where(GovernmentLetter.id == i))
    assert client.post(f"/api/government/letters/{i}", headers=h, json={"action": "CLOSED", "note": "again"}).status_code == 409


def test_a_case_nobody_checked_cannot_be_written_down_as_sent(client, link, boss):  # noqa: F811
    c = case_of(complain(link("203.0.113.120"))["reference"])
    people = boss.get("/api/auth/me").json()["people"]
    boss.post("/api/auth/working-as", json={"person": next(p["id"] for p in people if p["role"] == "NGO_SUPERVISOR")})
    r = boss.post("/api/government/letters", json={"case_id": str(c.id), "office": "LABOUR", "sent_on": today().isoformat(), "worker_agreed": True})
    assert r.status_code == 409, r.text


def test_the_report_has_totals_and_nobody_in_it(client, staff, link, boss):  # noqa: F811
    family = link("203.0.113.121")
    ref = complain(family)["reference"]
    for browser in (family, boss):
        for office in ("LABOUR", "SHRC"):
            r = browser.get(f"/api/government/report.pdf?office={office}")
            assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
            text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
            assert "Hyderabad" in text and "All districts" in text
            assert ref not in text and SECRET not in text and SECRET.split()[0] not in text
    assert "Not for sending" in " ".join(p.extract_text() for p in PdfReader(io.BytesIO(family.get("/api/government/report.pdf").content)).pages)


def test_what_a_visitor_writes_stays_with_the_visitor(link, boss):  # noqa: F811
    a, b = link("203.0.113.122"), link("203.0.113.123")
    r = a.put("/api/government/committees/Dadu", json={"standing": "ACTIVE", "note": "my own private note"})
    assert r.status_code == 200, r.text
    assert "my own private note" in a.get("/api/government").text
    assert "my own private note" not in b.get("/api/government").text and "my own private note" not in boss.get("/api/government").text
    people = boss.get("/api/auth/me").json()["people"]
    boss.post("/api/auth/working-as", json={"person": next(p["id"] for p in people if p["role"] == "NGO_SUPERVISOR")})
    boss.put("/api/government/committees/Dadu", json={"standing": "NOT_ACTIVE", "note": "the owner wrote this"})
    assert "the owner wrote this" in boss.get("/api/government").text and "the owner wrote this" not in b.get("/api/government").text
    ref = complain(a)["reference"]
    assert ref in a.get("/api/rehab").text and ref not in b.get("/api/rehab").text and ref not in b.get("/api/government").text


def test_checklist_after_rescue_goes_in_the_right_order(client, staff):
    h = staff("caseworker")
    complain(client)
    d = client.get("/api/rehab", headers=h).json()
    f = next(x for x in d["items"] if next(s for s in x["steps"] if s["code"] == "SESSI")["waits_for"] and next(s for s in x["steps"] if s["code"] == "CNIC")["status"] == "NOT_STARTED")
    u = f"/api/rehab/{f['id']}/steps"
    assert [s["code"] for s in f["steps"]] == ["HEALTH", "BIRTH", "CNIC", "BISP", "JOB", "SESSI", "SCHOOL"]
    assert client.post(f"{u}/BISP", headers=h, json={"status": "DONE", "note": "x y z"}).status_code == 409, "cash support needs the CNIC first"
    assert client.post(f"{u}/SESSI", headers=h, json={"status": "IN_PROGRESS"}).status_code == 409, "social security needs a registered job first"
    assert client.post(f"{u}/CNIC", headers=h, json={"status": "DONE"}).status_code == 400, "a note is needed"
    for code in ("CNIC", "BISP", "JOB", "SESSI"):
        assert client.post(f"{u}/{code}", headers=h, json={"status": "DONE", "note": "Card received"}).status_code == 200, code
    now_ = next(x for x in client.get("/api/rehab", headers=h).json()["items"] if x["id"] == f["id"])
    assert now_["done"] == f["done"] + 4
    assert client.post(f"/api/rehab/{f['id']}/check-ins", headers=h).json()["added"] == 3
    assert client.post(f"/api/rehab/{f['id']}/check-ins", headers=h).json()["added"] == 0
    assert client.post(f"{u}/CNIC", headers=staff("admin"), json={"status": "DONE", "note": "no"}).status_code == 403
