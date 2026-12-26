"""A locked copy of everything, for the day after an attack.

Every line is encrypted with DATA_ENCRYPTION_KEY, so the file is useless to a thief. It is opened only with the same key (KEEP_PRIVATE.json).
Put it back into a new, empty database:   python -m app.backup restore FILE"""
import base64
import gzip
import json
import sys
from collections.abc import Iterator

from sqlalchemy import text
from sqlalchemy.engine import Connection

from . import storage
from .config import get_settings
from .crypto import decrypt_bytes, encrypt_bytes
from .db import engine
from .models import Base

ROWS, PIECE = 100, 1_400_000
SKIP = {"rate_hits", "blocked_sources"}


def tables() -> list[str]:
    return [t.name for t in Base.metadata.sorted_tables if t.name not in SKIP]


def plan(c: Connection) -> list[tuple[str, int]]:
    """What goes into which part. A part is small enough for one download from Vercel."""
    out = [(t, i) for t in tables() for i in range(0, c.execute(text(f"SELECT count(*) FROM {t}")).scalar() or 0, ROWS)]
    if get_settings().files_in_db:
        out += [(f"file:{k}", i) for k, n in c.execute(text("SELECT key, length(content) FROM file_store ORDER BY key")) for i in range(0, n, PIECE)]
    else:
        out += [(f"file:{k}", 0) for k in sorted(p.stem for p in get_settings().storage_dir.glob("*/*.enc"))]
    return out


def _lock(value: dict) -> str:
    return encrypt_bytes(gzip.compress(json.dumps(value, ensure_ascii=False, default=str).encode())).decode()


def part(c: Connection, name: str, offset: int) -> str:
    if name.startswith("file:"):
        key = name[5:]
        if get_settings().files_in_db:
            raw = c.execute(text("SELECT substring(content FROM :a FOR :n) FROM file_store WHERE key = :k"), {"a": offset + 1, "n": PIECE, "k": key}).scalar()
        else:
            raw = storage._path(key).read_bytes()
        return _lock({"file": key, "at": offset, "content": base64.b64encode(bytes(raw or b"")).decode()})
    order = ", ".join(f'"{x.name}"' for x in Base.metadata.tables[name].primary_key.columns)
    return _lock({"table": name, "rows": [r for r, in c.execute(text(f"SELECT to_jsonb(t) FROM {name} t ORDER BY {order} LIMIT {ROWS} OFFSET :o"), {"o": offset})]})


def everything(c: Connection) -> Iterator[str]:
    for name, offset in plan(c):
        yield part(c, name, offset)


def restore(c: Connection, lines: Iterator[str]) -> dict[str, int]:
    if c.execute(text("SELECT count(*) FROM cases")).scalar() or c.execute(text("SELECT count(*) FROM audit_logs")).scalar():
        raise SystemExit("This database is not empty. Restore only into a new one, so that nothing is mixed or lost.")
    for t in reversed(tables()):  # the roles and settings that a new database already has
        c.execute(text(f"DELETE FROM {t}"))
    done: dict[str, int] = {}
    for line in lines:
        if not line.strip():
            continue
        x = json.loads(gzip.decompress(decrypt_bytes(line.strip().encode())))
        if "file" in x:
            raw = base64.b64decode(x["content"])
            if get_settings().files_in_db:
                c.execute(text("INSERT INTO file_store (key, content) VALUES (:k, :c) ON CONFLICT (key) DO UPDATE SET content = file_store.content || excluded.content"), {"k": x["file"], "c": raw})
            else:
                p = storage._path(x["file"])
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
            done["files"] = done.get("files", 0) + (x["at"] == 0)
            continue
        t = x["table"]
        if t not in tables():
            continue
        rows = sorted(x["rows"], key=lambda r: r.get("copy_of") is not None)
        c.execute(text(f"INSERT INTO {t} OVERRIDING SYSTEM VALUE SELECT * FROM jsonb_populate_recordset(NULL::{t}, CAST(:r AS jsonb))"), {"r": json.dumps(rows, ensure_ascii=False)})
        done[t] = done.get(t, 0) + len(rows)
    for t in ("audit_logs", "security_events"):
        c.execute(text(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), GREATEST((SELECT max(id) FROM {t}), 1))"))
    return done


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("save", "restore"):
        raise SystemExit("python -m app.backup save FILE     or     python -m app.backup restore FILE")
    if sys.argv[1] == "save":
        with engine.connect() as conn, open(sys.argv[2], "w", encoding="ascii") as f:
            f.writelines(line + "\n" for line in everything(conn))
        print("Saved. Keep it together with a copy of your key, but not in the same place.")
    else:
        with engine.begin() as conn, open(sys.argv[2], encoding="ascii") as f:
            print("Restored:", restore(conn, f))
