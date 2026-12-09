"""Live credential checks at startup.

A revoked Gmail app password went unnoticed until a volunteer's confirmation
email failed: Gmail answered 535 "Username and Password not accepted" and the
app only ever checked that GMAIL_APP_PASSWORD was set. These checks log in
(or make an equivalent read-only call) once per instance start, so a dead
credential is reported by name the moment an instance comes up.

Every remote is faked here; nothing in this file touches the network.
"""

import json
import smtplib
import threading
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from google.auth.exceptions import (
    DefaultCredentialsError,
    RefreshError,
    TransportError,
)

from app.services import startup_checks
from app.services.startup_checks import (
    check_gmail_bot_grant,
    check_google_oauth_client,
    check_service_account,
    check_smtp_login,
    check_supabase_keys,
    live_checks_enabled,
    run_live_checks,
    start_startup_checks,
    startup_check_summary,
)
from app.utils.env_validation import INVALID, OK, REJECTED, UNVERIFIED, WARNING
from tests.fixtures.logs import attached_caplog

PASSWORD = "abcdefghijklmnop"
SENDER = "sender@example.org"


class FakeSMTP:
    """Scripted stand-in for smtplib.SMTP, shaped like Gmail.

    Like Gmail it offers AUTH PLAIN and LOGIN, answers a bad password on the
    first mechanism tried and then hangs up, so ``login()``'s fallback to the
    next mechanism sees "Connection unexpectedly closed" instead of the 535.
    """

    instances: list["FakeSMTP"] = []
    connect_error: BaseException | None = None
    login_error: BaseException | None = None

    def __init__(self, host, port, timeout=None):
        if FakeSMTP.connect_error:
            raise FakeSMTP.connect_error
        self.host, self.port, self.timeout = host, port, timeout
        self.calls: list[str] = []
        self.esmtp_features: dict[str, str] = {}
        self.user = self.password = None
        self.refused_once = False
        FakeSMTP.instances.append(self)

    def ehlo_or_helo_if_needed(self):
        self.esmtp_features = {"auth": " LOGIN PLAIN XOAUTH2"}

    def starttls(self):
        self.calls.append("starttls")

    def auth_plain(self, challenge=None):  # pragma: no cover - never encoded
        return ""

    def auth(self, mechanism, authobject, *, initial_response_ok=True):
        self.calls.append(f"auth {mechanism}")
        if self.refused_once:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
        if FakeSMTP.login_error:
            self.refused_once = True
            raise FakeSMTP.login_error
        return (235, b"2.7.0 Accepted")

    def login(self, user, password):
        # smtplib's own login(): try each offered mechanism in turn.
        self.ehlo_or_helo_if_needed()
        last = None
        for mechanism in ("PLAIN", "LOGIN"):
            try:
                return self.auth(mechanism, None)
            except smtplib.SMTPAuthenticationError as error:
                last = error
        raise last

    def sendmail(self, *args, **kwargs):  # pragma: no cover - must never run
        self.calls.append("sendmail")

    def send_message(self, *args, **kwargs):  # pragma: no cover - must never run
        self.calls.append("send_message")

    def quit(self):
        self.calls.append("quit")

    def close(self):
        self.calls.append("close")


@pytest.fixture
def fake_smtp():
    FakeSMTP.instances = []
    FakeSMTP.connect_error = None
    FakeSMTP.login_error = None
    yield FakeSMTP


