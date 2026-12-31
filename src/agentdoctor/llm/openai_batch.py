"""The OpenAI Batch API transport for DEC-109's second strong model. **Mocked only.**

**Nothing here can reach OpenAI today.** `second_strong.enabled` is `false` in
`configs/models.yaml`, `strong_b` lives under `roles_proposed:`, and `spend_freeze.enforce`
refuses at the point a client would be constructed until **11 January 2027** (DEC-100). Every test
in `tests/test_openai_batch.py` drives a fake client; no test may construct a real one.

**Why it had to be built at all.** DEC-109 is costed at **batch prices** — $2.06 for both test sets
on `gpt-6.1-terra`, against $4.12 at standard rates, which is over its own $2.50 limit. Until now
`require_batch_transport` refused arm A8 outright because `batch.py` speaks the Anthropic Message
Batches API and nothing else, and the honest alternative — falling through to the sequential path —
would have quietly spent about twice what the decision approved. "Not built" was the right refusal;
building it is the fix.

**How OpenAI's batch differs from Anthropic's, which is the whole reason this is a separate
module.** Anthropic takes the requests inline and streams the results back from the batch object.
OpenAI takes a **JSONL file**:

1. serialise one request per line, each with its own `custom_id`, `method` and `url`;
2. upload it with `files.create(purpose="batch")`;
3. `batches.create(input_file_id=..., endpoint=..., completion_window="24h")`;
4. poll `batches.retrieve(id)` until `status` is terminal;
5. download `output_file_id` and parse it, one JSON object per line, keyed by `custom_id`;
6. `error_file_id` carries the items the API rejected, and is read too — an item that failed is a
   ledger row with the provider's own error text, not a silent gap.

Everything else is deliberately identical to the Anthropic runner: cache first, project the whole
batch and check the budget **before** submitting, write one `llm_calls` row per item whatever
happened to it, reorder the outcomes into the caller's order, and persist the batch id the moment
it exists so a killed poller can resume instead of paying twice.
"""

from __future__ import annotations

import io
import json
import sqlite3
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from agentdoctor.llm import cache as cache_mod
from agentdoctor.llm.batch import BatchItem, BatchOutcome, BatchRun, safe_custom_id
from agentdoctor.llm.budget import BudgetGuard
from agentdoctor.llm.client import CallRecord, LlmClient, extract_json
from agentdoctor.llm.pricing import cost_of
from agentdoctor.llm.providers import (
    ProviderError,
    build_openai_request,
    classify_error,
    field_of,
    openai_text,
    openai_usage,
)
from agentdoctor.logging_setup import get_logger

log = get_logger("llm.openai_batch")

PROVIDER = "openai"
ENDPOINT = "/v1/chat/completions"
COMPLETION_WINDOW = "24h"
POLL_SECONDS = 30.0
#: The API's own window. An unfinished item comes back `expired`, exactly as on the other vendor.
MAX_WAIT_SECONDS = 24 * 60 * 60

#: `status` values that mean there is nothing further to wait for.
TERMINAL = frozenset({"completed", "failed", "expired", "cancelled", "canceled"})


def request_line(
    wire_id: str,
    *,
    model: str,
    messages: list[dict[str, Any]],
    schema: dict[str, Any] | None,
    params: dict[str, Any],
    seed: int | None,
) -> dict[str, Any]:
    """One line of the JSONL input file.

    `body` is `build_openai_request`'s output verbatim, so a batch item and a sequential call ask
    the same question. That is not tidiness: the batch exists to be the *same* call at half price,
    and a body that drifts makes the comparison meaningless.
    """
    return {
        "custom_id": wire_id,
        "method": "POST",
        "url": ENDPOINT,
        "body": build_openai_request(
            model=model, messages=messages, schema=schema, params=params, seed=seed
        ),
    }


def parse_jsonl(payload: str) -> list[dict[str, Any]]:
    """One object per non-empty line. A malformed line is skipped and logged, never guessed at."""
    out: list[dict[str, Any]] = []
    for number, line in enumerate(payload.splitlines(), 1):
        text = line.strip()
        if not text:
            continue
        try:
            out.append(json.loads(text))
        except ValueError as exc:
            log.warning(
                "batch output line %d is not JSON (%s); skipped",
                number,
                exc,
                extra={"event": "batch_bad_line"},
            )
    return out


