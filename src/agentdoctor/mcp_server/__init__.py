"""AgentDoctor as a set of MCP tools (DEC-117, `docs/10_mcp_server_spec.md`).

A **portfolio extension**. It answers none of RQ1-RQ3, is not in the paper, and adds no model
logic: every tool calls code that already exists elsewhere in this package.

The layout is the specification's §4:

* `safety.py`  - size limits, closed sets, blocked runs, the spend gate
* `tools.py`   - one plain function per tool, importable and testable **without** the `mcp` package
* `resources.py`
* `server.py`  - the only module that imports `mcp`; builds `MCPServer` and registers everything

`mcp` is an **optional** dependency group, so importing this package must not require it. Nothing
above `server.py` may import it, and `agentdoctor mcp` turns a missing group into one clear line
and exit code 2 rather than a traceback.
"""

from __future__ import annotations

__all__ = ["resources", "safety", "tools"]
