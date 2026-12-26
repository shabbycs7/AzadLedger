"""The owner's own account. Its email and password come from KEEP_PRIVATE.json on the owner's computer, never from the code."""
import logging

from sqlalchemy import func, select

from .config import get_settings
from .db import SessionLocal
from .models import Role, SystemSetting, User
from .security import hash_password, verify_password

log = logging.getLogger("azad_ledger")
MARK = "owner_account"


def ensure() -> None:
    s = get_settings()
    if not s.owner_email or len(s.owner_password) < 8:
        return
    with SessionLocal() as db:
        mark = db.get(SystemSetting, MARK)
        u = db.scalar(select(User).where(func.lower(User.email) == s.owner_email.lower()))
        if u and mark and verify_password(s.owner_password, mark.value.get("from")):
            return  # nothing new; a password changed inside the app stays as it is
        if not u:
            u = User(email=s.owner_email.lower(), full_name="Owner", role_id=db.scalar(select(Role.id).where(Role.code == "ADMIN")), password_hash="-")
            db.add(u)
        for old in db.scalars(select(User).where(User.full_name == "Owner", User.is_synthetic.is_(False), User.is_active, func.lower(User.email) != s.owner_email.lower())).unique():
            old.is_active, old.token_version = False, old.token_version + 1  # the owner chose another email: the earlier login stops working at once
        u.password_hash, u.is_active, u.is_synthetic, u.failed_logins, u.locked_until = hash_password(s.owner_password), True, False, 0, None
        u.token_version = (u.token_version or 0) + 1
        value = {"from": hash_password(s.owner_password)}
        if mark:
            mark.value = value
        else:
            db.add(SystemSetting(key=MARK, value=value, description="Fingerprint of the owner's first password."))
        db.commit()
        log.info("the owner's account is ready")
