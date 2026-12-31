"""RQ3's five steps, wired to the command line. **Every paid step dry-runs first.**

Until 31 December 2026 seed sampling, injection, diagnosis, the arms and the table existed as
tested library code with **nothing wired to the CLI** (`reports/rq3_readiness.md` §6), so DEC-091's
first precondition — a committed dev/test seed split — could not be produced at all. This module is
the missing entry point and nothing more: **every computation it performs is a call into
`seeds.py`, `inject.py`, `fixer.py`, `replay.py`, `verify.py` or `rq3.py`**, which are unchanged.

**The five steps, in the order they must run:**

* **`seeds`** — samples questions, runs the clean app 3x each, keeps the stable tasks, and
  **writes the split and its hash**. Pays.
* **`inject`** — rewrites one step per trace, keeps the ones the fault breaks, and **exports 5
  traces per fault type for a human to read**. Pays.
* **`diagnose`** — asks the **cheap model only** which step failed. Pays.
* **`repair`** — one Fixer patch per trace, then 3 fix + 3 control + 2 regression runs. Pays.
* **`analyse`** — T8, the verdict, the dropped pairs, the sensitivity check, and the split by
  right or wrong diagnosis. **Pays nothing and calls nothing.**

**Four properties every paid step has, and they are tested rather than described:**

1. **`--dry-run` prints the projection and calls nothing.** It never constructs a client.
2. **`--limit-usd` refuses before the first call** if the projection exceeds it, which is a
   different thing from the global budget guard and sits in front of it.
3. **Resume never pays twice.** Each step writes one artefact per unit of work and skips any unit
   whose artefact is already on disk, so a killed run continues instead of restarting.
4. **The projection is printed whatever happens**, because a step that spends without saying what
   it expected to spend cannot be checked afterwards.

⛔ **`diagnose` uses the cheap model only, so RQ3 does not test the router.** That is stated here,
printed by the command, and written into the report: RQ3 asks whether a *Fixer* repairs a trace,
and the escalation policy the rest of this project is about takes no part in it. Reading an RQ3
result as evidence about routing would be reading a different experiment.

**Nothing here can spend before 11 January 2027** (DEC-100), and the whole day is capped at
`RQ3_TOTAL_LIMIT_USD`.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentdoctor.llm.pricing import is_free_tier
from agentdoctor.logging_setup import get_logger
from agentdoctor.paths import DATA_DIR, REPO_ROOT, REPORTS_DIR, SPLITS_DIR
from agentdoctor.researchdesk import cost, fixer, inject, replay, rq3, seeds, verify
from agentdoctor.researchdesk.trace import (
    FAULT_FAMILY,
    HARD_FAULTS,
    FaultType,
    Injection,
    Label,
    Step,
    Trace,
)

log = get_logger("researchdesk.desk")

#: Working state. **Git-ignored**: it carries task and step text lifted out of a public dataset,
#: which is the same reason `data/exports/` is ignored, and every file is regenerable by re-running
#: the step that wrote it.
RQ3_DIR = DATA_DIR / "rq3"
#: The one artefact that **is** committed, because DEC-091's first precondition is that it exists
#: in the repository before injection starts.
SPLIT_PATH = SPLITS_DIR / "rq3_seeds.json"
#: The clean traces seed sampling paid for. One directory per seed task, one file per correct run.
#: A **function**, not a constant: a test that redirects `RQ3_DIR` to a temporary directory would
#: otherwise have to remember to redirect every path derived from it too, and the one it forgets is
#: the one that writes into the real repository.
def clean_dir() -> Path:
    return RQ3_DIR / "clean"


def day_spend_path() -> Path:
    """What each step has committed today, so the day's total is enforced and not merely stated."""
    return RQ3_DIR / "day_spend.json"

#: Five traces per fault type, for a human to read before 100 are built on the same injector.
HUMAN_CHECK_DIR = DATA_DIR / "exports" / "rq3_injection_check"
RESULT_PATH = REPORTS_DIR / "rq3_results.md"

#: The whole RQ3 day, from `reports/rq3_readiness.md` §4 and Rehman's instruction.
RQ3_TOTAL_LIMIT_USD = 3.30

#: Per step, so one step cannot eat the day. Sized from the **largest balanced plan that fits**
#: ($3.2881 at 24 traces per fault type), each with about 8% headroom.
#:
#: ⛔ **They no longer sum to less than the day, and that rule is withdrawn (1 Jan 2027).** It held
#: only while the plan was priced at 5 calls per run; re-priced at the measured **5.865** and with
#: injection's admissibility replay, the plan is **$3.2881** — 99.6% of the day — so caps that
#: covered their own steps could not also sum under it. The sum rule was the wrong guard anyway:
#: what binds is the **day**, which `assert_day_has_room` now enforces directly against the running
#: total of everything already projected. This is the same shape as the $20 global cap binding over
#: per-purpose caps that sum to $27.19 (PROGRESS §6).
STEP_LIMITS_USD: dict[str, float] = {
    "seeds": 1.47,
    "inject": 0.63,
    "diagnose": 0.11,
    "repair": 1.34,
}

#: How many traces of each fault type a human reads before the rest are built (03 §3.4).
HUMAN_CHECK_PER_FAULT = 5
#: The seed every selection in this module uses: the balanced pick of traces to diagnose and to
#: repair, and the pairing of clean tasks to patches. One number so the whole day is reproducible.
SELECTION_SEED = 42
#: `live.TECHNICAL_FAILURE` starts with this. Matched as a substring because the app embeds the
#: marker in the final answer rather than returning it bare.
TECHNICAL_FAILURE_MARKER = "<<TECHNICAL_FAILURE"
#: DEC-091: two clean seed tasks per patch.
REGRESSION_SEEDS = verify.REGRESSION_SEEDS


class LimitExceeded(RuntimeError):
    """A step's projection is over the limit it was given. Nothing was called."""


class SplitMissing(RuntimeError):
    """A step needs the dev/test seed split and it has not been written."""


class SplitNotCommitted(RuntimeError):
    """The split exists but is not committed, so a later result could not be checked against it."""


class NothingToDo(RuntimeError):
    """A step was asked to run with no work left and no inputs."""


class RegressionArmUntested(RuntimeError):
    """`repair` was asked to run without the clean seed tasks DEC-091's regression arm needs.

    **An untested regression arm must never count as a pass.** DEC-112 reads the *share* of patches
    that broke both of their clean tasks, and a share computed over an arm that never ran is not
    0% — it is undefined. Before 1 Jan 2027 the CLI called `cmd_repair` with no clean seeds at all,
    so every `regressions` count was 0 and the side-condition passed with nothing tested.
    """


@dataclass(frozen=True)
class InjectionReport:
    """What `inject` tried, kept and rejected, per fault type.

    Without `tried`, "we kept 25" cannot be read against "out of how many?" — and the share that
    survives the replay gate is the one number that says whether the injector is producing faults
    that matter or faults that do not fire.
    """

    tried: dict[str, int]
    kept: dict[str, int]
    rejected: dict[str, int]
    #: Candidates the admissibility checks refused, which is a different failure from a candidate
    #: that was admissible and simply did not break the run.
    inadmissible: dict[str, int]
    #: True when the step stopped at `HUMAN_CHECK_PER_FAULT` and is waiting to be told a person
    #: has read the exported sample.
    paused_for_human_check: bool = False
    exported: int = 0

    def as_payload(self) -> dict[str, Any]:
        return {
            "tried": self.tried,
            "kept": self.kept,
            "rejected": self.rejected,
            "inadmissible": self.inadmissible,
            "paused_for_human_check": self.paused_for_human_check,
            "exported": self.exported,
        }


