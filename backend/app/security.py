"""Passwords, tokens, CSRF defence and rate limiting."""
import hashlib
import ipaddress
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .clock import now
from .config import get_settings
from .db import get_db
from .models import Case, Role, User

_ph = PasswordHasher()
_DUMMY_HASH = _ph.hash("not-a-real-password")
COOKIE = "al_session"
WORKING_AS = "al_working_as"
DEFAULT_ROLE = "NGO_SUPERVISOR"
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L: easier to read aloud and copy


def hash_password(raw: str) -> str:
    return _ph.hash(raw)


def verify_password(raw: str, hashed: str | None) -> bool:
    try:
        ok = _ph.verify(hashed or _DUMMY_HASH, raw)
        return ok and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


def random_code(length: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def make_token(kind: str, subject: str, minutes: int, **claims) -> str:
    issued = now()
    return jwt.encode({"sub": subject, "kind": kind, "iat": issued, "exp": issued + timedelta(minutes=minutes),
                       "jti": uuid.uuid4().hex, **claims}, get_settings().secret_key, algorithm="HS256")


def read_token(token: str, kind: str) -> dict:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Your session has ended. Please sign in again.") from exc
    if data.get("kind") != kind:
        raise HTTPException(401, "This sign-in does not work here.")
    return data


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def open_here(request: Request) -> bool:
    """Dashboards without a password, for demonstrations. Works only for a browser on this same computer: both the network address and the
    address typed in the browser must be local, so other devices and other websites cannot use it. The one exception is the link made by app.share_online."""
    s = get_settings()
    if not s.open_dashboards or not s.demo_mode or s.is_production:
        return False
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
    if s.share_host and host == s.share_host.lower():  # the owner chose to share the demonstration through this one link
        return True
    try:
        near = any(ipaddress.ip_address(request.client.host) in ipaddress.ip_network(n.strip()) for n in s.open_dashboards_network.split(",")) if request.client else False
    except ValueError:
        near = False
    return near and host in ("localhost", "127.0.0.1", "::1")


def demo_person(db: Session, chosen: str | None) -> User | None:
    """The invented staff member whose view is shown. Real accounts can never be used this way."""
    people = select(User).join(Role, User.role_id == Role.id).where(User.is_synthetic, User.is_active, User.deleted_at.is_(None))
    if chosen:
        try:
            if u := db.scalar(people.where(User.id == uuid.UUID(chosen))):
                return u
        except ValueError:
            pass
    return db.scalar(people.where(Role.code == DEFAULT_ROLE).order_by(User.created_at).limit(1))


def current_user(request: Request, db: Session = Depends(get_db), al_session: str | None = Cookie(default=None), al_working_as: str | None = Cookie(default=None),
                 authorization: str | None = Header(default=None),
                 x_azad_ledger: str | None = Header(default=None)) -> User:
    bearer = _bearer(authorization)
    token = bearer or al_session
    if not bearer and open_here(request):  # the demonstration ignores old sign-in cookies
        if request.method not in ("GET", "HEAD", "OPTIONS") and x_azad_ledger != "1":
            raise HTTPException(403, "Missing request header.")
        if user := demo_person(db, al_working_as):
            return user
    if not token:
        raise HTTPException(401, "Please sign in.")
    # Cookie sessions must send a custom header on writes. Other sites cannot do that without CORS permission.
    if not bearer and request.method not in ("GET", "HEAD", "OPTIONS") and x_azad_ledger != "1":
        raise HTTPException(403, "Missing request header.")
    data = read_token(token, "staff")
    user = db.get(User, uuid.UUID(data["sub"]))
    if not user or not user.is_active or user.deleted_at or user.token_version != data.get("tv"):
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return user


def require(*codes: str):
    """Dependency: the user must hold at least one of the given permissions."""

    def dep(user: User = Depends(current_user)) -> User:
        if not any(user.can(c) for c in codes):
            raise HTTPException(403, "Your role does not allow this.")
        return user

    return dep


def current_worker_case(db: Session = Depends(get_db), authorization: str | None = Header(default=None)) -> Case:
    token = _bearer(authorization)
    if not token:
        raise HTTPException(401, "Enter your case number and secret code.")
    data = read_token(token, "worker")
    case = db.get(Case, uuid.UUID(data["sub"]))
    if not case or case.deleted_at:
        raise HTTPException(401, "Enter your case number and secret code.")
    return case


class RateLimiter:
    """Sliding-window limiter, in memory. For several server processes, move this to Redis."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self.enabled = True

    def check(self, key: str, limit: int, window_s: int) -> None:
        if not self.enabled:
            return
        t = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= t - window_s:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(429, "Too many attempts. Please wait a few minutes and try again.",
                                    headers={"Retry-After": str(int(window_s - (t - q[0])) + 1)})
            q.append(t)
            if len(self._hits) > 20_000:
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= t - 3600]:
                    del self._hits[k]


limiter = RateLimiter()


def rate_limit(name: str, limit: int, window_s: int):
    def dep(request: Request) -> None:
        ip = request.client.host if request.client else "unknown"
        limiter.check(f"{name}:{ip}", limit, window_s)

    return dep
