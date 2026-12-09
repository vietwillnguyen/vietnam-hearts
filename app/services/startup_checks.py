"""Startup checks that each configured credential actually works.

A revoked Gmail app password went unnoticed until a volunteer confirmation
email failed, because startup only checked that GMAIL_APP_PASSWORD was set.
Each check here makes the cheapest call that proves a credential and changes
nothing: an SMTP login with no message, a Supabase settings read, a Google
token request.

What stops startup and what only reports:

- A missing *required* variable stops startup in production
  (``app/config.py::validate_config``). That only changes with a deploy, so
  the new revision never becomes ready, ``gcloud run deploy`` fails in the
  deploy workflow, and the revision already serving keeps serving.
- Everything here only reports. A credential can be revoked, or a secret
  rotated to a malformed Secret Manager version, under a live revision;
  failing startup then would crash every new instance and turn "email is
  broken" into "the whole service is down". So a malformed value or a
  rejected credential is logged at ERROR (Cloud Logging severity ERROR, and
  a Sentry event when SENTRY_DSN is set), naming the variable and the
  remote's reply, and ``/admin/health`` reports it and degrades.
- A remote that could not be reached is "unverified", logged at WARNING:
  a blip at cold start says nothing about the credential.
- Outside production a malformed value is a WARNING and does not degrade
  ``/admin/health``, matching ``validate_config``, which only enforces there.

The live checks run on a background thread, because Cloud Run holds a cold
start's first request until the lifespan finishes. They are on by default only
in production (``STARTUP_LIVE_CHECKS`` overrides), so tests and local dev
never dial out.

No secret value is ever logged or stored: details carry variable names,
status codes and the remote's own error text.
"""

from __future__ import annotations

import json
import os
import smtplib
import threading
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import httpx

from app.utils.env_validation import (
    INVALID,
    OK,
    REJECTED,
    UNVERIFIED,
    WARNING,
    Finding,
    check_env_formats,
)
from app.utils.logging_config import get_logger

logger = get_logger("startup_checks")

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"

# Per-call network timeout, and the cap on the whole live pass. Short enough
# that a hung remote is reported within seconds of an instance starting.
CHECK_TIMEOUT_SECONDS = 10.0
LIVE_CHECKS_DEADLINE_SECONDS = 20.0

_DETAIL_LIMIT = 300

_state_lock = threading.Lock()
_state: dict[str, Any] = {"status": "not_run", "live_checks": False, "checks": []}


