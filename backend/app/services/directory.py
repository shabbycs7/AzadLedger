"""Organisations, shelters, jobs and services: how far they are, and which ones fit a case and why."""
import math
from datetime import date
from typing import Any
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import directory_data as data
from ..enums import DirectoryKind, DirectoryStatus
from ..models import DirectoryEntry
from ..privacy import without_originals

K, ST = DirectoryKind, DirectoryStatus
KIND_NAME = {"NGO": "NGO", "LEGAL_AID": "Free legal aid", "SHELTER": "Shelter", "HUMAN_RIGHTS": "Human rights body", "HELPLINE": "Helpline", "GOVERNMENT_OFFICE": "Government office", "TRAINING": "Skills training", "JOB": "Job", "MONEY_SUPPORT": "Money support",
             "LOAN": "Interest-free loan", "IDENTITY": "Identity papers", "HEALTH": "Health care", "EDUCATION": "School"}


def place_of(e: DirectoryEntry) -> tuple[float, float] | None:
    if e.latitude is not None and e.longitude is not None:
        return float(e.latitude), float(e.longitude)
    return data.PLACES.get(e.district or "")


def km(a: tuple[float, float], b: tuple[float, float]) -> int:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return round(12742 * math.asin(math.sqrt(h)))


def distance(e: DirectoryEntry, district: str | None) -> int | None:
    here, there = data.PLACES.get(district or ""), place_of(e)
    if not here or not there:
        return None
    return 0 if e.district == district and e.latitude is None else km(here, there)


def serves(e: DirectoryEntry, district: str | None) -> bool:
    return not district or "ALL" in e.districts_served or district in e.districts_served or e.district == district


def view(e: DirectoryEntry, district: str | None = None, *, staff: bool = False) -> dict:
    out = {"id": str(e.id), "kind": e.kind.value, "kind_name": KIND_NAME[e.kind.value], "name": e.name, "office": e.office, "district": e.district, "taluka": e.taluka, "address": e.address, "districts_served": e.districts_served, "needs": e.needs,
           "about": e.about, "who_for": e.who_for, "conditions": e.conditions, "phones": e.phones, "email": e.email, "website": e.website, "hours": e.hours, "details": e.details, "source_url": e.source_url, "source_name": e.source_name,
           "checked_on": e.checked_on.isoformat() if e.checked_on else None, "caution": e.caution, "is_example": e.is_synthetic, "km": distance(e, district),
           "map_url": "https://www.google.com/maps/search/?api=1&query=" + quote(f"{e.latitude},{e.longitude}" if e.latitude is not None else f"{e.name}, {e.address}") if (e.latitude is not None or e.address) and not e.is_synthetic else None}
    if staff:
        out |= {"status": e.status.value, "is_public": e.is_public, "latitude": float(e.latitude) if e.latitude is not None else None, "longitude": float(e.longitude) if e.longitude is not None else None,
                "contacts": [{"id": str(c.id), "at": c.at.isoformat(), "channel": c.channel.value, "spoke_to": c.spoke_to, "outcome": c.outcome, "next_on": c.next_on.isoformat() if c.next_on else None, "by": c.by.full_name} for c in e.contacts]}
    return out


def find(db: Session, *, district: str | None = None, kinds: set[str] | None = None, need: str | None = None, q: str | None = None, public: bool = False) -> list[DirectoryEntry]:
    rows = [e for e in without_originals(db, list(db.scalars(select(DirectoryEntry).where(DirectoryEntry.deleted_at.is_(None))))) if serves(e, district)]
    if public:
        rows = [e for e in rows if e.is_public and not e.is_synthetic and e.status != ST.DO_NOT_USE]
    if kinds:
        rows = [e for e in rows if e.kind.value in kinds]
    if need:
        rows = [e for e in rows if need in e.needs]
    if q:
        w = q.lower().strip()
        rows = [e for e in rows if w in " ".join(filter(None, [e.name, e.office, e.district, e.address, e.about])).lower()]
    return sorted(rows, key=lambda e: ((d := distance(e, district)) is None, d or 0, e.name, e.office or ""))


# ------------------------------------------------------------------ recommendations

