"""Lawyer applications, organisations by place, verified case to lawyer, seven sources, follow-ups, full legal document, papers to text, originals, recommendations."""
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest
from docx import Document
from sqlalchemy import select

from app import directory_data as data
from app.config import BACKEND_DIR
from app.models import CaseFollowUp, DirectoryEntry, LawyerApplication, LegalReferral, User
from app.routers.cases import CASE_CHECKS
from app.security import limiter
from app.services import directory as dirs
from app.services.lawyers import CHECKS

LEDGER = (BACKEND_DIR / "demo_data" / "kiln_ledger_en.png").read_bytes()
LICENCE = (BACKEND_DIR / "demo_data" / "licence_example.png").read_bytes()
FORM = dict(full_name="Test Lawyer", father_name="Father Test", cnic="41303-1234567-1", email="test.lawyer@example.org", mobile="0300 1112223", office_address="Office 1, Hyderabad", district="Hyderabad", bar_council="Sindh Bar Council", licence_no="EXAMPLE-3303", enrolled_on="2016-04-01",
            courts=["LOWER"], years_in_practice=9, practice_areas=["BONDED_LABOUR"], languages=["sd", "ur"], districts_served=["Hyderabad"], capacity=2, experience=[{"role": "Advocate", "place": "Legal aid office", "start": "2016", "end": "now", "what": "Wage claims"}],
            referees=[{"name": "Senior", "role": "Advocate", "phone": "0300 0000001"}], complaint_before="NO", works_for_owners="NO")


def apply(client, *, submit=True, licence=True, **changes):
    r = client.post("/api/lawyers/applications").json()
    h = {"Authorization": f"Bearer {r['token']}"}
    assert client.put("/api/lawyers/application", json={**FORM, **changes}, headers=h).status_code == 200
    if licence:
        assert client.post("/api/lawyers/application/files", files={"file": ("licence.png", LICENCE)}, data={"kind": "LICENCE"}, headers=h).status_code == 200
    if submit:
        r2 = client.post("/api/lawyers/application/submit", json={"everything_is_true": True, "may_check": True, "password": "a-long-password-1"}, headers=h)
        assert r2.status_code == 200, r2.text
    return r["id"], r["reference"], h


OK = {"decision": "APPROVED", "checks": list(CHECKS), "council_note": "Called the council on 24 December", "note": "All checks done"}


# ------------------------------------------------------------------ lawyers


def test_lawyer_cannot_send_an_unfinished_application(client):
    r = client.post("/api/lawyers/applications").json()
    h = {"Authorization": f"Bearer {r['token']}"}
    assert "Photo of your bar licence" in r["missing"] and "Licence number" in r["missing"]
    x = client.post("/api/lawyers/application/submit", json={"everything_is_true": True, "may_check": True, "password": "a-long-password-1"}, headers=h)
    assert x.status_code == 400 and "Still needed" in x.json()["detail"]


def test_a_lawyer_gets_no_account_until_a_person_has_checked_everything(client, staff, db):
    app_id, _, _ = apply(client, email="one@example.org")
    login = {"email": "one@example.org", "password": "a-long-password-1"}
    assert client.post("/api/auth/login", json=login).status_code == 401
    seen = client.get(f"/api/admin/lawyer-applications/{app_id}", headers=staff("admin")).json()
    assert seen["licence_reading"]["number_found"] is True and seen["licence_reading"]["name_found"] is False  # the photo shows another name: the administrator sees that
    url = f"/api/admin/lawyer-applications/{app_id}/decide"
    assert client.post(url, json={**OK, "checks": ["LICENCE"]}, headers=staff("admin")).status_code == 400
    assert client.post(url, json={**OK, "council_note": ""}, headers=staff("admin")).status_code == 400
    assert client.post(url, json=OK, headers=staff("supervisor")).status_code == 403
    assert client.post(url, json=OK, headers=staff("admin")).status_code == 200
    r = client.post("/api/auth/login", json=login)
    assert r.status_code == 200 and r.json()["user"]["role"] == "LAWYER"
    client.cookies.clear()
    assert client.post(url, json=OK, headers=staff("admin")).status_code == 409
    x = db.scalar(select(LawyerApplication).where(LawyerApplication.id == app_id))
    assert x.decided_by_id and x.checks["council_note"].startswith("Called")


