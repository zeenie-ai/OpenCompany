"""The Python Executor runs scripts in Monty's sandbox.

These tests drive the node through NodeExecutor against the real
interpreter: what a script can import, what it can reach, what stops it, and
what comes back.
"""

from __future__ import annotations

import datetime
import json
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
import respx

from nodes.code import python_executor
from nodes.code.python_executor import (
    MODULES,
    NAME_NOT_DEFINED,
    NO_PACKAGES,
    NOT_PLAIN_DATA,
    RESULT_TOO_LARGE,
    PythonExecutorNode,
    _make_http_get,
)


pytestmark = pytest.mark.node_contract

SERVER_DIR = Path(__file__).resolve().parents[2]

# An error the script itself caused, as the node words it.
SCRIPT_ERROR = re.compile(r"^\w+Error at line \d+: ")


class Drip(httpx.SyncByteStream):
    """A body that arrives in pieces, with a pause before each. It ends, so a
    fetch that is not cut off finishes and fails its test instead of hanging it."""

    def __init__(self, pieces: int, pause: float = 0.0):
        self.pieces = pieces
        self.pause = pause

    def __iter__(self):
        for _ in range(self.pieces):
            time.sleep(self.pause)
            yield b"x" * 1024


async def run(harness, code, *, workspace=None, **params):
    context = harness.build_context(workspace_dir=str(workspace)) if workspace else None
    return await harness.execute("pythonExecutor", {"code": code, **params}, context=context)


def output_of(harness, result):
    harness.assert_envelope(result, success=True)
    return result["result"]["output"]


def error_of(harness, result):
    harness.assert_envelope(result, success=False)
    assert result.get("error_type") == "NodeUserError"
    return result["error"]


@pytest.fixture
def public_host(monkeypatch):
    """Make ``public.example`` resolve to a public address; an address stands for itself."""

    def getaddrinfo(host, port, *args, **kwargs):
        address = {"public.example": "93.184.216.34"}.get(host, host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))]

    monkeypatch.setattr("services.net.socket.getaddrinfo", getaddrinfo)


class TestImports:
    @pytest.mark.parametrize("module", MODULES)
    async def test_each_module_the_node_names_imports(self, harness, module):
        result = await run(harness, f"import {module}\noutput = 'imported'")
        assert output_of(harness, result) == "imported"

    def test_the_description_the_error_and_the_skill_name_those_modules(self):
        listed = ", ".join(MODULES)
        assert listed in PythonExecutorNode.tool_description
        assert listed in NO_PACKAGES
        skill = (SERVER_DIR / "skills" / "coding_agent" / "python-skill" / "SKILL.md").read_text(encoding="utf-8")
        assert ", ".join(f"`{module}`" for module in MODULES) in skill
        # The skill gives the limit on host calls as a number, and the error a script gets at it.
        assert f"{python_executor.MAX_HOST_CALLS:,} file operations" in skill
        assert f"`suspension limit {python_executor.MAX_HOST_CALLS} exceeded`" in skill

    async def test_a_pip_package_is_refused_with_the_modules_that_import(self, harness):
        error = error_of(harness, await run(harness, "import requests"))
        assert error.startswith("ModuleNotFoundError at line 1: ")
        assert "requests" in error
        assert error.endswith(NO_PACKAGES)


class TestRecordedFailures:
    """The shapes of script that failed on the earlier executor."""

    async def test_weekday_and_strftime(self, harness):
        code = (
            "import datetime\n"
            "day = datetime.date(2026, 3, 4)\n"
            "monday = day - datetime.timedelta(days=day.weekday())\n"
            "output = [day.strftime('%A'), monday.isoformat()]\n"
        )
        assert output_of(harness, await run(harness, code)) == ["Wednesday", "2026-03-02"]

    async def test_timestamps_to_utc_strings(self, harness):
        code = (
            "import datetime\n"
            "rows = []\n"
            "for stamp in [1700003600, 1700000000]:\n"
            "    moment = datetime.datetime.fromtimestamp(stamp, datetime.timezone.utc)\n"
            "    rows.append(moment.strftime('%Y-%m-%d %H:%M'))\n"
            "output = sorted(rows)\n"
        )
        assert output_of(harness, await run(harness, code)) == ["2023-11-14 22:13", "2023-11-14 23:13"]

    async def test_reads_a_saved_json_file_and_walks_it(self, harness, tmp_path):
        (tmp_path / "saved").mkdir()
        (tmp_path / "saved" / "result.json").write_text(json.dumps({"data": {"items": [{"id": 1}, {"id": 2}]}}), encoding="utf-8")
        code = (
            "import json\n"
            "from pathlib import Path\n"
            "lists = []\n"
            "def walk(value, path=''):\n"
            "    if isinstance(value, dict):\n"
            "        for key, item in value.items():\n"
            "            walk(item, path + '/' + key)\n"
            "    elif isinstance(value, list):\n"
            "        lists.append([path, len(value)])\n"
            "for name in sorted(Path('saved').glob('*.json')):\n"
            "    walk(json.load(open(name, encoding='utf-8')))\n"
            "output = lists\n"
        )
        assert output_of(harness, await run(harness, code, workspace=tmp_path)) == [["/data/items", 2]]


