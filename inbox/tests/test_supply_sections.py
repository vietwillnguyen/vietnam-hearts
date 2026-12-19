"""The Get Involved page's supply sections stay out of the knowledge.

On the owner's decision of 2026-12-17 an answer promises no contact, and the
pinned inbox-core's eval judge fails any reply that does. The page's two
supply sections say a volunteer will contact the giver, in English and
Vietnamese, and a Vietnamese supplies reply kept copying that line from the
whole knowledge, so client.toml leaves them out and vh-donate-supplies states
the rest. The fixture is the page as the sync read it on 2026-12-19.
"""

from pathlib import Path

import pytest
from inbox_core.config import load_config
from inbox_core.knowledge.sync import Document, document_entries

INBOX = Path(__file__).resolve().parents[1]
PAGE = INBOX / "tests" / "fixtures" / "get-involved.md"
URL = "https://vietnamhearts.org/get-involved/"


@pytest.fixture(scope="module")
def entries():
    site = next(
        s for s in load_config(INBOX / "client.toml").knowledge.sources if s.id == "site"
    )
    page = Document(
        key=URL,
        title="Donate or Give Supplies in Ho Chi Minh City | Vietnam Hearts",
        markdown=PAGE.read_text(encoding="utf-8"),
        url=URL,
    )
    synced, _ = document_entries(site, page)
    return synced


def test_the_supply_sections_are_left_out(entries) -> None:
    titles = {e.title for e in entries}

    assert "Offer supplies or an event" not in titles
    assert "Can I give food or supplies instead of money?" not in titles
    for promise in (
        "a volunteer will contact you to arrange a time and place",
        "một tình nguyện viên sẽ liên hệ để hẹn giờ và nơi nhận",
        "a volunteer will arrange a time and place",
    ):
        assert not any(promise in e.text for e in entries), promise


def test_the_pages_other_sections_are_still_synced(entries) -> None:
    titles = {e.title for e in entries}

    assert {
        "Cash donations",
        "In-kind donations",
        "Give by email",
        "How can I donate money?",
        "How can I volunteer?",
    } <= titles
