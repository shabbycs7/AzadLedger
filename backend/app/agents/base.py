"""Shared contract for all agents: structured output, retries, isolation and a full activity log."""
import logging
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from ..clock import now
from ..enums import ExecStatus
from ..llm.client import LLMClient
from ..models import AgentExecution, AgentMessage, Case

log = logging.getLogger("azad_ledger.agents")


@dataclass
class Ctx:
    db: Session
    case: Case
    run_id: uuid.UUID | None = None
    at: datetime = field(default_factory=now)
    llm: LLMClient = field(default_factory=LLMClient)

    @property
    def answers(self) -> dict[str, Any]:
        return dict(self.case.complaint.structured) if self.case.complaint else {}


@dataclass
class Result:
    output: dict[str, Any]
    messages: list[tuple[str, str]] = field(default_factory=list)  # (to_agent, content)
    mode: str = "rules (mock mode)"


class Agent(ABC):
    code: str
    name: str

    @abstractmethod
    def run(self, ctx: Ctx) -> Result: ...


class AgentFailed(Exception):
    pass


def execute(agent: Agent, ctx: Ctx, *, attempts: int = 3) -> Result:
    """Run an agent inside a savepoint. A failed attempt leaves no half-written data and is retried; every attempt is logged."""
    last = ""
    for attempt in range(1, attempts + 1):
        row = AgentExecution(case_id=ctx.case.id, workflow_run_id=ctx.run_id, agent_code=agent.code, agent_name=agent.name,
                             mode="starting", attempt=attempt, status=ExecStatus.RUNNING)
        ctx.db.add(row)
        ctx.db.flush()
        started = time.perf_counter()
        try:
            with ctx.db.begin_nested():
                result = agent.run(ctx)
                ctx.db.flush()
        except Exception as exc:  # every failure is logged and retried; the last one is reported to a person
            last = type(exc).__name__
            log.exception("agent %s failed on attempt %s", agent.code, attempt)
            row.status, row.error, row.mode = ExecStatus.FAILED, f"{type(exc).__name__} (details in the server log)", "failed"
            row.duration_ms = int((time.perf_counter() - started) * 1000)
            ctx.db.flush()
            continue
        row.status, row.output, row.mode = ExecStatus.SUCCEEDED, result.output, result.mode
        row.duration_ms = int((time.perf_counter() - started) * 1000)
        for to, content in result.messages:
            ctx.db.add(AgentMessage(execution_id=row.id, case_id=ctx.case.id, from_agent=agent.code, to_agent=to, content=content))
        ctx.db.flush()
        return result
    raise AgentFailed(f"{agent.name} failed after {attempts} attempts ({last})")
