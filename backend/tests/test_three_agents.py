"""The Intake, Work History and Evidence agents as a worker meets them in the portal."""
import re
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import website
from app.agents.employment import build_timeline
from app.agents.evidence import kind_of, missing_pages
from app.config import BACKEND_DIR, get_settings
from app.main import app
from app.models import Case, DebtTransaction, EmploymentTimelineEvent, EvidenceDocument, IntakeAnswer, OcrExtraction, User
from app.services.facts import understand
from app.services.phrases import P

from .conftest import must

TODAY = date(2026, 12, 24)
DEMO = BACKEND_DIR / "demo_data"
LEDGER = (DEMO / "kiln_ledger_en.png").read_bytes()
STORY = "I took 50,000 rupees advance from the kiln owner. Now they say I owe 200,000. I have worked here for seven years. They do not let us leave."


@pytest.fixture
def begin(client):
    def go(lang="en", **answers):
        h = {"Authorization": "Bearer " + client.post("/api/intake/sessions", json={"language": lang}).json()["token"]}
        for k, v in answers.items():
            say(client, h, k, v)
        return h

    return go


def say(client, h, key, value, **extra):
    from app.services.questions import BY_KEY

    body = {"key": key, "choice": value, "method": "CHOICE"} if BY_KEY[key].kind in ("choice", "select", "multi", "facts") else {"key": key, "text": str(value)}
    r = client.post("/api/intake/answer", json={**body, **extra}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def add_paper(client, h, data=LEDGER, **form):
    r = client.post("/api/intake/upload", files={"file": ("p.png", data)}, data={"kind": "LEDGER", **form}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- Agent 1: intake


@pytest.mark.parametrize("story,expected", [
    (STORY, {"advance_amount": "50000", "balance_claimed": "200000", "start_year": 2019, "can_leave": "NO", "work_type": "BRICK_KILN"}),
    ("میں سات سال سے اینٹوں کے بھٹے پر کام کر رہا ہوں۔ مالک نے مجھے پچاس ہزار روپے پیشگی دی تھی۔ اب وہ کہتے ہیں قرض دو لاکھ ہے۔", {"start_year": 2019, "advance_amount": "50000", "balance_claimed": "200000", "work_type": "BRICK_KILN"}),
    ("مون 2019 ۾ ٽيهه هزار پيشگي ورتي هئي. ستن سالن کان هتي ڪم ڪريون ٿا.", {"advance_amount": "30000", "start_year": 2019}),
    ("موږ په بټۍ کې کار کوو. شپېته زره پېشګي مو واخیسته. مزدوري نه راکوي.", {"work_type": "BRICK_KILN", "advance_amount": "60000", "wages_withheld": "YES"}),
    ("Mein ne pachas hazar rupay peshgi li thi. Hum 2015 se kaam kar rahe hain.", {"advance_amount": "50000", "start_year": 2015}),
])
def test_understands_reports_in_every_language(story, expected):
    found = {f["key"]: f["value"] for f in understand(story, TODAY)}
    assert {k: found.get(k) for k in expected} == expected
    for f in understand(story, TODAY):
        assert f["quote"] in story  # always the worker's own words


def test_unclear_stories_give_no_facts():
    assert understand("I took 20000 rupees loan. Later I took 30000 rupees loan.", TODAY) == ()  # two possible amounts: ask instead
    assert "threats" not in {f["key"] for f in understand("He did not beat us.", TODAY)}
    assert understand("I am tired.", TODAY) == ()


def test_nothing_from_the_story_is_kept_until_the_worker_says_it_is_right(client, begin, db):
    h = begin(danger_now="NO", story=STORY)
    q = client.get("/api/intake/question", headers=h).json()
    assert q["question"]["kind"] == "facts" and {f["key"] for f in q["question"]["facts"]} >= {"advance_amount", "balance_claimed", "start_year"}
    assert "advance_amount" not in q["answered"]
    r = say(client, h, "story_facts", ["advance_amount"])
    assert {"advance_amount", "advance_taken"} <= set(r["answered"]) and "balance_claimed" not in r["answered"]
    row = db.scalars(select(IntakeAnswer).where(IntakeAnswer.question_key == "advance_amount").order_by(IntakeAnswer.answered_at.desc())).first()
    assert row.input_method == "STORY" and row.original_answer == "I took 50,000 rupees advance from the kiln owner."
    asked = set()
    while r["question"] and r["question"]["step"] == 1:  # what was not confirmed is asked in the normal way
        asked.add(r["question"]["key"])
        r = client.post("/api/intake/answer", json={"key": r["question"]["key"], "method": "SKIPPED"}, headers=h).json()
    assert "balance_claimed" in asked and "advance_amount" not in asked


def test_client_cannot_invent_a_fact(client, begin):
    h = begin(story="I am tired.")
    r = say(client, h, "story_facts", ["advance_amount", "threats"])
    assert "advance_amount" not in r["answered"] and "threats" not in r["answered"]


@pytest.mark.parametrize("first,value,follow_up", [("threats", "YES", "threat_when"), ("documents_held", "YES", "documents_which"), ("can_leave", "NO", "leave_consequence"), ("children_work", "YES", "children_count"),
                                                    ("wages_withheld", "YES", "withheld_amount"), ("family_before", "YES", "family_who"), ("stopped_returned", "YES", "stopped_year"), ("others_remember", "FAMILY", "others_year"), ("ngo_before", "YES", "ngo_year")])
def test_follow_up_questions_depend_on_the_answer(client, begin, first, value, follow_up):
    from app.services.questions import STEP_OF

    def asked(v):
        h = begin(**{first: v})
        r, seen = client.get(f"/api/intake/question?from_step={STEP_OF[first]}", headers=h).json(), []
        while r["question"] and len(seen) < 60:
            seen.append(r["question"]["key"])
            r = client.post("/api/intake/answer", json={"key": seen[-1], "method": "SKIPPED", "from_step": STEP_OF[first]}, headers=h).json()
        return seen

    assert follow_up in asked(value)
    assert follow_up not in asked("NO" if value != "NO" else "YES")


def test_someone_in_danger_is_asked_for_a_safe_contact_first(client, begin):
    r = say(client, begin(), "danger_now", "YES")
    assert r["danger"] and r["question"]["key"] == "safe_contact"


def test_language_can_change_midway(client, begin):
    h = begin("en", work_type="FARM")
    r = client.post("/api/intake/language", json={"language": "ur"}, headers=h).json()
    assert r["language"] == "ur" and r["said"][0]["answer"] == "کھیتی باڑی"


def test_worker_may_jump_to_any_part(client, begin):
    h = begin(danger_now="NO")
    assert [client.get(f"/api/intake/question?from_step={n}", headers=h).json()["question"]["step"] for n in (1, 2, 3, 4)] == [1, 2, 3, 4]


@pytest.mark.parametrize("lang", ["en", "ur", "sd", "ps"])
def test_summary_is_readable_and_contains_only_the_workers_numbers(client, begin, lang):
    h = begin(lang, work_type="BRICK_KILN", district="Badin", advance_amount="50,000", balance_claimed="200000", wage_amount="700", wage_unit="DAY", can_leave="NO", start_year="2015")
    r = client.get("/api/intake/summary", headers=h).json()
    text = " ".join(r["narrative"])
    assert len(r["narrative"]) >= 5 and "Badin" in text
    assert set(re.findall(r"\d[\d,]*", text)) == {"50,000", "200,000", "700", "2015"}
    missing = {m["key"]: m["label"] for m in r["missing"]}
    assert set(missing) == {"story"}  # one tick in the list of problems answers that question; the rest is known
    if lang != "en":
        assert not re.search("[A-Za-z]{4,}", " ".join(missing.values()))


def test_every_sentence_exists_in_four_languages_with_the_same_blanks():
    for code, texts in P.items():
        assert set(texts) == {"en", "ur", "sd", "ps"} and all(texts.values()), code
        assert len({tuple(sorted(re.findall(r"{(\w+)}", x))) for x in texts.values()}) == 1, code


def test_another_case_can_be_added_and_staff_help_is_recorded(client, db):
    refs = []
    for assisted in (False, True):
        h = {"Authorization": "Bearer " + client.post("/api/intake/sessions", json={"language": "en", "assisted": assisted}).json()["token"]}
        must(client, h)
        r = client.post("/api/intake/submit", json={"confirmed": True}, headers=h).json()
        assert r["assisted"] is assisted
        refs.append(r["reference"])
    channels = [db.scalar(select(Case).where(Case.reference == x)).complaint.channel for x in refs]
    assert len(set(refs)) == 2 and channels == ["WEB", "STAFF_ASSISTED"]


# ---------------------------------------------------------------- Agent 2: work history


FULL = dict(start_year=2016, start_age=20, current_age=30, advance_at_start="YES", start_vs_marriage="AFTER", marriage_years_ago=12, start_vs_first_child="AFTER", first_child_age=11, start_vs_flood="AFTER", family_before="YES",
            family_who=["PARENT"], family_since=2005, stopped_returned="YES", stopped_year=2019, returned_year=2020, others_remember="CO_WORKER", others_year=2016, ngo_before="YES", ngo_year=2022, advance_taken="YES")


def test_timeline_has_every_event_the_worker_described():
    codes = {e.code for e in build_timeline(FULL, TODAY)["events"]}
    assert codes == {"WORK_STARTED", "ADVANCE_AT_START", "MARRIAGE", "FIRST_CHILD", "FAMILY_BEFORE", "STOPPED", "RETURNED", "OTHERS_RECALL", "EARLIER_NGO", "FLOOD_2010"}


@pytest.mark.parametrize("lang", ["en", "ur", "sd", "ps"])
def test_every_event_says_what_when_who_how_sure_and_whether_checked(lang):
    for e in build_timeline(FULL, TODAY, lang=lang)["events"]:
        v = e.view(lang)
        assert all(v[k] for k in ("text", "when", "source", "sure", "status")), v


def test_memory_never_becomes_an_exact_date():
    from app.enums import DatePrecision, SourceType

    for e in build_timeline(FULL, TODAY)["events"]:
        if e.source in (SourceType.WORKER_INTERVIEW, SourceType.FAMILY_STATEMENT, SourceType.WITNESS_STATEMENT):
            assert e.precision != DatePrecision.EXACT_DOCUMENTED
            assert e.low is None or e.high is None or (e.high - e.low).days >= 364, e.code


def test_second_hand_memories_are_not_treated_as_statements_from_that_person():
    e = next(x for x in build_timeline(FULL, TODAY)["events"] if x.code == "OTHERS_RECALL")
    assert e.status.value == "UNVERIFIED" and "told to us by you" in e.view("en")["source"]


def test_memories_that_do_not_fit_are_named_and_no_winner_is_chosen():
    t = build_timeline({"start_year": 2020, "start_vs_flood": "BEFORE"}, TODAY)
    assert not t["fits"] and (t["low"], t["high"]) == (2010, 2021)
    assert {c.code for c in t["clash"]} == {"clue_year", "clue_before_flood"}


def test_portal_timeline_grows_with_answers_and_reaches_staff(client, begin, db, staff):
    h = begin(advance_taken="YES")
    assert client.get("/api/intake/timeline", headers=h).json()["known"] is False
    say(client, h, "start_year", "2016")
    say(client, h, "advance_at_start", "YES")
    t = client.get("/api/intake/timeline", headers=h).json()
    assert t["when"] == "about 2016" and {"WORK_STARTED", "ADVANCE_AT_START"} <= {e["code"] for e in t["events"]}
    must(client, h)
    ref = client.post("/api/intake/submit", json={"confirmed": True}, headers=h).json()["reference"]
    case = db.scalar(select(Case).where(Case.reference == ref))
    rows = {e.event_type: e for e in db.scalars(select(EmploymentTimelineEvent).where(EmploymentTimelineEvent.case_id == case.id))}
    assert rows["ADVANCE_AT_START"].date_precision.value != "EXACT_DOCUMENTED" and rows["ADVANCE_AT_START"].reviewer_notes is None
    assert not any(re.search(r"\b[Yy]ou(r)?\b", f"{e.description} {e.source_detail} {e.uncertainty}") for e in rows.values())  # staff read about the worker, not to the worker


# ---------------------------------------------------------------- Agent 3: evidence


def test_a_paper_is_read_at_once_and_compared_with_what_was_said(client, begin):
    h = begin(advance_amount="50000", balance_claimed="200000", start_year="2016")
    p = add_paper(client, h)["paper"]
    assert p["read"] and len(p["rows"]) == 10 and p["rows"][0]["money"] == "Rs. 80,000"
    assert any("97,000" in x and "92,000" in x for x in p["issues"])  # the page does not add up
    d = client.get("/api/intake/evidence", headers=h).json()
    assert [r["date"] for r in d["in_order"]] == sorted(r["date"] for r in d["in_order"])
    assert d["missing_pages"] == ["The record says it has 3 pages. Missing: page 2, 3."]
    said = {c["topic"]: (c["you"], c["paper"], c["same"]) for c in d["compared"]}
    assert said["ADVANCE"] == ("Rs. 50,000", "Rs. 80,000", False) and said["BALANCE"][2] is False and "CHARGES" in said
    assert all("wrong" not in c["note"] or "does not mean you are wrong" in c["note"] for c in d["compared"])


def test_the_original_photo_is_never_changed(client, begin):
    h = begin()
    p = add_paper(client, h)
    client.post(f"/api/intake/evidence/{p['id']}/row", json={"line": 3, "says": "WRONG"}, headers=h)
    assert client.get(f"/api/intake/evidence/{p['id']}/file", headers=h).content == LEDGER


def test_worker_checks_reach_staff_but_do_not_verify_anything(client, begin, db):
    h = begin(advance_taken="YES")
    pid = add_paper(client, h)["id"]
    client.post(f"/api/intake/evidence/{pid}/row", json={"line": 3, "says": "RIGHT"}, headers=h)
    client.post(f"/api/intake/evidence/{pid}/row", json={"line": 4, "says": "WRONG"}, headers=h)
    typed = client.post(f"/api/intake/evidence/{pid}/row", json={"kind": "REPAYMENT", "amount": "پانچ ہزار", "date": "01/02/2020"}, headers=h).json()
    assert any(r.get("typed") and r["money"] == "Rs. 5,000" for r in typed["rows"])
    assert client.post(f"/api/intake/evidence/{pid}/row", json={"kind": "REPAYMENT", "amount": "a lot"}, headers=h).status_code == 400
    must(client, h)
    ref = client.post("/api/intake/submit", json={"confirmed": True}, headers=h).json()["reference"]
    case = db.scalar(select(Case).where(Case.reference == ref))
    rows = list(db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id)))
    assert {r.worker_says for r in rows} == {"RIGHT", "WRONG", None} and all(r.review_state.value == "UNREVIEWED" for r in rows)
    assert [r.source.value for r in rows if r.amount == 5000] == ["WORKER_REPORTED"]
    assert db.scalar(select(func.count()).select_from(OcrExtraction).join(EvidenceDocument).where(EvidenceDocument.case_id == case.id)) == 1  # read once, not again after sending


