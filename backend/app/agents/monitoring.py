"""Agent 10: Case Monitoring. Watches internal follow-up targets. These are service targets, never legal deadlines.

It recommends. It cannot file, send or contact anyone outside the team, and the High Court is never an automatic next step.
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import CaseStatus, EscalationStatus, FollowUpStatus, ReferralStatus, ReviewStatus, Severity, TaskStatus
from ..models import Case, CaseFollowUp, EscalationRecord, HumanReview, LawyerAssignment, LegalFollowup, LegalReferral, RehabilitationPlan, RehabilitationTask
from ..services.core import get_setting, notify, users_in_role, users_with
from .base import Agent, AgentFailed, Ctx, Result, execute

RS = ReferralStatus
DONE = {RS.RESOLVED, RS.CLOSED}
OUTSIDE = {RS.COURT_PROCEEDINGS, RS.SUBMITTED_TO_COMPETENT_AUTHORITY}  # tracked by follow-up dates, not by the 7-day target

LEVEL_1 = [
    {"code": "REMIND_LAWYER", "title": "Remind the assigned lawyer", "explanation": "A reminder has been placed in their notifications.", "who_decides": "Done automatically inside Azad Ledger Agent", "automatic": True},
    {"code": "REASSIGN_LAWYER", "title": "Reassign to another lawyer", "explanation": "Choose another authorised lawyer if the current one cannot act.", "who_decides": "Legal coordinator", "automatic": False},
    {"code": "SENIOR_COORDINATOR", "title": "Pass to a senior legal coordinator", "explanation": "Ask a senior coordinator to review the case and the delay.", "who_decides": "Legal coordinator", "automatic": False},
]
LEVEL_2 = [
    *LEVEL_1[1:],
    {"code": "LABOUR_OR_DISTRICT_AUTHORITY", "title": "Consider the Labour Department, Deputy Commissioner or Vigilance Committee", "explanation": "A lawyer checks which body is competent and whether approaching it is safe.",
     "who_decides": "Qualified lawyer, with the worker's consent", "automatic": False},
    {"code": "HUMAN_RIGHTS_INSTITUTION", "title": "Consider the Sindh Human Rights Commission", "explanation": "It may look into rights violations or official negligence.", "who_decides": "Qualified lawyer, with the worker's consent", "automatic": False},
    {"code": "HIGH_COURT_REVIEW", "title": "Ask a qualified lawyer whether a High Court remedy is available", "explanation": "A lawyer's inactivity does not by itself open this route. The lawyer must consider other remedies, jurisdiction, the right bench and the "
     "right procedure before anything is prepared.", "who_decides": "Qualified lawyer, with the worker's consent", "automatic": False},
    {"code": "GOVERNMENT_REPRESENTATION", "title": "Consider a written representation to a government department", "explanation": "A department or minister is not a court and not the next step after one. A lawyer decides whether they are a suitable recipient.",
     "who_decides": "Qualified lawyer, with the worker's consent", "automatic": False},
]


def active_assignment(db: Session, ref: LegalReferral) -> LawyerAssignment | None:
    return db.scalar(select(LawyerAssignment).where(LawyerAssignment.referral_id == ref.id, LawyerAssignment.ended_at.is_(None)))


def record_meaningful_action(db: Session, ref: LegalReferral, at: datetime) -> None:
    """Called for every real action by the lawyer: restarts the follow-up clock and closes open recommendations."""
    ref.last_meaningful_action_at = at
    ref.due_at = at + timedelta(days=ref.sla_days)
    ref.overdue_since, ref.escalation_level = None, 0
    for esc in db.scalars(select(EscalationRecord).where(EscalationRecord.referral_id == ref.id, EscalationRecord.status == EscalationStatus.RECOMMENDED)):
        esc.status, esc.decided_at, esc.decision_note = EscalationStatus.ACTIONED, at, "The lawyer recorded an action."


def escalation_brief(ref: LegalReferral, level: int, days: int, at: datetime) -> str:
    c = ref.case
    who = ref.current_lawyer.full_name if ref.current_lawyer else "no lawyer assigned"
    return "\n".join([
        f"# Escalation brief: case {c.reference}", f"Prepared {at:%d %b %Y}. Internal use only.", "", f"- Referred to the legal team: {ref.referred_at:%d %b %Y}", f"- Assigned lawyer: {who}",
        f"- Acknowledged: {ref.acknowledged_at.strftime('%d %b %Y') if ref.acknowledged_at else 'no'}", f"- Last recorded action: {ref.last_meaningful_action_at.strftime('%d %b %Y') if ref.last_meaningful_action_at else 'none'}",
        f"- Days without action: {days}", f"- Priority: {c.priority_level.value.lower()}" + (" (worker reported immediate danger)" if c.immediate_danger else ""), f"- Escalation level: {level}", "",
        "The follow-up target is an internal service standard, not a legal deadline. Open the referral for the full case brief, evidence and open questions."])


class MonitoringAgent(Agent):
    code, name = "MONITORING", "Case Monitoring Agent"

    def __init__(self, referral: LegalReferral) -> None:
        self.ref = referral

    def run(self, ctx: Ctx) -> Result:
        db, ref, at = ctx.db, self.ref, ctx.at
        cfg = get_setting(db, "lawyer_followup")
        asg = active_assignment(db, ref)
        base = max(x for x in (ref.last_meaningful_action_at, asg.assigned_at if asg else None, ref.referred_at) if x)
        days, actions = (at - base).days, []
        case, link = ref.case, dict(case_id=ref.case_id, referral_id=ref.id)
        tag = f"{ref.id}:{asg.id if asg else 'none'}:{base:%Y%m%d%H%M}"
        coordinators, supervisors = users_with(db, "referral.assign"), users_in_role(db, "NGO_SUPERVISOR")
        if ref.status not in DONE | OUTSIDE:
            if asg and ref.acknowledged_at is None and cfg["reminder_day"] <= days < ref.sla_days:
                if notify(db, asg.lawyer, kind="REFERRAL_REMINDER", severity=Severity.WARNING, title=f"Reminder: case {case.reference} is waiting for you", body=f"Referred {days} days ago. Please accept it or ask for more information.",
                          dedupe=f"remind:{tag}", **link):
                    actions.append("REMINDER_SENT")
            if days >= ref.sla_days and ref.escalation_level < 1:
                ref.escalation_level, ref.overdue_since, ref.status = 1, at, RS.OVERDUE
                text = f"No lawyer action for {days} days (internal target: {ref.sla_days} days)."
                if asg:
                    notify(db, asg.lawyer, kind="REFERRAL_OVERDUE", severity=Severity.URGENT, title=f"Overdue: case {case.reference}", body=f"{text} Please act today or tell the legal coordinator.", dedupe=f"overdue:{tag}", **link)
                notify(db, coordinators, kind="REFERRAL_OVERDUE", severity=Severity.URGENT, title=f"Overdue referral: case {case.reference}", body=f"{text} Review the escalation recommendation. You can reassign the case.", dedupe=f"overdue:{tag}", **link)
                notify(db, supervisors, kind="REFERRAL_OVERDUE", severity=Severity.URGENT, title=f"Overdue referral: case {case.reference}", body=f"{text} The legal coordinator has been told.", dedupe=f"overdue:{tag}", **link)
                self._escalate(db, ref, asg, 1, text, LEVEL_1, days, at, base)
                actions.append("MARKED_OVERDUE")
            elif ref.escalation_level == 1 and days >= ref.sla_days + cfg["second_level_days"]:
                ref.escalation_level, ref.status = 2, RS.ESCALATION_RECOMMENDED
                text = f"Still no lawyer action after {days} days and a first escalation."
                notify(db, [*coordinators, *supervisors], kind="ESCALATION_RECOMMENDED", severity=Severity.URGENT, title=f"Second escalation: case {case.reference}",
                       body=f"{text} Several routes are listed. A qualified lawyer must decide on any step outside the team.", dedupe=f"esc2:{tag}", **link)
                for old in db.scalars(select(EscalationRecord).where(EscalationRecord.referral_id == ref.id, EscalationRecord.status == EscalationStatus.RECOMMENDED)):
                    old.status, old.decided_at, old.decision_note = EscalationStatus.SUPERSEDED, at, "Replaced by the level 2 recommendation."
                self._escalate(db, ref, asg, 2, text, LEVEL_2, days, at, base)
                actions.append("SECOND_ESCALATION")
        for fu in db.scalars(select(LegalFollowup).where(LegalFollowup.referral_id == ref.id, LegalFollowup.completed_at.is_(None), LegalFollowup.due_on <= at.date())):
            who = ([asg.lawyer] if asg else []) + coordinators
            if notify(db, who, kind="FOLLOW_UP_DUE", severity=Severity.WARNING, title=f"Follow-up due: case {case.reference}", body=fu.purpose[:200], dedupe=f"fu:{fu.id}", **link):
                actions.append("FOLLOW_UP_DUE")
                if ref.status not in DONE | {RS.OVERDUE, RS.ESCALATION_RECOMMENDED}:
                    ref.status = RS.FOLLOW_UP_REQUIRED if ref.status not in OUTSIDE else ref.status
        return Result({"referral": str(ref.id), "days_without_action": days, "target_days": ref.sla_days, "status": ref.status.value, "actions": actions, "sent_outside": False, "statutory_deadline": False})

    @staticmethod
    def _escalate(db, ref, asg, level, reason, recs, days, at, base) -> None:
        db.add(EscalationRecord(referral_id=ref.id, assignment_id=asg.id if asg else None, level=level, silent_since=base, raised_at=at, reason=reason, recommendations=recs, brief=escalation_brief(ref, level, days, at)))


def scan(db: Session, at: datetime) -> dict:
    """One monitoring pass over everything. Safe to run as often as you like: alerts are sent once."""
    acted, failed = [], []
    for ref in list(db.scalars(select(LegalReferral).where(LegalReferral.status.not_in(DONE)))):
        cfg = get_setting(db, "lawyer_followup")
        base = max(x for x in (ref.last_meaningful_action_at, ref.referred_at) if x)
        due_fu = db.scalar(select(LegalFollowup.id).where(LegalFollowup.referral_id == ref.id, LegalFollowup.completed_at.is_(None), LegalFollowup.due_on <= at.date()).limit(1))
        if (at - base).days < cfg["reminder_day"] and not due_fu:
            continue
        # a reminder, overdue mark or follow-up may be due: run the agent, and log it only when it did something
        probe = db.begin_nested()
        try:
            result = execute(MonitoringAgent(ref), Ctx(db=db, case=ref.case, at=at))
        except AgentFailed:  # one bad record must never stop the checks on the other cases
            probe.commit()
            failed.append(ref.case.reference)
            continue
        if result.output["actions"]:
            probe.commit()
            acted.append({"case": ref.case.reference, **result.output})
        else:
            probe.rollback()
            db.expire_all()
    tasks = 0
    for task, case in db.execute(select(RehabilitationTask, Case).join(RehabilitationPlan, RehabilitationPlan.id == RehabilitationTask.plan_id).join(Case, Case.id == RehabilitationPlan.case_id)
                                 .where(RehabilitationTask.status.not_in([TaskStatus.DONE, TaskStatus.NOT_POSSIBLE]), RehabilitationTask.due_on < at.date(), Case.status != CaseStatus.CLOSED)).all():
        who = [task.assigned_to] if task.assigned_to else [case.assigned_to] if case.assigned_to else users_in_role(db, "NGO_SUPERVISOR")
        tasks += bool(notify(db, who, kind="SUPPORT_TASK_OVERDUE", severity=Severity.WARNING, title=f"Support task overdue: case {case.reference}", body=task.title, dedupe=f"task:{task.id}", case_id=case.id))
    late = 0
    for f in db.scalars(select(CaseFollowUp).join(Case, Case.id == CaseFollowUp.case_id).where(CaseFollowUp.status == FollowUpStatus.OPEN, CaseFollowUp.due_on < at.date(), Case.status != CaseStatus.CLOSED, Case.deleted_at.is_(None))).unique():
        who = [f.assigned_to] if f.assigned_to else users_in_role(db, "NGO_SUPERVISOR")
        late += bool(notify(db, who, kind="FOLLOW_UP_LATE", severity=Severity.WARNING, title=f"Follow-up is late: case {f.case.reference}", body=f.title, dedupe=f"fu:{f.id}:{f.due_on}", case_id=f.case_id))
    reviews = 0
    for rv in db.scalars(select(HumanReview).where(HumanReview.status == ReviewStatus.PENDING, HumanReview.created_at < at - timedelta(days=2))):
        reviews += bool(notify(db, users_with(db, "review.decide"), kind="REVIEW_WAITING", severity=Severity.WARNING, title=f"Review waiting: case {rv.case.reference}", body=rv.title, dedupe=f"review:{rv.id}", case_id=rv.case_id))
    retention = 0
    for c in db.scalars(select(Case).where(Case.status == CaseStatus.CLOSED, Case.retention_review_on <= at.date(), Case.deleted_at.is_(None))):
        retention += bool(notify(db, users_in_role(db, "ADMIN"), kind="RETENTION_REVIEW", title=f"Retention review: case {c.reference}", body="Decide whether this closed case still needs to be kept.", dedupe=f"ret:{c.id}", case_id=c.id))
    db.commit()
    return {"checked_at": at.isoformat(), "referrals_with_action": acted, "could_not_check": failed, "support_tasks_flagged": tasks, "follow_ups_flagged": late, "reviews_flagged": reviews, "retention_flagged": retention}
