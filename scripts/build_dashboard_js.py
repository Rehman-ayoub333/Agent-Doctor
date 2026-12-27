"""Build `src/agentdoctor/dashboard/web/app.js` from the prototype. $0, no API call.

**Why a generator and not a hand-written file.** `docs/05b_frontend_spec.md` says to reuse the
prototype's code, and the only way to make "reuse" checkable rather than aspirational is to derive
the file mechanically from the prototype and record every change as a named patch. So this script
takes the prototype's inline script, keeps the line ranges the two finished pages need, drops the
three unfinished pages, and applies **five** explicit patches. `tests/test_dashboard.py` re-runs it
and fails if the committed `app.js` differs, so the reuse claim cannot silently rot.

The prototype lives in the git-ignored `data/exports/frontend_prototype/`, so this script cannot run
on a fresh clone. That is deliberate: the generated `app.js` **is** committed, and the test skips
when the prototype is absent rather than failing a clone that never had it.

Run: `uv run python scripts/build_dashboard_js.py`
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROTOTYPE = REPO / "data" / "exports" / "frontend_prototype" / "index.html"
TARGET = REPO / "src" / "agentdoctor" / "dashboard" / "web" / "app.js"

#: The prototype's inline script, between these two markers.
SCRIPT_START = "<script>"
SCRIPT_END = "</script></body></html>"

#: Line ranges of the prototype's script to keep, as (start, end) half-open pairs, with the reason.
#: Line numbers are of the *script*, not the file. `EXPECTED_HEADERS` pins the section headers
#: as well, so a reordered prototype fails loudly instead of silently slicing the wrong code.
KEEP: tuple[tuple[int, int, str], ...] = (
    (0, 78, "helpers, the `doing` rules, `silk`, `Stage`, and the whole diagnosis block"),
    (108, 129, "the agent room, including `runSteps` and the ResearchDesk source it shares"),
    (130, 131, "`hill`, the sparkline the diagnosis run list draws"),
    (148, 149, "`pickList`, the diagnosis run list itself"),
    (166, 173, "the page router and the single animation clock"),
)

#: Section headers that must appear at the first line of each kept range, so a prototype whose
#: sections moved fails here instead of producing a file that is subtly the wrong code.
EXPECTED_HEADERS: dict[int, str] = {
    108: "/* the agent room */",
    129: "/* runs: a sky of stars that regroups */",
    148: "function pickList()",
    166: "/* pages and one clock */",
}

#: Every difference from the prototype, each with the reason it exists. A patch that does not apply
#: exactly once is an error, not a warning.
PATCHES: tuple[tuple[str, str, str], ...] = (
    (
        "const PG=['overview','room','runs','diagnosis','lab'];let page='';",
        "const PG=['diagnosis','room'];let page='';",
        "only finished pages exist, so only finished pages are routable",
    ),
    (
        "page=PG.includes(h)?h:'overview';",
        "page=PG.includes(h)?h:'diagnosis';",
        "Diagnosis is built first (05b §10), so it is the landing page",
    ),
    (
        "if(h==='researchdesk'){h='room';src='desk'}",
        "if(h==='researchdesk')h='room';",
        "the ResearchDesk source is not wired to real data yet; the deep link must not select it",
    ),
    (
        "if(page==='overview'){sim();kpi()}"
        "if(page==='runs'){FD.forEach(d=>d.x=null);group();if(lk<0)look(cur)}",
        "",
        "Overview and Runs are not built; their setup calls would reference missing nodes",
    ),
    (
        "else if(page==='overview'){if(seenY($('sim')))sphere(t,dt)}"
        "else if(page==='runs'){if(seenY(fd))field(t,dt)}"
        "else if(page==='lab'){if(seenY(fc))fan(t,dt)}",
        "",
        "the same three pages have no draw functions here either",
    ),
    (
        "<span><b>$0.0011</b>cheap model, on average</span></div>`;",
        "<span><b>${r.cheap_usd==null?'not stored':'$'+r.cheap_usd.toFixed(4)}</b>"
        "cheap model, this run</span>"
        "<span><b>${r.router==null?'not computed':r.router.toFixed(2)}</b>"
        "${r.router==null?'router value':"
        "`router value: ${r.router<0.80?'below':'at or above'} 0.80, so this run "
        "${r.router<0.80?'went to the strong model':'kept the cheap answer'}`}</span></div>`;",
        "the prototype printed a hard-coded $0.0011 'on average' and no router value; "
        "both now come from the database, and a missing one says so instead of showing a number",
    ),
)

#: The prototype fetches two JSON files it ships beside itself. The real page is handed its data by
#: Python, on `window.AGENTDOCTOR_DATA`, so the fetch is replaced rather than pointed somewhere else
#: - 05b §7 says Python reads SQLite and passes JSON to the page.
OLD_BOOT_PREFIX = "Promise.all(['runs.json','desk.json']"

# ruff: noqa: E501 - from here down the long lines are GENERATED JAVASCRIPT inside a string
# literal. Wrapping them would change the bytes written to web/app.js, which the test then
# compares byte for byte against a fresh build. A Python line-length rule must not reformat
# another language's output.
NEW_BOOT = """\
/* PATCHED: the prototype fetched runs.json and desk.json beside itself. The real page is handed
   its data by Python on window.AGENTDOCTOR_DATA (05b section 7), so there is no fetch and no
   network call at all. DESK is empty because the ResearchDesk source is not wired yet; `src`
   therefore stays 'run' and nothing reads DESK. */
