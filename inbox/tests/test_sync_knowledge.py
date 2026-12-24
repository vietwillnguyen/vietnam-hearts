"""inbox/sync_knowledge.py: skip a source without its credential, keep a failed one's
entries, and open the list of past events with the committed wording."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest
import sync_knowledge
from inbox_core.config import KnowledgeSource, load_config
from inbox_core.knowledge import KnowledgeEntry, parse_markdown_knowledge
from inbox_core.knowledge.instagram import PastEvent, past_events_entry
from inbox_core.knowledge.sources import make_sources
from inbox_core.knowledge.sync import SourceError, SourceRead

CLIENT = Path(__file__).resolve().parents[1] / "client.toml"
KNOWLEDGE = CLIENT.parent / "knowledge.md"
NOW = datetime(2026, 12, 11, 3, 0, tzinfo=UTC)
TOKEN = "IGQVJ-secret-token-value-never-printed"
ACCOUNT = "17841400000000000"

ANSWERS = """\
# Hand-written answers

## vh-class-times When are the English classes?
Keywords: when, schedule
The free English classes are on Tuesday and Thursday mornings.
"""


def _client_toml(account_id: str = ACCOUNT, *, extra_source: str = "") -> str:
    """The real client configuration, with test sources in place of its own."""
    head = CLIENT.read_text(encoding="utf-8").split("[[knowledge.sources]]", 1)[0]
    return (
        head
        + """
[[knowledge.sources]]
id = "answers"
type = "markdown"
path = "answers.md"

[[knowledge.sources]]
id = "site"
type = "website"
url = "https://vietnamhearts.org"
"""
        + extra_source
        + f"""
