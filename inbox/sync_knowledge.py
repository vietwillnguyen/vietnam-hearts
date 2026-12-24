"""Rebuild Vietnam Hearts' knowledge file, one source at a time.

    inbox/ic python inbox/sync_knowledge.py --config inbox/client.toml \\
        --out inbox/knowledge.md --summary /tmp/vh-knowledge-summary.md \\
        --report /tmp/vh-knowledge-report.json

This is inbox-core's ``python -m inbox_core.knowledge sync`` (the same
adapters, merge, secret gate, file format and summary) with two differences,
so the nightly workflow (``.github/workflows/knowledge-sync.yml``) keeps
syncing whatever it can:

- A source whose credential is not set is skipped, with a note: an
  ``instagram`` source without the ``INSTAGRAM_ACCESS_TOKEN`` secret, without
  its model's provider key (``OPENROUTER_API_KEY``), or with ``account_id``
  still ``"00000"`` in ``client.toml``. The website and the Drive folder need no
  credential; a Drive API key (``GOOGLE_DRIVE_API_KEY``) is used when set.
- A source that cannot be read keeps the entries it had in the file at
  ``--out``, and the other sources still update.

Either way the source's entries from the last sync stay as they were, hashed
and named ones (``instagram-profile``) alike, so a missing or expired secret
never removes knowledge, except an entry whose
``Expires:`` day has passed, which is dropped as a successful read would. Hand-written answers are
part of the repository: if they cannot be read, nothing is written. The secret
gate still checks every entry, kept ones included, and one finding anywhere
writes nothing.

One more difference is in wording: the ``instagram`` source's "Recent past
events" entry opens with ``PAST_EVENTS_LEAD`` instead of inbox-core's own
words, which speak of the knowledge's entries, and inbox-core's list of events
is kept. A kept entry gets the same opening, so an edit to
``PAST_EVENTS_LEAD`` reaches the file at the next sync even when Instagram is
not read.

Every run prints the knowledge's size as inbox-core measures it for
``knowledge.whole_max_tokens`` (``WholeKnowledge.tokens``), with the cap and
what is left to spare, and ``--summary`` carries the same in its "Knowledge
size" section, so growth toward the cap shows before it refuses a sync.

``--report`` writes what each source did as JSON, for the workflow's health
alerts (``sync_health.py``): only source ids, ``read``, ``failed`` or
``skipped``, and entry counts.

Output names sources, entry ids and titles, and inbox-core's own failure
messages, which never quote fetched text or a key. No credential is read here
except to see whether it is set; inbox-core reads them from the environment.

Exit status: 0 when the file was written or was already current, sources
skipped for a missing credential included; 1 when the gate refused the
knowledge; 2 when the configuration or the hand-written answers failed;
3 when the file was written or was already current but a source could not be
read and kept its entries from the last sync.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

import httpx
from inbox_core.config import ConfigError, KnowledgeSource, load_config
from inbox_core.knowledge import (
    KnowledgeEntry,
    WholeKnowledge,
    parse_markdown_knowledge,
)
from inbox_core.knowledge.cli import SyncOutcome, summary_markdown
from inbox_core.knowledge.gate import GateError, check
from inbox_core.knowledge.instagram import ACCESS_TOKEN_VARIABLE
from inbox_core.knowledge.sources import (
    DRIVE_API_KEY_VARIABLE,
    make_client,
    make_sources,
)
from inbox_core.knowledge.sync import (
    SourceError,
    SourceRead,
    build,
    diff_entries,
    render,
)

GATE_FAILED = 1
FAILED = 2
SOURCE_FAILED = 3

UNSET_ACCOUNT_ID = "00000"
"""The ``account_id`` an ``instagram`` source keeps until the owner sets the real one."""

PROVIDER_KEYS = {"openrouter/": "OPENROUTER_API_KEY", "gemini/": "GEMINI_API_KEY"}
"""The environment variable each model provider's key is read from, by model prefix."""

PAST_EVENTS_LEAD = (
    "The recent events Vietnam Hearts has held, newest first, from its Instagram "
    "posts: events of any kind, such as socials, parties, fundraisers or activities "
    "with children, as listed below. Each is over, so never offer one as an event "
    "to join. Events still to come are not listed here: they are announced on "
    "Instagram, @vietnam.hearts."
)
"""The opening of the ``instagram`` source's "Recent past events" entry.

inbox-core's own opening says each event's "own entry has the details" and
that events to come each have an "Upcoming event" entry. A reply copies the
wording of what it is given (a visitor was shown "has an entry of its own,
titled 'Upcoming event'" on 2026-12-15), so the sync writes this one instead.
inbox-core writes its opening on every successful read, so wording changed in
``knowledge.md`` alone is undone by the next sync that reads Instagram."""