class TestSmtpLogin:
    def test_a_working_password_logs_in_and_sends_nothing(self, fake_smtp):
        finding = check_smtp_login(SENDER, PASSWORD, smtp_factory=fake_smtp)

        assert finding.status == OK
        (server,) = fake_smtp.instances
        assert (server.host, server.port) == ("smtp.gmail.com", 587)
        assert server.timeout and server.timeout <= 15
        assert server.calls == ["starttls", "auth PLAIN", "quit"]

    def test_a_revoked_password_is_rejected_with_gmails_reply(self, fake_smtp):
        fake_smtp.login_error = smtplib.SMTPAuthenticationError(
            535,
            b"5.7.8 Username and Password not accepted. For more information, "
            b"go to\n5.7.8  https://support.google.com/mail/?p=BadCredentials",
        )

        finding = check_smtp_login(SENDER, PASSWORD, smtp_factory=fake_smtp)

        assert finding.status == REJECTED
        assert finding.var == "GMAIL_APP_PASSWORD"
        assert "535" in finding.detail
        assert "Username and Password not accepted" in finding.detail
        assert "EMAIL_SENDER" in finding.detail
        assert PASSWORD not in finding.detail
        assert fake_smtp.instances[0].calls[-1] in ("quit", "close")

    def test_gmails_hang_up_after_535_does_not_hide_the_535(self, fake_smtp):
        # The incident: login() went on to AUTH LOGIN after Gmail's 535 on
        # AUTH PLAIN, Gmail had hung up, and all anyone saw was "Connection
        # unexpectedly closed". The fake reproduces that through login().
        fake_smtp.login_error = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Username and Password not accepted."
        )
        with pytest.raises(smtplib.SMTPServerDisconnected):
            FakeSMTP("smtp.gmail.com", 587).login(SENDER, PASSWORD)

        fake_smtp.instances = []
        finding = check_smtp_login(SENDER, PASSWORD, smtp_factory=fake_smtp)

        assert finding.status == REJECTED
        assert "535" in finding.detail

    def test_a_network_failure_is_unverified_not_rejected(self, fake_smtp):
        # A blip at cold start says nothing about the password; reporting it
        # as rejected would send the operator off to rotate a good credential.
        fake_smtp.connect_error = TimeoutError("timed out")

        finding = check_smtp_login(SENDER, PASSWORD, smtp_factory=fake_smtp)

        assert finding.status == UNVERIFIED

    def test_a_temporary_smtp_refusal_is_unverified(self, fake_smtp):
        fake_smtp.login_error = smtplib.SMTPAuthenticationError(
            454, b"4.7.0 Too many login attempts, please try again later"
        )

        finding = check_smtp_login(SENDER, PASSWORD, smtp_factory=fake_smtp)

        assert finding.status == UNVERIFIED

    def test_uses_smtplib_at_call_time_so_the_test_guard_applies(self):
        # tests/conftest.py::forbid_real_smtp patches smtplib.SMTP; a factory
        # captured at import would slip past it and dial Gmail from a test.
        with pytest.raises(BaseException, match="real SMTP connection"):
            check_smtp_login(SENDER, PASSWORD)


def mock_http(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), timeout=5)