(async()=>{const P=window.AGENTDOCTOR_DATA;
 if(!P||!P.runs||!P.runs.length){$('load').textContent='No runs were loaded from the database.';return}
 RUNS=P.runs;DESK=[];cur=0;
 const R=rng(3),T=[...Array(26)].map(()=>{const i=R()*RUNS.length|0,r=RUNS[i],s=r.s[R()*r.s.length|0];return`<span><b>Run ${i+1}</b>${esc(nm(s[0]))}: ${esc(doing(s[3],s[0])[0].toLowerCase())}</span>`}).join('');
 $('tick').innerHTML=T+T;
 try{await Promise.all([300,350,450].map(w=>document.fonts.load(F(w,20))))}catch{}
 $('load').hidden=true;show();addEventListener('hashchange',show);requestAnimationFrame(clock);
 window.AGENTDOCTOR_READY=true})();"""

HEADER = """\
/* AgentDoctor dashboard - Diagnosis and Agent room.
 *
 * GENERATED by scripts/build_dashboard_js.py from the prototype in
 * data/exports/frontend_prototype/index.html. Do not edit by hand: tests/test_dashboard.py
 * regenerates this file and fails if it differs, which is what keeps "we reused the prototype"
 * a checkable claim rather than a comment.
 *
 * Kept from the prototype, unchanged:
%(kept)s *
 * Changed, and only this:
%(patched)s */
"""


def build() -> str:
    text = PROTOTYPE.read_text(encoding="utf-8")
    start = text.rindex(SCRIPT_START) + len(SCRIPT_START)
    end = text.rindex(SCRIPT_END)
    lines = text[start:end].strip("\n").splitlines()

    for index, expected in EXPECTED_HEADERS.items():
        if not lines[index].startswith(expected):
            raise SystemExit(
                f"the prototype's sections have moved: line {index} is {lines[index][:60]!r}, "
                f"expected it to start with {expected!r}. Re-derive KEEP before rebuilding."
            )

    kept: list[str] = []
    for lo, hi, _why in KEEP:
        kept.extend(lines[lo:hi])
    body = "\n".join(kept)

    for old, new, why in PATCHES:
        if body.count(old) != 1:
            raise SystemExit(f"patch {why!r} matched {body.count(old)} times, expected exactly 1")
        body = body.replace(old, new)

    boot_at = body.index(OLD_BOOT_PREFIX)
    boot_end = body.rindex("\n}")  # the IIFE's closing brace, which stays
    body = body[:boot_at] + NEW_BOOT + body[boot_end:]

    header = HEADER % {
        "kept": "".join(f" *   - lines {lo}-{hi - 1}: {why}\n" for lo, hi, why in KEEP),
        "patched": "".join(f" *   - {why}\n" for _o, _n, why in PATCHES)
        + " *   - the data source: window.AGENTDOCTOR_DATA instead of fetching two JSON files\n",
    }
    return header + body + "\n"


def main() -> int:
    if not PROTOTYPE.exists():
        print(f"no prototype at {PROTOTYPE}; nothing to build", file=sys.stderr)
        return 1
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    generated = build()
    TARGET.write_text(generated, encoding="utf-8", newline="\n")
    print(f"wrote {TARGET} ({len(generated)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