class TestEarlierScripts:
    """Scripts written for the in-process executor: its names need no import
    and the result is the ``output`` variable."""

    async def test_the_injected_names_need_no_import(self, harness):
        code = (
            "random.seed(7)\n"
            "output = {\n"
            "    'root': math.sqrt(16),\n"
            "    'parsed': json.loads('[1, 2]'),\n"
            "    'year': datetime.date(2026, 1, 2).year,\n"
            "    'days': timedelta(days=3).days,\n"
            "    'words': re.findall(r'[a-z]+', 'ab cd'),\n"
            "    'pick': random.randint(1, 1),\n"
            "    'counts': dict(Counter('aab')),\n"
            "    'groups': dict(defaultdict(list, a=[1])),\n"
            "}\n"
        )
        assert output_of(harness, await run(harness, code)) == {
            "root": 4.0,
            "parsed": [1, 2],
            "year": 2026,
            "days": 3,
            "words": ["ab", "cd"],
            "pick": 1,
            "counts": {"a": 2, "b": 1},
            "groups": {"a": [1]},
        }

    async def test_the_last_expression_is_returned_when_output_is_not_set(self, harness):
        result = await run(harness, "print('working')\ntotal = 40\ntotal + 2")
        assert output_of(harness, result) == 42
        assert result["result"]["console_output"] == "working\n"

    async def test_output_wins_over_the_last_expression(self, harness):
        assert output_of(harness, await run(harness, "output = 'variable'\n'expression'")) == "variable"

    async def test_a_script_cannot_change_what_other_nodes_read(self, harness):
        upstream = {"source::output_main": {"items": [1]}}
        nodes = [{"id": "py", "type": "pythonExecutor"}, {"id": "source", "type": "start"}]
        edges = [{"source": "source", "target": "py", "sourceHandle": "output-main"}]
        result = await harness.execute(
            "pythonExecutor",
            {"code": "input_data['start']['items'].append(2)\noutput = input_data['start']['items']"},
            node_id="py",
            upstream_outputs=upstream,
            nodes=nodes,
            edges=edges,
        )
        assert output_of(harness, result) == [1, 2]
        assert upstream["source::output_main"] == {"items": [1]}


class TestResults:
    async def test_dates_sets_and_decimals_come_back_as_json(self, harness):
        code = (
            "import decimal\n"
            "output = {\n"
            "    'when': datetime.datetime(2026, 1, 2, 3, 4),\n"
            "    'ids': {7},\n"
            "    'price': decimal.Decimal('1.5'),\n"
            "    'pair': (1, 2),\n"
            "}\n"
        )
        assert output_of(harness, await run(harness, code)) == {
            "when": "2026-01-02T03:04:00",
            "ids": [7],
            "price": "1.5",
            "pair": [1, 2],
        }

    async def test_an_object_of_a_class_is_not_a_result(self, harness):
        code = "class Point:\n    def __init__(self):\n        self.x = 1\noutput = {'point': Point()}"
        assert error_of(harness, await run(harness, code)) == NOT_PLAIN_DATA

    async def test_bytes_that_are_not_text_are_not_a_result(self, harness):
        code = "import hashlib\nprint('hashing')\noutput = hashlib.sha256(b'x').digest()"
        error = error_of(harness, await run(harness, code))
        assert error == f"{NOT_PLAIN_DATA}\n\nstdout before error:\nhashing\n"

    async def test_a_result_that_names_one_list_many_times_over_is_refused(self, harness):
        # A few hundred bytes in the sandbox, about six million values written out.
        code = "print('built')\nshared = [1]\nfor _ in range(21):\n    shared = [shared, shared]\noutput = shared"
        error = error_of(harness, await run(harness, code))
        assert error == f"{RESULT_TOO_LARGE}\n\nstdout before error:\nbuilt\n"


