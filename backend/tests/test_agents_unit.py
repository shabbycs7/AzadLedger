"""Pure rules: no database, no network."""
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app import enums
from app.agents.claims import Src, propose
from app.agents.debt import Row, analyse
from app.agents.employment import build_clues, combine
from app.agents.evidence import find_issues, parse_ledger
from app.agents.monitoring import LEVEL_1, LEVEL_2
from app.agents.priority import assess
from app.enums import ClaimStatus, PriorityLevel, SourceRelation, TxnKind
from app.legal.import_official import split_sections
from app.llm.client import invented_numbers, redact
from app.services import textnorm as tn
from app.services.core import DEFAULT_SETTINGS

D, R, K = Decimal, SourceRelation, TxnKind
W = DEFAULT_SETTINGS["priority_weights"][0]


@pytest.mark.parametrize("text,value", [
    ("50,000", 50000), ("1,50,000", 150000), ("۵۰ ہزار", 50000), ("پچاس ہزار روپے", 50000), ("ڈیڑھ لاکھ", 150000), ("پنجاهه هزار", 50000), ("ٽيهه هزار", 30000), ("پنځوس زره", 50000), ("pachas hazar", 50000), ("2 lakh", 200000),
    ("1 lakh 20 hazar", 120000), ("five thousand two hundred", 5200), ("٣ لک", 300000)])
def test_amounts_in_every_language(text, value):
    assert tn.parse_amount(text) == value


@pytest.mark.parametrize("text", ["I don't know", "50 or 60 thousand", "معلوم نہیں", ""])
def test_unclear_amounts_are_not_guessed(text):
    assert tn.parse_amount(text) is None


def test_years_and_ages_are_not_read_as_money():
    assert tn.find_amounts("I took Rs 50,000 in 2015 with my two children. I am 40.") == [50000]


def test_impossible_date_is_flagged_not_fixed():
    assert tn.parse_date("31/02/2020") == (None, "UNREADABLE")


def test_month_does_not_become_a_day():
    assert tn.parse_date("مارچ 2015")[1] == "MONTH"


# ---- employment


def test_timeline_combines_clues_into_a_range():
    low, high, ok = combine(build_clues(dict(start_year=2014, start_age=20, current_age=33, start_vs_marriage="AFTER", marriage_years_ago=14, start_vs_flood="AFTER"), 2026), 2026)
    assert (low, high, ok) == (2013, 2015, True)


def test_clashing_clues_widen_the_range_and_are_flagged():
    low, high, ok = combine(build_clues(dict(start_year=2020, start_vs_flood="BEFORE"), 2026), 2026)
    assert not ok and low <= 2010 and high >= 2019


def test_no_memory_gives_no_date():
    assert combine([], 2026) == (None, None, True)


# ---- claims


@pytest.mark.parametrize("sources,expected", [
    ([], ClaimStatus.UNVERIFIED), ([Src(R.ORIGIN, False, False)], ClaimStatus.UNVERIFIED), ([Src(R.SUPPORTS, True, False)], ClaimStatus.PARTIALLY_SUPPORTED), ([Src(R.SUPPORTS, False, True)], ClaimStatus.PARTIALLY_SUPPORTED),
    ([Src(R.SUPPORTS, True, True)], ClaimStatus.SUPPORTED), ([Src(R.CONTRADICTS, True, True)], ClaimStatus.CONFLICTING), ([Src(R.SUPPORTS, True, True), Src(R.CONTRADICTS, True, True)], ClaimStatus.CONFLICTING)])
def test_claim_rules(sources, expected):
    assert propose(sources)[0] == expected


def test_software_never_proposes_disproved():
    from itertools import product

    options = [Src(r, i, c) for r in R for i in (True, False) for c in (True, False)]
    results = {propose(list(combo))[0] for n in (1, 2) for combo in product(options, repeat=n)}
    assert ClaimStatus.DISPROVED not in results


def test_exact_claim_statuses():
    assert {s.value for s in ClaimStatus} == {"SUPPORTED", "PARTIALLY_SUPPORTED", "UNVERIFIED", "CONFLICTING", "DISPROVED"}


# ---- debt


def rows(*items):
    return [Row(k, D(a), d, "x", True, "DOC", i) for i, (k, a, d) in enumerate(items)]


def test_debt_arithmetic_is_exact():
    r, disc = analyse(rows((K.ADVANCE, "50000", date(2018, 1, 1)), (K.INTEREST_OR_CHARGE, "1250.50", date(2018, 2, 1)), (K.REPAYMENT, "4000", date(2018, 3, 1)), (K.DEDUCTION, "6000.25", date(2018, 4, 1))), D(50000), None, [])
    assert r["calculated"]["balance_all_rows"] == D("41250.25")


def test_wrong_written_balance_is_reported_neutrally():
    r, disc = analyse(rows((K.ADVANCE, "50000", date(2018, 1, 1)), (K.STATED_BALANCE, "80000", date(2018, 1, 2))), D(50000), D(80000), [])
    texts = " ".join(d["text"] for d in disc).lower()
    assert "difference: rs. 30,000" in texts
    assert not re.search(r"fraud|fake|false|invalid|illegal|cheat", texts + r["notice"].lower())


