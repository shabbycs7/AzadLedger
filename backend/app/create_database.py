"""Make the database for a first-time user, so nobody has to type SQL:  python -m app.create_database

If the database already answers, nothing is changed. Otherwise it asks for the password chosen when PostgreSQL was installed.
"""
import getpass
import os
import sys

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from .config import get_settings


def reachable(url) -> str | None:
    try:
        psycopg.connect(host=url.host, port=url.port or 5432, user=url.username, password=url.password, dbname=url.database, connect_timeout=5).close()
        return None
    except psycopg.OperationalError as exc:
        return str(exc)


def main() -> int:
    url = make_url(get_settings().database_url)
    problem = reachable(url)
    if problem is None:
        print("The database is ready.")
        return 0
    if "refused" in problem or "timeout" in problem or "could not connect" in problem.lower() and "password" not in problem:
        print(f"PostgreSQL is not running on this computer (port {url.port or 5432}).\nInstall it from https://www.postgresql.org/download/windows/ or start its service, then run this again.")
        return 1
    print("The database does not exist yet. It will be created now.")
    for attempt in range(3):
        secret = os.environ.get("POSTGRES_ADMIN_PASSWORD") or getpass.getpass('Type the password you chose for "postgres" when you installed PostgreSQL (it stays hidden while you type): ')
        try:
            admin = psycopg.connect(host=url.host, port=url.port or 5432, user="postgres", password=secret, dbname="postgres", autocommit=True, connect_timeout=5)
            break
        except psycopg.OperationalError:
            print("That password was not accepted. Please try again.")
            if os.environ.get("POSTGRES_ADMIN_PASSWORD") or attempt == 2:
                return 1
    with admin:
        role = sql.Identifier(url.username)
        exists = admin.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (url.username,)).fetchone()
        admin.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(sql.SQL("ALTER" if exists else "CREATE"), role, sql.Literal(url.password)))
        for name in (url.database, f"{url.database}_test"):  # the second one is only for the automatic tests
            if not admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
                admin.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(name), role))
    problem = reachable(url)
    print("The database is ready." if problem is None else f"Something is still wrong: {problem}")
    return 0 if problem is None else 1


if __name__ == "__main__":
    sys.exit(main())
