"""inbox/sync_health.py: which nights alert, once per change, and what the message may say."""

from __future__ import annotations

import json
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sync_health
from sync_health import (
    STALE_DAYS,
    State,
    behind_problems,
    main,
    merge_problems,
    message,
    source_problems,
    token_problems,
)

# 02:40 on 15 December in Ho Chi Minh City, after the 02:17 sync.
NOW = datetime(2026, 12, 14, 19, 40, tzinfo=UTC)
TODAY = NOW.astimezone(sync_health.ZONE).date()
WEBHOOK = "https://discord.com/api/webhooks/123/never-printed-webhook-token"
TOKEN = "EAAG-secret-token-value-never-printed"
RUN_URL = "https://github.com/vietwillnguyen/vietnam-hearts/actions/runs/1"


class Fake:
    """Answers Graph API's debug_token and the Discord webhook, and records each request."""

    def __init__(
        self, *, token: tuple[int, dict] | Exception | None = None, discord=204
    ):
        self.token = token or (
            200,
            {"data": {"is_valid": True, "expires_at": 0, "data_access_expires_at": 0}},
        )
        self.discord = list(discord) if isinstance(discord, list) else [discord]
        self.posts: list[str] = []
        self.graph_calls = 0

    def __call__(self, request: urllib.request.Request) -> tuple[int, bytes]:
        url = request.full_url
        if url.startswith(sync_health.GRAPH_API):
            self.graph_calls += 1
            if isinstance(self.token, Exception):
                raise self.token
            status, body = self.token
            return status, json.dumps(body).encode()
        assert url == WEBHOOK
        self.posts.append(json.loads(request.data)["content"])
        outcome = self.discord.pop(0) if len(self.discord) > 1 else self.discord[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome, b"{}"


def _sources(**states: str | tuple[str, int]) -> str:
    rows = []
    for sid, value in states.items():
        state, entries = value if isinstance(value, tuple) else (value, 3)
        rows.append({"id": sid, "state": state, "entries": entries})
    return json.dumps({"version": 1, "gate_passed": True, "sources": rows})


HEALTHY = {
    "sync_result": "success",
    "sync_status": "0",
    "sources": _sources(answers="read", site="read", drive="read", instagram="read"),
    "pr_number": "",
    "pr_operation": "none",
    "eval_result": "skipped",
    "merge_result": "skipped",
    "merge_held": "",
    "open_prs": [],
}


class Nightly:
    """Runs sync_health.main night after night, carrying the saved state as the workflow does."""

    def __init__(self, tmp_path: Path) -> None:
        self.dir = tmp_path
        self.night = 0
        self.previous: Path | None = None

    def run(
        self,
        *,
        fake: Fake | None = None,
        environ: dict[str, str] | None = None,
        days: int | None = None,
        **overrides,
    ) -> tuple[int, Fake, Path]:
        values = {**HEALTHY, **overrides}
        fake = fake or Fake()
        here = self.dir / f"night-{self.night}"
        here.mkdir()
        argv = [
            "--sync-result", values["sync_result"],
            "--sync-status", values["sync_status"],
            "--sources-json", values["sources"],
            "--pr-number", values["pr_number"],
            "--pr-operation", values["pr_operation"],
            "--eval-result", values["eval_result"],
            "--merge-result", values["merge_result"],
            "--merge-held", values["merge_held"],
            "--state-out", str(here / "state.json"),
            "--run-url", RUN_URL,
        ]  # fmt: skip
        if values["open_prs"] is not None:
            (here / "open-prs.json").write_text(json.dumps(values["open_prs"]))
            argv += ["--open-prs", str(here / "open-prs.json")]
        if self.previous is not None:
            argv += ["--previous", str(self.previous)]
        env = (
            {sync_health.WEBHOOK_VARIABLE: WEBHOOK, sync_health.TOKEN_VARIABLE: TOKEN}
            if environ is None
            else environ
        )
        when = NOW + timedelta(days=self.night if days is None else days)
        status = main(argv, environ=env, fetch=fake, now=when, sleep=lambda _: None)
        state = here / "state.json"
        if state.exists():
            self.previous = state
        self.night += 1
        return status, fake, state


@pytest.fixture
def nights(tmp_path: Path) -> Nightly:
    return Nightly(tmp_path)


# --- which conditions alert -----------------------------------------------------


def test_a_healthy_night_posts_nothing_and_saves_an_empty_state(
    nights: Nightly,
) -> None:
    status, fake, state = nights.run()
    assert status == 0
    assert fake.posts == []
    assert json.loads(state.read_text())["problems"] == {}


@pytest.mark.parametrize(
    ("sync_status", "phrase"),
    [
        ("1", "the secret gate refused the knowledge"),
        ("2", "the hand-written answers could not be read"),
        ("", "its sync job ended with failure"),
    ],
)
def test_a_failed_sync_alerts(nights: Nightly, sync_status: str, phrase: str) -> None:
    _, fake, _ = nights.run(sync_result="failure", sync_status=sync_status, sources="")
    assert len(fake.posts) == 1
    assert "The nightly knowledge sync failed" in fake.posts[0]
    assert phrase in fake.posts[0]
    assert RUN_URL in fake.posts[0]


def test_a_source_that_could_not_be_read_alerts_by_name(nights: Nightly) -> None:
    _, fake, _ = nights.run(
        sync_status="3",
        sources=_sources(answers="read", site="failed", instagram="read"),
    )
    assert len(fake.posts) == 1
    assert "Knowledge source `site` could not be read" in fake.posts[0]
    assert "instagram" not in fake.posts[0]


def test_a_skipped_source_alerts(nights: Nightly) -> None:
    _, fake, _ = nights.run(sources=_sources(answers="read", instagram="skipped"))
    assert "Knowledge source `instagram` was skipped" in fake.posts[0]


def test_a_source_read_with_no_entries_alerts(nights: Nightly) -> None:
    _, fake, _ = nights.run(sources=_sources(answers="read", instagram=("read", 0)))
    assert "`instagram` was read but gave no entries" in fake.posts[0]


@pytest.mark.parametrize(
    ("eval_result", "merge_result", "held", "phrase"),
    [
        ("failure", "success", "true", "The minimal eval did not pass"),
        ("cancelled", "success", "true", "(result: cancelled)"),
        ("success", "failure", "", "could not be merged"),
        ("success", "success", "true", "the auto-merge declined it"),
    ],
)
def test_a_sync_pull_request_that_did_not_merge_alerts(
    nights: Nightly, eval_result: str, merge_result: str, held: str, phrase: str
) -> None:
    _, fake, _ = nights.run(
        pr_number="122",
        pr_operation="updated",
        eval_result=eval_result,
        merge_result=merge_result,
        merge_held=held,
    )
    assert len(fake.posts) == 1
    assert phrase in fake.posts[0]


def test_a_merged_sync_pull_request_posts_nothing(nights: Nightly) -> None:
    _, fake, _ = nights.run(
        pr_number="122",
        pr_operation="created",
        eval_result="success",
        merge_result="success",
        merge_held="false",
    )
    assert fake.posts == []


def test_no_pull_request_means_nothing_to_merge() -> None:
    common = {
        "sync_result": "success",
        "eval_result": "skipped",
        "merge_result": "skipped",
    }
    assert merge_problems(pr_number="", pr_operation="", merge_held="", **common) == {}
    assert (
        merge_problems(pr_number="9", pr_operation="closed", merge_held="", **common)
        == {}
    )


# --- staleness never alerts on a quiet week ----------------------------------------


def test_a_source_goes_stale_on_the_third_night_it_is_not_read(nights: Nightly) -> None:
    failing = {"sync_status": "3", "sources": _sources(answers="read", site="failed")}
    first = nights.run(**failing)[1]
    second = nights.run(**failing)[1]
    third = nights.run(**failing)[1]
    fourth = nights.run(**failing)[1]

    assert "could not be read" in first.posts[0]
    assert second.posts == []
    assert STALE_DAYS == 2
    assert len(third.posts) == 1
    first_day = TODAY.isoformat()
    assert f"`site` has not updated on any night since {first_day}" in third.posts[0]
    assert fourth.posts == []


def test_the_unread_count_survives_a_failed_sync(nights: Nightly) -> None:
    nights.run(sync_status="3", sources=_sources(answers="read", site="failed"))
    nights.run(sync_result="failure", sync_status="", sources="")
    _, fake, _ = nights.run(
        sync_status="3", sources=_sources(answers="read", site="failed")
    )
    assert any("has not updated on any night" in post for post in fake.posts)


def test_a_gate_failure_neither_clears_a_source_nor_resets_its_staleness(
    nights: Nightly,
) -> None:
    failing = {"sync_status": "3", "sources": _sources(answers="read", site="failed")}
    refused = {
        **json.loads(_sources(answers="read", site="read")),
        "gate_passed": False,
    }
    nights.run(**failing)
    _, refused_night, _ = nights.run(
        sync_result="failure", sync_status="1", sources=json.dumps(refused)
    )
    _, fake, _ = nights.run(**failing)
    assert not any("Cleared" in post for post in refused_night.posts)
    first_day = TODAY.isoformat()
    assert any(
        f"`site` has not updated on any night since {first_day}" in post
        for post in fake.posts
    )


def test_a_quiet_week_never_alerts(nights: Nightly) -> None:
    # Nothing new on Instagram or the site: every source reads, nothing changes, no PR.
    for _ in range(10):
        assert nights.run()[1].posts == []


def test_main_lags_once_the_sync_pull_request_is_open_two_days() -> None:
    opened = (NOW - timedelta(days=1)).isoformat().replace("+00:00", "Z")
    assert behind_problems([{"number": 122, "createdAt": opened}], TODAY) == {}
    opened = (NOW - timedelta(days=2)).isoformat().replace("+00:00", "Z")
    found = behind_problems([{"number": 122, "createdAt": opened}], TODAY)
    assert found is not None
    assert "has not been updated since 2026-12-13" in found["behind:unmerged"].title
    assert behind_problems([], TODAY) == {}
    assert behind_problems(None, TODAY) is None


def test_sources_with_no_report_cannot_be_checked() -> None:
    found, unread = source_problems(None, {"site": "2026-12-01"}, TODAY)
    assert found is None
    assert unread == {"site": "2026-12-01"}
    refused = {**json.loads(_sources(site="read")), "gate_passed": False}
    found, unread = source_problems(refused, {"site": "2026-12-01"}, TODAY)
    assert found is None
    assert unread == {"site": "2026-12-01"}


# --- the Instagram token ------------------------------------------------------------


def _token_data(**data) -> tuple[int, dict]:
    return 200, {"data": {"is_valid": True, "expires_at": 0, **data}}


def test_data_access_ending_within_two_weeks_alerts_with_its_date() -> None:
    ends = int((NOW + timedelta(days=10)).timestamp())
    found = token_problems(
        TOKEN, Fake(token=_token_data(data_access_expires_at=ends)), NOW
    )
    assert found is not None
    title = found["token:expiring"].title
    assert "data access ends on 2026-12-25" in title
    assert TOKEN not in title


def test_data_access_ending_later_does_not_alert() -> None:
    ends = int((NOW + timedelta(days=15)).timestamp())
    fake = Fake(token=_token_data(data_access_expires_at=ends))
    assert token_problems(TOKEN, fake, NOW) == {}


def test_a_token_that_expires_soon_alerts_too() -> None:
    ends = int((NOW + timedelta(days=3)).timestamp())
    fake = Fake(
        token=_token_data(expires_at=ends, data_access_expires_at=ends + 999999)
    )
    found = token_problems(TOKEN, fake, NOW)
    assert found is not None and "token ends on" in found["token:expiring"].title


@pytest.mark.parametrize(
    "answer",
    [
        (200, {"data": {"is_valid": False}}),
        (400, {"error": {"code": 190, "message": "Error validating access token"}}),
    ],
)
def test_an_invalid_token_alerts(answer) -> None:
    found = token_problems(TOKEN, Fake(token=answer), NOW, lambda _: None)
    assert found is not None and "token:invalid" in found


@pytest.mark.parametrize(
    "answer", [OSError("down"), (500, {"error": {"code": 1}}), (200, {"nothing": 1})]
)
def test_an_unanswered_token_check_is_unknown(answer) -> None:
    assert token_problems(TOKEN, Fake(token=answer), NOW, lambda _: None) is None


def test_no_token_skips_the_check() -> None:
    fake = Fake()
    assert token_problems("", fake, NOW) is None
    assert fake.graph_calls == 0


def test_the_token_is_sent_to_graph_api_only() -> None:
    seen: list[urllib.request.Request] = []

    def fetch(request: urllib.request.Request) -> tuple[int, bytes]:
        seen.append(request)
        return 200, b'{"data": {"is_valid": true}}'

    token_problems(TOKEN, fetch, NOW)
    assert seen[0].full_url.startswith("https://graph.facebook.com/v27.0/debug_token?")


# --- once per change, and recovery ----------------------------------------------------


def test_a_lasting_problem_posts_once_and_its_recovery_once(nights: Nightly) -> None:
    failing = {"sync_status": "3", "sources": _sources(answers="read", site="failed")}
    first = nights.run(**failing)[1]
    second = nights.run(**failing)[1]
    recovered = nights.run()[1]
    after = nights.run()[1]

    assert len(first.posts) == 1
    assert second.posts == []
    assert len(recovered.posts) == 1
    post = recovered.posts[0]
    assert "recovered" in post
    assert "Cleared: Knowledge source `site` could not be read" in post
    assert f"open since {TODAY.isoformat()}" in post
    assert after.posts == []


def test_a_check_that_could_not_run_neither_raises_nor_clears(nights: Nightly) -> None:
    nights.run(
        sync_status="3",
        sources=_sources(answers="read", site="failed"),
        pr_number="122",
        pr_operation="updated",
        eval_result="failure",
        merge_result="success",
        merge_held="true",
    )
    # The sync itself fails: the source and merge checks have nothing to go on.
    _, fake, state = nights.run(sync_result="failure", sync_status="", sources="")

    assert len(fake.posts) == 1
    assert "The nightly knowledge sync failed" in fake.posts[0]
    assert "Cleared" not in fake.posts[0]
    kept = set(json.loads(state.read_text())["problems"])
    assert kept == {"sync:failed", "source:site:failed", "merge:eval-failed"}


def test_an_unchecked_token_keeps_its_warning(nights: Nightly) -> None:
    ends = int((NOW + timedelta(days=5)).timestamp())
    nights.run(fake=Fake(token=_token_data(data_access_expires_at=ends)))
    _, fake, state = nights.run(fake=Fake(token=OSError("down")))
    assert fake.posts == []
    assert "token:expiring" in json.loads(state.read_text())["problems"]


def test_new_and_cleared_problems_share_one_message(nights: Nightly) -> None:
    nights.run(sync_status="3", sources=_sources(answers="read", site="failed"))
    _, fake, _ = nights.run(
        sources=_sources(answers="read", site="read", drive="failed")
    )
    assert len(fake.posts) == 1
    assert "`drive` could not be read" in fake.posts[0]
    assert "Cleared: Knowledge source `site`" in fake.posts[0]


# --- without the webhook, and when Discord does not take it ----------------------------


def test_without_the_webhook_it_warns_posts_nothing_and_saves_nothing(
    nights: Nightly, capsys
) -> None:
    status, fake, state = nights.run(
        environ={sync_health.TOKEN_VARIABLE: TOKEN},
        sync_status="3",
        sources=_sources(answers="read", site="failed"),
    )
    out = capsys.readouterr().out
    assert status == 0
    assert fake.posts == []
    assert not state.exists()
    assert (
        f"::warning title=Knowledge sync alerts are off::{sync_health.WEBHOOK_VARIABLE}"
        in out
    )


def test_once_the_webhook_is_set_open_problems_are_posted(nights: Nightly) -> None:
    failing = {"sync_status": "3", "sources": _sources(answers="read", site="failed")}
    nights.run(environ={}, **failing)
    _, fake, _ = nights.run(**failing)
    assert len(fake.posts) == 1


def test_a_post_discord_refuses_is_tried_again_next_night(
    nights: Nightly, capsys
) -> None:
    failing = {"sync_status": "3", "sources": _sources(answers="read", site="failed")}
    status, fake, state = nights.run(fake=Fake(discord=400), **failing)
    assert status == 1
    assert not state.exists()
    assert "::error title=Knowledge sync alert not posted::" in capsys.readouterr().out

    status, fake, _ = nights.run(**failing)
    assert status == 0
    assert len(fake.posts) == 1


def test_a_post_is_retried_on_a_server_error_or_rate_limit(nights: Nightly) -> None:
    fake = Fake(discord=[503, 429, 204])
    status, fake, _ = nights.run(
        fake=fake, sync_status="3", sources=_sources(answers="read", site="failed")
    )
    assert status == 0
    assert len(fake.posts) == 3


def test_a_post_that_never_connects_fails_the_step(nights: Nightly) -> None:
    status, _, state = nights.run(
        fake=Fake(discord=OSError("refused")),
        sync_status="3",
        sources=_sources(answers="read", site="failed"),
    )
    assert status == 1
    assert not state.exists()


# --- what a message may say ------------------------------------------------------------


def test_no_secret_is_ever_printed_or_posted(nights: Nightly, capsys) -> None:
    ends = int((NOW + timedelta(days=5)).timestamp())
    _, fake, state = nights.run(
        fake=Fake(token=_token_data(data_access_expires_at=ends)),
        sync_result="failure",
        sync_status="1",
        sources="",
    )
    printed = capsys.readouterr().out + "\n".join(fake.posts) + state.read_text()
    assert TOKEN not in printed
    assert "never-printed" not in printed
    assert fake.posts


def test_a_source_id_that_is_not_one_is_never_posted() -> None:
    report = {
        "gate_passed": True,
        "sources": [
            {"id": "<@everyone> see http://x", "state": "failed", "entries": 1}
        ],
    }
    found, _ = source_problems(report, {}, TODAY)
    assert found == {}


def test_mentions_are_never_parsed() -> None:
    seen: list[bytes] = []

    def fetch(request: urllib.request.Request) -> tuple[int, bytes]:
        seen.append(request.data)
        return 204, b""

    assert sync_health.post(WEBHOOK, "hello", fetch)
    assert json.loads(seen[0])["allowed_mentions"] == {"parse": []}


def test_a_long_message_fits_discord() -> None:
    raised = [sync_health.Problem(f"source:s{i}:failed", "x" * 90) for i in range(40)]
    assert len(message(raised, [], RUN_URL)) <= sync_health.DISCORD_LIMIT


def test_an_unreadable_state_starts_afresh(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("not json")
    assert State.load(path) == State()
    path.write_text(json.dumps({"version": 99, "problems": {"x:y": {}}}))
    assert State.load(path) == State()
