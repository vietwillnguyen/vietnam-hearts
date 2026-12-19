"""Website sections that promise a follow-up stay out of the knowledge.

On the owner's decision of 2026-12-17 an answer promises no contact, and the
pinned inbox-core's eval judge fails any reply that does. The Get Involved
page's two supply sections say a volunteer will contact the giver, in English
and Vietnamese, and a Vietnamese supplies reply kept copying that line from the
whole knowledge; the Contact page opens with "a volunteer will get back to
you". client.toml leaves them out, and vh-donate-supplies and vh-contact state
the rest. The fixtures are the pages as the sync read them on 2026-12-19.
"""

from pathlib import Path

import pytest
from inbox_core.config import load_config
from inbox_core.knowledge.sync import Document, document_entries

INBOX = Path(__file__).resolve().parents[1]
FIXTURES = INBOX / "tests" / "fixtures"


def synced(fixture: str, url: str, title: str):
    site = next(
        s
        for s in load_config(INBOX / "client.toml").knowledge.sources
        if s.id == "site"
    )
    page = Document(
        key=url,
        title=title,
        markdown=(FIXTURES / fixture).read_text(encoding="utf-8"),
        url=url,
    )
    entries, _ = document_entries(site, page)
    return entries


@pytest.fixture(scope="module")
def get_involved():
    return synced(
        "get-involved.md",
        "https://vietnamhearts.org/get-involved/",
        "Donate or Give Supplies in Ho Chi Minh City | Vietnam Hearts",
    )


@pytest.fixture(scope="module")
def contact():
    return synced(
        "contact.md",
        "https://vietnamhearts.org/contact/",
        "Contact Vietnam Hearts | Ho Chi Minh City Volunteers",
    )


def test_the_supply_sections_are_left_out(get_involved) -> None:
    titles = {e.title for e in get_involved}

    assert "Offer supplies or an event" not in titles
    assert "Can I give food or supplies instead of money?" not in titles
    for promise in (
        "a volunteer will contact you to arrange a time and place",
        "một tình nguyện viên sẽ liên hệ để hẹn giờ và nơi nhận",
        "a volunteer will arrange a time and place",
    ):
        assert not any(promise in e.text for e in get_involved), promise


def test_the_get_involved_pages_other_sections_are_still_synced(get_involved) -> None:
    titles = {e.title for e in get_involved}

    assert {
        "Cash donations",
        "In-kind donations",
        "Give by email",
        "How can I donate money?",
        "How can I volunteer?",
    } <= titles


def test_the_contact_page_is_left_out(contact) -> None:
    assert contact == []
