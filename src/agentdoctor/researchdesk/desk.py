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
#: Five traces per fault type, for a human to read before 100 are built on the same injector.
HUMAN_CHECK_DIR = DATA_DIR / "exports" / "rq3_injection_check"
RESULT_PATH = REPORTS_DIR / "rq3_results.md"

#: The whole RQ3 day, from `reports/rq3_readiness.md` §4 and this session's instruction.
RQ3_TOTAL_LIMIT_USD = 3.30
#: Per step, so one step cannot eat the day. They sum to less than the total on purpose.
STEP_LIMITS_USD: dict[str, float] = {
    "seeds": 1.70,
    "inject": 0.45,
    "diagnose": 0.10,
    "repair": 1.00,
}
#: How many traces of each fault type a human reads before the rest are built (03 §3.4).
HUMAN_CHECK_PER_FAULT = 5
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
                f"   RQ3 day total: ${RQ3_TOTAL_LIMIT_USD:.2f}",
                *([f"note           : {self.note}"] if self.note else []),
            ]
        )

    def check(self, limit_usd: float | None) -> None:
        """Refuse before the first call. Sits **in front of** the global budget guard."""
        ceiling = STEP_LIMITS_USD.get(self.step)
        for name, value in (("--limit-usd", limit_usd), (f"the {self.step} step's cap", ceiling)):
            if value is not None and self.paid_usd > value:
                raise LimitExceeded(
                    f"researchdesk {self.step} projects ${self.paid_usd:.4f} paid, over {name} of "
                    f"${value:.4f}. Nothing was called. Lower the work with --limit, or raise the "
                    "cap deliberately and commit that change."
                )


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
    usd = calls * (tokens_in * price_in + tokens_out * price_out) / 1_000_000
    free = is_free_tier(model)
    return Projection(
        step=step,
        model=model,
        calls=calls,
        cached=cached,
        list_usd=usd,
        paid_usd=0.0 if free else usd,
        note=note,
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


def _rel(path: Path) -> str:
    """Repo-relative when it can be, absolute otherwise. A test writes to a temp directory."""
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _safe_name(run_id: str) -> str:
    """A file name from a run id, which may contain slashes and dots."""
    return hashlib.sha256(run_id.encode("utf-8")).hexdigest()[:16] + ".json"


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
    #: `(trace) -> int` — the cheap model's step answer. RQ3 does not test the router.
    diagnoser: Callable[[Trace], int]
    #: `fixer.FixerClient`
    fixer_client: Any
    #: `verify.RunFn`
    replay_run: Callable[..., replay.ReplayResult]
    #: Questions to sample, as `pilot.sample_questions` returns them.
    questions: Callable[[int], list[dict[str, Any]]] = field(default=lambda n: [])

    @classmethod
    def live(cls) -> Desk:  # pragma: no cover - refused by DEC-100 until 11 Jan 2027
        """Build the real seams. **Constructing any of them is what the spend freeze refuses.**"""
        raise NotImplementedError(
            "the live ResearchDesk seams are assembled on the day: nothing in this repository may "
            "construct a paid client before 11 January 2027 (DEC-100), and a `--dry-run` never "
            "needs one. Pass `Desk(...)` explicitly, which is what the tests do."
        )


# --------------------------------------------------------------------------- step 1: seeds


def cmd_seeds(
    desk: Desk,
    *,
    n_questions: int = 300,
    n_dev: int = seeds.N_DEV_SEEDS,
    runs: int = seeds.RUNS_FOR_STABILITY,
    dry_run: bool = False,
    limit_usd: float | None = None,
    salt: str = "researchdesk-seed-split-v1",
) -> tuple[Projection, dict[str, Any] | None]:
    """Sample questions, run the clean app `runs`× each, keep the stable tasks, write the split.

    **Resume:** one file per task under `data/rq3/seed_runs/`, so a killed run continues from the
    task it reached. A task whose file exists is never run again.
    """
    done_dir = RQ3_DIR / "seed_runs"
    already = {p.stem for p in done_dir.glob("*.json")} if done_dir.is_dir() else set()

    #: A dry run must not fetch the question list either: the sampler reads a dataset server, and
    #: "it is only metadata" is how a dry run stops being free of side effects. The count is all
    #: the projection needs, and `n_questions` is the count.
    rows: list[dict[str, Any]] = [] if dry_run else desk.questions(n_questions)
    todo = (
        [row for row in rows if _safe_name(str(row["id"]))[:-5] not in already]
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
            _trace, correct = desk.run_clean(
                task_id=task_id,
                question=row["question"],
                reference_answer=row["answer"],
                corpus=corpus_of(row),
                attempt=attempt,
            )
            passes.append(bool(correct))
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
        f"wrote {_rel(SPLIT_PATH)}: {payload['n_dev']} dev + "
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
) -> tuple[Projection, dict[str, int]]:
    """Rewrite one step per trace and keep the ones the fault actually breaks.

    **Refuses an uncommitted split** before anything is priced, and **exports the first
    `HUMAN_CHECK_PER_FAULT` kept traces of each fault type** so a person reads a sample of the
    injector's work before the remaining 20 per type are built on the same prompt.
    """
    split, _payload = read_split(split_path)
    assert_split_committed(split_path)

    out_dir = RQ3_DIR / "injected"
    already = {p.stem for p in out_dir.rglob("*.json")}
    wanted = kept_per_fault * len(HARD_FAULTS)
    #: 03 §3.4 step 5: roughly half of the candidates survive the "did the fault break it" check,
    #: so twice as many are attempted. Over-attempting is the safe direction for a projection.
    attempts = max(0, (wanted - len(already)) * 2)
    projection = project(
        "inject",
        calls=attempts,
        cached=len(already),
        model=cost.INJECTOR_MODEL,
        tokens_in=cost.TOKENS_PER_INJECTOR_CALL_IN,
        tokens_out=cost.TOKENS_PER_INJECTOR_CALL_OUT,
        note=(
            f"{wanted} kept traces wanted ({kept_per_fault} x {len(HARD_FAULTS)} fault types), "
            f"{len(already)} already on disk; roughly half of each attempt survives"
        ),
    )
    print(projection.describe())
    if dry_run:
        print("DRY RUN: nothing was called.")
        return projection, {}

    projection.check(limit_usd)
    rng = random.Random(seed)
    kept: dict[str, int] = {str(f): 0 for f in HARD_FAULTS}
    for existing in sorted(out_dir.rglob("*.json")):
        kept[existing.parent.name] = kept.get(existing.parent.name, 0) + 1

    for fault in HARD_FAULTS:
        for trace in traces:
            if kept[str(fault)] >= kept_per_fault:
                break
            if trace.seed_task_id and trace.seed_task_id in split.dev:
                continue
            try:
                candidate = inject.build_candidate(trace, fault, desk.injector, rng=rng)
            except (inject.NoValidTarget, inject.Inadmissible) as exc:
                log.info("skipped %s on %s: %s", fault, trace.run_id, exc)
                continue
            #: The fault is in the **file name**, not only in the directory. The same clean trace
            #: is injected once per fault type, so a name derived from the run id alone collides
            #: across faults — and since `diagnose` and `repair` key their own artefacts on this
            #: name, a collision silently drops every fault but one. It did, on the first run of
            #: the end-to-end test: 10 injected traces produced 2 outcomes.
            path = out_dir / str(fault) / f"{fault}-{_safe_name(candidate.trace.run_id)}"
            if path.exists():
                continue
            _write_json(path, trace_to_dict(candidate.trace))
            kept[str(fault)] += 1

    exported = export_for_human_check()
    print(f"kept per fault type: {kept}")
    print(
        f"exported {exported} trace(s) to "
        f"{_rel(HUMAN_CHECK_DIR)} - "
        f"{HUMAN_CHECK_PER_FAULT} per fault type. !! READ THEM before the rest are built on the "
        "same injector prompt: an injected step that does not read as a plausible mistake is a "
        "fault the whole of RQ3 would then be measuring."
    )
    return projection, kept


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
    sources = sorted((RQ3_DIR / "injected").rglob("*.json"))[:cap]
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

    **Resume:** one outcome file per trace. A trace whose outcome exists is never re-run, which
    matters more here than anywhere else — this step is eight app runs per trace.
    """
    diag_dir = RQ3_DIR / "diagnoses"
    out_dir = RQ3_DIR / "outcomes"
    diagnoses = sorted(diag_dir.glob("*.json"))[:cap]
    todo = [p for p in diagnoses if not (out_dir / p.name).exists()]

    runs_each = 2 * verify.RUNS_PER_ARM + REGRESSION_SEEDS
    projection = project(
        "repair",
        calls=len(todo) * (1 + runs_each * cost.CALLS_PER_RUN),
        cached=(len(diagnoses) - len(todo)) * (1 + runs_each * cost.CALLS_PER_RUN),
        model=cost.AGENT_MODEL,
        tokens_in=cost.TOKENS_PER_AGENT_CALL_IN,
        tokens_out=cost.TOKENS_PER_AGENT_CALL_OUT,
        note=(
            f"{len(todo)} trace(s) left: 1 Fixer patch + {verify.RUNS_PER_ARM} fix + "
            f"{verify.RUNS_PER_ARM} control + {REGRESSION_SEEDS} regression runs each"
        ),
    )
    print(projection.describe())
    if dry_run:
        print("DRY RUN: nothing was called.")
        return projection, {}
    projection.check(limit_usd)

    counts = {"repaired": 0, "dropped": 0}
    for path in todo:
        record = json.loads(path.read_text(encoding="utf-8"))
        source = next(
            (p for p in (RQ3_DIR / "injected").rglob(path.name)),
            None,
        )
        if source is None:
            log.warning("no injected trace for %s; skipped", record["run_id"])
            continue
        trace = trace_from_dict(json.loads(source.read_text(encoding="utf-8")))
        diagnosed = int(record["diagnosed_step"])
        #: The Fixer is given a **diagnosis**, which is an agent and a step. The step is the cheap
        #: model's answer; the agent is derived from the trace's own structure with
        #: `inject.owning_agent`, which reads which agent produced step *n* and **not** the label.
        #: Deriving it is what keeps the Fixer blind (DEC-027): the alternative is passing the
        #: labelled agent, which is the ground truth it is supposed to be repairing without.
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
                desk.replay_run,
                clean_seeds=clean_seeds,
            )
        except (fixer.FixerLeak, verify.FaultWasDisabled, ValueError) as exc:
            _write_json(
                out_dir / path.name,
                {
                    "run_id": trace.run_id,
                    "fault": str(trace.injection.fault) if trace.injection else None,
                    "dropped": True,
                    "reason": f"{type(exc).__name__}: {exc}",
                    "diagnosis_correct": bool(record.get("correct")),
                },
            )
            counts["dropped"] += 1
            continue
        _write_json(
            out_dir / path.name,
            {
                "run_id": outcome.run_id,
                "fault": outcome.fault,
                "diagnosed_step": outcome.diagnosed_step,
                "fix_pass": outcome.fix_pass,
                "control_pass": outcome.control_pass,
                "regressions": outcome.regressions,
                "fault_fired": list(outcome.fault_fired),
                "dropped": False,
                "diagnosis_correct": bool(record.get("correct")),
            },
        )
        counts["repaired"] += 1
    print(f"repaired {counts['repaired']}, dropped {counts['dropped']}")
    return projection, counts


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
    """Read `data/rq3/outcomes/`. Dropped pairs come back separately, never as zeros."""
    outcomes: list[verify.TraceOutcome] = []
    dropped: list[rq3.DroppedPair] = []
    correct: dict[str, bool] = {}
    for path in sorted((RQ3_DIR / "outcomes").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        correct[record["run_id"]] = bool(record.get("diagnosis_correct"))
        if record.get("dropped"):
            dropped.append(
                rq3.DroppedPair(
                    run_id=record["run_id"],
                    fault=record.get("fault"),
                    reason=str(record.get("reason", "unrecorded")),
                    fix_incomplete=True,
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

    rows = rq3.analyse_by_fault(outcomes)
    sensitivity_rows = rq3.sensitivity(outcomes, dropped)
    verdict = rq3.reconciled_verdict(rows, sensitivity_rows)

    by_diagnosis = {
        "diagnosis correct": rq3.analyse(
            [o for o in outcomes if correct.get(o.run_id)], label="diagnosis correct"
        ),
        "diagnosis wrong": rq3.analyse(
            [o for o in outcomes if not correct.get(o.run_id)], label="diagnosis wrong"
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
        f"| {result.label} | {result.n} | {result.fix_rate:.1%} | {result.control_rate:.1%} | "
        f"{result.difference.as_percent()} | {result.mcnemar_p:.4f} | {result.wilcoxon_p:.4f} | "
        f"{result.patches_breaking_both} ({result.share_breaking_both:.1%}) |"
    )


def _write_report(analysis: Analysis) -> Path:
    header = (
        "| set | n | fix | control | difference (95% CI) | McNemar p | Wilcoxon p | broke both |"
    )
    rule = "|---|---:|---:|---:|---|---:|---:|---:|"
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
