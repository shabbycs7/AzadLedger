"""Central orchestrator (LangGraph).

    intake -> identity -> evidence -> employment -> debt -> claims -> conflicts -> legal -> priority -> rehab -> documents -> quality
           -> ask a person -> [paused, state saved in PostgreSQL] -> apply the decision

State holds only ids and step names, never case content. Because checkpoints are in PostgreSQL, a run survives a restart.
"""
import logging
import operator
import threading
import uuid
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import select

from .. import audit
from ..clock import now
from ..config import get_settings
from ..db import SessionLocal
from ..enums import ActorKind, CaseStatus, ConsentScope, ReviewStatus, ReviewType, RunStatus, Severity
from ..models import AgentExecution, Case, HumanReview, WorkflowRun
from ..services.core import consent, notify, set_status, users_with
from .base import Agent, AgentFailed, Ctx, execute
from .claims import ClaimAgent
from .conflicts import ConflictAgent
from .debt import DebtAgent
from .documents import DocumentAgent
from .employment import EmploymentAgent
from .evidence import EvidenceAgent
from .identity import IdentityAgent
from .intake import IntakeAgent
from .legal import LegalAgent
from .priority import PriorityAgent
from .quality import QualityAgent
from .rehab import RehabAgent

log = logging.getLogger("azad_ledger.orchestrator")
PIPELINE: list[Agent] = [IntakeAgent(), IdentityAgent(), EvidenceAgent(), EmploymentAgent(), DebtAgent(), ClaimAgent(), ConflictAgent(), LegalAgent(), PriorityAgent(), RehabAgent(), DocumentAgent(), QualityAgent()]
REFRESH: list[Agent] = [EvidenceAgent(), EmploymentAgent(), DebtAgent(), ClaimAgent(), ConflictAgent(), PriorityAgent(), DocumentAgent(), QualityAgent()]


class State(TypedDict, total=False):
    case_id: str
    run_id: str
    completed: Annotated[list[str], operator.add]
    failed: Annotated[list[str], operator.add]
    decision: dict[str, Any]


def _agent_node(agent: Agent):
    def node(state: State) -> dict:
        with SessionLocal() as db:
            run, case = db.get(WorkflowRun, uuid.UUID(state["run_id"])), db.get(Case, uuid.UUID(state["case_id"]))
            run.current_step = agent.code
            db.commit()
            try:
                execute(agent, Ctx(db=db, case=case, run_id=run.id))
                db.commit()
                return {"completed": [agent.code]}
            except AgentFailed:
                run.failed_steps = [*run.failed_steps, agent.code]
                db.commit()  # keeps the failure log; a person will be told which step needs manual work
                return {"failed": [agent.code]}

    return node


def _request_review(state: State) -> dict:
    with SessionLocal() as db:
        run, case = db.get(WorkflowRun, uuid.UUID(state["run_id"])), db.get(Case, uuid.UUID(state["case_id"]))
        if not db.scalar(select(HumanReview).where(HumanReview.workflow_run_id == run.id, HumanReview.review_type == ReviewType.CASE_APPROVAL)):
            failed = state.get("failed", [])
            db.add(HumanReview(case_id=case.id, review_type=ReviewType.CASE_APPROVAL, title="Review the prepared case", requested_by="Orchestrator", workflow_run_id=run.id,
                               reason="Check the summary, claims, conflicts and debt report before the case moves on." + (f" These steps failed and need manual work: {', '.join(failed)}." if failed else ""),
                               context={"failed_steps": failed}))
            notify(db, users_with(db, "review.decide"), kind="REVIEW_NEEDED", severity=Severity.WARNING if case.immediate_danger else Severity.INFO, title=f"Case {case.reference} is ready for review",
                   body="The agents have prepared this case. A person must review it before it goes further.", dedupe=f"case-review:{run.id}", case_id=case.id)
        set_status(db, case, CaseStatus.AWAITING_HUMAN_REVIEW, "Orchestrator", "Prepared by the agents; waiting for a person")
        run.status, run.current_step = RunStatus.WAITING_FOR_HUMAN, "HUMAN_REVIEW"
        db.commit()
    return {}


def _wait(state: State) -> dict:
    return {"decision": interrupt({"waiting_for": "CASE_APPROVAL", "case_id": state["case_id"]})}


