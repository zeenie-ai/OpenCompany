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
import time
from contextlib import ExitStack
from typing import Any, Callable, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import to_jsonable_python

from services.net import is_public_url
from services.plugin import NodeContext, NodeUserError, Operation

from .._base import CodeExecutorBase, CodeExecutorOutput


#: What a call may ask for on top of the read-only workspace. The approval
#: class of each is in services/approvals/classes.py.
CAPABILITIES: tuple[str, ...] = ("workspace_write", "http_get")

#: The standard-library modules the tool description and the missing-module
#: error name. A test imports each one in the sandbox, so the text cannot
#: promise a module the installed interpreter lacks.
MODULES: tuple[str, ...] = (
    "asyncio",
    "base64",
    "binascii",
    "bisect",
    "collections",
    "copy",
    "csv",
    "dataclasses",
    "datetime",
    "decimal",
    "fnmatch",
    "functools",
    "hashlib",
    "itertools",
    "json",
    "math",
    "os",
    "pathlib",
    "random",
    "re",
    "statistics",
    "sys",
    "time",
    "tomllib",
    "typing",
    "unicodedata",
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

NO_PACKAGES = (
    "This sandbox has only part of Python's standard library and no pip packages. "
    f"These modules import: {', '.join(MODULES)}."
)

NOT_PLAIN_DATA = (
    "The result must be plain data: numbers, text, lists and dicts. An object of a class, "
    "or bytes that are not text, cannot be returned: return a dict of its fields, or text."
)

WORKER_TIMED_OUT = "TimeoutError: the script ran past its time limit and its worker was stopped"


def _make_http_get(deadline: float, request_timeout: float = 15.0) -> Callable[[str], str]:
    """Return the ``http_get(url) -> str`` a script calls when it was granted.

    Synchronous: Monty calls a host function on the thread that runs the
    feed. A blocked URL or a non-2xx answer raises here, and the script sees
    an ordinary exception.

    ``deadline`` is the script's own, on ``time.monotonic()``. Monty does not
    count the time a script waits for the host, so a fetch gets what is left
    of the script's time, and none once it has passed.
    """
    import httpx

    def check(request: httpx.Request) -> None:
        # A request hook: httpx calls it before every request, each redirect hop included.
        ok, reason = is_public_url(str(request.url))
        if not ok:
            raise ValueError(f"http_get blocked: {reason}")

    def http_get(url: str) -> str:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("http_get: the script's time limit is used up")
        timeout = min(request_timeout, remaining)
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


def _with_stdout(message: str, printed: str) -> str:
    return f"{message}\n\nstdout before error:\n{printed}" if printed else message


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
    elif isinstance(exc, monty.MontyCrashedError) and exc.timed_out:
        message = WORKER_TIMED_OUT
    else:
        message = str(exc)
    return _with_stdout(message, printed)


def _run(monty: Any, params: "PythonExecutorParams", input_data: Dict[str, Any], workspace_dir: Optional[str]) -> Dict[str, Any]:
    """Run the script in a worker of its own and return its result.

    Blocks its thread while the worker runs. One pool and one session per
    call: nothing is shared between calls and nothing outlives this one.
    """
    printed = monty.CollectString()
    limits = {
        "max_feed_duration_secs": float(params.timeout),
        # Monty counts sleeping apart from computing, and without a limit.
        "max_total_sleep_secs": float(params.timeout),
        "max_memory": params.max_memory_mb * 1024 * 1024,
    }
    deadline = time.monotonic() + params.timeout
    functions = {"http_get": _make_http_get(deadline)} if "http_get" in params.capabilities else None
    mode = "read-write" if "workspace_write" in params.capabilities else "read-only"
    inputs = {"input_data": input_data, "workspace_dir": WORKSPACE if workspace_dir else ""}
    # What the script itself can cause: a syntax or runtime error, a value
    # that cannot cross into the sandbox, a worker it crashed or overran.
    # Any other Monty error is the sandbox failing, and is not caught.
    script_errors = (monty.MontySyntaxError, monty.MontyRuntimeError, monty.MontyConversionError, monty.MontyCrashedError)

    with ExitStack() as stack:
        mount = None
        if workspace_dir:
            # Closed with the call: an open mount keeps the folder from being renamed on Windows.
            mount = stack.enter_context(monty.MountDir(host_path=workspace_dir, virtual_path=WORKSPACE, mode=mode))
        pool = stack.enter_context(monty.Monty())
        session = stack.enter_context(pool.checkout(limits=limits, os_policy={"timezone": _host_timezone()}))
        session.feed_run(PRELUDE)
        try:
            last = session.feed_run(
                params.code,
                inputs=inputs,
                external_lookup=functions,
                print_callback=printed,
                mount=mount,
                cwd=WORKSPACE if mount else None,
            )
            output = session.feed_run("output")
        except script_errors as exc:
            raise NodeUserError(_failure(monty, exc, printed.output)) from exc
    try:
        # Dates, sets and decimals become their JSON forms here.
        result = to_jsonable_python(last if output is None else output)
    except ValueError as exc:
        raise NodeUserError(_with_stdout(NOT_PLAIN_DATA, printed.output)) from exc
    return {"output": result, "console_output": printed.output}


class PythonExecutorParams(BaseModel):
    code: str = Field(..., min_length=1, json_schema_extra={"editor": "code"})
    # Enforced by the sandbox, and by http_get for the time it waits.
    timeout: int = Field(
        default=30,
        ge=1,
        le=600,
        description=(
            "Seconds the script may compute, and may sleep, before it is stopped. "
            "http_get stops fetching at the same limit."
        ),
    )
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
        "Run Python in a sandbox for calculations, parsing and data processing. Only part of the "
        f"standard library exists here; these modules import: {', '.join(MODULES)}. Pip packages such "
        "as requests or pandas do not. Read upstream node outputs from `input_data`. Return the result "
        "by setting `output` or by ending with an expression; print() is captured. The workflow's "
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