class TestLimits:
    async def test_a_loop_is_stopped_at_the_timeout(self, harness):
        # A long loop and not an endless one: a limit that is not applied fails this test and cannot hang it.
        code = "for _ in range(2000000000):\n    pass\noutput = 'ran through the limit'"
        error = error_of(harness, await run(harness, code, timeout=1))
        assert error.startswith("TimeoutError")

    async def test_sleeping_is_stopped_at_the_timeout(self, harness):
        # Twenty seconds of sleep at most, so a limit that is not applied fails this test and cannot hang it.
        code = "import time\nfor _ in range(20):\n    time.sleep(1)\noutput = 'slept through the limit'"
        error = error_of(harness, await run(harness, code, timeout=1))
        assert error.startswith("TimeoutError")

    async def test_a_sleep_longer_than_the_timeout_fails_at_once(self, harness):
        # Monty's own cap would cut this sleep to ten seconds and return as if it had slept in full.
        started = time.monotonic()
        error = error_of(harness, await run(harness, "import time\ntime.sleep(30)\noutput = 'slept'", timeout=11))
        assert error.startswith("TimeoutError at line 2: ")
        assert time.monotonic() - started < 8

    def test_a_fetch_after_the_scripts_time_is_refused(self):
        with respx.mock:
            page = respx.get("https://public.example/data").mock(return_value=httpx.Response(200, text="late"))
            with pytest.raises(TimeoutError):
                _make_http_get(time.monotonic() - 1)("https://public.example/data")
        assert not page.called

    def test_an_answer_that_keeps_coming_is_cut_off_at_the_scripts_time(self, public_host):
        with respx.mock:
            respx.get("https://public.example/slow").mock(return_value=httpx.Response(200, stream=Drip(pieces=500, pause=0.01)))
            started = time.monotonic()
            with pytest.raises(TimeoutError, match="time limit is used up"):
                _make_http_get(time.monotonic() + 0.3)("https://public.example/slow")
        assert time.monotonic() - started < 4

    async def test_a_slow_fetch_ends_with_the_scripts_timeout(self, harness, public_host):
        with respx.mock:
            respx.get("https://public.example/slow").mock(return_value=httpx.Response(200, stream=Drip(pieces=500, pause=0.01)))
            code = "output = len(http_get('https://public.example/slow'))"
            error = error_of(harness, await run(harness, code, capabilities=["http_get"], timeout=1))
        assert error.startswith("TimeoutError at line 1: http_get: the script's time limit is used up")

    def test_an_answer_over_the_size_limit_is_refused(self, public_host, monkeypatch):
        monkeypatch.setattr(python_executor, "MEDIA_MAX_READ_BYTES", 4096)
        with respx.mock:
            respx.get("https://public.example/big").mock(return_value=httpx.Response(200, stream=Drip(pieces=64)))
            with pytest.raises(ValueError, match="http_get: the answer is larger than"):
                _make_http_get(time.monotonic() + 30)("https://public.example/big")

    async def test_memory_is_capped(self, harness):
        code = "blocks = []\nwhile True:\n    blocks.append('a' * 100000)"
        error = error_of(harness, await run(harness, code, max_memory_mb=16))
        assert error.startswith("MemoryError")

    async def test_file_operations_are_counted_and_capped(self, harness, tmp_path, monkeypatch):
        monkeypatch.setattr(python_executor, "MAX_HOST_CALLS", 50)
        code = "import os\nfor _ in range(200):\n    os.path.exists('note.txt')\noutput = 'ran through the limit'"
        error = error_of(harness, await run(harness, code, workspace=tmp_path))
        assert error.startswith("RuntimeError")
        assert "suspension limit 50 exceeded" in error

    async def test_more_rows_than_montys_own_limit_can_be_written_one_by_one(self, harness, tmp_path):
        code = (
            "with open('rows.txt', 'w') as rows:\n"
            "    for number in range(1500):\n"
            "        rows.write(str(number) + '\\n')\n"
            "output = len(open('rows.txt').read().splitlines())\n"
        )
        result = await run(harness, code, workspace=tmp_path, capabilities=["workspace_write"])
        assert output_of(harness, result) == 1500


