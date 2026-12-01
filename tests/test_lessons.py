from __future__ import annotations

import re

import pytest

from tutor.attempts import AttemptLog
from tutor.course import course_lesson_ids
from tutor.lessons import LessonError, load_lessons, parse_lesson
from tutor.problems import load_problems
from tutor.skills import load_skills

SKILLS = load_skills(load_problems())
LESSON_IDS = {s.id for s in SKILLS} | set(course_lesson_ids())
LESSONS = load_lessons(LESSON_IDS)
SKILL_IDS = {s.id for s in SKILLS if not s.path_only}
FIRST_SIX = {"py-fundamentals", "py-pandas", "py-debugging", "py-dsa", "sql-joins-basics", "sql-aggregates"}


def test_every_skill_has_a_lesson():
    assert set(LESSONS) == SKILL_IDS | set(course_lesson_ids())
    for lesson in LESSONS.values():
        assert lesson.title and lesson.answers and 2 <= lesson.minutes <= 6, lesson.skill_id


@pytest.mark.parametrize("skill_id", sorted(FIRST_SIX | {k for k in LESSONS if k.startswith(("f-py-", "e-py-"))}))
def test_every_python_block_runs(skill_id):
    for block in LESSONS[skill_id].code_blocks("python"):
        exec(compile(block, f"<{skill_id}>", "exec"), {})


def test_worked_python_examples_give_the_answers_they_claim():
    ns = {}
    for block in LESSONS["py-fundamentals"].code_blocks("python"):
        exec(block, ns)
    assert ns["count_domains"](["ann@a.com", " Bo@A.com", "cy@b.org "]) == {"a.com": 2, "b.org": 1}
    assert ns["count_domains"]([]) == {}

    ns = {}
    for block in LESSONS["py-dsa"].code_blocks("python"):
        exec(block, ns)
    assert ns["first_unknown"]([3, 1, 4], [1, 3]) == 4 and ns["first_unknown"]([1], [1, 2]) is None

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
    out = ns["customers_by_region"](pd.DataFrame({"customer_id": [1, 2, 3], "region": ["NA", "na", "EMEA "]}))
    assert sorted(map(tuple, out.values.tolist())) == [("EMEA", 1), ("NA", 2)]
    assert list(out.columns) == ["region", "customers"]


@pytest.mark.parametrize("skill_id", sorted(k for k in LESSONS if k.startswith(("sql-", "f-sql-", "e-sql-"))))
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


def test_first_foundation_lessons_say_what_the_code_does(con):
    right, wrong = LESSONS["f-sql-select"].code_blocks("sql")
    for block, n in ((right, 11), (wrong, 31)):
        assert len(con.execute(block).fetchall()) == n
        assert f"returns {n} rows" in LESSONS["f-sql-select"].body
    rows = con.execute(LESSONS["f-sql-sorting"].code_blocks("sql")[0]).fetchall()
    assert len(rows) == 6 and (rows[0][0], str(rows[0][1])) == ("Juniper Analytics", "2026-04-30")
    ns = {}
    exec(LESSONS["f-py-strings"].code_blocks("python")[0], ns)
    assert ns["file_name"](" Q1 Report ", 2026) == "q1_report_2026.csv"


def count(con, sql):
    return len(con.execute(sql).fetchall())


