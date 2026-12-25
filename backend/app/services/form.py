"""The case form: which questions it shows, which must be answered, and what counts as a valid answer.

One short form instead of one question after another. Every other question of the old list is still understood, so older cases keep working.
Papers, a CNIC, a real name and an exact date are never required.
"""
import re
from datetime import date
from typing import Any

from . import textnorm as tn
from .questions import BY_KEY

PROBLEMS = ("can_leave", "threats", "documents_held", "wages_withheld", "children_work")  # one list to tick instead of five questions
FIELDS = ("danger_now", "story", "work_type", "district", *PROBLEMS, "family_size", "start_year", "current_age", "start_age", "start_vs_flood", "advance_taken", "advance_amount", "balance_claimed", "wage_amount", "wage_unit",
          "needs", "safe_contact", "phone", "name_choice", "name", "consent_legal", "consent_identity")
assert all(k in BY_KEY for k in FIELDS)
PHONE = re.compile(r"(?:92|0)\d{9,10}")
MOST = 50_000_000


def required(a: dict[str, Any]) -> list[str]:
    """Someone in danger only has to say where they are and how to reach them."""
    need = ["danger_now", "district", "safe_contact"] if a.get("danger_now") == "YES" else ["danger_now", "story", "work_type", "district", "problems", "advance_taken", "safe_contact", "consent_legal"]
    if a.get("safe_contact") in ("PHONE_CALL", "MESSAGE_ONLY"):
        need.append("phone")
    if a.get("wage_amount") and a.get("danger_now") != "YES":
        need.append("wage_unit")
    return need


def missing(a: dict[str, Any], *, recorded: bool, unsure: frozenset[str] = frozenset()) -> dict[str, str]:
    """Mandatory answers that are not there. A recording counts as the story. "I don't know" counts as an answer."""
    out = {}
    for k in required(a):
        there = any(a.get(p) for p in PROBLEMS) if k == "problems" else recorded or len((a.get("story") or "").strip()) >= 10 if k == "story" else bool(a.get(k)) or k in unsure
        if not there:
            out[k] = "SHORT" if k == "story" and (a.get("story") or "").strip() else "NEEDED"
    return out


def wrong(key: str, text: str, a: dict[str, Any], today: date) -> str | None:
    """Is this a sensible answer for this box? Returns what is wrong, or None."""
    kind = BY_KEY[key].kind
    if kind == "amount":
        v = tn.parse_amount(text)
        return "NUMBER" if v is None else "TOO_MUCH" if v > MOST else None
    if kind == "year":
        v = tn.parse_year(text)
        return "YEAR" if v is None or not 1940 <= v <= today.year else None
    if kind == "number":
        n = tn.parse_small_int(text)
        if n is None:
            return "NUMBER" if key == "family_size" else "AGE"
        if key == "family_size":
            return None if 1 <= n <= 200 else "NUMBER"
        if not 3 <= n <= 110:
            return "AGE"
        now_age = n if key == "current_age" else a.get("current_age")
        began = n if key == "start_age" else a.get("start_age")
        return "AGE_ORDER" if now_age and began and int(began) > int(now_age) else None
    if key == "phone":
        digits = re.sub(r"[^\d]", "", tn.ascii_digits(text))
        return None if PHONE.fullmatch(digits.removeprefix("00")) else "PHONE"
    return None