def test_a_second_analysis_does_not_repeat_rows(client, complain, staff, db):
    c = complain(files=[("l.png", LEDGER, "LEDGER")])
    count = select(func.count()).select_from(DebtTransaction).where(DebtTransaction.case_id == c["id"])
    before = db.scalar(count)
    assert client.post(f"/api/cases/{c['id']}/refresh", headers=staff("caseworker")).status_code == 200
    db.expire_all()
    assert db.scalar(count) == before == 10


def test_handwritten_papers_always_go_to_a_person(client, begin, db):
    h = begin()
    p = add_paper(client, h, handwritten="true")
    assert p["paper"]["needs_person"] and "Handwriting is often read wrongly" in p["paper"]["issues"][0]
    must(client, h)
    ref = client.post("/api/intake/submit", json={"confirmed": True}, headers=h).json()["reference"]
    case = db.scalar(select(Case).where(Case.reference == ref))
    assert all(r.needs_check for r in db.scalars(select(DebtTransaction).where(DebtTransaction.case_id == case.id)))


def test_papers_belong_to_one_worker_and_can_be_taken_back(client, begin):
    mine, other = begin(), begin()
    pid = add_paper(client, mine)["id"]
    assert client.get(f"/api/intake/evidence/{pid}/file", headers=other).status_code == 404
    assert client.delete(f"/api/intake/evidence/{pid}", headers=other).status_code == 404
    assert client.delete(f"/api/intake/evidence/{pid}", headers=mine).status_code == 200
    assert client.get("/api/intake/evidence", headers=mine).json()["papers"] == []


