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
    """The consent screen is for Gmail access, so the inbox section is required.

    The section's first half covers the Portal's own Gmail bot, and must name
    each service that bot sends mail content to.
    """
    inbox = _section(html.unescape(client.get("/privacy").text), "volunteer-inbox")

    assert "Volunteer inbox assistant" in inbox
    portal = inbox[: inbox.index("Through our message system")]
    for service in ("Google Gemini", "LiteLLM", "Jev", "Discord"):
        assert service in portal, (
            f"{service} is not disclosed for the Portal's inbox bot"
        )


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

    One page serves both Google's OAuth review and Meta's Messenger,
    Instagram and WhatsApp review, so adding the chat coverage must not disturb the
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
        "Gemini",
        "OpenRouter",
        "Resend",
        "Chatwoot",
        "Amazon Web Services",
        "Cloudflare",
        "Meta",
    ):
        assert service in chat_providers, f"{service} is not listed as a chat recipient"


def test_privacy_page_says_chat_text_reaches_gemini_only_through_openrouter():
    """The chat assistant's one model route is OpenRouter, which passes the text to Gemini.

    The same assistant drafts replies to mail read from the volunteer Gmail
    inbox, so it does not call Google's Gemini API directly. The page must not
    describe Google as a first route, and names Google as the provider
    OpenRouter uses, with both privacy policies.
    """
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "Gemini AI model through <strong>OpenRouter</strong>" in chat
    assert "goes first to <strong>Google</strong>" not in chat
    assert "that is <strong>Google</strong> itself" in chat
    assert "https://openrouter.ai/privacy" in chat
    assert "https://policies.google.com/privacy" in chat


def test_privacy_page_says_chat_text_reaches_googles_paid_service_not_its_free_tier():
    """OpenRouter may send the text only to providers that keep nothing and do not train.

    For Gemini those are Google's paid Google Cloud endpoints, so the page says
    the text does not reach Google's free tier, and must not say Google may use
    it to improve its products or have its reviewers read it.
    """
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "paid Google Cloud service, not Google's free tier" in chat
    assert "improve and develop its products and services" not in chat
    assert "human reviewers working for Google may read it" not in chat


def test_privacy_page_names_resend_for_the_handoff_emails():
    """Chatwoot's assignment email carries the conversation's latest messages through Resend."""
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "<strong>Resend</strong>" in chat
    assert "latest messages" in chat


def _message_system_part(body: str) -> str:
    """The half of the volunteer inbox section about our message system."""
    inbox = _section(body, "volunteer-inbox")
    return inbox[inbox.index("Through our message system") :]


def test_privacy_page_names_who_receives_inbox_mail_through_the_message_system():
    """Chatwoot also reads the volunteer inbox, and the Chat Assistant drafts replies there.

    So mail sent to the inbox reaches every service the message system uses,
    and the inbox section must name each one itself: someone who emails us
    reads the section about email, not the one about chat.
    """
    message_system = _message_system_part(html.unescape(client.get("/privacy").text))

    for recipient in (
        "Chatwoot",
        "<strong>Amazon Web Services</strong>",
        "<strong>OpenRouter</strong> to Google's Gemini model",
        "Google's Gmail",
        "<strong>Resend</strong>",
        "<strong>Cloudflare</strong>",
    ):
        assert recipient in message_system, f"{recipient} is not named for inbox mail"


def test_privacy_page_says_inbox_mail_reaches_googles_paid_service_not_its_free_tier():
    """The message system reads the volunteer Gmail inbox through a restricted Google scope.

    Google's Limited Use rules forbid passing that mail to a model whose
    provider may train on it, as Google's free tier does, so the message
    system's model calls go only through OpenRouter to Google's paid service.
    The inbox section has to say so for email as the chat section does for chat.
    """
    message_system = _message_system_part(html.unescape(client.get("/privacy").text))

    assert "paid Google Cloud service and not its free tier" in message_system
    assert "improve and develop its products and services" not in message_system
    assert "human reviewers working for Google may read it" not in message_system