def _remote_text(value: Any) -> str:
    """A remote's reply as one bounded line of text."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    # The trailing period is dropped because every caller follows the reply
    # with its own punctuation.
    text = " ".join(str(value).split())
    return text[:_DETAIL_LIMIT].rstrip(".")


def _error_text(error: BaseException) -> str:
    message = _remote_text(error)
    return f"{type(error).__name__}: {message}" if message else type(error).__name__


def check_smtp_login(
    sender: str,
    password: str,
    *,
    host: str = SMTP_HOST,
    port: int = SMTP_PORT,
    timeout: float = CHECK_TIMEOUT_SECONDS,
    smtp_factory: Callable[..., Any] | None = None,
) -> Finding:
    """Connect, STARTTLS and AUTH as the send path does, then quit.

    Never sends a message. ``smtplib.SMTP`` is looked up at call time so a
    test that patches it (tests/conftest.py::forbid_real_smtp) still applies.
    """
    from app.services.email_service import _close_quietly, _smtp_login

    factory = smtp_factory or smtplib.SMTP
    var = "GMAIL_APP_PASSWORD"
    server = None
    try:
        server = factory(host, port, timeout=timeout)
        server.starttls()
        _smtp_login(server, sender, password)
    except smtplib.SMTPResponseException as error:
        reply = f"{error.smtp_code} {_remote_text(error.smtp_error)}"
        if 500 <= error.smtp_code < 600:
            return Finding(
                var=var,
                status=REJECTED,
                check="smtp",
                detail=(
                    f"{host}:{port} refused the EMAIL_SENDER login with "
                    f"GMAIL_APP_PASSWORD, replying {reply}. Every email send fails until "
                    "GMAIL_APP_PASSWORD holds a current app password for the "
                    "EMAIL_SENDER account."
                ),
            )
        return Finding(
            var=var,
            status=UNVERIFIED,
            check="smtp",
            detail=f"{host}:{port} answered with a temporary error: {reply}",
        )
    except (smtplib.SMTPException, OSError) as error:
        return Finding(
            var=var,
            status=UNVERIFIED,
            check="smtp",
            detail=f"could not reach {host}:{port}: {_error_text(error)}",
        )
    finally:
        _close_quietly(server)
    return Finding(
        var=var,
        status=OK,
        check="smtp",
        detail=f"{host}:{port} accepted the EMAIL_SENDER login",
    )


def _error_message(response: httpx.Response) -> str:
    """The error text from a JSON error body, or the raw body, bounded."""
    try:
        body = response.json()
    except ValueError:
        return _remote_text(response.text)
    if isinstance(body, dict):
        parts = [
            str(body[key])
            for key in ("error", "error_description", "message", "msg")
            if body.get(key)
        ]
        if parts:
            return _remote_text(" - ".join(parts))
    return _remote_text(response.text)


def check_supabase_keys(
    url: str,
    publishable_key: str | None,
    secret_key: str | None,
    *,
    http: httpx.Client,
) -> list[Finding]:
    """Read the auth settings once with each key.

    ``GET /auth/v1/settings`` is public apart from the ``apikey`` header, so it
    answers 200 for any key the project recognises and 401 for one it does not,
    with no side effect and no user data in the reply.
    """
    endpoint = url.rstrip("/") + "/auth/v1/settings"
    findings = []
    for var, key in (
        ("SUPABASE_PUBLISHABLE_KEY", publishable_key),
        ("SUPABASE_SECRET_KEY", secret_key),
    ):
        if not key:
            continue
        try:
            response = http.get(endpoint, headers={"apikey": key})
        except httpx.HTTPError as error:
            findings.append(
                Finding(
                    var=var,
                    status=UNVERIFIED,
                    check="supabase",
                    detail=f"could not reach SUPABASE_URL: {_error_text(error)}",
                )
            )
            continue
        if response.status_code == 200:
            status, detail = OK, "the Supabase project accepted the key"
        elif response.status_code in (401, 403):
            status = REJECTED
            detail = (
                f"the Supabase project at SUPABASE_URL refused {var}, answering "
                f"{response.status_code} {_error_message(response)}. Copy the "
                "current key from the Supabase dashboard > Settings > API Keys."
            )
        else:
            status = UNVERIFIED
            detail = (
                f"Supabase answered {response.status_code} {_error_message(response)}"
            )
        findings.append(
            Finding(var=var, status=status, check="supabase", detail=detail)
        )
    return findings


def check_google_oauth_client(
    client_id: str, client_secret: str, *, http: httpx.Client
) -> Finding:
    """Ask Google's token endpoint to redeem a code that cannot be valid.

    Google authenticates the client before looking at the code, so a wrong id
    or secret answers ``invalid_client`` and a correct pair answers
    ``invalid_grant``; nothing is issued either way. No ``redirect_uri`` is
    sent, because Google checks that first and would answer
    ``invalid_request`` whatever the secret.
    """
    var = "GOOGLE_OAUTH_CLIENT_ID/GOOGLE_OAUTH_CLIENT_SECRET"
    try:
        response = http.post(
            GOOGLE_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": "startup-check-not-a-real-code",
                "client_id": client_id,
                "client_secret": client_secret,
            },
        )
    except httpx.HTTPError as error:
        return Finding(
            var=var,
            status=UNVERIFIED,
            check="google_oauth_client",
            detail=f"could not reach Google's token endpoint: {_error_text(error)}",
        )
    message = _error_message(response)
    if response.status_code == 401 or "invalid_client" in message:
        return Finding(
            var=var,
            status=REJECTED,
            check="google_oauth_client",
            detail=(
                f"Google refused the OAuth client: {response.status_code} "
                f"{message}. Check GOOGLE_OAUTH_CLIENT_ID and "
                "GOOGLE_OAUTH_CLIENT_SECRET against Google Cloud Console > "
                "APIs & Services > Credentials."
            ),
        )
    if response.status_code == 400:
        return Finding(
            var=var,
            status=OK,
            check="google_oauth_client",
            detail="Google recognised the OAuth client",
        )
    return Finding(
        var=var,
        status=UNVERIFIED,
        check="google_oauth_client",
        detail=f"Google answered {response.status_code} {message}",
    )


def check_gmail_bot_grant(
    client_id: str, client_secret: str, refresh_token: str, *, http: httpx.Client
) -> Finding:
    """Exchange the inbox bot's refresh token for an access token, then drop it.

    Google does not rotate refresh tokens on use, so this changes nothing.
    """
    var = "GMAIL_OAUTH_REFRESH_TOKEN"
    try:
        response = http.post(
            GOOGLE_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            },
        )
    except httpx.HTTPError as error:
        return Finding(
            var=var,
            status=UNVERIFIED,
            check="gmail_bot_grant",
            detail=f"could not reach Google's token endpoint: {_error_text(error)}",
        )
    if response.status_code == 200:
        return Finding(
            var=var,
            status=OK,
            check="gmail_bot_grant",
            detail="Google accepted the inbox bot's grant",
        )
    message = _error_message(response)
    if response.status_code in (400, 401):
        return Finding(
            var=var,
            status=REJECTED,
            check="gmail_bot_grant",
            detail=(
                f"Google refused the inbox bot's grant: {response.status_code} "
                f"{message}. Re-run the consent flow in docs/GMAIL_BOT_SETUP.md "
                "and update GMAIL_OAUTH_* to match."
            ),
        )
    return Finding(
        var=var,
        status=UNVERIFIED,
        check="gmail_bot_grant",
        detail=f"Google answered {response.status_code} {message}",
    )


def _sheets_credentials():
    from app.services.google_sheets import SCOPES
    from app.utils.google_credentials import get_scoped_credentials

    return get_scoped_credentials(SCOPES)


def _google_request():
    from google.auth.transport.requests import Request

    return Request()


_GOOGLE_UNAVAILABLE_STATUSES = frozenset(
    {"UNAVAILABLE", "INTERNAL", "RESOURCE_EXHAUSTED"}
)


def _google_unavailable_reply(error: BaseException) -> bool:
    """Whether a RefreshError carries an IAM error body saying Google failed."""
    for arg in error.args:
        if not isinstance(arg, str):
            continue
        try:
            body = json.loads(arg)
        except ValueError:
            continue
        detail = body.get("error") if isinstance(body, dict) else None
        if not isinstance(detail, dict):
            continue
        code = detail.get("code")
        if isinstance(code, int) and (code >= 500 or code == 429):
            return True
        if detail.get("status") in _GOOGLE_UNAVAILABLE_STATUSES:
            return True
    return False


def check_service_account(
    expected_email: str | None,
    *,
    credentials_factory: Callable[[], Any] | None = None,
) -> Finding:
    """Mint the Sheets-scoped token the app uses, and check whose it is.

    On Cloud Run this is the self-impersonation in
    ``app/utils/google_credentials.py``, which needs the runtime account to
    hold Token Creator on itself. Spreadsheets are shared with
    SERVICE_ACCOUNT_EMAIL, so running as anyone else is reported too.
    """
    from google.auth.exceptions import GoogleAuthError, TransportError

    var = "SERVICE_ACCOUNT_EMAIL"
    try:
        credentials = (credentials_factory or _sheets_credentials)()
        credentials.refresh(_google_request())
    except GoogleAuthError as error:
        # A retryable RefreshError, one wrapping a TransportError (how
        # google-auth reports a metadata-server blip), or one carrying an IAM
        # 5xx/429 reply is Google failing to answer, not refusing.
        if (
            isinstance(error, TransportError)
            or isinstance(error.__cause__, TransportError)
            or getattr(error, "retryable", False)
            or _google_unavailable_reply(error)
        ):
            return Finding(
                var=var,
                status=UNVERIFIED,
                check="google_service_account",
                detail=f"could not reach Google to mint a token: {_error_text(error)}",
            )
        return Finding(
            var=var,
            status=REJECTED,
            check="google_service_account",
            detail=(
                "could not mint a Google Sheets token for the service "
                f"account: {_error_text(error)}. Every Sheets read and write "
                "fails until this is fixed."
            ),
        )
    actual = getattr(credentials, "service_account_email", None)
    if expected_email and actual and actual.lower() != expected_email.lower():
        return Finding(
            var=var,
            status=INVALID,
            check="google_service_account",
            detail=(
                f"the app authenticates to Google as {actual}, not "
                "SERVICE_ACCOUNT_EMAIL; spreadsheets shared only with "
                "SERVICE_ACCOUNT_EMAIL will answer 403."
            ),
        )
    return Finding(
        var=var,
        status=OK,
        check="google_service_account",
        detail="minted a Google Sheets token",
    )


def _truthy(env: Mapping[str, str | None], var: str) -> bool:
    return (env.get(var) or "").strip().lower() == "true"


def live_checks_enabled(env: Mapping[str, str | None]) -> bool:
    """STARTUP_LIVE_CHECKS when set, otherwise on only in production."""
    explicit = (env.get("STARTUP_LIVE_CHECKS") or "").strip().lower()
    if explicit in ("true", "false"):
        return explicit == "true"
    return env.get("ENVIRONMENT") == "production"


def _planned_checks(
    env: Mapping[str, str | None],
    *,
    http: httpx.Client,
    smtp_factory: Callable[..., Any] | None,
    credentials_factory: Callable[[], Any] | None,
) -> dict[str, Callable[[], list[Finding]]]:
    checks: dict[str, Callable[[], list[Finding]]] = {}

    sender, password = env.get("EMAIL_SENDER"), env.get("GMAIL_APP_PASSWORD")
    if sender and password:
        checks["smtp"] = lambda: [
            check_smtp_login(sender, password, smtp_factory=smtp_factory)
        ]

    url = env.get("SUPABASE_URL")
    publishable, secret = (
        env.get("SUPABASE_PUBLISHABLE_KEY"),
        env.get("SUPABASE_SECRET_KEY"),
    )
    if url and (publishable or secret):
        checks["supabase"] = lambda: check_supabase_keys(
            url, publishable, secret, http=http
        )

    client_id = env.get("GOOGLE_OAUTH_CLIENT_ID")
    client_secret = env.get("GOOGLE_OAUTH_CLIENT_SECRET")
    if client_id and client_secret:
        checks["google_oauth_client"] = lambda: [
            check_google_oauth_client(client_id, client_secret, http=http)
        ]

    bot = (
        env.get("GMAIL_OAUTH_CLIENT_ID"),
        env.get("GMAIL_OAUTH_CLIENT_SECRET"),
        env.get("GMAIL_OAUTH_REFRESH_TOKEN"),
    )
    if _truthy(env, "EMAIL_BOT_ENABLED") and all(bot):
        checks["gmail_bot_grant"] = lambda: [
            check_gmail_bot_grant(*bot, http=http)  # type: ignore[arg-type]
        ]

    # Sheets is the core of the app, so the service account is always checked
    # when live checks are on, whether or not SERVICE_ACCOUNT_EMAIL is set.
    checks["google_service_account"] = lambda: [
        check_service_account(
            env.get("SERVICE_ACCOUNT_EMAIL"), credentials_factory=credentials_factory
        )
    ]
    return checks


def run_live_checks(
    env: Mapping[str, str | None],
    *,
    http: httpx.Client | None = None,
    smtp_factory: Callable[..., Any] | None = None,
    credentials_factory: Callable[[], Any] | None = None,
    deadline: float = LIVE_CHECKS_DEADLINE_SECONDS,
) -> list[Finding]:
    """Run every applicable live check concurrently, bounded by ``deadline``.

    Each check runs on its own daemon thread so a remote that hangs past its
    own timeout is reported as unverified rather than holding the others, and
    never keeps the process alive at shutdown.
    """
    own_http = http is None
    client = http or httpx.Client(timeout=CHECK_TIMEOUT_SECONDS)
    checks = _planned_checks(
        env,
        http=client,
        smtp_factory=smtp_factory,
        credentials_factory=credentials_factory,
    )
    results: dict[str, list[Finding]] = {}

    def run(name: str, check: Callable[[], list[Finding]]) -> None:
        try:
            results[name] = check()
        except Exception as error:
            results[name] = [
                Finding(
                    var=name,
                    status=UNVERIFIED,
                    check=name,
                    detail=f"the check itself failed: {_error_text(error)}",
                )
            ]

    threads = {
        name: threading.Thread(
            target=run, args=(name, check), name=f"startup-check-{name}", daemon=True
        )
        for name, check in checks.items()
    }
    for thread in threads.values():
        thread.start()

    ends_at = threading.Event()
    timer = threading.Timer(deadline, ends_at.set)
    timer.daemon = True
    timer.start()
    for thread in threads.values():
        while thread.is_alive() and not ends_at.is_set():
            thread.join(0.05)
    timer.cancel()

    findings: list[Finding] = []
    for name in checks:
        if name in results:
            findings.extend(results[name])
        else:
            findings.append(
                Finding(
                    var=name,
                    status=UNVERIFIED,
                    check=name,
                    detail=f"did not finish within {deadline:g}s",
                )
            )
    if own_http and not any(t.is_alive() for t in threads.values()):
        client.close()
    return findings


def _log(finding: Finding) -> None:
    if finding.is_problem:
        logger.error("Startup check failed for %s - %s", finding.var, finding.detail)
    elif finding.status == UNVERIFIED:
        logger.warning(
            "Startup check could not verify %s - %s", finding.var, finding.detail
        )
    elif finding.status == WARNING:
        logger.warning("Startup check flagged %s - %s", finding.var, finding.detail)
    else:
        logger.info("Startup check passed for %s - %s", finding.var, finding.detail)


def _record(status: str, live: bool, findings: list[Finding]) -> None:
    with _state_lock:
        _state.update(
            status=status,
            live_checks=live,
            finished_at=datetime.now(UTC).isoformat() if status != "running" else None,
            checks=[
                {
                    "check": f.check,
                    "var": f.var,
                    "status": f.status,
                    "detail": f.detail,
                }
                for f in findings
            ],
        )


def _verdict(findings: list[Finding]) -> str:
    return "problems" if any(f.is_problem for f in findings) else "ok"


def start_startup_checks(
    env: Mapping[str, str | None] | None = None,
    **live_overrides: Any,
) -> threading.Thread | None:
    """Log every format problem now, and start the live checks in background.

    Returns the live-check thread, or None when live checks are off. A
    missing required variable already stopped startup in ``validate_config``;
    every format finding, required variable or not, is reported here.
    ``live_overrides`` are passed to ``run_live_checks`` (tests inject fakes).
    """
    env = dict(os.environ if env is None else env)
    format_findings = check_env_formats(env)
    if env.get("ENVIRONMENT") != "production":
        # Placeholder values are normal in tests and local development, so a
        # malformed one is a warning there rather than a degraded service.
        format_findings = [replace(f, status=WARNING) for f in format_findings]
    for finding in format_findings:
        _log(finding)

    live = live_checks_enabled(env)
    if not live:
        _record(_verdict(format_findings), False, format_findings)
        logger.info(
            "Startup live credential checks skipped (STARTUP_LIVE_CHECKS is off "
            "outside production)"
        )
        return None

    _record("running", True, format_findings)

    def run() -> None:
        live_findings = run_live_checks(env, **live_overrides)
        for finding in live_findings:
            _log(finding)
        findings = format_findings + live_findings
        _record(_verdict(findings), True, findings)
        problems = sum(f.is_problem for f in findings)
        unverified = sum(f.status == UNVERIFIED for f in findings)
        summary = (
            f"Startup credential checks finished: {len(findings)} findings, "
            f"{problems} problem(s), {unverified} unverified"
        )
        (logger.error if problems else logger.info)(summary)

    thread = threading.Thread(target=run, name="startup-checks", daemon=True)
    thread.start()
    return thread


def startup_check_summary() -> dict[str, Any]:
    """The latest startup check results, for /admin/health."""
    with _state_lock:
        return {
            **_state,
            "checks": [dict(c) for c in _state["checks"]],
        }
