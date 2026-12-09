"""Health of the external services the app depends on, for the admin console.

Two inputs feed one row per service in ``service_health``:

- Real outcomes. The confirmation-email sender and the AI judge record whether
  they worked each time they run (``record_outcome``), so the panel shows the
  last real success and failure, not only what a probe saw.
- On-demand checks (``run_checks``). Each is cheap and has no side effect: an
  SMTP login that sends nothing, a Gemini model lookup that spends no tokens,
  two Sheets reads, one Supabase read, a ``SELECT 1`` and a Cloud Scheduler
  job listing. They run concurrently under one short timeout each and are
  throttled, so opening the dashboard repeatedly does not hammer anything.

The two are kept on separate rows (``<service>`` and ``<service>:check``)
because a probe is narrower than the work: a Gemini model lookup succeeds while
every real call is refused for quota, and Gmail accepts a login while refusing
the send. So a check success clears only a check failure, and a failure seen
by real work stays until real work succeeds again.

The inbox bot and the weekly reminder are read from the records they already
keep. Everything a caller sees goes through ``describe_error``, which puts the
failure in plain words and redacts it, so no secret value reaches the page.

These check functions are the one place a service is probed; a startup
validation that needs the same checks should call them rather than copy them.
"""

from __future__ import annotations

import os
import re
import smtplib
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import EmailBotRun, ServiceHealth
from app.models import EmailCommunication as EmailCommunicationModel
from app.models import Volunteer as VolunteerModel
from app.utils.logging_config import get_logger, redact_credentials

logger = get_logger("service_health")

# One probe may not hold the dashboard longer than this.
PROBE_TIMEOUT_SECONDS = 8.0
# A check run within this window is reused rather than repeated, unless forced.
MIN_CHECK_INTERVAL_SECONDS = 60.0
# The dashboard re-runs the checks on open once the last run is this old.
CHECK_STALE_AFTER_SECONDS = 10 * 60
# The row that stamps when the checks last ran, whatever has run since.
CHECKS_ROW = "_checks"
CHECK_SUFFIX = ":check"
# A volunteer waiting longer than this for their confirmation is a stall.
CONFIRMATION_STALL_AFTER = timedelta(hours=24)
# Bound on a stored error so one odd message cannot bloat the row.
MAX_ERROR_LENGTH = 400

HEALTHY = "healthy"
FAILING = "failing"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class ServiceSpec:
    key: str
    label: str
    description: str


CONFIRMATION_EMAIL = "confirmation_email"
AI_JUDGE = "ai_judge"
INBOX_BOT = "inbox_bot"
GOOGLE_SHEETS = "google_sheets"
CLOUD_SCHEDULER = "cloud_scheduler"
WEEKLY_REMINDERS = "weekly_reminders"
SUPABASE = "supabase"
DATABASE = "database"

# Display order: what stalls applications first.
SERVICES: tuple[ServiceSpec, ...] = (
    ServiceSpec(
        CONFIRMATION_EMAIL,
        "Confirmation emails",
        "Gmail login for EMAIL_SENDER. Every accepted volunteer's welcome email goes through it.",
    ),
    ServiceSpec(
        AI_JUDGE,
        "AI judge",
        "Gemini screens new applications before they can be accepted.",
    ),
    ServiceSpec(
        INBOX_BOT,
        "Inbox bot (inbox-core)",
        "Triages the volunteer inbox. The inbox-core assistant is not deployed in "
        "the app yet, so this tracks the inbox bot that runs today.",
    ),
    ServiceSpec(
        GOOGLE_SHEETS,
        "Google Sheets",
        "The service account reads the sign-up and schedule sheets.",
    ),
    ServiceSpec(
        CLOUD_SCHEDULER,
        "Scheduled jobs",
        "Cloud Scheduler runs sync-volunteers, the weekly reminder, rotation and inbox polls.",
    ),
    ServiceSpec(
        WEEKLY_REMINDERS,
        "Weekly reminders",
        "The last Sunday reminder run, from its email records.",
    ),
    ServiceSpec(
        SUPABASE,
        "Supabase",
        "Admin sign-in and the admin user list.",
    ),
    ServiceSpec(
        DATABASE,
        "Database",
        "The app's own database.",
    ),
)
SPECS = {spec.key: spec for spec in SERVICES}

