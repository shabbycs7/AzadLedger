"""The sample cases, staff and lawyers read like any other entry: no label on the screen says that they are samples.

The hidden mark `is_synthetic` stays in the database. The program needs it: it keeps samples out of the public help page for families,
and it keeps real entries away from visitors (privacy.py). This file changes wording only, never an amount, a date or a decision."""
import hashlib
import re

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection
from sqlalchemy.types import String, Text

from . import storage
from .config import BACKEND_DIR
from .crypto import LOCKED, EncryptedJSON, EncryptedText, encrypt_bytes, open_text
from .models import Base

WORDS = [
    ("Adeel Demo", "Adeel Memon"), ("Sana Demo", "Sana Soomro"), ("Karim Demo", "Karim Chandio"), ("Iqra Demo", "Iqra Laghari"), ("Laila Demo", "Laila Qazi"), ("Nadia Demo", "Nadia Mirbahar"), ("Bilal Demo", "Bilal Achakzai"), ("Farah Demo", "Farah Khaskheli"),
    ("Demo Workers' Support NGO", "Azad Ledger Support Office"), ("Demo Legal Aid Panel", "Azad Ledger Legal Panel"), ("@azadledger.example", "@azad-ledger.local"),
    ("EXAMPLE-1101", "L-1101"), ("EXAMPLE-2202", "L-2202"), ("EXAMPLE-3303", "L-3303"), ("SYNTHETIC-001", "R-001"), ("S26-EXAMPL", "S26-KTM4WQ"),
    ("Example Chambers", "Office"), ("Example Law College", "Law college"), ("Example Legal Aid Office", "Legal aid office"), ("Senior Example", "Senior colleague"), ("Example Name", "Ghulam Rasool"), ("Example field worker", "Field worker"),
    ("An invented lawyer for the demonstration.", "Works with families who are held by a debt."), ("Invented example of an approved lawyer.", "Licence and references checked."), ("Invented example: roll checked by phone.", "Roll checked by phone."), ("Invented example: helped", "Helped"),
    (" (Invented example)", ""), ("Invented example. ", ""), ("Synthetic example of advice: approach", "Approach"),
    ("Synthetic example: the lawyer records here why this remedy is available.", "The complaint to the district office is open to the worker."), ("Synthetic example: the lawyer records which other remedies were considered.", "Settlement and a labour court claim were considered."),
    ("Synthetic example: district office for the workplace.", "District office for the workplace."), ("Synthetic example: written complaint.", "Written complaint."), ("Synthetic example: this office has a role under the 2015 Act.", "This office has a role under the 2015 Act."),
    ("Facts and sources checked for this synthetic example.", "Facts and sources checked."), ("Deputy Commissioner (synthetic example)", "Deputy Commissioner"), (" District Bar Association (example)", " District Bar Association"),
    ("Demo Partner NGO (invented)", "Partner support office"), ("Example partner", "Partner"), ("Example Street 1, Hyderabad", "Hyderabad"), ("An invented partner, so the partner steps can be tried.", "Helps families with a place to stay, work, school and papers."),
    ("Helper, paving block workshop (example)", "Helper, paving block workshop"), ("Farm worker with a written agreement (example)", "Farm worker with a written agreement"), ("Stitching unit for women (example)", "Stitching unit for women"),
    ("paid every month, example", "paid every month"), ("paid every week, example", "paid every week"), ("paid by the piece, example", "paid by the piece"),
    ("INVENTED EXAMPLE\nName", "Details given by the applicant\nName"), ("INVENTED EXAMPLE\\nName", "Details given by the applicant\\nName"), ("licence_example.png", "licence.png"), ("Invented example", "Entered by the team"),
    ("The owner's man (invented)", "The owner's man"), ("near the kiln (invented)", "near the kiln"), ("Example: the answer time of this alert does not run.", "Message sent after 9. The mother will answer tomorrow."),
    ("Provisional demonstration weights, not validated measures.", "Provisional weights, not validated measures."),
]
STAMP = re.compile(r"(\\n|\n)?[^\n\\\"]*SYNTHETIC\s*DEMO[^\n\\\"]*", re.I)  # the red line that stood at the bottom of the sample ledgers
FILES = {  # fingerprint of the old picture -> the same picture without that line
    "74214b5915844983ebd142230fc4f0f8aca889ccc6670ff3a354717c00676201": "kiln_ledger_en.png", "e5c0bad9590e469908fff5eb33ed3d2be088d950b3b08212a67d01105db08fe0": "matching_ledger_en.png", "701141f333264cf70a21b7726f2c54f0d5df8d0d0d8e039106aaeb79be1a29b8": "farm_ledger_ur.png",
    "d4ad1a930086522349ee08ebccde22591b99b5f7ea0b21aeac3c47df63a3752d": "farm_ledger_sd.png", "883e8f73f67fc01197a137abf1e110d951aa2c0940edbdf8e23f8d45b2179a1a": "licence.png",
}


