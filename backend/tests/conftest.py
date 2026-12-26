"""Tests run against a real PostgreSQL database (default name: azad_ledger_test), never against your main one."""
import os
import tempfile

from cryptography.fernet import Fernet

URL = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://azad_ledger:azad_ledger@localhost:5432/azad_ledger_test")
assert URL.rsplit("/", 1)[-1].endswith("_test"), "The test database name must end with _test"
os.environ.update(APP_ENV="test", DEMO_MODE="true", DATABASE_URL=URL, SECRET_KEY="test-only-secret-key-0123456789-abcdefghij", DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(), STORAGE_DIR=tempfile.mkdtemp(prefix="al-test-"),
                  LLM_PROVIDER="mock", OCR_PROVIDER="auto", STT_PROVIDER="off", TRANSLATE_PROVIDER="off", OPEN_DASHBOARDS="false", MONITORING_INTERVAL_MINUTES="0")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app import guard, seed  # noqa: E402
from app.agents import orchestrator  # noqa: E402
from app.config import BACKEND_DIR  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Case, HumanReview  # noqa: E402
from app.routers.cases import CASE_CHECKS  # noqa: E402
from app.security import limiter  # noqa: E402
from app.services import directory  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database():
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    with SessionLocal() as s:
        seed.seed_access(s)
        seed.seed_kb(s)
        s.commit()
        seed.seed_lawyers(s, seed.seed_staff(s))
        directory.seed(s, examples=True)
        s.commit()
    yield
    orchestrator.shutdown()


@pytest.fixture(autouse=True)
def no_rate_limit():
    limiter.enabled = guard.enabled = False
    yield
    limiter.enabled = guard.enabled = False


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app, base_url="http://localhost")


_tokens: dict[str, str] = {}


@pytest.fixture
def staff(client):
    """staff('supervisor') -> headers for that demo account"""

    def headers(login: str) -> dict:
        if login not in _tokens:
            r = client.post("/api/auth/login", json={"email": f"{login}@azad-ledger.local", "password": seed.DEMO_PASSWORD}, headers={"X-Return-Token": "1"})
            assert r.status_code == 200, r.text
            _tokens[login] = r.json()["token"]
            client.cookies.clear()
        return {"Authorization": f"Bearer {_tokens[login]}"}

    return headers


BASIC = {"danger_now": "NO", "safe_contact": "DO_NOT_CONTACT", "name_choice": "NO_NAME", "work_type": "BRICK_KILN", "district": "Hyderabad", "can_leave": "NO", "threats": "NO", "advance_taken": "YES", "advance_amount": "50,000", "has_cnic": "NO",
         "needs": ["LEGAL"], "consent_legal": "YES", "consent_identity": "NO"}


def must(client, h) -> None:
    """The mandatory answers of the form, for tests that are about something else."""
    from app.models import IntakeSession
    from app.security import sha256
    from app.services import form
    from app.agents.intake import answered_keys

    with SessionLocal() as s:
        done = answered_keys(s.scalar(select(IntakeSession).where(IntakeSession.token_hash == sha256(h["Authorization"].split()[1]))))
    need = {"danger_now": "NO", "work_type": "FARM", "district": "Badin", "advance_taken": "NO", "safe_contact": "DO_NOT_CONTACT", "consent_legal": "NO"}
    if not done & set(form.PROBLEMS):
        need["wages_withheld"] = "NO"
    for k, v in need.items():
        if k not in done:
            assert client.post("/api/intake/answer", json={"key": k, "choice": v, "method": "CHOICE"}, headers=h).status_code == 200
    if "story" not in done:
        client.post("/api/intake/answer", json={"key": "story", "text": "We work on a farm in this district."}, headers=h)


@pytest.fixture
def complain(client, db):
    """Go through the public intake exactly as a browser would."""

    def go(lang="en", *, files=(), submit=True, story="I work at a kiln. They do not let us leave.", **changes):
        from app.services.questions import BY_KEY

        r = client.post("/api/intake/sessions", json={"language": lang})
        h = {"Authorization": f"Bearer {r.json()['token']}"}
        answers = {**BASIC, "story": story, **changes}
        for k, v in answers.items():
            if v is None:
                continue
            body = {"key": k, "method": "DONT_KNOW"} if v == "DONT_KNOW" else {"key": k, "choice": v, "method": "CHOICE"} if BY_KEY[k].kind in ("choice", "select", "multi") else {"key": k, "text": str(v)}
            r = client.post("/api/intake/answer", json=body, headers=h)
            assert r.status_code == 200, r.text
        for name, data, kind in files:
            r = client.post("/api/intake/upload", files={"file": (name, data)}, data={"kind": kind}, headers=h)
            assert r.status_code == 200, r.text
        if not submit:
            return h
        r = client.post("/api/intake/submit", json={"confirmed": True}, headers=h)
        assert r.status_code == 200, r.text
        out = r.json()
        db.expire_all()
        out["id"] = str(db.scalar(select(Case.id).where(Case.reference == out["reference"])))
        return out

    return go


@pytest.fixture
def approve(client, db, staff):
    def go(case_id: str, **more):
        db.expire_all()
        rv = db.scalar(select(HumanReview).where(HumanReview.case_id == case_id, HumanReview.review_type == "CASE_APPROVAL", HumanReview.status == "PENDING"))
        r = client.post(f"/api/reviews/{rv.id}/decide", json={"decision": "APPROVED", "comment": "Checked by a person", "checked": list(CASE_CHECKS), **more}, headers=staff("supervisor"))
        assert r.status_code == 200, r.text
        db.expire_all()

    return go


@pytest.fixture
def referred(client, complain, approve, staff):
    """A case that is with lawyer1."""

    def go(lawyer="lawyer1", **kw):
        c = complain(**kw)
        approve(c["id"])
        me = {x["name"]: x["id"] for x in client.get("/api/legal/lawyers", headers=staff("supervisor")).json()}
        lid = me["Adv. Nadia Mirbahar" if lawyer == "lawyer1" else "Adv. Bilal Achakzai"]
        r = client.post(f"/api/cases/{c['id']}/refer", json={"lawyer_id": lid, "note": "Please review"}, headers=staff("supervisor"))
        assert r.status_code == 200, r.text
        return {**c, "referral": r.json()["referral_id"], "lawyers": me}

    return go
