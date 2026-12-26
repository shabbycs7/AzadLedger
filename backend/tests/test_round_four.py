"""The short form, mandatory answers, translation into English, better listening and reading, email to organisations."""
import re
import subprocess
import sys

import cv2
import numpy as np
import pytest
from sqlalchemy import select

from app import get_voice_model
from app.config import BACKEND_DIR
from app.models import Case, Complaint, IntakeAnswer, IntakeSession, Translation
from app.ocr import engine, speech, speech_worker, translator
from app.ocr.urdu_sounds import Joiner, of_hindi, of_urdu
from app.services import english, form, textnorm

ROOT = BACKEND_DIR.parent
FULL = {"danger_now": "NO", "story": "The owner gave us 50,000 and now says we owe 200,000.", "work_type": "BRICK_KILN", "district": "Badin", "can_leave": "NO", "advance_taken": "YES", "safe_contact": "DO_NOT_CONTACT", "consent_legal": "YES"}


def pack(**answers) -> dict:
    out = {}
    for k, v in answers.items():
        pick = k in ("danger_now", "work_type", "district", *form.PROBLEMS, "advance_taken", "wage_unit", "needs", "safe_contact", "name_choice", "consent_legal", "consent_identity", "start_vs_flood")
        out[k] = {"key": k, "method": "DONT_KNOW"} if v == "DONT_KNOW" else {"key": k, "choice": v, "method": "CHOICE"} if pick else {"key": k, "text": v}
    return {"answers": out}


@pytest.fixture
def begin(client):
    def go(language="en"):
        r = client.post("/api/intake/sessions", json={"language": language})
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return go


# ---------------------------------------------------------------- the form


def test_the_form_has_few_questions_in_every_language(client, begin):
    for lang in ("en", "ur", "sd", "ps"):
        f = client.get("/api/intake/form", headers=begin(lang)).json()
        assert set(f["fields"]) == set(form.FIELDS) and all(x["text"] for x in f["fields"].values())
    shown = len(form.FIELDS) - len(form.PROBLEMS) + 1 - len(("current_age", "start_age", "start_vs_flood", "wage_unit", "phone", "name_choice", "consent_identity"))
    assert shown <= 15  # everything else appears only when it is needed


def test_empty_form_cannot_be_sent_and_says_what_is_missing(client, begin):
    h = begin()
    r = client.post("/api/intake/form", json={"answers": {}, "final": True}, headers=h).json()
    assert r["errors"] == {k: "NEEDED" for k in ("danger_now", "story", "work_type", "district", "problems", "advance_taken", "safe_contact", "consent_legal")}
    r = client.post("/api/intake/submit", json={"confirmed": True}, headers=h)
    assert r.status_code == 422 and "District" in r.json()["detail"]


def test_filled_form_is_accepted_without_papers_cnic_name_or_date(client, begin, db):
    h = begin()
    r = client.post("/api/intake/form", json={**pack(**FULL), "final": True}, headers=h).json()
    assert not r["errors"], r["errors"]
    assert client.post("/api/intake/submit", json={"confirmed": True}, headers=h).status_code == 200


@pytest.mark.parametrize("key,value,problem", [
    ("advance_amount", "a lot", "NUMBER"), ("advance_amount", "99999999999", "TOO_MUCH"), ("advance_amount", "50,000", None), ("advance_amount", "پچاس ہزار", None), ("balance_claimed", "۲ لاکھ", None),
    ("start_year", "2016", None), ("start_year", "1815", "YEAR"), ("start_year", "2090", "YEAR"), ("start_year", "long ago", "YEAR"), ("family_size", "0", "NUMBER"), ("family_size", "7", None), ("family_size", "many", "NUMBER"),
    ("current_age", "250", "AGE"), ("current_age", "35", None), ("phone", "0300 1234567", None), ("phone", "+92 300 1234567", None), ("phone", "12345", "PHONE"), ("phone", "my number", "PHONE"),
])
def test_wrong_values_are_pointed_out_and_not_saved(client, begin, db, key, value, problem):
    h = begin()
    r = client.post("/api/intake/form", json=pack(**{key: value}), headers=h).json()
    assert r["errors"] == ({key: problem} if problem else {})
    assert (key in r["values"]) == (problem is None)


def test_start_age_cannot_be_above_the_age_now(client, begin):
    h = begin()
    client.post("/api/intake/form", json=pack(current_age="30"), headers=h)
    assert client.post("/api/intake/form", json=pack(start_age="40"), headers=h).json()["errors"] == {"start_age": "AGE_ORDER"}


