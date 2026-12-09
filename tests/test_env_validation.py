"""Format checks on environment variables, and the production startup gate.

The app only checked that required variables were present, so a value that
could never work - a mistyped address, a Supabase secret key pasted into the
publishable slot, an app password with a trailing newline - started cleanly
and failed later, on the first request that used it.
"""

import base64
import io
import json

import pytest

from app import config
from app.utils.env_validation import check_env_formats, strip_surrounding_whitespace

VALID_ENV = {
    "EMAIL_SENDER": "sender@example.org",
    "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop",
    "GOOGLE_OAUTH_CLIENT_ID": "1234-abc.apps.googleusercontent.com",
    "GOOGLE_OAUTH_CLIENT_SECRET": "GOCSPX-not-a-real-secret",
    "SERVICE_ACCOUNT_EMAIL": "runner@project-id.iam.gserviceaccount.com",
    "SUPABASE_URL": "https://abcdefgh.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_abc123",
    "SUPABASE_SECRET_KEY": "sb_secret_xxxxxxxx",
}


def _jwt(payload: dict) -> str:
    def part(data: dict) -> str:
        raw = json.dumps(data).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    return f"{part({'alg': 'HS256'})}.{part(payload)}.c2lnbmF0dXJl"


def problems(env: dict) -> dict[str, str]:
    return {f.var: f.detail for f in check_env_formats(env)}


def test_a_valid_production_environment_has_no_problems():
    assert problems(VALID_ENV) == {}


def test_unset_and_blank_variables_are_not_format_problems():
    # Presence is a separate check, so an optional variable left blank in
    # .env.template must not read as malformed.
    assert problems({"EMAIL_SENDER": "", "DISCORD_WEBHOOK_URL": None}) == {}


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("EMAIL_SENDER", "Vietnam Hearts <sender@example.org>"),
        ("EMAIL_SENDER", "sender"),
        ("SERVICE_ACCOUNT_EMAIL", "runner@"),
        ("GMAIL_APP_PASSWORD", "my-regular-password"),
        ("GMAIL_APP_PASSWORD", "abcd efgh ijkl"),
        ("GOOGLE_OAUTH_CLIENT_ID", "1234-abc"),
        ("GMAIL_OAUTH_CLIENT_ID", "1234-abc.example.com"),
        ("SUPABASE_URL", "abcdefgh.supabase.co"),
        ("SUPABASE_URL", "https://"),
        ("SUPABASE_JWKS_URL", "ftp://abcdefgh.supabase.co/jwks"),
        ("API_URL", "localhost:8080"),
        ("DISCORD_WEBHOOK_URL", "discord.com/api/webhooks/1"),
        ("SENTRY_DSN", "not a dsn"),
        ("PORT", "eighty"),
        ("PORT", "70000"),
        ("GCP_PROJECT_ID", "Refined_Vector"),
        ("CLOUD_SCHEDULER_LOCATION", "Asia Southeast"),
        ("FACEBOOK_APP_ID", "app-123"),
        ("EMAIL_BOT_ENABLED", "yes"),
        ("STARTUP_LIVE_CHECKS", "on"),
    ],
)
def test_a_malformed_value_is_reported_by_name(var, value):
    assert var in problems({var: value})


@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("SUPABASE_SECRET_KEY", '"sb_secret_xxxxxxxx"'),
        ("GOOGLE_OAUTH_CLIENT_SECRET", "'GOCSPX-abc'"),
    ],
)
def test_surrounding_quotes_are_reported(var, value):
    # Quotes kept from a .env line look right in a console, and every login
    # with the value fails.
    assert "quotes" in problems({var: value})[var]


def test_surrounding_whitespace_is_stripped_rather_than_reported():
    # `echo` without -n into a new Secret Manager version leaves a trailing
    # newline; whitespace is never part of these values, so it is removed.
    env = {
        "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop\n",
        "EMAIL_SENDER": " sender@example.org",
        "GOOGLE_OAUTH_CLIENT_SECRET": "GOCSPX-abc\r\n",
        "UNCHECKED_VARIABLE": " left alone ",
    }

    strip_surrounding_whitespace(env)

    assert env == {
        "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop",
        "EMAIL_SENDER": "sender@example.org",
        "GOOGLE_OAUTH_CLIENT_SECRET": "GOCSPX-abc",
        "UNCHECKED_VARIABLE": " left alone ",
    }
    assert problems(env) == {}


