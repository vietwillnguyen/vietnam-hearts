"""Decide whether the nightly knowledge-sync pull request may merge on its own.

The knowledge-sync workflow (.github/workflows/knowledge-sync.yml) runs the
minimal eval on the sync pull request's head and then asks this script whether
to merge. It merges only when every check below holds; anything else leaves the
pull request open for a person, and the reason is printed for the job summary.

    python3 inbox/sync_automerge.py --pr pr.json --evaluated-sha <sha> \
        --eval-result success --eval-ran true

pr.json is `gh pr view <n> --json number,state,isDraft,isCrossRepository,
headRefName,baseRefName,headRefOid,changedFiles,files`. Exit 0 means merge,
exit 1 means leave it open, exit 2 means the arguments could not be read.

It uses the standard library only, so it runs on a bare runner from main's
checkout, never from the pull request's own code.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

SYNC_BRANCH = "knowledge-sync"
BASE_BRANCH = "main"
# The only file the sync commits; the sync report is the pull request's body,
# not a file.
ALLOWED_FILES = frozenset({"inbox/knowledge.md"})


@dataclass(frozen=True)
class Decision:
    merge: bool
    reason: str


def decide(pr: dict, evaluated_sha: str, eval_result: str, eval_ran: bool) -> Decision:
    """Merge only a same-repository, open sync pull request whose evaluated head passed."""

    def hold(reason: str) -> Decision:
        return Decision(False, reason)

    if eval_result != "success":
        return hold(
            f"the minimal eval did not pass (result: {eval_result or 'missing'})"
        )
    if not eval_ran:
        return hold(
            "the minimal eval did not run (no GEMINI_API_KEY), so nothing checked this sync"
        )
    if pr.get("headRefName") != SYNC_BRANCH:
        return hold(f"its branch is {pr.get('headRefName')!r}, not {SYNC_BRANCH!r}")
    if pr.get("baseRefName") != BASE_BRANCH:
        return hold(f"it targets {pr.get('baseRefName')!r}, not {BASE_BRANCH!r}")
    if pr.get("isCrossRepository") is not False:
        return hold("it comes from another repository")
    if pr.get("state") != "OPEN":
        return hold(f"it is {str(pr.get('state')).lower()}, not open")
    if pr.get("isDraft") is not False:
        return hold("it is a draft")
    if not evaluated_sha or pr.get("headRefOid") != evaluated_sha:
        return hold(
            "its head moved after the eval ran, so the eval did not check what would merge"
        )

    files = [f.get("path") for f in pr.get("files") or []]
    if not files or pr.get("changedFiles") != len(files):
        return hold("its changed files could not all be listed")
    extra = sorted(set(files) - ALLOWED_FILES)
    if extra:
        return hold("it changes more than the knowledge file: " + ", ".join(extra))

    return Decision(
        True,
        "the minimal eval passed on its head and it changes only the knowledge file",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--pr", required=True, type=Path, help="gh pr view --json output"
    )
    parser.add_argument(
        "--evaluated-sha", default="", help="the commit the eval ran on"
    )
    parser.add_argument("--eval-result", default="", help="the eval job's result")
    parser.add_argument(
        "--eval-ran", default="", help="'true' when the eval actually ran"
    )
    args = parser.parse_args(argv)

    try:
        pr = json.loads(args.pr.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"Left open: the pull request could not be read ({type(exc).__name__}).")
        return 2
    if not isinstance(pr, dict):
        print("Left open: the pull request could not be read.")
        return 2

    decision = decide(pr, args.evaluated_sha, args.eval_result, args.eval_ran == "true")
    print(
        ("Merging: " if decision.merge else "Left open for a person: ")
        + decision.reason
        + "."
    )
    return 0 if decision.merge else 1


if __name__ == "__main__":
    sys.exit(main())
