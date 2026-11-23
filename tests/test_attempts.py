from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tutor.attempts import AttemptLog, RuleError
from tutor.grader import grade_problem
from tutor.problems import load_problems

EXPLANATION = "Left join customers to deployments and keep rows where no deployment matched."
WRONG = "SELECT customer_id, company_name FROM customers"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 11, 23, 9, 0, 0)

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += timedelta(seconds=seconds)


@pytest.fixture()
def setup(tmp_path, practice_db):
    clock = Clock()
    log = AttemptLog(tmp_path / "attempts.duckdb", now=clock)
    problem = {p.id: p for p in load_problems()}["sql-001"]

    def submit(attempt_id, sql):
        return log.submit(attempt_id, sql, grade_problem(problem, sql, db_path=practice_db))
    return log, problem, clock, submit


def test_full_loop_wrong_then_right(setup):
    log, problem, clock, submit = setup
    aid = log.start(problem)
    clock.advance(30)
    log.explain(aid, EXPLANATION)
    assert log.hint(aid) == 0
    clock.advance(60)
    a = submit(aid, WRONG)
    assert a.submissions == 1 and a.first_submit_correct is False and not a.solved
    clock.advance(90)
    a = submit(aid, problem.reference)
    assert a.solved and a.first_submit_correct is False
    assert a.seconds_to_solve == 180 and a.hints_used == 1 and a.submissions == 2


def test_first_submit_correct_and_resubmits_dont_change_the_solve(setup):
    log, problem, clock, submit = setup
    aid = log.start(problem)
    log.explain(aid, EXPLANATION)
    clock.advance(100)
    assert submit(aid, problem.reference).first_submit_correct is True
    clock.advance(500)
    a = submit(aid, WRONG)
    assert a.first_submit_correct is True and a.seconds_to_solve == 100


def test_must_explain_first(setup):
    log, problem, _, submit = setup
    aid = log.start(problem)
    with pytest.raises(RuleError, match="Explain your approach"):
        submit(aid, problem.reference)
    with pytest.raises(RuleError, match="Explain your approach"):
        log.hint(aid)
    with pytest.raises(RuleError, match="at least 8 words"):
        log.explain(aid, "anti join")


def test_three_hints_max(setup):
    log, problem, _, _ = setup
    aid = log.start(problem)
    log.explain(aid, EXPLANATION)
    assert [log.hint(aid) for _ in range(3)] == [0, 1, 2]
    with pytest.raises(RuleError, match="All three hints"):
        log.hint(aid)


def test_reveal_only_after_a_submit(setup):
    log, problem, _, submit = setup
    aid = log.start(problem)
    log.explain(aid, EXPLANATION)
    with pytest.raises(RuleError, match="Submit at least one"):
        log.reveal(aid)
    submit(aid, WRONG)
    log.reveal(aid)
    assert log.get(aid).revealed


def test_variants_and_history(setup):
    log, problem, _, _ = setup
    first = log.start(problem)
    retry = log.start(problem, variant_id="sql-001-v1", is_retry=True)
    with pytest.raises(ValueError):
        log.start(problem, variant_id="sql-001-v9")
    history = log.history("sql-001")
    assert [a.attempt_id for a in history] == [first, retry]
    assert history[1].variant_id == "sql-001-v1" and history[1].is_retry


def test_log_survives_reopening(tmp_path, setup):
    log, problem, _, _ = setup
    aid = log.start(problem)
    again = AttemptLog(log.path)
    assert again.get(aid).problem_id == "sql-001"