def test_same_photo_twice_is_pointed_out(client, begin):
    h = begin()
    assert add_paper(client, h)["note"] is None and add_paper(client, h)["note"]


def test_missing_pages_and_misread_words():
    assert [i.params for i in missing_pages([(1, 3), (3, 3), (None, None)])] == [{"total": 3, "pages": "2"}]
    assert missing_pages([(1, 1)]) == []
    assert [kind_of(w).value for w in ("پیشگی", "بيشى", "كثوتى", "Advnce", "تاریخ")] == ["ADVANCE", "ADVANCE", "DEDUCTION", "ADVANCE", "UNKNOWN"]


def test_all_demo_pages_are_read_exactly():
    import json
    import sys

    from app.ocr import engine

    sys.path.insert(0, str(BACKEND_DIR / "tools"))
    from ocr_benchmark import score

    for name, truth in json.loads((DEMO / "ground_truth.json").read_text(encoding="utf-8")).items():
        res = engine.run((DEMO / f"{name}.png").read_bytes(), "image/png", truth["lang"], "handwriting" in name)
        right, total, *_ = score(res.text, truth)
        if "numerals" not in name:
            assert right == total, (name, res.text)
            continue
        # Urdu and Sindhi numerals: a rare mistake is possible, but it must never look certain
        assert right >= total - 2, (name, res.text)
        known = {re.sub(r"\D", "", c) for row in truth["rows"] for c in row}
        for no, line in enumerate(res.text.splitlines(), start=1):
            if 3 <= no < 3 + len(truth["rows"]) and no not in res.doubtful:
                assert {re.sub(r"\D", "", w.translate(engine.TO_WESTERN)) for w in line.split() if any(c.isdigit() for c in w)} <= known, line