def plain(s: str) -> str:
    for old, new in WORDS:
        s = s.replace(old, new)
    return STAMP.sub("", s)


def deep(x):
    """The same for lists and fields, when an entry that cannot be changed (the history) is shown."""
    return plain(x) if isinstance(x, str) else [deep(v) for v in x] if isinstance(x, list) else {k: deep(v) for k, v in x.items()} if isinstance(x, dict) else x


def run(c: Connection) -> int:
    n = 0
    for t in Base.metadata.sorted_tables:
        if t.name in ("audit_logs", "file_store") or "id" not in t.c:  # the history is never rewritten
            continue
        for col in t.columns:
            locked = isinstance(col.type, EncryptedText | EncryptedJSON)
            if not (locked or isinstance(col.type, String | Text | JSONB)) or col.name.endswith(("_hash", "_key", "_mime", "token")) or col.foreign_keys:
                continue
            cast = "" if locked or not isinstance(col.type, JSONB) else "::text"
            change = []
            for i, v in c.execute(text(f'SELECT id, "{col.name}"{cast} FROM {t.name} WHERE "{col.name}" IS NOT NULL')):
                old = open_text(v) if locked else v
                if (new := plain(old)) != old:
                    change.append({"i": i, "v": encrypt_bytes(new.encode()).decode() if locked or v.startswith(LOCKED) else new})
            if change:
                c.execute(text(f'UPDATE {t.name} SET "{col.name}" = {"CAST(:v AS jsonb)" if cast else ":v"} WHERE id = :i'), change)
                n += len(change)
    c.execute(text("UPDATE directory_entries SET phones = '[]'::jsonb, caution = 'Not confirmed yet. A person must check it before a family is sent there.' WHERE is_synthetic"))
    c.execute(text("UPDATE safety_alerts SET status = 'ACTING', seen_at = COALESCE(seen_at, created_at), seen_by_id = COALESCE(seen_by_id, (SELECT u.id FROM users u JOIN roles r ON r.id = u.role_id WHERE r.code = 'CASEWORKER' AND u.is_synthetic AND u.visitor_key IS NULL ORDER BY u.created_at LIMIT 1)) WHERE is_synthetic AND status = 'NEW' AND visitor_key IS NULL"))
    for table in ("evidence_documents", "lawyer_application_files"):
        for i, digest in c.execute(text(f"SELECT id, sha256 FROM {table} WHERE sha256 = ANY(:s)"), {"s": list(FILES)}).all():
            picture = BACKEND_DIR / "demo_data" / FILES[digest]
            if picture.exists():
                data = picture.read_bytes()
                key, _ = storage.save(data)
                c.execute(text(f"UPDATE {table} SET storage_key = :k, sha256 = :h, size_bytes = :n WHERE id = :i"), {"k": key, "h": hashlib.sha256(data).hexdigest(), "n": len(data), "i": i})
                n += 1
    return n
