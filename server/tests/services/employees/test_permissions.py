import pytest
from datetime import datetime, timezone
from types import SimpleNamespace

from models.employees import Employee, EmployeeGrant
from services.employees.builder import EDITOR_TEAM_BUILDER_VERSION
from services.employees.permissions import (
    assert_runtime_access, decide_access, editor_team_members, list_access, specialist_review_off,
)
from services.plugin.base import NodeUserError


async def install(database, *, parent_owner="owner", parent_id="bundle", leaf_parent="bundle"):
    async with database.get_session() as session:
        session.add(EmployeeGrant(id=parent_id, workflow_id="7", owner_id=parent_owner,
            capability="web_agent", member_id="7:ai_employee:1", limits={"approved": True, "purpose": "Research evidence"}))
        session.add(EmployeeGrant(id="tool", workflow_id="7", owner_id="owner", capability="httpRequest", member_id="7:web_agent:1",
            limits={"approved": True, "parent_grant_id": leaf_parent, "tool_node_id": "7:httpRequest:1"}))
        await session.commit()


async def use(database):
    await assert_runtime_access(database, "7", "7:httpRequest:1", "httpRequest", {"parent_node_id": "7:web_agent:1"})


async def test_bundle_revocation_disables_nested_tools_and_reallow_restores(real_database):
    await install(real_database)
    await use(real_database)
    assert not await decide_access(real_database, "bundle", "another-owner", False)
    await use(real_database)
    assert await decide_access(real_database, "bundle", "owner", False)
    with pytest.raises(NodeUserError, match="owner removed permission"):
        await use(real_database)
    assert await decide_access(real_database, "bundle", "owner", True)
    await use(real_database)


@pytest.mark.parametrize("parent_owner,leaf_parent", [("another-owner", "bundle"), ("owner", "missing"), ("owner", "tool")])
async def test_invalid_bundle_authority_is_blocked(real_database, parent_owner, leaf_parent):
    await install(real_database, parent_owner=parent_owner, leaf_parent=leaf_parent)
    with pytest.raises(NodeUserError):
        await use(real_database)


async def test_multilevel_parent_revocation_is_recursive(real_database):
    await install(real_database, leaf_parent="child-bundle")
    async with real_database.get_session() as session:
        session.add(EmployeeGrant(id="child-bundle", workflow_id="7", owner_id="owner", capability="web_agent", member_id="7:web_agent:1",
            limits={"approved": True, "parent_grant_id": "bundle"}))
        await session.commit()
    await use(real_database)
    await decide_access(real_database, "bundle", "owner", False)
    with pytest.raises(NodeUserError):
        await use(real_database)


async def test_legacy_without_managed_grants_keeps_runtime_behavior(real_database):
    await use(real_database)


async def test_access_listing_is_owner_scoped(real_database):
    await install(real_database)
    assert await list_access(real_database, "7", "another-owner") == []
    assert await list_access(real_database, "another-workflow", "owner") == []
    assert len(await list_access(real_database, "7", "owner")) == 2


@pytest.fixture
def permission_socket(real_database, monkeypatch):
    import core.container as container_module
    monkeypatch.setattr(container_module, "container", SimpleNamespace(database=lambda: real_database))
    return SimpleNamespace(scope={"path": "/ws/status"}, state=SimpleNamespace(user_id="owner"))


@pytest.mark.parametrize("allow", [True, False])
async def test_permission_handler_separates_grant_identity_from_transport_id(real_database, permission_socket, allow):
    from services.employees.handlers import handle_decide_employee_access
    await install(real_database)
    await decide_access(real_database, "bundle", "owner", not allow)
    async with real_database.get_session() as session:
        session.add(EmployeeGrant(id="transport-id", workflow_id="7", owner_id="owner", capability="calendar", limits={"approved": True}))
        await session.commit()
    result = await handle_decide_employee_access({"type": "decide_employee_access", "request_id": "transport-id",
        "access_request_id": "bundle", "allow": allow, "user_id": "another-owner"}, permission_socket)
    assert result == {"success": True}
    async with real_database.get_session() as session:
        grant = await session.get(EmployeeGrant, "bundle")
        assert grant.limits["approved"] is allow
        assert (grant.revoked_at is None) is allow
        assert (await session.get(EmployeeGrant, "transport-id")).limits["approved"] is True


async def test_permission_handler_keeps_legacy_direct_calls_but_never_uses_socket_correlation_as_grant(real_database, permission_socket):
    from services.employees.handlers import handle_decide_employee_access
    await install(real_database)
    assert await handle_decide_employee_access({"request_id": "bundle", "allow": False}, permission_socket) == {"success": True}
    assert await handle_decide_employee_access({"type": "decide_employee_access", "request_id": "bundle", "allow": True}, permission_socket) == {
        "success": False, "error": "invalid_request"}
    async with real_database.get_session() as session:
        assert (await session.get(EmployeeGrant, "bundle")).revoked_at is not None


async def test_permission_handler_enforces_owner_for_explicit_grant_identity(real_database, permission_socket):
    from services.employees.handlers import handle_decide_employee_access
    await install(real_database)
    permission_socket.state.user_id = "another-owner"
    assert await handle_decide_employee_access({"type": "decide_employee_access", "request_id": "transport-id",
        "access_request_id": "bundle", "allow": False, "user_id": "owner"}, permission_socket) == {"success": False, "error": "not_found"}
    async with real_database.get_session() as session:
        assert (await session.get(EmployeeGrant, "bundle")).revoked_at is None