@pytest.mark.parametrize("screen,page,lines", [("en", "farm_ledger_ur_numerals", 5), ("en", "farm_ledger_sd", 3), ("ur", "kiln_ledger_en", 5), ("sd", "farm_ledger_ur", 4)])
def test_paper_may_be_in_another_language_than_the_screen(client, begin, screen, page, lines):
    p = add_paper(client, begin(screen), (DEMO / f"{page}.png").read_bytes())["paper"]
    entries = [r for r in p["rows"] if r["kind"] != "STATED_BALANCE"]
    assert len(entries) == lines and all(r["date"] and r["kind"] != "UNKNOWN" for r in entries), entries


# ---------------------------------------------------------------- voice


def test_recording_is_kept_even_when_it_cannot_be_understood(client, begin, db):
    h = begin()
    r = client.post("/api/intake/voice", files={"file": ("rec.webm", b"\x1aE\xdf\xa3" + b"0" * 500)}, headers=h).json()
    assert r["transcript"] is None
    assert db.scalar(select(EvidenceDocument.transcript_method).where(EvidenceDocument.id == r["id"])) == "AWAITING_HUMAN_TRANSCRIPTION"


# ---------------------------------------------------------------- dashboards without a password


@pytest.fixture
def opened(monkeypatch):
    monkeypatch.setattr(get_settings(), "open_dashboards", True)
    return lambda ip="127.0.0.1", host="http://localhost:5173": TestClient(app, base_url=host, client=(ip, 50000))