class TestSupabaseKeys:
    URL = "https://abcdefgh.supabase.co"

    def test_valid_keys_pass_with_a_read_only_call(self):
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.method, request.url.path, request.headers["apikey"]))
            return httpx.Response(200, json={"external": {}})

        findings = check_supabase_keys(
            self.URL, "sb_publishable_x", "sb_secret_y", http=mock_http(handler)
        )

        assert [f.status for f in findings] == [OK, OK]
        assert seen == [
            ("GET", "/auth/v1/settings", "sb_publishable_x"),
            ("GET", "/auth/v1/settings", "sb_secret_y"),
        ]

    def test_a_refused_key_is_rejected_by_name(self):
        def handler(request: httpx.Request) -> httpx.Response:
            if request.headers["apikey"] == "sb_secret_y":
                return httpx.Response(401, json={"message": "Invalid API key"})
            return httpx.Response(200, json={})

        findings = check_supabase_keys(
            self.URL, "sb_publishable_x", "sb_secret_y", http=mock_http(handler)
        )

        by_var = {f.var: f for f in findings}
        assert by_var["SUPABASE_PUBLISHABLE_KEY"].status == OK
        rejected = by_var["SUPABASE_SECRET_KEY"]
        assert rejected.status == REJECTED
        assert "401" in rejected.detail and "Invalid API key" in rejected.detail
        assert "sb_secret_y" not in rejected.detail

    def test_an_unreachable_project_is_unverified(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Name or service not known")

        findings = check_supabase_keys(
            self.URL, "sb_publishable_x", None, http=mock_http(handler)
        )

        assert [(f.var, f.status) for f in findings] == [
            ("SUPABASE_PUBLISHABLE_KEY", UNVERIFIED)
        ]


class TestGoogleOAuthClient:
    def handler_returning(self, status, body, seen=None):
        def handler(request: httpx.Request) -> httpx.Response:
            if seen is not None:
                seen.append(request)
            return httpx.Response(status, json=body)

        return handler

    def test_a_known_client_passes_on_a_bad_code(self):
        seen = []
        http = mock_http(
            self.handler_returning(
                400, {"error": "invalid_grant", "error_description": "Bad code"}, seen
            )
        )

        finding = check_google_oauth_client("id.apps", "secret", http=http)

        assert finding.status == OK
        (request,) = seen
        form = dict(httpx.QueryParams(request.content.decode()))
        assert request.method == "POST"
        assert str(request.url) == "https://oauth2.googleapis.com/token"
        assert form["grant_type"] == "authorization_code"
        # Google checks redirect_uri before the client when one is sent, so
        # sending it would hide a wrong secret behind invalid_request.
        assert "redirect_uri" not in form

    def test_a_wrong_secret_is_rejected(self):
        http = mock_http(
            self.handler_returning(
                401, {"error": "invalid_client", "error_description": "Unauthorized"}
            )
        )

        finding = check_google_oauth_client("id.apps", "s3cr3t-value", http=http)

        assert finding.status == REJECTED
        assert "GOOGLE_OAUTH_CLIENT_SECRET" in finding.var
        assert "invalid_client" in finding.detail
        assert "s3cr3t-value" not in finding.detail

    def test_a_google_outage_is_unverified(self):
        http = mock_http(self.handler_returning(503, {"error": "unavailable"}))

        assert check_google_oauth_client("a", "b", http=http).status == UNVERIFIED

    @pytest.mark.parametrize("status", [403, 429])
    def test_a_reply_that_never_evaluated_the_client_is_unverified(self, status):
        # Rate limiting or a blocked caller is not Google recognising the
        # client; only the expected 400 invalid_grant proves that.
        http = mock_http(self.handler_returning(status, {"error": "rate_limited"}))

        assert check_google_oauth_client("a", "b", http=http).status == UNVERIFIED


class TestGmailBotGrant:
    def test_a_live_grant_passes(self):
        http = mock_http(
            lambda r: httpx.Response(200, json={"access_token": "ya29.token"})
        )

        finding = check_gmail_bot_grant("id", "secret", "refresh", http=http)

        assert finding.status == OK
        assert "ya29" not in finding.detail

    def test_a_revoked_grant_is_rejected_with_the_runbook(self):
        http = mock_http(
            lambda r: httpx.Response(
                400,
                json={
                    "error": "invalid_grant",
                    "error_description": "Token has been expired or revoked.",
                },
            )
        )

        finding = check_gmail_bot_grant("id", "secret", "refresh", http=http)

        assert finding.status == REJECTED
        assert finding.var == "GMAIL_OAUTH_REFRESH_TOKEN"
        assert "revoked" in finding.detail
        assert "GMAIL_BOT_SETUP.md" in finding.detail


class FakeCredentials:
    def __init__(self, email="runner@p.iam.gserviceaccount.com", error=None):
        self.service_account_email = email
        self.error = error
        self.refreshed = False

    def refresh(self, request):
        if self.error:
            raise self.error
        self.refreshed = True


class TestServiceAccount:
    def test_mints_a_sheets_token_as_the_configured_account(self):
        creds = FakeCredentials()

        finding = check_service_account(
            "runner@p.iam.gserviceaccount.com", credentials_factory=lambda: creds
        )

        assert finding.status == OK
        assert creds.refreshed

    def test_a_different_identity_is_reported(self):
        # Spreadsheets are shared with SERVICE_ACCOUNT_EMAIL; if the app runs
        # as some other account every Sheets call is a 403.
        finding = check_service_account(
            "someone-else@p.iam.gserviceaccount.com",
            credentials_factory=lambda: FakeCredentials(),
        )

        assert finding.status == INVALID
        assert finding.var == "SERVICE_ACCOUNT_EMAIL"

    def test_a_refused_token_is_rejected(self):
        error = RefreshError("Permission 'iam.serviceAccounts.getAccessToken' denied")

        finding = check_service_account(
            None, credentials_factory=lambda: FakeCredentials(error=error)
        )

        assert finding.status == REJECTED
        assert "getAccessToken" in finding.detail

    def test_no_credentials_at_all_is_rejected(self):
        def factory():
            raise DefaultCredentialsError("Could not automatically determine")

        assert check_service_account(None, credentials_factory=factory).status == (
            REJECTED
        )

    def test_a_transport_failure_is_unverified(self):
        error = TransportError("connection reset")

        finding = check_service_account(
            None, credentials_factory=lambda: FakeCredentials(error=error)
        )

        assert finding.status == UNVERIFIED

    def test_a_metadata_server_blip_wrapped_in_a_refresh_error_is_unverified(self):
        # google-auth's compute_engine credentials re-raise a metadata-server
        # TransportError as RefreshError(caught) from caught, not retryable.
        try:
            try:
                raise TransportError("metadata server unavailable")
            except TransportError as caught:
                raise RefreshError(caught) from caught
        except RefreshError as wrapped:
            error = wrapped

        finding = check_service_account(
            None, credentials_factory=lambda: FakeCredentials(error=error)
        )

        assert finding.status == UNVERIFIED

    @pytest.mark.parametrize(
        ("code", "status"),
        [(503, "UNAVAILABLE"), (500, "INTERNAL"), (429, "RESOURCE_EXHAUSTED")],
    )
    def test_an_iam_outage_during_impersonation_is_unverified(self, code, status):
        # google-auth's impersonated credentials raise a plain RefreshError
        # with the IAM Credentials response body on any non-200 reply.
        body = json.dumps({"error": {"code": code, "status": status}})
        error = RefreshError("Unable to acquire impersonated credentials", body)

        finding = check_service_account(
            None, credentials_factory=lambda: FakeCredentials(error=error)
        )

        assert finding.status == UNVERIFIED

    def test_an_iam_permission_denial_during_impersonation_is_rejected(self):
        body = json.dumps({"error": {"code": 403, "status": "PERMISSION_DENIED"}})
        error = RefreshError("Unable to acquire impersonated credentials", body)

        finding = check_service_account(
            None, credentials_factory=lambda: FakeCredentials(error=error)
        )

        assert finding.status == REJECTED


PRODUCTION_ENV = {
    "ENVIRONMENT": "production",
    "EMAIL_SENDER": SENDER,
    "GMAIL_APP_PASSWORD": PASSWORD,
    "SUPABASE_URL": "https://abcdefgh.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_x",
    "SUPABASE_SECRET_KEY": "sb_secret_y",
    "GOOGLE_OAUTH_CLIENT_ID": "id.apps.googleusercontent.com",
    "GOOGLE_OAUTH_CLIENT_SECRET": "secret",
    "SERVICE_ACCOUNT_EMAIL": "runner@p.iam.gserviceaccount.com",
}


def ok_http() -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={})

    return mock_http(handler)


