"""Re-ask a refused agent turn, a fixed number of times, **off by default**.

**DEC-107, accepted with changes on 31 December 2026. The flag still ships `enabled: false`** and
nothing in this module runs unless somebody turns it on deliberately and commits that change
(`configs/models.yaml`, `researchdesk.reask_on_refusal`). No paid call may happen before
11 January 2027 either way (DEC-100).

**What it is for.** At temperature 0.7 the 25 December trial lost runs to provider refusals —
`tool_use_failed`, *"Tool choice is none, but model called a tool"* — against **0%** at temperature
0, where the app was also near-deterministic and therefore useless for the paired design (DEC-098).
Groq's API reference says `tool_choice` defaults to `none` when no tools are sent, so **the request
is already as strict as the API allows**: what varies is the sample.

⛔ **The correction this module was audited into, 31 December 2026.** An earlier version of this
docstring said *"a 400 is deliberately not retryable in the shared client, so today a single refusal
ends the turn and the run is dropped"*, and sized the proposal against that. **It was wrong.** All
**818** refused `researchdesk` 400s in the ledger carry a `failed_generation` field, so
`ProviderError.is_schema_failure` is true for every one of them and the shared client
(`llm/client.py`, `_call_with_retries_inner`) already grants each a **repair retry**
(`MAX_JSON_REPAIRS = 1`, DEC-034). **The budget in force today is two attempts, not one**, and
the trial's measured loss — 6 of 200 runs, 3.0% — is what two attempts already achieve.

**So this setting adds attempts on top of the client's own**, and `max_attempts` counts the
*total*. `extra_attempts` is the number this module is responsible for, and it is zero at a total
of two or fewer. DEC-107 as accepted sets the total to **three**, which is **one** extra: at the
measured conditional refusal rate of a re-asked turn (3.09%, not the 17.05% of a first attempt) that
takes runs lost from **3.05% to 0.10%**, inside the 1% ceiling the decision asks for.

**It costs nothing in dollars, which is also measured**: all 913 refused rows in the ledger carry
zero tokens and `$0.00`, because the provider sends no usage block with a 400. What an extra attempt
costs is **quota** — the pacer reserves input plus output tokens for every attempt, refused or not.
`cost.retry_factor` is the quota figure and `cost.paid_call_factor` the dollar one.

**What it must not do: make the failure invisible.** Three things keep it honest, and all three are
tested: the attempt budget is a small fixed number, every attempt is a real logged call, and the
counts — refusals, re-asks, rescues, and turns still refused — are reported separately. A turn that
is still refused after the last attempt is a `TECHNICAL_FAILURE` exactly as it is today, **the pair
is dropped** (DEC-091 §3), and the sensitivity analysis that counts it as a fail in its own arm is
reported beside the verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: Attempts the shared client already makes for one of these refusals: the first, plus DEC-034's
#: single repair retry, which `is_schema_failure` grants because every such 400 carries a
#: `failed_generation` field. **Audited from the ledger on 31 Dec 2026** — see the module
#: docstring and `cost.EXISTING_ATTEMPTS`, which must agree with this.
EXISTING_ATTEMPTS = 2

#: What ships, and what is used when the config says nothing: the budget already in force, so
#: this module adds nothing until somebody raises it.
DEFAULT_MAX_ATTEMPTS = EXISTING_ATTEMPTS

#: **DEC-107 as accepted:** three attempts in total, one more than the client already makes.
ACCEPTED_MAX_ATTEMPTS = 3

#: The refusals this is for. A 429 or a 5xx is the shared client's to retry. These two codes are
#: the ones the client's repair path *also* covers, which is why the budget is counted as a total
#: rather than as an addition: re-asking without counting that attempt is a second loop over the
#: first, and sizing a proposal against it is how DEC-107's projection came out $0.51 too high.
DEFAULT_CODES: tuple[str, ...] = ("tool_use_failed", "output_parse_failed")


@dataclass(frozen=True)
class ReaskSetting:
    """How many times a refused turn may be asked, in total, and for which refusals.

    `max_attempts` is the **total** budget including the first attempt and the shared client's own
    repair retry. A total of `EXISTING_ATTEMPTS` or less adds nothing, which is what the shipped
    configuration does.
    """

    enabled: bool = False
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    codes: tuple[str, ...] = DEFAULT_CODES

    @property
    def attempts(self) -> int:
        """Total attempts per turn. `EXISTING_ATTEMPTS` when off, which is what already happens."""
        return max(EXISTING_ATTEMPTS, self.max_attempts) if self.enabled else EXISTING_ATTEMPTS

    @property
    def extra_attempts(self) -> int:
        """Attempts this module is responsible for, over and above the client's own. 0 when off."""
        return max(0, self.attempts - EXISTING_ATTEMPTS)

    @property
    def adds_anything(self) -> bool:
        return self.extra_attempts > 0

    def covers(self, code: str | None) -> bool:
        return bool(self.adds_anything and code and code in self.codes)


def load_setting(path: Path | None = None) -> ReaskSetting:
    """Read `researchdesk.reask_on_refusal` from `configs/models.yaml`.

    A missing block, a missing key or `enabled: false` all mean **off**, which is the shipped
    state. There is no environment variable, for the same reason DEC-100's freeze has none: a
    change of behaviour that costs money should leave a commit behind.
    """
    from agentdoctor.llm.pricing import load_models

    raw: dict[str, Any] = {}
    if path is None:
        raw = (load_models().get("researchdesk") or {}).get("reask_on_refusal") or {}
    else:
        from agentdoctor.llm.pricing import load_yaml

        raw = (load_yaml(path).get("researchdesk") or {}).get("reask_on_refusal") or {}

    codes = raw.get("codes") or list(DEFAULT_CODES)
    return ReaskSetting(
        enabled=bool(raw.get("enabled", False)),
        max_attempts=int(raw.get("max_attempts", DEFAULT_MAX_ATTEMPTS) or DEFAULT_MAX_ATTEMPTS),
        codes=tuple(str(code) for code in codes),
    )
