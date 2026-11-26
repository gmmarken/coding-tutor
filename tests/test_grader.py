from __future__ import annotations

from decimal import Decimal

import pytest

from tutor.grader import grade_problem, grade_sql, normalize
from tutor.problems import load_problems

REF = "SELECT * FROM (VALUES ('a', 1), ('b', 2), ('c', 3)) t(k, v)"


@pytest.fixture()
def grade(practice_db):
    def _grade(user, ref=REF, order=False, **kw):
        return grade_sql(user, ref, order, practice_db, **kw)
    return _grade


def test_every_reference_grades_itself_correct(practice_db):
    for p in load_problems():
        if p.track != "sql":
            continue
        assert grade_problem(p, p.reference, db_path=practice_db).correct, p.id
        for v in p.variants:
            assert grade_problem(p, v.reference, v.id, db_path=practice_db).correct, v.id


def test_row_order_ignored_unless_it_matters(grade):
    shuffled = "SELECT * FROM (VALUES ('c', 3), ('a', 1), ('b', 2)) t(k, v)"
    assert grade(shuffled).correct
    r = grade(shuffled, order=True)
    assert not r.correct and "wrong order" in r.summary


def test_column_names_dont_count_but_get_a_note(grade):
    r = grade("SELECT * FROM (VALUES ('a', 1), ('b', 2), ('c', 3)) t(letter, n)")
    assert r.correct and r.notes


def test_wrong_column_count(grade):
    r = grade("SELECT 'a'")
    assert not r.correct and "Expected 2 column(s)" in r.summary


def test_missing_and_extra_rows_are_listed_as_returned(grade):
    r = grade("SELECT * FROM (VALUES ('a', 1), ('b', 2), ('z', 9)) t(k, v)")
    assert not r.correct
    assert r.missing == (("c", 3),) and r.extra == (("z", 9),)  # 3, not 3.0
    assert "Right number of rows (3), but 1 row has different values" in r.summary
    fewer = grade("SELECT * FROM (VALUES ('a', 1), ('b', 2)) t(k, v)")
    assert "Expected 3 rows, you returned 2 rows. 1 row from the answer is missing." == fewer.summary


def test_duplicates_count(grade):
    r = grade("SELECT * FROM (VALUES ('a', 1), ('a', 1), ('b', 2), ('c', 3)) t(k, v)")
    assert not r.correct and "duplicates" in r.summary and r.extra == (("a", 1),)


def test_numbers_compare_at_two_decimals(grade):
    ref = "SELECT 1/3 AS x, 5 AS y, CAST(2.50 AS DECIMAL(5,2)) AS z"
    assert grade("SELECT 0.333, 5.0, 2.5", ref).correct
    assert not grade("SELECT 0.34, 5, 2.5", ref).correct


def test_text_compares_exactly(grade):
    assert not grade("SELECT * FROM (VALUES ('a ', 1), ('b', 2), ('c', 3)) t(k, v)").correct
    assert not grade("SELECT * FROM (VALUES ('A', 1), ('b', 2), ('c', 3)) t(k, v)").correct


def test_nulls_and_lists(grade):
    assert grade("SELECT NULL, [1, 2]", "SELECT NULL, [1.0, 2.0]").correct
    assert not grade("SELECT 0, [1, 2]", "SELECT NULL, [1, 2]").correct


def test_midnight_timestamp_equals_date(grade):
    ref = "SELECT DATE '2026-01-01' AS month"
    assert grade("SELECT date_trunc('month', TIMESTAMP '2026-01-15 10:00')", ref).correct
    assert not grade("SELECT TIMESTAMP '2026-01-01 00:00:01'", ref).correct


def test_refused_or_broken_user_query_is_just_wrong(grade):
    assert "Only SELECT" in grade("DELETE FROM customers").summary
    assert not grade("SELECT nope").correct


def test_too_many_rows_is_reported(grade):
    r = grade("SELECT * FROM usage_events", row_cap=50)
    assert not r.correct and "more than 50 rows" in r.summary


def test_broken_reference_is_the_authors_problem(grade):
    with pytest.raises(RuntimeError, match="reference query is broken"):
        grade("SELECT 1", ref="SELECT nope")


def test_normalize():
    assert normalize(Decimal("1.50")) == normalize(1.5) == 1.5
    assert normalize(-0.0001) == 0.0 and normalize(True) is True
    assert normalize({"b": 1, "a": 2}) == (("a", 2.0), ("b", 1.0))
