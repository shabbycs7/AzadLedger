"""Agent 11: Rehabilitation. Builds a practical task list. No outcome is ever promised."""
from datetime import timedelta

from sqlalchemy import select

from ..enums import RehabCategory, TaskStatus
from ..models import RehabilitationPlan, RehabilitationTask
from .base import Agent, Ctx, Result

DISCLAIMER = "These are support tasks. No service, payment or document is guaranteed: each office or provider makes its own decision."
R = RehabCategory
TEMPLATES: dict[str, list[tuple[str, R, str, str, int]]] = {
    "SHELTER": [("shelter_safety", R.SHELTER, "Arrange a safe place to stay", "Check safety, family size and travel with the worker. Share the location with as few people as possible.", 2)],
    "HEALTHCARE": [("health_visit", R.HEALTHCARE, "Arrange a health check", "Offer a visit to a public health facility or partner clinic. Ask about injuries, pregnancy and children's needs in private.", 5)],
    "BIRTH_CERTIFICATE": [("birth_cert", R.BIRTH_CERTIFICATE, "Apply for a computerised birth certificate", "Usually issued by the Union Council, Municipal Committee or Cantonment. Ask what proof they accept when no hospital record exists.", 21)],
    "CNIC": [("cnic_check", R.CNIC, "Check which CNIC route applies", "NADRA asks for a birth certificate and family verification. If no parent or sibling is registered, ask the centre about the witness route. Rules change: confirm with NADRA first.", 14),
             ("cnic_visit", R.CNIC, "Go with the worker to a NADRA centre", "Agree a safe day and transport. Mobile registration vans may be available.", 35)],
    "IDENTITY_SUPPORT": [("papers_held", R.IDENTITY_SUPPORT, "Plan for papers kept by the employer", "Do not ask the employer for them. List what is missing and ask a lawyer about safe recovery or replacement.", 10)],
    "EDUCATION": [("school", R.EDUCATION, "Find school places for the children", "Ask the nearest government or non-formal school about joining without full papers.", 30)],
    "FINANCIAL": [("fin_support", R.FINANCIAL, "Check social protection options", "Look at current government and NGO support. Most need a CNIC, so link this with the identity tasks.", 21)],
    "EMPLOYMENT": [("work_options", R.EMPLOYMENT, "Talk about safe work options", "Discuss skills, training and wage work with no advance attached.", 45)],
}
AREA = {"CNIC": "CNIC", "IDENTITY_SUPPORT": "papers kept by the employer", "FINANCIAL": "money support", "EMPLOYMENT": "work and skills", "HEALTHCARE": "health", "EDUCATION": "school", "SHELTER": "a safe place"}
ALWAYS = ("follow_up_call", R.GOVERNMENT_SERVICES, "Safety and wellbeing check", "Use only the contact method the worker chose. Ask what has changed and what they want next.", 7)


class RehabAgent(Agent):
    code, name = "REHAB", "Rehabilitation Agent"

    def run(self, ctx: Ctx) -> Result:
        db, case, a = ctx.db, ctx.case, ctx.answers
        wanted = [n for n in (a.get("needs") or []) if n in TEMPLATES]
        if a.get("has_cnic") != "YES":
            wanted += ["CNIC"] + (["BIRTH_CERTIFICATE"] if a.get("has_cnic") == "NO" else [])
        if a.get("documents_held") == "YES":
            wanted.append("IDENTITY_SUPPORT")
        if a.get("children_work") == "YES":
            wanted.append("EDUCATION")
        wanted = list(dict.fromkeys(wanted))
        plan = db.scalar(select(RehabilitationPlan).where(RehabilitationPlan.case_id == case.id))
        if plan is None:
            plan = RehabilitationPlan(case_id=case.id, summary="", disclaimer=DISCLAIMER)
            db.add(plan)
            db.flush()
        plan.summary = "Support areas: " + (", ".join(AREA.get(w, w.replace("_", " ").lower()) for w in wanted) or "wellbeing check only") + "."
        have = set(db.scalars(select(RehabilitationTask.template_key).where(RehabilitationTask.plan_id == plan.id)))
        new = []
        for key, cat, title, desc, days in [ALWAYS, *(t for w in wanted for t in TEMPLATES[w])]:
            if key not in have:
                db.add(RehabilitationTask(plan_id=plan.id, template_key=key, category=cat, title=title, description=desc, status=TaskStatus.NOT_STARTED, due_on=(ctx.at + timedelta(days=days)).date()))
                new.append(title)
        return Result({"areas": wanted, "tasks_added": new, "outcomes_guaranteed": False}, [("DOCUMENTS", f"{len(new)} support task(s) added.")])
