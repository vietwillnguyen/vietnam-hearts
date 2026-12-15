"""Run inbox-core's evals, on the minimal set when asked, counting the model calls.

The evals run on the free Gemini key first (``--model gemini/gemini-3.5-flash-lite``,
``GEMINI_API_KEY``), which is inbox-core's default too; nothing here defaults to
OpenRouter. When Gemini refuses a call because the key's daily free quota is
spent, and ``OPENROUTER_API_KEY`` is set, that call and every later one for the
same model go to the same model on OpenRouter (``gemini/<name>`` becomes
``openrouter/google/<name>``), and the switch is logged on stderr and in
``--usage-out``. A per-minute limit is not a reason to switch: inbox-core waits
it out. Without an OpenRouter key the quota error stands. A 503, the provider
briefly overloaded, is tried again on the same model, three tries in all.

``python -m inbox_core.evals`` calls ``litellm.completion``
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

LiteLLM reads the keys, ``GEMINI_API_KEY`` and ``OPENROUTER_API_KEY``; this file
only checks whether the OpenRouter one is set, and never prints or writes either.
"""

from __future__ import annotations

import json
import os
import sys
import time
import tomllib
from collections import defaultdict
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

PROVIDER_PREFERENCES = {"data_collection": "deny", "zdr": True}

GEMINI = "gemini/"
UNAVAILABLE_ATTEMPTS = 3
"""Tries of one call while the provider answers 503: a brief overload is not a miss."""
OPENROUTER_GEMINI = "openrouter/google/"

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


def gemini_daily_quota_spent(exc: BaseException) -> bool:
    """Whether Gemini refused because the key's requests for the day are used up."""
    limited = (
        type(exc).__name__ == "RateLimitError"
        or getattr(exc, "status_code", None) == 429
    )
    return limited and "PerDay" in str(exc)


def unavailable(exc: BaseException) -> bool:
    """Whether the provider said it is briefly overloaded (HTTP 503)."""
    return (
        type(exc).__name__ == "ServiceUnavailableError"
        or getattr(exc, "status_code", None) == 503
    )


def with_provider_preferences(
    completion: Callable[..., Any], usage: dict[str, dict[str, int]]
) -> Callable[..., Any]:
    """``completion`` routed Gemini first, then OpenRouter with its preferences, counting tokens.

    The returned function's ``fallbacks`` maps each Gemini model whose daily
    quota ran out to the OpenRouter model it switched to.
    """
    fallbacks: dict[str, str] = {}

    def send(kwargs: dict[str, Any]) -> Any:
        model = str(kwargs.get("model", ""))
        if model.startswith("openrouter/"):
            extra = dict(kwargs.get("extra_body") or {})
            extra["provider"] = {**PROVIDER_PREFERENCES, **extra.get("provider", {})}
            kwargs["extra_body"] = extra
        # inbox-core retries a 429 only; a 503 left to it would score as a refusal.
        for attempt in range(1, UNAVAILABLE_ATTEMPTS + 1):
            try:
                response = completion(**kwargs)
                break
            except Exception as exc:
                if attempt == UNAVAILABLE_ATTEMPTS or not unavailable(exc):
                    raise
                time.sleep(2**attempt)
        counts = usage[model]
        counts["calls"] += 1
        tokens = getattr(response, "usage", None)
        counts["prompt_tokens"] += int(getattr(tokens, "prompt_tokens", 0) or 0)
        counts["completion_tokens"] += int(getattr(tokens, "completion_tokens", 0) or 0)
        return response

    def call(**kwargs: Any) -> Any:
        model = str(kwargs.get("model", ""))
        if model in fallbacks:
            return send({**kwargs, "model": fallbacks[model]})
        try:
            return send(kwargs)
        except Exception as exc:
            if not (model.startswith(GEMINI) and gemini_daily_quota_spent(exc)):
                raise
            if not os.environ.get("OPENROUTER_API_KEY"):
                print(
                    f"run_eval: {model}'s daily Gemini quota is spent and no "
                    "OPENROUTER_API_KEY is set, so there is no fallback",
                    file=sys.stderr,
                )
                raise
            fallback = OPENROUTER_GEMINI + model.removeprefix(GEMINI)
            fallbacks[model] = fallback
            print(
                f"run_eval: {model}'s daily Gemini quota is spent; falling back to "
                f"{fallback} (OpenRouter credit) for the rest of this run",
                file=sys.stderr,
            )
            return send({**kwargs, "model": fallback})

    call.fallbacks = fallbacks  # type: ignore[attr-defined]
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
    route = with_provider_preferences(load_completion(), usage)
    try:
        status = cli.main(args, completion=route)
    finally:
        TriageMetrics.record = record  # type: ignore[method-assign]
        cli.load_golden_set = load
    _write(cases_out, {"cases": cases})
    _write(
        usage_out,
        {
            "fallbacks": route.fallbacks,  # type: ignore[attr-defined]
            "provider_preferences": PROVIDER_PREFERENCES,
            "usage": usage,
        },
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
