# API Tests

Pytest suite for the Vietnam Hearts API, plus notes on exercising the admin endpoints by hand against a running server.

## Layout

- `conftest.py` - shared fixtures: an in-memory sqlite engine, a `client` fixture wired to it, and mocked Supabase dependencies.
- `test_api.py` - endpoint-level integration tests covering route wiring, admin authentication, and status-code contracts.
- The remaining `test_*.py` files are grouped by feature (schedules, settings, email, logging, migrations, and so on).

## Running the tests

See [Running Tests Locally](../README.md#running-tests-locally) for the standard commands.
To run only the endpoint integration tests:

```bash
uv run pytest tests/test_api.py -v
```

The suite is self-contained.
It uses an in-memory sqlite database and mocks Supabase, Google Sheets, and email, so no `.env` file, network access, or gcloud login is needed.

## Exercising an endpoint by hand

Admin endpoints authenticate the same way Cloud Scheduler does: an `apikey` header carrying the value of `SUPABASE_SECRET_KEY`.
That key resolves to the service account identity, which must also be listed in `ADMIN_EMAILS` (or exist as an admin user in the database) or the request is rejected with `403` - see [Service Account Setup](../docs/SERVICE_ACCOUNT_SETUP.md).

`tools/api_tester.py` wraps this up as a CLI, reading `SUPABASE_SECRET_KEY` from `.env`:

```bash
# API_URL defaults to the PRODUCTION service, so always set it explicitly
API_URL=http://localhost:8080 uv run python tools/api_tester.py rotate-schedule
API_URL=http://localhost:8080 uv run python tools/api_tester.py all
```

Leave `--auth-type` at its `supabase` default; the `gcloud` option mints an OIDC token, which no longer matches any server-side auth path and always yields `401`.

For anything the tool does not have a mapping for, such as `sync-cron-schedules`, call the endpoint directly:

```bash
curl -X POST http://localhost:8080/admin/sync-cron-schedules \
  -H "apikey: $SUPABASE_SECRET_KEY"
```

A `401` means the key is missing, malformed, or does not match the server's `SUPABASE_SECRET_KEY`.
A `403` means the key was accepted but its identity is not an admin.

## Available Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/admin/health` | GET | Health check across database, Google Sheets, and email service connectivity; also degrades when the last weekly-reminder run is not `ok` or a service in `/admin/service-health` reads `failing` (reported under `services.recorded_outcomes`) |
| `/admin/service-health` | GET | Each external service's last known state (`healthy`, `failing`, `unknown`) from recorded real outcomes and checks, plus the confirmation backlog. Makes no remote call |
| `/admin/service-health/check` | POST | Run the cheap, side-effect-free service checks, then return the same snapshot. A run within the last minute is reused unless `force=true` |
| `/admin/send-confirmation-emails` | POST | Process and send confirmation emails to new volunteers |
| `/admin/sync-volunteers` | POST | Sync volunteers from Google Sheets signup form |
| `/admin/send-weekly-reminders` | POST | Send weekly reminder emails to subscribed volunteers active within the last `REMINDER_ACTIVE_WEEKS` weeks (`0`, the default, disables the window) over one shared SMTP session (skipped if no class has an open volunteer slot). Resumable: each outcome is recorded as it happens and volunteers already sent this week's reminder are not sent it again, so a run cut off at the request deadline can be re-run; a successful send under DRY_RUN is recorded `dry_run`, and every bulk row written under DRY_RUN carries a dry-run template stamp whatever its outcome, so none counts as sent. Answers `partial` when some sends failed, with per-run counts in `details` |
| `/admin/weekly-reminder-health` | GET | Report the last bulk weekly-reminder run per recipient (`ok`, `failed`, `stale`, or `dry_run` while DRY_RUN is on) and whether one is overdue, since Cloud Scheduler only keeps the most recent attempt |
| `/admin/rotate-schedule` | POST | Sync schedule sheets so the current week plus N-1 future weeks are visible, in order, each protected against accidental edits. The current week is the one in progress from Monday to Thursday, and the coming one from Friday, so volunteers can sign up for next week ahead of time. Idempotent, so it is safe to run hourly. Answers `502` (with the full per-sheet detail) if any sheet was skipped, so a partial reconciliation is never recorded as a successful run |
| `/admin/prune-system-logs` | POST | Delete `system_logs` rows older than `LOG_RETENTION_DAYS` (default 30) and report how many went. Idempotent; run daily by the `prune-system-logs` Cloud Scheduler job |
| `/admin/sync-cron-schedules` | POST | Apply the `CRON_*` settings to their Cloud Scheduler jobs (cadence only; never touches job credentials) |
| `/admin/email-bot/poll` | POST | Poll the volunteer inbox once: settle what happened to earlier drafts (sent unchanged, edited, deleted), then label every new mail, draft answers (or, in `auto`, send them under the caps), forward escalations. Refuses to run if the Gmail grant cannot resolve the inbox address. Does nothing unless `EMAIL_BOT_ENABLED` is true and the `EMAIL_BOT_MODE` setting is not `off`. Idempotent; a concurrent retry answers `200` with `already_running`. Setup: [`docs/GMAIL_BOT_SETUP.md`](../docs/GMAIL_BOT_SETUP.md) |
| `/admin/email-bot/sync-knowledge-base` | POST | Re-ingest the curated knowledge-base doc named by the `KNOWLEDGE_BASE_DOC_ID` setting (`400` if unset, `502` if the sync fails or yields zero chunks). Only a successful sync records `KNOWLEDGE_BASE_LAST_SYNC` and `KNOWLEDGE_BASE_CHUNKS` |
| `/admin/email-bot/runs` | GET | Recent inbox polls, newest first, with per-run counters including `capped` (sends a cap turned into drafts) (`limit`, default 20, max 100) |
| `/admin/email-bot/metrics` | GET | Draft-acceptance rate per answer path, each with its gate from `app/services/email_bot/gates.py`, deciding-versus-shadow classifier agreement, what the daily and per-sender send caps have left today, and knowledge-base freshness (last sync, chunk count, stale after 36 hours) |
| `/admin/email-bot/escalations` | GET | Threads the bot handed over and nobody has resumed (`limit`, default 50, max 200) |
| `/admin/email-bot/conversations/{id}/resume` | POST | Hand a paused thread back to the bot; the only way out of a manual pause |

## Troubleshooting

### Tests fail on import

Run `uv sync` to install the dev dependency group (pytest, pytest-cov, ruff), then re-run from the project root.

### A manual request returns 401 or 403

1. Confirm the `apikey` value matches the running server's `SUPABASE_SECRET_KEY` exactly (a rotated key is the usual cause).
2. Confirm the service account email is in `ADMIN_EMAILS` and restart the application after changing it.

### Cannot connect to the API

1. Check the server is running: `curl http://localhost:8080/docs`.
2. Check the port matches the one `./run.sh` reported (default 8080).
