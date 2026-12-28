"""Check every bib entry's title and full author list against its source.

Why this exists. `reports/reference_check.md` (17 Dec 2026) verified that all 26 arXiv
identifiers **resolve**. They do. It never compared what they resolve *to*, and on 28 Dec a sweep
by hand found **23 of 32 entries wrong** — 21 of them with invented given names, two with the
wrong title, one with no author field at all. A check that reads an identifier and stops is worse
than none, because it reports green.

So this script compares, for every entry in `docs/paper/references.bib`:

* the **title**, normalised for LaTeX braces, case, accents and punctuation;
* the **full author list**, in order, against the source's own ordering and spelling.

Two modes, on purpose:

* `--network` asks the source (the arXiv export API, or the paper's ACL Anthology `.bib`) and
  writes a **dated snapshot** under `reports/reference_snapshots/`. **Run by hand.**
* the default mode is **offline**: it compares the bib against the newest snapshot and asks for
  nothing from the network. This is what `tests/test_check_references.py` runs, so the test suite
  stays offline, deterministic and free — and still fails if somebody edits an author list.

The snapshot is what the source said on the day, committed, so a reader can see the evidence
rather than take the word of a green tick.

Usage:

    uv run python scripts/check_references.py                  # offline, against the snapshot
    uv run python scripts/check_references.py --network        # ask the sources, write a snapshot
    uv run python scripts/check_references.py --network --only wang2026chief

No new dependency: the fetching is `urllib` and the parsing is `xml.etree`, both stdlib.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from xml.etree import ElementTree

REPO_ROOT = Path(__file__).resolve().parents[1]
BIB_PATH = REPO_ROOT / "docs" / "paper" / "references.bib"
SNAPSHOT_DIR = REPO_ROOT / "reports" / "reference_snapshots"

ARXIV_API = "https://export.arxiv.org/api/query?id_list={id}&max_results=1"
ANTHOLOGY_BIB = "https://aclanthology.org/{id}.bib"
ATOM = "{http://www.w3.org/2005/Atom}"

# The arXiv API asks for no more than one request every three seconds. Honoured rather than
# assumed: a sweep of 30 entries that gets rate-limited reports "could not check" for reasons that
# have nothing to do with the bibliography.
ARXIV_DELAY_SECONDS = 3.0
TIMEOUT_SECONDS = 30

#: Entries with no arXiv id and no ACL id, checked BY HAND at the page named here and recorded as
#: such rather than passed over in silence. Deliberately an explicit list and not a rule like "skip
#: anything unfetchable": an entry nobody has checked must look different from one somebody has.
#: Each must still carry a `url` or a `doi`, so a reader can repeat the check in one click.
MANUALLY_CHECKED = {
    "ke2017lightgbm": "https://papers.nips.cc/paper_files/paper/2017/hash/"
    "6449f44a102fde848669bdd9eb6b76fa-Abstract.html",
    "tulkens2024model2vec": "https://github.com/MinishLab/model2vec",
}


# --------------------------------------------------------------------------- the bib file


@dataclass
class BibEntry:
    """One `@type{key, ...}` block, with its fields as written."""

    key: str
    kind: str
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return self.fields.get("title", "")

    @property
    def authors(self) -> str:
        return self.fields.get("author", "")

    def source(self) -> tuple[str, str] | None:
        """Where this entry can be checked: `("arxiv", id)`, `("anthology", id)`, or None.

        None is a finding in its own right, not an exemption: an entry nothing can be checked
        against is exactly the shape [19] TRIAGE was in when it went unverified for eleven days.
        """
        eprint = self.fields.get("eprint", "").strip()
        prefix = self.fields.get("archiveprefix", "").strip().lower()
        if eprint and prefix in ("", "arxiv"):
            return ("arxiv", eprint)
        url = self.fields.get("url", "").strip()
        found = re.search(r"aclanthology\.org/([A-Za-z0-9._-]+?)/?$", url)
        if found:
            return ("anthology", found.group(1).removesuffix(".bib"))
        # An ACL DOI carries the anthology id in its suffix (`10.18653/v1/2026.acl-long.912`), so
        # an entry with a DOI and no url is still checkable. [3] TraceElephant is exactly that,
        # and without this it would be reported as unverifiable while its page sits one hop away.
        found = re.search(r"10\.18653/v\d+/([A-Za-z0-9._-]+)$", self.fields.get("doi", "").strip())
        if found:
            return ("anthology", found.group(1))
        return None


def parse_bib(text: str) -> list[BibEntry]:
    """Parse the entries. Deliberately small: this file is ours and its shape is known.

    Field values are read by balancing braces rather than by a regex, because several notes in
    `references.bib` contain braces of their own.
    """
    entries: list[BibEntry] = []
    for match in re.finditer(r"@(\w+)\s*\{", text):
        kind = match.group(1).lower()
        # Balance from the entry's own opening brace. Balancing from the comma after the key
        # instead stops at the first field's closing brace, which silently gives every entry one
        # field and makes the whole check report "nothing to check against".
        body, _ = _balanced_body(text, match.end() - 1)
        head, _, rest = body.partition(",")
        entries.append(BibEntry(key=head.strip(), kind=kind, fields=_parse_fields(rest)))
    return entries


def _balanced_body(text: str, open_at: int) -> tuple[str, int]:
    """Return the text between the `{` at `open_at` and its matching `}`."""
    depth = 0
    for index in range(open_at, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[open_at + 1 : index], index
    return text[open_at + 1 :], len(text)


def _parse_fields(body: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for match in re.finditer(r"(\w+)\s*=\s*", body):
        name = match.group(1).lower()
        rest = body[match.end() :]
        if rest.startswith("{"):
            value, _ = _balanced_body(rest, 0)
        elif rest.startswith('"'):
            value = rest[1:].split('"', 1)[0]
        else:  # a bare word, e.g. `month = nov`
            value = rest.split(",", 1)[0].strip()
        fields[name] = " ".join(value.split())
    return fields


# --------------------------------------------------------------------------- normalising


def fold(text: str) -> str:
    """Lowercase, strip accents, and drop everything that is not a letter or a digit.

    Aggressive on purpose. The errors this looks for are *different names*, not different
    punctuation, and comparing `Ji'an` with `Ji-an` as unequal would bury the real finding under
    noise. Accents are folded because the arXiv API and a `.bib` file disagree about them far more
    often than either disagrees about who wrote the paper.
    """
    text = re.sub(r"\\[a-zA-Z]+\s*", " ", text)  # a word command: \textbf, \& ...
    # An accent command, removed WITHOUT a space: `Gonz{\'a}lez` is one word, and splitting it
    # into `gonz a lez` would report a mismatch against `Gonzalez` that is purely about how the
    # bib file spells an accent. Only the accent marks - an escaped `\&` in `Who\&When` IS a word
    # boundary, because the source writes `Who&When` and `&` folds to a space.
    text = re.sub(r"\\['\"`^~=.]", "", text)
    text = re.sub(r"\\.", " ", text)
    text = text.replace("{", "").replace("}", "")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def title_key(title: str) -> str:
    return " ".join(fold(title.replace("{", " ").replace("}", " ")).split())


def author_key(name: str) -> tuple[str, ...]:
    """One author as an order-free bag of name parts.

    `Wang, Yawen` in a bib file and `Yawen Wang` from the API are the same person written two
    ways, and a multi-word surname (`Ben Avraham, Elad`) makes "the last token is the surname"
    wrong. Comparing the parts rather than their order is what both formats actually agree on.
    """
    return tuple(sorted(fold(name.replace(",", " ")).split()))


def bib_author_keys(authors: str) -> tuple[list[tuple[str, ...]], bool]:
    """Split a bib `author` field on ` and `. Returns the keys and whether it ended `and others`."""
    parts = [part.strip() for part in re.split(r"\s+and\s+", authors) if part.strip()]
    truncated = bool(parts) and fold(parts[-1]) == "others"
    if truncated:
        parts = parts[:-1]
    return [author_key(part) for part in parts], truncated


# --------------------------------------------------------------------------- the sources


class SourceUnavailable(RuntimeError):
    """The source could not be read. Recorded as "could not check", never as "ok"."""


def _ssl_context() -> ssl.SSLContext:
    """A verifying context, using certifi's bundle when it is importable.

    Not a new dependency: `certifi` is already in `uv.lock` under `huggingface-hub`, and it is
    imported softly so a checkout without it still runs. It is preferred because on this laptop
    Python's default store cannot build a chain for `export.arxiv.org` — every fetch failed with
    `CERTIFICATE_VERIFY_FAILED: unable to get local issuer certificate` while `curl` got a 200 for
    the same URL. Verification is never turned off: an unverified fetch of a bibliography is a
    source that cannot be trusted, which defeats the purpose of checking it.
    """
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "agentdoctor-refcheck/1.0"})
    try:
        with urllib.request.urlopen(
            request, timeout=TIMEOUT_SECONDS, context=_ssl_context()
        ) as response:
            return response.read()
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        raise SourceUnavailable(f"{url}: {exc}") from exc


def fetch_arxiv(identifier: str) -> dict:
    """Title, authors and dates for one arXiv id. A version suffix (`v3`) is honoured."""
    root = ElementTree.fromstring(_get(ARXIV_API.format(id=identifier)))
    entry = root.find(f"{ATOM}entry")
    if entry is None:
        raise SourceUnavailable(f"arXiv returned no entry for {identifier}")
    title = (entry.findtext(f"{ATOM}title") or "").strip()
    identifier_url = (entry.findtext(f"{ATOM}id") or "").strip()
    if not title or identifier_url.endswith("api/errors"):
        raise SourceUnavailable(f"arXiv returned no usable entry for {identifier}")
    authors = [
        " ".join((author.findtext(f"{ATOM}name") or "").split())
        for author in entry.findall(f"{ATOM}author")
    ]
    return {
        "source": "arxiv",
        "source_id": identifier,
        "url": identifier_url,
        "title": " ".join(title.split()),
        "authors": authors,
        "published": (entry.findtext(f"{ATOM}published") or "").strip(),
        "updated": (entry.findtext(f"{ATOM}updated") or "").strip(),
    }


def fetch_anthology(identifier: str) -> dict:
    """Title and authors from the paper's own `.bib` on the ACL Anthology.

    The `.bib` rather than the HTML page: it is what the Anthology itself says the citation is,
    so a disagreement cannot be an artefact of reading the page wrongly.
    """
    url = ANTHOLOGY_BIB.format(id=identifier)
    entries = parse_bib(_get(url).decode("utf-8", "replace"))
    if not entries:
        raise SourceUnavailable(f"{url}: no bib entry on the page")
    entry = entries[0]
    authors, _ = bib_author_keys(entry.authors)
    if not authors:
        raise SourceUnavailable(f"{url}: the anthology bib has no author field")
    return {
        "source": "anthology",
        "source_id": identifier,
        "url": f"https://aclanthology.org/{identifier}/",
        "title": entry.title.replace("{", "").replace("}", ""),
        "authors": [part.strip() for part in re.split(r"\s+and\s+", entry.authors) if part.strip()],
        "booktitle": entry.fields.get("booktitle", ""),
        "pages": entry.fields.get("pages", ""),
    }


# --------------------------------------------------------------------------- comparing


@dataclass
class Finding:
    key: str
    status: str  # ok | manual | title | authors | no_snapshot | no_source | unavailable
    detail: str = ""

    @property
    def bad(self) -> bool:
        """`manual` is not a failure and is not `ok` either - it is reported on its own line."""
        return self.status not in ("ok", "manual")


def compare(entry: BibEntry, recorded: dict) -> list[Finding]:
    """Compare one bib entry with what the source said. Title first, then the author list."""
    findings: list[Finding] = []
    if title_key(entry.title) != title_key(recorded.get("title", "")):
        findings.append(
            Finding(
                entry.key,
                "title",
                f"bib title {entry.title!r} != source title {recorded.get('title', '')!r}",
            )
        )
    theirs = [author_key(name) for name in recorded.get("authors", [])]
    ours, truncated = bib_author_keys(entry.authors)
    if not ours:
        findings.append(Finding(entry.key, "authors", "the bib entry has no author field"))
    elif truncated:
        # `and others` is honest shortening, so the named authors must be a *prefix* of the real
        # list and there must be something left for `others` to stand for.
        if ours != theirs[: len(ours)]:
            findings.append(
                Finding(
                    entry.key,
                    "authors",
                    f"the authors named before `and others` are not the source's first "
                    f"{len(ours)}: bib {_show(ours)} vs source {_show(theirs[: len(ours)])}",
                )
            )
        elif len(theirs) <= len(ours):
            findings.append(
                Finding(
                    entry.key,
                    "authors",
                    f"`and others` but the source lists only {len(theirs)} author(s)",
                )
            )
    elif ours != theirs:
        findings.append(
            Finding(
                entry.key,
                "authors",
                f"author list differs: bib {_show(ours)} vs source {_show(theirs)}",
            )
        )
    return findings or [Finding(entry.key, "ok")]


def _show(keys: list[tuple[str, ...]]) -> str:
    return "[" + "; ".join(" ".join(key) for key in keys) + "]"


# --------------------------------------------------------------------------- snapshots


def snapshot_path(day: date | None = None) -> Path:
    day = day or date.today()
    return SNAPSHOT_DIR / f"references_{day.isoformat()}.json"


def newest_snapshot(directory: Path | None = None) -> Path | None:
    directory = directory or SNAPSHOT_DIR
    found = sorted(directory.glob("references_*.json")) if directory.is_dir() else []
    return found[-1] if found else None


def load_snapshot(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def take_snapshot(entries: list[BibEntry], *, only: str | None = None) -> dict:
    """Ask every source. The only part of this script that touches the network."""
    taken: dict[str, dict] = {}
    unavailable: dict[str, str] = {}
    last_arxiv = 0.0
    for entry in entries:
        if only and entry.key != only:
            continue
        if entry.key in MANUALLY_CHECKED:
            print(f"  {entry.key}: checked by hand at {MANUALLY_CHECKED[entry.key]}")
            continue
        where = entry.source()
        if where is None:
            unavailable[entry.key] = (
                "no arXiv eprint and no aclanthology.org url in the entry, so there is nothing to "
                "check it against"
            )
            continue
        kind, identifier = where
        try:
            if kind == "arxiv":
                wait = ARXIV_DELAY_SECONDS - (time.monotonic() - last_arxiv)
                if wait > 0:
                    time.sleep(wait)
                taken[entry.key] = fetch_arxiv(identifier)
                last_arxiv = time.monotonic()
            else:
                taken[entry.key] = fetch_anthology(identifier)
        except (SourceUnavailable, ElementTree.ParseError) as exc:
            unavailable[entry.key] = str(exc)
        print(f"  {entry.key}: {'fetched' if entry.key in taken else 'COULD NOT CHECK'}")
    return {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "bib_sha256": hashlib.sha256(BIB_PATH.read_bytes()).hexdigest(),
        "entries": taken,
        "unavailable": unavailable,
    }


# --------------------------------------------------------------------------- the check


def check(entries: list[BibEntry], snapshot: dict) -> list[Finding]:
    """Compare the bib against a snapshot. No network, no clock, no randomness."""
    recorded = snapshot.get("entries") or {}
    unavailable = snapshot.get("unavailable") or {}
    findings: list[Finding] = []
    for entry in entries:
        if entry.key in MANUALLY_CHECKED:
            # Not "ok": it is not this script that checked it. It must still carry a link, so the
            # reader can do in one click what the script cannot do at all.
            has_link = bool(entry.fields.get("url") or entry.fields.get("doi"))
            findings.append(
                Finding(
                    entry.key,
                    "manual" if has_link else "no_source",
                    f"checked by hand at {MANUALLY_CHECKED[entry.key]}"
                    if has_link
                    else "on the manual list but carries neither a url nor a doi, so the check "
                    "cannot be repeated",
                )
            )
        elif entry.key in recorded:
            findings.extend(compare(entry, recorded[entry.key]))
        elif entry.key in unavailable:
            status = "no_source" if entry.source() is None else "unavailable"
            findings.append(Finding(entry.key, status, unavailable[entry.key]))
        else:
            findings.append(
                Finding(
                    entry.key,
                    "no_snapshot",
                    "this entry is in references.bib but not in the snapshot. Re-run with "
                    "--network so it is checked against its source before submission.",
                )
            )
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--network",
        action="store_true",
        help="ask the sources and write a dated snapshot (run by hand; the tests never do this)",
    )
    parser.add_argument("--snapshot", type=Path, default=None, help="compare against this file")
    parser.add_argument("--only", default=None, help="one bib key, for --network")
    args = parser.parse_args()

    entries = parse_bib(BIB_PATH.read_text(encoding="utf-8"))
    print(f"{BIB_PATH.relative_to(REPO_ROOT).as_posix()}: {len(entries)} entries")

    if args.network:
        print("asking the sources (arXiv export API / ACL Anthology). This is the only paid-for-"
              "nothing network step; it costs $0 and uses no LLM.")
        snapshot = take_snapshot(entries, only=args.only)
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        target = args.snapshot or snapshot_path()
        if args.only and target.is_file():  # one entry refreshed: keep the rest of the day's work
            existing = load_snapshot(target)
            existing.setdefault("entries", {}).update(snapshot["entries"])
            existing.setdefault("unavailable", {}).update(snapshot["unavailable"])
            for key in snapshot["entries"]:
                existing["unavailable"].pop(key, None)
            snapshot = existing | {
                "checked_at": snapshot["checked_at"],
                "bib_sha256": snapshot["bib_sha256"],
            }
        # Written with LF and a trailing newline: DEC-104 is what happens when a committed text
        # file's bytes depend on which machine wrote it.
        target.write_bytes((json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n").encode())
        print(f"wrote {target.relative_to(REPO_ROOT).as_posix()}")
    else:
        target = args.snapshot or newest_snapshot()
        if target is None:
            print(
                "NO SNAPSHOT. Run `uv run python scripts/check_references.py --network` once to "
                f"create {snapshot_path().relative_to(REPO_ROOT).as_posix()}.",
                file=sys.stderr,
            )
            return 2
        snapshot = load_snapshot(target)
        print(f"offline, against {target.relative_to(REPO_ROOT).as_posix()} "
              f"(taken {snapshot.get('checked_at', '?')})")

    findings = check(entries, snapshot)
    bad = [finding for finding in findings if finding.bad]
    for finding in bad:
        print(f"  [{finding.status}] {finding.key}: {finding.detail}")
    manual = [finding for finding in findings if finding.status == "manual"]
    ok = len(findings) - len(bad) - len(manual)
    print(f"{ok} of {len(findings)} entries agree with their source")
    for finding in manual:
        print(f"  [manual] {finding.key}: {finding.detail}")
    if bad:
        print(
            f"{len(bad)} need attention. A title or author mismatch is a wrong citation; "
            "`unavailable`/`no_source` means nobody has checked that entry at all."
        )
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
