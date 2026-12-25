"""Load exact statutory wording from the official PDFs into the knowledge base.

    python -m app.legal.import_official                       download every PDF source and import
    python -m app.legal.import_official --act SBLSA2015 --file C:\\path\\act.pdf    use a PDF you downloaded

The text is copied by code straight from the PDF, stored with the file's SHA-256 fingerprint and the retrieval time.
If a section cannot be located with confidence, it is left as SUMMARY_ONLY and reported.
"""
import argparse
import hashlib
import io
import re
import sys

import httpx
from pypdf import PdfReader
from sqlalchemy import select

from ..clock import now
from ..db import SessionLocal
from ..enums import KbStatus, KbTextStatus
from ..models import LegalReference


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def split_sections(text: str) -> dict[str, str]:
    """Split at line-initial section numbers ('4.', '25A.', '4. (1)') that rise in order. Keeps the longest body per number,
    so the table of contents never wins over the real section."""
    marks = [(m.start(1), m[1]) for m in re.finditer(r"(?m)^\s*(?:\d?\[)?(\d{1,3}[A-Z]?)\.\s*(?=[\(\[A-Z“\"—–-])", text)]
    out: dict[str, str] = {}
    for i, (pos, num) in enumerate(marks):
        n = int(re.match(r"\d+", num)[0])
        end = len(text)
        for later, other in marks[i + 1:]:
            if n < int(re.match(r"\d+", other)[0]) <= n + 1 or (other.startswith(str(n)) and other != num):
                end = later
                break
        body = re.sub(r"[ \t]+", " ", text[pos:end]).strip()
        if len(body) > len(out.get(num, "")):
            out[num] = body
    return out


def import_pdf(db, act_code: str, data: bytes, source_url: str) -> dict:
    sections = split_sections(pdf_text(data))
    digest = hashlib.sha256(data).hexdigest()
    done, missing = [], []
    for ref in db.scalars(select(LegalReference).where(LegalReference.act_code == act_code)):
        m = re.search(r"(?:section|Article)\s+(\d+[A-Z]?)$", ref.section)
        body = sections.get(m[1]) if m else None
        if not body or not 40 <= len(body) <= 12_000:
            missing.append(ref.section)
            continue
        ref.exact_text, ref.text_status = body, KbTextStatus.OFFICIAL_TEXT_IMPORTED
        ref.source_sha256, ref.retrieved_at, ref.last_verified_on = digest, now(), now().date()
        ref.source_url = source_url
        done.append(ref.section)
    db.commit()
    return {"act": act_code, "imported": done, "not_found": missing, "sha256": digest}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--act")
    ap.add_argument("--file")
    args = ap.parse_args()
    with SessionLocal() as db:
        rows = db.execute(select(LegalReference.act_code, LegalReference.source_url, LegalReference.alt_source_urls)
                          .where(LegalReference.status != KbStatus.NOT_CITABLE).distinct()).all()
        if args.file:
            if not args.act:
                print("Add --act, for example --act SBLSA2015")
                return 2
            with open(args.file, "rb") as fh:
                url = next((u for a, u, _ in rows if a == args.act), "")
                print(import_pdf(db, args.act, fh.read(), url))
            return 0
        seen = set()
        for act, url, alts in rows:
            if act in seen or (args.act and act != args.act):
                continue
            for candidate in [url, *alts]:
                if not candidate.lower().endswith(".pdf"):
                    continue
                try:
                    resp = httpx.get(candidate, timeout=60, follow_redirects=True, headers={"User-Agent": "Azad Ledger Agent legal importer"})
                    resp.raise_for_status()
                    print(import_pdf(db, act, resp.content, candidate))
                    seen.add(act)
                    break
                except Exception as exc:  # network and PDF errors: report and carry on with the next source
                    print(f"{act}: could not use {candidate}: {exc}")
    print("Finished. A lawyer should compare imported sections with the PDF before relying on them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