def test_dashboards_open_only_on_this_computer(opened, client):
    assert opened().get("/api/auth/me").json()["role"] == "NGO_SUPERVISOR"
    assert opened().get("/api/cases").status_code == 200
    for ip, host in (("192.168.1.20", "http://localhost:5173"), ("127.0.0.1", "http://192.168.1.5:5173"), ("127.0.0.1", "http://evil.example")):
        assert opened(ip, host).get("/api/cases").status_code == 401, (ip, host)


def test_only_the_shared_link_opens_from_outside(opened, monkeypatch):
    monkeypatch.setattr(get_settings(), "share_host", "one-two-three.trycloudflare.com")
    assert opened("203.0.113.9", "https://one-two-three.trycloudflare.com").get("/api/cases").status_code == 200
    for host in ("https://other-link.trycloudflare.com", "http://evil.example", "http://192.168.1.5:8000"):
        assert opened("203.0.113.9", host).get("/api/cases").status_code == 401, host
    monkeypatch.setattr(get_settings(), "open_dashboards", False)
    assert opened("203.0.113.9", "https://one-two-three.trycloudflare.com").get("/api/cases").status_code == 401


def test_shared_website_gives_only_its_own_files(tmp_path):
    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("<p>home</p>")
    (tmp_path / "dist" / "assets" / "a.js").write_text("1")
    (tmp_path / "dist" / "notes.txt").write_text("inside")
    (tmp_path / "secret.json").write_text("secret")
    site = FastAPI()
    website.serve(site, tmp_path / "dist")
    c = TestClient(site)
    assert c.get("/assets/a.js").headers["content-type"].startswith("text/javascript")
    for path in ("/", "/ops/cases", "/notes.txt", "/%2e%2e/secret.json", "/..%2fsecret.json", "/.env"):
        assert c.get(path).text == "<p>home</p>", path
    assert c.get("/api/nothing").status_code == 404


