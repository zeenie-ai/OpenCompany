"""Python Executor: sandboxed Python on Pydantic's Monty interpreter.

Code runs in a Monty worker process: a Python subset with enforced time and
memory limits and no filesystem, network or environment of its own. What a
script reaches is decided here:

- the workflow's workspace folder, mounted read-only at ``/workspace``, which
  is also the working directory, so the relative paths the file tools show
  work as they are;
- ``workspace_write``: the same mount, writable;
- ``http_get``: a host function that fetches public http(s) URLs.

Scripts written for the earlier in-process executor keep working: its names
(``math``, ``json``, ``datetime``, ``timedelta``, ``re``, ``random``,
``Counter``, ``defaultdict``) are there without an import, and the result is
the ``output`` variable. A script that sets no ``output`` returns its last
expression.

``pydantic_monty`` is imported inside the operation, so the server starts and
registers every other node on a platform that has no wheel for it.
"""

from __future__ import annotations

import datetime
from contextlib import ExitStack
from typing import Any, Callable, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import PydanticSerializationError, to_jsonable_python

from services.net import is_public_url
from services.plugin import NodeContext, NodeUserError, Operation

from .._base import CodeExecutorBase, CodeExecutorOutput


#: What a call may ask for on top of the read-only workspace. The approval
#: class of each is in services/approvals/classes.py.
CAPABILITIES: tuple[str, ...] = ("workspace_write", "http_get")

#: The standard-library modules the tool description names. A test imports
#: each one in the sandbox, so the text cannot promise a module it lacks.
COMMON_MODULES: tuple[str, ...] = (
    "json",
    "re",
    "math",
    "datetime",
    "collections",
    "itertools",
    "functools",
    "statistics",
    "csv",
    "base64",
    "hashlib",
    "random",
    "time",
    "decimal",
    "pathlib",
)

#: Where the workspace folder is mounted, and the script's working directory.
WORKSPACE = "/workspace"

#: Fed to the session before the script, as a feed of its own so the line
#: numbers of an error are the script's.
PRELUDE = (
    "import math, json, datetime, re, random\n"
    "from datetime import timedelta\n"
    "from collections import Counter, defaultdict\n"
    "output = None\n"
)

NO_PACKAGES = "This sandbox imports only part of Python's standard library, and no pip packages."

NOT_PLAIN_DATA = (
    "The result must be plain data: numbers, text, lists and dicts. "
    "An object of a class cannot be returned; return a dict of its fields."
)


def _make_http_get(timeout: float = 15.0) -> Callable[[str], str]:
    """Return the ``http_get(url) -> str`` a script calls when it was granted.

    Synchronous: Monty calls a host function on the thread that runs the
    feed. A blocked URL or a non-2xx answer raises here, and the script sees
    an ordinary exception.
    """
    import httpx

    def check(request: httpx.Request) -> None:
        # A request hook: httpx calls it before every request, each redirect hop included.
        ok, reason = is_public_url(str(request.url))
        if not ok:
            raise ValueError(f"http_get blocked: {reason}")

    def http_get(url: str) -> str:
        with httpx.Client(timeout=timeout, follow_redirects=True, event_hooks={"request": [check]}) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.text

    return http_get


def _host_timezone() -> Dict[str, Any]:
    """The host's current UTC offset, so a naive ``datetime.now()`` and
    ``date.today()`` in the sandbox are the machine's own. Monty's default
    is UTC."""
    local = datetime.datetime.now().astimezone()
    return {"offset_seconds": int(local.utcoffset().total_seconds()), "name": local.tzname()}


def _failure(monty: Any, exc: Exception, printed: str) -> str:
    """What went wrong, read from the exception Monty raised: Python's own
    exception type and message, the line, and what the script had printed."""
    if isinstance(exc, (monty.MontyRuntimeError, monty.MontySyntaxError)):
        inner = exc.exception()
        frames = exc.traceback()
        where = f" at line {frames[-1].line}" if frames else ""
        message = f"{type(inner).__name__}{where}: {exc.display('msg')}"
        if isinstance(inner, ModuleNotFoundError):
            message = f"{message}\n\n{NO_PACKAGES}"
    else:
        message = str(exc)
    if printed:
        message = f"{message}\n\nstdout before error:\n{printed}"
    return message