def test_more_information_and_rejection(client, staff):
    app_id, ref, h = apply(client, email="two@example.org")
    assert client.put("/api/lawyers/application", json=FORM, headers=h).status_code == 409  # sent: locked
    client.post(f"/api/admin/lawyer-applications/{app_id}/decide", json={"decision": "MORE_NEEDED", "note": "Please send a sharper photo"}, headers=staff("admin"))
    back = client.post("/api/lawyers/applications/open", json={"reference": ref, "email": "two@example.org", "password": "a-long-password-1"}).json()
    assert back["status"] == "MORE_NEEDED" and "sharper" in back["note"]
    h = {"Authorization": f"Bearer {back['token']}"}
    assert client.post("/api/lawyers/application/submit", json={"everything_is_true": True, "may_check": True}, headers=h).status_code == 200
    assert client.post(f"/api/admin/lawyer-applications/{app_id}/decide", json={"decision": "REJECTED", "note": "The council does not know this number"}, headers=staff("admin")).status_code == 200
    assert client.post("/api/auth/login", json={"email": "two@example.org", "password": "a-long-password-1"}).status_code == 401
    assert client.post("/api/lawyers/applications/open", json={"reference": ref, "email": "two@example.org", "password": "wrong-password"}).status_code == 401


def test_applications_are_private(client, staff, db):
    app_id, _, h = apply(client, email="three@example.org")
    other = client.post("/api/lawyers/applications").json()
    f = client.get("/api/lawyers/application", headers=h).json()["files"][0]["id"]
    assert client.get(f"/api/lawyers/application/files/{f}", headers=h).content == LICENCE
    assert client.get(f"/api/lawyers/application/files/{f}", headers={"Authorization": f"Bearer {other['token']}"}).status_code == 404
    for who in ("supervisor", "caseworker", "lawyer1", "coordinator"):
        assert client.get(f"/api/admin/lawyer-applications/{app_id}", headers=staff(who)).status_code == 403
    assert client.get(f"/api/admin/lawyer-applications/{other['id']}", headers=staff("admin")).status_code == 404  # an unsent draft stays private
    raw = db.connection().exec_driver_sql("select details from lawyer_applications where id = %s", (app_id,)).scalar()
    assert "41303" not in raw and raw.startswith("gAAAA")


def test_admin_cannot_make_a_lawyer_without_the_licence_check(client, staff):
    r = client.post("/api/admin/users", json={"email": "quick@example.org", "full_name": "Quick Lawyer", "role": "LAWYER", "password": "a-long-password-1"}, headers=staff("admin"))
    assert r.status_code == 400
    who = next(u for u in client.get("/api/admin/users", headers=staff("admin")).json() if u["role"] == "CASEWORKER")
    assert client.patch(f"/api/admin/users/{who['id']}", json={"role": "LAWYER"}, headers=staff("admin")).status_code == 400


# ------------------------------------------------------------------ verified case goes to a lawyer


def review_of(client, staff, case_id):
    return next(r for r in client.get("/api/reviews", headers=staff("supervisor")).json() if r["case_id"] == case_id and r["type"] == "CASE_APPROVAL")


def test_case_goes_to_the_chosen_lawyer_only_after_every_check(client, complain, staff, db):
    c = complain()
    rv = review_of(client, staff, c["id"])
    best = [m for m in client.get(f"/api/cases/{c['id']}/lawyer-matches", headers=staff("supervisor")).json() if m["name"] == "Adv. Nadia Demo"]
    assert "Office in Hyderabad" in best[0]["why"] and "Knows bonded labour cases" in best[0]["why"] and best[0]["can_choose"]
    url = f"/api/reviews/{rv['id']}/decide"
    base = {"decision": "APPROVED", "comment": "Read and checked", "lawyer_id": best[0]["id"]}
    r = client.post(url, json={**base, "checked": ["STORY"]}, headers=staff("supervisor"))
    assert r.status_code == 400 and "Finish every check" in r.json()["detail"]
    assert client.post(f"/api/cases/{c['id']}/refer", json={"lawyer_id": best[0]["id"], "note": "Trying to skip the check"}, headers=staff("supervisor")).status_code == 409
    assert client.post(url, json={**base, "checked": list(CASE_CHECKS)}, headers=staff("supervisor")).status_code == 200
    d = client.get(f"/api/cases/{c['id']}", headers=staff("supervisor")).json()
    assert d["status"] == "REFERRED_TO_LEGAL" and d["referral"]["lawyer"]["name"] == "Adv. Nadia Demo"
    assert len(next(x for x in d["reviews"] if x["type"] == "CASE_APPROVAL")["context"]["checked"]) == 5
    plans = {f.auto_key for f in db.scalars(select(CaseFollowUp).where(CaseFollowUp.case_id == c["id"]))}
    assert plans == {"checkin-1", "checkin-2", "checkin-3", "lawyer-1"}


