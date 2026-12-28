"""`scripts/check_references.py`, run OFFLINE against the committed snapshot.

Two kinds of test here, and the distinction matters:

* **the real guard** — every entry of `docs/paper/references.bib` still agrees with what its
  source said in `reports/reference_snapshots/`. Editing an author list or a title breaks the
  suite, which is the thing that was missing when 23 of 32 entries were wrong for eleven days;
* **unit tests on invented entries** for the comparison itself, including the exact shapes that
  went undetected: a real surname with an invented given name, and a title that changed between
  arXiv versions.

**Nothing here touches the network.** `_get` is replaced with a function that raises in the one
test where the distinction could hide a mistake, so "offline" is asserted rather than hoped for.
The network sweep is `--network`, run by hand (TASK 3, 28 Dec 2026).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def module():
    spec = importlib.util.spec_from_file_location(
        "check_references", REPO / "scripts" / "check_references.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # Registered before execution, for the same reason as in test_compare_error_analysis: the
    # script uses `from __future__ import annotations`, so `@dataclass` resolves its field types
    # by looking the module up in `sys.modules`.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def refs():
    return module()


@pytest.fixture(scope="module")
def entries(refs):
    return refs.parse_bib(refs.BIB_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def snapshot(refs):
    path = refs.newest_snapshot()
    assert path is not None, (
        "no snapshot under reports/reference_snapshots/. Run "
        "`uv run python scripts/check_references.py --network` once, by hand, and commit it."
    )
    return refs.load_snapshot(path)


# --------------------------------------------------------------------------- the real guard


def test_every_entry_agrees_with_its_source(refs, entries, snapshot) -> None:
    """The check that 17 December's did not do: compare what the identifier resolves TO."""
    bad = [finding for finding in refs.check(entries, snapshot) if finding.bad]
    assert not bad, "\n".join(f"[{f.status}] {f.key}: {f.detail}" for f in bad)


def test_every_entry_has_a_source_that_can_be_checked(refs, entries) -> None:
    """An entry nothing can be checked against is how [19] TRIAGE stayed unverified."""
    unverifiable = [
        entry.key
        for entry in entries
        if entry.source() is None and entry.key not in refs.MANUALLY_CHECKED
    ]
    assert not unverifiable, (
        f"{len(unverifiable)} entries have no arXiv eprint and no ACL id: {unverifiable}. "
        "Add one, or put the entry on MANUALLY_CHECKED with the page it was read at."
    )


def test_a_hand_checked_entry_is_reported_as_such_and_carries_a_link(refs, entries) -> None:
    """`manual` is neither a pass nor a failure, and it must stay a short, named list.

    [32] LightGBM and [33] model2vec have no arXiv id and no ACL id, so no script can re-check
    them. The risk that creates is a general "skip what cannot be fetched" rule, which would hide
    the next unverified entry. The list is explicit, each item names the page it was read at, and
    each must carry a `url` or a `doi` so a reader can repeat the check.
    """
    by_key = {entry.key: entry for entry in entries}
    assert set(refs.MANUALLY_CHECKED) <= set(by_key), "MANUALLY_CHECKED names a key not in the bib"
    assert len(refs.MANUALLY_CHECKED) <= 4, "the hand-checked list is growing; most entries fetch"
    for key, page in refs.MANUALLY_CHECKED.items():
        assert page.startswith("https://")
        entry = by_key[key]
        assert entry.fields.get("url") or entry.fields.get("doi"), f"{key} carries no link"
        assert "28 Dec 2026" in entry.fields.get("note", ""), f"{key}'s note gives no check date"
    findings = {f.key: f for f in refs.check(entries, {"entries": {}, "unavailable": {}})}
    for key in refs.MANUALLY_CHECKED:
        assert findings[key].status == "manual"
        assert not findings[key].bad


