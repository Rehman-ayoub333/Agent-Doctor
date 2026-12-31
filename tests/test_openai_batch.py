"""The OpenAI Batch API transport, DEC-109. **Every test drives a fake client.**

`second_strong.enabled` is `false`, `strong_b` lives under `roles_proposed:`, and DEC-100 refuses an
OpenAI client until 11 January 2027. "Built" here means tested, not run: the last test in this file
asserts that no test in it can construct a real client, and a separate one asserts that the freeze
still refuses one.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from agentdoctor.data import db
from agentdoctor.llm import openai_batch
from agentdoctor.llm.batch import BatchItem
from agentdoctor.llm.budget import BudgetExceeded, BudgetGuard
from agentdoctor.llm.providers import ProviderError

MODEL = "gpt-6.1-terra"
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"step": {"type": "integer"}, "abstain": {"type": "boolean"}},
    "required": ["step", "abstain"],
    "additionalProperties": False,
}
PARAMS: dict[str, Any] = {"max_output_tokens": 1600, "reasoning_effort": "none"}


def items(n: int = 2) -> list[BatchItem]:
    return [
        BatchItem(
            custom_id=f"run/{i}.json",
            messages=[{"role": "user", "content": f"diagnose run {i}"}],
            run_id=f"run/{i}.json",
            seed=0,
        )
        for i in range(n)
    ]


def answer(step: int, *, prompt: int = 1200, completion: int = 120, reasoning: int = 0) -> dict:
    return {
        "response": {
            "status_code": 200,
            "body": {
                "choices": [
                    {"message": {"content": json.dumps({"step": step, "abstain": False})}}
                ],
                "usage": {
                    "prompt_tokens": prompt,
                    "completion_tokens": completion,
                    "completion_tokens_details": {"reasoning_tokens": reasoning},
                },
            },
        }
    }


class FakeFiles:
    def __init__(self, outer: FakeOpenAI) -> None:
        self.outer = outer

    def create(self, *, file: Any, purpose: str) -> dict[str, str]:
        name, handle = file
        self.outer.uploaded = handle.read().decode("utf-8")
        self.outer.upload_purpose = purpose
        self.outer.upload_name = name
        return {"id": "file-in-1"}

    def content(self, file_id: str) -> Any:
        return type("Content", (), {"text": self.outer.files_content.get(file_id, "")})()


class FakeBatches:
    def __init__(self, outer: FakeOpenAI) -> None:
        self.outer = outer

    def create(self, **kwargs: Any) -> dict[str, str]:
        self.outer.created = kwargs
        return {"id": "batch-1"}

    def retrieve(self, batch_id: str) -> dict[str, Any]:
        self.outer.retrieves += 1
        return self.outer.statuses[min(self.outer.retrieves - 1, len(self.outer.statuses) - 1)]


class FakeOpenAI:
    """Enough of the SDK's surface for the runner, and nothing that can reach a network."""

    def __init__(self, statuses: list[dict[str, Any]], outputs: dict[str, str]) -> None:
        self.statuses = statuses
        self.files_content = outputs
        self.uploaded = ""
        self.upload_purpose = ""
        self.upload_name = ""
        self.created: dict[str, Any] = {}
        self.retrieves = 0
        self.files = FakeFiles(self)
        self.batches = FakeBatches(self)


def jsonl(*objects: dict[str, Any]) -> str:
    return "\n".join(json.dumps(o) for o in objects) + "\n"


def completed(output: str, *, error_file: str | None = None) -> FakeOpenAI:
    status: dict[str, Any] = {"status": "completed", "output_file_id": "file-out-1"}
    outputs = {"file-out-1": output}
    if error_file is not None:
        status["error_file_id"] = "file-err-1"
        outputs["file-err-1"] = error_file
    return FakeOpenAI([status], outputs)


@pytest.fixture
def conn(tmp_path: Path):
    connection = db.connect(tmp_path / "t.db")
    yield connection
    connection.close()


def runner(conn: sqlite3.Connection, client: FakeOpenAI, **kwargs: Any):
    return openai_batch.OpenAIBatchRunner(
        conn=conn,
        client=client,
        sleep=lambda _s: None,
        clock=lambda: 0.0,
        **kwargs,
    )


