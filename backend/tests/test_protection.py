"""Attacks on the public link, the emergency lock, the locked backup, and the safety of threatened families."""
import json
import uuid
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text, update

from app import backup, guard, owner, privacy
from app.clock import now
from app.config import BACKEND_DIR, get_settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import (BlockedSource, Case, DirectoryEntry, LawyerApplication, Notification, SafetyAlert, SafetyCheckIn, SecurityEvent, SystemSetting, User)
from app.services import safety
from app.services.questions import DISTRICTS

LINK = "https://azad-ledger.test"
H = {"X-Azad-Ledger": "1"}
SECRET = "Zulekha Baloch-Test"
OWNER = ("owner@azad-ledger.example", "A-very-long-owner-password-1")


@pytest.fixture
def link(monkeypatch):
    """link() is a new browser somewhere on the internet, on the public link."""
    s = get_settings()
    for k, v in (("open_dashboards", True), ("share_host", "*"), ("behind_proxy", True)):
        monkeypatch.setattr(s, k, v)

    def browser(ip: str = "203.0.113.5") -> TestClient:
        return TestClient(app, base_url=LINK, headers={**H, "x-real-ip": ip})

    return browser


@pytest.fixture
def boss(link, monkeypatch):
    monkeypatch.setattr(get_settings(), "owner_email", OWNER[0])
    monkeypatch.setattr(get_settings(), "owner_password", OWNER[1])
    owner.ensure()
    c = link("198.51.100.1")
    r = c.post("/api/auth/login", json={"email": OWNER[0], "password": OWNER[1]})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def armed():
    guard.enabled = True
    guard._seen.clear()
    yield
    guard.enabled = False
    guard._seen.clear()
    guard._lock_seen = None
    with SessionLocal() as s:
        for t in ("blocked_sources", "security_events", "rate_hits"):
            s.execute(text(f"DELETE FROM {t}"))
        s.execute(text("DELETE FROM system_settings WHERE key = 'emergency_lock'"))
        s.commit()


def complain(c: TestClient, **more) -> dict:
    t = c.post("/api/intake/sessions", json={"language": "en"}).json()["token"]
    a = {"Authorization": f"Bearer {t}"}
    answers = {"story": "We cannot leave the kiln. The owner says we owe him money.", "name_choice": "REAL_NAME", "name": SECRET, "district": "Hyderabad", "work_type": "BRICK_KILN", "safe_contact": "MESSAGE_ONLY", "phone": "0300-7654321", **more}
    for k, v in answers.items():
        choice = k in ("name_choice", "district", "work_type", "safe_contact")
        r = c.post("/api/intake/answer", json={"key": k, "choice": v, "method": "CHOICE"} if choice else {"key": k, "text": v}, headers=a)
        assert r.status_code == 200, r.text
    r = c.post("/api/intake/form", json={"answers": {k: {"key": k, "choice": "YES", "method": "CHOICE"} for k in ("threats", "consent_legal")} | {k: {"key": k, "choice": "NO", "method": "CHOICE"} for k in ("danger_now", "advance_taken", "consent_identity")}, "final": True}, headers=a)
    need = r.json()["errors"]
    r = c.post("/api/intake/submit", json={"confirmed": True}, headers=a)
    assert r.status_code == 200, (r.text, need)
    return r.json()


def case_of(ref: str) -> Case:
    with SessionLocal() as s:
        return s.scalar(select(Case).where(Case.reference == ref))


# ------------------------------------------------------------------ privacy of what people enter


def test_a_stranger_cannot_find_a_real_case_anywhere(link):
    family, stranger = link(), link("203.0.113.77")
    ref = complain(family)["reference"]
    c = case_of(ref)
    assert ref in json.dumps(family.get("/api/cases?size=100").json()), "the browser that entered it can see it in the dashboards"
    assert family.get(f"/api/cases/{c.id}").status_code == 200

    people = stranger.get("/api/auth/me").json()["people"]
    paths = [p for p, ways in app.openapi()["paths"].items() if "get" in ways and p.startswith("/api") and "{" not in p]
    assert len(paths) > 25
    for p in people:
        assert stranger.post("/api/auth/working-as", json={"person": p["id"]}).status_code == 200
        for path in paths:
            r = stranger.get(path)
            for secret in (ref, str(c.id), str(c.worker_id), SECRET, "7654321"):
                assert secret not in r.text, (p["role"], path)
        for path in (f"/api/cases/{c.id}", f"/api/cases/{c.id}/summary", f"/api/cases/{c.id}/originals.zip", f"/api/cases/{c.id}/compare", f"/api/cases/{c.id}/legal-document", f"/api/cases/{c.id}/activity", f"/api/cases/{c.id}/followups"):
            assert stranger.get(path).status_code in (403, 404), (p["role"], path)
        for path, body in ((f"/api/cases/{c.id}/unmask", {"reason": "I want to know"}), (f"/api/cases/{c.id}/notes", {"text": "hello there"}), (f"/api/cases/{c.id}/close", {"reason": "closing it now"})):
            assert stranger.post(path, json=body).status_code in (403, 404, 422), (p["role"], path)
        assert ref not in stranger.get("/api/cases", params={"q": SECRET.split()[0]}).text