def test_without_the_workers_consent_the_case_stays_and_people_are_told(client, complain, staff, db):
    c = complain(consent_legal="NO")
    rv = review_of(client, staff, c["id"])
    who = client.get(f"/api/cases/{c['id']}/lawyer-matches", headers=staff("supervisor")).json()[0]["id"]
    assert client.post(f"/api/reviews/{rv['id']}/decide", json={"decision": "APPROVED", "comment": "Read and checked", "checked": list(CASE_CHECKS), "lawyer_id": who}, headers=staff("supervisor")).status_code == 200
    assert not db.scalar(select(LegalReferral).where(LegalReferral.case_id == c["id"]))
    assert any(n["kind"] == "REFERRAL_WAITING" and n["case_id"] == c["id"] for n in client.get("/api/notifications", headers=staff("supervisor")).json()["items"])


def test_a_lawyer_with_an_ended_licence_cannot_be_chosen(client, complain, approve, staff, db):
    c = complain()
    approve(c["id"])
    u = db.scalar(select(User).where(User.email == "lawyer2@azadledger.example"))
    a = db.scalar(select(LawyerApplication).where(LawyerApplication.user_id == u.id))
    keep, a.licence_valid_until = a.licence_valid_until, date.today() - timedelta(days=1)
    db.commit()
    try:
        r = client.post(f"/api/cases/{c['id']}/refer", json={"lawyer_id": str(u.id), "note": "Please review"}, headers=staff("supervisor"))
        assert r.status_code == 400 and "licence ended" in r.json()["detail"]
        assert client.get(f"/api/cases/{c['id']}/lawyer-matches", headers=staff("supervisor")).json()[-1]["can_choose"] is False
    finally:
        a.licence_valid_until = keep
        db.commit()


# ------------------------------------------------------------------ seven sources


def row(cmp, topic):
    return next(r for r in cmp["rows"] if r["topic"] == topic)


def test_seven_sources_side_by_side(client, complain, staff):
    c = complain(files=[("ledger.png", LEDGER, "LEDGER")], balance_claimed="200000", start_year="2016")
    h, url = staff("caseworker"), f"/api/cases/{c['id']}"
    who = dict(consent_given=True, safety_assessed=True, independent=False, statement="They told me")
    client.post(f"{url}/witnesses", json={**who, "alias": "Aunt", "relationship": "FAMILY", "topic": "ADVANCE_AMOUNT", "amount": "60000"}, headers=h)
    client.post(f"{url}/witnesses", json={**who, "alias": "Neighbour", "relationship": "NEIGHBOUR", "independent": True, "topic": "ADVANCE_AMOUNT", "amount": "50000"}, headers=h)
    assert client.post(f"{url}/records", json={"kind": "EMPLOYER_RECORD", "title": "Clerk's register", "text": "Advance 80,000", "figures": {"advance": "80000", "balance": "200000", "start_year": "2018"}}, headers=h).status_code == 200
    assert client.post(f"{url}/records", json={"kind": "PREVIOUS_INTERVIEW", "title": "Interview 2021", "text": "Came in 2016", "figures": {"advance": "50000", "start_year": "2016", "may_leave": "NO"}}, headers=h).status_code == 200
    cmp = client.get(f"{url}/compare", headers=h).json()
    assert [s["code"] for s in cmp["sources"]] == ["WORKER", "EMPLOYER", "FAMILY", "WITNESS", "EARLIER", "PAPERS", "CALCULATED"]
    adv = row(cmp, "advance")
    assert adv["state"] == "DIFFERENT" and {s: [x["raw"] for x in v] for s, v in adv["cells"].items() if v} == {"WORKER": ["50000"], "EMPLOYER": ["80000"], "FAMILY": ["60000"], "WITNESS": ["50000"], "EARLIER": ["50000"], "PAPERS": ["80000"]}
    assert "Rs. 30,000" in adv["gap"]
    paper = row(cmp, "start_year")["cells"]["PAPERS"][0]
    own = row(cmp, "start_year")["cells"]["WORKER"][0]
    assert own["value"] == "2015 to 2017"  # a year from memory stays a range, never one exact year
    assert paper["value"] == "2018 or earlier" and row(cmp, "start_year")["gap"] == "The years run from 2015 to 2018."
    assert row(cmp, "balance")["cells"]["CALCULATED"] and row(cmp, "may_leave")["state"] == "SAME"
    assert not cmp["missing_sources"] and not {"lying", "dishonest", "liar"} & set(str(cmp["rows"]).lower().split())
    detail = client.get(url, headers=h).json()
    accounts = next(x for x in detail["conflicts"] if x["topic"] == "ADVANCE_AMOUNT")["accounts"]
    assert {"Employer side", "Earlier case file", "Family member"} <= {a["who"] for a in accounts}