class TestRunLiveChecks:
    def test_runs_one_check_per_configured_credential(self, fake_smtp):
        findings = run_live_checks(
            PRODUCTION_ENV,
            http=ok_http(),
            smtp_factory=fake_smtp,
            credentials_factory=FakeCredentials,
        )

        assert {(f.check, f.status) for f in findings} == {
            ("smtp", OK),
            ("supabase", OK),
            ("google_oauth_client", OK),
            ("google_service_account", OK),
        }

    def test_the_bot_grant_is_checked_only_when_the_bot_is_enabled(self, fake_smtp):
        env = {
            **PRODUCTION_ENV,
            "GMAIL_OAUTH_CLIENT_ID": "bot.apps.googleusercontent.com",
            "GMAIL_OAUTH_CLIENT_SECRET": "bot-secret",
            "GMAIL_OAUTH_REFRESH_TOKEN": "bot-refresh",
        }
        common = {
            "http": ok_http(),
            "smtp_factory": fake_smtp,
            "credentials_factory": FakeCredentials,
        }

        off = run_live_checks(env, **common)
        on = run_live_checks({**env, "EMAIL_BOT_ENABLED": "true"}, **common)

        assert "gmail_bot_grant" not in {f.check for f in off}
        assert "gmail_bot_grant" in {f.check for f in on}

    def test_a_hung_check_is_cut_off_at_the_deadline(self, fake_smtp):
        release = threading.Event()

        class HangingCredentials(FakeCredentials):
            def refresh(self, request):
                release.wait(5)

        try:
            findings = run_live_checks(
                PRODUCTION_ENV,
                http=ok_http(),
                smtp_factory=fake_smtp,
                credentials_factory=HangingCredentials,
                deadline=0.2,
            )
        finally:
            release.set()

        by_check = {f.check: f for f in findings}
        assert by_check["google_service_account"].status == UNVERIFIED
        assert "did not finish" in by_check["google_service_account"].detail
        assert by_check["smtp"].status == OK

    def test_a_check_that_crashes_is_unverified_not_fatal(self, fake_smtp):
        def broken_factory():
            raise RuntimeError("unexpected")

        findings = run_live_checks(
            {"SERVICE_ACCOUNT_EMAIL": "x@y.z"},
            http=ok_http(),
            smtp_factory=fake_smtp,
            credentials_factory=broken_factory,
        )

        assert [(f.check, f.status) for f in findings] == [
            ("google_service_account", UNVERIFIED)
        ]


