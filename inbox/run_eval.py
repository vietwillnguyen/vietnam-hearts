"""Run inbox-core's evals, on the minimal set when asked, counting the model calls.

The evals run on the free Gemini key (``--model gemini/gemini-3.5-flash-lite``,
``GEMINI_API_KEY``). ``python -m inbox_core.evals`` calls ``litellm.completion``
directly, which does not send OpenRouter's provider routing; the inbox-core demo
sends it from its LiteLLM gateway (``deploy/demo/litellm/config.yaml``). So that
an OpenRouter model, when one is named, is measured on the route the demo runs,
this wrapper passes the same preferences on every OpenRouter call, through the
``completion`` hook the eval CLI takes:

- ``data_collection: deny`` skips providers that store data and may train on it;
- ``zdr: true`` keeps to endpoints with a zero data retention policy.

Everything else is inbox-core's own CLI, unchanged, with the same arguments:

    python inbox/run_eval.py triage --config inbox/client.toml \\
        --golden inbox/golden.toml --model gemini/gemini-3.5-flash-lite \\
        --out triage.json --cases-out triage-cases.json

Three additions, each used only when asked for:

- ``--minimal``: run only the cases ``minimal.toml`` names, from ``golden.toml``;
  the run fails when one of them is not in the set or a category has none.

- ``--cases-out``: each case's expected and actual category and tier (ids and
  category names only), so a must-go-to-a-person case that was auto-answered can
  be named even when it is a ``needs_admin`` one, which the executive gate does
  not cover.
- ``--usage-out``: the model calls made and their tokens, by model.

LiteLLM reads the key, ``GEMINI_API_KEY`` or ``OPENROUTER_API_KEY``; this file
never reads, prints or writes it.
"""

from __future__ import annotations

import json
import sys
import tomllib
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

PROVIDER_PREFERENCES = {"data_collection": "deny", "zdr": True}

MINIMAL = Path(__file__).resolve().with_name("minimal.toml")


def minimal_ids() -> tuple[str, ...]:
    """The case ids ``minimal.toml`` names, in its order."""
    ids = tomllib.loads(MINIMAL.read_text(encoding="utf-8"))["ids"]
    return tuple(ids)


def select_minimal(cases: Sequence[Any], config: Any) -> tuple[Any, ...]:
    """The minimal set's cases out of ``cases``; ``GoldenSetInvalid`` when it is incomplete."""
    from inbox_core.evals.golden import GoldenSetInvalid

    wanted = minimal_ids()
    by_id = {case.id: case for case in cases}
    problems = [
        f"{case_id}: not in the set" for case_id in wanted if case_id not in by_id
    ]
    chosen = tuple(by_id[case_id] for case_id in wanted if case_id in by_id)
    covered = {case.expected_category for case in chosen}
    problems.extend(
        f"category {rule.name!r} has no case in {MINIMAL.name}"
        for rule in config.triage.categories
        if rule.name not in covered
    )
    if problems:
        raise GoldenSetInvalid(
            f"{len(problems)} problem(s) with {MINIMAL.name}:\n  - "
            + "\n  - ".join(problems)
        )
    return chosen


def _take(argv: list[str], flag: str) -> Path | None:
    """Remove ``flag <value>`` from ``argv`` and return the value as a path."""
    if flag not in argv:
        return None
    index = argv.index(flag)
    value = argv[index + 1]
    del argv[index : index + 2]
    return Path(value)


def _write(path: Path | None, payload: object) -> None:
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )


def with_provider_preferences(
    completion: Callable[..., Any], usage: dict[str, dict[str, int]]
) -> Callable[..., Any]:
    """``completion`` with OpenRouter's provider preferences added, counting tokens per model."""

    def call(*args: Any, **kwargs: Any) -> Any:
        model = str(kwargs.get("model", ""))
        if model.startswith("openrouter/"):
            extra = dict(kwargs.get("extra_body") or {})
            extra["provider"] = {**PROVIDER_PREFERENCES, **extra.get("provider", {})}
            kwargs["extra_body"] = extra
        response = completion(*args, **kwargs)
        counts = usage[model]
        counts["calls"] += 1
        tokens = getattr(response, "usage", None)
        counts["prompt_tokens"] += int(getattr(tokens, "prompt_tokens", 0) or 0)
        counts["completion_tokens"] += int(getattr(tokens, "completion_tokens", 0) or 0)
        return response

    return call


def main(argv: Sequence[str] | None = None) -> int:
    """Run one ``inbox_core.evals`` command with the preferences and the three additions."""
    from inbox_core.adapters.litellm import load_completion
    from inbox_core.evals import cli
    from inbox_core.evals.metrics import TriageMetrics

    args = list(sys.argv[1:] if argv is None else argv)
    cases_out = _take(args, "--cases-out")
    usage_out = _take(args, "--usage-out")
    minimal = "--minimal" in args
    if minimal:
        args.remove("--minimal")

    cases: list[dict[str, str]] = []
    record = TriageMetrics.record

    def recording(self: TriageMetrics, **named: str) -> None:
        # The pinned inbox-core scores each case with keyword arguments only
        # (case_id, expected_/actual_ category, tier and language).
        record(self, **named)
        cases.append(dict(named))

    load = cli.load_golden_set

    def minimal_set(path: Any, config: Any, **options: Any) -> tuple[Any, ...]:
        # The whole file is validated first, so the subset keeps its checks.
        return select_minimal(load(path, config, **options), config)

    TriageMetrics.record = recording  # type: ignore[method-assign]
    if minimal:
        cli.load_golden_set = minimal_set
    usage: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    try:
        status = cli.main(
            args, completion=with_provider_preferences(load_completion(), usage)
        )
    finally:
        TriageMetrics.record = record  # type: ignore[method-assign]
        cli.load_golden_set = load
    _write(cases_out, {"cases": cases})
    _write(usage_out, {"provider_preferences": PROVIDER_PREFERENCES, "usage": usage})
    return status


if __name__ == "__main__":
    sys.exit(main())
