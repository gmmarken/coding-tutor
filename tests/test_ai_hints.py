"""AI hints, with a fake client: no network, no key, no cost."""
from __future__ import annotations

from types import SimpleNamespace

import anthropic
import pytest

from tutor import ai_hints
from tutor.ai_hints import HintUnavailable, generate, get_hint, leaks
from tutor.problems import load_problems

P = {p.id: p for p in load_problems()}


class FakeClient:
    def __init__(self, text="Look at which customers survive your join.", stop="end_turn", error=None):
        self.calls = []
        self._text, self._stop, self._error = text, stop, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(stop_reason=self._stop,
                               content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text=self._text)])


def ctx(problem_id="sql-001", **over):
    p = P[problem_id]
    base = dict(prompt=p.prompt, tables=p.tables, function=p.function,
                explanation="Join customers to deployments and keep the ones without a match.",
                code="SELECT * FROM customers c JOIN deployments d ON d.customer_id = c.customer_id",
                last_result="Expected 42 rows, you returned 272 rows.")
    base.update(over)
    return p, base


def _error(cls):
    exc = cls.__new__(cls)
    Exception.__init__(exc, "boom")
    exc.status_code = 500
    return exc


def test_request_shape_and_what_the_model_sees():
    p, c = ctx()
    client = FakeClient()
    assert generate(p, level=0, client=client, secret=p.reference, **c) == client._text
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in call["betas"]
    assert call["output_config"] == {"effort": "low"}
    sent = call["messages"][0]["content"]
    assert "Join customers to deployments" in sent and "Expected 42 rows" in sent
    assert "Table customers: customer_id INTEGER" in sent
    assert "Hint level wanted: nudge" in sent
    assert "WHERE d.deployment_id IS NULL" not in sent  # never the reference answer


def test_python_context_names_the_function():
    p, c = ctx("py-001", code="def normalize_name(name):\n    ...", last_result=None)
    client = FakeClient()
    generate(p, level=1, client=client, **c)
    sent = client.calls[0]["messages"][0]["content"]
    assert "Python function named normalize_name" in sent and "Hint level wanted: concept" in sent
    assert "Table " not in sent


@pytest.mark.parametrize("hint, reason", [
    ("Try this:\n```sql\nSELECT 1\n```", "code block"),
    ("You could write SELECT c.customer_id FROM customers and then filter.", "query"),
    ("Start with def normalize_name(name): and go from there.", "code"),
    ("Use `' '.join(name.lower().split()) if name else ''` there.", "code"),
    ("for p in priorities: is the loop you want", "code"),
    ("x" * 600, "too long"),
])
def test_leak_check_blocks_code(hint, reason):
    assert reason in leaks(hint)


@pytest.mark.parametrize("hint", [
    "If you group first (before filtering), what happens to the customers with no tickets?",
    "Which join keeps customers that have no deployment at all? Think about what the other side looks like then.",
    "A LEFT JOIN plus a check for NULL on the right side, or NOT EXISTS, finds rows with no match.",
    "From your explanation, you're counting deployments, but the question counts customers.",
    "Look at the .groupby call and what ends up in the index.",
])
def test_leak_check_allows_coaching_prose(hint):
    assert leaks(hint) is None


def test_leak_check_catches_repeating_the_answer():
    ref = P["sql-001"].reference
    assert "repeats part of the answer" in leaks(
        "Try left join deployments as d on d.customer_id = c.customer_id here", ref)


def test_failures_fall_back_with_a_reason(monkeypatch):
    p, c = ctx()
    cases = [
        (FakeClient(stop="max_tokens"), "stopped early (max_tokens)"),
        (FakeClient(stop="refusal"), "stopped early (refusal)"),
        (FakeClient(text="Write SELECT customer_id FROM customers here"), "held back (contains a query)"),
        (FakeClient(error=_error(anthropic.APIConnectionError)), "couldn't reach the API"),
        (FakeClient(error=_error(anthropic.AuthenticationError)), "credentials were rejected"),
        (FakeClient(error=_error(anthropic.RateLimitError)), "rate limited"),
    ]
    for client, why in cases:
        h = get_hint(p, 0, use_ai=True, client=client, **c)
        assert h.source == "hand-written" and h.text == p.hints[0] and why in h.note, why


def test_skeleton_and_switched_off_are_always_hand_written():
    p, c = ctx()
    client = FakeClient()
    assert get_hint(p, 2, use_ai=True, client=client, **c) == ai_hints.Hint(p.hints[2], "hand-written")
    assert get_hint(p, 0, use_ai=False, client=client, **c).source == "hand-written"
    assert client.calls == []


def test_no_credentials_means_no_call(monkeypatch, tmp_path):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(ai_hints.Path, "home", lambda: tmp_path)
    assert not ai_hints.credentials_present()
    p, c = ctx()
    h = get_hint(p, 0, use_ai=True, **c)
    assert h.source == "hand-written" and h.note == "no Anthropic credentials"


def test_ai_hint_used_when_all_is_well():
    p, c = ctx()
    h = get_hint(p, 1, use_ai=True, client=FakeClient(text="Think anti-join: rows with no match."), **c)
    assert h == ai_hints.Hint("Think anti-join: rows with no match.", "ai")