# The Cloud Scheduler jobs worth naming, in the order the panel lists them.
SCHEDULER_JOBS = (
    "sync-volunteers",
    "send-weekly-reminders",
    "rotate-schedule",
    "poll-volunteer-inbox",
    "sync-knowledge-base",
)


class NotConfigured(Exception):
    """A setting the service needs is missing; the message says which."""


class CheckSkipped(Exception):
    """The check cannot run in this environment; not a failure of the service."""


class ScheduledJobsFailing(Exception):
    """One or more enabled jobs' last attempt failed; carries every job."""

    def __init__(self, failing: list[dict], jobs: list[dict]):
        self.jobs = jobs
        names = ", ".join(
            f"{j['job']} ({j['error']})" if j["error"] else j["job"] for j in failing
        )
        super().__init__(f"Last run failed: {names}")


def _now() -> datetime:
    """Naive UTC, the frame every DateTime column here is stored in."""
    return datetime.now(UTC).replace(tzinfo=None)


def _check_key(service: str) -> str:
    return service + CHECK_SUFFIX


def _iso(value: datetime | None) -> str | None:
    """ISO 8601 with an explicit offset, so the browser reads it as UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()


# ---------------------------------------------------------------------------
# Plain-words errors
# ---------------------------------------------------------------------------


_SECRET_ENV_NAME = re.compile(r"PASSWORD|SECRET|KEY|TOKEN|CREDENTIAL", re.IGNORECASE)
# Shorter values are too likely to match ordinary words to be worth scrubbing.
_MIN_SECRET_LENGTH = 8


def _scrub_secret_values(message: str) -> str:
    """Remove the live value of every secret-named env var from a message.

    The pattern redaction catches what looks like a credential; this catches
    the ones that do not, such as an app password an error happens to echo.
    """
    for name, value in os.environ.items():
        if (
            value
            and len(value) >= _MIN_SECRET_LENGTH
            and _SECRET_ENV_NAME.search(name)
            and value in message
        ):
            message = message.replace(value, "***")
    return message


def _bounded(message: str) -> str:
    message = _scrub_secret_values(" ".join(str(message).split()))
    message = redact_credentials(message)
    if len(message) > MAX_ERROR_LENGTH:
        message = message[: MAX_ERROR_LENGTH - 1] + "…"
    return message


def _http_status(exc: Exception) -> int | None:
    """The HTTP status of a Google API error, whichever client raised it."""
    for attr in ("code", "status_code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    resp = getattr(exc, "resp", None)
    status = getattr(resp, "status", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def describe_error(service: str, exc: BaseException) -> str:
    """Say what went wrong in words an admin can act on, with no secret in it."""
    if isinstance(exc, NotConfigured | CheckSkipped | ScheduledJobsFailing):
        return _bounded(str(exc))
    if isinstance(exc, TimeoutError | socket.timeout):
        return f"No answer within {PROBE_TIMEOUT_SECONDS:.0f} seconds."

    raw = f"{type(exc).__name__}: {exc}"

    if service == CONFIRMATION_EMAIL:
        if isinstance(exc, smtplib.SMTPAuthenticationError):
            return (
                "Gmail rejected the login for EMAIL_SENDER "
                f"({exc.smtp_code}). The app password was probably revoked or "
                "changed: create a new one and update GMAIL_APP_PASSWORD."
            )
        if isinstance(exc, smtplib.SMTPServerDisconnected):
            return (
                "Gmail closed the connection. If this happened at login it is "
                "usually a rejected app password; otherwise a network problem. "
                f"({_bounded(raw)})"
            )
        if isinstance(exc, smtplib.SMTPException):
            return _bounded(raw)
        if isinstance(exc, OSError):
            return f"Could not reach smtp.gmail.com. ({_bounded(raw)})"

    status = _http_status(exc) if isinstance(exc, Exception) else None
    text_lower = str(exc).lower()

    if service == AI_JUDGE:
        if "api_key_invalid" in text_lower or "api key not valid" in text_lower:
            return (
                "Gemini rejected GEMINI_API_KEY as invalid. It was probably "
                "revoked or rotated: issue a new key and update the secret."
            )
        if status in (401, 403):
            return (
                f"Gemini refused GEMINI_API_KEY ({status}). The key lacks access "
                "or its project has the Gemini API disabled."
            )
        if status == 429:
            return (
                "Gemini rate limit or quota exhausted (429). Check billing and quota."
            )
        if status == 404:
            return "Gemini does not know the judge's model (404); it may have been retired."

    if service == GOOGLE_SHEETS and status in (403, 404):
        return (
            f"The service account cannot open a sheet ({status}). Check the "
            "sheet links in Settings and that the sheet is shared with the "
            "service account."
        )

    if service == CLOUD_SCHEDULER and status in (401, 403):
        return (
            f"The service account may not read Cloud Scheduler jobs ({status}). "
            "Grant it roles/cloudscheduler.viewer."
        )

    if isinstance(exc, ConnectionError) or "connecterror" in type(exc).__name__.lower():
        return f"Could not connect (network or DNS problem). ({_bounded(raw)})"

    return _bounded(raw)


# ---------------------------------------------------------------------------
# Recording outcomes
# ---------------------------------------------------------------------------


def _session(bind=None) -> Session:
    if bind is None:
        # Looked up at call time: tests swap the module's engine.
        import app.database as app_db

        bind = app_db.engine
    return Session(bind=bind)


def record_outcome(
    service: str,
    *,
    ok: bool,
    error: str | None = None,
    source: str = "run",
    details: dict[str, Any] | None = None,
    bind=None,
) -> None:
    """Upsert the last outcome of a service. Never raises.

    ``source`` is "run" for real work or "check" for a probe; each has its own
    row, so neither overwrites the other's outcome.
    Uses its own session, so recording cannot commit or roll back the caller's
    work, and a failure to record never turns a successful send into an error.
    """
    key = _check_key(service) if source == "check" else service
    try:
        now = _now()
        with _session(bind) as session:
            row = session.get(ServiceHealth, key)
            if row is None:
                row = ServiceHealth(service=key)
                session.add(row)
            row.last_checked_at = now
            row.last_source = source
            if ok:
                row.last_ok_at = now
            else:
                row.last_failure_at = now
                row.last_error = _bounded(error or "Failed with no detail.")
            if details is not None:
                row.details = details
            session.commit()
    except Exception as e:  # pragma: no cover - defensive by design
        logger.warning(f"Could not record health of {service}: {type(e).__name__}")


def record_failure(service: str, exc: BaseException, **kwargs: Any) -> None:
    """Record a failure described by ``describe_error``."""
    record_outcome(service, ok=False, error=describe_error(service, exc), **kwargs)


def _record_skipped(key: str, note: str, bind=None) -> None:
    """A check that could not run here: stamp its row, leave ok/failure alone."""
    try:
        with _session(bind) as session:
            row = session.get(ServiceHealth, key)
            if row is None:
                row = ServiceHealth(service=key)
                session.add(row)
            row.last_checked_at = _now()
            row.last_source = "check"
            row.details = {"note": _bounded(note)}
            session.commit()
    except Exception as e:  # pragma: no cover - defensive by design
        logger.warning(f"Could not record skipped check of {key}: {type(e).__name__}")


# ---------------------------------------------------------------------------
# Checks - each cheap, read-only, and raising on failure
# ---------------------------------------------------------------------------


def check_smtp_login() -> dict[str, Any]:
    """Log in to Gmail's SMTP server and quit. Sends nothing."""
    sender = os.getenv("EMAIL_SENDER")
    password = os.getenv("GMAIL_APP_PASSWORD")
    if not sender or not password:
        raise NotConfigured("EMAIL_SENDER or GMAIL_APP_PASSWORD is not set.")

    # The sender's own login, so the check sees a revoked password the way a
    # real send would: as Gmail's 535, not a dropped connection.
    from app.services.email_service import _smtp_login, email_service

    server = smtplib.SMTP(
        email_service.smtp_server,
        email_service.smtp_port,
        timeout=PROBE_TIMEOUT_SECONDS,
    )
    try:
        server.starttls()
        _smtp_login(server, sender, password)
    finally:
        try:
            server.quit()
        except Exception:
            server.close()
    return {}


