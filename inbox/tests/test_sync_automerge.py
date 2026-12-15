"""The knowledge-sync pull request merges on its own only when its evaluated head passed and it changes nothing but the knowledge."""

import json

import pytest
from sync_automerge import decide, main

SHA = "a" * 40


def _pr(**overrides) -> dict:
    pr = {
        "number": 122,
        "state": "OPEN",
        "isDraft": False,
        "isCrossRepository": False,
        "headRefName": "knowledge-sync",
        "baseRefName": "main",
        "headRefOid": SHA,
        "changedFiles": 1,
        "files": [{"path": "inbox/knowledge.md", "additions": 3, "deletions": 1}],
    }
    pr.update(overrides)
    return pr


def test_a_passing_eval_on_a_knowledge_only_sync_merges() -> None:
    assert decide(_pr(), SHA, "success", True).merge


@pytest.mark.parametrize("result", ["failure", "cancelled", "skipped", ""])
def test_an_eval_that_did_not_pass_leaves_it_open(result) -> None:
    decision = decide(_pr(), SHA, result, True)
    assert not decision.merge
    assert "did not pass" in decision.reason


def test_an_eval_that_skipped_for_want_of_a_key_leaves_it_open() -> None:
    # inbox-evals.yml passes, without running, when GEMINI_API_KEY is not set.
    decision = decide(_pr(), SHA, "success", False)
    assert not decision.merge
    assert "did not run" in decision.reason


def test_a_file_besides_the_knowledge_leaves_it_open() -> None:
    files = [{"path": "inbox/knowledge.md"}, {"path": ".github/workflows/deploy.yml"}]
    decision = decide(_pr(files=files, changedFiles=2), SHA, "success", True)
    assert not decision.merge
    assert ".github/workflows/deploy.yml" in decision.reason


def test_a_file_list_cut_short_leaves_it_open() -> None:
    # gh lists at most 100 files; an unlisted file must not slip through.
    assert not decide(_pr(changedFiles=101), SHA, "success", True).merge
    assert not decide(_pr(files=[], changedFiles=0), SHA, "success", True).merge


def test_a_head_that_moved_after_the_eval_leaves_it_open() -> None:
    decision = decide(_pr(headRefOid="b" * 40), SHA, "success", True)
    assert not decision.merge
    assert "moved" in decision.reason
    assert not decide(_pr(), "", "success", True).merge


@pytest.mark.parametrize(
    "overrides",
    [
        {"headRefName": "feature/knowledge"},
        {"baseRefName": "develop"},
        {"isCrossRepository": True},
        {"isCrossRepository": None},
        {"state": "MERGED"},
        {"state": "CLOSED"},
        {"isDraft": True},
    ],
)
def test_only_the_open_same_repository_sync_pull_request_into_main_merges(
    overrides,
) -> None:
    assert not decide(_pr(**overrides), SHA, "success", True).merge


def test_the_command_exits_0_to_merge_and_1_to_leave_it_open(tmp_path, capsys) -> None:
    pr = tmp_path / "pr.json"
    pr.write_text(json.dumps(_pr()), encoding="utf-8")
    args = ["--pr", str(pr), "--evaluated-sha", SHA, "--eval-ran", "true"]

    assert main([*args, "--eval-result", "success"]) == 0
    assert capsys.readouterr().out.startswith("Merging: ")
    assert main([*args, "--eval-result", "failure"]) == 1
    assert capsys.readouterr().out.startswith("Left open for a person: ")


def test_an_unreadable_pull_request_leaves_it_open(tmp_path) -> None:
    pr = tmp_path / "pr.json"
    pr.write_text("not json", encoding="utf-8")
    assert (
        main(["--pr", str(pr), "--eval-result", "success", "--eval-ran", "true"]) == 2
    )
    assert (
        main(["--pr", str(tmp_path / "absent.json"), "--eval-result", "success"]) == 2
    )
