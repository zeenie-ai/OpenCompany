---
name: python-skill
description: Run Python in a sandbox for calculations, dates, parsing and data processing. Imports from part of the standard library work, and the workflow's files can be read.
allowed-tools: "python_executor"
metadata:
  author: opencompany
  version: "2.0"
  category: code

---

# Python Code Execution Tool

Run Python for calculations, date work, parsing and data processing.

## How It Works

Connect the **Python Executor** node to an agent's `input-tools` handle. The agent then calls the `python_code` tool.

The code runs in a sandbox, in a process of its own. It covers everyday Python, but it is a subset: when a statement, a module or a built-in function is not supported, the error names it, and that part has to be written another way.

## python_code Tool

### Schema Fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| code | string | Yes | - | Python code to run |
| timeout | int | No | 30 | Seconds the script may compute, and may sleep, before it is stopped (1 to 600) |
| max_memory_mb | int | No | 256 | Memory the script may use, in MB (16 to 2048) |
| capabilities | string[] | No | `[]` | Extra access: `workspace_write`, `http_get` |

### Imports

Only part of Python's standard library exists in the sandbox. These modules import: `asyncio`, `base64`, `binascii`, `bisect`, `collections`, `copy`, `csv`, `dataclasses`, `datetime`, `decimal`, `fnmatch`, `functools`, `hashlib`, `itertools`, `json`, `math`, `os`, `pathlib`, `random`, `re`, `statistics`, `sys`, `time`, `tomllib`, `typing`, `unicodedata`.

Other standard modules, and pip packages such as `requests`, `pandas` and `numpy`, do not exist here. An import that is not available fails with `ModuleNotFoundError`, and the error gives this list again.

Load a module with an `import` statement, anywhere in the script. The `__import__()` function and `importlib` do not exist here, and neither do a few other built-ins (`globals`, `vars`, `dir`, `input`); using one fails with `NameError`.

These names also work without an import: `math`, `json`, `datetime` (the module), `timedelta`, `re`, `random`, `Counter`, `defaultdict`.

### Variables

| Variable | Description |
|----------|-------------|
| `input_data` | Outputs of the nodes wired into this node's input, keyed by node type, such as `input_data['httpRequest']`. Empty when nothing is wired in |
| `output` | Set this to return a result |
| `workspace_dir` | `/workspace`, the folder the workflow's files are in |

### Returning a Result

1. Set `output`, or end the script with an expression.
2. Use `print()` for anything else worth reading. It is captured and returned.

The result must be plain data: numbers, text, lists and dicts. Dates come back as ISO text. It can be 2 MB at most: write larger data to a file and return a summary.

### Files

The workflow's workspace files are readable on every call, by the same relative paths the file tools show: `open('reports/data.json')`, `os.listdir('.')`, `pathlib.Path('reports').glob('*.json')`.

Text files are read and written as UTF-8. `open(path, encoding='utf-8')` works, for reading and for writing; `open()` takes no other encoding and no `errors` argument. `Path(path).read_text()` and `Path(path).write_text(text)` take no encoding argument, so call them without one. For a file that is not valid UTF-8, read its bytes and decode them: `open(path, 'rb').read().decode('utf-8', errors='replace')`.

A file saved on Windows ends its lines with `\r\n`. `open(path).read()` and a loop over the file turn that into `\n`, as usual; `Path(path).read_text()` keeps the `\r\n`, so use `splitlines()` or match `\r?\n` after it.

Writing a file needs `"capabilities": ["workspace_write"]`. Write many rows in one call: `csv.writer(f).writerows(rows)`, `json.dump(data, f)` or one `f.write(text)`. Each separate `write` or `writerow` counts against a limit (see Guidelines).

### Web

`"capabilities": ["http_get"]` adds one function, `http_get(url)`, which returns the text of a public web page:

```python
page = http_get('https://example.com')
output = len(page)
```

An answer that is not 2xx raises an error, and so does a very large page. There is no other network access.

