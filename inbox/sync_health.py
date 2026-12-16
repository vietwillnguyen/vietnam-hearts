"""Tell the team on Discord when the nightly knowledge sync needs a person.

The knowledge-sync workflow (.github/workflows/knowledge-sync.yml) runs this
last, whatever the sync, the eval and the merge did:

    python3 inbox/sync_health.py --sync-result success --sync-status 3 \\
        --sources-json "$SOURCES" --pr-number 122 --pr-operation updated \\
        --eval-result success --merge-result success --merge-held false \\
        --open-prs open-prs.json --previous previous/state.json \\
        --state-out state/state.json --run-url "$RUN_URL"

It finds tonight's problems, compares them with the last run's, kept in the
file at ``--previous``, and posts one message to the Discord webhook in
``HEALTH_DISCORD_WEBHOOK_URL`` naming each problem that is new and each one
that cleared, so a problem that lasts a week is posted once, not every night.
The problems:

- The sync failed and wrote nothing.
- A source could not be read, or was skipped for a missing secret, and kept
  its entries from the last sync; or it was read but gave no entries.
- A source has not been read for STALE_DAYS nights in a row.
- The minimal eval did not pass on the sync pull request, or the merge
  declined it or failed.
- The knowledge on main lags its sources: the sync pull request has been open
  STALE_DAYS days or more.
- The Instagram token (``INSTAGRAM_ACCESS_TOKEN``) is no longer valid, or it or
  its data access ends within TOKEN_WARNING_DAYS days, as Graph API's
  debug_token reports.

A check that could not run tonight (the sync failed before reading anything,
GitHub did not list the pull requests, Graph API did not answer) keeps its
problems from the last run as they were: it neither raises nor clears them.

Messages carry fixed phrases, source ids, dates and the run's link only, never
fetched text, a token or the webhook. Without the webhook it prints a warning
and saves nothing, so the problems still open are posted once it is set. The
state is saved (to ``--state-out``) only once the message is posted, so a post
that fails is tried again the next night; exit 1 then, else 0.

It uses the standard library only, so it runs on a bare runner from main's
checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
"""The organisation's timezone (client.toml's delivery.timezone): dates are its days."""

STALE_DAYS = 2
"""Nights after the first one a source may fail, or the sync pull request stay
open, before it counts as stale: a stale alert comes on the third night.

A healthy sync reads every source and merges the night it opens its pull
request, and the first night that goes wrong is already posted as a failed
source or a held merge; the second gives a passing glitch (a site timing out,
a flaky eval) its rerun. A third night in a row means the assistant has stopped
learning, whatever the cause. It is counted in reads and merges, never in how
old the newest post or page change is, so a week with nothing new to post
never alerts."""

TOKEN_WARNING_DAYS = 14
"""How long before the Instagram token or its data access ends to post a warning."""

STATE_VERSION = 1
GRAPH_API = "https://graph.facebook.com/v27.0"
WEBHOOK_VARIABLE = "HEALTH_DISCORD_WEBHOOK_URL"
TOKEN_VARIABLE = "INSTAGRAM_ACCESS_TOKEN"  # noqa: S105 - a variable name
TIMEOUT_SECONDS = 10
ATTEMPTS = 3
DISCORD_LIMIT = 2000
TITLE = "Knowledge sync"

Fetch = Callable[[urllib.request.Request], tuple[int, bytes]]
"""Sends a request and returns its status and body; raises OSError when nothing came back."""


@dataclass(frozen=True)
class Problem:
    """One thing a person should look at, worded with fixed phrases, ids and dates only."""

    key: str
    """``<check>:...``: the check that finds it decides what an unknown result keeps."""
    title: str


def _check(key: str) -> str:
    return key.split(":", 1)[0]


Found = dict[str, dict[str, Problem] | None]
"""Tonight's problems by check: None for a check that could not run."""