def test_password_is_needed_again_when_the_setting_is_off(client):
    assert TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)).get("/api/cases").status_code == 401


def test_other_websites_cannot_write_through_an_open_dashboard(opened):
    c = opened()
    who = next(p["id"] for p in c.get("/api/auth/me").json()["people"] if p["role"] == "LAWYER")
    assert c.post("/api/auth/working-as", json={"person": who}).status_code == 403
    assert c.post("/api/auth/working-as", json={"person": who}, headers={"X-Azad-Ledger": "1"}).status_code == 200
    assert c.get("/api/auth/me").json()["role"] == "LAWYER" and c.get("/api/cases").status_code == 403  # the role limits still apply


def test_real_accounts_can_never_be_used_without_a_password(opened, db):
    u = db.scalar(select(User).where(User.email == "caseworker@azadledger.example"))
    u.is_synthetic = False
    db.commit()
    try:
        c = opened()
        assert str(u.id) not in {p["id"] for p in c.get("/api/auth/me").json()["people"]}
        assert c.post("/api/auth/working-as", json={"person": str(u.id)}, headers={"X-Azad-Ledger": "1"}).status_code == 404
    finally:
        u.is_synthetic = True
        db.commit()


def test_production_refuses_open_dashboards(monkeypatch):
    for k, v in {"app_env": "production", "demo_mode": False, "cookie_secure": True, "open_dashboards": True}.items():
        monkeypatch.setattr(get_settings(), k, v)
    with pytest.raises(RuntimeError, match="OPEN_DASHBOARDS=false"), TestClient(app):
        pass