NEEDS = ("SHELTER", "HEALTHCARE", "CNIC", "BIRTH_CERTIFICATE", "EDUCATION", "FINANCIAL", "EMPLOYMENT", "LEGAL")
TITLES = {"SHELTER": "A safe place to live", "HEALTHCARE": "Health care", "CNIC": "National identity card", "BIRTH_CERTIFICATE": "Birth certificate", "EDUCATION": "School for the children", "FINANCIAL": "Money support", "EMPLOYMENT": "Jobs and skills", "LEGAL": "Legal help from outside"}
# Work people already know how to do, and steps from there. Ideas to talk about, not promises.
WORK_IDEAS = {
    "BRICK_KILN": ["Paving blocks, tiles or masonry: the same skill, usually paid by the day", "Loading or helper work with a building contractor, with pay agreed first", "A short course in plumbing, electrical work or welding"],
    "FARM": ["Farm work by the day or by the season, with a written agreement and no advance", "Livestock, poultry or vegetables on a small piece of land", "Tractor driving, solar pump repair or other rural trades after a course"],
    "FACTORY": ["The same kind of factory work with a registered employer, so that social security applies", "Machine operator or electrician course"],
    "HOUSE": ["House work with a written agreement, fixed hours and monthly pay", "Stitching, cooking or beauty work from home or in a women's centre"],
    "FISHING": ["Work on a boat with a clear share agreed before the season", "Net making, fish cleaning or cold storage work"],
}
ANY_WORK = ["Ask what each adult would like to do. Older children may join a training course instead of work."]
RULE = "No job is safe if it starts with an advance, if papers are kept by the employer, or if the family may not leave."


def needs_of(a: dict[str, Any], *, danger: bool) -> dict[str, str]:
    """Need -> the reason, in plain words. Only from what the worker said."""
    asked = set(a.get("needs") or [])
    out: dict[str, str] = {}
    if danger:
        out["SHELTER"] = "The worker reported danger."
    if a.get("can_leave") == "NO" and "SHELTER" not in out:
        out["SHELTER"] = "The family may need somewhere to stay when they leave."
    for n in NEEDS:
        if n in asked:
            out[n] = "The worker asked for this."
    if a.get("has_cnic") != "YES":
        out.setdefault("CNIC", "No CNIC yet. Most support and many jobs ask for one.")
    if a.get("has_cnic") == "NO":
        out.setdefault("BIRTH_CERTIFICATE", "It is usually needed for the first CNIC.")
    if a.get("children_work") == "YES":
        out.setdefault("EDUCATION", "Children are working now.")
    if a.get("wages_withheld") == "YES" or a.get("advance_taken") == "YES":
        out.setdefault("EMPLOYMENT", "Paid work without an advance is what keeps a family out of a new debt.")
    return dict(sorted(out.items(), key=lambda kv: NEEDS.index(kv[0])))