def test_privacy_page_lists_the_message_systems_inbox_providers_as_recipients():
    body = html.unescape(client.get("/privacy").text)

    sharing = _section(body, "sharing")
    start = sharing.index(
        "Service providers that handle volunteer inbox email in our message system"
    )
    inbox_providers = sharing[start : sharing.index("</li>", start)]
    for service in (
        "Google",
        "Gmail",
        "Gemini",
        "paid Google Cloud service",
        "OpenRouter",
        "Amazon Web Services",
        "Chatwoot",
        "Cloudflare",
        "Resend",
    ):
        assert service in inbox_providers, (
            f"{service} is not listed as an inbox mail recipient"
        )


def test_privacy_page_says_what_google_does_with_screened_applications():
    """Screening sends applications to Gemini, so the page must say what Google does with them.

    The Portal's own Gemini key is in a Google Cloud project with no billing
    account, which Google's terms make the free tier: Google may use what is
    sent to improve its products, and its reviewers may read it.
    """
    screening = _section(
        html.unescape(client.get("/privacy").text), "application-screening"
    )

    assert "<strong>Google</strong> through Google's Gemini API" in screening
    assert "free tier of that API" in screening
    assert "improve and develop its products and services" in screening
    assert "human reviewers working for Google may read them" in screening
    assert "https://ai.google.dev/gemini-api/terms" in screening


def test_privacy_page_says_what_google_does_with_mail_the_portal_sends_to_gemini():
    """The Portal's inbox bot reaches Gemini on the same free-tier key as screening.

    So its half of the inbox section must say what Google may do with that mail,
    and a flat promise that the mail is never used to train AI would contradict it.
    """
    inbox = _section(html.unescape(client.get("/privacy").text), "volunteer-inbox")
    portal = inbox[: inbox.index("Through our message system")]

    assert "free tier of the Gemini API" in portal
    assert "improve and develop its products and services" in portal
    assert "human reviewers working for Google may read them" in portal
    assert "we do not use it to train AI models." not in portal


def test_privacy_page_lists_the_portals_gemini_use_as_free_tier():
    body = html.unescape(client.get("/privacy").text)

    sharing = _section(body, "sharing")
    start = sharing.index("Service providers that host or support the Portal")
    portal_providers = sharing[start : sharing.index("</li>", start)]
    assert "Google Gemini, which screens volunteer applications" in portal_providers
    assert "free tier" in portal_providers


def test_privacy_page_says_what_whatsapp_passes_to_us():
    """A WhatsApp-only Meta app links this page as its privacy policy.

    Meta passes the sender's phone number and profile name with every
    WhatsApp message, so the chat section must say so and must not keep
    claiming that no phone number is collected.
    """
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert (
        "<strong>on WhatsApp:</strong> your phone number and your WhatsApp profile"
        in chat
    )
    assert "messages, and any photos, voice notes, stickers or files" in chat
    assert "On WhatsApp we receive your phone number" in chat


def test_privacy_page_routes_whatsapp_text_through_chatwoot_and_the_model_provider():
    """WhatsApp conversations use the same stores and the same one model route as chat."""
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "phone number (on WhatsApp)" in chat
    assert "<strong>Chatwoot</strong>" in chat
    assert "Gemini AI model through <strong>OpenRouter</strong>" in chat
    assert "paid Google Cloud service, not Google's free tier" in chat


def test_privacy_page_says_meta_keeps_its_own_copy_of_whatsapp_messages():
    chat = _section(html.unescape(client.get("/privacy").text), "chat-assistant")

    assert "Messenger, Instagram and WhatsApp also keep their own copy" in chat
    assert "https://www.facebook.com/privacy/policy/" in chat
    assert "https://www.whatsapp.com/legal/privacy-policy" in chat
    assert "https://www.whatsapp.com/legal/business-terms/" in chat

    sharing = _section(html.unescape(client.get("/privacy").text), "sharing")
    assert "Messenger, Instagram and WhatsApp." in sharing


def test_privacy_page_tells_whatsapp_users_how_to_ask_for_deletion():
    """Meta wants the deletion instructions to work for the channel the app serves."""
    deletion = _section(html.unescape(client.get("/privacy").text), "delete-your-data")

    assert "on WhatsApp" in deletion
    assert "WhatsApp phone number" in deletion
    assert "keeps in Messenger, Instagram or WhatsApp" in deletion