@dataclass
class State:
    """What the last run left open, saved between runs."""

    problems: dict[str, dict[str, str]] = field(default_factory=dict)
    """Each open problem's key, with its title and the day it was first found."""
    unread_since: dict[str, str] = field(default_factory=dict)
    """Each source that was not read last time, with the first night it was not."""

    def to_json(self) -> str:
        return json.dumps(
            {
                "version": STATE_VERSION,
                "problems": self.problems,
                "unread_since": self.unread_since,
            },
            indent=2,
            sort_keys=True,
        )

    @classmethod
    def load(cls, path: Path | None) -> State:
        """The saved state, or an empty one when there is none or it cannot be read."""
        if path is None or not path.is_file():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
            return cls()
        problems = data.get("problems")
        unread = data.get("unread_since")
        return cls(
            {
                key: {
                    "title": str(value.get("title", key)),
                    "since": str(value.get("since", "")),
                }
                for key, value in (
                    problems if isinstance(problems, dict) else {}
                ).items()
                if isinstance(value, dict)
            },
            {
                str(key): str(value)
                for key, value in (unread if isinstance(unread, dict) else {}).items()
            },
        )


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def _word(value: str) -> str:
    """A GitHub job result (success, failure, cancelled, skipped) or 'unknown'."""
    return value if re.fullmatch(r"[a-z_]{1,20}", value or "") else "unknown"


def _source_id(value: object) -> str | None:
    """A source id from client.toml, or None for anything that does not look like one."""
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value):
        return value
    return None


def sync_problems(sync_result: str, sync_status: str) -> dict[str, Problem]:
    """The sync job itself: it either synced (whatever its sources did) or wrote nothing."""
    if sync_result == "success":
        return {}
    why = {
        "1": "the secret gate refused the knowledge, so nothing was written",
        "2": "the configuration or the hand-written answers could not be read, "
        "so nothing was written",
    }.get(sync_status, f"its sync job ended with {_word(sync_result)}")
    return {
        "sync:failed": Problem(
            "sync:failed", f"The nightly knowledge sync failed: {why}."
        )
    }


def source_problems(
    report: Mapping[str, Any] | None, unread_since: Mapping[str, str], today: date
) -> tuple[dict[str, Problem] | None, dict[str, str]]:
    """Each source's problems from sync_knowledge.py's --report, and who has gone unread since when.

    None, with ``unread_since`` unchanged, when there is no report to read or the
    secret gate refused the run, since then no source's knowledge was written.
    """
    sources = report.get("sources") if isinstance(report, Mapping) else None
    if not isinstance(sources, list) or report.get("gate_passed") is not True:
        return None, dict(unread_since)
    found: dict[str, Problem] = {}
    unread: dict[str, str] = {}
    for source in sources:
        if not isinstance(source, Mapping):
            continue
        sid = _source_id(source.get("id"))
        if sid is None:
            continue
        state = source.get("state")
        if state in ("failed", "skipped"):
            first = _day(unread_since.get(sid, "")) or today
            unread[sid] = first.isoformat()
            key = f"source:{sid}:{state}"
            what = (
                "could not be read"
                if state == "failed"
                else "was skipped because a secret or setting it needs is missing"
            )
            found[key] = Problem(
                key,
                f"Knowledge source `{sid}` {what}; it kept its entries from the last sync.",
            )
            if (today - first).days >= STALE_DAYS:
                key = f"source:{sid}:stale"
                found[key] = Problem(
                    key,
                    f"Knowledge source `{sid}` has not updated on any night since "
                    f"{first.isoformat()}: its knowledge is going stale.",
                )
        elif state == "read" and source.get("entries") == 0:
            key = f"source:{sid}:empty"
            found[key] = Problem(
                key, f"Knowledge source `{sid}` was read but gave no entries."
            )
    return found, unread


def merge_problems(
    *,
    sync_result: str,
    pr_number: str,
    pr_operation: str,
    eval_result: str,
    merge_result: str,
    merge_held: str,
) -> dict[str, Problem] | None:
    """Whether the sync pull request merged; None when the sync failed before it could open one."""
    if sync_result != "success":
        return None
    if not pr_number or pr_operation == "closed":
        # Nothing changed, or the knowledge matches main again: nothing to merge.
        return {}
    if eval_result != "success":
        problem = Problem(
            "merge:eval-failed",
            f"The minimal eval did not pass on the knowledge pull request "
            f"(result: {_word(eval_result)}), so it was not merged.",
        )
    elif merge_result != "success":
        problem = Problem(
            "merge:failed",
            f"The knowledge pull request could not be merged "
            f"(merge job: {_word(merge_result)}).",
        )
    elif merge_held == "true":
        problem = Problem(
            "merge:held",
            "The knowledge pull request was left open for a person: the auto-merge "
            "declined it, and the run's summary says why.",
        )
    else:
        return {}
    return {problem.key: problem}