@pytest.mark.parametrize("figures", [{"advance": "abc"}, {"start_year": "20"}, {"may_leave": "MAYBE"}, {"truthfulness": "5"}, {"advance": "NaN"}])
def test_records_refuse_strange_figures(client, complain, staff, figures):
    c = complain()
    assert client.post(f"/api/cases/{c['id']}/records", json={"kind": "EMPLOYER_RECORD", "title": "Register", "text": "Some text", "figures": figures}, headers=staff("caseworker")).status_code == 422


def test_one_year_apart_is_memory_not_a_difference(client, complain, staff):
    c = complain(start_year="2016")
    client.post(f"/api/cases/{c['id']}/records", json={"kind": "PREVIOUS_INTERVIEW", "title": "Earlier", "text": "Came in 2017", "figures": {"start_year": "2017"}}, headers=staff("caseworker"))
    assert row(client.get(f"/api/cases/{c['id']}/compare", headers=staff("caseworker")).json(), "start_year")["state"] == "SAME"


# ------------------------------------------------------------------ documents


def words(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    return "\n".join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])


def test_full_legal_document(client, referred, staff):
    c = referred(files=[("ledger.png", LEDGER, "LEDGER")], balance_claimed="200000", children_work="YES", wages_withheld="YES")
    lawyer = staff("lawyer1")
    client.post(f"/api/legal/referrals/{c['referral']}/actions", json={"action": "ADVICE", "details": "First approach the district office."}, headers=lawyer)
    r = client.post(f"/api/legal/referrals/{c['referral']}/case-file", headers=lawyer)
    assert r.status_code == 200, r.text
    body = r.json()["draft"]["body"]
    for part in ("The parties", "Facts, and how far", "Work history", "Past record of this matter", "Statement of account", "Liabilities", "Where the sources agree and differ", "Grounds (draft)", "List of evidence", "What is asked for", "Statement of truth"):
        assert part in body
    assert "First approach the district office." in body and "EXAMPLE-1101" in body  # the lawyer's own past work and licence
    assert "Rs. 200,000" in body and "Claimed debt less calculated balance" in body and "section 6" in body
    assert "name withheld" in body and "[name and address of the employer" in body
    assert not [f for f in r.json()["draft"]["findings"] if f["level"] == "BLOCK"], r.json()["draft"]["findings"]
    word = client.get(f"/api/legal/drafts/{r.json()['draft']['id']}/docx", headers=lawyer)
    text = words(word.content)
    assert "Rs. 200,000" in text and "**" not in text and "|---" not in text
    head = Document(io.BytesIO(word.content)).sections[0].header.paragraphs[0].text
    assert head.startswith("DRAFT")
    again = client.post(f"/api/legal/referrals/{c['referral']}/case-file", headers=lawyer).json()["draft"]
    assert again["version"] == 2
    assert client.post(f"/api/legal/referrals/{c['referral']}/case-file", headers=staff("lawyer2")).status_code == 404


