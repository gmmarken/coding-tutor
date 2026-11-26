from __future__ import annotations

from datetime import date, timedelta

from tests.test_drill import T0, attempt, problem
from tutor.progress import compute, proof_log, streaks, weakest

TODAY = T0.date()


def test_streaks():
    d = TODAY
    assert streaks(set(), d) == (0, 0)
    assert streaks({d, d - timedelta(1), d - timedelta(2)}, d) == (3, 3)
    # practised yesterday but not yet today: the streak is still alive
    assert streaks({d - timedelta(1), d - timedelta(2)}, d) == (2, 2)
    # a missed day breaks it; the longest run is remembered
    assert streaks({d - timedelta(2), d - timedelta(5), d - timedelta(6), d - timedelta(7)}, d) == (0, 3)


def test_overall_and_by_topic_numbers():
    p1, p2 = problem("sql-100"), problem("sql-200")
    p2 = p2.__class__(**{**p2.__dict__, "topic": "windows/lag", "difficulty": "medium"})
    tries = [
        attempt("sql-100", day=0, seconds=100),                               # clean
        attempt("sql-100", day=1, hints=1, seconds=200),                      # first try, not clean
        attempt("sql-200", day=1, first=False, submissions=2, seconds=400),   # over target
        attempt("sql-200", day=1, solved=False, submissions=0),               # abandoned: ignored
    ]
    prog = compute([p1, p2], tries, TODAY + timedelta(days=1))
    o = prog.overall
    assert (o.attempts, o.solved, o.first_try, o.clean, o.under_target, o.hints) == (3, 3, 2, 1, 2, 1)
    assert o.median_seconds == 200
    assert [(g.name, g.attempts) for g in prog.by_topic] == [("t", 2), ("windows/lag", 1)]
    assert [g.name for g in prog.by_difficulty] == ["easy", "medium"]
    assert (prog.problems_tried, prog.problems_clean, prog.days_practiced) == (2, 1, 2)
    assert (prog.current_streak, prog.longest_streak) == (2, 2)
    assert prog.queue_size == 2  # sql-100's latest wasn't clean; neither was sql-200's


def test_weakest_needs_two_attempts():
    tries = [attempt("sql-100", hints=1), attempt("sql-100", day=1, hints=1), attempt("sql-200")]
    prog = compute([problem("sql-100"), problem("sql-200")], tries, TODAY)
    assert [g.name for g in weakest(prog)] == ["t"]


def test_proof_log_has_the_numbers_and_no_code():
    tries = [attempt(seconds=95), attempt(day=1, hints=2, seconds=330)]
    text = proof_log(compute([problem()], tries, TODAY + timedelta(days=1)), date(2026, 11, 21))
    assert text.startswith("# Coding tutor: practice log (2026-11-21)")
    assert "2 day(s) practiced" in text and "1 of 1 problems tried" in text
    assert "right on the first submit 100%" in text and "clean 50%" in text
    assert "| t | 2 | 100% | 50% | 50% |" in text
    assert "SELECT" not in text


def test_empty_log():
    text = proof_log(compute([problem()], [], TODAY), TODAY)
    assert "No graded attempts yet." in text