### Examples

**Basic calculation:**
```json
{
  "code": "result = 25 * 4 + 10\nprint(f'Result: {result}')\noutput = result"
}
```

**Date calculations:**
```json
{
  "code": "import datetime\nday = datetime.date(2026, 3, 4)\nmonday = day - datetime.timedelta(days=day.weekday())\noutput = {'weekday': day.strftime('%A'), 'week_starts': monday.isoformat(), 'in_30_days': (day + datetime.timedelta(days=30)).strftime('%d %B %Y')}"
}
```

**Timestamps to dates:**
```json
{
  "code": "import datetime\nstamps = [1700000000, 1700086400]\noutput = [datetime.datetime.fromtimestamp(stamp, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M') for stamp in stamps]"
}
```

**Totals and an average:**
```json
{
  "code": "numbers = [4, 8, 15, 16, 23, 42]\ntotal = sum(numbers)\naverage = total / len(numbers)\nprint(f'Total: {total}, Average: {average}')\noutput = {'total': total, 'average': average}"
}
```

**Statistics:**
```json
{
  "code": "import statistics\nscores = [23, 45, 67, 23, 89, 45, 23]\noutput = {'mean': round(statistics.mean(scores), 2), 'median': statistics.median(scores), 'mode': statistics.mode(scores)}"
}
```

**Parse JSON and count:**
```json
{
  "code": "import json\nfrom collections import Counter\norders = json.loads('[{\"item\": \"apple\"}, {\"item\": \"pear\"}, {\"item\": \"apple\"}]')\noutput = dict(Counter(order['item'] for order in orders))"
}
```

**Text processing:**
```json
{
  "code": "import re\ntext = 'Contact: john@example.com or jane@test.org'\nemails = re.findall(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}', text)\noutput = emails"
}
```

**Handle bad input:**
```json
{
  "code": "values = ['12', 'x', '7']\nnumbers = []\nfor value in values:\n    try:\n        numbers.append(int(value))\n    except ValueError:\n        print(f'skipped {value}')\noutput = sum(numbers)"
}
```

**Save a file and read it back:**
```json
{
  "code": "import json\nrows = [{'name': 'a', 'total': 3}, {'name': 'b', 'total': 5}]\nwith open('totals.json', 'w', encoding='utf-8') as handle:\n    json.dump(rows, handle)\noutput = json.load(open('totals.json', encoding='utf-8'))",
  "capabilities": ["workspace_write"]
}
```

### Response Format

**Success:**
```json
{
  "success": true,
  "result": {"output": {"tip": 12.825, "total": 98.325}, "console_output": "Tip: $12.83\n"}
}
```

**Error:**
```json
{
  "success": false,
  "error": "ZeroDivisionError at line 2: division by zero"
}
```

## Use Cases

| Use Case | Approach |
|----------|----------|
| Math calculations | `math`, `statistics`, `decimal` |
| Date and time work | `datetime` |
| Data analysis | comprehensions, `sum`, `sorted`, `collections` |
| Text parsing | `re`, string methods |
| JSON and CSV | `json`, `csv` |
| Work on saved result files | `open()` with a relative path |

## Guidelines

1. **Return the result**: set `output` or end with an expression.
2. **Keep each call whole**: nothing is kept between calls, so define what the script needs in the script.
3. **Read the error**: it gives the exception, the line and what was printed before it.
4. **Ask only for what the task needs**: no capability for computing and reading files, `workspace_write` to save a file, `http_get` to read a web page.
5. **Mind the limits**: a script is stopped when it has computed, or slept, for `timeout` seconds, or when it uses more than `max_memory_mb`. `http_get` stops fetching at the same time limit. A script may make 10,000 file operations, sleeps and fetches in all; past that it fails with `suspension limit 10000 exceeded`.

## What the Sandbox Cannot Reach

- The shell and other programs
- Environment variables
- Files outside the workflow's workspace
- The network, except `http_get` when it is granted