def test_readable_summary(client, complain, staff):
    c = complain(lang="ur", story="میں نے پچاس ہزار روپے لیے۔", balance_claimed="200000", documents_held="YES", documents_which=["CNIC"])
    s = client.get(f"/api/cases/{c['id']}/summary", headers=staff("caseworker")).json()
    text = " ".join(x for p in s["parts"] for x in p["lines"])
    assert "Rs. 50,000" in text and "Rs. 200,000" in text and "They may not leave." in text and "CNIC" in text
    assert s["own_language"]["language"] == "ur" and s["own_language"]["lines"]
    assert "Rs. 200,000" in words(client.get(f"/api/cases/{c['id']}/summary.docx", headers=staff("caseworker")).content)


# ------------------------------------------------------------------ papers to text, originals


def test_photo_becomes_text_and_is_not_kept(client):
    r = client.post("/api/paper-to-text", files={"file": ("a.png", LEDGER)}, data={"language": "en"})
    assert r.status_code == 200 and "80,000" in r.json()["text"].replace(" ", "")
    w = client.post("/api/text-to-word", json={"text": "| not a table\n# not a title\n12 March: advance 80,000"})
    assert "12 March: advance 80,000" in words(w.content) and not Document(io.BytesIO(w.content)).tables


def test_worker_corrects_the_text_and_sends_it_again(client, complain):
    h = complain(submit=False)
    up = client.post("/api/intake/upload", files={"file": ("a.png", LEDGER)}, data={"kind": "LEDGER"}, headers=h).json()
    assert "80,000" in up["paper"]["text"].replace(" ", "")
    v = client.post(f"/api/intake/evidence/{up['id']}/text", json={"text": "12/03/2018 Advance Rs. 70,000\n10/06/2018 Deduction Rs. 6,000"}, headers=h).json()
    assert {r["amount"] for r in v["rows"]} == {"70000", "6000"} and v["text_corrected"]


def test_staff_correct_the_text_and_checked_rows_stay(client, complain, staff):
    c = complain(files=[("ledger.png", LEDGER, "LEDGER")])
    h, url = staff("caseworker"), f"/api/cases/{c['id']}"
    d = client.get(url, headers=h).json()
    ev, first = d["evidence"][0], next(t for t in d["transactions"] if t["kind"] == "ADVANCE")
    raw = ev["ocr"]["text"]
    client.patch(f"{url}/transactions/{first['id']}", json={"action": "CONFIRM"}, headers=h)
    r = client.post(f"{url}/evidence/{ev['id']}/use-text", json={"body": raw + "\n01/01/2020 Repayment Rs. 1,234"}, headers=h)
    assert r.status_code == 200 and r.json()["rows"] > 0
    d = client.get(url, headers=h).json()
    assert any(t["amount"] == "1234" for t in d["transactions"])
    kept = [t for t in d["transactions"] if t["id"] == first["id"]]
    assert kept and kept[0]["review_state"] == "CONFIRMED"
    assert len([t for t in d["transactions"] if t["kind"] == "ADVANCE" and t["amount"] == first["amount"]]) == 1  # not added twice
    assert d["evidence"][0]["ocr"]["text"] == raw and "1,234" in d["evidence"][0]["ocr"]["corrected_text"]
    assert "1,234" in words(client.get(f"{url}/evidence/{ev['id']}/text.docx", headers=h).content)
    assert client.post(f"{url}/evidence/{ev['id']}/read", json={"language": "en"}, headers=h).status_code == 200


