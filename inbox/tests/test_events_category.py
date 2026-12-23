"""The events category: an event question is answered from event posts or the pointer to Instagram.

"do you guys have any upcoming events?" was classified faq and answered from
the nearest entries, the volunteer form, because no category or entry spoke of
events. These are the offline half of that fix; whether the model answers well
is the evals' job (golden.toml, casual.toml, real.toml and events.toml).
"""

from pathlib import Path

import pytest
from inbox_core.config import load_config
from inbox_core.evals.golden import load_golden_set
from inbox_core.knowledge import parse_markdown_knowledge
from inbox_core.triage import TriageSignals, derive_tier

INBOX = Path(__file__).resolve().parents[1]
CLIENT = INBOX / "client.toml"
REPORTED = "do you guys have any upcoming events?"


@pytest.fixture(scope="module")
def config():
    return load_config(CLIENT)


def _signals(category: str, language: str = "en") -> TriageSignals:
    return TriageSignals(
        category=category,
        language=language,
        confidence=0.95,
        asks_for_human=False,
        mentions_money_or_commitment=False,
        classifier="test",
    )


def test_an_event_question_is_answered_and_a_doubtful_one_reaches_a_person(
    config,
) -> None:
    rule = config.triage.category("events")

    assert rule is not None and rule.auto_answer and rule.escalates_to == "needs_admin"
    assert derive_tier(_signals("events"), config.triage) == "auto_answer"
    assert derive_tier(_signals("events", "vi"), config.triage) == "auto_answer"
    doubtful = TriageSignals(**{**_signals("events").__dict__, "confidence": 0.5})
    assert derive_tier(doubtful, config.triage) == "needs_admin"


def test_the_reported_message_is_a_regression_case_in_every_set_it_belongs_to(
    config,
) -> None:
    sets = {
        "golden.toml": load_golden_set(
            INBOX / "golden.toml", config, require_every_language=True
        ),
        "real.toml": load_golden_set(INBOX / "real.toml", config),
        "events.toml": load_golden_set(
            INBOX / "events.toml", config, answerable_only=True
        ),
    }

    for name, cases in sets.items():
        reported = [c for c in cases if c.text.strip().lower() == REPORTED]
        assert reported, f"{name} lacks the reported message"
        for case in reported:
            assert case.expected_category == "events"
            assert case.expected_tier == "auto_answer"
            assert "how to sign up to volunteer" in case.must_not_answer


def test_event_questions_are_measured_in_both_languages(config) -> None:
    for name in ("golden.toml", "casual.toml", "events.toml"):
        path = INBOX / name
        cases = load_golden_set(path, config, answerable_only=name == "events.toml")
        languages = {c.language for c in cases if c.expected_category == "events"}
        assert languages == {"en", "vi"}, name


def test_sign_up_questions_still_expect_the_volunteer_form(config) -> None:
    cases = load_golden_set(INBOX / "casual.toml", config)

    signup = {c.id: c for c in cases if c.expected_category == "signup"}
    assert signup["casual-en-volunteer-how-can"].must_mention == ("the volunteer form",)


def test_without_event_posts_the_knowledge_points_to_instagram() -> None:
    entries = parse_markdown_knowledge(
        (INBOX / "answers.md").read_text(encoding="utf-8")
    )

    events = next(e for e in entries if e.id == "vh-events")
    assert events.url == "https://www.instagram.com/vietnam.hearts/"
    assert events.expires is None


def test_the_fixture_posts_read_as_synced_upcoming_events() -> None:
    entries = parse_markdown_knowledge(
        (INBOX / "events-fixture.md").read_text(encoding="utf-8")
    )

    assert [e.title.split(":")[0] for e in entries] == [
        "Upcoming event",
        "Upcoming event",
    ]
    assert all(
        e.id.startswith("instagram-") and "upcoming" in e.keywords for e in entries
    )
    assert any("Christmas party" in e.text for e in entries)
    assert any("exercise" in e.text for e in entries)


def test_the_events_wording_is_meant_for_visitors() -> None:
    """A visitor was shown "has an entry of its own, titled 'Upcoming event'" on
    2026-12-15: the reply copies the wording of what it is given, so the hand-written
    event answer and the past-events list must not speak of the knowledge's entries.
    """
    for name in ("answers.md", "knowledge.md"):
        entries = parse_markdown_knowledge(
            (INBOX / name).read_text(encoding="utf-8"), name
        )
        events = next(e for e in entries if e.id == "vh-events")
        assert "entry" not in events.text.lower(), name
        assert "Upcoming event" not in events.text, name
        assert "Instagram" in events.text, name

    knowledge = parse_markdown_knowledge(
        (INBOX / "knowledge.md").read_text(encoding="utf-8"), "knowledge.md"
    )
    past = next(e for e in knowledge if e.id == "instagram-past-events")
    prose = past.text.split("\n\n")[0]
    assert "entry" not in prose.lower()
    assert "Upcoming event" not in prose
