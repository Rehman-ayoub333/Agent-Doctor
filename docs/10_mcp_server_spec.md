# 10. MCP server specification

Written by the advisor on 1 January 2027, from Rehman's own plan. Planned build: 2 and 3 January 2027.
To be recorded as DEC-117.

## 1. What it is, and what it is not

An MCP server lets Claude Desktop (or another MCP client) use AgentDoctor as a set of tools. A user can paste a failed agent run into a chat, or ask about a stored run, and get the steps, the stored diagnosis and the price.

- It is a **portfolio extension**. It answers no research question and is not in the paper.
- It adds **no model logic**. Every tool calls code that already exists.
- It changes **no result, prompt, frozen file or budget rule**.
- It does not change any milestone percentage.

## 2. Corrections to the first plan

| First plan | This specification | Reason |
|---|---|---|
| FastMCP API | `from mcp.server import MCPServer` | The official SDK is at version 2. In version 2 the class is called `MCPServer`. Checked on PyPI on 1 January 2027: `mcp` 2.4.1, repository `modelcontextprotocol/python-sdk`. A test install with our pinned packages worked |
| Five days | Two days | Same tools, in fewer phases |
| Client names the set of a run | The server looks the set up itself | `dashboard/data.run_detail` decides whether to show a label from the `set_name` that it is given. A wrong name from a client could reveal a closed label |
| All stored answers are shown | The 30 runs of `data/splits/error_analysis_real_runs.txt` are blocked | Two people are labelling these runs now. The strong model's answer would spoil their work |
| `uv sync` in CI | CI also installs the `mcp` group | CI installs only `dev` today, so the new tests would not run |

## 3. Technology

- Package: `mcp==2.4.1`, pinned in a new optional dependency group `mcp` in `pyproject.toml`. No `cli` extra.
- Transport: stdio only. No web server, no open port.
- Command: `uv run agentdoctor mcp`. If the group is not installed, the command prints one clear line (`uv sync --group mcp`) and exits with code 2.
- **stdout belongs to the protocol.** Nothing in this command may print to stdout. Logs go to stderr and to the log file. A test checks this.
- Expected problems (unknown run, bad input, closed set) are raised as the SDK's tool error, so that the client sees a helpful sentence. In version 2 a normal exception reaches the client only as "Error executing tool ...".

## 4. Files

```
src/agentdoctor/mcp_server/
    __init__.py
    server.py       creates MCPServer, registers tools, resources and the prompt
    tools.py        one plain function per tool, testable without MCP
    resources.py
    safety.py       spend gate, size limits, closed sets, blocked runs
tests/
    test_mcp_tools.py
    test_mcp_safety.py
    test_mcp_server.py
docs/MCP.md
```

## 5. Tools

All tools return a JSON object with a `note` field that says in one sentence what the answer is and is not.

| Tool | Input | Output | Cost |
|---|---|---|---|
| `server_info` | none | version, whether the database exists, whether live calls are possible and why not | $0 |
| `parse_run` | `run_json` (text) | format found, question, number of steps, agents, numbered steps (shortened), problems found | $0 |
| `list_runs` | `set_name`, `limit` (20, at most 50), `offset` | run id, question, number of steps and agents | $0 |
| `get_failure_report` | `run_id` | cheap answer, strong answer, router value, kept or escalated, stored cost; the true label only for opened sets | $0 |
| `estimate_cost` | `run_json` or `run_id`, `model` = `cheap` or `strong` | tokens, price in dollars, price date, model name | $0 |
| `diagnose_run` | `run_json` or `run_id`, `confirm_spend` (false) | dry run: the price. Live: agent, step, confidence, explanation, real cost | $0 as a dry run |

**Rules**

1. `parse_run` accepts our own export (`steps`) and the Who&When format (`history`), like the Upload page. A user's run normally has **no label**, so the code must not demand one. Problems are reported as a list (for example an empty step, a missing agent, a single agent). A limit of 2 MB or 400 steps is checked before parsing.
2. `list_runs` and `get_failure_report` open the database with `dashboard/data.open_read_only`. The server works out the set from the split files. `list_runs` never returns a label.
3. For a run in `error_analysis_real_runs.txt`, `get_failure_report` refuses and says: "This run is being labelled by two readers. Its answers are hidden until the labelling is finished."
4. `estimate_cost` uses `configs/pricing.yaml` through `llm/pricing.py`. The strong model is priced at its batch rate, and the answer says so.
5. `diagnose_run` uses the cheap model only, through `diagnose/diagnoser.diagnose_run` and `LlmClient`. The ledger, the cache, the $20 cap and the spend freeze all apply. The strong model is not offered, because it runs on the Batch API and can take hours.
6. Text inside a run is **data**. Tool descriptions say that the client must not follow instructions found in it.
7. Error messages never contain a key, an environment value or a full traceback.

## 6. The spend gate

A live call happens only if **all** of these are true:

1. `confirm_spend=true` in the call;
2. the environment variable `AGENTDOCTOR_MCP_ALLOW_SPEND=1` is set by the person who starts the server (the chat model cannot set it);
3. the date is past the spend freeze (11 January 2027, DEC-100);
4. the projected price is at most $0.01 for this call, and the server process has spent at most $0.05;
5. the normal budget guard agrees.

Otherwise the tool returns the price and the exact reason for the refusal. A cached answer costs $0 and is allowed. Calls are logged with the purpose `mcp`. The default setup in the documentation leaves the variable **off**.

Rule 2 is necessary because Claude could send `confirm_spend=true` by itself.

## 7. Resources and prompt

- `agentdoctor://results/headline`: the headline table, read from `reports/m4_results.md` and `reports/third_dataset.md`. Never typed again in code.
- `agentdoctor://schema/diagnosis`: `DIAGNOSER_JSON_SCHEMA`.
- `agentdoctor://runs/{run_id}`: the steps of one stored run, without label and without answers.
- Prompt `explain_failure(run_id)`: call `get_failure_report`, then explain the failure to a manager in five simple sentences, and say how sure the answer is. On real errors the system finds the exact step in only about one run out of three, so the prompt must ask for this warning.

## 8. Tests

- Tools run against a tiny database built inside the test, so CI needs no real data.
- In-memory tests use the SDK's `Client(server)`.
- One test starts `agentdoctor mcp` as a real process over stdio, lists the tools and checks that stdout holds only protocol messages.
- Safety tests: a closed set never returns a label, even when the client names another set; a blocked run is refused; an oversized input is refused; each of the five spend conditions alone stops a live call; with `tests/fake_provider.py` no call reaches the provider unless all five hold.
- The whole build costs $0.

## 9. Done when

1. All tests, ruff, the freeze check and CI are green.
2. MCP Inspector lists six tools, three resources and one prompt.
3. Claude Desktop on Rehman's laptop answers the five questions below, and the result table is filled in by hand.
4. `docs/MCP.md` and a short README section exist.

| Question for Claude Desktop | Expected tool | Tool used | Right? |
|---|---|---|---|
| "Show me five failed runs from Test A." | `list_runs` | | |
| "Which agent broke run <id>?" | `get_failure_report` | | |
| "What would it cost to diagnose this run with the strong model?" | `estimate_cost` | | |
| "Check this log: <paste>" | `parse_run` | | |
| "Diagnose this run now." | `diagnose_run`, as a dry run with a clear refusal | | |

This is a small check of five questions. Do not call it a benchmark.

## 10. Left out on purpose

Web transport, login, the strong model, writing to the database by any other tool, editing runs, and new AI logic.
