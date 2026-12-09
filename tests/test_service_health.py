"""The admin console's service health panel.

Confirmation emails and the AI judge both stopped working at once (a revoked
Gmail app password and a dead Gemini key) and nothing on the dashboard said so:
the sender logged an error per volunteer and the judge swallowed every
per-row failure, so each sync "succeeded" while no application moved. These
tests pin the two halves of the fix - real outcomes are recorded where the work
happens, and the on-demand checks are cheap, bounded and never send anything -
and that neither leaks a secret onto the page.
"""

import smtplib
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from app.main import app
from app.models import EmailCommunication, ServiceHealth, Volunteer
from app.services import service_health as sh

SECRET_PASSWORD = "app-password-that-must-never-be-shown"
SECRET_KEY = "AIzaSyD-this-is-a-fake-but-key-shaped-value"


@pytest.fixture
def admin_client(client):
    from app.dependencies.auth import get_current_admin_user

    app.dependency_overrides[get_current_admin_user] = lambda: {
        "id": "test-admin",
        "email": "admin@vietnamhearts.org",
    }
    yield client
    app.dependency_overrides.pop(get_current_admin_user, None)


@pytest.fixture(autouse=True)
def reset_throttle():
    sh._last_run_monotonic = None
    yield
    sh._last_run_monotonic = None


def row(db, service):
    db.expire_all()
    return db.get(ServiceHealth, service)


def entry(snapshot, key):
    return next(s for s in snapshot["services"] if s["key"] == key)


def status(db, key):
    return entry(sh.get_snapshot(db), key)["status"]


def ok_probes(**overrides):
    """Every probe patched to pass, with any given ones replaced."""
    probes = {
        sh.CONFIRMATION_EMAIL: lambda: {},
        sh.AI_JUDGE: lambda: {"model": "m"},
        sh.GOOGLE_SHEETS: lambda: {"pending_applications": 3},
        sh.SUPABASE: lambda: {},
        sh.DATABASE: lambda: {},
        sh.CLOUD_SCHEDULER: lambda: {"jobs": []},
    }
    probes.update(overrides)
    return patch.object(sh, "_probes", lambda bind: probes)


class TestPlainWords:
    def test_a_rejected_gmail_login_says_what_to_do(self):
        exc = smtplib.SMTPAuthenticationError(
            535, b"5.7.8 Username and Password not accepted"
        )

        message = sh.describe_error(sh.CONFIRMATION_EMAIL, exc)

        assert "535" in message
        assert "GMAIL_APP_PASSWORD" in message

    def test_an_invalid_gemini_key_says_so(self):
        exc = Exception("400 INVALID_ARGUMENT. API key not valid. API_KEY_INVALID")

        message = sh.describe_error(sh.AI_JUDGE, exc)

        assert "GEMINI_API_KEY" in message
        assert "invalid" in message

    def test_a_key_in_an_error_message_is_redacted(self):
        exc = RuntimeError(f"request failed for key={SECRET_KEY}")

        assert SECRET_KEY not in sh.describe_error(sh.AI_JUDGE, exc)

    def test_a_timeout_reads_as_one(self):
        assert "No answer within" in sh.describe_error(sh.SUPABASE, TimeoutError())

    def test_a_connection_failure_reads_as_one(self):
        # httpx raises ConnectError, which is not a builtin ConnectionError.
        ConnectError = type("ConnectError", (Exception,), {})

        for exc in (
            ConnectError("[Errno -2] Name or service not known"),
            ConnectionRefusedError("refused"),
        ):
            assert "Could not connect" in sh.describe_error(sh.SUPABASE, exc)

    def test_a_long_error_is_bounded(self):
        message = sh.describe_error(sh.DATABASE, RuntimeError("x" * 5000))

        assert len(message) <= sh.MAX_ERROR_LENGTH


