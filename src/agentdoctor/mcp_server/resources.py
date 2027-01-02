"""The MCP resources (spec §7). Plain functions, no `mcp` import.

A resource is read-only context a client can pull in. Every one of these reads from a file or a
constant that already exists: **nothing here retypes a number that lives somewhere else.**
"""

from __future__ import annotations

import json

from agentdoctor.schema import DIAGNOSER_JSON_SCHEMA


def diagnosis_schema() -> str:
    """`agentdoctor://schema/diagnosis` — the JSON schema the Diagnoser must answer in.

    Served from `schema.DIAGNOSER_JSON_SCHEMA`, the same object the real prompt is built with, so
    a client cannot be shown a schema the model was never asked for.
    """
    return json.dumps(DIAGNOSER_JSON_SCHEMA, indent=2, ensure_ascii=False)