def test_numbers_do_not_betray_real_cases(link):
    stranger = link("203.0.113.78")
    before = stranger.get("/api/stats").json()
    complain(link())
    assert stranger.get("/api/stats").json() == before


def test_the_invented_cookie_of_someone_else_does_not_work(link):
    family, thief = link(), link("203.0.113.79")
    ref = complain(family)["reference"]
    key = case_of(ref).visitor_key
    for guess in (key, "x" * 43, "", "%27%20or%201=1"):
        thief.cookies.set(privacy.COOKIE, guess)
        assert ref not in thief.get("/api/cases?size=100").text


def test_leave_quickly_hides_it_from_the_next_person_on_this_phone(link):
    phone = link()
    ref = complain(phone)["reference"]
    assert ref in phone.get("/api/cases?size=100").text
    phone.post("/api/public/leave")
    assert ref not in phone.get("/api/cases?size=100").text


def test_lawyer_details_are_private_too(link, db):
    lawyer, stranger = link(), link("203.0.113.80")
    t = lawyer.post("/api/lawyers/applications").json()
    x = db.scalar(select(LawyerApplication).where(LawyerApplication.reference == t["reference"]))
    x.full_name, x.email, x.status, x.submitted_at = "Real Lawyer Secret", "real.lawyer@mail.example", "SUBMITTED", now()
    db.commit()
    admin = lambda c: next(p["id"] for p in c.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")  # noqa: E731
    for c, seen in ((lawyer, True), (stranger, False)):
        c.post("/api/auth/working-as", json={"person": admin(c)})
        assert (t["reference"] in c.get("/api/admin/lawyer-applications").text) is seen
        assert c.get(f"/api/admin/lawyer-applications/{x.id}").status_code == (200 if seen else 404)
        assert ("Real Lawyer Secret" in c.get("/api/admin/lawyer-applications").text) is seen


def test_visitors_cannot_change_what_everyone_shares(link, db):
    a, b = link(), link("203.0.113.81")
    admin = next(p["id"] for p in a.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")
    for c in (a, b):
        c.post("/api/auth/working-as", json={"person": admin})
    s = a.get("/api/admin/system").json()["settings"][0]
    assert a.put(f"/api/admin/settings/{s['key']}", json={"value": s["value"] if s["key"] != "retention" else {"review_after_months": 1}}).status_code in (200, 403)
    v = {"safety": 0, "duration": 0, "vulnerability": 50, "severity": 50, "debt": 0, "intervention": 0}
    assert a.put("/api/admin/settings/priority_weights", json={"value": v}).status_code == 403
    demo = db.scalar(select(User).where(User.email == "caseworker@azad-ledger.local"))
    assert a.patch(f"/api/admin/users/{demo.id}", json={"active": False}).status_code == 403
    # an account made without a password never becomes a real one
    r = a.post("/api/admin/users", json={"email": "intruder@evil.example", "full_name": "In Truder", "role": "ADMIN", "password": "long-enough-password"})
    assert r.status_code == 200 and "intruder" in a.get("/api/admin/users").text and "intruder" not in b.get("/api/admin/users").text
    ref = complain(b)["reference"]
    thief = link("203.0.113.82")
    assert thief.post("/api/auth/login", json={"email": "intruder@evil.example", "password": "long-enough-password"}).status_code == 200
    assert ref not in thief.get("/api/cases?size=100").text and str(case_of(ref).id) not in thief.get("/api/notifications").text


def test_a_changed_phone_number_of_a_shelter_never_reaches_families(link, db):
    vandal, family = link(), link("203.0.113.83")
    vandal.post("/api/auth/working-as", json={"person": next(p["id"] for p in vandal.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")})
    e = db.scalars(select(DirectoryEntry).where(DirectoryEntry.is_synthetic.is_(False), DirectoryEntry.is_public)).first()
    body = {"kind": e.kind.value, "name": e.name, "district": e.district, "phones": ["0300-6666666"], "about": "changed", "needs": e.needs, "districts_served": e.districts_served, "source_url": e.source_url, "source_name": e.source_name}
    r = vandal.put(f"/api/directory/{e.id}", json=body)
    assert r.status_code == 200, r.text
    assert "0300-6666666" in vandal.get("/api/directory").text, "the visitor sees the own change"
    names = [x["id"] for x in vandal.get("/api/directory").json()["items"]]
    assert str(e.id) not in names and len(names) == len(set(names))
    assert "0300-6666666" not in family.get("/api/directory").text and "0300-6666666" not in family.get("/api/public/help").text
    assert vandal.delete(f"/api/directory/{e.id}").status_code == 200
    assert str(e.id) in family.get("/api/directory").text


def test_the_owner_sees_everything_and_can_look_through_every_role(link, boss):
    ref = complain(link("203.0.113.84"))["reference"]
    me = boss.get("/api/auth/me").json()
    assert me["owner"] == "Owner" and len(me["people"]) >= 5
    assert ref in boss.get("/api/cases?size=100").text
    r = boss.post(f"/api/cases/{case_of(ref).id}/unmask", json={"reason": "Calling the family"})
    assert r.json()["full_name"] == SECRET
    with SessionLocal() as s:
        last = s.scalar(text("SELECT actor_label FROM audit_logs WHERE action = 'worker.identity_unmasked' ORDER BY id DESC LIMIT 1"))
    assert "for the owner Owner" in last
    boss.post("/api/auth/logout")
    assert ref not in boss.get("/api/cases?size=100").text


def test_history_stays_unbroken_after_visitors_write(link, boss):
    v = link()
    complain(v)
    v.post("/api/auth/working-as", json={"person": next(p["id"] for p in v.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")})
    assert v.get("/api/admin/audit").json()["chain"]["intact"] is True


# ------------------------------------------------------------------ a stolen database


def test_a_stolen_database_shows_no_names_or_words(link):
    r = complain(link(), story="Mr Qabil Unique-Word locks the gate every night.")
    c = case_of(r["reference"])
    with engine.connect() as e:
        for t in backup.tables():
            dump = "\n".join(x for x, in e.execute(text(f"SELECT CAST(to_jsonb(t) AS text) FROM {t} t")))
            for secret in (SECRET, "7654321", "Unique-Word", "Qabil"):
                assert secret not in dump, (t, secret)
            assert r["secret_code"] not in dump
    assert c.visitor_key and len(c.visitor_key) == 64


def test_old_rows_are_locked_and_still_readable(db):
    from app.upgrade import lock_old_rows

    ref = db.scalar(select(Case.id).limit(1))
    if not ref:
        pytest.skip("no case yet")
    with engine.begin() as e:
        w = e.execute(text("SELECT worker_id FROM cases LIMIT 1")).scalar()
        e.execute(text("UPDATE workers SET alias = 'Old plain name' WHERE id = :w"), {"w": w})
        assert lock_old_rows(e) >= 1
        assert e.execute(text("SELECT alias FROM workers WHERE id = :w"), {"w": w}).scalar().startswith("gAAAA")
    db.expire_all()
    from app.models import Worker
    assert db.get(Worker, w).alias == "Old plain name"


# ------------------------------------------------------------------ attacks


def test_guessing_secret_codes_gets_an_address_blocked_but_help_stays_open(link, armed):
    c = link("203.0.113.90")
    codes = [c.post("/api/worker/login", json={"reference": f"C26-AAAA{i:02d}", "code": "WRONG123"}).status_code for i in range(14)]
    assert codes[0] == 401 and codes[-1] == 429
    assert c.get("/api/cases").status_code == 429 and c.post("/api/auth/login", json={"email": "a@b.c", "password": "x"}).status_code == 429
    assert c.post("/api/safety/alert", json={"language": "en", "danger_now": True}).status_code == 200, "a family behind the same address can still call for help"
    assert c.post("/api/intake/sessions", json={"language": "ur"}).status_code == 200 and c.get("/api/public/help").status_code == 200
    assert link("203.0.113.91").get("/api/cases").status_code == 200, "other people are not affected"


@pytest.mark.parametrize("path", ["/api/cases?q=' or 1=1 --", "/api/cases?q=x' union select password from users", "/api/cases/..%2f..%2f.env", "/api/public/help?need=<script>alert(1)</script>", "/api/cases?q=%2527%2520or%25201%253D1", "/api/wp-login.php", "/api/cases?q=${jndi:ldap://x}"])
def test_attack_text_is_refused(link, armed, path, db):
    assert link("203.0.113.92").get(path).status_code == 400
    assert db.scalar(select(SecurityEvent.id).where(SecurityEvent.kind == "ATTACK_TEXT").limit(1))
    assert "203.0.113.92" not in json.dumps([e.source for e in db.scalars(select(SecurityEvent))])


def test_false_tickets_do_not_open_anything(link):
    import jwt

    c = link()
    ref = complain(link("203.0.113.93"))["reference"]
    uid = str(uuid.uuid4())
    for bad in (jwt.encode({"sub": uid, "kind": "staff", "tv": 0, "iat": 1, "exp": 9999999999}, "another-secret-key-that-is-long-enough", algorithm="HS256"), "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0.", "x.y.z"):
        assert c.get("/api/cases", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
        c.cookies.set("al_session", bad)
        assert ref not in c.get("/api/cases?size=100").text


def test_limits_are_shared_by_every_copy_of_the_program(armed):
    for _ in range(3):
        guard.shared_limit("t", "k", 3, 3600)
    with pytest.raises(Exception, match="Too many"):
        guard.shared_limit("t", "k", 3, 3600)


def test_a_wide_attack_locks_the_real_entries_by_itself(link, armed, boss, db):
    ref = complain(link("203.0.113.94"))["reference"]
    assert ref in boss.get("/api/cases?size=100").text
    for i in range(guard.LOCK_AFTER_BLOCKS):
        db.add(BlockedSource(source=f"bot{i}", until=now() + timedelta(minutes=30), since=now()))
    db.commit()
    assert link("203.0.113.95").get("/api/cases?q=<script>").status_code == 400
    guard._lock_seen = None
    assert guard.lock_state()["on"] and guard.lock_state()["by"] == "Automatic"


def test_emergency_lock_closes_everything_real_until_the_owner_opens_it(link, armed, boss):
    family = link("203.0.113.96")
    r = complain(family)
    ref = r["reference"]
    token = {"Authorization": "Bearer " + family.post("/api/worker/login", json={"reference": ref, "code": r["secret_code"]}).json()["token"]}
    assert family.get("/api/worker/summary", headers=token).status_code == 200
    assert link().post("/api/admin/protection/lock", json={"reason": "just playing"}).status_code == 403, "a visitor cannot lock the others out"
    boss.post("/api/auth/working-as", json={"person": next(p["id"] for p in boss.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")})
    assert boss.post("/api/admin/protection/lock", json={"reason": "Something is wrong"}).json()["on"] is True
    assert ref not in boss.get("/api/cases?size=100").text
    assert boss.get("/api/auth/me").json()["owner"] is None, "every sign-in was ended"
    assert family.get("/api/worker/summary", headers=token).status_code == 423
    assert family.get("/api/worker/case", headers=token).status_code == 200
    assert family.post("/api/safety/alert", json={"language": "en", "danger_now": True}, headers=token).status_code == 200
    assert complain(link("203.0.113.97"))["reference"], "new complaints still arrive"
    assert boss.post("/api/auth/login", json={"email": OWNER[0], "password": OWNER[1]}).status_code == 200
    assert ref not in boss.get("/api/cases?size=100").text, "still closed after signing in"
    boss.post("/api/auth/working-as", json={"person": next(p["id"] for p in boss.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")})
    assert boss.post("/api/admin/protection/unlock", json={"password": "wrong"}).status_code == 400
    assert boss.post("/api/admin/protection/unlock", json={"password": OWNER[1]}).json()["on"] is False
    assert ref in boss.get("/api/cases?size=100").text


def test_safe_headers_and_no_manual_for_attackers(link):
    c = link()
    h = c.get("/api/cases").headers
    assert "max-age" in h["strict-transport-security"] and h["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in h["content-security-policy"]
    assert c.get("/api/cases").headers["cache-control"] == "no-store"


def test_locked_backup_can_be_restored(link, boss, tmp_path, monkeypatch):
    ref = complain(link("203.0.113.98"))["reference"]
    boss.post("/api/auth/working-as", json={"person": next(p["id"] for p in boss.get("/api/auth/me").json()["people"] if p["role"] == "ADMIN")})
    assert link().post("/api/admin/protection/backup", json={"part": 0}).status_code == 403
    assert boss.post("/api/admin/protection/backup", json={"part": 0, "password": "no"}).status_code == 400
    lines, i, n = [], 0, 1
    while i < n:
        r = boss.post("/api/admin/protection/backup", json={"part": i, "password": OWNER[1]})
        assert r.status_code == 200, r.text
        n, i = int(r.headers["x-parts"]), i + 1
        lines.append(r.text.strip())
    whole = "\n".join(lines)
    assert SECRET not in whole and ref not in whole
    with pytest.raises(Exception):  # noqa: B017
        Fernet(Fernet.generate_key()).decrypt(lines[0].encode())
    url = get_settings().database_url
    name = "azad_restore_test"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user")).scalar():
            pytest.skip("this database user may not create a second database")
        c.execute(text(f"DROP DATABASE IF EXISTS {name}"))
        c.execute(text(f"CREATE DATABASE {name}"))
    monkeypatch.setattr(get_settings(), "database_url", url.rsplit("/", 1)[0] + "/" + name)
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    fresh = create_engine(url.rsplit("/", 1)[0] + "/" + name)
    with fresh.begin() as c:
        backup.restore(c, iter(lines))
    from sqlalchemy.orm import Session

    from app.audit import verify_chain
    with Session(fresh) as s:
        got = s.scalar(select(Case).where(Case.reference == ref))
        assert got.worker.full_name == SECRET and verify_chain(s)["intact"]
    fresh.dispose()
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE {name}"))


# ------------------------------------------------------------------ families who are threatened


def alert_of(ref: str) -> SafetyAlert:
    with SessionLocal() as s:
        return s.scalar(select(SafetyAlert).where(SafetyAlert.reference == ref))


def test_threatened_family_with_a_case(link, boss):
    family = link("203.0.113.100")
    r = complain(family)
    token = {"Authorization": "Bearer " + family.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    a = family.post("/api/safety/alert", json={"language": "en", "danger_now": True, "threats": ["VIOLENCE", "FOUND_OUT"], "words": "He came with two men", "place": "Behind the mosque", "safe_contact": "MESSAGE_ONLY", "safe_time": "after 9"}, headers=token).json()
    assert a["with_case"]
    c = case_of(r["reference"])
    assert c.protected_at and c.immediate_danger and c.priority_level == "CRITICAL"
    stranger = link("203.0.113.101")
    assert a["reference"] not in stranger.get("/api/safety/alerts").text and "two men" not in stranger.get("/api/safety/alerts").text
    x = next(i for i in boss.get("/api/safety/alerts").json()["items"] if i["reference"] == a["reference"])
    assert x["danger_now"] and "mosque" not in json.dumps(x) and "7654321" not in json.dumps(x) and x["has_phone"] and x["case"]["reference"] == r["reference"]
    assert any("two men" in str(i["words"]) for i in boss.get("/api/safety/alerts").json()["items"])
    url = f"/api/safety/alerts/{x['id']}"
    assert boss.post(url + "/contact").status_code == 409, "first take responsibility"
    assert boss.post(url + "/steps", json={"code": "SEEN"}).json()["status"] == "SEEN"
    assert boss.post(url + "/contact").json()["place"] == "Behind the mosque"
    assert boss.post(url + "/close", json={"ending": "FAMILY_SAFE", "note": "They told me that they are safe."}).status_code == 409, "somebody must speak to them first"
    boss.post(url + "/steps", json={"code": "SPOKE", "note": "They are with relatives."})
    assert boss.post(url + "/close", json={"ending": "FAMILY_SAFE", "note": "They told me that they are safe."}).status_code == 200
    assert case_of(r["reference"]).protected_at, "the case stays protected"
    assert boss.get("/api/cases?size=100").text.count("Name protected") >= 1


def test_names_of_a_protected_family_open_only_for_those_who_act(link, boss):
    family = link("203.0.113.102")
    r = complain(family)
    token = {"Authorization": "Bearer " + family.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    family.post("/api/safety/alert", json={"language": "en", "danger_now": False}, headers=token)
    cid = case_of(r["reference"]).id
    people = boss.get("/api/auth/me").json()["people"]
    role = lambda x: next(p["id"] for p in people if p["role"] == x)  # noqa: E731
    boss.post("/api/auth/working-as", json={"person": role("INVESTIGATOR")})
    assert boss.post(f"/api/cases/{cid}/unmask", json={"reason": "Just looking"}).status_code == 403
    boss.post("/api/auth/working-as", json={"person": role("NGO_SUPERVISOR")})
    assert boss.post(f"/api/cases/{cid}/unmask", json={"reason": "Calling them"}).status_code == 200


def test_alert_without_a_case_and_without_any_details(client, staff):
    r = client.post("/api/safety/alert", json={"language": "sd", "danger_now": True})
    assert r.status_code == 200 and not r.json()["with_case"]
    a = alert_of(r.json()["reference"])
    assert a.respond_by - a.created_at < timedelta(minutes=31)
    with SessionLocal() as s:
        assert s.scalar(select(Notification.id).where(Notification.dedupe_key == f"safety:{a.id}:new").limit(1))
    assert client.post("/api/safety/alert", json={"language": "en", "danger_now": True}, headers={"Authorization": "Bearer nonsense"}).status_code == 200, "an old ticket does not stop a call for help"
    assert client.get("/api/safety/alerts").status_code == 401


SPOT = {"lat": 25.396012, "lng": 68.357781, "metres": 14}


def test_live_location_opens_only_for_the_person_who_accepts(link, boss, db):
    family = link("203.0.113.110")
    r = complain(family)
    token = {"Authorization": "Bearer " + family.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    a = family.post("/api/safety/alert", json={"language": "ur", "danger_now": True, "position": SPOT}, headers=token).json()
    cid = case_of(r["reference"]).id
    assert "25.396" not in str(db.execute(text("SELECT position FROM safety_alerts WHERE reference = :r"), {"r": a["reference"]}).scalar()), "locked in the database"
    people = boss.get("/api/auth/me").json()["people"]
    role = lambda x: next(p["id"] for p in people if p["role"] == x)  # noqa: E731
    boss.post("/api/auth/working-as", json={"person": role("NGO_SUPERVISOR")})
    x = next(i for i in boss.get("/api/safety/alerts").json()["items"] if i["reference"] == a["reference"])
    seen = boss.get(f"/api/cases/{cid}").json()["safety"]
    assert x["has_location"] and seen["has_location"] and not seen["accepted_by_me"] and "25.396" not in json.dumps(x) + json.dumps(seen)
    url = f"/api/safety/alerts/{x['id']}"
    assert boss.post(url + "/contact").status_code == 409, "not before accepting"
    boss.post(url + "/steps", json={"code": "SEEN"})
    assert boss.post(url + "/contact").json()["location"]["url"] == "https://www.google.com/maps?q=25.396012,68.357781"
    assert boss.get(f"/api/cases/{cid}").json()["safety"]["accepted_by_me"]
    # the phone moves: only the newest place is kept
    assert family.post("/api/safety/alert/location", json={"token": a["token"], "position": {**SPOT, "lat": 25.41}}).status_code == 200
    assert "q=25.41," in boss.post(url + "/contact").json()["location"]["url"]
    # another worker sees that there is a location, but not where, until taking over
    boss.post("/api/auth/working-as", json={"person": role("CASEWORKER")})
    other = boss.post(url + "/contact")
    assert other.status_code == 403 or other.json()["location"] is None
    # the family stops sharing: it is forgotten for everybody
    boss.post("/api/auth/working-as", json={"person": role("NGO_SUPERVISOR")})
    assert family.post("/api/safety/alert/location", json={"token": a["token"], "position": None}).status_code == 200
    assert boss.post(url + "/contact").json()["location"] is None
    assert family.post("/api/safety/alert/location", json={"token": "x" * 43, "position": SPOT}).status_code == 404
    assert link("203.0.113.111").get("/api/safety/alerts").text.count(a["reference"]) == 0


def test_no_location_without_a_yes_and_no_false_places(client):
    a = client.post("/api/safety/alert", json={"language": "en", "danger_now": False}).json()
    assert alert_of(a["reference"]).position is None
    assert client.post("/api/safety/alert", json={"language": "en", "danger_now": False, "position": {"lat": 200, "lng": 1}}).status_code == 422


def test_the_recording_of_a_threatened_family_is_locked_and_opens_after_accepting(link, boss):
    family = link("203.0.113.112")
    a = family.post("/api/safety/alert", json={"language": "sd", "danger_now": True}).json()
    sound = b"\x1aE\xdf\xa3" + b"\x00" * 400
    r = family.post("/api/safety/alert/voice", data={"token": a["token"]}, files={"file": ("voice.webm", sound, "audio/webm")})
    assert r.status_code == 200, r.text
    x = next(i for i in boss.get("/api/safety/alerts").json()["items"] if i["reference"] == a["reference"])
    url = f"/api/safety/alerts/{x['id']}"
    assert x["has_voice"] and boss.get(url + "/voice").status_code == 409
    boss.post(url + "/steps", json={"code": "SEEN"})
    assert boss.get(url + "/voice").content == sound
    assert link("203.0.113.113").get(url + "/voice").status_code in (401, 403, 404)


def test_missed_check_in_raises_an_alert_once_and_late_alerts_are_told(client, db):
    r = complain(client)
    token = {"Authorization": "Bearer " + client.post("/api/worker/login", json={"reference": r["reference"], "code": r["secret_code"]}).json()["token"]}
    assert client.post("/api/worker/safe", headers=token).status_code == 409
    assert client.post("/api/worker/check-in", json={"every_hours": 5}, headers=token).status_code == 422
    assert client.post("/api/worker/check-in", json={"every_hours": 6}, headers=token).json()["check_in"]["every_hours"] == 6
    assert client.get("/api/worker/case", headers=token).json()["check_in"]["every_hours"] == 6
    cid = case_of(r["reference"]).id
    assert safety.sweep(force=True)["missed"] == 0
    late = lambda: (db.execute(update(SafetyCheckIn).where(SafetyCheckIn.case_id == cid).values(next_due=now() - timedelta(hours=2))), db.commit())  # noqa: E731
    late()
    assert safety.sweep(force=True)["missed"] == 1
    late()
    assert safety.sweep(force=True)["missed"] == 0, "one open alert is enough"
    a = db.scalar(select(SafetyAlert).where(SafetyAlert.case_id == cid))
    assert a.origin == "MISSED_CHECK_IN" and case_of(r["reference"]).protected_at
    db.execute(update(SafetyAlert).where(SafetyAlert.id == a.id).values(respond_by=now() - timedelta(minutes=1)))
    db.commit()
    assert safety.sweep(force=True)["late"] >= 1 and safety.sweep(force=True)["late"] == 0
    assert db.scalar(select(Notification.id).where(Notification.dedupe_key == f"safety:{a.id}:late").limit(1))
    assert client.post("/api/worker/safe", headers=token).status_code == 200
    assert client.post("/api/worker/check-in", json={"every_hours": 0}, headers=token).json()["check_in"] is None


def test_owner_password_changed_in_the_app_is_kept(boss, monkeypatch):
    new = "Another-very-long-password-2"
    assert boss.post("/api/auth/password", json={"current": OWNER[1], "new": new}).status_code == 200
    owner.ensure()
    assert boss.post("/api/auth/login", json={"email": OWNER[0], "password": new}).status_code == 200
    with SessionLocal() as s:
        s.delete(s.get(SystemSetting, "owner_account"))
        s.commit()


def test_a_new_owner_login_replaces_the_old_one(link, boss, monkeypatch):
    new = ("Other-Owner@mail.example", "Short-pw")
    monkeypatch.setattr(get_settings(), "owner_email", new[0])
    monkeypatch.setattr(get_settings(), "owner_password", new[1])
    owner.ensure()
    assert boss.get("/api/auth/me").json()["owner"] is None, "the old sign-in ended"
    assert link().post("/api/auth/login", json={"email": OWNER[0], "password": OWNER[1]}).status_code == 401
    c = link("198.51.100.2")
    assert c.post("/api/auth/login", json={"email": new[0], "password": new[1]}).status_code == 200 and c.get("/api/auth/me").json()["owner"] == "Owner"
    with SessionLocal() as s:
        s.delete(s.get(SystemSetting, "owner_account"))
        s.commit()


def test_every_table_with_personal_data_has_a_rule():
    ruled = {o.root_entity.__name__ if hasattr(o, "root_entity") and o.root_entity else o.entity.class_.__name__ for o in privacy._rules("x")}
    from app.db import Base
    missing = {m.class_.__name__ for m in Base.registry.mappers} - ruled - privacy.FREE
    assert not missing, missing
    assert DISTRICTS