def test_a_secret_key_in_the_publishable_slot_is_reported():
    # The publishable key is meant to be shareable, so a secret key here is a
    # leak waiting to happen as well as a misconfiguration.
    detail = problems({"SUPABASE_PUBLISHABLE_KEY": "sb_secret_xxxxxxxx"})
    assert "secret key" in detail["SUPABASE_PUBLISHABLE_KEY"]


def test_a_publishable_key_in_the_secret_slot_is_reported():
    detail = problems({"SUPABASE_SECRET_KEY": "sb_publishable_abc123"})
    assert "publishable key" in detail["SUPABASE_SECRET_KEY"]


def test_legacy_jwt_keys_are_accepted_in_the_matching_slot():
    env = {
        "SUPABASE_PUBLISHABLE_KEY": _jwt({"role": "anon"}),
        "SUPABASE_SECRET_KEY": _jwt({"role": "service_role"}),
    }
    assert problems(env) == {}


def test_legacy_jwt_keys_in_the_wrong_slot_are_reported():
    env = {
        "SUPABASE_PUBLISHABLE_KEY": _jwt({"role": "service_role"}),
        "SUPABASE_SECRET_KEY": _jwt({"role": "anon"}),
    }
    assert set(problems(env)) == {"SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY"}


def test_an_unrecognised_supabase_key_is_reported():
    assert "SUPABASE_SECRET_KEY" in problems({"SUPABASE_SECRET_KEY": "fake-secret"})


def test_admin_emails_items_must_be_bare_addresses():
    # auth_service compares with `email in ADMIN_EMAILS` and the list is split
    # on "," without stripping, so "a@x.org, b@x.org" never matches b.
    assert "ADMIN_EMAILS" in problems({"ADMIN_EMAILS": "a@x.org, b@x.org"})
    assert problems({"ADMIN_EMAILS": "a@x.org,b@x.org"}) == {}


def test_no_detail_ever_contains_the_value():
    secret = "sb_publishable_TOPSECRETVALUE"
    env = {
        "SUPABASE_SECRET_KEY": secret,
        "GMAIL_APP_PASSWORD": "TOPSECRETVALUE!!",
        "EMAIL_SENDER": "TOPSECRETVALUE",
    }
    for finding in check_env_formats(env):
        assert "TOPSECRETVALUE" not in finding.detail


class TestProductionStartupGate:
    @pytest.fixture
    def production(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        for var, value in VALID_ENV.items():
            monkeypatch.setenv(var, value)
        return monkeypatch

    def test_a_valid_environment_starts(self, production):
        config.validate_config()

    def test_a_malformed_required_variable_does_not_stop_startup(self, production):
        # A secret rotated to a bad Secret Manager version reaches every new
        # instance of the serving revision with no deploy, so failing here
        # would take the whole service down; the lifespan reports it instead.
        production.setenv("GMAIL_APP_PASSWORD", "not-an-app-password")

        config.validate_config()

    def test_a_malformed_optional_variable_does_not_stop_startup(self, production):
        # An optional feature misconfigured must not take the whole service
        # down; the lifespan logs it as an error instead.
        production.setenv("DISCORD_WEBHOOK_URL", "discord.com/api/webhooks/1")

        config.validate_config()

    def test_a_missing_required_variable_still_stops_startup(self, production):
        production.delenv("GMAIL_APP_PASSWORD")

        with pytest.raises(ValueError, match="Missing required.*GMAIL_APP_PASSWORD"):
            config.validate_config()

    def test_outside_production_nothing_stops_startup(self, production):
        production.setenv("ENVIRONMENT", "development")
        production.setenv("EMAIL_SENDER", "sender")

        config.validate_config()


# Optional variables the template documents as commented-out examples, so
# loading it leaves them unset and their defaults apply.
COMMENTED_TEMPLATE_VARS = {"STARTUP_LIVE_CHECKS"}


def test_the_env_template_documents_every_checked_variable():
    # .env.template is where an operator learns a variable exists and what
    # format it takes, so a variable the startup checks judge must be in it.
    from dotenv import dotenv_values

    from app.utils.env_validation import CHECKED_VARS

    template = (config.PROJECT_ROOT / ".env.template").read_text()
    documented = set(dotenv_values(stream=io.StringIO(template)))

    expected = set(CHECKED_VARS) | set(config.REQUIRED_ENV_VARS)
    assert expected - documented - COMMENTED_TEMPLATE_VARS == set()