# ------------------------------------------------------------------ the request file


def test_the_request_body_is_the_same_one_the_sequential_path_sends() -> None:
    from agentdoctor.llm.providers import build_openai_request

    line = openai_batch.request_line(
        "item-00000", model=MODEL, messages=[{"role": "user", "content": "x"}],
        schema=SCHEMA, params=PARAMS, seed=0,
    )
    assert line["method"] == "POST" and line["url"] == openai_batch.ENDPOINT
    assert line["custom_id"] == "item-00000"
    assert line["body"] == build_openai_request(
        model=MODEL, messages=[{"role": "user", "content": "x"}],
        schema=SCHEMA, params=PARAMS, seed=0,
    )
    assert line["body"]["reasoning_effort"] == "none", "DEC-109 turns the hidden channel off"
    assert line["body"]["max_completion_tokens"] == 1600


def test_the_uploaded_file_is_one_json_object_per_item(conn: sqlite3.Connection) -> None:
    client = completed(jsonl({"custom_id": "item-00000", **answer(3)},
                             {"custom_id": "item-00001", **answer(5)}))
    runner(conn, client).run(
        model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    lines = [json.loads(line) for line in client.uploaded.strip().splitlines()]
    assert [line["custom_id"] for line in lines] == ["item-00000", "item-00001"]
    assert client.upload_purpose == "batch"
    assert client.created["endpoint"] == openai_batch.ENDPOINT
    assert client.created["completion_window"] == "24h"
    assert client.created["input_file_id"] == "file-in-1"


def test_parse_jsonl_skips_a_broken_line_rather_than_guessing() -> None:
    parsed = openai_batch.parse_jsonl('{"a": 1}\nnot json\n\n{"b": 2}\n')
    assert parsed == [{"a": 1}, {"b": 2}]


# ------------------------------------------------------------------ results and the ledger


def test_results_are_matched_by_custom_id_and_returned_in_the_callers_order(
    conn: sqlite3.Connection,
) -> None:
    """They come back in any order, so position must never be used to pair them."""
    client = completed(jsonl({"custom_id": "item-00001", **answer(5)},
                             {"custom_id": "item-00000", **answer(3)}))
    run = runner(conn, client).run(
        model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert [o.custom_id for o in run.outcomes] == ["run/0.json", "run/1.json"]
    assert [o.parsed["step"] for o in run.outcomes] == [3, 5]
    assert all(o.ok for o in run.outcomes)


def test_every_item_writes_one_ledger_row_with_its_tokens_and_batch_price(
    conn: sqlite3.Connection,
) -> None:
    client = completed(jsonl({"custom_id": "item-00000", **answer(3, prompt=1000, completion=100)}))
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB", arm="A8"
    )
    rows = conn.execute(
        "SELECT provider, model, arm, status, input_tokens, output_tokens, list_price_usd "
        "FROM llm_calls"
    ).fetchall()
    assert len(rows) == 1
    provider, model, arm, status, tin, tout, usd = rows[0]
    assert (provider, model, arm, status) == ("openai", MODEL, "A8", "ok")
    assert (tin, tout) == (1000, 100)
    assert usd > 0
    # The batch price is half the standard one, so the row must be cheaper than a standard call.
    from agentdoctor.llm.pricing import cost_of

    standard = cost_of(MODEL, input_tokens=1000, output_tokens=100, batch=False)
    assert usd == pytest.approx(standard.list_usd / 2, rel=1e-6)
    assert run.list_usd == pytest.approx(usd)


def test_reasoning_tokens_are_recorded_and_not_added_to_the_output_side(
    conn: sqlite3.Connection,
) -> None:
    """The vendor bills them inside `completion_tokens`; counting them again overstates the bill."""
    client = completed(
        jsonl({"custom_id": "item-00000", **answer(3, completion=400, reasoning=250)})
    )
    runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    tout, thinking = conn.execute(
        "SELECT output_tokens, thinking_tokens FROM llm_calls"
    ).fetchone()
    assert (tout, thinking) == (400, 250)


def test_a_cached_item_is_never_resubmitted_and_costs_nothing(conn: sqlite3.Connection) -> None:
    client = completed(jsonl({"custom_id": "item-00000", **answer(3)}))
    first = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert first.served_from_cache == 0 and first.submitted == 1

    again = FakeOpenAI([{"status": "completed"}], {})
    second = runner(conn, again).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert second.served_from_cache == 1 and second.submitted == 0
    assert again.uploaded == "", "a fully cached batch must not be submitted at all"
    assert second.billed_usd == 0.0
    assert second.outcomes[0].transport == "cache"


# ------------------------------------------------------------------ failure, never silence


def test_an_item_in_the_error_file_becomes_a_ledger_row_with_the_providers_text(
    conn: sqlite3.Connection,
) -> None:
    """An item that appears only in `error_file_id` must not vanish from the run."""
    client = completed(
        jsonl({"custom_id": "item-00000", **answer(3)}),
        error_file=jsonl(
            {"custom_id": "item-00001", "error": {"code": "invalid_request", "message": "too long"}}
        ),
    )
    run = runner(conn, client).run(
        model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"ok": 1, "error_batch_item": 1}
    assert run.failed() == ["run/1.json"]
    # A failure keeps the provider's own text in `response_json`; the ledger has no error column.
    stored = dict(conn.execute("SELECT status, response_json FROM llm_calls").fetchall())
    assert "too long" in stored["error_batch_item"]


def test_an_http_error_inside_a_response_is_recorded_with_its_status(
    conn: sqlite3.Connection,
) -> None:
    client = completed(
        jsonl(
            {
                "custom_id": "item-00000",
                "response": {"status_code": 429, "body": {"error": {"message": "slow down"}}},
            }
        )
    )
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"error_429": 1}
    assert "slow down" in conn.execute("SELECT response_json FROM llm_calls").fetchone()[0]


