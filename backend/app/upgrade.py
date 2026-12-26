"""Brings a database to the version with privacy, attack protection and family safety. It can run any number of times.

Used by Alembic revision 0004 on a computer, and at the first visit after an update on Vercel. Nothing is deleted."""
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.schema import CreateIndex, CreateTable

from .crypto import LOCKED, EncryptedJSON, EncryptedText, encrypt_bytes
from .models import Base

NEW_TABLES = ("safety_alerts", "safety_steps", "safety_check_ins", "security_events", "blocked_sources", "rate_hits", "vigilance_committees", "government_letters")
NEW_COLUMNS = {
    "users": ["visitor_key VARCHAR(64)"], "cases": ["visitor_key VARCHAR(64)", "protected_at TIMESTAMP WITH TIME ZONE"], "lawyer_applications": ["visitor_key VARCHAR(64)"], "intake_sessions": ["visitor_key VARCHAR(64)"],
    "directory_entries": ["visitor_key VARCHAR(64)", "copy_of UUID CONSTRAINT fk_directory_entries_copy_of_directory_entries REFERENCES directory_entries (id) ON DELETE CASCADE"], "directory_contacts": ["visitor_key VARCHAR(64)"], "audit_logs": ["visitor_key VARCHAR(64)"],
    "safety_alerts": ["position TEXT", "voice_key VARCHAR(80)", "voice_mime VARCHAR(80)", "token_hash VARCHAR(64)"],
}


def locked_columns() -> list[tuple[str, str]]:
    return [(t.name, c.name) for t in Base.metadata.sorted_tables for c in t.columns if isinstance(c.type, EncryptedText | EncryptedJSON)]


def done(c: Connection) -> bool:
    """Is everything from revision 0006 there already?"""
    return c.execute(text("SELECT to_regclass('public.government_letters')")).scalar() is not None


def location_ready(c: Connection) -> bool:
    """Was revision 0005 (location of a threatened family, plain words) there already?"""
    return c.execute(text("SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'safety_alerts' AND column_name = 'token_hash'")).scalar() is not None


def private_link_ready(c: Connection) -> bool:
    return c.execute(text("SELECT to_regclass('public.rate_hits')")).scalar() is not None


def lock_old_rows(c: Connection) -> int:
    """Encrypts everything that was still readable in the database."""
    n = 0
    for table, col in locked_columns():
        rows = c.execute(text(f'SELECT id, "{col}" FROM {table} WHERE "{col}" IS NOT NULL AND "{col}" NOT LIKE :p'), {"p": LOCKED + "%"}).all()
        if rows:
            c.execute(text(f'UPDATE {table} SET "{col}" = :v WHERE id = :i'), [{"i": i, "v": encrypt_bytes(v.encode("utf-8")).decode("ascii")} for i, v in rows])
            n += len(rows)
    return n


def run(c: Connection) -> int:
    for name in NEW_TABLES:
        t = Base.metadata.tables[name]
        c.execute(CreateTable(t, if_not_exists=True))
    for table, cols in NEW_COLUMNS.items():
        for col in cols:
            c.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col}"))
        for name in {"directory_entries": ("visitor_key", "copy_of"), "safety_alerts": ("visitor_key", "token_hash")}.get(table, ("visitor_key",)):
            c.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_{name} ON {table} ({name})"))
    types = {(t, k): v for t, k, v in c.execute(text("SELECT table_name, column_name, data_type FROM information_schema.columns WHERE table_schema = 'public'"))}
    for table, col in locked_columns():
        if table not in NEW_TABLES and types.get((table, col)) not in (None, "text"):
            c.execute(text(f'ALTER TABLE {table} ALTER COLUMN "{col}" DROP DEFAULT, ALTER COLUMN "{col}" TYPE TEXT USING "{col}"::text'))
    for name in NEW_TABLES:
        for ix in Base.metadata.tables[name].indexes:
            c.execute(CreateIndex(ix, if_not_exists=True))
    return lock_old_rows(c)
