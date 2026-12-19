"""What a connected product can do, as plain functions: the MCP server's tools.

``app.py`` puts these on the MCP server; nothing here knows MCP. Each takes
the :class:`Caller` (who the access key acts as, and the name of the product
that holds it) and returns a plain dict, or raises :class:`ToolRefused` with
words for the product's model.

A product reaches the caller's employees whose Talk is on, and only those:
every tool finds the employee in that list before it does anything. A
message is sent as the owner's, into the employee's Talk thread, through the
same admission the app's message box uses
(``services/chat/handlers.send_owner_message``), so the employee's rules
(Ask first, the spend limit, one message at a time) hold as they do in the
app. The product's message never answers a call the employee holds for the
owner, and no tool here decides an approval.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.logging import get_logger
from models.chat import TERMINAL_STATES
from services.chat import handlers as chat_handlers
from services.chat import ledger
from services.employees.summaries import list_employee_summaries
from services.mcp_server.config import tools_setting

logger = get_logger(__name__)

#: ``meta.via.kind`` of a message a connected product sent.
VIA_KIND = "mcp"


@dataclass(frozen=True)
class Caller:
    """Who a request acts as (the principal that made the access key) and
    the product that holds the key (its name)."""

    owner_id: str
    product: str


class ToolRefused(Exception):
    """A request a tool cannot carry out, said to the product's model."""


def _clip(text: Any, limit: float) -> Tuple[str, bool]:
    """``text`` cut to ``limit`` characters, and whether it was cut."""
    words = str(text or "")
    most = int(limit)
    return (words, False) if len(words) <= most else (words[:most], True)


