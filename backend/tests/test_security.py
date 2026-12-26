import httpx
import pytest
from sqlalchemy import select, text

from app.config import get_settings
from app.llm.client import LLMClient, LLMUnavailable
from app.models import AuditLog
from app.security import limiter
from app.seed import DEMO_PASSWORD


def test_every_staff_route_needs_sign_in(client):
    open_paths = ("/api/auth/login", "/api/safety/alert", "/api/intake", "/api/worker", "/api/public", "/api/health", "/api/lawyers/form", "/api/lawyers/applications", "/api/paper-to-text", "/api/text-to-word", "/api/speech", "/api/translate")
    zero = "00000000-0000-0000-0000-000000000000"
    checked = 0
    for path, methods in client.app.openapi()["paths"].items():
        if path.startswith(open_paths) and not path.startswith("/api/safety/alerts"):
            continue
        for m in methods:
            url = path
            for part in ("alert_id", "case_id", "claim_id", "conflict_id", "event_id", "evidence_id", "txn_id", "wage_id", "task_id", "review_id", "ref_id", "draft_id", "doc_id", "esc_id", "fid", "uid", "app_id", "file_id", "user_id", "entry_id", "record_id"):
                url = url.replace("{" + part + "}", zero)
            r = client.request(m.upper(), url.replace("{key}", "retention"), json={})
            assert r.status_code == 401, (m, path, r.status_code)
            checked += 1
    assert checked > 95


@pytest.mark.parametrize("who,method,path,body", [
    ("caseworker", "GET", "/api/admin/audit", None), ("caseworker", "GET", "/api/admin/users", None), ("lawyer1", "GET", "/api/cases", None), ("lawyer1", "GET", "/api/stats", None), ("caseworker", "GET", "/api/legal/overview", None),
    ("investigator", "POST", "/api/monitoring/run", {}), ("lawyer1", "POST", "/api/monitoring/run", {}), ("supervisor", "PUT", "/api/admin/settings/retention", {"value": {"review_after_months": 1}})])
def test_roles_are_enforced(client, staff, who, method, path, body):
    assert client.request(method, path, json=body, headers=staff(who)).status_code == 403


def test_admin_cannot_unmask_workers(client, complain, staff):
    c = complain()
    assert client.post(f"/api/cases/{c['id']}/unmask", json={"reason": "just curious"}, headers=staff("admin")).status_code == 403


def test_identity_is_hidden_until_unmasked_and_unmasking_is_logged(client, complain, staff, db):
    c = complain(name_choice="REAL_NAME", name="Very Private Name", safe_contact="PHONE_CALL", phone="0312 5550001")
    for url in (f"/api/cases/{c['id']}", "/api/cases"):
        body = client.get(url, headers=staff("caseworker")).text
        assert "Very Private Name" not in body and "5550001" not in body
    assert client.post(f"/api/cases/{c['id']}/unmask", json={"reason": ""}, headers=staff("caseworker")).status_code == 422
    r = client.post(f"/api/cases/{c['id']}/unmask", json={"reason": "Calling to agree a visit"}, headers=staff("caseworker"))
    assert r.json()["full_name"] == "Very Private Name"
    row = db.scalar(select(AuditLog).where(AuditLog.case_id == c["id"], AuditLog.action == "worker.identity_unmasked"))
    assert row.details["reason"] == "Calling to agree a visit" and "Very Private Name" not in str(row.details)


def test_sensitive_columns_are_unreadable_in_the_database(complain, db):
    c = complain(name_choice="REAL_NAME", name="Plain Text Name", story="A very private story about the kiln.")
    raw = db.execute(text("select w.full_name, p.original_statement from cases c join workers w on w.id=c.worker_id join complaints p on p.case_id=c.id where c.id=:i"), {"i": c["id"]}).one()
    assert "Plain" not in raw[0] and "private" not in raw[1] and raw[0].startswith("gAAAA")


def test_cookie_session_needs_the_custom_header_for_writes(client):
    r = client.post("/api/auth/login", json={"email": "caseworker@azad-ledger.local", "password": DEMO_PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and r.json()["token"] is None
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/notifications/read").status_code == 403
    assert client.post("/api/notifications/read", headers={"X-Azad-Ledger": "1"}).status_code == 200


def test_login_is_rate_limited_and_does_not_reveal_accounts(client):
    limiter.enabled = True
    limiter._hits.clear()
    codes, texts = [], set()
    for _ in range(12):
        r = client.post("/api/auth/login", json={"email": "nobody@azad-ledger.local", "password": "x"})
        codes.append(r.status_code)
        if r.status_code == 401:
            texts.add(r.json()["detail"])
    assert codes[0] == 401 and codes[-1] == 429 and len(texts) == 1


def test_account_locks_after_five_wrong_passwords(client, staff, db):
    r = client.post("/api/admin/users", json={"email": "lock@azad-ledger.local", "full_name": "Lock Test", "role": "CASEWORKER", "password": "a-long-password-1"}, headers=staff("admin"))
    assert r.status_code == 200
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "lock@azad-ledger.local", "password": "wrong"})
    assert client.post("/api/auth/login", json={"email": "lock@azad-ledger.local", "password": "a-long-password-1"}).status_code == 401


def test_errors_do_not_echo_submitted_values(client):
    r = client.post("/api/worker/login", json={"reference": "x" * 60, "code": "SECRET99"})
    assert r.status_code == 422 and "SECRET99" not in r.text and "xxxx" not in r.text


def test_priority_settings_cannot_make_debt_decide(client, staff):
    r = client.put("/api/admin/settings/priority_weights", json={"value": {"safety": 10, "duration": 10, "vulnerability": 10, "severity": 10, "debt": 50, "intervention": 10}}, headers=staff("admin"))
    assert r.status_code == 400


class TestLanguageModel:
    """The optional AI model, tested with a fake server: no real service is called."""

    @pytest.fixture
    def llm(self, monkeypatch):
        s = get_settings()
        monkeypatch.setattr(s, "llm_provider", "openai_compatible")
        monkeypatch.setattr(s, "llm_model", "test-model")
        monkeypatch.setattr(s, "llm_base_url", "https://ai.example.com/v1")
        seen = {}

        def make(reply):
            def handler(req: httpx.Request) -> httpx.Response:
                seen["body"] = req.content.decode()
                return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

            return LLMClient(transport=httpx.MockTransport(handler)), seen

        return make

    def test_consent_is_required_for_an_outside_service(self, llm):
        client, _ = llm("x")
        assert client.allowed(False) is False and client.allowed(True) is True

    def test_private_details_never_leave(self, llm):
        client, seen = llm("The worker took an advance of 50,000.")
        client.grounded("Translate", "Bashir, 0300 1234567, took 50,000", names=["Bashir"])
        assert "Bashir" not in seen["body"] and "1234567" not in seen["body"]

    def test_output_with_invented_numbers_is_rejected(self, llm):
        client, _ = llm("The worker took 75,000 in 2014.")
        with pytest.raises(LLMUnavailable):
            client.grounded("Translate", "took 50,000")

    def test_anthropic_format(self, llm, monkeypatch):
        s = get_settings()
        monkeypatch.setattr(s, "llm_provider", "anthropic")
        monkeypatch.setattr(s, "llm_base_url", "")

        def handler(req):
            assert req.url.path == "/v1/messages" and "x-api-key" in req.headers
            return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})

        assert LLMClient(transport=httpx.MockTransport(handler)).complete("hi") == "ok"