def behind_problems(open_prs: object, today: date) -> dict[str, Problem] | None:
    """Whether main lags the sources: the sync pull request open STALE_DAYS days or more.

    ``open_prs`` is ``gh pr list --head knowledge-sync --state open --json
    number,createdAt``; None when it could not be read.
    """
    if not isinstance(open_prs, list):
        return None
    opened = []
    for pr in open_prs:
        stamp = pr.get("createdAt") if isinstance(pr, Mapping) else None
        try:
            opened.append(
                datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                .astimezone(ZONE)
                .date()
            )
        except ValueError:
            continue
    if not opened or (today - min(opened)).days < STALE_DAYS:
        return {}
    since = min(opened).isoformat()
    return {
        "behind:unmerged": Problem(
            "behind:unmerged",
            f"The knowledge on main has not been updated since {since}: "
            "the sync pull request opened that day is still open.",
        )
    }


def token_problems(
    token: str, fetch: Fetch, now: datetime, sleep: Callable[[float], None] = time.sleep
) -> dict[str, Problem] | None:
    """The Instagram token's validity and end dates, from Graph API's debug_token.

    None when the token is not set or Graph API did not answer. The token goes
    in the request only, never in an error or the output.
    """
    if not token:
        return None
    query = urllib.parse.urlencode({"input_token": token})
    request = urllib.request.Request(
        f"{GRAPH_API}/debug_token?{query}",
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        status, body = _with_retries(fetch, request, sleep)
        payload = json.loads(body)
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    invalid = Problem(
        "token:invalid",
        f"The Instagram token is no longer valid: renew `{TOKEN_VARIABLE}`.",
    )
    error = payload.get("error")
    if status != 200 or isinstance(error, dict):
        # 190: Graph API refused the token itself; anything else says nothing about it.
        code = error.get("code") if isinstance(error, dict) else None
        return {invalid.key: invalid} if code == 190 else None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    if data.get("is_valid") is not True:
        return {invalid.key: invalid}
    ends = []
    for name, what in (
        ("data_access_expires_at", "data access"),
        ("expires_at", "token"),
    ):
        stamp = data.get(name)
        if isinstance(stamp, int) and not isinstance(stamp, bool) and stamp > 0:
            ends.append((datetime.fromtimestamp(stamp, UTC), what))
    if not ends:
        return {}
    end, what = min(ends)
    if end - now > timedelta(days=TOKEN_WARNING_DAYS):
        return {}
    day = end.astimezone(ZONE).date().isoformat()
    verb = "ended" if end <= now else "ends"
    return {
        "token:expiring": Problem(
            "token:expiring",
            f"The Instagram token's {what} {verb} on {day}: renew `{TOKEN_VARIABLE}` "
            "before then, or the Instagram source stops updating.",
        )
    }


def transition(
    previous: State, found: Found, unread_since: dict[str, str], today: date
) -> tuple[State, list[Problem], list[tuple[str, str]]]:
    """The state to save, the problems that are new, and the (title, since) of those that cleared.

    A check that could not run (None) keeps its problems from the last run.
    """
    problems: dict[str, dict[str, str]] = {}
    raised: list[Problem] = []
    cleared: list[tuple[str, str]] = []
    for key, saved in previous.problems.items():
        if found.get(_check(key)) is None:
            problems[key] = saved
    for check, current in found.items():
        if current is None:
            continue
        for key, problem in current.items():
            if key in previous.problems:
                problems[key] = previous.problems[key]
            else:
                problems[key] = {"title": problem.title, "since": today.isoformat()}
                raised.append(problem)
        for key, saved in previous.problems.items():
            if _check(key) == check and key not in current:
                cleared.append((saved["title"], saved.get("since", "")))
    return State(problems, unread_since), raised, cleared


def message(
    raised: Sequence[Problem], cleared: Sequence[tuple[str, str]], run_url: str
) -> str:
    """The Discord message: what is new and what cleared, within Discord's length limit."""
    lines = [f"**{TITLE}**" + (": needs a person" if raised else ": recovered")]
    lines += [f"- :warning: {problem.title}" for problem in raised]
    lines += [
        f"- :white_check_mark: Cleared: {title}"
        + (f" (open since {since})" if since else "")
        for title, since in cleared
    ]
    if run_url:
        lines.append(f"Run: <{run_url}>")
    text = "\n".join(lines)
    if len(text) > DISCORD_LIMIT:
        text = (
            text[: DISCORD_LIMIT - 30].rsplit("\n", 1)[0]
            + "\n- ...and more in the run log"
        )
    return text


def _urlopen(request: urllib.request.Request) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 - fixed https URLs
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _with_retries(
    fetch: Fetch,
    request: urllib.request.Request,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, bytes]:
    """``fetch`` again, with backoff, when nothing came back, on 429 or on a 5xx."""
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        try:
            status, body = fetch(request)
        except OSError:
            if last:
                raise
            sleep(2**attempt)
            continue
        if (status == 429 or status >= 500) and not last:
            sleep(_retry_after(body, 2**attempt))
            continue
        return status, body
    raise AssertionError("unreachable")  # pragma: no cover


def _retry_after(body: bytes, default: float) -> float:
    try:
        wait = json.loads(body).get("retry_after")
    except (ValueError, AttributeError):
        return default
    return (
        min(float(wait), 30.0)
        if isinstance(wait, int | float) and wait >= 0
        else default
    )


def post(
    webhook: str, text: str, fetch: Fetch, sleep: Callable[[float], None] = time.sleep
) -> bool:
    """Post ``text`` to the Discord webhook; True when Discord took it. Mentions nobody."""
    body = json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode()
    request = urllib.request.Request(
        webhook,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "User-Agent": "knowledge-sync-health",
        },
    )
    try:
        status, _ = _with_retries(fetch, request, sleep)
    except OSError:
        return False
    return 200 <= status < 300