MakeSources = Callable[..., Sequence[Any]]


@dataclass(frozen=True)
class Note:
    """A source that was not synced this time, and what was kept in its place."""

    source_id: str
    skipped: bool
    """True for a missing credential, False for a source that could not be read."""
    reason: str
    kept: int
    expired: int = 0
    """Entries from the last sync dropped because their expiry had passed."""

    def _dropped(self) -> str:
        return f", dropped {self.expired} past their expiry" if self.expired else ""

    def line(self) -> str:
        """The note, for the console."""
        what = "skipped" if self.skipped else "failed"
        return (
            f"{self.source_id}: {what} ({self.reason}); "
            f"kept {self.kept} entries from the last sync{self._dropped()}"
        )

    def markdown(self) -> str:
        """The note, for the pull request body."""
        what = "skipped" if self.skipped else "could not be read"
        dropped = (
            f" {self.expired} more were dropped because their expiry has passed."
            if self.expired
            else ""
        )
        return (
            f"- `{self.source_id}` {what}: {self.reason}. "
            f"Its {self.kept} entries from the last sync are kept unchanged.{dropped}"
        )


def missing_credential(
    source: KnowledgeSource, environ: Mapping[str, str]
) -> str | None:
    """Why ``source`` cannot run with ``environ``, or None when it can."""
    if source.type != "instagram":
        return None
    if source.account_id == UNSET_ACCOUNT_ID:
        return "its `account_id` in `client.toml` is not set yet"
    if not environ.get(ACCESS_TOKEN_VARIABLE, "").strip():
        return f"the secret `{ACCESS_TOKEN_VARIABLE}` is not set"
    if source.model:
        for prefix, variable in PROVIDER_KEYS.items():
            if (
                source.model.startswith(prefix)
                and not environ.get(variable, "").strip()
            ):
                return f"the secret `{variable}`, for its model, is not set"
    return None


_HASHED = re.compile(r"[0-9a-f]{10}(?:-\d+)?")
"""What follows ``<source id>-`` in a synced entry's id: a ten-digit hash, with
``-2`` and so on for a repeated heading."""

_NAMED = re.compile(r"[a-z]+(?:-[a-z]+)*(?:-\d+)?")
"""What follows ``<source id>-`` in an entry inbox-core names rather than hashes,
such as ``profile`` (``instagram-profile``) or ``past-events``."""

_HASH_SEGMENT = re.compile(r"(?:^|-)[0-9a-f]{10}(?:-|$)")


def _owns(source_id: str, entry_id: str) -> bool:
    prefix = f"{source_id}-"
    if not entry_id.startswith(prefix):
        return False
    rest = entry_id[len(prefix) :]
    if _HASHED.fullmatch(rest):
        return True
    # A named entry, but never another source's hashed one, such as
    # site-blog-0123456789 from a site-blog source no longer configured.
    return bool(_NAMED.fullmatch(rest)) and not _HASH_SEGMENT.search(rest)


def entries_from(
    previous: Sequence[KnowledgeEntry],
    source_id: str,
    source_ids: Sequence[str] = (),
) -> tuple[KnowledgeEntry, ...]:
    """The entries ``source_id`` contributed to the last sync.

    A synced entry's id is its source id, a hyphen and either a ten-digit hash
    (``-2`` and so on for a repeated heading) or a name inbox-core gives it,
    such as ``instagram-profile`` or ``instagram-past-events``. An entry
    belongs to the longest of ``source_ids`` (the configured sources) that
    owns it, so a source whose id starts with another's (``site`` and
    ``site-blog``) never takes the other's entries.
    """
    longer = [
        other
        for other in source_ids
        if other != source_id and other.startswith(f"{source_id}-")
    ]
    return tuple(
        entry
        for entry in previous
        if _owns(source_id, entry.id)
        and not any(_owns(other, entry.id) for other in longer)
    )


def worded_for_visitors(source: KnowledgeSource, read: SourceRead) -> SourceRead:
    """``read`` with its past-events entry opening with ``PAST_EVENTS_LEAD``.

    Only an ``instagram`` source's ``<source id>-past-events`` entry changes:
    its first paragraph is replaced and the list of events after it is kept.
    An entry with no list after its first paragraph is left as it is, so a
    change in inbox-core's layout never drops its events.
    """
    if source.type != "instagram":
        return read
    target = f"{source.id}-past-events"

    def worded(entry: KnowledgeEntry) -> KnowledgeEntry:
        _, gap, events = entry.text.partition("\n\n")
        if entry.id != target or not gap:
            return entry
        return replace(entry, text=PAST_EVENTS_LEAD + gap + events)

    return replace(read, entries=tuple(worded(entry) for entry in read.entries))