[[knowledge.sources]]
id = "instagram"
type = "instagram"
account_id = "{account_id}"
model = "openrouter/google/gemini-3.5-flash-lite"
"""
    )


def _entry(entry_id: str, title: str, text: str) -> KnowledgeEntry:
    return KnowledgeEntry(entry_id, title, text, (), None)


SITE = _entry(
    "site-0123456789", "Get involved", "Volunteers teach English to children."
)
SITE_NEW = _entry(
    "site-0123456789", "Get involved", "Volunteers teach English on Tuesdays."
)
POST = _entry(
    "instagram-abcdef0123", "Book drive", "Upcoming event: a book drive for the school."
)


@dataclass
class Fake:
    """A source adapter that returns a fixed read, or raises."""

    config: KnowledgeSource
    result: SourceRead | Exception

    def read(self) -> SourceRead:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class Maker:
    """Builds fakes for the sources that fetch, the real adapter for hand-written answers."""

    def __init__(self, **results: SourceRead | Exception) -> None:
        self.results = results
        self.made: list[str] = []
        self.kwargs: dict[str, object] = {}

    def __call__(self, configs, **kwargs):
        self.kwargs = kwargs
        made = []
        for config in configs:
            self.made.append(config.id)
            if config.type == "markdown":
                made += make_sources(
                    [config], base=kwargs["base"], client=kwargs["client"]
                )
            else:
                made.append(Fake(config, self.results[config.id]))
        return made


@pytest.fixture
def client_dir(tmp_path: Path) -> Path:
    (tmp_path / "client.toml").write_text(_client_toml(), encoding="utf-8")
    (tmp_path / "answers.md").write_text(ANSWERS, encoding="utf-8")
    return tmp_path


def _run(
    client_dir: Path, maker: Maker, environ: dict[str, str], now: datetime = NOW
) -> tuple[int, str, str, str]:
    out, err = io.StringIO(), io.StringIO()
    summary = client_dir / "summary.md"
    with httpx.Client() as http:
        status = sync_knowledge.main(
            [
                "--config",
                str(client_dir / "client.toml"),
                "--out",
                str(client_dir / "knowledge.md"),
                "--summary",
                str(summary),
            ],
            environ=environ,
            client=http,
            stdout=out,
            stderr=err,
            now=now,
            make=maker,
            completion=lambda *a, **k: None,
        )
    report = summary.read_text(encoding="utf-8") if summary.exists() else ""
    return status, out.getvalue(), err.getvalue(), report


def _ids(client_dir: Path) -> list[str]:
    text = (client_dir / "knowledge.md").read_text(encoding="utf-8")
    return [line.split()[1] for line in text.splitlines() if line.startswith("## ")]


ALL_SECRETS = {"INSTAGRAM_ACCESS_TOKEN": TOKEN, "OPENROUTER_API_KEY": "sk-or-test-key"}


def test_every_source_syncs_when_every_credential_is_set(client_dir: Path) -> None:
    maker = Maker(
        site=SourceRead((SITE,), read=1), instagram=SourceRead((POST,), read=3)
    )

    status, out, err, report = _run(client_dir, maker, ALL_SECRETS)

    assert status == 0, err
    assert maker.made == ["answers", "site", "instagram"]
    assert maker.kwargs["instagram_token"] == TOKEN
    assert _ids(client_dir) == ["vh-class-times", SITE.id, POST.id]
    assert "Not synced this time" not in report


def test_a_missing_token_skips_instagram_and_keeps_its_entries(
    client_dir: Path,
) -> None:
    _run(
        client_dir,
        Maker(site=SourceRead((SITE,), read=1), instagram=SourceRead((POST,), read=3)),
        ALL_SECRETS,
    )
    maker = Maker(site=SourceRead((SITE_NEW,), read=1))

    status, out, err, report = _run(
        client_dir, maker, {"OPENROUTER_API_KEY": "sk-or-test-key"}
    )

    assert status == 0, err
    assert "instagram" not in maker.made
    assert _ids(client_dir) == ["vh-class-times", SITE.id, POST.id]
    knowledge = (client_dir / "knowledge.md").read_text(encoding="utf-8")
    assert "on Tuesdays" in knowledge and POST.text in knowledge
    assert "instagram: skipped (the secret `INSTAGRAM_ACCESS_TOKEN` is not set)" in out
    assert (
        "- `instagram` skipped: the secret `INSTAGRAM_ACCESS_TOKEN` is not set. "
        "Its 1 entries from the last sync are kept unchanged." in report
    )


def test_a_kept_entry_past_its_expiry_is_dropped(client_dir: Path) -> None:
    """inbox-core: an entry is not true after its ``Expires:`` day.

    NOW is 10:00 on 11 December in Ho Chi Minh City, so an event that expired
    on the 10th is over and one expiring on the 11th still holds today.
    """
    over = KnowledgeEntry(
        "instagram-aaaaaaaaaa",
        "Book drive",
        "Upcoming event: a book drive.",
        (),
        expires=date(2026, 12, 10),
    )
    today = KnowledgeEntry(
        "instagram-bbbbbbbbbb",
        "Field trip",
        "Upcoming event: a field trip.",
        (),
        expires=date(2026, 12, 11),
    )
    _run(
        client_dir,
        Maker(
            site=SourceRead((SITE,), read=1),
            instagram=SourceRead((over, today), read=2),
        ),
        ALL_SECRETS,
        now=datetime(2026, 12, 1, 3, 0, tzinfo=UTC),
    )
    assert _ids(client_dir) == ["vh-class-times", SITE.id, over.id, today.id]

    status, out, err, report = _run(
        client_dir,
        Maker(site=SourceRead((SITE,), read=1)),
        {"OPENROUTER_API_KEY": "sk-or-test-key"},
    )

    assert status == 0, err
    assert _ids(client_dir) == ["vh-class-times", SITE.id, today.id]
    assert (
        "instagram: skipped (the secret `INSTAGRAM_ACCESS_TOKEN` is not set); "
        "kept 1 entries from the last sync, dropped 1 past their expiry" in out
    )
    assert (
        "Its 1 entries from the last sync are kept unchanged. "
        "1 more were dropped because their expiry has passed." in report
    )


@pytest.mark.parametrize(
    ("environ", "account_id", "reason"),
    [
        (
            {"OPENROUTER_API_KEY": "k"},
            ACCOUNT,
            "the secret `INSTAGRAM_ACCESS_TOKEN` is not set",
        ),
        (
            {"INSTAGRAM_ACCESS_TOKEN": TOKEN},
            ACCOUNT,
            "the secret `OPENROUTER_API_KEY`, for its model, is not set",
        ),
        (ALL_SECRETS, "00000", "its `account_id` in `client.toml` is not set yet"),
        (
            {"INSTAGRAM_ACCESS_TOKEN": "  ", "OPENROUTER_API_KEY": "k"},
            ACCOUNT,
            "INSTAGRAM_ACCESS_TOKEN",
        ),
    ],
)
def test_instagram_is_skipped_until_it_can_run(
    client_dir: Path, environ: dict[str, str], account_id: str, reason: str
) -> None:
    (client_dir / "client.toml").write_text(_client_toml(account_id), encoding="utf-8")
    maker = Maker(site=SourceRead((SITE,), read=1))

    status, out, err, report = _run(client_dir, maker, environ)

    assert status == 0, err
    assert "instagram" not in maker.made
    assert reason in out and reason in report
    assert _ids(client_dir) == ["vh-class-times", SITE.id]


def test_a_failed_source_keeps_its_entries_while_the_others_update(
    client_dir: Path,
) -> None:
    _run(
        client_dir,
        Maker(site=SourceRead((SITE,), read=1), instagram=SourceRead((POST,), read=3)),
        ALL_SECRETS,
    )
    post_new = _entry(
        "instagram-1111111111", "Field trip", "Upcoming event: a field trip."
    )
    maker = Maker(
        site=SourceError("source 'site': the sitemap answered HTTP 503"),
        instagram=SourceRead((post_new,), read=3),
    )

    status, out, err, report = _run(client_dir, maker, ALL_SECRETS)

    assert status == sync_knowledge.SOURCE_FAILED
    assert _ids(client_dir) == ["vh-class-times", SITE.id, post_new.id]
    assert "site: failed (source 'site': the sitemap answered HTTP 503)" in out
    assert "a source could not be read" in err
    assert (
        "- `site` could not be read: source 'site': the sitemap answered HTTP 503."
        in report
    )
    assert (
        f"`{post_new.id}`" in report and f"`{POST.id}`" in report
    )  # added and removed


def test_unchanged_sources_leave_the_file_untouched(client_dir: Path) -> None:
    reads = {
        "site": SourceRead((SITE,), read=1),
        "instagram": SourceRead((POST,), read=3),
    }
    _run(client_dir, Maker(**reads), ALL_SECRETS)
    knowledge = client_dir / "knowledge.md"
    before = (knowledge.read_text(encoding="utf-8"), knowledge.stat().st_mtime_ns)

    status, out, err, report = _run(client_dir, Maker(**reads), ALL_SECRETS)

    assert status == 0, err
    assert (
        knowledge.read_text(encoding="utf-8"),
        knowledge.stat().st_mtime_ns,
    ) == before
    assert "0 added, 0 changed, 0 removed" in out


def test_a_gate_finding_writes_nothing(client_dir: Path) -> None:
    _run(client_dir, Maker(site=SourceRead((SITE,), read=1)), {})
    knowledge = client_dir / "knowledge.md"
    before = knowledge.read_text(encoding="utf-8")
    leaked = _entry("site-9999999999", "Door", "The classroom door code is 4821.")

    status, out, err, report = _run(
        client_dir, Maker(site=SourceRead((SITE, leaked), read=1)), {}
    )

    assert status == sync_knowledge.GATE_FAILED
    assert knowledge.read_text(encoding="utf-8") == before
    assert "4821" not in out + err + report


def test_broken_hand_written_answers_write_nothing(client_dir: Path) -> None:
    _run(client_dir, Maker(site=SourceRead((SITE,), read=1)), {})
    knowledge = client_dir / "knowledge.md"
    before = knowledge.read_text(encoding="utf-8")
    (client_dir / "answers.md").unlink()

    status, out, err, report = _run(
        client_dir, Maker(site=SourceRead((SITE_NEW,), read=1)), {}
    )

    assert status == sync_knowledge.FAILED
    assert "nothing was written" in err
    assert knowledge.read_text(encoding="utf-8") == before


def test_no_credential_is_ever_printed(client_dir: Path) -> None:
    maker = Maker(
        site=SourceRead((SITE,), read=1),
        instagram=SourceError("source 'instagram': Meta refused the access token"),
    )

    status, out, err, report = _run(client_dir, maker, ALL_SECRETS)

    assert status == sync_knowledge.SOURCE_FAILED
    for secret in ALL_SECRETS.values():
        assert secret not in out + err + report


def test_kept_entries_are_only_the_sources_own() -> None:
    previous = (
        _entry("site-0123456789", "a", "a" * 30),
        _entry("site-0123456789-2", "b", "b" * 30),
        _entry("site-blog-0123456789", "c", "c" * 30),
        _entry("vh-site-notes", "d", "d" * 30),
    )

    kept = sync_knowledge.entries_from(previous, "site")

    assert [entry.id for entry in kept] == ["site-0123456789", "site-0123456789-2"]


def test_kept_entries_include_the_sources_named_entries() -> None:
    """inbox-core names some entries rather than hashing them: the Instagram
    profile's bio (``instagram-profile``) and, from demo-v0.1.13, the list of
    past events (``instagram-past-events``)."""
    previous = (
        _entry("instagram-profile", "a", "a" * 30),
        _entry("instagram-abcdef0123", "b", "b" * 30),
        _entry("instagram-past-events", "c", "c" * 30),
        _entry("instagram-stories-profile", "d", "d" * 30),
        _entry("instagram-stories-abcdef0123", "e", "e" * 30),
        _entry("instagram-old-abcdefabcd", "f", "f" * 30),
        _entry("site-profile", "g", "g" * 30),
    )

    kept = sync_knowledge.entries_from(
        previous, "instagram", ("site", "instagram", "instagram-stories")
    )

    assert [entry.id for entry in kept] == [
        "instagram-profile",
        "instagram-abcdef0123",
        "instagram-past-events",
    ]


def test_a_skipped_instagram_keeps_its_profile_and_past_events(
    client_dir: Path,
) -> None:
    profile = _entry(
        "instagram-profile",
        "About Vietnam Hearts (Instagram profile)",
        "Free English classes for children in Ho Chi Minh City.",
    )
    past = _entry(
        "instagram-past-events",
        "Past events on Instagram",
        "A football event and a trivia night, both over.",
    )
    _run(
        client_dir,
        Maker(
            site=SourceRead((SITE,), read=1),
            instagram=SourceRead((profile, POST, past), read=3),
        ),
        ALL_SECRETS,
    )

    status, out, err, report = _run(
        client_dir, Maker(site=SourceRead((SITE,), read=1)), {}
    )

    assert status == 0, err
    assert _ids(client_dir) == ["vh-class-times", SITE.id, profile.id, POST.id, past.id]
    assert "kept 3 entries from the last sync" in out
    assert "0 added, 0 changed, 0 removed" in out


def _past_events(path: Path) -> KnowledgeEntry:
    entries = parse_markdown_knowledge(path.read_text(encoding="utf-8"), path.name)
    return next(entry for entry in entries if entry.id == "instagram-past-events")


def test_a_synced_past_events_list_opens_with_the_committed_wording(
    client_dir: Path,
) -> None:
    """inbox-core writes its own opening for the list of past events on every read,
    and it speaks of the knowledge's entries, which replies copy to visitors. The
    sync of 2026-12-23 wrote it back over the committed opening, so the sync must
    write the committed one (test_events_category owns that it is for visitors)."""
    config = load_config(client_dir / "client.toml")
    source = next(s for s in config.knowledge.sources if s.id == "instagram")
    synced = past_events_entry(
        source,
        [
            PastEvent(
                "instagram-7ec84c4ba9",
                "Football event for volunteers",
                (date(2026, 10, 23),),
            ),
            PastEvent(
                "instagram-1c958f6da8", "Climbing and Pool Party", (date(2026, 4, 19),)
            ),
        ],
        organisation=config.organisation.name,
    )
    assert synced is not None
    maker = Maker(
        site=SourceRead((SITE,), read=1), instagram=SourceRead((synced,), read=3)
    )

    status, out, err, report = _run(client_dir, maker, ALL_SECRETS)

    assert status == 0, err
    opening, _, events = _past_events(client_dir / "knowledge.md").text.partition(
        "\n\n"
    )
    assert opening == _past_events(KNOWLEDGE).text.partition("\n\n")[0]
    assert events == synced.text.partition("\n\n")[2]


def test_each_sync_reports_the_knowledge_size_against_the_cap(
    client_dir: Path,
) -> None:
    from inbox_core.knowledge import WholeKnowledge, parse_markdown_knowledge

    status, out, err, report = _run(
        client_dir,
        Maker(site=SourceRead((SITE,), read=1), instagram=SourceRead((POST,), read=3)),
        ALL_SECRETS,
    )

    assert status == 0, err
    text = (client_dir / "knowledge.md").read_text(encoding="utf-8")
    tokens = WholeKnowledge(parse_markdown_knowledge(text, "knowledge.md")).tokens
    assert (
        f"knowledge size: about {tokens:,} tokens of the 20,000 cap "
        f"(knowledge.whole_max_tokens), {20000 - tokens:,} to spare" in out
    )
    assert "### Knowledge size" in report
    assert f"About {tokens:,} tokens" in report
    assert "20,000" in report and f"{20000 - tokens:,}" in report


def test_the_real_configuration_needs_no_credential_but_instagram_s() -> None:
    from inbox_core.config import load_config

    sources = load_config(CLIENT).knowledge.sources
    blocked = {s.id: sync_knowledge.missing_credential(s, {}) for s in sources}

    assert (
        blocked["answers"] is None
        and blocked["site"] is None
        and blocked["drive"] is None
    )
    assert blocked["instagram"] is not None


def test_the_report_names_each_source_state_and_count_only(client_dir: Path) -> None:
    _run(
        client_dir,
        Maker(site=SourceRead((SITE,), read=1), instagram=SourceRead((POST,), read=3)),
        ALL_SECRETS,
    )
    report = client_dir / "report.json"
    with httpx.Client() as http:
        status = sync_knowledge.main(
            [
                "--config",
                str(client_dir / "client.toml"),
                "--out",
                str(client_dir / "knowledge.md"),
                "--report",
                str(report),
            ],
            environ={},
            client=http,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
            now=NOW,
            make=Maker(
                site=SourceError("source 'site': the sitemap answered HTTP 503")
            ),
            completion=lambda *a, **k: None,
        )

    assert status == sync_knowledge.SOURCE_FAILED
    assert json.loads(report.read_text(encoding="utf-8")) == {
        "version": 1,
        "gate_passed": True,
        "sources": [
            {"id": "answers", "state": "read", "entries": 1},
            {"id": "site", "state": "failed", "entries": 1},
            {"id": "instagram", "state": "skipped", "entries": 1},
        ],
    }