# --------------------------------------------------------------------------- the projection


@dataclass(frozen=True)
class Projection:
    """What a step expects to spend, printed before it spends it."""

    step: str
    model: str
    calls: int
    cached: int
    list_usd: float
    paid_usd: float
    note: str = ""

    def describe(self) -> str:
        return "\n".join(
            [
                f"=== DRY RUN: researchdesk {self.step} ===",
                f"model          : {self.model}",
                f"calls to make  : {self.calls:,}   (already done: {self.cached:,})",
                f"projected list : ${self.list_usd:.4f}",
                f"projected paid : ${self.paid_usd:.4f}",
                f"step limit     : ${STEP_LIMITS_USD.get(self.step, 0.0):.2f}"
                f"   RQ3 day cap  : ${RQ3_TOTAL_LIMIT_USD:.2f}"
                f"   committed so far: ${sum(day_spend().values()):.4f}",
                *([f"note           : {self.note}"] if self.note else []),
            ]
        )

    def check(self, limit_usd: float | None, *, record: bool = True) -> None:
        """Refuse before the first call. Sits **in front of** the global budget guard.

        Three gates in order: `--limit-usd`, the step's own cap, and **the day's running total**.
        The third is the one that binds — the caps sum to more than the day (see
        `STEP_LIMITS_USD`), so without it four steps each inside their cap could together exceed
        $3.30.
        """
        ceiling = STEP_LIMITS_USD.get(self.step)
        for name, value in (("--limit-usd", limit_usd), (f"the {self.step} step's cap", ceiling)):
            if value is not None and self.paid_usd > value:
                raise LimitExceeded(
                    f"researchdesk {self.step} projects ${self.paid_usd:.4f} paid, over {name} of "
                    f"${value:.4f}. Nothing was called. Lower the work with --limit, or raise the "
                    "cap deliberately and commit that change."
                )
        assert_day_has_room(self.step, self.paid_usd, record=record)


def project(
    step: str,
    *,
    calls: int,
    cached: int,
    model: str,
    tokens_in: int,
    tokens_out: int,
    note: str = "",
) -> Projection:
    """Price `calls` of one model at the dated list price. Arithmetic only; calls nothing."""
    price_in, price_out = cost.list_price(model)
    #: `calls` arrives fractional because a run is 5.865 calls, not 5 (fault 9). The **money** is
    #: computed on the fraction, because that is what the ledger will bill; the **count** is rounded
    #: up, because a projection that promises 105.57 calls is not a projection anybody can check.
    usd = calls * (tokens_in * price_in + tokens_out * price_out) / 1_000_000
    free = is_free_tier(model)
    return Projection(
        step=step,
        model=model,
        calls=math.ceil(calls),
        cached=math.ceil(cached),
        list_usd=usd,
        paid_usd=0.0 if free else usd,
        note=note,
    )


def day_spend() -> dict[str, float]:
    """What each step has already committed today, read off disk."""
    if not day_spend_path().is_file():
        return {}
    payload = json.loads(day_spend_path().read_text(encoding="utf-8"))
    return {str(k): float(v) for k, v in (payload.get("committed") or {}).items()}


