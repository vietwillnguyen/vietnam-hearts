"""Format checks on the environment variables the app reads.

Presence alone let values that could never work start the service cleanly and
fail later, on the first request that used them. These checks are cheap and
offline; the credential checks that need the network live in
``app/services/startup_checks.py``.

Standard library only, with no app imports, because ``app/config.py`` calls
it at import time.

Every rule is deliberately loose enough that a value which works in production
passes: a false positive degrades ``/admin/health`` for nothing. Each one
rejects only a value that cannot be right, and no finding ever carries the
value itself - only the variable's name and why it is wrong.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass
from urllib.parse import urlsplit

# A finding's status. "invalid" is a format problem found here; the live
# checks add "rejected" (the remote refused the credential), "unverified" (the
# remote could not be reached, so nothing is known) and "ok". "warning" is a
# format problem outside production, reported but not counted against health,
# the same way presence is only enforced in production.
INVALID = "invalid"
WARNING = "warning"
REJECTED = "rejected"
UNVERIFIED = "unverified"
OK = "ok"


@dataclass(frozen=True)
class Finding:
    """One check's outcome for one variable (or a pair checked together)."""

    var: str
    status: str
    detail: str
    check: str = "format"

    @property
    def is_problem(self) -> bool:
        """True when the value is known to be wrong, not merely unverified."""
        return self.status in (INVALID, REJECTED)


Rule = Callable[[str], str | None]

_EMAIL = re.compile(r"^[^@\s<>\"',]+@[^@\s<>\"',]+\.[^@\s<>\"',]+$")
_GCP_PROJECT_ID = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_GCP_REGION = re.compile(r"^[a-z]+-[a-z]+[0-9]+$")


def _email(value: str) -> str | None:
    if _EMAIL.match(value):
        return None
    return "is not a bare email address (expected name@domain, no display name)"


def _email_list(value: str) -> str | None:
    for item in value.split(","):
        if item != item.strip():
            return (
                "has whitespace around an address; the list is split on ',' "
                "without trimming, so that address never matches"
            )
        if item and not _EMAIL.match(item):
            return "contains an item that is not a bare email address"
    return None


def _http_url(value: str) -> str | None:
    parts = urlsplit(value)
    if parts.scheme in ("http", "https") and parts.hostname:
        return None
    return "is not an http(s) URL with a host"


def _port(value: str) -> str | None:
    if value.isdigit() and 0 < int(value) < 65536:
        return None
    return "is not a TCP port number (1-65535)"


def _boolean(value: str) -> str | None:
    # The app reads these as `== "true"`, so any other spelling silently
    # means false; "yes" or "1" switching a feature off is never intended.
    if value.lower() in ("true", "false"):
        return None
    return "must be 'true' or 'false'; any other value reads as false"


def _digits(value: str) -> str | None:
    return None if value.isdigit() else "must be numeric"


def _google_client_id(value: str) -> str | None:
    if value.endswith(".apps.googleusercontent.com"):
        return None
    return "is not a Google OAuth client id (expected *.apps.googleusercontent.com)"


def _gmail_app_password(value: str) -> str | None:
    # Google shows app passwords as four groups of four letters; Gmail accepts
    # them with or without the spaces.
    if re.fullmatch(r"[A-Za-z]{16}", value.replace(" ", "")):
        return None
    return (
        "is not a Google app password (16 letters); a regular account password "
        "is refused by Gmail's SMTP"
    )


def _gcp_project_id(value: str) -> str | None:
    if _GCP_PROJECT_ID.match(value):
        return None
    return "is not a GCP project id (6-30 lowercase letters, digits, hyphens)"


def _gcp_region(value: str) -> str | None:
    return None if _GCP_REGION.match(value) else "is not a GCP region name"


def _jwt_role(value: str) -> str | None:
    """The ``role`` claim of a legacy Supabase key, or None if not a JWT.

    Decoded without verifying the signature: this only asks which kind of key
    was pasted, never whether it is genuine - the live check does that.
    """
    parts = value.split(".")
    if len(parts) != 3:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (binascii.Error, ValueError):
        return None
    role = claims.get("role") if isinstance(claims, dict) else None
    return role if isinstance(role, str) else None