class TestStatusFollowsTheLatestOutcome:
    def test_nothing_recorded_is_unknown(self, test_db):
        snapshot = sh.get_snapshot(test_db)

        assert entry(snapshot, sh.AI_JUDGE)["status"] == sh.UNKNOWN

    def test_a_failure_after_a_success_is_failing(self, test_db, test_engine):
        sh.record_outcome(sh.AI_JUDGE, ok=True, bind=test_engine)
        time.sleep(0.01)
        sh.record_outcome(sh.AI_JUDGE, ok=False, error="boom", bind=test_engine)

        judge = entry(sh.get_snapshot(test_db), sh.AI_JUDGE)
        assert judge["status"] == sh.FAILING
        assert judge["summary"] == "boom"
        assert judge["last_ok_at"] is not None

    def test_a_success_after_a_failure_is_healthy_and_keeps_the_error(
        self, test_db, test_engine
    ):
        sh.record_outcome(sh.AI_JUDGE, ok=False, error="boom", bind=test_engine)
        time.sleep(0.01)
        sh.record_outcome(sh.AI_JUDGE, ok=True, bind=test_engine)

        judge = entry(sh.get_snapshot(test_db), sh.AI_JUDGE)
        assert judge["status"] == sh.HEALTHY
        assert judge["last_error"] == "boom"
        assert judge["last_failure_at"] is not None

    def test_times_carry_an_offset_so_the_browser_reads_utc(self, test_db, test_engine):
        sh.record_outcome(sh.AI_JUDGE, ok=True, bind=test_engine)

        assert entry(sh.get_snapshot(test_db), sh.AI_JUDGE)["last_ok_at"].endswith(
            "+00:00"
        )

    def test_recording_never_raises(self):
        broken = MagicMock()
        with patch.object(sh, "_session", side_effect=RuntimeError("db down")):
            sh.record_outcome(sh.AI_JUDGE, ok=True, bind=broken)


class TestAPassingCheckDoesNotHideARealFailure:
    """A probe is narrower than the work it stands for.

    Gemini answers a model lookup while refusing every real call for quota, and
    Gmail accepts a login while refusing the send, so a passing check must not
    turn a failure seen by real work green; only real work succeeding can.
    """

    QUOTA = "429 RESOURCE_EXHAUSTED. You exceeded your current quota."

    def judge_run(self, test_db, judge):
        from app.routers.admin.signups import _run_llm_judge

        with (
            patch(
                "app.routers.admin.signups.sheets_service.get_pending_submissions_with_rows",
                return_value=[(2, {"first_name": "A"})],
            ),
            patch(
                "app.routers.admin.signups.ConfigHelper.get_dry_run", return_value=False
            ),
            patch(
                "app.routers.admin.signups.sheets_service.update_submission_judgment"
            ),
            patch("app.routers.admin.signups._judge_submission", side_effect=judge),
            patch("time.sleep"),
        ):
            _run_llm_judge(test_db, limit=20)

    def test_a_quota_refusal_survives_a_passing_model_lookup(
        self, test_db, monkeypatch
    ):
        quota = type("ClientError", (Exception,), {"code": 429})(self.QUOTA)
        self.judge_run(test_db, judge=quota)
        time.sleep(0.01)

        monkeypatch.setenv("GEMINI_API_KEY", SECRET_KEY)
        with patch("google.genai.Client"):
            with ok_probes(**{sh.AI_JUDGE: sh.check_ai_judge}):
                sh.run_checks(test_db, force=True)

        judge = entry(sh.get_snapshot(test_db), sh.AI_JUDGE)
        assert judge["status"] == sh.FAILING
        assert "quota" in judge["summary"]
        assert judge["check"]["ok"] is True

        time.sleep(0.01)
        self.judge_run(
            test_db,
            judge=[
                {"summary": "s", "rating": 7, "verdict": "ACCEPTED", "reasoning": "r"}
            ],
        )

        assert status(test_db, sh.AI_JUDGE) == sh.HEALTHY

    def test_a_refused_send_survives_a_passing_login(
        self, test_db, mock_volunteer, monkeypatch
    ):
        from app.services.email_service import EmailService

        refused = smtplib.SMTPDataError(
            550, b"5.4.5 Daily user sending limit exceeded."
        )
        with (
            patch("app.utils.config_helper.config.get_dry_run", return_value=False),
            patch("app.services.email_service.smtplib.SMTP") as smtp,
        ):
            session = smtp.return_value.__enter__.return_value
            session.send_message.side_effect = refused
            assert (
                EmailService().send_confirmation_email(test_db, mock_volunteer) is False
            )
        time.sleep(0.01)

        monkeypatch.setenv("EMAIL_SENDER", "sender@example.org")
        monkeypatch.setenv("GMAIL_APP_PASSWORD", SECRET_PASSWORD)
        server = MagicMock()
        server.esmtp_features = {"auth": "LOGIN PLAIN"}
        with patch.object(sh.smtplib, "SMTP", return_value=server):
            with ok_probes(**{sh.CONFIRMATION_EMAIL: sh.check_smtp_login}):
                sh.run_checks(test_db, force=True)

        email = entry(sh.get_snapshot(test_db), sh.CONFIRMATION_EMAIL)
        assert email["status"] == sh.FAILING
        assert "sending limit" in email["summary"]
        assert email["check"]["ok"] is True

        time.sleep(0.01)
        with (
            patch("app.utils.config_helper.config.get_dry_run", return_value=False),
            patch("app.services.email_service.smtplib.SMTP"),
        ):
            assert EmailService().send_confirmation_email(test_db, mock_volunteer)

        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.HEALTHY

    def test_a_failing_check_shows_until_a_check_or_run_passes(
        self, test_db, test_engine
    ):
        sh.record_outcome(sh.AI_JUDGE, ok=True, bind=test_engine)
        time.sleep(0.01)
        sh.record_outcome(
            sh.AI_JUDGE, ok=False, error="key revoked", source="check", bind=test_engine
        )
        assert status(test_db, sh.AI_JUDGE) == sh.FAILING

        time.sleep(0.01)
        sh.record_outcome(sh.AI_JUDGE, ok=True, source="check", bind=test_engine)
        assert status(test_db, sh.AI_JUDGE) == sh.HEALTHY