def assert_day_has_room(step: str, paid_usd: float, *, record: bool = True) -> None:
    """Refuse if this step would take the RQ3 day over `RQ3_TOTAL_LIMIT_USD`.

    **This is the guard that binds.** The per-step caps sum to more than the day now that the plan
    is priced at the measured 5.865 calls per run, so a rule about their sum would be decoration.
    A step's own commitment **replaces** its previous one rather than adding to it, because a
    resumed step re-projects only the work that is left.

    Recording is skipped on a dry run: a projection nobody acted on must not consume the day.
    """
    committed = day_spend()
    committed[step] = paid_usd
    total = sum(committed.values())
    if total > RQ3_TOTAL_LIMIT_USD:
        others = ", ".join(
            f"{name} ${value:.4f}" for name, value in sorted(committed.items()) if name != step
        )
        raise LimitExceeded(
            f"researchdesk {step} projects ${paid_usd:.4f}, which takes the RQ3 day to "
            f"${total:.4f} over its ${RQ3_TOTAL_LIMIT_USD:.2f} cap "
            f"({others or 'nothing else yet'}). "
            "Nothing was called. **The cap is not raised to fit a plan** — "
            "`cost.largest_plan_that_fits` prints the biggest balanced plan that does fit, and its "
            "smallest detectable effect."
        )
    if record:
        _write_json(
            day_spend_path(),
            {
                "cap_usd": RQ3_TOTAL_LIMIT_USD,
                "committed": committed,
                "total_usd": total,
                "updated": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )


# --------------------------------------------------------------------------- the split


def split_hash(split: seeds.SeedSplit) -> str:
    """A hash of the split's own contents, so a later result can be tied to the split it used."""
    payload = json.dumps({"dev": list(split.dev), "test": list(split.test)}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_split(split: seeds.SeedSplit, *, sampled: int, stable: int, salt: str) -> dict[str, Any]:
    """Write `data/splits/rq3_seeds.json`. **Committing it is a separate, deliberate act.**"""
    payload = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "salt": salt,
        "n_sampled": sampled,
        "n_stable": stable,
        "runs_for_stability": seeds.RUNS_FOR_STABILITY,
        "n_dev": len(split.dev),
        "n_test": len(split.test),
        "sha256": split_hash(split),
        "dev": list(split.dev),
        "test": list(split.test),
    }
    SPLIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPLIT_PATH.write_text(
        json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8", newline="\n"
    )
    return payload


def read_split(path: Path | None = None) -> tuple[seeds.SeedSplit, dict[str, Any]]:
    target = path or SPLIT_PATH
    if not target.is_file():
        raise SplitMissing(
            f"{target} does not exist. Run `agentdoctor researchdesk seeds` first — DEC-091's "
            "first precondition is a committed dev/test seed split, and only seed sampling can "
            "produce one."
        )
    payload = json.loads(target.read_text(encoding="utf-8"))
    split = seeds.SeedSplit(dev=tuple(payload["dev"]), test=tuple(payload["test"]))
    split.assert_disjoint()
    if payload.get("sha256") and payload["sha256"] != split_hash(split):
        raise SplitMissing(
            f"{target} has been edited: its recorded sha256 does not match its own contents."
        )
    return split, payload


def assert_split_committed(path: Path | None = None) -> None:
    """Refuse to inject against a split git does not have, or has differently.

    DEC-091's precondition is a **committed** split, and the reason is not bookkeeping: injection,
    diagnosis and every arm are built on top of it, so a split that changes afterwards invalidates
    all of them and leaves no evidence that it did. An uncommitted file can change without a trace.
    """
    target = path or SPLIT_PATH
    rel = target.relative_to(REPO_ROOT).as_posix()
    try:
        tracked = subprocess.run(
            ["git", "ls-files", "--error-unmatch", rel],
            cwd=REPO_ROOT,
            capture_output=True,
            timeout=60,
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", rel],
            cwd=REPO_ROOT,
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover - git is present here
        raise SplitNotCommitted(f"could not ask git about {rel}: {exc}") from exc
    if tracked.returncode != 0:
        raise SplitNotCommitted(
            f"{rel} is not tracked by git. Commit it before injecting: every trace, diagnosis and "
            "arm run is built on this split, and an uncommitted split can change without a trace."
        )
    if dirty.stdout.decode("utf-8", "replace").strip():
        raise SplitNotCommitted(
            f"{rel} has uncommitted changes. Commit them before injecting, for the same reason."
        )


#: The same function under a second name. `cmd_inject` calls `assert_split_committed`, which the
#: tests patch to a no-op so they can drive the other five steps against a temporary split — and a
#: patched name cannot test itself. This alias is what the guard's own test calls, so the check is
#: exercised for real rather than only stubbed out.
_assert_split_committed = assert_split_committed


# --------------------------------------------------------------------------- trace storage


def trace_to_dict(trace: Trace) -> dict[str, Any]:
    """A **complete** Trace, injection record included.

    `Trace.for_diagnosis` and `Trace.for_fixer` deliberately drop fields, which is what makes
    DEC-027's blindness checkable — so neither can be used to persist one. This is the storage
    view, and it is only ever read by this module.
    """
    return {
        "run_id": trace.run_id,
        "question": trace.question,
        "reference_answer": trace.reference_answer,
        "final_answer": trace.final_answer,
        "split": trace.split,
        "seed_task_id": trace.seed_task_id,
        "steps": [
            {
                "idx": s.idx,
                "agent": s.agent,
                "kind": s.kind,
                "content": s.content,
                "tool_name": s.tool_name,
                "tool_args": s.tool_args,
                "reasoning": s.reasoning,
            }
            for s in trace.steps
        ],
        "label": None
        if trace.label is None
        else {"agent": trace.label.agent, "step": trace.label.step, "mode": trace.label.mode},
        "injection": None
        if trace.injection is None
        else {
            "fault": str(trace.injection.fault),
            "step": trace.injection.step,
            "original_content": trace.injection.original_content,
            "injected_content": trace.injection.injected_content,
            "attempts": trace.injection.attempts,
            "admissibility": dict(trace.injection.admissibility),
        },
    }


def trace_from_dict(payload: dict[str, Any]) -> Trace:
    label = payload.get("label")
    injection = payload.get("injection")
    return Trace(
        run_id=payload["run_id"],
        question=payload["question"],
        reference_answer=payload["reference_answer"],
        steps=tuple(Step(**step) for step in payload["steps"]),
        final_answer=payload.get("final_answer"),
        label=None if label is None else Label(**label),
        injection=None
        if injection is None
        else Injection(
            fault=FaultType(injection["fault"]),
            step=injection["step"],
            original_content=injection["original_content"],
            injected_content=injection["injected_content"],
            attempts=injection.get("attempts", 1),
            admissibility=dict(injection.get("admissibility") or {}),
        ),
        split=payload.get("split", "test"),
        seed_task_id=payload.get("seed_task_id"),
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


def rel(path: Path) -> str:
    """Repo-relative when it can be, absolute otherwise. A test writes to a temp directory."""
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _safe_stem(run_id: str) -> str:
    """A directory-safe stem from a run or task id, which may contain slashes and dots."""
    return hashlib.sha256(run_id.encode("utf-8")).hexdigest()[:16]


def _safe_name(run_id: str) -> str:
    """The same stem as a file name. Kept separate: a stem that ends in `.json` makes a poor
    directory, which is how the clean-trace store first came out as `clean/<hash>.json/`."""
    return _safe_stem(run_id) + ".json"


def load_clean_traces(
    split: seeds.SeedSplit, *, per_task: int = 1, root: Path | None = None
) -> list[Trace]:
    """The stored clean traces of the **test** split, one (or `per_task`) per seed task.

    ⛔ **Dev seeds are not returned, and that is the point.** 03 §3.2: dev seeds build the Fixer and
    the injector prompts and never reach a reported number. `inject` also refuses a dev-seed trace
    individually, so this is the first of two guards rather than the only one.

    Ordered by seed task so the caller sees a deterministic pool, and `per_task = 1` by default
    because DEC-114 wants injection spread over **as many different questions as possible**: taking
    one trace per question and then cycling the fault types maximises the question count for a
    given number of traces.
    """
    root = root if root is not None else clean_dir()
    if not root.is_dir():
        return []
    wanted = {_safe_stem(task): task for task in split.test}
    out: list[Trace] = []
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or directory.name not in wanted:
            continue
        for path in sorted(directory.glob("*.json"))[:per_task]:
            trace = trace_from_dict(json.loads(path.read_text(encoding="utf-8")))
            if trace.seed_task_id in split.dev:  # belt and braces; the name match should prevent it
                continue
            out.append(trace)
    return out


def balanced_selection(names: Sequence[str], *, cap: int, seed: int = 42) -> list[str]:
    """Pick `cap` artefact names spread **evenly across fault types**, at a fixed seed.

    ⛔ **Fault 4, fixed 1 Jan 2027.** `diagnose` and `repair` both took `sorted(...)[:cap]`. The
    names start `F1-`…`F6-`, so with 25 traces per fault type and a cap of 100 the selection was
    F1, F2, F3, F4 and **nothing from F5 or F6** — two of the six fault types would never have
    been repaired, and table T8 would have had two empty rows that nobody chose to leave empty.

    Round-robin over the fault prefixes, with the names *inside* each fault shuffled by a seeded
    RNG so the choice within a type is not alphabetical either. Deterministic: the same inputs and
    the same seed give the same list, which is what makes the written selection checkable.
    """
    buckets: dict[str, list[str]] = {}
    for name in sorted(names):
        buckets.setdefault(name.split("-", 1)[0], []).append(name)
    rng = random.Random(seed)
    for bucket in buckets.values():
        rng.shuffle(bucket)

    out: list[str] = []
    order = sorted(buckets)
    position = 0
    while len(out) < cap and any(buckets[key] for key in order):
        key = order[position % len(order)]
        if buckets[key]:
            out.append(buckets[key].pop())
        position += 1
    return out


def regression_seeds_for(
    subject: Trace, pool: Sequence[Trace], *, seed: int = 42, n: int = REGRESSION_SEEDS
) -> list[Trace]:
    """`n` stable clean **test-split** tasks for one patch, never the subject's own question.

    ⛔ **Fault 3, fixed 1 Jan 2027.** The CLI called `cmd_repair` with no clean seeds at all, so
    `verify_trace` iterated an empty list, every `regressions` count was 0, and DEC-112's
    side-condition passed with **nothing tested**. An untested regression arm is worse than no
    arm: it reads as evidence that no patch broke anything.

    The subject's own question is excluded because a patch that breaks the very run it was written
    for is a *failed repair*, which the fix arm already measures. The regression arm asks a
    different question — does the patch break something that was working — and that needs a
    different task. Chosen at a fixed seed so the pairing is reproducible and reported.
    """
    others = sorted(
        (t for t in pool if t.seed_task_id and t.seed_task_id != subject.seed_task_id),
        key=lambda t: str(t.seed_task_id),
    )
    #: One trace per task: two regression runs on two runs of the *same* question would test one
    #: task twice and report it as two.
    by_task: dict[str, Trace] = {}
    for trace in others:
        by_task.setdefault(str(trace.seed_task_id), trace)
    candidates = [by_task[key] for key in sorted(by_task)]
    rng = random.Random(f"{seed}:{subject.run_id}")
    rng.shuffle(candidates)
    return candidates[:n]


def corpus_for(trace: Trace) -> Any:
    """The stored corpus of a trace's seed task, or `None` if it was never stored.

    `None` is not silently tolerated by the caller: `replay_with_fault` needs a corpus to recompute
    tool results, so a missing one surfaces as a dropped pair with a reason rather than as a run
    against an empty corpus that would answer nothing correctly.
    """
    from agentdoctor.researchdesk.liveseams import corpus_from_dict

    if not trace.seed_task_id:
        return None
    path = clean_dir() / _safe_stem(str(trace.seed_task_id)) / "corpus.json"
    if not path.is_file():
        return None
    return corpus_from_dict(json.loads(path.read_text(encoding="utf-8")))


# --------------------------------------------------------------------------- the seams


@dataclass
class Desk:
    """The four places RQ3 touches a model, injected so a test can drive all five steps.

    `live()` is the only thing that builds a real client, and **nothing calls it on a dry run**.
    A test passes mocks and therefore proves, by the spend freeze not firing, that no client was
    constructed at all.
    """

    #: `(task_id, question, reference_answer, corpus, attempt) -> (trace, correct)`
    run_clean: Callable[..., tuple[Trace, bool]]
    #: `inject.InjectorClient`
    injector: Any
    #: `(trace, upto) -> ReplayResult` — **fault 2's gate**. `inject.build_candidate` returns a
    #: candidate, not a kept trace: only a replay from the injected step can show the fault was
    #: decisive. Until 1 Jan 2027 this seam did not exist and every admissible candidate was kept.
    inject_replay: Callable[..., replay.ReplayResult]
    #: `(trace) -> int` — the cheap model's step answer. RQ3 does not test the router.
    diagnoser: Callable[[Trace], int]
    #: `fixer.FixerClient`
    fixer_client: Any
    #: `verify.RunFn`
    replay_run: Callable[..., replay.ReplayResult]
    #: Questions to sample, as `pilot.sample_questions` returns them.
    questions: Callable[[int], list[dict[str, Any]]] = field(default=lambda n: [])

    @classmethod
    def live(cls, conn: Any = None, *, providers: dict[str, Any] | None = None) -> Desk:
        """Build the real seams on the ledgered client (`liveseams.build`).

        ⛔ **DEC-100 still refuses every provider client until 11 January 2027**, at the provider
        constructor — before the key and before the SDK import. Building these seams does not lift
        that and cannot: the freeze sits below everything here, which is why this method can exist
        today and a paid call still cannot.

        `providers` injects a provider **below** the shared client, which is how the end-to-end
        tests drive the real command line without mocking anything above it.
        """
        from agentdoctor.data import db
        from agentdoctor.researchdesk import liveseams

        connection = conn if conn is not None else db.connect()
        return liveseams.build(
            connection, corpus_of=corpus_for, providers=providers
        )


# --------------------------------------------------------------------------- step 1: seeds


def cmd_seeds(
    desk: Desk,
    *,
    n_questions: int = 300,
    #: `None` resolves to 03 §3.2's values **at call time**. A default captured at import time
    #: silently ignores a later change to the module constant, which is how an 8-question test run
    #: came to be told it could not fill a 20-task dev split.
    n_dev: int | None = None,
    runs: int | None = None,
    dry_run: bool = False,
    limit_usd: float | None = None,
    salt: str = "researchdesk-seed-split-v1",
) -> tuple[Projection, dict[str, Any] | None]:
    """Sample questions, run the clean app `runs`× each, keep the stable tasks, write the split.

    **Resume:** one file per task under `data/rq3/seed_runs/`, so a killed run continues from the
    task it reached. A task whose file exists is never run again.
    """
    n_dev = seeds.N_DEV_SEEDS if n_dev is None else n_dev
    runs = seeds.RUNS_FOR_STABILITY if runs is None else runs
    done_dir = RQ3_DIR / "seed_runs"
    already = {p.stem for p in done_dir.glob("*.json")} if done_dir.is_dir() else set()

    #: A dry run must not fetch the question list either: the sampler reads a dataset server, and
    #: "it is only metadata" is how a dry run stops being free of side effects. The count is all
    #: the projection needs, and `n_questions` is the count.
    rows: list[dict[str, Any]] = [] if dry_run else desk.questions(n_questions)
    todo = (
        [row for row in rows if _safe_stem(str(row["id"])) not in already]
        if rows
        else []
    )
    remaining = max(0, n_questions - len(already)) if dry_run else len(todo)

    projection = project(
        "seeds",
        calls=remaining * runs * cost.CALLS_PER_RUN,
        cached=len(already) * runs * cost.CALLS_PER_RUN,
        model=cost.AGENT_MODEL,
        tokens_in=cost.TOKENS_PER_AGENT_CALL_IN,
        tokens_out=cost.TOKENS_PER_AGENT_CALL_OUT,
        note=f"{remaining} question(s) left of {n_questions}, {runs} clean run(s) each",
    )
    print(projection.describe())
    if dry_run:
        print("DRY RUN: nothing was called, and no question list was fetched.")
        return projection, None
    projection.check(limit_usd)

    from agentdoctor.researchdesk.pilot import corpus_of

    for row in todo:
        task_id = str(row["id"])
        passes: list[bool] = []
        for attempt in range(runs):
            trace, correct = desk.run_clean(
                task_id=task_id,
                question=row["question"],
                reference_answer=row["answer"],
                corpus=corpus_of(row),
                attempt=attempt,
            )
            passes.append(bool(correct))
            #: ⛔ **Fault 1, fixed 1 Jan 2027. The clean traces were thrown away.** This loop bound
            #: the trace to `_trace` and stored only the pass/fail list, so three paid clean runs
            #: per question produced nothing `inject` could start from — which is how the CLI came
            #: to call `cmd_inject(traces=())` without anybody noticing it could keep nothing.
            #: A correct run is stored; a wrong one is not, because a seed task must be one the
            #: clean app gets right and only a correct run can be the base of an injection.
            if correct:
                directory = clean_dir() / _safe_stem(task_id)
                _write_json(directory / f"attempt-{attempt}.json", trace_to_dict(trace))
                #: The corpus the run saw, stored once per task. A replay recomputes tool results
                #: against it (`replay_with_fault`), so without it the arms could not re-run at
                #: all — which is the other half of fault 1: the traces were thrown away and so
                #: was the only thing that makes them replayable.
                corpus_file = directory / "corpus.json"
                if not corpus_file.exists():
                    from agentdoctor.researchdesk.liveseams import corpus_to_dict

                    row_corpus = corpus_of(row)
                    if row_corpus is not None:
                        _write_json(corpus_file, corpus_to_dict(row_corpus))
        _write_json(done_dir / _safe_name(task_id), {"task_id": task_id, "passes": passes})

    results = {
        json.loads(p.read_text(encoding="utf-8"))["task_id"]: json.loads(
            p.read_text(encoding="utf-8")
        )["passes"]
        for p in sorted(done_dir.glob("*.json"))
    }
    stable = seeds.stable_tasks(results)
    split = seeds.split_seeds(stable, n_dev=n_dev, salt=salt)
    payload = write_split(split, sampled=len(results), stable=len(stable), salt=salt)
    print(
        f"wrote {rel(SPLIT_PATH)}: {payload['n_dev']} dev + "
        f"{payload['n_test']} test of {payload['n_stable']} stable "
        f"({payload['n_sampled']} sampled), sha256 {payload['sha256'][:16]}"
    )
    print(
        "!! COMMIT THIS FILE NOW. `researchdesk inject` refuses to run against an uncommitted "
        "split, because every trace, diagnosis and arm run is built on it (DEC-091)."
    )
    return projection, payload


# --------------------------------------------------------------------------- step 2: inject


def cmd_inject(
    desk: Desk,
    *,
    traces: Sequence[Trace],
    kept_per_fault: int = 25,
    dry_run: bool = False,
    limit_usd: float | None = None,
    split_path: Path | None = None,
    seed: int = 0,
    human_check_done: bool = False,
) -> tuple[Projection, InjectionReport]:
    """Rewrite one step per trace and **keep only the ones the fault actually breaks**.

    ⛔ **Fault 2, fixed 1 Jan 2027.** `inject.build_candidate`'s own docstring says a candidate
    "is not yet a kept trace: `replay.replay_with_fault` decides that, because only the replayed
    final answer can show the fault was decisive". Until now every *admissible* candidate was
    written straight to disk, so the kept set contained traces whose fault changed nothing. The
    replay is now the gate: a candidate whose replayed answer is still **right** is rejected, and
    the tried / kept / rejected counts go to `injection_counts.json` per fault type.

    ⛔ **Fault 5, fixed the same day.** The human check was exported *after* every trace was built,
    which is a record and not a check. The step now **stops at `HUMAN_CHECK_PER_FAULT` kept traces
    per fault type**, exports them, and goes no further until it is called again with
    `human_check_done=True` — the flag being a person saying they read it.

    **Refuses an uncommitted split** before anything is priced, and skips any dev-seed trace.
    """
    split, _payload = read_split(split_path)
    assert_split_committed(split_path)

    out_dir = RQ3_DIR / "injected"
    already = {p.stem for p in out_dir.rglob("*.json")}
    stage_cap = kept_per_fault if human_check_done else min(kept_per_fault, HUMAN_CHECK_PER_FAULT)
    wanted = stage_cap * len(HARD_FAULTS)
    #: 03 §3.4 step 5: roughly half of the candidates survive the "did the fault break it" check,
    #: so twice as many are attempted. Over-attempting is the safe direction for a projection, and
    #: each attempt is now an injector call **plus** a replay, which `cost.py` prices separately.
    attempts = max(0, (wanted - len(already)) * 2)
    projection = project(
        "inject",
        calls=attempts,
        cached=len(already),
        model=cost.INJECTOR_MODEL,
        tokens_in=cost.TOKENS_PER_INJECTOR_CALL_IN,
        tokens_out=cost.TOKENS_PER_INJECTOR_CALL_OUT,
        note=(
            f"{wanted} kept traces wanted ({stage_cap} x {len(HARD_FAULTS)} fault types), "
            f"{len(already)} already on disk; roughly half of each attempt survives the replay. "
            + (
                "the human check is done, so this is the full run"
                if human_check_done
                else f"STAGED: stops at {HUMAN_CHECK_PER_FAULT} per fault for the human check"
            )
        ),
    )
    print(projection.describe())
    if dry_run:
        print("DRY RUN: nothing was called.")
        return projection, InjectionReport({}, {}, {}, {})

    projection.check(limit_usd)
    rng = random.Random(seed)
    keys = [str(f) for f in HARD_FAULTS]
    tried = dict.fromkeys(keys, 0)
    rejected = dict.fromkeys(keys, 0)
    inadmissible = dict.fromkeys(keys, 0)
    kept = dict.fromkeys(keys, 0)
    for existing in sorted(out_dir.rglob("*.json")):
        kept[existing.parent.name] = kept.get(existing.parent.name, 0) + 1

    #: DEC-114: cycle the fault types **inside** the trace loop rather than finishing one fault
    #: before starting the next, so the kept set spreads over as many different questions as
    #: possible instead of taking the first few questions six times each.
    for trace in traces:
        if all(kept[key] >= stage_cap for key in keys):
            break
        if trace.seed_task_id and trace.seed_task_id in split.dev:
            continue
        for fault in HARD_FAULTS:
            key = str(fault)
            if kept[key] >= stage_cap:
                continue
            path = out_dir / key / f"{fault}-{_safe_name(trace.run_id)}"
            if path.exists():
                continue
            tried[key] += 1
            try:
                candidate = inject.build_candidate(trace, fault, desk.injector, rng=rng)
            except (inject.NoValidTarget, inject.Inadmissible) as exc:
                inadmissible[key] += 1
                log.info("inadmissible %s on %s: %s", fault, trace.run_id, exc)
                continue
            #: **The gate.** Replay from the step before the injected one, with the fault active,
            #: and keep the candidate only if the run now answers **wrongly**. A candidate that
            #: still answers correctly is a fault that did not fire where it mattered.
            result = desk.inject_replay(candidate.trace, max(candidate.injection.step - 1, 0))
            if result.correct:
                rejected[key] += 1
                log.info(
                    "rejected %s on %s: the replayed answer is still correct",
                    fault,
                    trace.run_id,
                )
                continue
            #: The fault is in the **file name**, not only in the directory. The same clean trace
            #: is injected once per fault type, so a name derived from the run id alone collides
            #: across faults — and since `diagnose` and `repair` key their own artefacts on this
            #: name, a collision silently drops every fault but one.
            _write_json(
                path,
                {
                    **trace_to_dict(candidate.trace),
                    "replayed_final_answer": result.final_answer,
                    "fault_fired": result.fault_fired,
                },
            )
            kept[key] += 1

    paused = (not human_check_done) and any(kept[key] >= stage_cap for key in keys)
    exported = export_for_human_check()
    report = InjectionReport(
        tried=tried,
        kept=kept,
        rejected=rejected,
        inadmissible=inadmissible,
        paused_for_human_check=paused,
        exported=exported,
    )
    _write_json(RQ3_DIR / "injection_counts.json", report.as_payload())
    print(f"tried {tried}")
    print(f"kept {kept}")
    print(f"rejected by the replay gate {rejected}; inadmissible {inadmissible}")
    if paused:
        print(
            f"!! PAUSED at {HUMAN_CHECK_PER_FAULT} kept per fault type. {exported} trace(s) are in "
            f"{rel(HUMAN_CHECK_DIR)}. READ THEM, then run this again with --human-check-done. An "
            "injected step that does not read as a plausible mistake is a fault the whole of RQ3 "
            "would then be measuring, and after the rest are built it is too late to find out."
        )
    else:
        print(f"the human check is done ({exported} trace(s) exported); this was the full run.")
    return projection, report


def export_for_human_check(limit: int = HUMAN_CHECK_PER_FAULT) -> int:
    """Write `limit` injected traces per fault type, side by side with the original step."""
    written = 0
    for fault in HARD_FAULTS:
        source = RQ3_DIR / "injected" / str(fault)
        for path in sorted(source.glob("*.json"))[:limit]:
            trace = trace_from_dict(json.loads(path.read_text(encoding="utf-8")))
            assert trace.injection is not None
            _write_json(
                HUMAN_CHECK_DIR / str(fault) / path.name,
                {
                    "run_id": trace.run_id,
                    "fault": str(trace.injection.fault),
                    "family": FAULT_FAMILY[trace.injection.fault],
                    "step": trace.injection.step,
                    "question": trace.question,
                    "original_step_text": trace.injection.original_content,
                    "injected_step_text": trace.injection.injected_content,
                    "admissibility": trace.injection.admissibility,
                    "read_this_and_answer": (
                        "Does the injected step read as a mistake an agent could plausibly make, "
                        "rather than as text that was edited? If not, say so before the rest of "
                        "the traces are built on the same injector prompt."
                    ),
                },
            )
            written += 1
    return written


# --------------------------------------------------------------------------- step 3: diagnose


def cmd_diagnose(
    desk: Desk,
    *,
    cap: int = 150,
    dry_run: bool = False,
    limit_usd: float | None = None,
) -> tuple[Projection, dict[str, int]]:
    """Ask the **cheap model only** which step failed, for every kept trace.

    ⛔ **RQ3 does not test the router.** One model answers, there is no escalation and no strong
    arm, so nothing here is evidence about the cost-aware policy the rest of this project reports.
    It is printed as well as written down, because a reader who sees "diagnose" in an RQ3 log will
    otherwise assume the router was involved.
    """
    out_dir = RQ3_DIR / "diagnoses"
    #: ⛔ **Fault 4.** This was `sorted(...)[:cap]`, which selects by file name — and the names
    #: start `F1-`…`F6-`. Balanced across fault types at a fixed seed instead.
    available = {p.name: p for p in (RQ3_DIR / "injected").rglob("*.json")}
    chosen = balanced_selection(list(available), cap=cap, seed=SELECTION_SEED)
    sources = [available[name] for name in chosen]
    todo = [p for p in sources if not (out_dir / p.name).exists()]

    projection = project(
        "diagnose",
        calls=len(todo),
        cached=len(sources) - len(todo),
        model=cost.AGENT_MODEL,
        tokens_in=cost.TOKENS_PER_AGENT_CALL_IN * 3,
        tokens_out=cost.TOKENS_PER_AGENT_CALL_OUT,
        note="THE CHEAP MODEL ONLY: no escalation, no strong arm, so RQ3 does not test the router",
    )
    print(projection.describe())
    print(
        "!! RQ3 DOES NOT TEST THE ROUTER. One cheap model answers; the escalation policy takes no "
        "part in this experiment and no RQ3 number is evidence about it."
    )
    if dry_run:
        print("DRY RUN: nothing was called.")
        return projection, {}
    projection.check(limit_usd)

    counts = {"diagnosed": 0, "correct": 0}
    for path in todo:
        trace = trace_from_dict(json.loads(path.read_text(encoding="utf-8")))
        step = int(desk.diagnoser(trace))
        truth = trace.label.step if trace.label else None
        _write_json(
            out_dir / path.name,
            {
                "run_id": trace.run_id,
                #: ⛔ **Fault 7.** One clean trace is injected once per fault type, so `run_id`
                #: repeats and is not a key. `trace_key` is the artefact name, `F<n>-<hash>`,
                #: which identifies the trace **and** the fault.
                "trace_key": path.stem,
                "fault": str(trace.injection.fault) if trace.injection else None,
                "seed_task_id": trace.seed_task_id,
                "diagnosed_step": step,
                "labelled_step": truth,
                "correct": truth is not None and step == truth,
                "model_role": "cheap",
                "router": "not used: RQ3 does not test the router",
            },
        )
        counts["diagnosed"] += 1
        counts["correct"] += int(truth is not None and step == truth)
    print(f"diagnosed {counts['diagnosed']}, {counts['correct']} matching the labelled step")
    return projection, counts


# --------------------------------------------------------------------------- step 4: repair


def cmd_repair(
    desk: Desk,
    *,
    clean_seeds: Sequence[Trace] = (),
    cap: int = 100,
    dry_run: bool = False,
    limit_usd: float | None = None,
) -> tuple[Projection, dict[str, int]]:
    """One Fixer patch per trace, then 3 fix + 3 control + 2 regression runs (DEC-091).

    ⛔ **Fault 3.** `clean_seeds` is no longer optional in practice: a run with fewer than
    `REGRESSION_SEEDS` usable **test-split** tasks raises `RegressionArmUntested` before anything
    is priced. An arm that never ran must not report 0 regressions.

    ⛔ **Fault 4.** The selection is balanced across fault types at a fixed seed and is **written
    to disk before the first repair call**, so what was chosen can be checked after the money is
    gone rather than inferred from what survived.

    ⛔ **Fault 6.** Any failure of a single trace — a refused call, an empty reply, a
    `TECHNICAL_FAILURE`, a leak check, a disabled fault — is recorded as a **dropped pair** with
    the arm that broke and what the other arm scored. It does not stop the study and it is never
    counted as a wrong answer.

    **Resume:** one outcome file per trace. A trace whose outcome exists is never re-run, which
    matters more here than anywhere else — this step is eight app runs per trace.
    """
    diag_dir = RQ3_DIR / "diagnoses"
    out_dir = RQ3_DIR / "outcomes"

    usable_seeds = [t for t in clean_seeds if t.seed_task_id]
    distinct = {str(t.seed_task_id) for t in usable_seeds}
    enough_seeds = len(distinct) >= REGRESSION_SEEDS + 1
    def _refuse_untested() -> None:
        raise RegressionArmUntested(
            f"DEC-091's regression arm needs two stable clean TEST-split tasks per patch, and "
            f"neither of them may be the trace's own question — so at least {REGRESSION_SEEDS + 1} "
            f"distinct tasks must be supplied. Got {len(distinct)}. Nothing was called. An "
            "untested regression arm reports 0 regressions and passes DEC-112's "
            "side-condition with nothing tested, which is worse than having no arm at all. Run "
            "`researchdesk seeds` first; `load_clean_traces` is what fills this."
        )

    available = {p.name: p for p in diag_dir.glob("*.json")}
    chosen = balanced_selection(list(available), cap=cap, seed=SELECTION_SEED)
    diagnoses = [available[name] for name in chosen]
    todo = [p for p in diagnoses if not (out_dir / p.name).exists()]

    runs_each = 2 * verify.RUNS_PER_ARM + REGRESSION_SEEDS
    projection = project(
        "repair",
        calls=round(len(todo) * (1 + runs_each * cost.CALLS_PER_RUN)),
        cached=round((len(diagnoses) - len(todo)) * (1 + runs_each * cost.CALLS_PER_RUN)),
        model=cost.AGENT_MODEL,
        tokens_in=cost.TOKENS_PER_AGENT_CALL_IN,
        tokens_out=cost.TOKENS_PER_AGENT_CALL_OUT,
        note=(
            f"{len(todo)} trace(s) left: 1 Fixer patch + {verify.RUNS_PER_ARM} fix + "
            f"{verify.RUNS_PER_ARM} control + {REGRESSION_SEEDS} regression runs each, over "
            f"{len(distinct)} distinct clean task(s)"
        ),
    )
    print(projection.describe())
    if dry_run:
        #: A dry run makes no call, so it **prices** the step even when the regression arm has no
        #: seeds — and says so, which is more use than refusing to tell you what it would cost.
        if not enough_seeds:
            print(
                f"!! THE REGRESSION ARM HAS NO SEEDS: {len(distinct)} distinct clean task(s), and "
                f"DEC-091 needs {REGRESSION_SEEDS + 1}. A real run REFUSES here. Run "
                "`researchdesk seeds` first."
            )
        print("DRY RUN: nothing was called.")
        return projection, {}
    if not enough_seeds:
        _refuse_untested()
    projection.check(limit_usd)

    #: ⛔ **Fault 4.** Written **before** the first call, with the seed, so a reader can check that
    #: the selection was balanced rather than take the surviving outcomes as evidence of it.
    _write_json(
        RQ3_DIR / "repair_selection.json",
        {
            "seed": SELECTION_SEED,
            "cap": cap,
            "selected": chosen,
            "already_done": [p.name for p in diagnoses if p not in todo],
            "per_fault": {
                str(f): sum(1 for n in chosen if n.startswith(f"{f}-")) for f in HARD_FAULTS
            },
            "regression_pool_tasks": sorted(distinct),
        },
    )

    counts = {"repaired": 0, "dropped": 0}
    for path in todo:
        record = json.loads(path.read_text(encoding="utf-8"))
        source = next((p for p in (RQ3_DIR / "injected").rglob(path.name)), None)
        if source is None:
            log.warning("no injected trace for %s; skipped", record.get("run_id"))
            continue
        trace = trace_from_dict(json.loads(source.read_text(encoding="utf-8")))
        diagnosed = int(record["diagnosed_step"])
        seeds_for_patch = regression_seeds_for(trace, usable_seeds, seed=SELECTION_SEED)
        base = {
            "run_id": trace.run_id,
            "trace_key": path.stem,
            "fault": str(trace.injection.fault) if trace.injection else None,
            "seed_task_id": trace.seed_task_id,
            "diagnosed_step": diagnosed,
            "diagnosis_correct": bool(record.get("correct")),
            "regression_tasks": [t.seed_task_id for t in seeds_for_patch],
        }
        if len(seeds_for_patch) < REGRESSION_SEEDS:
            _write_json(
                out_dir / path.name,
                {
                    **base,
                    "dropped": True,
                    "reason": (
                        f"only {len(seeds_for_patch)} clean task(s) available for the regression "
                        "arm, which cannot be two"
                    ),
                    "broken_arm": "regression",
                    "fix_pass": None,
                    "control_pass": None,
                },
            )
            counts["dropped"] += 1
            continue

        #: The Fixer is given a **diagnosis**, which is an agent and a step. The step is the cheap
        #: model's answer; the agent is derived from the trace's own structure with
        #: `inject.owning_agent`, which reads which agent produced step *n* and **not** the label.
        diagnosis = fixer.Diagnosis(
            agent=inject.owning_agent(trace, diagnosed) or "Researcher",
            step=diagnosed,
            rationale="diagnosed by the cheap model; RQ3 does not test the router",
        )
        try:
            patch = fixer.propose_fix(trace, diagnosis, desk.fixer_client)
            outcome = verify.verify_trace(
                trace,
                patch,
                diagnosed,
                _technical_failure_guard(desk.replay_run),
                clean_seeds=seeds_for_patch,
            )
        except TechnicalFailure as exc:
            #: ⛔ **Fault 6.** A turn that could never be obtained is neither a pass nor a fail
            #: (DEC-091 §3). It was being scored as a wrong answer, because the app returns
            #: `TECHNICAL_FAILURE` as *text* and a wrong final answer is what `correct=False` means.
            _write_json(
                out_dir / path.name,
                {
                    **base,
                    "dropped": True,
                    "reason": str(exc),
                    "broken_arm": exc.arm,
                    "fix_pass": exc.fix_pass,
                    "control_pass": exc.control_pass,
                },
            )
            counts["dropped"] += 1
            continue
        except Exception as exc:  # noqa: BLE001 - every failure of ONE trace is a dropped pair
            #: ⛔ **Fault 6.** The `except` named `FixerLeak`, `FaultWasDisabled` and `ValueError`.
            #: A provider refusal is a `ProviderError`, a rate limit is a `RateLimited`, and both
            #: would have ended the whole study at trace 40 of 100. One trace failing is one
            #: dropped pair; it is not the run's business to decide which exception types a
            #: provider is allowed to raise. `KeyboardInterrupt` and `SystemExit` are not
            #: `Exception` and still stop the run, which is the one case where stopping is right.
            _write_json(
                out_dir / path.name,
                {
                    **base,
                    "dropped": True,
                    "reason": f"{type(exc).__name__}: {exc}",
                    "broken_arm": "fix",
                    "fix_pass": None,
                    "control_pass": None,
                },
            )
            counts["dropped"] += 1
            log.warning("dropped %s: %s: %s", path.stem, type(exc).__name__, exc)
            continue
        _write_json(
            out_dir / path.name,
            {
                **base,
                "fix_pass": outcome.fix_pass,
                "control_pass": outcome.control_pass,
                "regressions": outcome.regressions,
                "fault_fired": list(outcome.fault_fired),
                "dropped": False,
            },
        )
        counts["repaired"] += 1
    print(f"repaired {counts['repaired']}, dropped {counts['dropped']}")
    return projection, counts


class TechnicalFailure(RuntimeError):
    """A replay whose answer is the app's `TECHNICAL_FAILURE` marker. Never a wrong answer."""

    def __init__(self, arm: str, *, fix_pass: int | None = None, control_pass: int | None = None):
        super().__init__(f"TECHNICAL_FAILURE in the {arm} arm: a turn could never be obtained")
        self.arm = arm
        self.fix_pass = fix_pass
        self.control_pass = control_pass


def _technical_failure_guard(run: Callable[..., replay.ReplayResult]) -> Any:
    """Wrap a `RunFn` so a `TECHNICAL_FAILURE` answer raises instead of scoring as wrong.

    ⛔ **Fault 6.** `live.LedgeredClient.complete` returns the marker as **text**, so the app
    finishes with a final answer that is not the reference answer and `verify_trace` counts it as a
    failed repair. It is not a failed repair; it is a turn the harness never obtained, which
    DEC-091 §3 says is neither a pass nor a fail.

    The arm is inferred from whether a patch was passed, which is the only thing `verify_trace`
    varies between the two arms.
    """

    def guarded(trace: Trace, upto: int, patch: Any, attempt: int) -> replay.ReplayResult:
        result = run(trace, upto, patch, attempt)
        answer = str(result.final_answer or "")
        if TECHNICAL_FAILURE_MARKER in answer:
            raise TechnicalFailure("fix" if patch is not None else "control")
        return result

    return guarded


# --------------------------------------------------------------------------- step 5: analyse


@dataclass(frozen=True)
class Analysis:
    """Everything `analyse` reports, so the renderer and the tests read the same object."""

    rows: list[rq3.RQ3Result]
    sensitivity_rows: list[rq3.RQ3Result]
    dropped: list[rq3.DroppedPair]
    verdict: str
    by_diagnosis: dict[str, rq3.RQ3Result]
    flake_note: str = ""


def load_outcomes() -> tuple[list[verify.TraceOutcome], list[rq3.DroppedPair], dict[str, bool]]:
    """Read `data/rq3/outcomes/`. Dropped pairs come back separately, never as zeros.

    ⛔ **Fault 7.** `correct` was keyed on `run_id`, which repeats across fault types because one
    clean trace is injected once per type — so the record for F6 silently overwrote F1's, and the
    "split by whether the diagnosis was right" cut was computed from whichever fault sorted last.
    It is keyed on `trace_key` (`F<n>-<hash>`), which identifies the trace **and** the fault.

    ⛔ **Fault 6.** `fix_incomplete=True` was hard-coded, so every dropped pair claimed the fix arm
    broke even when it was the control or the regression arm. The stored `broken_arm` is read, and
    what the surviving arm scored comes back with it.
    """
    outcomes: list[verify.TraceOutcome] = []
    dropped: list[rq3.DroppedPair] = []
    correct: dict[str, bool] = {}
    for path in sorted((RQ3_DIR / "outcomes").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        key = str(record.get("trace_key") or path.stem)
        correct[key] = bool(record.get("diagnosis_correct"))
        if record.get("dropped"):
            arm = str(record.get("broken_arm") or "fix")
            dropped.append(
                rq3.DroppedPair(
                    run_id=record["run_id"],
                    fault=record.get("fault"),
                    reason=str(record.get("reason", "unrecorded")),
                    #: A regression-arm failure is recorded against the fix arm for the
                    #: sensitivity's purposes, because the patch is what could not be tested.
                    fix_incomplete=arm in {"fix", "both", "regression"},
                    control_incomplete=arm in {"control", "both"},
                    fix_pass=record.get("fix_pass"),
                    control_pass=record.get("control_pass"),
                )
            )
            continue
        outcomes.append(
            verify.TraceOutcome(
                run_id=record["run_id"],
                fault=record.get("fault"),
                diagnosed_step=int(record.get("diagnosed_step", -1)),
                fix_pass=int(record["fix_pass"]),
                control_pass=int(record["control_pass"]),
                regressions=int(record.get("regressions", 0)),
                fault_fired=tuple(record.get("fault_fired") or ()),
            )
        )
    return outcomes, dropped, correct


def question_map() -> dict[str, str]:
    """`run_id -> seed task`, for DEC-114's question-level bootstrap.

    Read from the injected traces, which each carry the seed task they were built from. A run id
    that is missing falls back to itself in `rq3.analyse`, which is the conservative reading: an
    unmapped trace counts as its own question rather than silently joining another's cluster.
    """
    out: dict[str, str] = {}
    for path in sorted((RQ3_DIR / "injected").rglob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("seed_task_id"):
            out[str(payload["run_id"])] = str(payload["seed_task_id"])
    return out


def cmd_analyse(
    *, split_path: Path | None = None, write: bool = True
) -> Analysis:
    """T8, the verdict, the dropped pairs, the sensitivity check, and the diagnosis split.

    **Refuses dev seeds**: `seeds.assert_reportable` raises rather than filtering, because quietly
    dropping a dev run from a reported set hides that it was there (03 §3.2).
    """
    split, _payload = read_split(split_path)
    outcomes, dropped, correct = load_outcomes()
    if not outcomes and not dropped:
        raise NothingToDo(
            "no outcomes in data/rq3/outcomes/. Run `researchdesk repair` first; `analyse` reads "
            "what is on disk and calls nothing."
        )

    task_of = _task_ids_of([o.run_id for o in outcomes] + [d.run_id for d in dropped])
    seeds.assert_reportable(task_of, split)

    #: DEC-114: the bootstrap's unit is the **question**, so every row gets the mapping.
    questions = question_map()
    rows = rq3.analyse_by_fault(outcomes, question_of=questions)
    sensitivity_rows = rq3.sensitivity(outcomes, dropped, question_of=questions)
    verdict = rq3.reconciled_verdict(rows, sensitivity_rows)

    #: ⛔ **Fault 7.** `correct` is keyed on `trace_key` (`F<n>-<hash>`), not on `run_id`, so a
    #: trace is matched by the pair (trace, fault) it actually is. An outcome whose key is missing
    #: is left out of both cells rather than guessed into one.
    key_of = {key: value for key, value in correct.items()}
    by_key = _keys_by_outcome(outcomes)
    by_diagnosis = {
        "diagnosis correct": rq3.analyse(
            [o for o, k in by_key if key_of.get(k) is True],
            label="diagnosis correct",
            question_of=questions,
        ),
        "diagnosis wrong": rq3.analyse(
            [o for o, k in by_key if key_of.get(k) is False],
            label="diagnosis wrong",
            question_of=questions,
        ),
    }
    analysis = Analysis(
        rows=rows,
        sensitivity_rows=sensitivity_rows,
        dropped=dropped,
        verdict=verdict,
        by_diagnosis=by_diagnosis,
        flake_note=(
            f"DEC-112's ceiling is {rq3.MAX_SHARE_BREAKING_BOTH:.0%} of patches breaking both "
            f"clean tasks, and it is only safe while the seed-task flake rate stays below "
            f"{rq3.TOLERABLE_FLAKE_RATE:.1%} (`scripts/rq3_regression_rule.py`)."
        ),
    )
    if write:
        _write_report(analysis)
    return analysis


def _keys_by_outcome(
    outcomes: Sequence[verify.TraceOutcome],
) -> list[tuple[verify.TraceOutcome, str]]:
    """Pair each outcome with its `trace_key`, read back off disk.

    `TraceOutcome` carries no key of its own — it is `verify.py`'s type and must stay that way —
    so the pairing is recovered from the artefact that produced it. Matched on (run id, fault),
    which together are what `trace_key` encodes.
    """
    keys: dict[tuple[str, str | None], str] = {}
    for path in sorted((RQ3_DIR / "outcomes").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        keys[(str(record["run_id"]), record.get("fault"))] = str(
            record.get("trace_key") or path.stem
        )
    return [(o, keys.get((o.run_id, o.fault), o.run_id)) for o in outcomes]


def _task_ids_of(run_ids: Sequence[str]) -> list[str]:
    """A run id carries its seed task id, so dev-seed leakage is checkable from the ids alone."""
    out: list[str] = []
    for path in sorted((RQ3_DIR / "injected").rglob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload["run_id"] in set(run_ids) and payload.get("seed_task_id"):
            out.append(str(payload["seed_task_id"]))
    return out


def _row(result: rq3.RQ3Result) -> str:
    return (
        f"| {result.label} | {result.n} | {result.n_questions or '—'} | {result.fix_rate:.1%} | "
        f"{result.control_rate:.1%} | {result.difference.as_percent()} | {result.mcnemar_p:.4f} | "
        f"{result.wilcoxon_p:.4f} | "
        f"{result.patches_breaking_both} ({result.share_breaking_both:.1%}) |"
    )


def _write_report(analysis: Analysis) -> Path:
    header = (
        "| set | n traces | n questions | fix | control | difference (95% CI) | McNemar p | "
        "Wilcoxon p | broke both |"
    )
    rule = "|---|---:|---:|---:|---:|---|---:|---:|---:|"
    lines = [
        "# RQ3 — table T8 and the verdict",
        "",
        f"**Generated {datetime.now(UTC).strftime('%Y-%m-%d')} by `agentdoctor researchdesk "
        "analyse`, which calls nothing and spends nothing.** DEC-091's metric, primary test and "
        "success rule, with DEC-112's regression side-condition.",
        "",
        "⛔ **RQ3 DOES NOT TEST THE ROUTER.** Diagnosis used the **cheap model only** — no "
        "escalation, no strong arm — so no number here is evidence about the cost-aware policy "
        "the rest of this project reports.",
        "",
        "⛔ **DEC-114: the 95% interval resamples QUESTIONS, not traces.** One clean question "
        "yields up to six injected traces, one per hard fault type, and they share a question, a "
        "corpus and a reference answer. The **n questions** column is the number the interval is "
        "really computed on. **McNemar and Wilcoxon are reported and both ignore this grouping** "
        "— they are paired tests over traces with no random effect for the question — and "
        "DEC-091's rule reads the interval, not a p-value.",
        "",
        "## The verdict",
        "",
        analysis.verdict,
        "",
        analysis.flake_note,
        "",
        "## Table T8",
        "",
        header,
        rule,
        *[_row(row) for row in analysis.rows],
        "",
        "## The same table with every dropped pair put back as a fail in its own arm",
        "",
        "DEC-091 §3 **drops** the pair, and that is the main rule. This is the sensitivity check "
        "DEC-107 fixed in advance: if it flips the verdict, the result is reported as **not "
        "established**, never as a pass.",
        "",
        header,
        rule,
        *[_row(row) for row in analysis.sensitivity_rows],
        "",
        "## Dropped pairs, with the arm and the reason",
        "",
    ]
    if analysis.dropped:
        lines += [
            "| run | fault | arm that broke | reason |",
            "|---|---|---|---|",
            *[
                f"| `{d.run_id}` | {d.fault or '—'} | "
                f"{'fix' if d.fix_incomplete else 'control'} | {d.reason} |"
                for d in analysis.dropped
            ],
        ]
    else:
        lines.append("**None.** Every pair completed both arms.")
    lines += [
        "",
        "## Split by whether the diagnosis was right",
        "",
        "A Fixer given the wrong step is being asked a different question, so the two are reported "
        "separately. ⚠️ **Post-hoc**: DEC-091 pre-specifies the pooled row and the per-fault rows, "
        "not this cut.",
        "",
        header,
        rule,
        *[_row(row) for row in analysis.by_diagnosis.values()],
        "",
    ]
    RESULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULT_PATH.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return RESULT_PATH