def _supabase_key(*, own: str, own_role: str, other: str, other_role: str) -> Rule:
    def rule(value: str) -> str | None:
        if value.startswith(f"sb_{own}_"):
            return None
        if value.startswith(f"sb_{other}_"):
            return f"holds a Supabase {other} key, not a {own} key"
        role = _jwt_role(value)
        if role == own_role:
            return None
        if role == other_role:
            return f"holds a legacy Supabase {other} key, not a {own} key"
        return f"is not a Supabase {own} key (expected sb_{own}_... or a legacy JWT)"

    return rule


FORMAT_RULES: dict[str, Rule] = {
    "EMAIL_SENDER": _email,
    "SERVICE_ACCOUNT_EMAIL": _email,
    "ADMIN_EMAILS": _email_list,
    "GMAIL_APP_PASSWORD": _gmail_app_password,
    "GOOGLE_OAUTH_CLIENT_ID": _google_client_id,
    "GMAIL_OAUTH_CLIENT_ID": _google_client_id,
    "SUPABASE_URL": _http_url,
    "SUPABASE_JWKS_URL": _http_url,
    "SUPABASE_PUBLISHABLE_KEY": _supabase_key(
        own="publishable", own_role="anon", other="secret", other_role="service_role"
    ),
    "SUPABASE_SECRET_KEY": _supabase_key(
        own="secret", own_role="service_role", other="publishable", other_role="anon"
    ),
    "API_URL": _http_url,
    "DISCORD_WEBHOOK_URL": _http_url,
    "SENTRY_DSN": _http_url,
    "PORT": _port,
    "GCP_PROJECT_ID": _gcp_project_id,
    "CLOUD_SCHEDULER_LOCATION": _gcp_region,
    "FACEBOOK_APP_ID": _digits,
    "EMAIL_BOT_ENABLED": _boolean,
    "STARTUP_LIVE_CHECKS": _boolean,
}

# Credentials and tokens with no format of their own worth checking, which can
# still carry the copy-paste damage checked for every variable.
_OPAQUE = (
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "GMAIL_OAUTH_CLIENT_SECRET",
    "GMAIL_OAUTH_REFRESH_TOKEN",
    "FACEBOOK_ACCESS_TOKEN",
    "FACEBOOK_APP_SECRET",
    "FACEBOOK_VERIFY_TOKEN",
    "TYPESAFE_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "DATABASE_URL",
)

CHECKED_VARS = (*FORMAT_RULES, *_OPAQUE)


def strip_surrounding_whitespace(env: MutableMapping[str, str]) -> None:
    """Strip whitespace around every checked variable's value, in place.

    A secret rotated with ``echo`` into Secret Manager, or pasted in a
    console, keeps its trailing newline, and Cloud Run resolves the new
    version when each instance starts, with no deploy. Whitespace is never
    part of any of these values, so it is removed rather than reported.
    """
    for var in CHECKED_VARS:
        value = env.get(var)
        if value and value != value.strip():
            env[var] = value.strip()


def _quoted(value: str) -> bool:
    return len(value) >= 2 and value[0] == value[-1] and value[0] in "'\""


def check_env_formats(env: Mapping[str, str | None]) -> list[Finding]:
    """Return a finding for every set variable whose value is malformed.

    Unset and blank variables are skipped: whether a variable must be present
    is the presence check's question, not this one's. Surrounding whitespace
    is expected to be stripped already (``strip_surrounding_whitespace``).
    """
    findings = []
    for var in CHECKED_VARS:
        value = env.get(var)
        if not value:
            continue
        if _quoted(value):
            reason = "has surrounding quotes, which become part of the value"
        else:
            rule = FORMAT_RULES.get(var)
            reason = rule(value) if rule else None
        if reason:
            findings.append(Finding(var=var, status=INVALID, detail=f"{var} {reason}"))
    return findings
