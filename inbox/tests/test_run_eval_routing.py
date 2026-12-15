"""run_eval.py's model route: free Gemini first, OpenRouter only once Gemini's daily quota is spent."""

from collections import defaultdict
from typing import Any

import pytest
import run_eval

PER_DAY = (
    "You exceeded your current quota. quotaId: "
    "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
)
PER_MINUTE = (
    "You exceeded your current quota. quotaId: "
    "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
)


class RateLimitError(Exception):
    """Shaped like LiteLLM's: its name and an HTTP status."""

    status_code = 429


class Provider:
    """A fake ``completion`` whose Gemini side raises ``gemini_error`` when set."""

    def __init__(self, gemini_error: str | None = None) -> None:
        self.gemini_error = gemini_error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if kwargs["model"].startswith("gemini/") and self.gemini_error:
            raise RateLimitError(self.gemini_error)
        return object()


def _route(provider: Provider) -> tuple[Any, dict[str, Any]]:
    usage: dict[str, Any] = defaultdict(lambda: defaultdict(int))
    return run_eval.with_provider_preferences(provider, usage), usage


def test_gemini_is_called_as_named(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "set")
    provider = Provider()
    call, usage = _route(provider)

    call(model="gemini/gemini-3.5-flash-lite", messages=[])

    assert [c["model"] for c in provider.calls] == ["gemini/gemini-3.5-flash-lite"]
    assert "extra_body" not in provider.calls[0]
    assert usage["gemini/gemini-3.5-flash-lite"]["calls"] == 1


def test_a_spent_daily_quota_falls_back_to_openrouter_for_the_rest_of_the_run(
    monkeypatch, capsys
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "set")
    provider = Provider(PER_DAY)
    call, usage = _route(provider)

    call(model="gemini/gemini-3.5-flash-lite", messages=[])
    call(model="gemini/gemini-3.5-flash-lite", messages=[])

    assert [c["model"] for c in provider.calls] == [
        "gemini/gemini-3.5-flash-lite",
        "openrouter/google/gemini-3.5-flash-lite",
        "openrouter/google/gemini-3.5-flash-lite",
    ]
    assert provider.calls[1]["extra_body"]["provider"] == run_eval.PROVIDER_PREFERENCES
    assert usage["openrouter/google/gemini-3.5-flash-lite"]["calls"] == 2
    assert "gemini/gemini-3.5-flash-lite" not in usage
    logged = capsys.readouterr().err
    assert logged.count("falling back to openrouter/google/gemini-3.5-flash-lite") == 1


def test_a_per_minute_limit_is_left_to_inbox_core_to_wait_out(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "set")
    call, _ = _route(Provider(PER_MINUTE))

    with pytest.raises(RateLimitError):
        call(model="gemini/gemini-3.5-flash-lite", messages=[])


def test_without_an_openrouter_key_the_quota_error_stands(monkeypatch, capsys) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    provider = Provider(PER_DAY)
    call, _ = _route(provider)

    with pytest.raises(RateLimitError):
        call(model="gemini/gemini-3.5-flash-lite", messages=[])
    assert len(provider.calls) == 1
    assert "no OPENROUTER_API_KEY" in capsys.readouterr().err


def test_the_route_remembers_which_models_fell_back(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "set")
    call, _ = _route(Provider(PER_DAY))
    call(model="gemini/gemini-3.5-flash-lite", messages=[])

    assert call.fallbacks == {
        "gemini/gemini-3.5-flash-lite": "openrouter/google/gemini-3.5-flash-lite"
    }


class ServiceUnavailableError(Exception):
    status_code = 503


class Flaky:
    """Fails ``failures`` times with a 503, then answers."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def __call__(self, **kwargs: Any) -> Any:
        self.calls += 1
        if self.calls <= self.failures:
            raise ServiceUnavailableError("The model is overloaded.")
        return object()


def test_a_brief_503_is_retried_on_the_same_model(monkeypatch) -> None:
    monkeypatch.setattr(run_eval.time, "sleep", lambda _: None)
    provider = Flaky(failures=2)
    call, usage = _route(provider)

    call(model="gemini/gemini-3.5-flash-lite", messages=[])

    assert provider.calls == 3
    assert call.fallbacks == {}
    assert usage["gemini/gemini-3.5-flash-lite"]["calls"] == 1


def test_a_lasting_503_is_reported_not_retried_forever(monkeypatch) -> None:
    monkeypatch.setattr(run_eval.time, "sleep", lambda _: None)
    provider = Flaky(failures=99)
    call, _ = _route(provider)

    with pytest.raises(ServiceUnavailableError):
        call(model="gemini/gemini-3.5-flash-lite", messages=[])
    assert provider.calls == run_eval.UNAVAILABLE_ATTEMPTS