def _read_json(path: Path | None) -> object:
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inbox/sync_health.py", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--sync-result", default="", help="the sync job's result")
    parser.add_argument(
        "--sync-status", default="", help="sync_knowledge.py's exit status"
    )
    parser.add_argument(
        "--sources-json", default="", help="sync_knowledge.py's --report"
    )
    parser.add_argument(
        "--pr-number", default="", help="the sync pull request's number"
    )
    parser.add_argument(
        "--pr-operation", default="", help="created, updated, closed or none"
    )
    parser.add_argument("--eval-result", default="", help="the eval job's result")
    parser.add_argument("--merge-result", default="", help="the merge job's result")
    parser.add_argument(
        "--merge-held", default="", help="'true' when the merge declined"
    )
    parser.add_argument(
        "--open-prs", type=Path, default=None, help="gh pr list --json output"
    )
    parser.add_argument(
        "--previous", type=Path, default=None, help="the last run's state"
    )
    parser.add_argument(
        "--state-out", type=Path, required=True, help="where to save the state"
    )
    parser.add_argument(
        "--run-url", default="", help="this run's link, for the message"
    )
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    fetch: Fetch = _urlopen,
    now: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Run the command line. Returns the exit status."""
    args = _parser().parse_args(argv)
    env = os.environ if environ is None else environ
    moment = now or datetime.now(UTC)
    today = moment.astimezone(ZONE).date()
    previous = State.load(args.previous)

    try:
        report = json.loads(args.sources_json) if args.sources_json else None
    except ValueError:
        report = None
    sources, unread = source_problems(report, previous.unread_since, today)
    found: Found = {
        "sync": sync_problems(args.sync_result, args.sync_status),
        "source": sources,
        "merge": merge_problems(
            sync_result=args.sync_result,
            pr_number=args.pr_number,
            pr_operation=args.pr_operation,
            eval_result=args.eval_result,
            merge_result=args.merge_result,
            merge_held=args.merge_held,
        ),
        "behind": behind_problems(_read_json(args.open_prs), today),
        "token": token_problems(
            env.get(TOKEN_VARIABLE, "").strip(), fetch, moment, sleep
        ),
    }
    for check, current in found.items():
        if current is None:
            print(f"{check}: could not be checked this time; its last result is kept")
    state, raised, cleared = transition(previous, found, unread, today)
    for problem in raised:
        print(f"new: {problem.title}")
    for title, _ in cleared:
        print(f"cleared: {title}")
    print(f"{len(state.problems)} problems open")

    webhook = env.get(WEBHOOK_VARIABLE, "").strip()
    if not webhook:
        print(
            f"::warning title=Knowledge sync alerts are off::{WEBHOOK_VARIABLE} is not set, "
            "so nothing was posted"
        )
        return 0
    if raised or cleared:
        if not post(webhook, message(raised, cleared, args.run_url), fetch, sleep):
            print(
                "::error title=Knowledge sync alert not posted::Discord did not take the "
                "message; it is tried again on the next run"
            )
            return 1
        print("posted to Discord")
    args.state_out.parent.mkdir(parents=True, exist_ok=True)
    args.state_out.write_text(state.to_json() + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