class TestLiveChecksEnabled:
    @pytest.mark.parametrize(
        ("env", "expected"),
        [
            ({"ENVIRONMENT": "production"}, True),
            ({"ENVIRONMENT": "test"}, False),
            ({"ENVIRONMENT": "development"}, False),
            ({"ENVIRONMENT": "production", "STARTUP_LIVE_CHECKS": "false"}, False),
            ({"ENVIRONMENT": "development", "STARTUP_LIVE_CHECKS": "TRUE"}, True),
        ],
    )
    def test_defaults_on_only_in_production(self, env, expected):
        assert live_checks_enabled(env) is expected


class TestStartStartupChecks:
    def test_reports_problems_by_name_without_values(self, fake_smtp, caplog):
        fake_smtp.login_error = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Username and Password not accepted."
        )
        env = {**PRODUCTION_ENV, "DISCORD_WEBHOOK_URL": "discord.com/x"}

        with attached_caplog(caplog, "startup_checks"):
            thread = start_startup_checks(
                env,
                http=ok_http(),
                smtp_factory=fake_smtp,
                credentials_factory=FakeCredentials,
            )
            thread.join(5)

        errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
        assert any("DISCORD_WEBHOOK_URL" in m for m in errors)
        assert any("GMAIL_APP_PASSWORD" in m and "535" in m for m in errors)
        assert PASSWORD not in caplog.text

        summary = startup_check_summary()
        assert summary["status"] == "problems"
        assert summary["live_checks"] is True
        assert {c["var"] for c in summary["checks"] if c["status"] != OK} == {
            "DISCORD_WEBHOOK_URL",
            "GMAIL_APP_PASSWORD",
        }
        assert PASSWORD not in json.dumps(summary)

    def test_a_malformed_required_secret_degrades_without_its_value(
        self, fake_smtp, caplog
    ):
        # validate_config no longer stops startup for this, so it is reported
        # here, loudly, the same way a refused credential is.
        bad = "not-an-app-password"
        env = {**PRODUCTION_ENV, "GMAIL_APP_PASSWORD": bad}

        with attached_caplog(caplog, "startup_checks"):
            thread = start_startup_checks(
                env,
                http=ok_http(),
                smtp_factory=fake_smtp,
                credentials_factory=FakeCredentials,
            )
            thread.join(5)

        errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
        assert any("GMAIL_APP_PASSWORD" in m and "app password" in m for m in errors)
        assert bad not in caplog.text
        summary = startup_check_summary()
        assert summary["status"] == "problems"
        assert ("GMAIL_APP_PASSWORD", INVALID) in {
            (c["var"], c["status"]) for c in summary["checks"]
        }
        assert bad not in json.dumps(summary)

    def test_everything_valid_reads_ok(self, fake_smtp):
        thread = start_startup_checks(
            PRODUCTION_ENV,
            http=ok_http(),
            smtp_factory=fake_smtp,
            credentials_factory=FakeCredentials,
        )
        thread.join(5)

        assert startup_check_summary()["status"] == "ok"

    def test_returns_before_the_live_checks_finish(self, fake_smtp):
        # Cloud Run holds a cold start's first request until the lifespan
        # finishes, so the network checks must not sit in front of it.
        release = threading.Event()

        class SlowCredentials(FakeCredentials):
            def refresh(self, request):
                release.wait(5)

        try:
            thread = start_startup_checks(
                PRODUCTION_ENV,
                http=ok_http(),
                smtp_factory=fake_smtp,
                credentials_factory=SlowCredentials,
            )
            assert thread.is_alive()
            assert startup_check_summary()["status"] == "running"
        finally:
            release.set()
        thread.join(5)

    def test_skips_the_network_outside_production(self, caplog):
        with attached_caplog(caplog, "startup_checks"):
            thread = start_startup_checks(
                {"ENVIRONMENT": "test", "EMAIL_SENDER": "not-an-address"}
            )

        assert thread is None
        summary = startup_check_summary()
        assert summary["live_checks"] is False
        # Reported, but placeholder values are normal outside production, so
        # they neither log at ERROR nor degrade /admin/health.
        assert summary["status"] == "ok"
        assert [(c["var"], c["status"]) for c in summary["checks"]] == [
            ("EMAIL_SENDER", WARNING)
        ]
        flagged = [r for r in caplog.records if "EMAIL_SENDER" in r.getMessage()]
        assert [r.levelname for r in flagged] == ["WARNING"]

    def test_explicitly_enabled_live_checks_count_outside_production(self, fake_smtp):
        fake_smtp.login_error = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Username and Password not accepted."
        )
        thread = start_startup_checks(
            {
                **PRODUCTION_ENV,
                "ENVIRONMENT": "development",
                "STARTUP_LIVE_CHECKS": "true",
            },
            http=ok_http(),
            smtp_factory=fake_smtp,
            credentials_factory=FakeCredentials,
        )
        thread.join(5)

        assert startup_check_summary()["status"] == "problems"