class EmployeeTools:
    """The tools, on a database and the credential service."""

    def __init__(self, database: Any, auth_service: Any) -> None:
        self.database = database
        self.auth_service = auth_service

    # ----- who a product reaches -----

    async def _team(self, caller: Caller) -> Tuple[List[Dict[str, Any]], int]:
        """The caller's employees a product may talk to, and how many more
        have Talk off."""
        summaries = await list_employee_summaries(self.database, auth_service=self.auth_service, owner_id=caller.owner_id)
        reachable = [summary for summary in summaries if (summary.get("talk") or {}).get("state") == "on"]
        return reachable, len(summaries) - len(reachable)

    async def _employee(self, caller: Caller, employee: Any) -> Dict[str, Any]:
        """The employee a request names, by id or by name."""
        wanted = str(employee or "").strip()
        if not wanted:
            raise ToolRefused("Say which employee: their id or name from list_employees.")
        team, _ = await self._team(caller)
        by_id = [summary for summary in team if summary["workflow_id"] == wanted]
        found = by_id or [summary for summary in team if str(summary.get("name") or "").casefold() == wanted.casefold()]
        if not found:
            raise ToolRefused(f"No employee called {wanted} can be reached here. Call list_employees to see who can.")
        if len(found) > 1:
            ids = ", ".join(sorted(summary["workflow_id"] for summary in found))
            raise ToolRefused(f"More than one employee is called {wanted}. Use an id instead: {ids}.")
        return found[0]

    @staticmethod
    def _card(summary: Dict[str, Any]) -> Dict[str, Any]:
        task = summary.get("task") or {}
        return {
            "id": summary["workflow_id"],
            "name": summary.get("name") or "",
            "role": summary.get("role") or "",
            "status": summary.get("status") or "",
            "doing": str(task.get("text") or ""),
        }

    # ----- the tools -----

    async def list_employees(self, caller: Caller) -> Dict[str, Any]:
        """The employees this product can talk to."""
        team, hidden = await self._team(caller)
        result: Dict[str, Any] = {"employees": [self._card(summary) for summary in team]}
        if hidden:
            result["note"] = f"{hidden} more {'employee has' if hidden == 1 else 'employees have'} Talk turned off and can't be reached here."
        return result

    async def send_message(self, caller: Caller, employee: Any, message: Any) -> Dict[str, Any]:
        """Send an employee a message for the owner and wait for the answer."""
        text = str(message or "").strip() if isinstance(message, str) else ""
        if not text:
            raise ToolRefused("The message is empty.")
        if len(text) > int(tools_setting("message_max_chars")):
            raise ToolRefused(f"Keep the message under {int(tools_setting('message_max_chars'))} characters.")
        summary = await self._employee(caller, employee)
        name = summary.get("name") or "The employee"
        sent = await chat_handlers.send_owner_message(
            {"message": text, "session_id": summary["workflow_id"]},
            caller.owner_id,
            via={"kind": VIA_KIND, "name": caller.product},
            answers_held_calls=False,
        )
        who = {"employee": {"id": summary["workflow_id"], "name": name}}
        if not sent.get("success"):
            error = sent.get("error")
            if error == "run_in_progress":
                return {
                    **who,
                    "status": "busy",
                    "run_id": sent.get("run_id"),
                    "note": f"{name} is still answering an earlier message, so this one was not sent. "
                    "Call get_reply with this run_id to wait for that answer, then send again.",
                }
            if error == "not_running":
                raise ToolRefused(f"{name} isn't running. The owner can start them in OpenCompany.")
            if error == "engine_unavailable":
                raise ToolRefused("OpenCompany can't deliver messages right now. Try again in a moment.")
            if error == "invalid_request":
                raise ToolRefused(str(sent.get("detail") or "The message was refused."))
            if error == "access_denied":
                raise ToolRefused(f"No employee called {name} can be reached here.")
            raise ToolRefused("The message couldn't be saved. Try again.")
        run_id = sent.get("run_id")
        if not run_id:
            return {**who, "status": "sent", "note": f"The message was saved, but {name} is not set up to answer in Talk."}
        if sent.get("delivery") == "queued":
            return {**who, "status": "queued", "run_id": run_id, "note": self._waits(name)}
        return {**who, **await self._outcome(run_id, name)}

    @staticmethod
    def _waits(name: str) -> str:
        return f"{name} is paused. The message waits and is answered once the owner resumes them in OpenCompany."

    async def get_reply(self, caller: Caller, run_id: Any) -> Dict[str, Any]:
        """Wait for a run started earlier and return its answer."""
        wanted = str(run_id or "").strip()
        run = await ledger.get_run(self.database, wanted) if wanted else None
        team, _ = await self._team(caller)
        summary = next((item for item in team if run is not None and item["workflow_id"] == run.session_id), None)
        if run is None or summary is None:
            raise ToolRefused("No such run. Use the run_id that send_message returned.")
        name = summary.get("name") or "The employee"
        return {"employee": {"id": summary["workflow_id"], "name": name}, **await self._outcome(run.run_id, name)}

    async def get_conversation(self, caller: Caller, employee: Any, limit: Any = None) -> Dict[str, Any]:
        """The latest messages between the owner and an employee."""
        summary = await self._employee(caller, employee)
        most = int(tools_setting("conversation_max"))
        count = int(tools_setting("conversation_default"))
        if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0:
            count = min(limit, most)
        try:
            rows = await chat_handlers.shown_messages(self.database, summary["workflow_id"])
        except Exception:  # noqa: BLE001 - a failed read is said, never shown as an empty thread
            logger.warning("A conversation could not be read for a connected product", exc_info=True)
            raise ToolRefused("The conversation couldn't be read. Try again.") from None
        messages = []
        for row in rows[-count:]:
            text, cut = _clip(row.get("message"), tools_setting("conversation_text_max_chars"))
            message: Dict[str, Any] = {
                "from": "owner" if row.get("role") == "user" else "employee",
                "text": text,
                "sent_at": row.get("timestamp"),
            }
            via = (row.get("meta") or {}).get("via")
            if isinstance(via, dict) and via.get("name"):
                message["sent_through"] = str(via["name"])
            if cut:
                message["cut_short"] = True
            messages.append(message)
        return {
            "employee": {"id": summary["workflow_id"], "name": summary.get("name") or ""},
            "messages": messages,
            "earlier_messages": max(0, len(rows) - len(messages)),
        }

    # ----- a run's answer -----

    async def _outcome(self, run_id: str, name: str) -> Dict[str, Any]:
        """How a run stands once it ended, or after ``tools.reply_wait_s``."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + tools_setting("reply_wait_s")
        while True:
            run = await ledger.get_run(self.database, run_id)
            if run is None:
                raise ToolRefused("That conversation was cleared, so there is no answer to wait for.")
            # A queued run starts only when the owner resumes the employee:
            # waiting here would not see it.
            if run.state in TERMINAL_STATES or run.state == "queued" or loop.time() >= deadline:
                break
            await asyncio.sleep(tools_setting("reply_poll_s"))

        result: Dict[str, Any] = {"run_id": run.run_id}
        if run.state == "queued":
            result.update(status="queued", note=self._waits(name))
            return result
        if run.state not in TERMINAL_STATES:
            done = [str(step.get("name")) for step in (run.steps or []) if step.get("name")]
            result.update(
                status="working",
                note=f"{name} is still working on it. Call get_reply with this run_id to keep waiting.",
            )
            if done:
                result["steps_so_far"] = done
            return result
        saved = await ledger.saved_message(self.database, ledger.reply_uid(run.run_id))
        reply, cut = _clip(saved.message if saved is not None else "", tools_setting("reply_max_chars"))
        if run.state == "error":
            result.update(status="failed", error=str(run.error or "The run failed."))
            hint = (run.result or {}).get("hint")
            if hint:
                result["hint"] = str(hint)
            return result
        result.update(status="stopped" if run.state == "stopped" else "answered", reply=reply)
        if cut:
            result["cut_short"] = True
        if not reply and run.state != "stopped":
            result["note"] = f"{name} finished without writing a reply. Read get_conversation for what they posted since."
        return result


__all__ = ["Caller", "EmployeeTools", "ToolRefused", "VIA_KIND"]