def test_originals_in_one_place_and_a_changed_file_is_found(client, complain, staff):
    from app import storage
    from app.db import SessionLocal
    from app.models import EvidenceDocument

    c = complain(files=[("ledger.png", LEDGER, "LEDGER")])
    lst = client.get(f"/api/originals?q={c['reference']}", headers=staff("caseworker")).json()
    assert len(lst["items"]) == 1
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/cases/{c['id']}/originals.zip", headers=staff("caseworker")).content))
    name = next(n for n in z.namelist() if n.endswith(".png"))
    assert z.read(name) == LEDGER and lst["items"][0]["sha256"] in z.read("list.txt").decode()
    assert client.post("/api/originals/check", headers=staff("caseworker")).status_code == 403
    assert not [p for p in client.post("/api/originals/check", headers=staff("supervisor")).json()["problems"] if p["reference"] == c["reference"]]
    with SessionLocal() as s:
        path = storage._path(s.scalar(select(EvidenceDocument.storage_key).where(EvidenceDocument.case_id == c["id"])))
    from app.crypto import encrypt_bytes

    path.write_bytes(encrypt_bytes(LEDGER + b"x"))
    bad = [p for p in client.post("/api/originals/check", headers=staff("supervisor")).json()["problems"] if p["reference"] == c["reference"]]
    assert bad[0]["state"] == "CHANGED"
    path.unlink()
    assert [p for p in client.post("/api/originals/check", headers=staff("supervisor")).json()["problems"] if p["reference"] == c["reference"]][0]["state"] == "MISSING"


# ------------------------------------------------------------------ organisations


def test_every_real_entry_says_where_it_was_read():
    for x in data.ENTRIES:
        assert x["source_name"] and x["checked_on"] and "status" not in x, x["name"]  # nobody is shown as a partner
        assert x["phones"] or x["website"] or x["caution"] or x["district"] is None or x["address"], x["name"]
    assert {x["district"] for x in data.ENTRIES if x["kind"] in ("NGO", "LEGAL_AID", "SHELTER", "HUMAN_RIGHTS")} >= {"Hyderabad", "Karachi", "Sukkur", "Larkana", "Tharparkar", "Badin", "Umerkot", "Mirpur Khas"}


def test_public_help_page_shows_only_real_ones_near_first(client):
    r = client.get("/api/public/help?district=Hyderabad&need=LEGAL").json()["items"]
    assert r and not any(x["is_example"] for x in r) and r[0]["km"] == 0
    known = [x["km"] for x in r if x["km"] is not None]
    assert known == sorted(known)
    assert not any("example" in x["name"].lower() or "demo" in x["name"].lower() for x in client.get("/api/public/help").json()["items"])
    assert "status" not in r[0] and "contacts" not in r[0]


NEW = dict(kind="NGO", name="Village Help Trust", district="Badin", taluka="Matli", address="Main Road, Matli", latitude=25.04, longitude=68.66, phones=["0300 1234567"], needs=["SHELTER"], about="Shelter for families", source_name="Told by their manager on the phone")


def test_admin_adds_an_ngo_at_its_exact_place(client, staff):
    assert client.post("/api/directory", json=NEW, headers=staff("caseworker")).status_code == 403
    e = client.post("/api/directory", json=NEW, headers=staff("admin")).json()
    assert e["status"] == "LISTED" and e["districts_served"] == ["Badin"] and "25.04" in e["map_url"]
    near = client.get("/api/public/help?district=Badin&need=SHELTER").json()["items"]
    assert any(x["id"] == e["id"] for x in near)
    url = f"/api/directory/{e['id']}"
    assert client.post(f"{url}/status", json={"status": "ACTIVE_PARTNER", "note": "They will help us"}, headers=staff("admin")).status_code == 409  # nobody has spoken to them
    r = client.post(f"{url}/contacts", json={"channel": "PHONE", "spoke_to": "Manager", "outcome": "They can take two families", "next_on": str(date.today() - timedelta(days=1))}, headers=staff("caseworker"))
    assert r.json()["status"] == "CONTACTED"
    assert client.post(f"{url}/status", json={"status": "ACTIVE_PARTNER", "note": "Agreed on the phone"}, headers=staff("admin")).json()["status"] == "ACTIVE_PARTNER"
    late = client.get("/api/followups", headers=staff("caseworker")).json()["items"]
    assert any(x["from"] == "ORGANISATION" and x["when"] == "LATE" and "Village Help" in x["title"] for x in late)
    client.delete(url, headers=staff("admin"))
    assert not any(x["id"] == e["id"] for x in client.get("/api/public/help?district=Badin").json()["items"])