class TestNothingElseIsReachable:
    @pytest.mark.parametrize(
        "code",
        [
            "import subprocess",
            "import socket",
            "import os\nos.system('echo reached')",
            "import os\noutput = os.environ['PATH']",
            "import os\noutput = os.getenv('PATH')",
        ],
        ids=["subprocess", "socket", "os.system", "os.environ", "os.getenv"],
    )
    async def test_the_host_is_out_of_reach(self, harness, tmp_path, code):
        assert SCRIPT_ERROR.match(error_of(harness, await run(harness, code, workspace=tmp_path)))

    async def test_a_file_outside_the_workspace_cannot_be_read(self, harness, tmp_path):
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        outside = tmp_path / "outside.txt"
        outside.write_text("kept on the host", encoding="utf-8")
        for path in ("../outside.txt", "/outside.txt", str(outside)):
            error = error_of(harness, await run(harness, f"output = open({path!r}).read()", workspace=workspace))
            assert SCRIPT_ERROR.match(error), path
            assert "kept on the host" not in error

    async def test_the_workspace_is_read_only_without_the_grant(self, harness, tmp_path):
        error = error_of(harness, await run(harness, "open('note.txt', 'w').write('x')", workspace=tmp_path))
        assert error.startswith("PermissionError at line 1: ")
        assert not (tmp_path / "note.txt").exists()

    async def test_no_workspace_means_no_files(self, harness):
        error = error_of(harness, await run(harness, "open('note.txt').read()"))
        assert error.startswith("PermissionError at line 1: ")


