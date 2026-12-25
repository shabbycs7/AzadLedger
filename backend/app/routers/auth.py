from datetime import timedelta

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..clock import now
from ..config import get_settings
from ..db import get_db
from ..models import Role, User
from ..security import COOKIE, WORKING_AS, current_user, demo_person, hash_password, limiter, make_token, open_here, rate_limit, verify_password

router = APIRouter(prefix="/api/auth", tags=["Sign in"])
MAX_FAILS, LOCK_MINUTES = 5, 15


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class NewPassword(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=12, max_length=200)


def me(u: User) -> dict:
    return {"id": str(u.id), "email": u.email, "name": u.full_name, "role": u.role.code.value, "role_name": u.role.name, "permissions": sorted(p.code for p in u.role.permissions),
            "organisation": u.organisation.name if u.organisation else None, "demo_mode": get_settings().demo_mode}


@router.post("/login", dependencies=[Depends(rate_limit("login", 20, 300))])
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    limiter.check(f"login-email:{body.email.lower()}", 10, 900)
    u = db.scalar(select(User).where(func.lower(User.email) == body.email.lower().strip(), User.deleted_at.is_(None)))
    locked = bool(u and u.locked_until and u.locked_until > now())
    ok = verify_password(body.password, u.password_hash if u and u.is_active and not locked else None)
    if not ok:
        if u and not locked:
            u.failed_logins += 1
            if u.failed_logins >= MAX_FAILS:
                u.locked_until, u.failed_logins = now() + timedelta(minutes=LOCK_MINUTES), 0
            audit.record(db, "auth.failed", entity=u)
            db.commit()
        raise HTTPException(401, "Email or password is not correct, or the account is locked for a few minutes.")
    u.failed_logins, u.locked_until, u.last_login_at = 0, None, now()
    audit.record(db, "auth.login", user=u, entity=u)
    db.commit()
    s = get_settings()
    token = make_token("staff", str(u.id), s.access_token_minutes, tv=u.token_version)
    response.set_cookie(COOKIE, token, max_age=s.access_token_minutes * 60, httponly=True, samesite="strict", secure=s.cookie_secure, path="/api")
    return {"user": me(u), "token": token if request.headers.get("x-return-token") == "1" else None}


@router.post("/logout")
def logout(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.token_version += 1  # ends every open session for this account
    audit.record(db, "auth.logout", user=user, entity=user)
    db.commit()
    response.delete_cookie(COOKIE, path="/api")
    return {"ok": True}


@router.get("/me")
def who(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """`people` is filled only when the dashboards are open: the invented staff whose view can be shown."""
    people = []
    if open_here(request):
        order = ["NGO_SUPERVISOR", "CASEWORKER", "INVESTIGATOR", "ADMIN", "LAWYER", "LEGAL_COORDINATOR"]
        rows = db.scalars(select(User).join(Role, User.role_id == Role.id).where(User.is_synthetic, User.is_active, User.deleted_at.is_(None)).order_by(User.created_at, User.email)).unique()
        people = sorted(({"id": str(u.id), "name": u.full_name, "role": u.role.code.value, "role_name": u.role.name} for u in rows), key=lambda p: order.index(p["role"]))
    return {**me(user), "people": people}


class WorkingAs(BaseModel):
    person: uuid.UUID


def demonstration(request: Request) -> None:
    if not open_here(request):
        raise HTTPException(401, "Please sign in.")
    if request.headers.get("x-azad-ledger") != "1":
        raise HTTPException(403, "Missing request header.")


@router.post("/working-as", dependencies=[Depends(demonstration)])
def working_as(body: WorkingAs, response: Response, db: Session = Depends(get_db)) -> dict:
    """Demonstration only: show the dashboards as another invented staff member."""
    u = demo_person(db, str(body.person))
    if not u or u.id != body.person:
        raise HTTPException(404, "This person was not found.")
    audit.record(db, "demo.working_as", user=u, entity=u)
    db.commit()
    response.set_cookie(WORKING_AS, str(u.id), max_age=30 * 86400, httponly=True, samesite="strict", path="/api")
    return me(u)


@router.post("/password")
def change_password(body: NewPassword, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "Your current password is not correct.")
    user.password_hash = hash_password(body.new)
    user.token_version += 1
    audit.record(db, "auth.password_changed", user=user, entity=user)
    db.commit()
    return {"ok": True, "message": "Password changed. Please sign in again."}