class TestAdminHealth:
    @pytest.fixture
    def admin_client(self, client):
        from app.dependencies.auth import get_current_admin_user
        from app.main import app

        app.dependency_overrides[get_current_admin_user] = lambda: {
            "id": "service-account-auto-scheduler",
            "email": "auto-scheduler@example.iam.gserviceaccount.com",
            "is_service_account": True,
        }
        yield client
        app.dependency_overrides.pop(get_current_admin_user, None)

    @pytest.fixture
    def other_services_healthy(self):
        """Keep /admin/health off the network so only startup_checks moves it."""
        bot = MagicMock()
        bot.return_value.get_knowledge_status = AsyncMock(
            return_value={
                "knowledge_service_available": True,
                "embeddings_available": True,
                "gemini_available": True,
                "document_service_available": True,
                "supabase_available": True,
                "documents_count": 1,
            }
        )
        with (
            patch("app.services.auth_service.auth_service.admin_supabase", object()),
            patch(
                "app.services.auth_service.auth_service._check_admin_db",
                AsyncMock(return_value=True),
            ),
            patch("app.services.bot_service.BotService", bot),
            patch("app.routers.admin.health.sheets_service.get_current_schedule_dates"),
            patch(
                "app.routers.admin.health.get_weekly_reminder_run_health",
                return_value={"status": "ok"},
            ),
        ):
            yield

    def health_with(self, admin_client, summary):
        with patch.object(startup_checks, "startup_check_summary", lambda: summary):
            return admin_client.get("/admin/health").json()

    def test_an_unreachable_remote_does_not_degrade_admin_health(
        self, admin_client, other_services_healthy
    ):
        summary = {
            "status": "ok",
            "live_checks": True,
            "checks": [
                {
                    "check": "smtp",
                    "var": "GMAIL_APP_PASSWORD",
                    "status": UNVERIFIED,
                    "detail": "could not reach smtp.gmail.com:587: TimeoutError",
                }
            ],
        }

        health = self.health_with(admin_client, summary)

        assert health["status"] == "healthy", health["services"]

    def test_a_rejected_credential_degrades_admin_health(
        self, admin_client, other_services_healthy
    ):
        summary = {
            "status": "problems",
            "live_checks": True,
            "checks": [
                {
                    "check": "smtp",
                    "var": "GMAIL_APP_PASSWORD",
                    "status": REJECTED,
                    "detail": "535",
                }
            ],
        }
        health = self.health_with(admin_client, summary)

        assert health["services"]["startup_checks"] == summary
        assert health["status"] == "degraded"


def test_the_lifespan_starts_the_checks(client):
    # `client` enters the app's lifespan with ENVIRONMENT=test, so the format
    # pass has run and the live pass was skipped rather than dialling out.
    assert startup_check_summary()["live_checks"] is False