@dataclass
class OpenAIBatchRunner:
    """Submit, poll and ledger one batch of `gpt-6.1-terra` calls. **DEC-109, flag off.**"""

    conn: sqlite3.Connection
    guard: BudgetGuard | None = None
    client: Any = None
    sleep: Any = time.sleep
    clock: Any = time.monotonic
    poll_seconds: float = POLL_SECONDS
    max_wait_seconds: float = MAX_WAIT_SECONDS
    use_cache: bool = True
    #: DEC-078, as on the Anthropic runner: the arm is the only thing that tells two rows of the
    #: same model and purpose apart.
    _current_arm: str | None = None

    def __post_init__(self) -> None:
        if self.guard is None:
            self.guard = BudgetGuard(self.conn)

    def api(self) -> Any:
        """The SDK client. **Constructing it is what DEC-100 refuses**, and it is refused here."""
        if self.client is None:
            from agentdoctor.llm.providers import OpenAIProvider

            self.client = OpenAIProvider().client()
        return self.client

    # ------------------------------------------------------------------ the batch

    def run(
        self,
        *,
        model: str,
        items: Sequence[BatchItem],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        purpose: str = "unspecified",
        free_tier: bool = False,
        arm: str | None = None,
        resume_batch_id: str | None = None,
    ) -> BatchRun:
        """Run one batch. Raises `BudgetExceeded` before submitting if it would break a cap."""
        self._current_arm = arm
        run = BatchRun(model=model)
        pending: list[tuple[str, BatchItem, str]] = []
        by_wire: dict[str, tuple[BatchItem, str]] = {}

        for index, item in enumerate(items):
            key = cache_mod.cache_key(
                model=model,
                messages=item.messages,
                schema=schema,
                params=params,
                seed=item.seed,
            )
            if self.use_cache:
                hit = cache_mod.lookup(self.conn, key)
                if hit is not None:
                    run.outcomes.append(
                        BatchOutcome(
                            custom_id=item.custom_id,
                            status="ok",
                            parsed=hit.parsed,
                            record=self._cached_record(hit, key, model, purpose, item),
                            cached=True,
                            transport="cache",
                        )
                    )
                    run.served_from_cache += 1
                    continue
            wire = safe_custom_id(index)
            pending.append((wire, item, key))
            by_wire[wire] = (item, key)

        if not pending:
            log.info(
                "batch fully served from cache: %d items, $0.00",
                run.served_from_cache,
                extra={"event": "batch_all_cached", "purpose": purpose},
            )
            return run

        max_output = int(params.get("max_output_tokens", 1600))
        projection = self.guard.project_batch(
            model,
            n_calls=len(pending),
            input_tokens_per_call=max(
                LlmClient.estimate_input_tokens(item.messages) for _, item, _ in pending
            ),
            max_output_tokens=max_output,
            free_tier=free_tier,
            batch=True,
        )
        self.guard.check(projection, purpose=purpose)
        log.info(
            "submitting %d requests, worst case $%.4f at batch price",
            len(pending),
            projection.billed_usd,
            extra={"event": "batch_submit", "purpose": purpose, "model": model},
        )

        started = self.clock()

        if resume_batch_id:
            # The same resume path the Anthropic runner has, for the same reason: a submitted batch
            # is already being paid for, and a process killed mid-poll must be able to collect it
            # rather than submit a second one. The wire ids are positional, so resuming requires
            # the same items in the same order.
            run.batch_id = resume_batch_id
            run.submitted = len(pending)
            log.info(
                "resuming batch %s with %d pending item(s); nothing was resubmitted",
                resume_batch_id,
                len(pending),
                extra={"event": "batch_resume", "batch_id": resume_batch_id},
            )
            status = self._poll(run)
            return self._finish(
                run,
                status=status,
                items=items,
                pending=pending,
                by_wire=by_wire,
                schema=schema,
                model=model,
                purpose=purpose,
                free_tier=free_tier,
                started=started,
            )

        payload = "\n".join(
            json.dumps(
                request_line(
                    wire,
                    model=model,
                    messages=item.messages,
                    schema=schema,
                    params=params,
                    seed=item.seed,
                ),
                ensure_ascii=False,
            )
            for wire, item, _ in pending
        )

        try:
            upload = self.api().files.create(
                file=("batch.jsonl", io.BytesIO(payload.encode("utf-8"))), purpose="batch"
            )
            file_id = str(field_of(upload, "id") or "")
            if not file_id:
                raise ProviderError("the batch input file was uploaded but carried no id")
            batch = self.api().batches.create(
                input_file_id=file_id,
                endpoint=ENDPOINT,
                completion_window=COMPLETION_WINDOW,
            )
        except Exception as exc:
            error = classify_error(exc) if not isinstance(exc, ProviderError) else exc
            # No tokens were billed, but 06 §7.3 wants every attempted call in the ledger.
            for _, item, key in pending:
                run.outcomes.append(
                    self._failure(
                        "error_batch_submit",
                        str(error),
                        model,
                        purpose,
                        item,
                        key,
                        free_tier=free_tier,
                    )
                )
            raise error from exc

        run.batch_id = str(field_of(batch, "id") or "")
        run.submitted = len(pending)
        if not run.batch_id:
            raise ProviderError("the batch was created but carried no id; cannot poll it")
        self._record_submission(run, purpose=purpose, model=model, input_file_id=file_id)

        status = self._poll(run)
        return self._finish(
            run,
            status=status,
            items=items,
            pending=pending,
            by_wire=by_wire,
            schema=schema,
            model=model,
            purpose=purpose,
            free_tier=free_tier,
            started=started,
        )

    def _finish(
        self,
        run: BatchRun,
        *,
        status: str,
        items: Sequence[BatchItem],
        pending: list[tuple[str, BatchItem, str]],
        by_wire: dict[str, tuple[BatchItem, str]],
        model: str,
        purpose: str,
        free_tier: bool,
        started: float,
        schema: dict[str, Any] | None,
    ) -> BatchRun:
        """Download and ledger the results. Shared by the submit path and the resume path."""
        if status != "completed":
            for _, item, key in pending:
                run.outcomes.append(
                    self._failure(
                        "error_batch_timeout" if status not in TERMINAL else f"batch_{status}",
                        f"batch {run.batch_id} is {status!r} after {self.max_wait_seconds:.0f}s",
                        model,
                        purpose,
                        item,
                        key,
                        free_tier=free_tier,
                    )
                )
            run.turnaround_seconds = self.clock() - started
            self._reorder(run, items)
            return run

        seen: set[str] = set()
        for result in self._results(run):
            wire = str(field_of(result, "custom_id") or "")
            found = by_wire.get(wire)
            if found is None:
                log.warning(
                    "batch returned an unknown custom_id %r",
                    wire,
                    extra={"event": "batch_unknown_id", "batch_id": run.batch_id},
                )
                continue
            seen.add(wire)
            item, key = found
            run.outcomes.append(
                self._collect(result, model, purpose, item, key, schema, free_tier=free_tier)
            )

        for wire, (item, key) in by_wire.items():
            if wire not in seen:
                run.outcomes.append(
                    self._failure(
                        "missing",
                        f"batch {run.batch_id} returned no result for {wire}",
                        model,
                        purpose,
                        item,
                        key,
                        free_tier=free_tier,
                    )
                )

        run.turnaround_seconds = self.clock() - started
        self._reorder(run, items)
        self._complete_submission(run, purpose=purpose, model=model)
        log.info(
            "batch %s ended in %.1fs: %s",
            run.batch_id,
            run.turnaround_seconds,
            run.counts,
            extra={"event": "batch_done", "batch_id": run.batch_id, "purpose": purpose},
        )
        return run

    def _results(self, run: BatchRun) -> list[dict[str, Any]]:
        """Both output files, parsed. **The error file is read, not ignored.**

        An item the API rejected appears only in `error_file_id`. Skipping it would leave the run
        with fewer rows than it submitted and no record of why, which is the failure mode 06 §7.3
        exists to prevent.
        """
        current = self.api().batches.retrieve(run.batch_id)
        out: list[dict[str, Any]] = []
        for attribute in ("output_file_id", "error_file_id"):
            file_id = field_of(current, attribute)
            if not file_id:
                continue
            try:
                content = self.api().files.content(str(file_id))
            except Exception as exc:  # noqa: BLE001 - a download failure is reported, not raised
                log.warning(
                    "could not download %s %s: %s",
                    attribute,
                    file_id,
                    exc,
                    extra={"event": "batch_download_failed", "batch_id": run.batch_id},
                )
                continue
            text = field_of(content, "text")
            if text is None:
                raw = content.read() if hasattr(content, "read") else content
                text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            out.extend(parse_jsonl(str(text)))
        return out

    @staticmethod
    def _reorder(run: BatchRun, items: Sequence[BatchItem]) -> None:
        order = {item.custom_id: index for index, item in enumerate(items)}
        run.outcomes.sort(key=lambda outcome: order.get(outcome.custom_id, len(order)))

    def _record_submission(
        self, run: BatchRun, *, purpose: str, model: str, input_file_id: str
    ) -> None:
        self._write_experiment(
            run,
            purpose=purpose,
            model=model,
            status="submitted",
            finished_at=None,
            paid_usd=0.0,
            extra={"input_file_id": input_file_id},
        )

    def _complete_submission(self, run: BatchRun, *, purpose: str, model: str) -> None:
        self._write_experiment(
            run,
            purpose=purpose,
            model=model,
            status="collected",
            finished_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            paid_usd=run.billed_usd,
        )

    def _write_experiment(
        self,
        run: BatchRun,
        *,
        purpose: str,
        model: str,
        status: str,
        finished_at: str | None,
        paid_usd: float,
        extra: dict[str, Any] | None = None,
    ) -> None:
        notes: dict[str, Any] = {
            "batch_ids": [run.batch_id],
            "provider": PROVIDER,
            "status": status,
            "n_submitted": run.submitted,
            "purpose": purpose,
            "model": model,
        }
        notes.update(extra or {})
        if status == "collected":
            notes["turnaround_seconds"] = run.turnaround_seconds
            notes["counts"] = run.counts
        try:
            self.conn.execute(
                "INSERT OR REPLACE INTO experiments (exp_id, config_yaml, started_at, "
                "finished_at, paid_usd, notes) VALUES (?,?,?,?,?,?)",
                (
                    f"batch:{run.batch_id}",
                    f"model={model} purpose={purpose}",
                    datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    finished_at,
                    paid_usd,
                    json.dumps(notes),
                ),
            )
            self.conn.commit()
        except Exception as exc:  # never let bookkeeping stop a paid run
            log.warning(
                "could not record batch %s (%s): %s",
                run.batch_id,
                status,
                exc,
                extra={"event": "batch_record_failed", "batch_id": run.batch_id},
            )

    def _poll(self, run: BatchRun) -> str:
        """Poll until the batch reaches a terminal status or the deadline passes."""
        deadline = self.clock() + self.max_wait_seconds
        status = "unknown"
        while True:
            try:
                current = self.api().batches.retrieve(run.batch_id)
            except Exception as exc:  # a poll failure is not a batch failure; retry it
                log.warning(
                    "poll failed (%s); retrying in %.0fs",
                    exc,
                    self.poll_seconds,
                    extra={"event": "batch_poll_error", "batch_id": run.batch_id},
                )
            else:
                status = str(field_of(current, "status") or "unknown")
                run.polls += 1
                if status in TERMINAL:
                    return status
            if self.clock() >= deadline:
                return status
            self.sleep(self.poll_seconds)

    # ------------------------------------------------------------------ records

    def _collect(
        self,
        result: Any,
        model: str,
        purpose: str,
        item: BatchItem,
        key: str,
        schema: dict[str, Any] | None,
        *,
        free_tier: bool,
    ) -> BatchOutcome:
        """One result line -> one ledger row, and a parsed answer when it is valid."""
        reported = field_of(result, "error")
        if reported:
            message = field_of(reported, "message") or field_of(reported, "code")
            return self._failure(
                "error_batch_item",
                str(message or reported),
                model,
                purpose,
                item,
                key,
                free_tier=free_tier,
            )

        response = field_of(result, "response")
        http_status = field_of(response, "status_code")
        body = field_of(response, "body")
        if http_status is not None and int(http_status) >= 400:
            inner = field_of(body, "error")
            message = field_of(inner, "message") or f"HTTP {http_status}"
            return self._failure(
                f"error_{int(http_status)}",
                str(message),
                model,
                purpose,
                item,
                key,
                free_tier=free_tier,
            )

        input_tokens, output_tokens, reasoning = openai_usage(field_of(body, "usage"))
        cost = cost_of(
            model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            free_tier=free_tier,
            batch=True,  # DEC-014 + DEC-109: a batch item is reported at the batch list price
        )
        text = openai_text(field_of(body, "choices"))

        try:
            parsed = extract_json(text) if schema is not None else text
        except ValueError as exc:
            record = self._record(
                "invalid_json",
                model,
                purpose,
                item,
                key,
                input_tokens,
                output_tokens,
                reasoning,
                cost,
                error=str(exc),
                response_json=text[:4000],
            )
            self._store(record)
            return BatchOutcome(
                custom_id=item.custom_id, status="invalid_json", record=record, error=str(exc)
            )

        record = self._record(
            "ok",
            model,
            purpose,
            item,
            key,
            input_tokens,
            output_tokens,
            reasoning,
            cost,
            response_json=json.dumps(parsed, ensure_ascii=False)
            if schema is not None
            else str(parsed),
        )
        self._store(record)
        return BatchOutcome(custom_id=item.custom_id, status="ok", parsed=parsed, record=record)

    def _failure(
        self,
        status: str,
        error: str,
        model: str,
        purpose: str,
        item: BatchItem,
        key: str,
        *,
        free_tier: bool,
    ) -> BatchOutcome:
        record = self._record(
            status,
            model,
            purpose,
            item,
            key,
            0,
            0,
            0,
            cost_of(model, input_tokens=0, output_tokens=0, free_tier=True, batch=True),
            error=error,
        )
        self._store(record)
        return BatchOutcome(custom_id=item.custom_id, status=status, record=record, error=error)

    def _record(
        self,
        status: str,
        model: str,
        purpose: str,
        item: BatchItem,
        key: str,
        input_tokens: int,
        output_tokens: int,
        reasoning_tokens: int,
        cost: Any,
        *,
        error: str | None = None,
        response_json: str = "",
    ) -> CallRecord:
        return CallRecord(
            arm=self._current_arm,
            call_id=uuid.uuid4().hex,
            cache_key=key,
            provider=PROVIDER,
            model=model,
            purpose=purpose,
            run_id=item.run_id,
            seed=item.seed,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            # Reported, and deliberately NOT added to the output side: the vendor bills them there
            # already, and the ledger has to match the bill.
            thinking_tokens=reasoning_tokens,
            list_price_usd=cost.list_usd,
            billed_usd=cost.billed_usd,
            free_tier=cost.free_tier,
            latency_ms=0,  # a batch has no per-item latency; turnaround is on the BatchRun
            status=status,
            created_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            response_json=response_json,
            error=error,
            trimmed=item.trimmed,
            n_trimmed=item.n_trimmed,
        )

    def _cached_record(
        self, hit: Any, key: str, model: str, purpose: str, item: BatchItem
    ) -> CallRecord:
        return CallRecord(
            arm=self._current_arm,
            call_id=hit.call_id,
            cache_key=key,
            provider=PROVIDER,
            model=model,
            purpose=purpose,
            run_id=item.run_id,
            seed=item.seed,
            input_tokens=hit.input_tokens,
            output_tokens=hit.output_tokens,
            thinking_tokens=hit.thinking_tokens,
            list_price_usd=hit.list_price_usd,
            billed_usd=0.0,  # a cache hit costs nothing
            free_tier=hit.free_tier,
            latency_ms=0,
            status="ok",
            created_at=hit.created_at,
            response_json=hit.response_json,
            cached=True,
            trimmed=item.trimmed,
            n_trimmed=item.n_trimmed,
        )

    def _store(self, record: CallRecord) -> None:
        cache_mod.store(self.conn, record)