def check_ai_judge() -> dict[str, Any]:
    """Ask Gemini about the judge's model: proves the key, spends no tokens."""
    from google import genai
    from google.genai import types

    from app.config import AI_JUDGE_MODEL

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise NotConfigured(
            "GEMINI_API_KEY is not set, so new applications are not being screened."
        )
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=int(PROBE_TIMEOUT_SECONDS * 1000)),
    )
    client.models.get(model=AI_JUDGE_MODEL)
    return {"model": AI_JUDGE_MODEL}


def check_google_sheets(bind) -> dict[str, Any]:
    """Read the sign-up sheet (counting what awaits the judge) and the schedule."""
    from app.services.google_sheets import sheets_service

    with _session(bind) as db:
        try:
            pending = sheets_service.get_pending_submissions_with_rows(
                db, raise_errors=True
            )
        except ValueError as e:
            # _validate_config's way of saying a link or credential is missing.
            raise NotConfigured(str(e).replace("\n", " ")) from e
        sheets_service.get_sheet_metadata(db)
    return {"pending_applications": len(pending)}


def check_supabase() -> dict[str, Any]:
    """One row from admin_users, through the service-role client."""
    from app.services.auth_service import auth_service

    client = getattr(auth_service, "admin_supabase", None)
    if client is None:
        raise NotConfigured("SUPABASE_URL or SUPABASE_SECRET_KEY is not set.")
    client.table("admin_users").select("email").limit(1).execute()
    return {}