class TestConfirmationEmailsRecordTheirOutcome:
    @pytest.fixture(autouse=True)
    def live_mode(self):
        with patch("app.utils.config_helper.config.get_dry_run", return_value=False):
            yield

    def test_a_revoked_app_password_shows_as_failing(self, test_db, mock_volunteer):
        from app.services.email_service import EmailService

        with patch("app.services.email_service.smtplib.SMTP") as smtp:
            smtp.return_value.login.side_effect = smtplib.SMTPAuthenticationError(
                535, b"Username and Password not accepted"
            )
            assert (
                EmailService().send_confirmation_email(test_db, mock_volunteer) is False
            )

        stored = row(test_db, sh.CONFIRMATION_EMAIL)
        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.FAILING
        assert "GMAIL_APP_PASSWORD" in stored.last_error
        assert stored.last_source == "run"

    def test_a_sent_email_shows_as_healthy(self, test_db, mock_volunteer):
        from app.services.email_service import EmailService

        with patch("app.services.email_service.smtplib.SMTP"):
            assert EmailService().send_confirmation_email(test_db, mock_volunteer)

        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.HEALTHY

    def test_a_refused_recipient_after_good_sends_is_not_an_outage(self, test_db):
        from app.services.email_service import EmailService

        good = Volunteer(name="Good", email="good@example.org")
        bad = Volunteer(name="Bad", email="bad @example.org")
        test_db.add_all([good, bad])
        test_db.commit()

        def send(message):
            if "bad" in message["To"]:
                raise smtplib.SMTPRecipientsRefused(
                    {message["To"]: (553, b"5.1.3 Invalid address")}
                )

        with patch("app.services.email_service.smtplib.SMTP") as smtp:
            smtp.return_value.__enter__.return_value.send_message.side_effect = send
            assert EmailService().send_confirmation_email(test_db, good)
            time.sleep(0.01)
            assert EmailService().send_confirmation_email(test_db, bad) is False

        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.HEALTHY
        assert sh.get_snapshot(test_db)["backlog"]["awaiting_confirmation"] == 1

    def test_a_throttled_recipient_is_an_outage(self, test_db, mock_volunteer):
        from app.services.email_service import EmailService

        throttled = smtplib.SMTPRecipientsRefused(
            {mock_volunteer.email: (421, b"4.7.0 Try again later")}
        )
        with patch("app.services.email_service.smtplib.SMTP") as smtp:
            session = smtp.return_value.__enter__.return_value
            session.send_message.side_effect = throttled
            assert (
                EmailService().send_confirmation_email(test_db, mock_volunteer) is False
            )

        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.FAILING

    def test_a_database_error_after_the_send_is_not_blamed_on_gmail(
        self, test_db, mock_volunteer
    ):
        from sqlalchemy.exc import OperationalError

        from app.services.email_service import EmailService

        with (
            patch("app.services.email_service.smtplib.SMTP"),
            patch.object(
                test_db,
                "commit",
                side_effect=OperationalError("COMMIT", {}, Exception("db gone")),
            ),
        ):
            EmailService().send_confirmation_email(test_db, mock_volunteer)

        assert status(test_db, sh.CONFIRMATION_EMAIL) == sh.HEALTHY


