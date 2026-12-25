"""Create the first administrator on a real installation:  python -m app.create_admin"""
import getpass

from sqlalchemy import func, select

from .db import SessionLocal
from .models import Role, User
from .security import hash_password


def main() -> int:
    email = input("Email: ").strip().lower()
    name = input("Full name: ").strip()
    pw = getpass.getpass("Password (12 characters or more): ")
    if len(pw) < 12 or pw != getpass.getpass("Same password again: "):
        print("The passwords do not match or are too short.")
        return 1
    with SessionLocal() as db:
        if db.scalar(select(User).where(func.lower(User.email) == email)):
            print("That email already has an account.")
            return 1
        role = db.scalar(select(Role).where(Role.code == "ADMIN"))
        if not role:
            print("Run  python -m app.seed  first.")
            return 1
        db.add(User(email=email, full_name=name, role_id=role.id, password_hash=hash_password(pw)))
        db.commit()
    print("Administrator created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
