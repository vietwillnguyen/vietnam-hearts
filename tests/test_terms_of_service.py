"""Tests for the public Terms of Service page.

Meta's app settings for the Messenger and Instagram chat assistant need a
Terms of Service URL that its reviewer can fetch with no account, so the page
must answer unauthenticated. The rest pins what the captain asked the page to
say: who runs the service, that chat answers are automated and may be wrong,
and where to write.
"""

import html

from fastapi.testclient import TestClient

from app.main import app
from app.routers.public import CONTACT_EMAIL

client = TestClient(app)


def _body() -> str:
    """The rendered page, unescaped and with whitespace collapsed.

    Collapsed because the template wraps prose, so a phrase can straddle a
    line break in the source.
    """
    return " ".join(html.unescape(client.get("/terms").text).split())


def test_terms_page_is_reachable_without_authentication():
    response = client.get("/terms")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_terms_page_names_vietnam_hearts_as_volunteer_run_not_a_nonprofit():
    body = _body()

    assert "volunteer-run initiative" in body
    assert "nonprofit" not in body.replace("not a registered nonprofit", "")


def test_terms_page_says_chat_answers_are_automated_and_may_be_wrong():
    body = _body()

    for channel in ("Messenger", "Instagram"):
        assert channel in body, f"{channel} is not covered by the terms"
    assert "automated" in body
    assert "may be incomplete or wrong" in body
    assert "not professional, legal, medical or financial advice" in body


def test_terms_page_points_to_the_privacy_policy_and_contact_address():
    body = client.get("/terms").text

    assert 'href="/privacy"' in body
    assert 'href="/privacy#delete-your-data"' in body
    assert f'href="mailto:{CONTACT_EMAIL}"' in body


def test_terms_page_shows_when_it_last_changed():
    from app.routers.public import TERMS_OF_SERVICE_LAST_UPDATED

    assert f"Last updated: {TERMS_OF_SERVICE_LAST_UPDATED}" in _body()


def test_site_footer_links_to_the_terms_next_to_the_privacy_policy():
    body = client.get("/privacy").text

    assert 'href="/terms"' in body
    assert "Terms of Service" in body


def test_home_page_links_to_the_terms():
    body = client.get("/").text

    assert 'href="/terms"' in body
    assert "Terms of Service" in body