def _apply(state: State) -> dict:
    d = state["decision"]
    with SessionLocal() as db:
        run, case = db.get(WorkflowRun, uuid.UUID(state["run_id"])), db.get(Case, uuid.UUID(state["case_id"]))
        if d["status"] == ReviewStatus.APPROVED.value:
            if case.wants_legal_help and consent(db, case.id, ConsentScope.SHARE_WITH_LEGAL_TEAM):
                set_status(db, case, CaseStatus.APPROVED_FOR_LEGAL_REFERRAL, d["by"], d["comment"])
            else:
                set_status(db, case, CaseStatus.IN_REHABILITATION, d["by"], d["comment"] or "Reviewed. The worker has not asked for or agreed to legal help.")
        else:
            set_status(db, case, CaseStatus.UNDER_INVESTIGATION, d["by"], d["comment"])
        run.status, run.current_step, run.finished_at = RunStatus.COMPLETED, "DONE", now()
        db.commit()
    return {}


def _build():
    g = StateGraph(State)
    names = []
    for a in PIPELINE:
        g.add_node(a.code, _agent_node(a))
        names.append(a.code)
    for name, fn in (("REQUEST_REVIEW", _request_review), ("WAIT_FOR_PERSON", _wait), ("APPLY_DECISION", _apply)):
        g.add_node(name, fn)
        names.append(name)
    for src, dst in zip([START, *names], [*names, END], strict=True):
        g.add_edge(src, dst)
    return g


_lock = threading.Lock()
_graph = None
_pool: ConnectionPool | None = None


def graph():
    global _graph, _pool
    with _lock:
        if _graph is None:
            url = get_settings().database_url.replace("postgresql+psycopg://", "postgresql://")
            _pool = ConnectionPool(url, min_size=1, max_size=8, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}, open=True, check=ConnectionPool.check_connection)
            saver = PostgresSaver(_pool)
            saver.setup()
            _graph = _build().compile(checkpointer=saver)
        return _graph


def shutdown() -> None:
    global _graph, _pool
    if _pool:
        _pool.close()
    _graph = _pool = None


def _config(run_id: uuid.UUID | str) -> dict:
    return {"configurable": {"thread_id": str(run_id)}}


def create_run(db, case: Case, by: str) -> WorkflowRun:
    run = WorkflowRun(case_id=case.id, triggered_by=by)
    db.add(run)
    set_status(db, case, CaseStatus.AI_PROCESSING, by, "Agents started")
    db.flush()
    return run


def _guard(run_id, fn) -> None:
    try:
        fn()
    except Exception:
        log.exception("workflow %s failed", run_id)
        with SessionLocal() as db:
            run = db.get(WorkflowRun, uuid.UUID(str(run_id)))
            if run:
                run.status = RunStatus.FAILED
                case = db.get(Case, run.case_id)
                notify(db, users_with(db, "review.decide"), kind="WORKFLOW_FAILED", severity=Severity.WARNING, title=f"Automatic processing stopped: case {case.reference}",
                       body="Please continue this case by hand or start the agents again.", dedupe=f"failed:{run.id}", case_id=case.id)
                db.commit()


def start(run_id: uuid.UUID, case_id: uuid.UUID) -> None:
    _guard(run_id, lambda: graph().invoke({"case_id": str(case_id), "run_id": str(run_id), "completed": [], "failed": []}, _config(run_id)))


def resume(run_id: uuid.UUID, decision: dict) -> None:
    _guard(run_id, lambda: graph().invoke(Command(resume=decision), _config(run_id)))


def recover() -> int:
    """After a restart: continue runs that were interrupted halfway, from their last saved step."""
    with SessionLocal() as db:
        runs = [(r.id, r.case_id) for r in db.scalars(select(WorkflowRun).where(WorkflowRun.status == RunStatus.RUNNING))]
    for rid, cid in runs:
        snap = graph().get_state(_config(rid))
        if snap.next:
            _guard(rid, lambda rid=rid: graph().invoke(None, _config(rid)))
        else:
            start(rid, cid)
    return len(runs)


def refresh(db, case: Case, by: str) -> dict:
    """Re-run the analysis agents after staff add or correct information. Human decisions are kept."""
    done, failed = [], []
    for a in REFRESH:
        try:
            execute(a, Ctx(db=db, case=case))
            done.append(a.code)
        except AgentFailed:
            failed.append(a.code)
        db.flush()
    audit.record(db, "agents.refreshed", kind=ActorKind.STAFF, label=by, entity=case, case_id=case.id, done=done, failed=failed)
    return {"completed": done, "failed": failed}


def log_execution(db, case: Case, agent: Agent, output: dict) -> None:
    """For work an agent does outside a run (for example the intake conversation)."""
    db.add(AgentExecution(case_id=case.id, agent_code=agent.code, agent_name=agent.name, mode="rules (mock mode)", status="SUCCEEDED", output=output, duration_ms=0))