def test_the_offline_check_makes_no_network_call(refs, entries, snapshot, monkeypatch) -> None:
    """Asserted, not assumed: the suite must stay offline, deterministic and free."""

    def explode(url: str) -> bytes:
        raise AssertionError(f"the offline check tried to fetch {url}")

    monkeypatch.setattr(refs, "_get", explode)
    assert not [finding for finding in refs.check(entries, snapshot) if finding.bad]


def test_the_snapshot_records_what_it_saw(refs, snapshot, entries) -> None:
    """A snapshot is evidence. It must say when it was taken and which bib it was taken for."""
    assert snapshot["checked_at"].startswith("20")
    assert len(snapshot["bib_sha256"]) == 64
    for key, recorded in snapshot["entries"].items():
        assert recorded["source"] in ("arxiv", "anthology"), key
        assert recorded["title"].strip(), f"{key}: the snapshot holds an empty title"
        assert recorded["authors"], f"{key}: the snapshot holds no authors"
        assert recorded["url"].startswith("http"), key
    assert set(snapshot["entries"]) <= {entry.key for entry in entries}


def test_the_two_entries_corrected_today_are_in_the_snapshot(refs, snapshot) -> None:
    """TASK 2's two corrections, pinned against the source's own words.

    Named rather than left to the sweep: [19] TRIAGE had never been checked at all, and [8] CHIEF
    was recorded from a title that only v1 of the paper carries.
    """
    triage = snapshot["entries"]["wang2026triage"]
    assert triage["source"] == "anthology"
    assert triage["source_id"] == "2026.aacl-long.287"
    assert [refs.author_key(name) for name in triage["authors"]] == [("wang", "xizhi")]

    chief = snapshot["entries"]["wang2026chief"]
    assert chief["source_id"] == "2602.23701v3"
    assert "dependency graphs" in refs.title_key(chief["title"])


# --------------------------------------------------------------------------- the comparison


def make_entry(refs, **fields):
    """One invented bib entry. Every fixture below is made up in the test."""
    return refs.BibEntry(key="made_up", kind="misc", fields=fields)


def test_a_name_written_either_way_round_is_the_same_name(refs) -> None:
    assert refs.author_key("Wang, Yawen") == refs.author_key("Yawen Wang")
    assert refs.author_key("Ben Avraham, Elad") == refs.author_key("Elad Ben Avraham")
    assert refs.author_key("Lei, Ji'an") == refs.author_key("Ji-an Lei")
    assert refs.author_key("Gonz{\\'a}lez, Jos{\\'e}") == refs.author_key("Jose Gonzalez")
    assert refs.author_key("Wang, Xizhi") != refs.author_key("Xingyu Wang")


def test_an_invented_given_name_is_caught(refs) -> None:
    """The shape of 21 of the 23 errors: the surname is right, the first name is not."""
    entry = make_entry(refs, author="Zhu, Kaiyu and Liu, Zijia", title="A Made Up Paper")
    source = {"title": "A Made Up Paper", "authors": ["Kunlun Zhu", "Zijia Liu"]}
    findings = refs.compare(entry, source)
    assert [finding.status for finding in findings] == ["authors"]
    assert "kaiyu zhu" in findings[0].detail


def test_a_renamed_title_is_caught(refs) -> None:
    """[8] CHIEF: v1 says Causal Graphs, v3 says Dependency Graphs."""
    entry = make_entry(refs, author="Wang, Yawen", title="From Flat Logs to {Causal} Graphs")
    source = {"title": "From Flat Logs to Dependency Graphs", "authors": ["Yawen Wang"]}
    assert [finding.status for finding in refs.compare(entry, source)] == ["title"]


def test_braces_case_and_spacing_in_a_title_are_not_differences(refs) -> None:
    entry = make_entry(
        refs,
        author="Wang, Yawen",
        title="{TRIAGE}:  Severity-Ranked\n               Multi-Agent Failure Attribution",
    )
    source = {"title": "TRIAGE: Severity-Ranked Multi-Agent Failure Attribution",
              "authors": ["Yawen Wang"]}
    assert [finding.status for finding in refs.compare(entry, source)] == ["ok"]