def test_a_reply_that_is_not_valid_json_is_an_abstention_not_a_crash(
    conn: sqlite3.Connection,
) -> None:
    client = completed(
        jsonl(
            {
                "custom_id": "item-00000",
                "response": {
                    "status_code": 200,
                    "body": {
                        "choices": [{"message": {"content": "I think it was step three"}}],
                        "usage": {"prompt_tokens": 900, "completion_tokens": 20},
                    },
                },
            }
        )
    )
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"invalid_json": 1}
    # It still costs money: the call happened whatever the content turned out to be.
    assert run.list_usd > 0


def test_an_item_the_batch_never_returns_is_recorded_as_missing(
    conn: sqlite3.Connection,
) -> None:
    client = completed(jsonl({"custom_id": "item-00000", **answer(3)}))
    run = runner(conn, client).run(
        model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"ok": 1, "missing": 1}
    assert conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 2


def test_an_unknown_custom_id_is_logged_and_not_paired_with_anything(
    conn: sqlite3.Connection,
) -> None:
    client = completed(jsonl({"custom_id": "item-99999", **answer(3)}))
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"missing": 1}, "a stray id must not be matched by position"


def test_a_failed_submission_still_writes_a_row_for_every_item(
    conn: sqlite3.Connection,
) -> None:
    class Exploding(FakeOpenAI):
        def __init__(self) -> None:
            super().__init__([{"status": "completed"}], {})
            self.batches = self

        def create(self, **kwargs: Any) -> dict[str, str]:
            raise RuntimeError("Error code: 400 - bad batch")

        def retrieve(self, batch_id: str) -> dict[str, Any]:  # pragma: no cover - never reached
            raise AssertionError("must not poll a batch that was never created")

    with pytest.raises(ProviderError):
        runner(conn, Exploding()).run(
            model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
        )
    rows = conn.execute("SELECT status FROM llm_calls").fetchall()
    assert [r[0] for r in rows] == ["error_batch_submit", "error_batch_submit"]


def test_an_upload_with_no_id_is_refused_before_a_batch_is_created(
    conn: sqlite3.Connection,
) -> None:
    class NoId(FakeOpenAI):
        def __init__(self) -> None:
            super().__init__([{"status": "completed"}], {})
            self.files = type(
                "F", (), {"create": lambda *_a, **_k: {"id": ""}, "content": lambda *_a: ""}
            )()

    with pytest.raises(ProviderError):
        runner(conn, NoId()).run(
            model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
        )
    assert conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 1