def score(e: DirectoryEntry, need: str, a: dict[str, Any], district: str | None, today: date) -> tuple[int, list[str], list[str]] | None:
    """Points only put the list in order. Every point has a reason that is shown, and warnings are shown too."""
    if need not in e.needs or not serves(e, district) or e.status == ST.DO_NOT_USE:
        return None
    pts, why, warn = 0, [], []
    d = distance(e, district)
    if d == 0:
        pts += 40
        why.append(f"In {district}")
    elif d is not None:
        pts += max(0, 30 - d // 15)
        why.append(f"About {d} km away" if "ALL" not in e.districts_served else f"About {d} km away, works in all districts")
    else:
        pts += 18
        why.append("Works everywhere")
    main = {"SHELTER": {K.SHELTER}, "EMPLOYMENT": {K.JOB, K.TRAINING}, "FINANCIAL": {K.MONEY_SUPPORT}, "CNIC": {K.IDENTITY}, "BIRTH_CERTIFICATE": {K.IDENTITY}, "EDUCATION": {K.EDUCATION}, "HEALTHCARE": {K.HEALTH}, "LEGAL": {K.LEGAL_AID, K.HUMAN_RIGHTS}}[need]
    if e.kind in main:
        pts += 45
    if e.status == ST.ACTIVE_PARTNER:
        pts += 15
        why.append("Works with us")
    elif e.status == ST.AGREED:
        pts += 8
        why.append("Has agreed to help")
    skills = e.details.get("skills") or []
    if skills and a.get("work_type") in skills:
        pts += 20
        why.append("Fits the work they know")
    elif skills:
        pts -= 15
    if e.details.get("no_advance"):
        why.append("No advance attached")
    age = a.get("current_age")
    lo, hi = e.details.get("age_from"), e.details.get("age_to")
    if lo and age and not lo <= int(age) <= hi:
        pts -= 25
        warn.append(f"For ages {lo} to {hi}. The worker is about {age}; another adult in the family may fit.")
    if e.details.get("needs_cnic") and a.get("has_cnic") != "YES":
        pts -= 12
        warn.append("Needs a CNIC first.")
    if last := e.details.get("last_day"):
        if last < today.isoformat():
            return None
        warn.append(f"Apply by {last}.")
    if e.kind == K.LOAN:
        pts -= 20
        warn.append("A loan must be paid back. Offer it only if the family asks.")
    if e.who_for:
        warn.append(f"For: {e.who_for}.")
    if e.is_synthetic:
        warn.append("Not confirmed yet. A person must check it first.")
    return pts, why, warn


def recommend(db: Session, a: dict[str, Any], district: str | None, *, danger: bool, today: date, per_need: int = 4) -> dict:
    rows = without_originals(db, list(db.scalars(select(DirectoryEntry).where(DirectoryEntry.deleted_at.is_(None)))))
    groups = []
    for need, reason in needs_of(a, danger=danger).items():
        got = [(s, e) for e in rows if (s := score(e, need, a, district, today))]
        got.sort(key=lambda x: (-x[0][0], x[1].name))
        got.sort(key=lambda x: x[1].is_synthetic)  # invented examples always come after real places
        seen: set[str] = set()
        items: list[dict] = []
        real = examples = 0
        for (pts, why, warn), e in got:  # one office per organisation: the closest
            if e.name in seen or (examples == 2 if e.is_synthetic else real == per_need):
                continue
            real, examples = real + (not e.is_synthetic), examples + e.is_synthetic
            seen.add(e.name)
            items.append({**view(e, district, staff=True), "why": why, "take_care": warn})
        groups.append({"need": need, "title": TITLES[need], "reason": reason, "items": items})
    return {"groups": groups, "work_ideas": [*WORK_IDEAS.get(a.get("work_type") or "", []), *ANY_WORK], "work_rule": RULE,
            "note": "Suggestions from the directory, put in order by distance and fit. Nobody has been contacted. A person must call first and confirm that the service is open and suits this family."}


def invitation(e: DirectoryEntry, sender: str) -> dict:
    """A letter for a person to read, change and send from their own email. The software sends nothing."""
    body = f"""Assalam-o-Alaikum,

I am writing from Azad Ledger Agent, a project that helps families in bonded labour in Sindh record their case and reach safe support.

We found {e.name} on {'your public page' if e.source_url and e.website and e.source_url.split('/')[2].replace('www.', '') in e.website else 'a public list of organisations'} and would like to ask if you can help families{f' in {e.district}' if e.district else ''}. We would like to know:

1. Which help you give now (for example shelter, legal advice, health care, training or jobs), and in which districts.
2. Who our caseworker should call, and at what times.
3. Whether we may list your organisation and this contact in our app for workers and caseworkers.

We would never send a family's name or place without their permission and yours. If you do not want to be listed, tell us and we will remove you.

Thank you for your work and your time.

{sender}
Azad Ledger Agent"""
    subject = "Can we refer families in bonded labour to you?"
    return {"to": e.email, "subject": subject, "body": body, "mailto": f"mailto:{e.email}?subject={quote(subject)}&body={quote(body)}" if e.email else None, "phones": e.phones}


def seed(db: Session, *, examples: bool) -> tuple[int, int]:
    """Adds what is missing. An entry that a person has already changed is left alone."""
    have = set(db.scalars(select(DirectoryEntry.seed_key).where(DirectoryEntry.seed_key.is_not(None))))
    real = [x for x in data.ENTRIES if x["seed_key"] not in have]
    fake = [x for x in data.EXAMPLES if x["seed_key"] not in have] if examples else []
    db.add_all(DirectoryEntry(**x) for x in [*real, *fake])
    db.flush()
    return len(real), len(fake)
