"""Rebuild docs/ORGANISATIONS.md from the directory that ships with the app:  python tools/make_organisations.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.directory_data import CHECKED, ENTRIES  # noqa: E402
from app.services.directory import KIND_NAME  # noqa: E402


def main() -> None:
    names = {x["name"] for x in ENTRIES}
    out = ["# Organisations and services in the app", "", f"{len(ENTRIES)} entries from {len(names)} organisations and services. Read on public pages on {CHECKED:%d %B %Y}.", "",
           "**Nobody on this list has been contacted by this project, and none of them has agreed to anything.** Phone numbers were not tested. Call before you send a family anywhere.", "",
           "Made from `backend/app/directory_data.py` by `backend/tools/make_organisations.py`. Changes made in the Admin dashboard are kept in your own database and do not appear here.", ""]
    for kind, title in KIND_NAME.items():
        rows = [x for x in ENTRIES if x["kind"] == kind]
        if rows:
            out += [f"## {title}", "", "| Name | Place | Contact | Read at |", "|---|---|---|---|"]
            for x in sorted(rows, key=lambda x: (x["name"], x["district"] or "")):
                place = ", ".join(v for v in (x["office"], x["address"], None if (x["address"] or "").endswith(x["district"] or "-") else x["district"]) if v) or "All of Pakistan"
                contact = ", ".join([*x["phones"], *([x["email"]] if x["email"] else [])]) or x["website"] or "Go in person"
                source = f"[{x['source_name']}]({x['source_url']})" if x["source_url"] else x["source_name"]
                out.append(f"| {x['name']} | {place} | {contact} | {source}{'. **Check first:** ' + x['caution'] if x['caution'] else ''} |")
            out.append("")
    (ROOT.parent / "docs" / "ORGANISATIONS.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