def test_someone_in_danger_needs_only_three_answers(client, begin, db):
    h = begin()
    r = client.post("/api/intake/form", json={**pack(danger_now="YES"), "final": True}, headers=h).json()
    assert r["danger"] and set(r["errors"]) == {"district", "safe_contact"}
    r = client.post("/api/intake/form", json={**pack(district="Badin", safe_contact="PHONE_CALL"), "final": True}, headers=h).json()
    assert set(r["errors"]) == {"phone"}
    r = client.post("/api/intake/form", json={**pack(phone="03001234567"), "final": True}, headers=h).json()
    assert not r["errors"]
    assert client.post("/api/intake/submit", json={"confirmed": True}, headers=h).json()["danger"] is True


def test_pay_needs_its_period_and_i_do_not_know_is_an_answer(client, begin):
    h = begin()
    r = client.post("/api/intake/form", json={**pack(**{**FULL, "advance_taken": "DONT_KNOW", "wage_amount": "900"}), "final": True}, headers=h).json()
    assert r["errors"] == {"wage_unit": "NEEDED"} and r["unsure"] == ["advance_taken"]


def test_saving_twice_keeps_one_answer_and_clearing_removes_it(client, begin, db):
    h = begin()
    for _ in range(3):
        client.post("/api/intake/form", json=pack(advance_amount="50,000", needs=["LEGAL", "CNIC"]), headers=h)
    s = db.scalar(select(IntakeSession).order_by(IntakeSession.created_at.desc()).limit(1))
    assert len(db.scalars(select(IntakeAnswer).where(IntakeAnswer.session_id == s.id)).all()) == 2
    r = client.post("/api/intake/form", json=pack(advance_amount=""), headers=h).json()
    assert "advance_amount" not in r["values"] and r["values"]["needs"] == "LEGAL,CNIC"


def test_story_offers_answers_but_fills_in_only_what_the_worker_accepts(client, begin):
    h = begin()
    r = client.post("/api/intake/form", json=pack(story="I took 50,000 rupees advance from the kiln owner. They do not let us leave."), headers=h).json()
    assert {"advance_amount", "can_leave", "work_type"} <= {f["key"] for f in r["facts"]} and "advance_amount" not in r["values"]
    client.post("/api/intake/answer", json={"key": "story_facts", "choice": ["advance_amount"], "method": "CHOICE"}, headers=h)
    r = client.get("/api/intake/form", headers=h).json()
    assert r["values"]["advance_amount"] == "50000" and r["values"]["advance_taken"] == "YES" and "can_leave" not in r["values"]


def test_questions_that_are_not_on_the_form_are_refused(client, begin):
    assert client.post("/api/intake/form", json={"answers": {"story_facts": {"key": "story_facts", "text": "x"}}}, headers=begin()).status_code == 404


# ---------------------------------------------------------------- English


@pytest.fixture
def pretend(monkeypatch):
    """A translator that repeats what it was given, so the way through the app can be tested without the 1 GB model."""
    seen = []

    def fake(text, language):
        seen.append((text, language))
        return f"[{language}] " + " ".join(re.findall(r"[\d,]+", text) or ["words"])

    monkeypatch.setattr(translator, "available", lambda: True)
    monkeypatch.setattr(translator, "to_english", fake)
    return seen


def test_language_is_recognised_by_its_letters():
    assert english.language_of("مالک نے ہمیں جانے نہیں دیا") == "ur"
    assert english.language_of("اسان کي وڃڻ نٿا ڏين") == "sd"
    assert english.language_of("موږ د خښتو په بټۍ کې کار کوو") == "ps"
    assert not english.foreign("Rs. 50,000 from بشیر, seen by the clerk in the office") and english.foreign("پیشگی")


@pytest.mark.parametrize("text,out", [
    ("قرض دو لاکھ روپے ہے", "قرض 200,000 روپے ہے"), ("پچاس ہزار دیے", "50,000 دیے"), ("ایک لاکھ بیس ہزار", "120,000"), ("بائیس ہزار", "22,000"), ("دو بچے ہیں", "دو بچے ہیں"), ("قرض ٻه لک روپيا", "قرض 200,000 روپيا"),
])
def test_big_numbers_are_written_in_digits_before_translating(text, out):
    assert textnorm.plain_numbers(text) == out


def test_translation_is_kept_encrypted_and_done_once(pretend, db):
    a, b = english.english("ہر مہینے پانچ ہزار کاٹتے ہیں 12345"), english.english("ہر مہینے پانچ ہزار کاٹتے ہیں 12345")
    assert a == b and len(pretend) == 1 and "5,000" in a["english"] and a["numbers_match"]
    raw = db.execute(select(Translation.__table__.c.digest, Translation.__table__.c.english).order_by(Translation.__table__.c.created_at.desc()).limit(1)).first()
    assert "مہینے" not in raw.digest and len(raw.digest) == 64