def test_an_entry_with_no_author_field_is_a_violation(refs) -> None:
    """[35] was exactly this, and it went unnoticed because nothing read the field."""
    entry = make_entry(refs, title="A Made Up Paper")
    findings = refs.compare(entry, {"title": "A Made Up Paper", "authors": ["Yawen Wang"]})
    assert [finding.status for finding in findings] == ["authors"]
    assert "no author field" in findings[0].detail


def test_and_others_is_honest_only_when_it_shortens_the_real_order(refs) -> None:
    source = {"title": "A Made Up Paper", "authors": ["Kunlun Zhu", "Zijia Liu", "Bingxuan Li"]}

    good = make_entry(refs, author="Zhu, Kunlun and Liu, Zijia and others", title="A Made Up Paper")
    assert [finding.status for finding in refs.compare(good, source)] == ["ok"]

    wrong_order = make_entry(
        refs, author="Zhu, Kunlun and Tian, Muxin and others", title="A Made Up Paper"
    )
    findings = refs.compare(wrong_order, source)
    assert [finding.status for finding in findings] == ["authors"]
    assert "before `and others`" in findings[0].detail

    nothing_left = make_entry(
        refs,
        author="Zhu, Kunlun and Liu, Zijia and Li, Bingxuan and others",
        title="A Made Up Paper",
    )
    findings = refs.compare(nothing_left, source)
    assert [finding.status for finding in findings] == ["authors"]
    assert "only 3 author(s)" in findings[0].detail


def test_an_entry_missing_from_the_snapshot_is_not_silently_passed(refs) -> None:
    entry = make_entry(refs, author="Wang, Yawen", title="A Made Up Paper", eprint="2601.00001")
    findings = refs.check([entry], {"entries": {}, "unavailable": {}})
    assert [finding.status for finding in findings] == ["no_snapshot"]


def test_an_unreachable_source_is_recorded_as_unchecked_rather_than_ok(refs) -> None:
    entry = make_entry(refs, author="Wang, Yawen", title="A Made Up Paper", eprint="2601.00001")
    findings = refs.check([entry], {"entries": {}, "unavailable": {entry.key: "timed out"}})
    assert [finding.status for finding in findings] == ["unavailable"]


# --------------------------------------------------------------------------- the bib parser


def test_the_parser_reads_every_field_of_an_entry(refs) -> None:
    """The bug that made the first sweep report `no_source` for all 32 entries.

    Balancing braces from the comma after the key stops at the first field's closing brace, so
    every entry parsed with exactly one field — and an entry with no `eprint` looks unverifiable
    rather than unparsed. A green-looking failure, which is the worst kind.
    """
    text = """
@misc{made_up2026,
  author    = {Wang, Yawen and Wu, Wenjie},
  title     = {A Title With {Braces} In It},
  year      = {2026},
  eprint    = {2601.00001},
  archivePrefix = {arXiv},
  note      = {A note containing {a brace pair} and an = sign}
}
"""
    [entry] = refs.parse_bib(text)
    assert entry.key == "made_up2026"
    assert entry.source() == ("arxiv", "2601.00001")
    assert entry.fields["year"] == "2026"
    assert "a brace pair" in entry.fields["note"]
    assert refs.title_key(entry.title) == "a title with braces in it"


def test_an_acl_doi_is_enough_to_find_the_source(refs) -> None:
    """[3] TraceElephant has a DOI and no url, and its id is inside the DOI."""
    entry = make_entry(refs, doi="10.18653/v1/2026.acl-long.912")
    assert entry.source() == ("anthology", "2026.acl-long.912")


def test_the_snapshot_file_is_committed_with_lf(refs) -> None:
    """DEC-104 is what happens when a committed text file's bytes depend on who wrote it."""
    path = refs.newest_snapshot()
    raw = path.read_bytes()
    assert b"\r\n" not in raw, f"{path.name} has CRLF line endings"
    assert raw.endswith(b"\n")
    json.loads(raw.decode("utf-8"))