def test_foundation_sql_lessons_quote_the_right_numbers(con):
    blocks = {k: v.code_blocks("sql") for k, v in LESSONS.items() if k.startswith("f-sql-")}
    body = {k: v.body for k, v in LESSONS.items()}
    assert count(con, blocks["f-sql-nulls"][0]) == 52 and "returns 52 rows" in body["f-sql-nulls"]
    assert count(con, "SELECT 1 FROM deployments WHERE seats < 10") == 45 and "45 rows: the 7" in body["f-sql-nulls"]
    assert count(con, blocks["f-sql-case"][0].replace("SELECT invoice_id, amount_usd,", "SELECT DISTINCT")) == 3
    invoices, customers, dated, _ = con.execute(blocks["f-sql-aggregates"][0]).fetchone()
    assert invoices == 1271 and "1271 invoices" in body["f-sql-aggregates"] and customers < invoices / 5
    assert 0 < invoices - dated < 25
    clean, messy = blocks["f-sql-group-by"]
    assert (count(con, clean), count(con, messy)) == (3, 9) and "returns 9 rows" in body["f-sql-group-by"]
    assert count(con, "SELECT DISTINCT UPPER(TRIM(region)) FROM customers") == 4
    having = blocks["f-sql-having"][0]
    assert count(con, having) == 3 and "returns 3 rows" in body["f-sql-having"]
    unfiltered = con.execute(having.replace("WHERE account_manager IS NOT NULL", "")).fetchall()
    assert len(unfiltered) == 4 and (None, 27) in unfiltered
    rows = con.execute(blocks["f-sql-inner-joins"][0]).fetchall()
    assert len({r[0] for r in rows}) == len(rows)
    counts, none = blocks["f-sql-left-joins"]
    got = con.execute(counts).fetchall()
    assert (len(got), count(con, none)) == (19, 7) and sum(n == 0 for _, n in got) == 7
    assert "returns 19 rows. The second returns the 7" in body["f-sql-left-joins"]
    months = con.execute(blocks["f-sql-dates"][0]).fetchall()
    assert len(months) == 3 and str(months[0][0]) == "2026-01-01"


def test_foundation_python_lessons_say_what_the_code_does():
    import pandas as pd

    def load(lesson):
        ns = {}
        for block in LESSONS[lesson].code_blocks("python"):
            exec(block, ns)
        return ns
    f = load("f-py-lists")["total_paid"]
    assert f([10, -4, 5]) == 15 and f([]) == 0
    f = load("f-py-dicts")["visits_by_city"]
    assert f([{"city": "Austin"}, {"city": "Boise"}, {"city": "Austin"}]) == {"Austin": 2, "Boise": 1}
    assert load("f-py-sets")["all_tags"](["b", "a", "b"], ["c", "a"]) == ["a", "b", "c"]
    f = load("f-py-functions")["longest"]
    assert (f([]), f([None]), f(["a", None, "abc"]), f(["", None])) == ("none", "none", "abc", "")
    ns = load("f-py-comprehensions")
    assert ns["result"] == [50, 80]
    assert ns["austin_names"]([{"name": "Ann", "city": " AUSTIN"}, {"name": "Bo", "city": "Boise"}]) == ["ANN"]
    out = load("f-py-pandas-filter")["pro_in_texas"](pd.DataFrame(
        {"name": ["a", "b", "c"], "plan": ["pro", "free", "team"], "state": ["TX", "TX", "CA"]}))
    assert out.to_dict("records") == [{"name": "a", "plan": "pro"}]
    out = load("f-py-pandas-group")["average_order"](pd.DataFrame({"store": ["A"] * 3, "amount": [10, 20, -5]}))
    assert out.to_dict("records") == [{"store": "A", "average": 15}]


def test_bad_lessons_are_rejected(tmp_path):
    with pytest.raises(LessonError, match="first line"):
        parse_lesson("no title", tmp_path / "x.md")
    with pytest.raises(LessonError, match="missing sections"):
        parse_lesson("# T\n**Why it matters:** x\n## The idea\nx\n", tmp_path / "x.md")
    (tmp_path / "nope.md").write_text("# T")
    with pytest.raises(LessonError, match="no skill or path unit"):
        load_lessons(SKILL_IDS, tmp_path)


def test_reading_a_lesson_is_remembered(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    assert log.lessons_read() == set()
    log.mark_lesson_read("py-fundamentals")
    log.mark_lesson_read("py-fundamentals")
    assert AttemptLog(tmp_path / "a.duckdb").lessons_read() == {"py-fundamentals"}
