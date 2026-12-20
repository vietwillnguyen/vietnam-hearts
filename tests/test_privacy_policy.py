"""Tests for the public privacy policy page.

This page's URL goes on the Google OAuth consent screen for the volunteer
inbox, so two properties are load-bearing rather than cosmetic: Google's
reviewer fetches it unauthenticated, and Google requires the Limited Use
sentence to appear verbatim. Both are asserted here so a refactor that puts
the page behind auth, or an edit that paraphrases the disclosure, fails.
"""

import html

from fastapi.testclient import TestClient

from app.main import app
from app.routers.public import CONTACT_EMAIL, LIMITED_USE_DISCLOSURE

client = TestClient(app)


def test_privacy_page_is_reachable_without_authentication():
    response = client.get("/privacy")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_privacy_page_carries_the_limited_use_disclosure_verbatim():
    # Unescaped, because Jinja renders the apostrophe in "Hearts'" as &#39; and
    # what Google requires is the sentence a reader sees, not the source bytes.
    body = html.unescape(client.get("/privacy").text)

    assert LIMITED_USE_DISCLOSURE in body
    assert (
        "Vietnam Hearts' use and transfer of information received from Google "
        "APIs will adhere to the Google API Services User Data Policy, "
        "including the Limited Use requirements" in body
    )
    assert "https://developers.google.com/terms/api-services-user-data-policy" in body


def test_privacy_page_carries_the_contact_address():
    body = client.get("/privacy").text

    assert CONTACT_EMAIL == "vietnam.hearts.volunteering@gmail.com"
    assert CONTACT_EMAIL in body


def test_privacy_page_names_the_services_that_receive_mail_content():
    """The consent screen is for Gmail access, so the inbox section is required."""
    body = client.get("/privacy").text

    assert "Volunteer inbox assistant" in body
    for service in ("Google Gemini", "LiteLLM", "Jev"):
        assert service in body, f"{service} is not disclosed on the privacy page"


def test_home_page_links_to_the_privacy_policy():
    response = client.get("/")

    assert response.status_code == 200
    assert 'href="/privacy"' in response.text
    assert "Privacy Policy" in response.text


def _section(body: str, anchor: str) -> str:
    """The policy section whose heading carries id=anchor, whitespace collapsed.

    Collapsed because the template wraps prose, so a name such as "Amazon Web
    Services" can straddle a line break in the source.
    """
    start = body.index(f'id="{anchor}"')
    end = body.find("<h2", start)
    return " ".join((body[start:] if end == -1 else body[start:end]).split())


def test_privacy_page_covers_the_chat_assistant_alongside_limited_use():
    """Meta's app review needs the chat assistant covered on this same URL.

    One page serves both Google's OAuth review and Meta's Messenger and
    Instagram review, so adding the chat coverage must not disturb the
    Limited Use sentence Google requires verbatim.
    """
    body = html.unescape(client.get("/privacy").text)

    assert LIMITED_USE_DISCLOSURE in body

    chat = _section(body, "chat-assistant")
    for channel in ("Messenger", "Instagram", "website"):
        assert channel in chat, f"{channel} is not covered by the chat section"
    assert "OpenRouter" in chat
    assert "volunteer" in chat.lower()
    assert "indefinitely" in chat


def test_privacy_page_names_vietnam_hearts_as_volunteer_run_not_a_nonprofit():
    body = client.get("/privacy").text

    assert "volunteer-run initiative" in body
    assert "nonprofit" not in body.replace("not a registered nonprofit", "")


def test_privacy_page_gives_a_deletion_path_meta_can_link_to():
    """Meta asks for the address of the deletion instructions themselves."""
    body = html.unescape(client.get("/privacy").text)

    deletion = _section(body, "delete-your-data")
    assert CONTACT_EMAIL in deletion
    assert "Please delete my data" in deletion
    assert "Meta" in deletion


def test_privacy_page_lists_the_chat_assistant_services_as_recipients():
    body = html.unescape(client.get("/privacy").text)

    sharing = _section(body, "sharing")
    start = sharing.index("Service providers that run the Chat Assistant")
    chat_providers = sharing[start : sharing.index("</li>", start)]
    for service in (
        "Google",
        "Gemini API",
        "OpenRouter",
        "Resend",
        "Chatwoot",
        "Amazon Web Services",
        "Cloudflare",
        "Meta",
    ):
        assert service in chat_providers, f"{service} is not listed as a chat recipient"


def test_privacy_page_names_google_as_the_chat_assistants_first_ai_recipient():
    """The chat assistant calls Google's Gemini API first and OpenRouter only on fallback.

    So Google receives every conversation directly and must be named as a
    recipient in its own right, ahead of OpenRouter, not only as the model behind it.
    """
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    google = chat.index("goes first to <strong>Google</strong>")
    openrouter = chat.index("<strong>OpenRouter</strong>")
    assert google < openrouter
    assert "https://policies.google.com/privacy" in chat


def test_privacy_page_says_what_googles_free_tier_does_with_chat_text():
    """On Google's free tier Google may use the text and its reviewers may read it.

    The live assistant runs on that tier, so the page must say so, and a flat
    promise that chat messages are never used to train AI would contradict it.
    """
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "free tier of the Gemini API" in chat
    assert "improve and develop its products and services" in chat
    assert "human reviewers working for Google may read it" in chat
    assert "https://ai.google.dev/gemini-api/terms" in chat
    assert "we do not use them to train AI models." not in chat


def test_privacy_page_names_resend_for_the_handoff_emails():
    """Chatwoot's assignment email carries the conversation's latest messages through Resend."""
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "<strong>Resend</strong>" in chat
    assert "latest messages" in chat
