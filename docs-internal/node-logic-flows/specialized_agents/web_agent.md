# Web Control Agent (`web_agent`)

| Field | Value |
|------|-------|
| **Category** | specialized_agents |
| **Plugin** | [`server/nodes/agent/web_agent/__init__.py`](../../../server/nodes/agent/web_agent/__init__.py) -> [`_specialized.py::SpecializedAgentBase.execute_op`](../../../server/nodes/agent/_specialized.py) (dispatch via `BaseNode.execute()`) |
| **Theme color** | `dracula.pink` |
| **Icon** | globe (U+1F310) |
| **Tests** | [`server/tests/nodes/test_specialized_agents.py`](../../../server/tests/nodes/test_specialized_agents.py) |

## Purpose

AI agent for finding and fetching information on the web; its role says so.
Typical tool connections: `httpRequest`, `crawleeScraper`, `apifyActor`,
`proxyRequest`, and any of the search nodes (`braveSearch`, `serperSearch`,
`perplexitySearch`, `duckduckgoSearch`).

The `browser` tool is not one of them. It binds only to a
[Browser AI Agent](./browser_agent.md) (`agent_can_bind_tool` in
[`services/agent_bindings.py`](../../../server/services/agent_bindings.py)),
and it is not for web data
([what the browser is for](../web_automation/browser.md#what-the-browser-is-for)).

## What is unique to this node

- **Intended tool set**: HTTP, scrapers, proxies, search.
- **Intended skills**: `server/skills/web_agent/` (http-request-skill,
  crawlee-scraper-skill, apify-skill, proxy-config-skill,
  duckduckgo/brave/serper/perplexity search skills).
- **Frontend theming**: pink dracula accent.

## Behaviour

See **[Generic Specialized Agent Pattern](./_pattern.md)**.

## Related

- **Pattern doc**: [`_pattern.md`](./_pattern.md)
- **Skills**: [`server/skills/web_agent/`](../../../server/skills/web_agent/)