def test_changed_numbers_are_pointed_out(monkeypatch):
    monkeypatch.setattr(translator, "available", lambda: True)
    monkeypatch.setattr(translator, "to_english", lambda t, lang: "They took 700 rupees")
    assert english.english("انہوں نے 7,000 روپے لیے تھے")["numbers_match"] is False


def test_staff_see_english_for_the_statement_and_everything_else(client, complain, staff, pretend, db):
    c = complain(story="مالک نے مجھے پچاس ہزار روپے پیشگی دی۔ ہمیں جانے نہیں دیتے۔")
    comp = db.scalar(select(Complaint).where(Complaint.case_id == c["id"]))
    assert comp.translation_status == "MACHINE_UNVERIFIED" and "50,000" in comp.translation_en and comp.original_statement.startswith("مالک")
    s = client.get(f"/api/cases/{c['id']}/summary", headers=staff("supervisor")).json()
    assert "50,000" in s["translation"] and s["translated_by_person"] is False
    r = client.post("/api/translate", json={"texts": ["وکیل سے بات ہوئی", "Only English", ""]}, headers=staff("supervisor")).json()
    assert r["ready"] and r["items"][0]["english"] and r["items"][1:] == [None, None]
    client.put(f"/api/cases/{c['id']}/translation", json={"body": "A person's translation"}, headers=staff("supervisor"))
    english.prepare(c["id"])
    db.expire_all()
    assert db.get(Case, c["id"]).complaint.translation_en == "A person's translation"


def test_without_the_model_a_person_translates(client, complain, staff):
    c = complain(story="مالک نے مجھے پیشگی دی تھی اور اب جانے نہیں دیتا")
    k = client.get(f"/api/cases/{c['id']}", headers=staff("supervisor")).json()["complaint"]
    assert k["translation"] is None and k["translation_status"] == "WAITING_FOR_TRANSLATION"
    assert client.post("/api/translate", json={"texts": ["پیشگی دی"]}, headers=staff("supervisor")).json() == {"ready": False, "items": [None]}


# ---------------------------------------------------------------- listening


def test_hindi_letters_and_urdu_spelling_sound_the_same():
    for hindi, urdu in (("मालिक", "مالک"), ("पैसे", "پیسے"), ("काम", "کام"), ("भट्टे", "بھٹے")):
        assert of_hindi(hindi).translate(str.maketrans("", "", "iu")).replace("E", "I") == of_urdu(urdu).replace("E", "I")


def test_two_models_make_one_sentence():
    j = Joiner(BACKEND_DIR / "models" / "speech" / "urdu_words.txt")
    out = j.join("मेरा शनाख्ती कार्ड मालिक के पास है और वह हमें जाने नहीं देता", [(-0.2, "میرا شناختی کاٹ مالک کے پاس ہے اور وہ ہمیں جانے نہیں دیتا۔")])
    assert out == "میرا شناختی کارڈ مالک کے پاس ہے اور وہ ہمیں جانے نہیں دیتا۔"
    assert j.join("मालिक ने मुझे पचास हजार रुपए दिए", []).startswith("مالک نے مجھے پچاس ہزار")


