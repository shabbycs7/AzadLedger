"""Agent 12: Identity Assistance. Never blocks a complaint and never treats missing papers as a credibility signal."""
from ..enums import IdentityStatus
from .base import Agent, Ctx, Result

LABELS = {
    IdentityStatus.IDENTITY_NOT_PROVIDED: "Identity not provided", IdentityStatus.SELF_REPORTED_IDENTITY: "Self-reported identity",
    IdentityStatus.ALTERNATIVE_DOCUMENTATION_AVAILABLE: "Alternative documents available", IdentityStatus.HUMAN_REVIEWED: "Reviewed by staff",
    IdentityStatus.GOVERNMENT_ID_VERIFIED: "Government ID verified",
}


class IdentityAgent(Agent):
    code, name = "IDENTITY", "Identity Assistance Agent"

    def run(self, ctx: Ctx) -> Result:
        w, a = ctx.case.worker, ctx.answers
        tasks = []
        if w.identity_status != IdentityStatus.GOVERNMENT_ID_VERIFIED and a.get("has_cnic") != "YES":
            tasks.append("CNIC")
        if "BIRTH_CERTIFICATE" in (a.get("needs") or []) or (a.get("has_cnic") == "NO"):
            tasks.append("BIRTH_CERTIFICATE")
        if a.get("documents_held") == "YES":
            tasks.append("IDENTITY_SUPPORT")
        w.identity_note = "Identity status does not affect credibility or access to first support."
        return Result({"ledger_id": w.ledger_id, "identity_status": w.identity_status.value, "pseudonymous": w.is_pseudonymous,
                       "documentation_tasks": tasks, "affects_eligibility": False}, [("REHAB", f"Documentation support needed: {', '.join(tasks) or 'none'}.")])
