"""What a chat run cost, and what each employee cost this month.

A cost is model calls plus paid tool calls: the rows of both usage tables.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from services.usage import chat_run_costs, handlers, last_resets, month_start, workflow_costs
from tests.services.usage._helpers import add_api_call, add_job, add_model_call, add_workflow, end_generation, unavailable

NOVEMBER = datetime(2026, 11, 1, tzinfo=timezone.utc)
#: Model rows keep their time without a zone, API rows with one.
IN_OCTOBER = {"model": datetime(2026, 10, 31, 23, 0), "api": datetime(2026, 10, 31, 23, 0, tzinfo=timezone.utc)}
IN_NOVEMBER = {"model": datetime(2026, 11, 10, 9, 0), "api": datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)}
AFTER_THE_RESET = {"model": datetime(2026, 11, 15, 10, 0), "api": datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)}
RESET = datetime(2026, 11, 12, 8, 0, tzinfo=timezone.utc)


def month_row(workflow_id, name, cost, tokens=0):
    """A row for an employee not Reset this month: its own figures are the month's."""
    return {"workflow_id": workflow_id, "name": name, "total_cost": cost, "total_tokens": tokens,
            "reset_on": None, "cost_since_reset": cost, "tokens_since_reset": tokens}


async def add_model_cost(database, workflow_id, cost, *, when=IN_NOVEMBER, **fields):
    await add_model_call(database, workflow_id=workflow_id, total_cost=cost, created_at=when["model"], **fields)


async def add_tool_cost(database, workflow_id, cost, *, when=IN_NOVEMBER, **fields):
    await add_api_call(database, workflow_id=workflow_id, cost=cost, timestamp=when["api"], **fields)


# ---- a chat run's cost -------------------------------------------------------


async def test_a_runs_model_and_tool_calls_add_up(database):
    await add_model_cost(database, "wf", 0.5, chat_run_id="r_1")
    await add_model_cost(database, "wf", 0.25, chat_run_id="r_1")
    await add_tool_cost(database, "wf", 0.125, chat_run_id="r_1")

    assert await chat_run_costs(database, "wf") == {"r_1": 0.875}


async def test_each_run_of_the_workflow_has_its_own_cost(database):
    await add_model_cost(database, "wf", 0.5, chat_run_id="r_1")
    await add_tool_cost(database, "wf", 0.25, chat_run_id="r_2")

    assert await chat_run_costs(database, "wf") == {"r_1": 0.5, "r_2": 0.25}


async def test_another_workflows_runs_are_left_out(database):
    await add_model_cost(database, "wf", 0.5, chat_run_id="r_1")
    await add_model_cost(database, "other", 0.25, chat_run_id="r_9")
    await add_tool_cost(database, "other", 0.25, chat_run_id="r_9")

    assert await chat_run_costs(database, "wf") == {"r_1": 0.5}


async def test_calls_made_outside_a_chat_run_are_left_out(database):
    await add_model_cost(database, "wf", 0.5)
    await add_tool_cost(database, "wf", 0.25)

    assert await chat_run_costs(database, "wf") == {}


async def test_a_failed_read_of_run_costs_raises():
    with pytest.raises(RuntimeError):
        await chat_run_costs(SimpleNamespace(get_session=unavailable), "wf")


# ---- the jobs a reply started ------------------------------------------------


async def test_a_run_includes_the_jobs_its_reply_started(database):
    await add_job(database, "job-1", workflow_id="wf", chat_run_id="r_1")
    await add_model_cost(database, "wf", 0.25, chat_run_id="r_1")
    await add_model_cost(database, "wf", 0.5, employee_job_id="job-1")
    await add_tool_cost(database, "wf", 0.125, employee_job_id="job-1")

    assert await chat_run_costs(database, "wf") == {"r_1": 0.875}


async def test_a_job_row_with_its_own_chat_run_is_counted_once(database):
    await add_job(database, "job-1", workflow_id="wf", chat_run_id="r_1")
    await add_model_cost(database, "wf", 0.5, chat_run_id="r_1", employee_job_id="job-1")
    await add_tool_cost(database, "wf", 0.25, chat_run_id="r_1", employee_job_id="job-1")

    assert await chat_run_costs(database, "wf") == {"r_1": 0.75}


async def test_a_job_of_another_workflow_is_left_out(database):
    await add_job(database, "job-1", workflow_id="other", chat_run_id="r_1")
    await add_model_cost(database, "other", 0.5, employee_job_id="job-1")

    assert await chat_run_costs(database, "wf") == {}