class TestInboxBot:
    def test_a_revoked_grant_that_turned_the_bot_off_reads_failing(self, test_db):
        from app.services.email_bot.settings import SETTING_LAST_ERROR, SETTING_MODE
        from app.services.settings_service import set_setting

        # What the pipeline leaves behind when Gmail revokes its grant.
        set_setting(
            test_db, SETTING_LAST_ERROR, "Gmail grant revoked; was auto, now off"
        )
        set_setting(test_db, SETTING_MODE, "off")

        with patch("app.config.EMAIL_BOT_ENABLED", True):
            bot = entry(sh.get_snapshot(test_db), sh.INBOX_BOT)

        assert bot["status"] == sh.FAILING
        assert "revoked" in bot["summary"]

    def test_a_bot_turned_off_with_no_error_is_not_failing(self, test_db):
        from app.services.email_bot.settings import SETTING_MODE
        from app.services.settings_service import set_setting

        set_setting(test_db, SETTING_MODE, "off")

        with patch("app.config.EMAIL_BOT_ENABLED", True):
            bot = entry(sh.get_snapshot(test_db), sh.INBOX_BOT)

        assert bot["status"] == sh.UNKNOWN
        assert "Turned off" in bot["summary"]


class TestAiJudgeRecordsTheRun:
    PENDING = [(2, {"first_name": "A"}), (3, {"first_name": "B"})]
    GOOD = {"summary": "s", "rating": 7, "verdict": "ACCEPTED", "reasoning": "r"}

    def run(self, test_db, judge, write=None):
        from app.routers.admin.signups import _run_llm_judge

        with (
            patch(
                "app.routers.admin.signups.sheets_service.get_pending_submissions_with_rows",
                return_value=self.PENDING,
            ),
            patch(
                "app.routers.admin.signups.ConfigHelper.get_dry_run", return_value=False
            ),
            patch(
                "app.routers.admin.signups.sheets_service.update_submission_judgment",
                side_effect=write,
            ),
            patch("time.sleep"),
        ):
            if judge is None:
                return _run_llm_judge(test_db, limit=20)
            with patch(
                "app.routers.admin.signups._judge_submission", side_effect=judge
            ):
                return _run_llm_judge(test_db, limit=20)

    def test_a_dead_key_marks_the_judge_failing(self, test_db):
        dead = RuntimeError("400 API key not valid. API_KEY_INVALID")

        result = self.run(test_db, judge=dead)

        assert result["errors"] == 2
        stored = row(test_db, sh.AI_JUDGE)
        assert status(test_db, sh.AI_JUDGE) == sh.FAILING
        assert "GEMINI_API_KEY" in stored.last_error

    def test_one_answer_is_enough_to_be_working(self, test_db):
        dead = RuntimeError("400 API key not valid. API_KEY_INVALID")

        self.run(test_db, judge=[self.GOOD, dead])

        stored = row(test_db, sh.AI_JUDGE)
        assert status(test_db, sh.AI_JUDGE) == sh.HEALTHY
        assert stored.details == {"judged": 1, "errors": 1}

    @pytest.mark.parametrize(
        "text",
        [
            "The applicant seems lovely and motivated.",
            # A safety block or MAX_TOKENS stop answers with no text at all.
            None,
        ],
    )
    def test_an_unreadable_answer_is_not_blamed_on_the_key(self, test_db, text):
        # Gemini answering at all proves the key works; only the parse failed.
        answer = MagicMock(text=text)
        with (
            patch("app.routers.admin.signups.genai.Client") as client_cls,
            patch.dict("os.environ", {"GEMINI_API_KEY": SECRET_KEY}),
        ):
            client_cls.return_value.models.generate_content.return_value = answer
            result = self.run(test_db, judge=None)

        assert result["errors"] == 2
        judge = entry(sh.get_snapshot(test_db), sh.AI_JUDGE)
        assert judge["status"] == sh.HEALTHY
        assert judge["last_error"] is None
        assert "lovely" not in str(row(test_db, sh.AI_JUDGE).details)

    def test_a_sheet_write_failure_is_not_blamed_on_gemini(self, test_db):
        self.run(test_db, judge=[self.GOOD, self.GOOD], write=RuntimeError("403"))

        assert status(test_db, sh.AI_JUDGE) == sh.HEALTHY

    def test_nothing_pending_records_nothing(self, test_db):
        self.PENDING, saved = [], self.PENDING
        try:
            self.run(test_db, judge=self.GOOD)
        finally:
            self.PENDING = saved

        assert row(test_db, sh.AI_JUDGE) is None