def _previous(out: Path) -> tuple[KnowledgeEntry, ...]:
    if not out.is_file():
        return ()
    try:
        return parse_markdown_knowledge(out.read_text(encoding="utf-8"), out.name)
    except ValueError:
        return ()


def _write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        handle.write(text)
        temporary = Path(handle.name)
    temporary.replace(path)


def _completion(sources: Sequence[KnowledgeSource]) -> Callable[..., Any] | None:
    """LiteLLM's completion with OpenRouter's privacy preferences, when a source has a model.

    The same preferences as the evals and the inbox-core demo (``run_eval.py``):
    no provider that stores prompts or trains on them.
    """
    if not any(source.model for source in sources):
        return None
    from inbox_core.adapters.litellm import load_completion
    from run_eval import with_provider_preferences

    usage: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    return with_provider_preferences(load_completion(), usage)


@dataclass(frozen=True)
class Result:
    """What one run did."""

    outcome: SyncOutcome
    notes: tuple[Note, ...]
    tokens: int
    """The knowledge's estimated size, as inbox-core measures it for the cap."""
    cap: int | None
    """``knowledge.whole_max_tokens``, or None when answering is not ``"whole"``."""

    def size_line(self) -> str:
        """The knowledge's size against the cap, for the console."""
        if self.cap is None:
            return (
                f"knowledge size: about {self.tokens:,} tokens; answering is not "
                "'whole', so knowledge.whole_max_tokens does not apply"
            )
        return (
            f"knowledge size: about {self.tokens:,} tokens of the {self.cap:,} cap "
            f"(knowledge.whole_max_tokens), {self.cap - self.tokens:,} to spare "
            f"({_percent(self.tokens, self.cap)}% used)"
        )

    def size_markdown(self) -> list[str]:
        """The knowledge's size against the cap, for the pull request body."""
        lines = ["", "### Knowledge size", ""]
        if self.cap is None:
            return lines + [
                f"About {self.tokens:,} tokens (inbox-core's estimate). Answering is "
                "not `whole`, so `knowledge.whole_max_tokens` does not apply."
            ]
        return lines + [
            f"About {self.tokens:,} tokens (inbox-core's estimate) of the "
            f"{self.cap:,} cap (`knowledge.whole_max_tokens`): "
            f"{self.cap - self.tokens:,} to spare, "
            f"{_percent(self.tokens, self.cap)}% used. "
            "Over the cap the sync writes nothing."
        ]

    @property
    def failed(self) -> bool:
        """Whether a source could not be read."""
        return any(not note.skipped for note in self.notes)


def _percent(tokens: int, cap: int) -> int:
    return round(100 * tokens / cap)


def run(
    config_path: Path,
    out: Path,
    *,
    environ: Mapping[str, str],
    client: httpx.Client,
    now: datetime | None = None,
    make: MakeSources = make_sources,
    completion: Callable[..., Any] | None = None,
) -> Result:
    """Read every source that can run, keep the last entries of those that cannot, gate, write.

    ``make`` builds the source adapters (inbox-core's ``make_sources``), and
    ``completion`` replaces the model call; both are for tests. Raises
    ConfigError, GateError, SourceError (hand-written answers only) or
    ValueError when nothing can be written.
    """
    config = load_config(config_path)
    policy = config.knowledge
    if not policy.enabled:
        raise ConfigError(
            ["the configuration has no [[knowledge.sources]]"], config_path.name
        )
    zone = config.delivery.zone
    previous = _previous(out)
    blocked = {
        source.id: missing_credential(source, environ) for source in policy.sources
    }
    runnable = [source for source in policy.sources if blocked[source.id] is None]
    today = (now or datetime.now(UTC)).astimezone(zone).date()
    adapters = make(
        runnable,
        base=config_path.parent,
        client=client,
        drive_api_key=environ.get(DRIVE_API_KEY_VARIABLE, "").strip() or None,
        instagram_token=environ.get(ACCESS_TOKEN_VARIABLE, "").strip() or None,
        organisation=config.organisation.name,
        zone=zone,
        today=today,
        phone_regions=policy.phone_regions,
        completion=completion or _completion(runnable),
    )
    by_id = {adapter.config.id: adapter for adapter in adapters}
    reads: list[tuple[KnowledgeSource, SourceRead]] = []
    notes: list[Note] = []
    for source in policy.sources:
        reason = blocked[source.id]
        if reason is None:
            try:
                reads.append((source, by_id[source.id].read()))
                continue
            except SourceError as exc:
                if source.type == "markdown":
                    raise
                reason = str(exc)
        last = entries_from(previous, source.id, list(blocked))
        kept = tuple(entry for entry in last if entry.is_current(today))
        reads.append((source, SourceRead(kept)))
        notes.append(
            Note(
                source.id,
                blocked[source.id] is not None,
                reason,
                len(kept),
                len(last) - len(kept),
            )
        )
    reads = [(source, worded_for_visitors(source, read)) for source, read in reads]
    built = build(reads)
    tokens = WholeKnowledge(built.entries).tokens
    cap = policy.whole_max_tokens if policy.answering == "whole" else None
    findings = tuple(check(built.entries, built.origin, policy))
    if findings:
        return Result(
            SyncOutcome(tuple(reads), built, findings, None), tuple(notes), tokens, cap
        )
    policy.check_whole_knowledge(tokens)
    text = render(built.entries)
    changes = diff_entries(previous, built.entries)
    current = out.read_text(encoding="utf-8") if out.is_file() else None
    if current != text:
        _write_atomically(out, text)
    return Result(
        SyncOutcome(tuple(reads), built, findings, changes), tuple(notes), tokens, cap
    )


