from __future__ import annotations

import re

import pytest

from tutor.attempts import AttemptLog
from tutor.lessons import LessonError, load_lessons, parse_lesson
from tutor.problems import load_problems
from tutor.skills import load_skills

SKILL_IDS = {s.id for s in load_skills(load_problems())}
LESSONS = load_lessons(SKILL_IDS)
FIRST_SIX = {"py-fundamentals", "py-pandas", "py-debugging", "py-dsa", "sql-joins-basics", "sql-aggregates"}


def test_every_skill_has_a_lesson():
    assert set(LESSONS) == SKILL_IDS
    for lesson in LESSONS.values():
        assert lesson.title and lesson.answers and 2 <= lesson.minutes <= 6, lesson.skill_id


@pytest.mark.parametrize("skill_id", sorted(FIRST_SIX))
def test_every_python_block_runs(skill_id):
    for block in LESSONS[skill_id].code_blocks("python"):
        exec(compile(block, f"<{skill_id}>", "exec"), {})


def test_worked_python_examples_give_the_answers_they_claim():
    ns = {}
    for block in LESSONS["py-fundamentals"].code_blocks("python"):
        exec(block, ns)
    assert ns["count_priorities"](["P1", "p1", "P2 "]) == {"P1": 2, "P2": 1}
    assert ns["count_priorities"]([]) == {}

    ns = {}
    for block in LESSONS["py-dsa"].code_blocks("python"):
        exec(block, ns)
    assert ns["first_duplicate"]([3, 1, 4, 1, 5, 3]) == 1 and ns["first_duplicate"]([1, 2]) is None

    buggy, fixed = LESSONS["py-debugging"].code_blocks("python")
    rows = [{"start": 1, "end": 11}, {"start": 1, "end": None}]
    ns_b, ns_f = {}, {}
    exec(buggy, ns_b)
    exec(fixed, ns_f)
    assert ns_b["average_days"](rows) == -5.0  # the bugs, as the lesson describes them
    assert ns_f["average_days"](rows) == 10 and ns_f["average_days"]([]) is None

    import pandas as pd
    ns = {}
    exec(LESSONS["py-pandas"].code_blocks("python")[0], ns)
    out = ns["tickets_by_priority"](pd.DataFrame({"ticket_id": [1, 2, 3], "priority": ["P1", "p1", "P2 "]}))
    assert sorted(map(tuple, out.values.tolist())) == [("P1", 2), ("P2", 1)]
    assert list(out.columns) == ["priority", "tickets"]


@pytest.mark.parametrize("skill_id", sorted(k for k in LESSONS if k.startswith("sql-")))
def test_every_sql_block_runs_on_the_practice_data(con, skill_id):
    assert LESSONS[skill_id].code_blocks("sql"), f"{skill_id}: a SQL lesson needs a worked SQL example"
    for block in LESSONS[skill_id].code_blocks("sql"):
        assert con.execute(block).fetchall(), f"{skill_id}: a worked example returns no rows"


def test_lesson_numbers_match_the_data(con):
    """The joins lesson quotes 208 customers, 42 without a deployment, 166 with one."""
    text = LESSONS["sql-joins-basics"].answers + LESSONS["sql-joins-basics"].body
    total = con.execute("SELECT count(*) FROM customers").fetchone()[0]
    none = con.execute("SELECT count(*) FROM customers c WHERE NOT EXISTS "
                       "(SELECT 1 FROM deployments d WHERE d.customer_id = c.customer_id)").fetchone()[0]
    some = con.execute("SELECT count(DISTINCT c.customer_id) FROM customers c "
                       "JOIN deployments d ON d.customer_id = c.customer_id").fetchone()[0]
    assert (total, none, some) == (208, 42, 166)
    for n in (208, 42, 166):
        assert re.search(rf"\b{n}\b", text)


def test_bad_lessons_are_rejected(tmp_path):
    with pytest.raises(LessonError, match="first line"):
        parse_lesson("no title", tmp_path / "x.md")
    with pytest.raises(LessonError, match="missing sections"):
        parse_lesson("# T\n**Why it matters:** x\n## The idea\nx\n", tmp_path / "x.md")
    (tmp_path / "nope.md").write_text("# T")
    with pytest.raises(LessonError, match="no skill"):
        load_lessons(SKILL_IDS, tmp_path)


def test_reading_a_lesson_is_remembered(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    assert log.lessons_read() == set()
    log.mark_lesson_read("py-fundamentals")
    log.mark_lesson_read("py-fundamentals")
    assert AttemptLog(tmp_path / "a.duckdb").lessons_read() == {"py-fundamentals"}