# A hire wired as the editor wires an AI Employee: no team plan, three layers
# of teammates on the team handles, and two members of one type.
ROOT, ORCHESTRATOR, SPECIALIST = "7:ai_employee:1", "7:orchestrator_agent:1", "7:web_agent:1"
MANAGER, WORKER, OTHER_WORKER, OUTSIDER = "7:ai_employee:2", "7:aiAgent:1", "7:aiAgent:2", "7:orchestrator_agent:2"


def editor_team_graph() -> dict:
    def agent(node_id: str) -> dict:
        return {"id": node_id, "type": node_id.split(":")[1], "data": {"label": node_id}}

    def reports(member: str, manager: str) -> dict:
        return {"source": member, "sourceHandle": "output-top", "target": manager, "targetHandle": "input-teammates"}

    return {
        "nodes": [*map(agent, (ROOT, ORCHESTRATOR, SPECIALIST, MANAGER, WORKER, OTHER_WORKER, OUTSIDER)),
                  {"id": "7:taskManager:1", "type": "taskManager", "data": {}}],
        "edges": [reports(ORCHESTRATOR, ROOT), reports(SPECIALIST, ORCHESTRATOR), reports(MANAGER, ORCHESTRATOR),
                  reports(WORKER, MANAGER), reports(OTHER_WORKER, MANAGER),
                  # Neither a tool nor the AI Employee itself is a member.
                  reports("7:taskManager:1", ORCHESTRATOR), reports(ROOT, WORKER)],
    }


def editor_hire_row(**fields) -> SimpleNamespace:
    return SimpleNamespace(**{"team_plan": {}, "builder_version": EDITOR_TEAM_BUILDER_VERSION,
                              "node_roles": {"agent": ROOT, "talk_agent": ROOT}, **fields})


def test_an_editor_built_team_is_read_from_the_graph():
    assert editor_team_members(editor_hire_row(), editor_team_graph()) == (ROOT, {
        ORCHESTRATOR: ROOT, SPECIALIST: ORCHESTRATOR, MANAGER: ORCHESTRATOR, WORKER: MANAGER, OTHER_WORKER: MANAGER})
    # Its AI Employee replaced: no team. A plan, or an older single-agent
    # hire, is not built this way.
    assert editor_team_members(editor_hire_row(node_roles={"talk_agent": ORCHESTRATOR}), editor_team_graph()) == (None, {})
    assert editor_team_members(editor_hire_row(team_plan={"version": 3}), editor_team_graph()) is None
    assert editor_team_members(editor_hire_row(builder_version=EDITOR_TEAM_BUILDER_VERSION - 1), editor_team_graph()) is None
    assert editor_team_members(None, editor_team_graph()) is None


async def save_editor_hire(database, **fields) -> None:
    assert await database.save_workflow(workflow_id="7", name="Maya", slug="Maya_1", data=editor_team_graph())
    async with database.get_session() as session:
        session.add(Employee(id="employee", workflow_id="7", owner_id="owner", hire_state="ready",
                             **vars(editor_hire_row(**{"rules": {"ask_first": False}, **fields}))))
        await session.commit()


async def review_off(database, caller: str, operation: str, member: str) -> bool:
    async with database.get_session() as session:
        return await specialist_review_off(session, "7", caller, operation, member, "duckduckgoSearch")


@pytest.mark.parametrize("caller, operation, member, direct", [
    (ROOT, "add_tool", ORCHESTRATOR, True),
    (ROOT, "add_skill", WORKER, True),
    (ROOT, "add_subagent", ORCHESTRATOR, True),
    (ROOT, "add_subagent", MANAGER, True),
    # The AI Employee's own tools still wait, as a plan's Talk agent's do.
    (ROOT, "add_tool", ROOT, False),
    (ROOT, "add_subagent", SPECIALIST, False),
    (ROOT, "add_tool", OUTSIDER, False),
    (ROOT, "add_subagent", OUTSIDER, False),
    (ORCHESTRATOR, "add_tool", SPECIALIST, False),
    (ROOT, "apply_update", ORCHESTRATOR, False),
])
async def test_ask_first_off_lets_the_ai_employee_change_its_team_directly(real_database, caller, operation, member, direct):
    await save_editor_hire(real_database)

    assert await review_off(real_database, caller, operation, member) is direct


@pytest.mark.parametrize("fields", [{"rules": {"ask_first": True}}, {"builder_version": 1}])
async def test_asking_first_or_an_older_hire_waits_for_the_owner(real_database, fields):
    await save_editor_hire(real_database, **fields)

    assert not await review_off(real_database, ROOT, "add_tool", ORCHESTRATOR)


async def test_without_a_hire_or_after_a_decline_review_is_not_skipped(real_database):
    assert not await review_off(real_database, ROOT, "add_tool", ORCHESTRATOR)
    await save_editor_hire(real_database)
    async with real_database.get_session() as session:
        session.add(EmployeeGrant(id="declined", workflow_id="7", owner_id="owner", capability="duckduckgoSearch",
                                  member_id=ORCHESTRATOR, limits={"approved": False}, revoked_at=datetime.now(timezone.utc)))
        await session.commit()

    assert not await review_off(real_database, ROOT, "add_tool", ORCHESTRATOR)
    assert await review_off(real_database, ROOT, "add_tool", SPECIALIST)