# ------------------------------------------------------------------ polling and resuming


def test_polling_stops_at_a_terminal_status(conn: sqlite3.Connection) -> None:
    client = FakeOpenAI(
        [
            {"status": "validating"},
            {"status": "in_progress"},
            {"status": "completed", "output_file_id": "file-out-1"},
        ],
        {"file-out-1": jsonl({"custom_id": "item-00000", **answer(3)})},
    )
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.polls == 3
    assert run.counts == {"ok": 1}


def test_a_batch_that_never_finishes_fails_every_item_rather_than_hanging(
    conn: sqlite3.Connection,
) -> None:
    client = FakeOpenAI([{"status": "in_progress"}], {})
    run = runner(conn, client, max_wait_seconds=0.0).run(
        model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"error_batch_timeout": 2}
    assert run.list_usd == 0.0, "an item that never ran is not billed"


def test_a_failed_batch_is_recorded_under_its_own_status(conn: sqlite3.Connection) -> None:
    client = FakeOpenAI([{"status": "failed"}], {})
    run = runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    assert run.counts == {"batch_failed": 1}


def test_resuming_polls_and_collects_without_submitting_again(
    conn: sqlite3.Connection,
) -> None:
    """A submitted batch is already being paid for; a killed poller must not pay twice."""
    client = completed(jsonl({"custom_id": "item-00000", **answer(7)}))
    run = runner(conn, client).run(
        model=MODEL,
        items=items(1),
        schema=SCHEMA,
        params=PARAMS,
        purpose="testB",
        resume_batch_id="batch-already-there",
    )
    assert client.uploaded == "", "nothing may be uploaded on a resume"
    assert client.created == {}, "nothing may be submitted on a resume"
    assert run.batch_id == "batch-already-there"
    assert run.counts == {"ok": 1}


def test_the_batch_id_is_persisted_the_moment_it_exists(conn: sqlite3.Connection) -> None:
    client = completed(jsonl({"custom_id": "item-00000", **answer(3)}))
    runner(conn, client).run(
        model=MODEL, items=items(1), schema=SCHEMA, params=PARAMS, purpose="testB"
    )
    notes = json.loads(
        conn.execute("SELECT notes FROM experiments WHERE exp_id = 'batch:batch-1'").fetchone()[0]
    )
    assert notes["provider"] == "openai"
    assert notes["status"] == "collected" and notes["n_submitted"] == 1
    assert notes["counts"] == {"ok": 1}


# ------------------------------------------------------------------ the budget and the freeze


def test_the_whole_batch_is_projected_and_checked_before_anything_is_uploaded(
    conn: sqlite3.Connection,
) -> None:
    class Tiny(BudgetGuard):
        def check(self, projection: Any, *, purpose: str) -> None:
            raise BudgetExceeded("no room")

    client = completed(jsonl({"custom_id": "item-00000", **answer(3)}))
    with pytest.raises(BudgetExceeded):
        runner(conn, client, guard=Tiny(conn)).run(
            model=MODEL, items=items(2), schema=SCHEMA, params=PARAMS, purpose="testB"
        )
    assert client.uploaded == "", "a refused projection must not upload a file"
    assert client.created == {}
    assert conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 0


def test_the_spend_freeze_refuses_a_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """DEC-100, at the one place that matters: constructing the client."""
    from agentdoctor.llm import spend_freeze

    with pytest.raises(spend_freeze.SpendFrozen):
        spend_freeze.enforce("openai")


def test_no_test_in_this_file_constructs_a_real_client() -> None:
    """The only client any test here builds is `FakeOpenAI`, and nothing reads a key."""
    source = Path(__file__).read_text(encoding="utf-8")
    # Built from fragments so the check cannot match itself.
    for banned in ("from " + "openai import", "api" + "_key", "OPENAI" + "_API_KEY",
                   "OpenAI" + "Provider"):
        assert banned not in source, f"{banned!r} would mean a real client, not a fake one"
