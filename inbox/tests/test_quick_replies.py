"""Vietnam Hearts' quick replies: the welcome menu and five buttons answer with no model.

Intent (the request for Vietnam Hearts' first quick replies): a greeting gets a welcome
menu of Volunteer, Upcoming events, Donate, Visa support and Class times plus Talk to a person; each
button answers from its answers.md entry's own English and Vietnamese Reply line, sent as fixed
text; Volunteer offers Class times and Visa support next; the committed knowledge.md carries the
same replies, since the demo reads that file. Whether the live demo counts a tap is checked there.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from inbox_core.config import PERSON_BUTTON, load_config
from inbox_core.evals.golden import load_golden_set
from inbox_core.knowledge import load_markdown_knowledge
from inbox_core.knowledge.replies import reply_problems
from inbox_core.messages import IncomingMessage
from inbox_core.quick_replies import QuickReplies, Tap
from inbox_core.store.memory import InMemoryConversationStore

INBOX = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
FORM = "https://docs.google.com/forms/d/e/1FAIpQLSe_8R8SHsLRdifDEz0Mo9F9BFTh12AV8VuujeqIzQKcFD8oYQ/viewform"

ENTRY_OF = {
    "volunteer": "vh-how-to-volunteer",
    "events": "vh-events",
    "donate": "vh-donate-money",
    "visa": "vh-visa",
    "class-times": "vh-class-times",
}
WORDS = {
    "volunteer": ("Volunteer", "Tình nguyện"),
    "events": ("Upcoming events", "Sự kiện sắp tới"),
    "donate": ("Donate", "Quyên góp"),
    "visa": ("Visa support", "Hỗ trợ visa"),
    "class-times": ("Class times", "Giờ học"),
}
# What each reply must tell the visitor, typed from the entry's facts (ANSWERS_AUDIT.md).
MUST_STATE = {
    "volunteer": {
        "en": [FORM, "Tuesday and Thursday"],
        "vi": [FORM, "thứ Ba và thứ Năm"],
    },
    "events": {"en": ["@vietnam.hearts"], "vi": ["@vietnam.hearts"]},
    "donate": {
        "en": ["vietnam.hearts.volunteering@gmail.com", "100%"],
        "vi": ["vietnam.hearts.volunteering@gmail.com", "100%"],
    },
    "visa": {"en": ["Not at this time", FORM], "vi": ["Hiện tại chưa", FORM]},
    "class-times": {"en": ["9:30", "3:30"], "vi": ["9:30", "3:30"]},
}


@pytest.fixture(scope="module")
def config():
    return load_config(INBOX / "client.toml")


@pytest.fixture(scope="module", params=["answers.md", "knowledge.md"])
def entries(request):
    """Both files carry the replies: answers.md is the source, knowledge.md what the demo reads."""
    found = load_markdown_knowledge(INBOX / request.param)
    return {entry.id: entry for entry in found}


@pytest.fixture
def quick(entries):
    return QuickReplies(
        store=InMemoryConversationStore(),
        entries=lambda: entries,
        version=lambda: 1,
        clock=lambda: NOW,
    )


def _message(
    text: str, *, tap: str | None = None, language: str = "en"
) -> IncomingMessage:
    return IncomingMessage(
        channel="web",
        channel_kind="web_widget",
        thread_key="conversation-1",
        provider_message_id="message-1",
        sender_key="visitor-1",
        sender_address="visitor@example.org",
        text=text,
        extension=Tap(tap, language, "menu-1") if tap else None,
    )


def test_welcome_menu_lists_the_five_buttons_then_a_person(config, quick) -> None:
    menu = quick.welcome_menu(config)

    assert [b.id for b in menu] == [*ENTRY_OF, PERSON_BUTTON]
    assert [b.label("en", "en") for b in menu[:-1]] == [WORDS[b][0] for b in ENTRY_OF]
    assert [b.label("vi", "en") for b in menu[:-1]] == [WORDS[b][1] for b in ENTRY_OF]


def test_talk_to_a_person_hands_the_conversation_over(config, quick) -> None:
    plan = quick.plan(quick.match(_message("", tap=PERSON_BUTTON), config, 1), config)

    assert plan.hand_off and plan.text is None


@pytest.mark.parametrize("language", ["en", "vi"])
def test_a_greeting_gets_the_welcome_menu_in_its_language(
    config, quick, language
) -> None:
    greeting = "Hi" if language == "en" else "Xin chào"

    match = quick.match(_message(greeting), config, 1)
    plan = quick.plan(match, config)

    assert match.kind == "greeting" and plan.language == language
    assert plan.text == config.quick_replies.welcome[language]
    assert [b.id for b in plan.menu] == [*ENTRY_OF, PERSON_BUTTON]


@pytest.mark.parametrize("language", ["en", "vi"])
@pytest.mark.parametrize("button", list(ENTRY_OF))
def test_a_tap_sends_the_entry_reply_as_fixed_text(
    config, quick, entries, button, language
) -> None:
    match = quick.match(_message("", tap=button, language=language), config, 1)
    plan = quick.plan(match, config)

    assert plan.entry is entries[ENTRY_OF[button]]
    assert plan.text == plan.entry.reply(language) and plan.text is not None
    for fact in MUST_STATE[button][language]:
        assert fact in plan.text
    assert reply_problems(plan.entry, language, config.knowledge) == ()


@pytest.mark.parametrize("button", list(ENTRY_OF))
def test_the_button_words_and_every_listed_phrase_are_taps(
    config, quick, button
) -> None:
    listed = config.quick_replies.button(button)
    typed = [("words", words) for words in listed.words.values()]
    typed += [("phrase", phrase) for phrase in listed.phrases]

    # Events lists no phrases on purpose: a typed question gets the model's answer, which
    # carries an announced event's day, while a tap or the bare words get the pointer.
    assert bool(listed.phrases) == (button != "events")
    for kind, text in typed:
        match = quick.match(_message(text), config, 1)

        assert match is not None and match.kind == kind and match.button.id == button


def test_volunteer_offers_class_times_and_visa_support_next(config, quick) -> None:
    match = quick.match(_message("", tap="volunteer"), config, 1)

    assert [b.id for b in quick.plan(match, config).menu] == [
        "class-times",
        "visa",
        PERSON_BUTTON,
    ]
    for button in ("events", "donate", "visa", "class-times"):
        after = quick.plan(quick.match(_message("", tap=button), config, 1), config)
        assert after.menu == ()


def test_a_question_that_only_mentions_a_button_takes_the_normal_path(
    config, quick
) -> None:
    assert (
        quick.match(
            _message("Do you have visa support for my husband and me?"), config, 1
        )
        is None
    )


@pytest.mark.parametrize(
    "typed",
    ["any upcoming events", "do you have any events", "có sự kiện sắp tới không"],
)
def test_a_typed_event_question_is_not_a_quick_reply(config, quick, typed) -> None:
    # Once an event is announced, the model gives its day and details; only a tap or the
    # bare button words get the fixed pointer to Instagram.
    assert quick.match(_message(typed), config, 1) is None


def test_golden_set_has_a_greeting_and_every_listed_phrase(config, quick) -> None:
    cases = load_golden_set(INBOX / "golden.toml", config, require_every_language=True)
    texts = {case.text.lower() for case in cases}
    phrases = {
        phrase.lower(): button.id
        for button in config.quick_replies.buttons
        for phrase in button.phrases
    }

    assert {"hi", "xin chào"} <= texts
    assert phrases.keys() <= texts
    # A quick-* case must be a message the matcher really answers with its button.
    for case in cases:
        if case.id.startswith("quick-") and "greeting" not in case.id:
            match = quick.match(_message(case.text), config, 1)
            assert match is not None and match.kind == "phrase", case.id
            assert match.button.id == phrases[case.text.lower()], case.id
