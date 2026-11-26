from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from tutor.attempts import Attempt
from tutor.drill import build_queue, due_now, is_clean, reasons
from tutor.problems import Problem, Variant

T0 = datetime(2026, 11, 20, 9, 0)


def problem(pid="sql-100", variants=1):
    return Problem(id=pid, track="sql", topic="t", difficulty="easy", title=pid, prompt="p",
                   hints=("a", "b", "c"), path=Path(f"problems/sql/{pid}.yaml"),
                   tables=("customers",), reference="SELECT 1",
                   variants=tuple(Variant(f"{pid}-v{i}", "vp", "SELECT 1") for i in range(1, variants + 1)))


_ids = iter(range(1, 10_000))


def attempt(pid="sql-100", variant=None, *, day=0, solved=True, first=True, hints=0,
            revealed=False, seconds=120, submissions=1):
    start = T0 + timedelta(days=day)
    return Attempt(next(_ids), pid, variant, "sql", False, start, start, "x" * 40, hints, revealed,
                   submissions, first if submissions else None,
                   start + timedelta(seconds=seconds) if solved else None,
                   float(seconds) if solved else None)


def test_clean_means_first_submit_no_help_under_five_minutes():
    assert is_clean(attempt())
    assert not is_clean(attempt(first=False, submissions=2))
    assert not is_clean(attempt(hints=1))
    assert not is_clean(attempt(revealed=True))
    assert not is_clean(attempt(seconds=301))
    assert not is_clean(attempt(solved=False, submissions=0))


def test_reasons_are_plain_words():
    assert reasons(attempt(first=False, submissions=3, hints=2, revealed=True, seconds=400)) == \
        ("3 submits", "2 hints", "answer revealed", "over 5:00")
    assert reasons(attempt(solved=False, submissions=0)) == ("not solved",)


def test_untried_and_clean_problems_stay_out():
    assert build_queue([problem()], []) == []
    assert build_queue([problem()], [attempt()]) == []


def test_a_miss_offers_an_untried_variant_straight_away():
    [item] = build_queue([problem()], [attempt(hints=1)])
    assert item.kind == "variant" and item.variant_id == "sql-100-v1"
    assert item.due == T0.date() and item.reasons == ("1 hint",) and item.misses == 1


def test_with_no_untried_variant_the_retry_waits_a_day():
    tries = [attempt(hints=1), attempt(variant="sql-100-v1", day=0, first=False, submissions=2)]
    [item] = build_queue([problem()], tries)
    assert item.kind == "retry" and item.variant_id is None  # the original was tried longest ago
    assert item.due == T0.date() + timedelta(days=1) and item.misses == 2
    assert due_now([item], T0.date()) == [] and due_now([item], T0.date() + timedelta(days=1)) == [item]


def test_problem_without_variants_retries_the_original():
    [item] = build_queue([problem(variants=0)], [attempt(revealed=True)])
    assert item.kind == "retry" and item.variant_id is None and item.version_id == "sql-100"


def test_a_clean_solve_on_any_version_clears_it():
    tries = [attempt(hints=2), attempt(variant="sql-100-v1", day=1)]
    assert build_queue([problem()], tries) == []


def test_a_later_miss_puts_it_back():
    tries = [attempt(hints=2), attempt(variant="sql-100-v1", day=1), attempt(day=5, seconds=400)]
    [item] = build_queue([problem()], tries)
    assert item.reasons == ("over 5:00",) and item.misses == 2 and item.kind == "retry"


def test_queue_is_sorted_by_due_date():
    tries = [attempt("sql-100", hints=1, day=3), attempt("sql-200", hints=1, day=0)]
    queue = build_queue([problem("sql-100"), problem("sql-200")], tries)
    assert [i.problem_id for i in queue] == ["sql-200", "sql-100"]