class TestOnDemandChecks:
    def test_results_are_recorded_per_service(self, test_db):
        failing = smtplib.SMTPAuthenticationError(535, b"rejected")

        def refuse():
            raise failing

        with ok_probes(**{sh.CONFIRMATION_EMAIL: refuse}):
            assert sh.run_checks(test_db, force=True) is True

        snapshot = sh.get_snapshot(test_db)
        assert entry(snapshot, sh.CONFIRMATION_EMAIL)["status"] == sh.FAILING
        assert entry(snapshot, sh.AI_JUDGE)["status"] == sh.HEALTHY
        assert entry(snapshot, sh.AI_JUDGE)["source"] == "check"
        assert snapshot["backlog"]["pending_applications"] == 3
        assert snapshot["check_stale"] is False

    def test_a_hung_probe_is_abandoned_at_the_timeout(self, test_db, monkeypatch):
        monkeypatch.setattr(sh, "PROBE_TIMEOUT_SECONDS", 0.2)

        def hang():
            time.sleep(2)
            return {}

        started = time.monotonic()
        with ok_probes(**{sh.SUPABASE: hang}):
            sh.run_checks(test_db, force=True)

        assert time.monotonic() - started < 1.5
        supabase = entry(sh.get_snapshot(test_db), sh.SUPABASE)
        assert supabase["status"] == sh.FAILING
        assert "No answer within" in supabase["summary"]

    def test_a_check_that_cannot_run_here_is_unknown_not_failing(self, test_db):
        def skip():
            raise sh.CheckSkipped("No Google Cloud project here")

        with ok_probes(**{sh.CLOUD_SCHEDULER: skip}):
            sh.run_checks(test_db, force=True)

        scheduler = entry(sh.get_snapshot(test_db), sh.CLOUD_SCHEDULER)
        assert scheduler["status"] == sh.UNKNOWN
        assert "No Google Cloud project" in scheduler["summary"]

    def test_repeat_runs_are_throttled_unless_forced(self, test_db):
        calls = []

        def counted():
            calls.append(1)
            return {}

        with ok_probes(**{sh.DATABASE: counted}):
            assert sh.run_checks(test_db) is True
            assert sh.run_checks(test_db) is False
            assert sh.run_checks(test_db, force=True) is True

        assert len(calls) == 2


class TestChecksSendNothing:
    def test_the_smtp_check_logs_in_and_quits(self, monkeypatch):
        monkeypatch.setenv("EMAIL_SENDER", "sender@example.org")
        monkeypatch.setenv("GMAIL_APP_PASSWORD", SECRET_PASSWORD)
        server = MagicMock()
        server.esmtp_features = {"auth": "LOGIN PLAIN XOAUTH2"}

        with patch.object(sh.smtplib, "SMTP", return_value=server) as smtp:
            sh.check_smtp_login()

        assert smtp.call_args.kwargs["timeout"] == sh.PROBE_TIMEOUT_SECONDS
        server.starttls.assert_called_once()
        server.auth.assert_called_once()
        server.quit.assert_called_once()
        server.send_message.assert_not_called()
        server.sendmail.assert_not_called()

    def test_a_missing_password_is_reported_by_name(self, monkeypatch):
        monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)

        with pytest.raises(sh.NotConfigured, match="GMAIL_APP_PASSWORD"):
            sh.check_smtp_login()

    def test_the_gemini_check_spends_no_tokens(self, monkeypatch):
        monkeypatch.setenv("GEMINI_API_KEY", SECRET_KEY)

        with patch("google.genai.Client") as client_cls:
            sh.check_ai_judge()

        client = client_cls.return_value
        client.models.get.assert_called_once()
        client.models.generate_content.assert_not_called()


