"""Protection against attacks: shared limits, detection, automatic blocks and the emergency lock.

A block never closes the ways to ask for help. Many families share one mobile address, so an attacker on the same network must not be able
to silence them: a new complaint, a safety alert and the help pages stay open for everybody, always."""
import hashlib
import hmac
import logging
import re
import threading
import time
from datetime import timedelta
from urllib.parse import unquote_plus

from fastapi import HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .clock import now
from .config import get_settings
from .db import SessionLocal
from .models import BlockedSource, RateHit, SecurityEvent, SystemSetting

log = logging.getLogger("azad_ledger.guard")
POINTS = {"BAD_PASSWORD": 2, "BAD_CODE": 2, "ATTACK_TEXT": 10, "GUESSED_ADDRESS": 1, "TOO_FAST": 3, "FORGED_SESSION": 5}
NAMES = {"BAD_PASSWORD": "Wrong staff password", "BAD_CODE": "Wrong case number or secret code", "ATTACK_TEXT": "Attack text in the address", "GUESSED_ADDRESS": "Tried to open something that is not theirs", "TOO_FAST": "Too many requests", "FORGED_SESSION": "False sign-in ticket"}
WATCH_MINUTES, BLOCK_AT, BLOCK_MINUTES = 10, 20, 30
LOCK_AFTER_BLOCKS, LOCK_AFTER_PASSWORDS = 5, 40  # a wide attack locks the real entries by itself
LOCK = "emergency_lock"
ALWAYS_OPEN = ("/api/public", "/api/intake", "/api/safety/alert", "/api/speech", "/api/worker/case", "/api/worker/safe", "/api/worker/check-in", "/api/health", "/api/lawyers/form")
ATTACK = re.compile(r"\.\./|\.\.\\|<\s*script|javascript:|\bunion\b.{0,20}\bselect\b|\bor\b\s+['\"]?1['\"]?\s*=\s*['\"]?1|;\s*drop\s+table|pg_sleep|information_schema|/etc/passwd|\.env\b|\.git/|wp-(admin|login|content)|phpmyadmin|\$\{jndi|\x00", re.I)
CLOSED = "Closed for safety"

enabled = True  # the tests of other parts switch it off
_seen: dict[str, tuple[float, bool]] = {}
_lock_seen: tuple[float, dict] | None = None
_guard = threading.Lock()


def always_open(path: str) -> bool:
    return any(path == x or path.startswith(x + "/") for x in ALWAYS_OPEN)


def address(request: Request) -> str:
    if get_settings().behind_proxy:  # Vercel replaces anything the visitor wrote here
        for h in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for"):
            if v := request.headers.get(h):
                return v.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def watching(request: Request) -> bool:
    """The owner's own computer is not watched: everybody there has the same address, and it would shut out the owner."""
    return enabled and not address(request).startswith(("127.", "::1", "localhost"))


def source(request: Request) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"address:{address(request)}".encode(), hashlib.sha256).hexdigest()[:40]


def attack_text(request: Request) -> bool:
    raw = f"{request.url.path}?{request.url.query}"[:4000]
    return bool(ATTACK.search(unquote_plus(raw)) or ATTACK.search(unquote_plus(unquote_plus(raw))))


# ------------------------------------------------------------------ blocks


def blocked(src: str) -> bool:
    t = time.monotonic()
    if (hit := _seen.get(src)) and t - hit[0] < 15:
        return hit[1]
    with SessionLocal() as db:
        out = db.scalar(select(BlockedSource.until).where(BlockedSource.source == src, BlockedSource.until > now())) is not None
    with _guard:
        if len(_seen) > 20_000:
            _seen.clear()
        _seen[src] = (t, out)
    return out


def note(request: Request, kind: str) -> None:
    """Writes down a sign of an attack. Enough of them from one address in ten minutes, and that address is shut out for half an hour."""
    if not watching(request):
        return
    src = source(request)
    try:
        with SessionLocal() as db:
            db.add(SecurityEvent(kind=kind, source=src, points=POINTS[kind]))
            db.flush()
            since = now() - timedelta(minutes=WATCH_MINUTES)
            if (db.scalar(select(func.sum(SecurityEvent.points)).where(SecurityEvent.source == src, SecurityEvent.at > since)) or 0) >= BLOCK_AT:
                until = now() + timedelta(minutes=BLOCK_MINUTES)
                db.execute(insert(BlockedSource).values(source=src, until=until, since=now()).on_conflict_do_update(index_elements=["source"], set_={"until": until}))
                _seen[src] = (time.monotonic(), True)
                log.warning("an address was blocked for %s minutes", BLOCK_MINUTES)
                db.flush()
            wide = db.scalar(select(func.count()).select_from(BlockedSource).where(BlockedSource.since > since)) or 0
            guesses = db.scalar(select(func.count()).select_from(SecurityEvent).where(SecurityEvent.kind == "BAD_PASSWORD", SecurityEvent.at > since)) or 0
            if (wide >= LOCK_AFTER_BLOCKS or guesses >= LOCK_AFTER_PASSWORDS) and not lock_state(db)["on"]:
                set_lock(db, True, "Automatic", "Many addresses attacked at the same time." if wide >= LOCK_AFTER_BLOCKS else "Very many wrong passwords in a few minutes.")
            db.commit()
    except Exception:  # watching must never break the app
        log.exception("a security event could not be saved")


# ------------------------------------------------------------------ limits that every copy of the program shares


def shared_limit(name: str, key: str, limit: int, window_s: int) -> None:
    window = int(time.time()) // window_s
    k = f"{name}:{hashlib.sha256(key.encode()).hexdigest()[:40]}"
    try:
        with SessionLocal() as db:
            hits = db.execute(insert(RateHit).values(key=k, window=window, hits=1).on_conflict_do_update(index_elements=["key", "window"], set_={"hits": RateHit.hits + 1}).returning(RateHit.hits)).scalar()
            if hits == 1:
                db.execute(text("DELETE FROM rate_hits WHERE key = :k AND \"window\" < :w"), {"k": k, "w": window})
            db.commit()
    except Exception:
        log.exception("the shared limit could not be counted")
        return
    if hits > limit:
        raise HTTPException(429, "Too many attempts. Please wait a few minutes and try again.", headers={"Retry-After": str(window_s)})


# ------------------------------------------------------------------ emergency lock


def lock_state(db: Session | None = None) -> dict:
    global _lock_seen
    if db is None and _lock_seen and time.monotonic() - _lock_seen[0] < 5:
        return _lock_seen[1]
    if db is None:
        with SessionLocal() as own:
            return lock_state(own)
    row = db.get(SystemSetting, LOCK, populate_existing=True)
    out = {"on": False, "since": None, "by": None, "reason": None, **(row.value if row else {})}
    _lock_seen = (time.monotonic(), out)
    return out


def set_lock(db: Session, on: bool, by: str, reason: str) -> None:
    global _lock_seen
    v = {"on": on, "since": now().isoformat(), "by": by, "reason": reason}
    row = db.get(SystemSetting, LOCK)
    if row:
        row.value = v
    else:
        db.add(SystemSetting(key=LOCK, value=v, description="Closes every real entry for everybody until the owner opens it again."))
    db.flush()
    _lock_seen = None


def closed_while_locked() -> None:
    if lock_state()["on"]:
        raise HTTPException(423, "Closed for a short time for safety. Your complaint is safe. You can still ask for help and send a safety alert.")