async def test_a_job_no_reply_started_adds_to_no_run(database):
    await add_job(database, "job-1", workflow_id="wf")
    await add_model_cost(database, "wf", 0.5, employee_job_id="job-1")

    assert await chat_run_costs(database, "wf") == {}


# ---- each employee's cost ----------------------------------------------------


async def test_an_employees_model_and_tool_calls_add_up(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5)
    await add_tool_cost(database, "wf-1", 0.25)

    assert await workflow_costs(database, NOVEMBER) == [month_row("wf-1", "Ava", 0.75)]


async def test_an_employees_tokens_are_its_model_calls_tokens(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5, total_tokens=1200)
    await add_model_cost(database, "wf-1", 0.25, total_tokens=300)
    await add_tool_cost(database, "wf-1", 0.25)

    [row] = await workflow_costs(database, NOVEMBER)

    assert row["total_tokens"] == 1500


async def test_employees_come_highest_cost_first(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_workflow(database, "wf-2", "Leo")
    await add_model_cost(database, "wf-1", 0.25)
    await add_model_cost(database, "wf-2", 0.5)

    costs = await workflow_costs(database, NOVEMBER)

    assert [row["name"] for row in costs] == ["Leo", "Ava"]


async def test_calls_with_no_employee_add_up_in_one_last_row(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.25)
    # A hire screen's setup call has no workflow; "gone" was deleted since.
    await add_model_cost(database, None, 0.5, total_tokens=900)
    await add_tool_cost(database, "gone", 0.25)

    costs = await workflow_costs(database, NOVEMBER)

    assert costs == [month_row("wf-1", "Ava", 0.25), month_row(None, None, 0.75, 900)]


async def test_calls_before_the_start_are_left_out(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5, when=IN_OCTOBER)
    await add_tool_cost(database, "wf-1", 0.5, when=IN_OCTOBER)
    await add_model_cost(database, "wf-1", 0.25)

    assert await workflow_costs(database, NOVEMBER) == [month_row("wf-1", "Ava", 0.25)]


async def test_no_calls_means_no_rows(database):
    await add_workflow(database, "wf-1", "Ava")

    assert await workflow_costs(database, NOVEMBER) == []


# ---- a Reset -----------------------------------------------------------------


async def test_an_employees_own_figures_start_over_at_its_reset(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5, total_tokens=1000)
    await add_tool_cost(database, "wf-1", 0.25)
    await end_generation(database, "wf-1", RESET)
    await add_model_cost(database, "wf-1", 0.125, when=AFTER_THE_RESET, total_tokens=300)
    await add_tool_cost(database, "wf-1", 0.0625, when=AFTER_THE_RESET)

    [row] = await workflow_costs(database, NOVEMBER)

    # The month keeps everything; the employee's own figures count from the Reset.
    assert row == {"workflow_id": "wf-1", "name": "Ava", "total_cost": 0.9375, "total_tokens": 1300,
                   "reset_on": "2026-11-12", "cost_since_reset": 0.1875, "tokens_since_reset": 300}


async def test_the_latest_reset_is_the_one_that_counts(database):
    await add_workflow(database, "wf-1", "Ava")
    await end_generation(database, "wf-1", datetime(2026, 11, 5, tzinfo=timezone.utc), generation=1)
    await add_model_cost(database, "wf-1", 0.5)
    await end_generation(database, "wf-1", RESET, generation=2)
    await add_model_cost(database, "wf-1", 0.25, when=AFTER_THE_RESET)

    [row] = await workflow_costs(database, NOVEMBER)

    assert (row["reset_on"], row["cost_since_reset"]) == ("2026-11-12", 0.25)


async def test_a_reset_before_the_month_changes_nothing(database):
    await add_workflow(database, "wf-1", "Ava")
    await end_generation(database, "wf-1", datetime(2026, 10, 20, tzinfo=timezone.utc))
    await add_model_cost(database, "wf-1", 0.5)

    assert await workflow_costs(database, NOVEMBER) == [month_row("wf-1", "Ava", 0.5)]


async def test_a_generation_that_ended_another_way_is_not_a_reset(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5)
    await end_generation(database, "wf-1", RESET, reason="controller_missing")
    await add_model_cost(database, "wf-1", 0.25, when=AFTER_THE_RESET)

    assert await workflow_costs(database, NOVEMBER) == [month_row("wf-1", "Ava", 0.75)]


async def test_the_reset_day_is_in_the_months_time_zone(database):
    await add_workflow(database, "wf-1", "Ava")
    await add_model_cost(database, "wf-1", 0.5)
    # 03:00 UTC on Nov 12 is still Nov 11 in New York.
    await end_generation(database, "wf-1", datetime(2026, 11, 12, 3, 0, tzinfo=timezone.utc))
    since = month_start(datetime(2026, 11, 20, tzinfo=timezone.utc), "America/New_York")

    [row] = await workflow_costs(database, since)

    assert row["reset_on"] == "2026-11-11"


async def test_the_last_resets_are_each_workflows_latest_since_the_start(database):
    await end_generation(database, "wf-1", datetime(2026, 11, 5, tzinfo=timezone.utc), generation=1)
    await end_generation(database, "wf-1", RESET, generation=2)
    await end_generation(database, "wf-2", datetime(2026, 10, 20, tzinfo=timezone.utc))
    await end_generation(database, "wf-3", RESET)

    assert await last_resets(database, NOVEMBER) == {"wf-1": RESET, "wf-3": RESET}
    assert await last_resets(database, NOVEMBER, ["wf-3"]) == {"wf-3": RESET}


# ---- the month -------------------------------------------------------------


def test_the_month_starts_on_the_first_in_the_owners_zone():
    # 03:00 UTC on Nov 1 is still Oct 31 in New York.
    now = datetime(2026, 11, 1, 3, 0, tzinfo=timezone.utc)

    start = month_start(now, "America/New_York")

    assert start.date().isoformat() == "2026-10-01"
    assert start.astimezone(timezone.utc) == datetime(2026, 10, 1, 4, 0, tzinfo=timezone.utc)


def test_an_unset_zone_counts_in_utc():
    now = datetime(2026, 11, 1, 3, 0, tzinfo=timezone.utc)

    assert month_start(now, None) == datetime(2026, 11, 1, tzinfo=timezone.utc)


def test_an_unknown_zone_counts_in_utc():
    now = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)

    assert month_start(now, "Mars/Olympus") == datetime(2026, 11, 1, tzinfo=timezone.utc)