@pytest.mark.parametrize("change", [{"district": "Lahore"}, {"longitude": None}, {"phones": [], "address": None}, {"source_name": ""}, {"kind": "JOB"}])
def test_directory_refuses_incomplete_entries(client, staff, change):
    assert client.post("/api/directory", json={**NEW, **change}, headers=staff("admin")).status_code in (400, 422)


def test_letter_is_only_prepared(client, staff, db):
    e = db.scalar(select(DirectoryEntry).where(DirectoryEntry.seed_key == "hwa"))
    x = client.get(f"/api/directory/{e.id}/letter", headers=staff("admin")).json()
    assert "Hari Welfare Association" in x["body"] and x["mailto"].startswith("mailto:info@hariwelfare.org")
    db.refresh(e)
    assert e.status.value == "LISTED" and not e.contacts


# ------------------------------------------------------------------ recommendations and follow-ups


def test_recommendations_fit_the_family_and_say_why(client, complain, approve, staff):
    c = complain(needs=["SHELTER", "EMPLOYMENT"], current_age="30", children_work="YES")
    approve(c["id"])
    r = client.get(f"/api/cases/{c['id']}/recommendations", headers=staff("caseworker")).json()
    groups = {g["need"]: g for g in r["groups"]}
    assert {"SHELTER", "EMPLOYMENT", "EDUCATION", "CNIC", "BIRTH_CERTIFICATE"} <= set(groups)
    jobs = groups["EMPLOYMENT"]["items"]
    course = next(x for x in jobs if "BBSHRRDB" in x["name"])
    assert any("CNIC" in w for w in course["take_care"]) and course["source_url"]
    assert any(x["kind"] == "JOB" and any("Invented example" in w for w in x["take_care"]) for x in jobs)
    assert all(x["why"] for g in r["groups"] for x in g["items"]) and "Nobody has been contacted" in r["note"]
    assert "advance" in r["work_rule"]
    s = groups["SHELTER"]["items"][0]
    url = f"/api/cases/{c['id']}/recommendations/{s['id']}"
    assert client.post(url, json={"need": "SHELTER", "worker_agrees": False}, headers=staff("caseworker")).status_code == 422
    assert client.post(url, json={"need": "SHELTER", "worker_agrees": True}, headers=staff("caseworker")).status_code == 200
    assert client.post(url, json={"need": "SHELTER", "worker_agrees": True}, headers=staff("caseworker")).status_code == 409
    tasks = client.get(f"/api/cases/{c['id']}", headers=staff("caseworker")).json()["rehabilitation"]["tasks"]
    mine = next(t for t in tasks if t["organisation"] and t["organisation"]["id"] == s["id"])
    assert "Do not give a name or place" in mine["description"]


def test_age_and_papers_are_warnings_and_never_hide_an_option(db):
    course = db.scalar(select(DirectoryEntry).where(DirectoryEntry.seed_key == "bbshrrdb"))
    young = dirs.score(course, "EMPLOYMENT", {"current_age": "30", "has_cnic": "YES"}, "Badin", date.today())
    older = dirs.score(course, "EMPLOYMENT", {"current_age": "52", "has_cnic": "NO"}, "Badin", date.today())
    assert young[0] > older[0] and any("18 to 35" in w for w in older[2]) and any("CNIC" in w for w in older[2])


def test_staff_can_add_a_photo_of_a_paper(client, complain, staff):
    c = complain()
    r = client.post(f"/api/cases/{c['id']}/evidence", files={"file": ("ledger.png", LEDGER)}, data={"kind": "LEDGER", "language": "en"}, headers=staff("caseworker"))
    assert r.status_code == 200, r.text
    assert client.get(f"/api/cases/{c['id']}", headers=staff("caseworker")).json()["transactions"]


def test_far_shelter_comes_after_a_near_one(db):
    near = dirs.find(db, district="Larkana", need="SHELTER", kinds={"SHELTER"})
    assert near[0].district == "Larkana"