def check_database(bind) -> dict[str, Any]:
    with _session(bind) as db:
        db.execute(text("SELECT 1"))
    return {}


def check_cloud_scheduler() -> dict[str, Any]:
    """The last attempt of each scheduled job, as Cloud Scheduler recorded it."""
    from app.config import CLOUD_SCHEDULER_LOCATION
    from app.services.cron_sync_service import _scheduler_client, resolve_project_id

    try:
        project_id = resolve_project_id()
    except ValueError as e:
        raise CheckSkipped(
            "No Google Cloud project here, so scheduled jobs cannot be read."
        ) from e

    jobs_api = _scheduler_client().projects().locations().jobs()
    parent = f"projects/{project_id}/locations/{CLOUD_SCHEDULER_LOCATION}"
    listed = jobs_api.list(parent=parent).execute().get("jobs", [])
    by_id = {job.get("name", "").rsplit("/", 1)[-1]: job for job in listed}

    jobs = []
    for job_id in SCHEDULER_JOBS:
        job = by_id.get(job_id)
        if job is None:
            continue
        status = job.get("status") or {}
        code = status.get("code", 0) or 0
        jobs.append(
            {
                "job": job_id,
                "state": job.get("state"),
                "last_attempt_at": job.get("lastAttemptTime"),
                "ok": code == 0,
                "error": _bounded(status.get("message") or f"code {code}")
                if code
                else None,
            }
        )
    failing = [j for j in jobs if j["state"] == "ENABLED" and not j["ok"]]
    if failing:
        raise ScheduledJobsFailing(failing, jobs)
    return {"jobs": jobs}


# ---------------------------------------------------------------------------
# Running the checks
# ---------------------------------------------------------------------------

_run_lock = threading.Lock()
_last_run_monotonic: float | None = None


