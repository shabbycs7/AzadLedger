"""Azad Ledger Agent on Vercel. The same backend as on the computer, without the large voice and translation models."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
url = os.environ.get("DATABASE_URL", "").replace("postgres://", "postgresql://", 1).replace("-pooler.", ".", 1)
os.environ["DATABASE_URL"] = url.replace("postgresql://", "postgresql+psycopg://", 1)
os.environ.update(APP_ENV="development", DEMO_MODE="true", OPEN_DASHBOARDS="true", SHARE_HOST="*", COOKIE_SECURE="true", FILES_IN_DB="true", STORAGE_DIR="/tmp/storage",
                  STT_PROVIDER="off", VOICE_IN_BROWSER="true", TRANSLATE_PROVIDER="off", LLM_PROVIDER="mock", MONITORING_INTERVAL_MINUTES="0", CORS_ORIGINS="", BEHIND_PROXY="true")

import asyncio  # noqa: E402

import psycopg  # noqa: E402
from starlette.responses import Response  # noqa: E402

from sqlalchemy import text  # noqa: E402

from app import owner, relabel, upgrade  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import safety  # noqa: E402

_ready = False
_lock = asyncio.Lock()


def _prepare() -> None:
    """The first visit fills an empty database with the law library, the NGO directory and the invented cases."""
    with psycopg.connect(url, autocommit=False) as c:
        c.execute("SELECT pg_advisory_xact_lock(20261225)")
        if c.execute("SELECT to_regclass('public.file_store')").fetchone()[0] is None:
            c.execute((HERE / "start.sql").read_bytes())
    _bring_up_to_date()
    owner.ensure()


# Until this version every visitor could act as an administrator. Accounts and directory entries made in that time cannot be trusted,
# so they are switched off or hidden. No case is touched. Everything typed in before now is shown to the signed-in owner only.
CLEAN_UP = (
    "UPDATE users SET is_active = false, token_version = token_version + 1 WHERE NOT is_synthetic",
    "UPDATE users SET visitor_key = 'before' WHERE is_synthetic AND id IN (SELECT user_id FROM lawyer_applications WHERE NOT is_synthetic AND user_id IS NOT NULL)",
    "UPDATE users SET is_active = true WHERE is_synthetic AND visitor_key IS NULL",
    "UPDATE directory_entries SET visitor_key = 'before' WHERE seed_key IS NULL AND NOT is_synthetic",
)


def _bring_up_to_date() -> None:
    """Runs once after an update: new columns, new tables, and everything that was still readable is encrypted."""
    with engine.begin() as c:
        c.execute(text("SELECT pg_advisory_xact_lock(20261226)"))
        if upgrade.done(c):
            return
        first, plain = not upgrade.private_link_ready(c), upgrade.location_ready(c)
        upgrade.run(c)
        for step in CLEAN_UP if first else ():
            c.execute(text(step))
        if not plain:
            relabel.run(c)
    with SessionLocal() as db:
        safety.example(db)
        db.commit()


class Prepare:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        global _ready
        if scope["type"] == "http" and not _ready:
            async with _lock:
                if not _ready:
                    await asyncio.to_thread(_prepare)
                    _ready = True
        await self.inner(scope, receive, send)


app.add_middleware(Prepare)
_answer = Response.__call__


async def _work_first(self, scope, receive, send):
    """Vercel may pause the program as soon as the answer is sent, so the agents finish their work before it."""
    work, self.background = self.background, None
    if work:
        await work()
    await _answer(self, scope, receive, send)


Response.__call__ = _work_first