def _run(monty: Any, params: "PythonExecutorParams", input_data: Dict[str, Any], workspace_dir: Optional[str]) -> Dict[str, Any]:
    """Run the script in a worker of its own and return its result.

    Blocks its thread while the worker runs. One pool and one session per
    call: nothing is shared between calls and nothing outlives this one.
    """
    printed = monty.CollectString()
    limits = {"max_feed_duration_secs": float(params.timeout), "max_memory": params.max_memory_mb * 1024 * 1024}
    functions = {"http_get": _make_http_get()} if "http_get" in params.capabilities else None
    mode = "read-write" if "workspace_write" in params.capabilities else "read-only"
    inputs = {"input_data": input_data, "workspace_dir": WORKSPACE if workspace_dir else ""}

    with ExitStack() as stack:
        mount = None
        if workspace_dir:
            # Closed with the call: an open mount keeps the folder from being renamed on Windows.
            mount = stack.enter_context(monty.MountDir(host_path=workspace_dir, virtual_path=WORKSPACE, mode=mode))
        pool = stack.enter_context(monty.Monty())
        session = stack.enter_context(pool.checkout(limits=limits, os_policy={"timezone": _host_timezone()}))
        try:
            session.feed_run(PRELUDE)
            last = session.feed_run(
                params.code,
                inputs=inputs,
                external_lookup=functions,
                print_callback=printed,
                mount=mount,
                cwd=WORKSPACE if mount else None,
            )
            output = session.feed_run("output")
        except monty.MontyError as exc:
            raise NodeUserError(_failure(monty, exc, printed.output)) from exc
    try:
        # Dates, sets and decimals become their JSON forms here.
        result = to_jsonable_python(last if output is None else output)
    except PydanticSerializationError as exc:
        raise NodeUserError(NOT_PLAIN_DATA) from exc
    return {"output": result, "console_output": printed.output}


class PythonExecutorParams(BaseModel):
    code: str = Field(..., min_length=1, json_schema_extra={"editor": "code"})
    # Both limits are enforced by the sandbox.
    timeout: int = Field(default=30, ge=1, le=600, description="Seconds the script may run before it is stopped.")
    max_memory_mb: int = Field(default=256, ge=16, le=2048, description="Memory the script may use, in MB.")
    capabilities: list[str] = Field(
        default_factory=list,
        description=(
            "What the script may do besides computing and reading the workspace: "
            "'workspace_write' to write files there, 'http_get' to fetch public web pages."
        ),
        json_schema_extra={"enum_values": list(CAPABILITIES)},
    )

    model_config = ConfigDict(extra="allow")


class PythonExecutorNode(CodeExecutorBase):
    type = "pythonExecutor"
    display_name = "Python Executor"
    subtitle = "Run Python"
    description = "Run Python in a sandbox for calculations, data processing and work on the workflow's files"
    tool_name = "python_code"
    tool_description = (
        "Run Python in a sandbox for calculations, parsing and data processing. Standard-library "
        f"imports work ({', '.join(COMMON_MODULES)} and others); pip packages such as requests or "
        "pandas do not exist here. Read upstream node outputs from `input_data`. Return the result by "
        "setting `output` or by ending with an expression; print() is captured. The workflow's "
        "workspace files are readable by relative path, for example open('data/result.json'). "
        "Optional `capabilities`: 'workspace_write' to write files there, 'http_get' to call "
        "http_get(url) on public web pages. Nothing else on the computer is reachable: no shell, "
        "no environment variables, no other files."
    )

    Params = PythonExecutorParams
    Output = CodeExecutorOutput

    @Operation("execute")
    async def execute_op(self, ctx: NodeContext, params: PythonExecutorParams) -> Any:
        """Run the script in the sandbox.

        ``input_data`` is the connected outputs of upstream nodes. The result
        is the script's ``output`` variable, or its last expression when it
        sets none, and ``console_output`` is what it printed.
        """
        import asyncio

        if not params.code.strip():
            raise NodeUserError("No code provided")
        unknown = sorted(set(params.capabilities) - set(CAPABILITIES))
        if unknown:
            raise NodeUserError(f"Unknown capability {unknown}. Available: {list(CAPABILITIES)}")
        if "workspace_write" in params.capabilities and not ctx.workspace_dir:
            raise NodeUserError("workspace_write was requested, but this run has no workspace folder.")
        try:
            import pydantic_monty as monty
        except ImportError as exc:
            raise NodeUserError(
                "The Python sandbox is unavailable: pydantic-monty is not installed for this platform."
            ) from exc

        input_data = ctx.raw.get("connected_outputs") or {}
        # The worker runs the script; this thread only waits for it, off the event loop.
        return await asyncio.to_thread(_run, monty, params, input_data, ctx.workspace_dir)