def _probes(bind) -> dict[str, Callable[[], dict[str, Any]]]:
    return {
        CONFIRMATION_EMAIL: check_smtp_login,
        AI_JUDGE: check_ai_judge,
        GOOGLE_SHEETS: lambda: check_google_sheets(bind),
        SUPABASE: check_supabase,
        DATABASE: lambda: check_database(bind),
        CLOUD_SCHEDULER: check_cloud_scheduler,
    }


def run_checks(db: Session, force: bool = False) -> bool:
    """Run every probe concurrently and record the results. Blocking.

    Each probe runs on its own worker thread and is given up on after
    PROBE_TIMEOUT_SECONDS, so the whole run is bounded by about that long.
    Returns False when the run was skipped because another one is in flight or
    one finished within MIN_CHECK_INTERVAL_SECONDS and ``force`` is not set.
    """
    global _last_run_monotonic
    if not _run_lock.acquire(blocking=False):
        return False
    try:
        if (
            not force
            and _last_run_monotonic is not None
            and time.monotonic() - _last_run_monotonic < MIN_CHECK_INTERVAL_SECONDS
        ):
            return False

        bind = db.get_bind()
        probes = _probes(bind)
        pool = ThreadPoolExecutor(
            max_workers=len(probes), thread_name_prefix="health-check"
        )
        try:
            futures = {service: pool.submit(fn) for service, fn in probes.items()}
            wait(futures.values(), timeout=PROBE_TIMEOUT_SECONDS)
            for service, future in futures.items():
                if not future.done():
                    result: Any = TimeoutError()
                elif future.exception() is not None:
                    result = future.exception()
                else:
                    result = future.result()
                _record_check(service, result, bind)
        finally:
            # A probe past its deadline is abandoned, not awaited; its socket
            # timeout ends the thread shortly after.
            pool.shutdown(wait=False, cancel_futures=True)
        _record_skipped(CHECKS_ROW, "checks ran", bind=bind)
        _last_run_monotonic = time.monotonic()
        return True
    finally:
        _run_lock.release()


def _record_check(service: str, result: Any, bind) -> None:
    if isinstance(result, CheckSkipped):
        _record_skipped(_check_key(service), str(result), bind=bind)
    elif isinstance(result, ScheduledJobsFailing):
        record_outcome(
            service,
            ok=False,
            error=describe_error(service, result),
            source="check",
            details={"jobs": result.jobs},
            bind=bind,
        )
    elif isinstance(result, BaseException):
        logger.warning(f"Health check of {service} failed: {type(result).__name__}")
        record_failure(service, result, source="check", bind=bind)
    else:
        record_outcome(service, ok=True, source="check", details=result, bind=bind)


# ---------------------------------------------------------------------------
# The snapshot the dashboard renders
# ---------------------------------------------------------------------------


def _failing_since(row: ServiceHealth | None) -> datetime | None:
    """When the row's latest outcome is a failure, its time; otherwise None."""
    if row is None or row.last_failure_at is None:
        return None
    if row.last_ok_at is not None and row.last_ok_at > row.last_failure_at:
        return None
    return row.last_failure_at


def _verdict(
    run: ServiceHealth | None, check: ServiceHealth | None = None
) -> tuple[str, str | None]:
    """The status and, when failing, the error that decided it.

    A real failure is cleared only by a later real success. A check failure is
    cleared by a later check success or a later real success.
    """
    if _failing_since(run) is not None:
        return FAILING, run.last_error
    check_failed_at = _failing_since(check)
    if check_failed_at is not None and (
        run is None or run.last_ok_at is None or check_failed_at >= run.last_ok_at
    ):
        return FAILING, check.last_error
    if any(r is not None and r.last_ok_at is not None for r in (run, check)):
        return HEALTHY, None
    return UNKNOWN, None


def _check_view(check: ServiceHealth | None) -> dict[str, Any] | None:
    """The last probe of a service, shown beside its last real outcome."""
    if check is None or check.last_checked_at is None:
        return None
    if check.last_ok_at is None and check.last_failure_at is None:
        ok = None
    else:
        ok = _failing_since(check) is None
    return {
        "at": _iso(check.last_checked_at),
        "ok": ok,
        "error": check.last_error if ok is False else None,
        "note": (check.details or {}).get("note"),
    }