class TestScheduledJobs:
    def jobs_client(self, jobs):
        client = MagicMock()
        client.projects().locations().jobs().list().execute.return_value = {
            "jobs": jobs
        }
        return client

    def check(self, jobs):
        with (
            patch(
                "app.services.cron_sync_service.resolve_project_id", return_value="p"
            ),
            patch(
                "app.services.cron_sync_service._scheduler_client",
                return_value=self.jobs_client(jobs),
            ),
        ):
            return sh.check_cloud_scheduler()

    def job(self, job_id, state="ENABLED", code=0, message=None):
        status = {"code": code, "message": message} if code else {}
        return {
            "name": f"projects/p/locations/l/jobs/{job_id}",
            "state": state,
            "lastAttemptTime": "2026-12-08T00:00:00Z",
            "status": status,
        }

    def test_a_failed_sync_volunteers_run_is_named(self):
        with pytest.raises(sh.ScheduledJobsFailing, match="sync-volunteers"):
            self.check(
                [
                    self.job("sync-volunteers", code=13, message="HTTP 502"),
                    self.job("rotate-schedule"),
                ]
            )

    def test_a_paused_job_is_not_a_failure(self):
        result = self.check([self.job("poll-volunteer-inbox", "PAUSED", code=13)])

        assert result["jobs"][0]["state"] == "PAUSED"

    def test_no_project_skips_rather_than_fails(self):
        with patch(
            "app.services.cron_sync_service.resolve_project_id",
            side_effect=ValueError("no project"),
        ):
            with pytest.raises(sh.CheckSkipped):
                sh.check_cloud_scheduler()


class TestBacklog:
    def test_volunteers_without_a_confirmation_are_counted(self, test_db):
        old = datetime.now(UTC) - timedelta(days=3)
        test_db.add_all(
            [
                Volunteer(name="Waiting", email="w@example.org", created_at=old),
                Volunteer(name="Done", email="d@example.org"),
            ]
        )
        test_db.commit()
        done = test_db.query(Volunteer).filter_by(name="Done").one()
        test_db.add(
            EmailCommunication(
                volunteer_id=done.id,
                recipient_email=done.email,
                email_type="volunteer_confirmation",
                subject="s",
                status="sent",
            )
        )
        test_db.commit()

        backlog = sh.get_snapshot(test_db)["backlog"]

        assert backlog["awaiting_confirmation"] == 1
        assert backlog["awaiting_confirmation_stalled"] is True


class TestEndpoints:
    def test_the_snapshot_lists_every_service(self, admin_client, test_db):
        response = admin_client.get("/admin/service-health")

        assert response.status_code == 200
        keys = [s["key"] for s in response.json()["services"]]
        assert keys == [spec.key for spec in sh.SERVICES]

    def test_a_check_returns_results_and_no_secret(
        self, admin_client, test_db, monkeypatch
    ):
        monkeypatch.setenv("GMAIL_APP_PASSWORD", SECRET_PASSWORD)
        monkeypatch.setenv("GEMINI_API_KEY", SECRET_KEY)

        def leaky():
            raise RuntimeError(f"failed with key={SECRET_KEY} pw={SECRET_PASSWORD}")

        with ok_probes(**{sh.AI_JUDGE: leaky}):
            response = admin_client.post("/admin/service-health/check?force=true")

        assert response.status_code == 200
        body = response.text
        assert SECRET_KEY not in body
        assert SECRET_PASSWORD not in body
        assert entry(response.json(), sh.AI_JUDGE)["status"] == sh.FAILING

    def test_admin_health_degrades_on_a_recorded_failure(
        self, admin_client, test_db, test_engine
    ):
        sh.record_outcome(
            sh.CONFIRMATION_EMAIL, ok=False, error="535", bind=test_engine
        )
        with (
            patch("app.routers.admin.health.sheets_service.get_current_schedule_dates"),
            patch("app.services.bot_service.BotService"),
        ):
            health = admin_client.get("/admin/health").json()

        assert health["status"] == "degraded"
        assert health["services"]["recorded_outcomes"]["failing"] == [
            sh.CONFIRMATION_EMAIL
        ]

    def test_the_dashboard_renders_the_panel(self, admin_client, test_db):
        html = admin_client.get("/admin/dashboard").text

        assert 'id="service-health"' in html