def summary(result: Result) -> str:
    """inbox-core's sync report, with the knowledge's size against the cap and
    the sources that were not synced this time."""
    lines = result.size_markdown()
    if result.notes:
        lines += ["", f"### Not synced this time ({len(result.notes)})", ""]
        lines += [note.markdown() for note in result.notes]
    return summary_markdown(result.outcome) + "\n".join(lines) + "\n"


REPORT_VERSION = 1


def report(result: Result) -> dict[str, Any]:
    """What each source did, for the health alerts: ids, states and counts only."""
    noted = {note.source_id: note for note in result.notes}
    sources = []
    for source, read in result.outcome.reads:
        note = noted.get(source.id)
        state = "read" if note is None else "skipped" if note.skipped else "failed"
        sources.append({"id": source.id, "state": state, "entries": len(read.entries)})
    return {
        "version": REPORT_VERSION,
        "gate_passed": result.outcome.passed,
        "sources": sources,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inbox/sync_knowledge.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--config", required=True, type=Path, help="the client configuration"
    )
    parser.add_argument(
        "--out", required=True, type=Path, help="the knowledge file to write"
    )
    parser.add_argument(
        "--summary", type=Path, default=None, help="write a Markdown report here"
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="write what each source did here, as JSON, for the health alerts",
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    client: httpx.Client | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    now: datetime | None = None,
    make: MakeSources = make_sources,
    completion: Callable[..., Any] | None = None,
) -> int:
    """Run the command line. Returns the exit status."""
    args = _parser().parse_args(argv)
    out_stream = stdout or sys.stdout
    err_stream = stderr or sys.stderr
    owned = client is None
    http = client or make_client()
    try:
        result = run(
            args.config,
            args.out,
            environ=os.environ if environ is None else environ,
            client=http,
            now=now,
            make=make,
            completion=completion,
        )
    except (ConfigError, SourceError, GateError, ValueError) as exc:
        print(f"knowledge sync failed: {exc}", file=err_stream)
        print("nothing was written", file=err_stream)
        return FAILED
    finally:
        if owned:
            http.close()
    if args.summary is not None:
        _write_atomically(args.summary, summary(result))
    if args.report is not None:
        _write_atomically(args.report, json.dumps(report(result)) + "\n")
    outcome = result.outcome
    noted = {note.source_id: note for note in result.notes}
    for source, read in outcome.reads:
        if source.id in noted:
            print(noted[source.id].line(), file=out_stream)
        else:
            print(
                f"{source.id}: read {read.read}, {len(read.entries)} entries, "
                f"{len(read.skipped)} left out",
                file=out_stream,
            )
    print(result.size_line(), file=out_stream)
    if not outcome.passed:
        print("gate failed; nothing was written:", file=err_stream)
        for finding in outcome.findings:
            print(f"  {finding.describe()}", file=err_stream)
        return GATE_FAILED
    changes = outcome.diff
    assert changes is not None  # noqa: S101 - a passed gate always compares
    print(
        f"gate passed; {len(outcome.built.entries)} entries in {args.out}: "
        f"{len(changes.added)} added, {len(changes.changed)} changed, "
        f"{len(changes.removed)} removed",
        file=out_stream,
    )
    if result.failed:
        print(
            "a source could not be read; its entries from the last sync were kept",
            file=err_stream,
        )
        return SOURCE_FAILED
    return 0


if __name__ == "__main__":
    sys.exit(main())