class TestGrants:
    async def test_workspace_files_are_read_by_relative_path(self, harness, tmp_path):
        (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
        code = "import os\noutput = [open('note.txt').read(), os.listdir('.'), workspace_dir]"
        assert output_of(harness, await run(harness, code, workspace=tmp_path)) == ["hello", ["note.txt"], "/workspace"]

    async def test_workspace_write_leaves_the_file_on_disk(self, harness, tmp_path):
        result = await run(harness, "open('note.txt', 'w').write('saved')", workspace=tmp_path, capabilities=["workspace_write"])
        harness.assert_envelope(result, success=True)
        assert (tmp_path / "note.txt").read_text(encoding="utf-8") == "saved"

    async def test_text_is_utf8_by_the_calls_the_description_names(self, harness, tmp_path):
        # What the tool description and the skill tell a model about text files:
        # the open() they name, and the Path calls without an encoding.
        skill = (SERVER_DIR / "skills" / "coding_agent" / "python-skill" / "SKILL.md").read_text(encoding="utf-8")
        assert "open(path, encoding='utf-8')" in PythonExecutorNode.tool_description
        assert "`open(path, encoding='utf-8')`" in skill
        text = "caf\u00e9 \u65e5\u672c\u8a9e \u20ac"
        (tmp_path / "in.txt").write_bytes(text.encode("utf-8"))
        code = (
            "from pathlib import Path\n"
            "read = [open('in.txt', encoding='utf-8').read(), Path('in.txt').read_text()]\n"
            "open('opened.txt', 'w', encoding='utf-8').write(read[0])\n"
            "Path('pathed.txt').write_text(read[1])\n"
            "output = read\n"
        )
        result = await run(harness, code, workspace=tmp_path, capabilities=["workspace_write"])
        assert output_of(harness, result) == [text, text]
        assert (tmp_path / "opened.txt").read_bytes() == text.encode("utf-8")
        assert (tmp_path / "pathed.txt").read_bytes() == text.encode("utf-8")

    async def test_a_file_that_is_not_utf8_is_read_as_bytes(self, harness, tmp_path):
        # The way the skill gives for a file in another encoding.
        (tmp_path / "old.txt").write_bytes(b"caf\xe9")
        code = "output = open('old.txt', 'rb').read().decode('utf-8', errors='replace')"
        assert output_of(harness, await run(harness, code, workspace=tmp_path)) == "caf\ufffd"

    async def test_workspace_write_needs_a_workspace(self, harness):
        error = error_of(harness, await run(harness, "1", capabilities=["workspace_write"]))
        assert "no workspace folder" in error

    async def test_an_unknown_capability_is_rejected(self, harness):
        error = error_of(harness, await run(harness, "1", capabilities=["shell"]))
        assert "Unknown capability ['shell']" in error
        assert "http_get" in error

    async def test_http_get_fetches_a_public_page(self, harness, public_host):
        with respx.mock:
            respx.get("https://public.example/data").mock(return_value=httpx.Response(200, text="page body"))
            result = await run(harness, "output = http_get('https://public.example/data')", capabilities=["http_get"])
        assert output_of(harness, result) == "page body"

    async def test_http_get_refuses_a_private_address(self, harness, public_host):
        result = await run(harness, "output = http_get('http://127.0.0.1/admin')", capabilities=["http_get"])
        assert "http_get blocked" in error_of(harness, result)

    async def test_an_error_answer_raises_in_the_script(self, harness, public_host):
        code = "try:\n    http_get('https://public.example/missing')\nexcept Exception as error:\n    output = str(error)"
        with respx.mock:
            respx.get("https://public.example/missing").mock(return_value=httpx.Response(404))
            result = await run(harness, code, capabilities=["http_get"])
        assert "404" in output_of(harness, result)

    async def test_http_get_does_not_exist_without_the_grant(self, harness):
        error = error_of(harness, await run(harness, "http_get('https://public.example/data')"))
        assert error.startswith("NameError at line 1: ")
        # The note says how to get it: by asking for the capability.
        assert NAME_NOT_DEFINED in error

    def test_a_redirect_to_cloud_metadata_is_refused(self, public_host):
        location = "http://169.254.169.254/latest/meta-data/"
        with respx.mock:
            respx.get("https://public.example/data").mock(return_value=httpx.Response(302, headers={"location": location}))
            metadata = respx.get(location).mock(return_value=httpx.Response(200, text="secret"))

            with pytest.raises(ValueError, match="http_get blocked: blocked non-public address 169.254.169.254"):
                _make_http_get(time.monotonic() + 30)("https://public.example/data")

        assert not metadata.called


class TestErrors:
    async def test_the_error_names_the_line_and_keeps_what_was_printed(self, harness):
        error = error_of(harness, await run(harness, "print('before')\nvalue = 1\nint('boom')"))
        assert error.startswith("ValueError at line 3: ")
        assert "boom" in error
        assert error.endswith("stdout before error:\nbefore\n")

    async def test_a_syntax_error_names_its_line(self, harness):
        error = error_of(harness, await run(harness, "value = (1,\nother = 2"))
        assert error.startswith("SyntaxError at line 2: ")

    async def test_an_undefined_name_is_told_what_the_sandbox_lacks(self, harness):
        error = error_of(harness, await run(harness, "print('before')\noutput = missing_name + 1"))
        assert error.startswith("NameError at line 2: ")
        # The note comes before what the script printed, where the error itself is.
        assert error.index(NAME_NOT_DEFINED) < error.index("stdout before error:")
        assert error.endswith("stdout before error:\nbefore\n")

    async def test_a_call_of_dunder_import_works_or_is_told_to_import(self, harness):
        # The failure this note was written for: a script called `__import__('re')`
        # where `import re` was meant. The sandbox has no `__import__`; should it
        # gain one, the call simply works.
        result = await run(harness, "output = __import__('re').findall('a', 'banana')")
        if result.get("success"):
            assert output_of(harness, result) == ["a", "a", "a"]
        else:
            error = error_of(harness, result)
            assert error.startswith("NameError at line 1: ")
            assert NAME_NOT_DEFINED in error

    async def test_a_local_read_before_it_is_set_gets_no_such_note(self, harness):
        code = "def total():\n    print(count)\n    count = 1\ntotal()"
        error = error_of(harness, await run(harness, code))
        assert error.startswith("UnboundLocalError at line 2: ")
        assert NAME_NOT_DEFINED not in error


class TestClock:
    async def test_now_is_in_the_time_zone_the_host_reports(self, harness, monkeypatch):
        # A fixed offset, so the test means the same on a machine that runs in UTC.
        monkeypatch.setattr(python_executor, "_host_timezone", lambda: {"offset_seconds": 19800, "name": "TEST"})
        result = await run(harness, "output = datetime.datetime.now().isoformat()")
        sandbox_now = datetime.datetime.fromisoformat(output_of(harness, result))
        utc_now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        assert abs(utc_now + datetime.timedelta(seconds=19800) - sandbox_now) < datetime.timedelta(minutes=2)


class TestWithoutTheWheel:
    """A platform with no pydantic-monty wheel still starts the server."""

    async def test_the_node_says_the_sandbox_is_unavailable(self, harness):
        # sys.modules[name] = None makes `import name` raise ImportError.
        with patch.dict(sys.modules, {"pydantic_monty": None}):
            error = error_of(harness, await run(harness, "1 + 1"))
        assert "pydantic-monty" in error

    def test_importing_the_plugin_does_not_load_monty(self):
        code = "import sys\nimport nodes.code.python_executor\nprint('LOADED=' + str('pydantic_monty' in sys.modules))\n"
        probe = subprocess.run([sys.executable, "-c", code], cwd=SERVER_DIR, capture_output=True, text=True, timeout=180)
        assert probe.returncode == 0, probe.stderr
        assert "LOADED=False" in probe.stdout
