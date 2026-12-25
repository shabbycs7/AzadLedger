"""Rebuild docs/ER_DIAGRAM.md from the real models, so the diagram never drifts from the code.

    python tools/make_er_diagram.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import models  # noqa: E402
from app.crypto import EncryptedText  # noqa: E402
from app.db import Base  # noqa: E402

GROUPS = {
    "People, access and consent": "organisations users roles permissions role_permissions workers consent_records system_settings translations",
    "Cases and intake": "workers cases complaints intake_sessions intake_answers case_status_history case_notes human_reviews priority_assessments",
    "Claims, evidence and work history": "cases claims claim_sources claim_verification_assessments evidence_conflicts evidence_documents ocr_extractions witness_statements employment_histories employment_timeline_events",
    "Debt and wages": "cases debt_records debt_transactions wage_records financial_analyses evidence_documents",
    "Legal": "cases legal_referrals lawyer_assignments lawyer_action_logs legal_reviews legal_drafts legal_documents legal_followups escalation_records court_filing_records consent_records legal_references",
    "Lawyer applications, organisations and follow-ups": "users cases lawyer_applications lawyer_application_files directory_entries directory_contacts case_followups case_records rehabilitation_tasks evidence_documents",
    "Rehabilitation, notifications, agents and audit": "cases rehabilitation_plans rehabilitation_tasks notifications workflow_runs agent_executions agent_messages audit_logs",
}
HIDE = {"created_at", "updated_at", "is_synthetic", "deleted_at"}


def kind(col) -> str:
    if isinstance(col.type, EncryptedText):
        return "encrypted"
    return {"UUID": "uuid", "STRING": "text", "TEXT": "text", "BIG_INTEGER": "int", "BOOLEAN": "bool", "INTEGER": "int", "BIGINT": "int", "NUMERIC": "decimal", "DATETIME": "timestamp", "DATE": "date", "JSONB": "json"}.get(col.type.__visit_name__.upper(), "enum")


def main() -> None:
    tables = Base.metadata.tables
    listed = {t for g in GROUPS.values() for t in g.split()}
    assert listed == set(tables), listed ^ set(tables)
    out = [f"# Database diagram\n\n{len(tables)} tables, generated from `backend/app/models.py` by `backend/tools/make_er_diagram.py`.",
           "`encrypted` columns are encrypted by the application before they reach PostgreSQL. Shared tables such as `cases` appear in several diagrams.",
           "LangGraph adds its own `checkpoint*` tables, which hold only ids and step names.\n"]
    for title, names in GROUPS.items():
        names_l = names.split()
        number = list(GROUPS).index(title) + 1
        out += [f"## {title}\n", f"![{title}](images/database-{number}.png)\n", "<details><summary>Diagram source</summary>\n", "```mermaid", "erDiagram"]
        for n in names_l:
            for c in tables[n].columns:
                for f in c.foreign_keys:
                    p = f.column.table.name
                    if p in names_l and p != n:
                        one = c.unique or c.primary_key and len(tables[n].primary_key) == 1
                        out.append(f"  {p} {'|o' if c.nullable else '||'}--{'o|' if one else 'o{'} {n} : {c.name}")
        for n in names_l:
            out.append(f"  {n} {{")
            for c in sorted(tables[n].columns, key=lambda x: not x.primary_key):
                if c.name not in HIDE:
                    key = " PK" if c.primary_key else " FK" if c.foreign_keys else " UK" if c.unique else ""
                    out.append(f"    {kind(c)} {c.name}{key}")
            out.append("  }")
        out += ["```\n", "</details>\n"]
    (ROOT.parent / "docs" / "ER_DIAGRAM.md").write_text("\n".join(out), encoding="utf-8")
    print("Wrote docs/ER_DIAGRAM.md", models.__name__)


if __name__ == "__main__":
    main()