def _entry(
    spec: ServiceSpec,
    run: ServiceHealth | None,
    check: ServiceHealth | None = None,
) -> dict[str, Any]:
    """Top-level times and error are the last real outcome; ``check`` the last probe."""
    status, error = _verdict(run, check)
    details = {**((check.details if check else None) or {})}
    details.update((run.details if run else None) or {})
    if status == FAILING:
        summary = error or "Failing."
    elif status == HEALTHY:
        summary = "Working."
    else:
        summary = details.get("note") or "Not checked yet."
    checked = [r.last_checked_at for r in (run, check) if r and r.last_checked_at]
    return {
        "key": spec.key,
        "label": spec.label,
        "description": spec.description,
        "status": status,
        "summary": summary,
        "last_checked_at": _iso(max(checked)) if checked else None,
        "last_ok_at": _iso(run.last_ok_at) if run else None,
        "last_failure_at": _iso(run.last_failure_at) if run else None,
        "last_error": run.last_error if run else None,
        "source": "run" if run else ("check" if check else None),
        "check": _check_view(check),
        "details": details,
    }


def _inbox_bot_entry(db: Session) -> dict[str, Any]:
    """From the bot's own run records and the error its last run left."""
    from app.config import EMAIL_BOT_ENABLED
    from app.services.email_bot.settings import SETTING_LAST_ERROR, SETTING_MODE
    from app.services.settings_service import get_setting

    spec = SPECS[INBOX_BOT]
    mode = (get_setting(db, SETTING_MODE) or "off").strip().lower()
    last_error = (get_setting(db, SETTING_LAST_ERROR) or "").strip()
    last_run = db.query(EmailBotRun).order_by(EmailBotRun.started_at.desc()).first()
    last_ok = (
        db.query(EmailBotRun)
        .filter(
            EmailBotRun.aborted_reason.is_(None), EmailBotRun.finished_at.isnot(None)
        )
        .order_by(EmailBotRun.started_at.desc())
        .first()
    )
    last_bad = (
        db.query(EmailBotRun)
        .filter(EmailBotRun.aborted_reason.isnot(None))
        .order_by(EmailBotRun.started_at.desc())
        .first()
    )

    details: dict[str, Any] = {"mode": mode, "enabled": EMAIL_BOT_ENABLED}
    if not EMAIL_BOT_ENABLED:
        status = UNKNOWN
        summary = "Turned off (EMAIL_BOT_ENABLED is not true)."
    elif last_error:
        status = FAILING
        summary = _bounded(last_error)
    elif mode == "off":
        status = UNKNOWN
        summary = "Turned off (EMAIL_BOT_MODE is off)."
    elif last_run is not None and last_run.aborted_reason:
        status = FAILING
        summary = _bounded(f"The last run stopped early: {last_run.aborted_reason}")
    elif last_run is None:
        status = UNKNOWN
        summary = "No run recorded yet."
    else:
        status = HEALTHY
        summary = f"Last run processed {last_run.processed} message(s)" + (
            f" with {last_run.errors} error(s)." if last_run.errors else "."
        )
    if last_run is not None:
        details["last_run_errors"] = last_run.errors

    return {
        "key": spec.key,
        "label": spec.label,
        "description": spec.description,
        "status": status,
        "summary": summary,
        "last_checked_at": _iso(last_run.started_at) if last_run else None,
        "last_ok_at": _iso(last_ok.finished_at) if last_ok else None,
        "last_failure_at": _iso(last_bad.started_at) if last_bad else None,
        "last_error": _bounded(last_error) if last_error else None,
        "source": "run",
        "check": None,
        "details": details,
    }