def test_spoken_language_wins_over_the_screen(monkeypatch, tmp_path):
    (tmp_path / speech_worker.SOUND_MODEL).write_bytes(b"x")
    (tmp_path / "urdu_words.txt").write_text((BACKEND_DIR / "models" / "speech" / "urdu_words.txt").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(speech_worker, "pieces", lambda s, f: [s])
    monkeypatch.setattr(speech_worker, "hear", lambda p, f: ["पचास हजार"])
    out = speech_worker.run(np.ones(16000, np.float32) * 0.1, "en", tmp_path, short=True)
    assert out == {"text": "پچاس ہزار", "language": "ur"} and textnorm.parse_amount(out["text"]) == 50000
    monkeypatch.setattr(speech_worker, "hear", lambda p, f: ["fifty thousand rupees"])
    assert speech_worker.run(np.ones(16000, np.float32) * 0.1, "ur", tmp_path, short=True)["language"] == "en"


def test_downloads_are_checked_and_listed(monkeypatch):
    p = get_voice_model.progress()
    assert {"voice", "voice_best", "translate", "sizes"} <= set(p) and isinstance(speech.better(), bool)
    for pack_ in get_voice_model.PACKS.values():
        for _, url, size, files in pack_:
            assert url.startswith(("https://github.com/", "https://raw.githubusercontent.com/")) and size > 0 and all(len(sha) == 64 for _, sha in files.values())


# ---------------------------------------------------------------- reading


def page(lines: list[str]) -> np.ndarray:
    img = np.full((1000, 1400, 3), 245, np.uint8)
    for n, text in enumerate(lines):
        cv2.putText(img, text, (90, 130 + 90 * n), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (30, 30, 30), 3, cv2.LINE_AA)
    return img


LETTER = ["To the Deputy Commissioner", "I have worked here since 2016", "The advance was 50,000 rupees", "They keep our identity cards", "Please help my family"]


def read(img: np.ndarray, language="en") -> str:
    return engine.run(cv2.imencode(".jpg", img)[1].tobytes(), "image/jpeg", language).text


@pytest.mark.parametrize("turns", [0, 1, 3])
def test_a_photo_taken_sideways_is_turned(turns):
    text = read(np.ascontiguousarray(np.rot90(page(LETTER), turns)))
    assert all(x.replace(" ", "") in text.replace(" ", "") for x in LETTER), text


def test_a_bent_page_is_read_line_by_line():
    img = page(LETTER)
    y, x = np.mgrid[0:1000, 0:1400].astype(np.float32)
    text = read(cv2.remap(img, x, y + 26 * np.sin(x / 1400 * np.pi * 1.4), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    assert sum(w in text for w in " ".join(LETTER).split()) >= 22, text


def test_printed_sindhi_and_urdu_words_are_read():
    for name, language, words in (("farm_ledger_ur", "ur", ("پیشگی", "تاریخ", "رقم")), ("farm_ledger_sd", "sd", ("پيشگي", "رقم", "باقي"))):
        text = engine.run((BACKEND_DIR / "demo_data" / f"{name}.png").read_bytes(), "image/png", language).text
        assert all(w in text for w in words), text


# ---------------------------------------------------------------- small things that must stay right


def test_windows_files_never_wait_for_an_answer_nobody_sees():
    start = (ROOT / "start_windows.bat").read_bytes()
    assert start.count(b"\n") == start.count(b"\r\n")
    assert b"app.seed <nul" in start and b"requirements.lock.txt" in start and b"get_voice_model missing" in start


def test_missing_check_used_by_the_start_file():
    done = subprocess.run([sys.executable, "-m", "app.get_voice_model", "missing"], cwd=BACKEND_DIR, capture_output=True)
    assert done.returncode in (0, 1)


def test_letter_to_an_organisation_has_an_address_and_no_case_details(client, staff):
    h = staff("supervisor")
    e = next(x for x in client.get("/api/directory", headers=h).json()["items"] if x["email"] and not x["is_example"])
    r = client.get(f"/api/directory/{e['id']}/letter", headers=h).json()
    assert r["to"] == e["email"] and r["subject"] and len(r["body"]) < 1900 and "C26-" not in r["body"]
    code = (ROOT / "frontend" / "src" / "ui" / "Directory.tsx").read_text(encoding="utf-8")
    assert "https://mail.google.com/mail/?view=cm" in code and "mailto:" in code



def test_public_link_lets_the_browser_write_down_the_voice(client, monkeypatch):
    """On Vercel the speech models do not fit. The browser sends its words with the recording; the recording stays the original."""
    from app.config import get_settings
    assert client.get("/api/public/info").json()["voice_in_browser"] is False
    monkeypatch.setattr(get_settings(), "voice_in_browser", True)
    assert client.get("/api/public/info").json()["voice_in_browser"] is True
    token = client.post("/api/intake/sessions", json={"language": "ur"}).json()["token"]
    head = {"Authorization": f"Bearer {token}"}
    sound = b"\x1a\x45\xdf\xa3" + b"\x00" * 64
    r = client.post("/api/intake/voice", files={"file": ("voice", sound, "audio/webm")}, data={"heard": " مالک نے پچاس ہزار دیے "}, headers=head)
    assert r.status_code == 200 and r.json()["transcript"] == "مالک نے پچاس ہزار دیے" and "Browser" in r.json()["method"]
    assert client.post("/api/intake/voice", files={"file": ("voice", sound, "audio/webm")}, headers=head).json()["transcript"] is None
    box = lambda text, want: client.post("/api/speech/field", json={"text": text, "want": want}, headers=head).json()["value"]  # noqa: E731
    assert box("پچاس ہزار", "amount") == "50000" and box("2,00,000", "amount") == "200000" and box("zero three zero zero 1234567", "digits") is not None
    assert box("مجھے نہیں پتا", "amount") is None
