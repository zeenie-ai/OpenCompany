"""Usage rows for the tests, written straight into the two tables and read back."""

from sqlmodel import select

from models.database import WORKFLOW_RESET_REASON, APIUsageMetric, TokenUsageMetric, Workflow, WorkflowControlExecution
from models.employees import EmployeeJob


def unavailable():
    raise RuntimeError("database down")


async def add_workflow(database, workflow_id: str, name: str) -> None:
    """One saved workflow (an employee) with that id and name."""
    await _add(database, Workflow(id=workflow_id, name=name, slug=f"{name}_{workflow_id}", data={}))


async def add_job(database, job_id: str, *, workflow_id: str, chat_run_id=None) -> None:
    """One employee job of that workflow, started by that chat run's reply."""
    await _add(database, EmployeeJob(id=job_id, workflow_id=workflow_id, origin_execution_id=job_id, lead_node_id="lead", chat_run_id=chat_run_id))


async def end_generation(database, workflow_id: str, completed_at, *, generation: int = 1, reason: str = WORKFLOW_RESET_REASON) -> None:
    """One control generation of that workflow, ended at ``completed_at`` (a
    UTC instant, as the control plane writes it): by a Reset unless
    ``reason`` says otherwise."""
    identity = f"{workflow_id}-g{generation}"
    await _add(database, WorkflowControlExecution(
        id=identity, workflow_id=workflow_id, generation=generation, execution_id=identity,
        root_execution_id=identity, graph_hash="hash", idempotency_key=identity,
        status="reset" if reason == WORKFLOW_RESET_REASON else "failed",
        terminal_reason=reason, completed_at=completed_at,
    ))


async def _add(database, row) -> None:
    async with database.get_session() as session:
        session.add(row)
        await session.commit()


async def model_rows(database) -> list:
    """Every ``token_usage_metrics`` row, oldest first."""
    async with database.get_session() as session:
        result = await session.execute(select(TokenUsageMetric).order_by(TokenUsageMetric.id))
        return result.scalars().all()


async def api_rows(database) -> list:
    """Every ``api_usage_metrics`` row, oldest first."""
    async with database.get_session() as session:
        result = await session.execute(select(APIUsageMetric).order_by(APIUsageMetric.id))
        return result.scalars().all()


async def add_model_call(database, **fields) -> None:
    """One ``token_usage_metrics`` row; ``fields`` override the defaults."""
    values = {"session_id": "wf", "node_id": "agent", "provider": "openai", "model": "gpt-a"}
    values.update(fields)
    await _add(database, TokenUsageMetric(**values))


async def add_api_call(database, **fields) -> None:
    """One ``api_usage_metrics`` row; ``fields`` override the defaults."""
    values = {"session_id": "wf", "node_id": "node", "service": "twitter", "operation": "content_create", "endpoint": "tweet"}
    values.update(fields)
    await _add(database, APIUsageMetric(**values))
