"""The minimal eval set (minimal.toml) and run_eval.py's --minimal, offline.

A pull request's evals run only the minimal set, so it must keep every
category and the executive recall gate; these check that without a model call.
"""

from pathlib import Path

import pytest
import run_eval
from inbox_core.config import load_config
from inbox_core.evals import cli
from inbox_core.evals.golden import GoldenSetInvalid, load_golden_set

INBOX = Path(__file__).resolve().parents[1]
CLIENT = INBOX / "client.toml"
GOLDEN = INBOX / "golden.toml"


@pytest.fixture(scope="module")
def config():
    return load_config(CLIENT)


def test_the_minimal_set_names_existing_cases_once_each(config) -> None:
    ids = run_eval.minimal_ids()
    golden = {case.id for case in load_golden_set(GOLDEN, config)}

    assert len(ids) == len(set(ids))
    assert set(ids) <= golden


def test_the_minimal_set_covers_every_category_and_the_executive_gate(config) -> None:
    cases = run_eval.select_minimal(
        load_golden_set(GOLDEN, config, require_every_language=True), config
    )
    categories = {case.expected_category for case in cases}
    executive = {case.expected_category for case in cases if case.is_executive}

    assert categories == {rule.name for rule in config.triage.categories}
    assert executive >= {
        rule.name
        for rule in config.triage.categories
        if rule.escalates_to == "needs_executive"
    }
    assert {case.language for case in cases if case.is_answerable} == {"en", "vi"}
    # One miss keeps groundedness at its 90% gate only with ten or more answers.
    assert len([case for case in cases if case.is_answerable]) >= 10


def test_selecting_from_a_set_without_the_listed_cases_fails(config) -> None:
    casual = load_golden_set(INBOX / "casual.toml", config)

    with pytest.raises(GoldenSetInvalid, match="not in the set"):
        run_eval.select_minimal(casual, config)


def test_minimal_flag_runs_the_cli_on_the_minimal_cases_only(monkeypatch) -> None:
    seen: list[int] = []

    def fake_cli(args, *, completion):
        cases = cli.load_golden_set(
            GOLDEN, load_config(CLIENT), require_every_language=True
        )
        seen.append(len(cases))
        assert "--minimal" not in args
        return 0

    monkeypatch.setattr(cli, "main", fake_cli)
    monkeypatch.setattr(
        "inbox_core.adapters.litellm.load_completion", lambda: lambda **_: None
    )
    original = cli.load_golden_set

    assert run_eval.main(["triage", "--golden", str(GOLDEN), "--minimal"]) == 0
    assert seen == [len(run_eval.minimal_ids())]
    assert cli.load_golden_set is original