# ---- the commands ------------------------------------------------------------


@pytest.fixture
def served(monkeypatch, database):
    """The commands reading the test database."""
    monkeypatch.setattr(handlers, "_database", lambda: database)
    return database


async def test_the_run_costs_command_answers_the_runs(served):
    await add_model_cost(served, "wf", 0.5, chat_run_id="r_1")

    reply = await handlers.handle_get_chat_run_costs({"workflow_id": "wf"}, None)

    assert reply == {"success": True, "runs": {"r_1": 0.5}}


async def test_the_run_costs_command_needs_a_workflow(served):
    reply = await handlers.handle_get_chat_run_costs({}, None)

    assert reply == {"success": False, "error": "workflow_id required"}


async def test_the_run_costs_command_says_when_the_read_failed(monkeypatch):
    monkeypatch.setattr(handlers, "_database", lambda: SimpleNamespace(get_session=unavailable))

    reply = await handlers.handle_get_chat_run_costs({"workflow_id": "wf"}, None)

    assert reply["success"] is False


async def test_the_month_command_answers_the_total_and_each_employee(served):
    now = datetime.now(timezone.utc)
    this_month = {"model": now.replace(tzinfo=None), "api": now}
    await add_workflow(served, "wf-1", "Ava")
    await add_model_cost(served, "wf-1", 0.5, when=this_month, total_tokens=2000)
    await add_tool_cost(served, "wf-1", 0.25, when=this_month)
    await add_model_cost(served, None, 0.125, when=this_month)

    reply = await handlers.handle_get_workflow_costs({}, None)

    assert reply["success"] is True
    assert reply["since"] == month_start(now, None).date().isoformat()
    assert reply["total_cost"] == 0.875
    assert reply["workflows"] == [month_row("wf-1", "Ava", 0.75, 2000), month_row(None, None, 0.125)]


async def test_the_month_command_says_when_the_read_failed(monkeypatch):
    broken = SimpleNamespace(get_session=unavailable, get_user_settings=unavailable)
    monkeypatch.setattr(handlers, "_database", lambda: broken)

    reply = await handlers.handle_get_workflow_costs({}, None)

    assert reply["success"] is False