def _weekly_reminder_entry(db: Session) -> dict[str, Any]:
    from app.routers.admin.helpers import get_weekly_reminder_run_health

    spec = SPECS[WEEKLY_REMINDERS]
    health = get_weekly_reminder_run_health(db)
    verdict = health.get("status")
    status = {"ok": HEALTHY, "failed": FAILING, "stale": FAILING}.get(verdict, UNKNOWN)
    if verdict == "stale" and health.get("last_run") is None:
        # A fresh install has never sent one; that is not an outage.
        status = UNKNOWN
    last_run_at = (health.get("last_run") or {}).get("at")
    if last_run_at and not last_run_at.endswith(("Z", "+00:00")):
        last_run_at += "+00:00"
    return {
        "key": spec.key,
        "label": spec.label,
        "description": spec.description,
        "status": status,
        "summary": health.get("message", ""),
        "last_checked_at": last_run_at,
        "last_ok_at": last_run_at if status == HEALTHY else None,
        "last_failure_at": last_run_at if status == FAILING else None,
        "last_error": health.get("message") if status == FAILING else None,
        "source": "run",
        "check": None,
        "details": {"verdict": verdict},
    }


def get_backlog(db: Session, sheets_check: ServiceHealth | None) -> dict[str, Any]:
    """What is waiting on these services, so a silent stall shows as a number."""
    from app.utils.config_helper import ConfigHelper

    awaiting = (
        db.query(VolunteerModel)
        .filter(
            VolunteerModel.is_active.is_(True),
            VolunteerModel.email.contains("@"),
            ~VolunteerModel.email_communications.any(
                EmailCommunicationModel.email_type == "volunteer_confirmation"
            ),
        )
        .order_by(VolunteerModel.created_at.asc())
        .all()
    )
    oldest = awaiting[0].created_at if awaiting else None
    if oldest is not None and oldest.tzinfo is not None:
        oldest = oldest.astimezone(UTC).replace(tzinfo=None)
    stalled = bool(oldest and _now() - oldest > CONFIRMATION_STALL_AFTER)

    pending = None
    pending_as_of = None
    if sheets_check is not None and sheets_check.details:
        pending = sheets_check.details.get("pending_applications")
        pending_as_of = _iso(sheets_check.last_ok_at)

    return {
        "awaiting_confirmation": len(awaiting),
        "awaiting_confirmation_oldest_at": _iso(oldest),
        "awaiting_confirmation_stalled": stalled,
        "pending_applications": pending,
        "pending_applications_as_of": pending_as_of,
        "dry_run": ConfigHelper.get_dry_run(db),
    }


def get_snapshot(db: Session) -> dict[str, Any]:
    """Every service's last known state plus the backlog. Makes no remote call."""
    rows = {row.service: row for row in db.query(ServiceHealth).all()}
    services = []
    for spec in SERVICES:
        try:
            if spec.key == INBOX_BOT:
                services.append(_inbox_bot_entry(db))
            elif spec.key == WEEKLY_REMINDERS:
                services.append(_weekly_reminder_entry(db))
            else:
                services.append(
                    _entry(spec, rows.get(spec.key), rows.get(_check_key(spec.key)))
                )
        except Exception as e:
            logger.error(f"Could not read health of {spec.key}: {type(e).__name__}")
            entry = _entry(spec, None)
            entry["summary"] = "Could not read this service's records."
            services.append(entry)

    counts = {HEALTHY: 0, FAILING: 0, UNKNOWN: 0}
    for entry in services:
        counts[entry["status"]] += 1

    checks_row = rows.get(CHECKS_ROW)
    last_check = checks_row.last_checked_at if checks_row else None
    return {
        "generated_at": _iso(_now()),
        "overall": FAILING
        if counts[FAILING]
        else (HEALTHY if counts[HEALTHY] else UNKNOWN),
        "counts": counts,
        "last_check_at": _iso(last_check),
        "check_stale": last_check is None
        or (_now() - last_check).total_seconds() > CHECK_STALE_AFTER_SECONDS,
        "services": services,
        "backlog": get_backlog(db, rows.get(_check_key(GOOGLE_SHEETS))),
    }