def test_repeated_gap_is_reported_once():
    _, disc = analyse(rows((K.ADVANCE, "100", date(2020, 1, 1)), (K.STATED_BALANCE, "150", date(2020, 1, 1)), (K.ADVANCE, "10", date(2020, 2, 1)), (K.STATED_BALANCE, "160", date(2020, 2, 1))), None, None, [])
    assert len([d for d in disc if d["type"] == "BALANCE_DOES_NOT_ADD_UP"]) == 1


def test_no_records_is_not_held_against_the_worker():
    r, _ = analyse([], D(50000), None, [])
    assert r["calculated"]["balance_all_rows"] is None and "does not weaken" in r["missing"][0]


def test_wage_shortfall():
    r, _ = analyse([], None, None, [dict(rate=D(700), unit="DAY", units=D(26), paid=D(10000), source="WORKER_REPORTED")])
    assert r["wages"][0]["shortfall"] == D(8200)


# ---- evidence


def test_ledger_parsing_reads_amount_and_balance_columns():
    p = parse_ledger("Date Description Amount Balance\n12/03/2018 Advance 50,000 50,000\n10/06/2018 Deduction 6,000 44,000\nPage 1 of 3", date(2026, 1, 1))
    assert [(r["kind"], r["amount"]) for r in p["rows"]] == [("ADVANCE", "50000"), ("STATED_BALANCE", "50000"), ("DEDUCTION", "6000"), ("STATED_BALANCE", "44000")]
    assert (p["page"], p["total_pages"]) == (1, 3)


def test_likely_misreading_is_flagged():
    p = parse_ledger("تاریخ تفصیل رقم بقایا\n05/01/2016 پیشگی 40,000 40", date(2026, 1, 1))
    assert any(i.code == "BALANCE" for i in find_issues(p, 94))


# ---- priority


def test_debt_alone_never_raises_priority():
    base = dict(can_leave="YES", threats="NO")
    small, huge = (assess({**base, "balance_claimed": b}, danger=False, years=1, weights=W) for b in ("1000", "9000000"))
    assert small["level"] == huge["level"] == PriorityLevel.ROUTINE


def test_danger_is_critical_whatever_the_score():
    r = assess({}, danger=True, years=0, weights=W)
    assert r["level"] == PriorityLevel.CRITICAL and r["urgent"] and r["score"] < 70


def test_weights_match_the_brief_and_every_factor_is_explained():
    assert W == {"safety": 25, "duration": 20, "vulnerability": 20, "severity": 15, "debt": 10, "intervention": 10}
    assert all(f["reasons"] for f in assess({}, danger=False, years=None, weights=W)["factors"])


# ---- escalation options


def test_high_court_is_never_automatic():
    assert not any("HIGH_COURT" in x["code"] for x in LEVEL_1)
    hc = next(x for x in LEVEL_2 if x["code"] == "HIGH_COURT_REVIEW")
    assert hc["automatic"] is False and "Qualified lawyer" in hc["who_decides"] and "consent" in hc["who_decides"]
    assert [x["code"] for x in LEVEL_2].index("HIGH_COURT_REVIEW") > 1
    assert next(x for x in LEVEL_2 if x["code"] == "GOVERNMENT_REPRESENTATION")["automatic"] is False


# ---- safeguards in the code base


def test_no_truthfulness_score_exists_anywhere():
    root = Path(__file__).resolve().parent.parent / "app"
    for f in (root / "models.py", root / "serialize.py", root / "enums.py", root / "routers" / "cases.py"):
        assert not re.search(r"(truth\w*|credib\w*|honest\w*|lie\w*|deception)_?(score|rating|level|probability)", f.read_text(encoding="utf-8"), re.I), f.name


def test_private_details_are_removed_before_any_ai_call():
    out = redact("Bashir 0300 1234567 CNIC 41301-1234567-1", ["Bashir"])
    assert "Bashir" not in out and "1234567" not in out


def test_invented_numbers_are_detected():
    assert invented_numbers("advance 50,000", "advance of 50000 in 2016") == {"2016"}


def test_official_text_importer_splits_sections():
    text = "CONTENTS\n4. Abolition.\n5. Void.\n\n4. (1) First real body of section four that is long enough.\n(2) Second part.\n5. Any custom shall have no effect in this synthetic text.\n6. Next section body here."
    s = split_sections(text)
    assert s["4"].startswith("4. (1) First real body") and "(2) Second part" in s["4"] and "custom" not in s["4"]


def test_all_required_legal_statuses_exist():
    assert {s.value for s in enums.ReferralStatus} == set("NEW_REFERRAL AWAITING_LAWYER_ACKNOWLEDGEMENT UNDER_LEGAL_REVIEW ADDITIONAL_INFORMATION_REQUIRED DRAFTING_IN_PROGRESS READY_FOR_HUMAN_APPROVAL SUBMITTED_TO_COMPETENT_AUTHORITY "
                                                          "FOLLOW_UP_REQUIRED OVERDUE ESCALATION_RECOMMENDED REASSIGNED COURT_PROCEEDINGS RESOLVED CLOSED".split())