def test_follow_ups_done_moved_and_shown_to_the_worker(client, complain, approve, staff, db):
    c = complain()
    approve(c["id"])
    items = client.get(f"/api/cases/{c['id']}/followups", headers=staff("caseworker")).json()
    first = items["items"][0]
    assert first["title"].startswith("Tell the worker") and "Do not call" in items["how"]
    url = f"/api/followups/{first['id']}"
    assert client.post(url, json={"action": "MOVE", "note": "Harvest", "due_on": str(date.today() - timedelta(days=2))}, headers=staff("caseworker")).status_code == 400
    assert client.post(url, json={"action": "DONE", "note": "The family is safe", "due_on": str(date.today() + timedelta(days=5))}, headers=staff("caseworker")).status_code == 200
    assert client.post(url, json={"action": "DONE", "note": "Again"}, headers=staff("caseworker")).status_code == 409
    rows = client.get(f"/api/cases/{c['id']}/followups", headers=staff("caseworker")).json()["items"]
    assert sum(r["status"] == "OPEN" for r in rows) == 3
    tok = client.post("/api/worker/login", json={"reference": c["reference"], "code": c["secret_code"]}).json()["token"]
    seen = client.get("/api/worker/case", headers={"Authorization": f"Bearer {tok}"}).json()
    assert seen["next_check_in"] == str(date.today() + timedelta(days=5)) and "lines" not in seen
    mine = client.get("/api/worker/summary", headers={"Authorization": f"Bearer {tok}"}).json()
    assert any("Rs. 50,000" in x for x in mine["lines"]) and client.get("/api/worker/summary").status_code == 401
    assert client.post(f"/api/cases/{c['id']}/followups", json={"title": "Ask for page 2", "kind": "DOCUMENT", "due_on": str(date.today())}, headers=staff("caseworker")).status_code == 200
    assert client.get("/api/followups", headers=staff("caseworker")).json()["counts"]["TODAY"] >= 1


# ------------------------------------------------------------------ voice


def test_voice_for_any_box(client, complain, staff, monkeypatch):
    from app.ocr import speech

    wav = b"RIFF" + b"\0" * 4 + b"WAVE" + b"\0" * 64
    h = complain(submit=False)
    r = client.post("/api/speech", files={"file": ("v.wav", wav)}, data={"language": "ur"}, headers=h)
    assert r.status_code == 409 and r.json()["detail"] == "VOICE_OFF"
    monkeypatch.setattr(speech, "available", lambda: True)
    heard = {"t": "پچاس ہزار روپے"}
    monkeypatch.setattr(speech, "transcribe", lambda d, lang, short=False: (heard["t"], "AUTOMATIC_UNVERIFIED"))
    say = lambda want, head=h: client.post("/api/speech", files={"file": ("v.wav", wav)}, data={"language": "ur", "want": want}, headers=head)  # noqa: E731
    assert say("amount").json()["value"] == "50000" and say("text").json()["value"] == heard["t"]
    assert say("date").json()["value"] is None and "type it" in say("date").json()["note"]
    assert say("text", staff("lawyer1")).status_code == 200
    app = client.post("/api/lawyers/applications").json()
    assert say("text", {"Authorization": f"Bearer {app['token']}"}).status_code == 200
    assert say("text", {"Authorization": "Bearer nonsense"}).status_code == 401
    limiter.enabled = True  # a visitor without a form can use it a few times an hour
    codes = [say("text", {}).status_code for _ in range(17)]
    assert codes[0] == 200 and codes[-1] == 429


def test_only_the_administrator_starts_the_voice_download(client, staff, monkeypatch):
    from app import get_voice_model

    monkeypatch.setattr(get_voice_model, "start", lambda what="all": True)
    assert client.post("/api/voice-model", headers=staff("caseworker")).status_code == 403
    r = client.post("/api/voice-model", headers=staff("admin")).json()
    assert {"running", "done_mb", "total_mb", "ready"} <= set(r)


def test_admin_overview(client, staff):
    r = client.get("/api/admin/overview", headers=staff("admin")).json()
    assert r["applications_waiting"] >= 1 and r["organisations"] >= 15 and r["never_contacted"] > 50
    assert client.get("/api/admin/overview", headers=staff("caseworker")).status_code == 403


def test_update_of_an_older_copy_keeps_the_cases():
    text = (Path(BACKEND_DIR) / "alembic" / "versions" / "0002_lawyers_organisations_followups.py").read_text()
    up = text[text.index("def upgrade"):text.index("def downgrade")]
    assert "drop_table" not in up and "DELETE" not in up
