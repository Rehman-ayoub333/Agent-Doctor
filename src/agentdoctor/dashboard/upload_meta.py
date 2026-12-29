"""What the Upload page needs to know, read from config rather than typed into the page.

05b §5.4 asks for "the estimated list price beside the button". A price typed into a static page is
a price that goes stale the first time `configs/pricing.yaml` changes, so the page is given the
numbers instead: the cheap model's id, its dated list price, the frozen prompt cap and the spend
freeze's date. The page multiplies; it decides nothing.

**Nothing here can spend anything.** It reads two YAML files and returns a dict. The freeze date is
included so the page can say *when* live calls become possible without naming a date of its own —
DEC-100's `until` is the only place that date lives.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

#: The largest file the page will read. Two megabytes is about 500,000 tokens of trace — far more
#: than the frozen prompt cap can take — so a bigger file is a dataset rather than a run, and
#: saying so is more useful than reading it.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024

#: What a diagnosis costs on the output side. The frozen cheap-arm budget (DEC-061) rather than a
#: measurement, because the page is pricing a call that has not happened.
OUTPUT_TOKENS = 2000


def build(*, pricing_path: Path | None = None, models_path: Path | None = None) -> dict[str, Any]:
    """The `upload` block of `meta.json`."""
    from agentdoctor.diagnose.trim import CAP_METERED_TOKENS
    from agentdoctor.llm import spend_freeze
    from agentdoctor.llm.pricing import model_for_role, price_for

    model, _provider, _params = model_for_role("cheap", path=models_path)
    price = price_for(model, path=pricing_path)
    setting = spend_freeze.load_setting(models_path)
    today = spend_freeze.today()
    return {
        "cheap_model": model,
        "input_per_1m": price.input_per_1m,
        "output_per_1m": price.output_per_1m,
        "price_effective_from": price.effective_from.isoformat(),
        "output_tokens": OUTPUT_TOKENS,
        "prompt_cap_tokens": CAP_METERED_TOKENS,
        "max_bytes": MAX_UPLOAD_BYTES,
        "spend_freeze_until": setting.until.isoformat() if setting.until else None,
        # Both providers, because the page's sentence is about live calls in general and the
        # freeze is per provider in the code that enforces it.
        "frozen": any(
            spend_freeze.is_frozen(name, on=today, path=models_path)
            for name in ("groq", "anthropic")
        ),
    }
