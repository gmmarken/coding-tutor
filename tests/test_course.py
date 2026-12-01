from __future__ import annotations


import duckdb
import pytest
import yaml

from tests.test_skills import BY_ID, P, S, att
from tutor.attempts import AttemptLog
from tutor.course import CourseError, course_lesson_ids, course_state, load_course, next_in_unit, pick_version
from tutor.drill import is_clean, reasons
from tutor.grader import grade_problem
from tutor.lessons import load_lessons
from tutor.pyrunner import grade_python

LESSONS = load_lessons({s.id for s in S} | set(course_lesson_ids()))
UNITS = load_course(P, set(LESSONS))
F = [u for u in UNITS if u.stage == "foundation"]
E = [u for u in UNITS if u.stage == "execution"]


def state(attempts=(), read=(), skipped=()):
    return course_state(UNITS, list(attempts), set(read), set(skipped))


def pass_unit(u, **kw):
    return [att(x.ref, **kw) for x in u.problem_steps]


# --- the map ------------------------------------------------------------------------------

def test_foundation_units_have_a_lesson_and_start_easy():
    for u in F:
        assert u.steps[0].kind == "lesson"
        assert {BY_ID[x.ref].difficulty for x in u.problem_steps} == {"easy"}, u.id


def test_path_lessons_are_listed_in_order():
    assert course_lesson_ids() == [u.lesson for u in UNITS if u.lesson]
    assert course_lesson_ids()[:3] == ["f-sql-select", "f-py-strings", "f-sql-sorting"]


# Each Foundation check must catch the mistake its lesson warns about.
NAIVE_SQL = [
    ("sql-037", None, "SELECT deployment_id, product, seats FROM deployments WHERE status = 'live' AND "
     "environment = 'prod' AND seats >= 100 AND product = 'Atlas' OR product = 'Beacon'"),
    ("sql-037", None, "SELECT deployment_id, product, seats FROM deployments WHERE status = 'live' AND "
     "environment = 'prod' AND seats > 100 AND product IN ('Atlas', 'Beacon')"),
    ("sql-037", "sql-037-v1", "SELECT deployment_id, product, seats FROM deployments WHERE product = 'Beacon' OR "
     "product = 'Compass' AND status = 'live' AND environment = 'staging' AND seats <= 25"),
    ("sql-037", "sql-037-v1", "SELECT deployment_id, product, seats FROM deployments WHERE status = 'live' AND "
     "environment = 'staging' AND product IN ('Beacon', 'Compass') AND seats < 25"),
    ("sql-038", None, "SELECT deployment_id, seats, started_at FROM deployments WHERE product = 'Compass' AND "
     "status = 'live' AND environment = 'prod' ORDER BY seats, started_at DESC, deployment_id LIMIT 10"),
    ("sql-038", None, "SELECT deployment_id, seats, started_at FROM deployments WHERE product = 'Compass' AND "
     "status = 'live' AND environment = 'prod' ORDER BY seats DESC, started_at, deployment_id LIMIT 10"),
    ("sql-038", None, "SELECT deployment_id, seats, started_at FROM deployments WHERE product = 'Compass' AND "
     "status = 'live' AND environment = 'prod' LIMIT 10"),
    ("sql-038", "sql-038-v1", "SELECT ticket_id, category, opened_at FROM tickets WHERE status = 'open' "
     "ORDER BY category, opened_at, ticket_id LIMIT 12"),
    ("sql-038", "sql-038-v1", "SELECT ticket_id, category, opened_at FROM tickets WHERE status = 'open' "
     "ORDER BY category DESC, opened_at DESC, ticket_id LIMIT 12"),
    # NULLs: a plain "not equal" drops them; = NULL never matches; they need a label
    ("sql-039", None, "SELECT customer_id, COALESCE(account_manager, 'Unassigned') FROM customers "
     "WHERE account_manager <> 'Avery Chen'"),
    ("sql-039", None, "SELECT customer_id, COALESCE(account_manager, 'Unassigned') FROM customers "
     "WHERE account_manager <> 'Avery Chen' OR account_manager = NULL"),
    ("sql-039", None, "SELECT customer_id, account_manager FROM customers "
     "WHERE account_manager <> 'Avery Chen' OR account_manager IS NULL"),
    ("sql-039", "sql-039-v1", "SELECT customer_id, COALESCE(industry, 'unknown') FROM customers "
     "WHERE industry <> 'retail'"),
    # CASE: NULL falls into ELSE; tests in the wrong order; the edge value
    ("sql-040", None, "SELECT deployment_id, CASE WHEN seats < 25 THEN 'small' WHEN seats < 100 THEN 'medium' "
     "ELSE 'large' END FROM deployments"),
    ("sql-040", None, "SELECT deployment_id, CASE WHEN seats IS NULL THEN 'unknown' WHEN seats < 100 THEN 'medium' "
     "WHEN seats < 25 THEN 'small' ELSE 'large' END FROM deployments"),
    ("sql-040", None, "SELECT deployment_id, CASE WHEN seats IS NULL THEN 'unknown' WHEN seats <= 25 THEN 'small' "
     "WHEN seats <= 100 THEN 'medium' ELSE 'large' END FROM deployments"),
    ("sql-040", "sql-040-v1", "SELECT customer_id, CASE WHEN industry IN ('healthcare', 'public sector', "
     "'financial services') THEN 'regulated' ELSE 'commercial' END FROM customers"),
    # aggregates: rows aren't customers; missing isn't zero
    ("sql-041", None, "SELECT COUNT(*), COUNT(customer_id), COUNT(closed_at), MAX(opened_at) FROM tickets "
     "WHERE category = 'outage'"),
    ("sql-041", None, "SELECT COUNT(*), COUNT(DISTINCT customer_id), COUNT(*), MAX(opened_at) FROM tickets "
     "WHERE category = 'outage'"),
    ("sql-041", "sql-041-v1", "SELECT COUNT(*), COUNT(DISTINCT customer_id), SUM(seats), "
     "ROUND(AVG(COALESCE(seats, 0)), 1) FROM deployments WHERE product = 'Atlas' AND status = 'live' "
     "AND environment = 'prod'"),
    ("sql-041", "sql-041-v1", "SELECT COUNT(*), COUNT(customer_id), SUM(seats), ROUND(AVG(seats), 1) "
     "FROM deployments WHERE product = 'Atlas' AND status = 'live' AND environment = 'prod'"),
    # GROUP BY: a messy key, and cleaning it only in the SELECT
    ("sql-042", None, "SELECT priority, COUNT(*), COUNT(DISTINCT customer_id) FROM tickets GROUP BY priority"),
    ("sql-042", None, "SELECT UPPER(TRIM(tickets.priority)) AS p, COUNT(*), COUNT(DISTINCT customer_id) FROM tickets "
     "GROUP BY tickets.priority"),
    ("sql-042", None, "SELECT UPPER(TRIM(priority)), COUNT(*), COUNT(customer_id) FROM tickets "
     "GROUP BY UPPER(TRIM(priority))"),
    ("sql-042", "sql-042-v1", "SELECT region, COUNT(*), COUNT(DISTINCT account_manager) FROM customers "
     "WHERE plan_tier = 'growth' GROUP BY region"),
    ("sql-042", "sql-042-v1", "SELECT UPPER(TRIM(region)), COUNT(*), COUNT(account_manager) FROM customers "
     "WHERE plan_tier = 'growth' GROUP BY UPPER(TRIM(region))"),
    # HAVING: the row filter left out, the wrong edge, a row filter where a total is meant
    ("sql-043", None, "SELECT customer_id, COUNT(*) FROM tickets GROUP BY customer_id HAVING COUNT(*) >= 2"),
    ("sql-043", None, "SELECT customer_id, COUNT(*) FROM tickets WHERE status = 'open' GROUP BY customer_id "
     "HAVING COUNT(*) > 2"),
    ("sql-043", "sql-043-v1", "SELECT customer_id, SUM(amount_usd) FROM invoices WHERE status = 'open' "
     "AND amount_usd >= 10000 GROUP BY customer_id"),
    # joins: the shared id in place of the exact one; keeping rows with no partner
    ("sql-044", None, "SELECT t.ticket_id, d.product, d.environment FROM tickets t JOIN deployments d "
     "ON d.customer_id = t.customer_id WHERE t.category = 'outage'"),
    ("sql-044", None, "SELECT t.ticket_id, d.product, d.environment FROM tickets t LEFT JOIN deployments d "
     "ON d.deployment_id = t.deployment_id WHERE t.category = 'outage'"),
    ("sql-044", "sql-044-v1", "SELECT d.deployment_id, c.company_name, d.product FROM deployments d JOIN customers c "
     "ON c.customer_id = d.deployment_id WHERE d.status = 'live' AND d.environment = 'staging'"),
    ("sql-044", "sql-044-v1", "SELECT d.deployment_id, c.company_name, d.product FROM deployments d LEFT JOIN "
     "customers c ON c.customer_id = d.customer_id WHERE d.status = 'live' AND d.environment = 'staging'"),
    # LEFT JOIN: COUNT(*), and a condition in WHERE that belongs in ON
    *[(pid, vid, f"SELECT c.customer_id, {cnt} FROM customers c LEFT JOIN {table} x ON x.customer_id = c.customer_id"
       f" {on} x.status = '{status}' {where} c.plan_tier = '{tier}' GROUP BY c.customer_id")
      for pid, vid, table, key, status, tier in (
          ("sql-045", None, "deployments", "deployment_id", "live", "enterprise"),
          ("sql-045", "sql-045-v1", "tickets", "ticket_id", "open", "growth"))
      for cnt, on, where in (("COUNT(*)", "AND", "WHERE"), (f"COUNT(x.{key})", "WHERE", "AND"))],
    # anti-join: "has one that isn't open" isn't "has none open"; the condition in WHERE
    *[(pid, vid, f"SELECT DISTINCT c.customer_id, c.company_name FROM customers c {rest} AND c.plan_tier = '{tier}'")
      for pid, vid, table, key, status, tier in (
          ("sql-046", None, "tickets", "ticket_id", "open", "enterprise"),
          ("sql-046", "sql-046-v1", "deployments", "deployment_id", "live", "growth"))
      for rest in (f"JOIN {table} x ON x.customer_id = c.customer_id WHERE x.status <> '{status}'",
                   f"LEFT JOIN {table} x ON x.customer_id = c.customer_id WHERE x.{key} IS NULL",
                   f"LEFT JOIN {table} x ON x.customer_id = c.customer_id WHERE x.status = '{status}' "
                   f"AND x.{key} IS NULL")],
    # dates: BETWEEN loses the last day; the wrong date column
    *[(pid, vid, f"SELECT date_trunc('month', {a}), COUNT(*) FROM tickets WHERE {b} GROUP BY 1 ORDER BY 1")
      for pid, vid, a, b in (
          ("sql-047", None, "opened_at", "opened_at BETWEEN '2026-04-01' AND '2026-06-30'"),
          ("sql-047", None, "closed_at", "closed_at >= '2026-04-01' AND closed_at < '2026-07-01'"),
          ("sql-047", "sql-047-v1", "closed_at", "closed_at BETWEEN '2026-01-01' AND '2026-06-30'"),
          ("sql-047", "sql-047-v1", "opened_at", "opened_at >= '2026-01-01' AND opened_at < '2026-07-01'"))],
]
NAIVE_PY = [
    ("py-021", None, "def ticket_label(priority, title):\n    print(f'{priority.strip().upper()}: {title.strip()}')"),
    ("py-021", None, "def ticket_label(priority, title):\n    priority.strip()\n    title.strip()\n"
     "    return f'{priority.upper()}: {title}'"),
    ("py-021", "py-021-v1", "def work_email(first, last):\n    return f'{first}.{last}@example.com'.strip().lower()"),
    ("py-021", "py-021-v1", "def work_email(first, last):\n    return '{first}.{last}@example.com'"),
    # lists: return inside the loop, the edge value, append's result
    ("py-022", None, "def over_limit(s, n):\n    r = []\n    for x in s:\n        if x > n:\n"
     "            r.append(x)\n        return r"),
    ("py-022", None, "def over_limit(s, n):\n    r = []\n    for x in s:\n        if x >= n:\n"
     "            r.append(x)\n    return r"),
    ("py-022", None, "def over_limit(s, n):\n    r = []\n    for x in s:\n        if x > n:\n"
     "            r = r.append(x)\n    return r"),
    ("py-022", "py-022-v1", "def short_titles(s, n):\n    r = []\n    for x in s:\n        if len(x) < n:\n"
     "            r.append(x)\n    return r"),
    ("py-022", "py-022-v1", "def short_titles(s, n):\n    for x in s:\n        r = []\n        if len(x) <= n:\n"
     "            r.append(x)\n    return r"),
    # dicts: overwriting, a missing key, starting over on every row
    ("py-023", None, "def seats_by_product(rows):\n    t = {}\n    for p, n in rows:\n        t[p] = n\n    return t"),
    ("py-023", None, "def seats_by_product(rows):\n    t = {}\n    for p, n in rows:\n        t[p] = t[p] + n\n    return t"),
    ("py-023", "py-023-v1", "def minutes_by_agent(calls):\n    t = {}\n    for c in calls:\n"
     "        t[c['agent']] = t.get(c['agent'], 0) + 1\n    return t"),
    ("py-023", "py-023-v1", "def minutes_by_agent(calls):\n    for c in calls:\n        t = {}\n"
     "        t[c['agent']] = t.get(c['agent'], 0) + c['minutes']\n    return t"),
    # sets: repeats left in, the wrong way round, not sorted
    ("py-024", None, "def new_customers(a, b):\n    return sorted(x for x in a if x not in b)"),
    ("py-024", None, "def new_customers(a, b):\n    return sorted(set(b) - set(a))"),
    ("py-024", None, "def new_customers(a, b):\n    return set(a) - set(b)"),
    ("py-024", "py-024-v1", "def on_both_lists(a, b):\n    return sorted(x for x in a if x in b)"),
    ("py-024", "py-024-v1", "def on_both_lists(a, b):\n    return sorted(set(a) | set(b))"),
    # awkward input: zero treated as missing, and no early return
    ("py-025", None, "def average_known(values, digits=1):\n    k = [v for v in values if v]\n"
     "    return round(sum(k) / len(k), digits) if k else None"),
    ("py-025", None, "def average_known(values, digits=1):\n    k = [v for v in values if v is not None]\n"
     "    return round(sum(k) / len(k), digits)"),
    ("py-025", None, "def average_known(values, digits=1):\n    k = [v for v in values if v is not None]\n"
     "    return round(sum(k) / len(values), digits) if k else None"),
    ("py-025", "py-025-v1", "def percent(part, whole, digits=1):\n    if not part or not whole:\n"
     "        return None\n    return round(100 * part / whole, digits)"),
    ("py-025", "py-025-v1", "def percent(part, whole, digits=1):\n    if whole is None or part is None:\n"
     "        return None\n    return round(100 * part / whole, digits)"),
    # comprehensions: testing the raw value, cleaning or comparing too loosely
    ("py-026", None, "def open_ids(ts):\n    return [t['id'] for t in ts if t['status'] == 'open']"),
    ("py-026", None, "def open_ids(ts):\n    return [t['id'] for t in ts if 'open' in t['status'].lower()]"),
    ("py-026", "py-026-v1", "def big_companies(cs):\n    return [c['name'] for c in cs if c['seats'] >= 100]"),
    ("py-026", "py-026-v1", "def big_companies(cs):\n    return [c['name'].strip() for c in cs if c['seats'] > 100]"),
    # pandas masks: `and`, no parentheses, == with a list, a Series for a table
    ("py-027", None, "def big_live(d):\n    return d[(d['status'] == 'live') and (d['seats'] >= 100)]"
     "[['deployment_id', 'seats']]"),
    ("py-027", None, "def big_live(d):\n    return d[d['status'] == 'live' & d['seats'] >= 100]"
     "[['deployment_id', 'seats']]"),
    ("py-027", None, "def big_live(d):\n    return d[(d['status'] == 'live') & (d['seats'] >= 100)]['deployment_id']"),
    ("py-027", None, "def big_live(d):\n    return d[(d['status'] == 'live') & (d['seats'] > 100)]"
     "[['deployment_id', 'seats']]"),
    ("py-027", "py-027-v1", "def urgent_open(t):\n    return t[(t['status'] == 'open') & (t['priority'] == "
     "['P1', 'P2'])][['ticket_id', 'category']]"),
    ("py-027", "py-027-v1", "def urgent_open(t):\n    return t[t['priority'].isin(['P1', 'P2'])]"
     "[['ticket_id', 'category']]"),
    # pandas groups: the Series itself, the filter left out, sum and count mixed up
    ("py-028", None, "def live_seats(d):\n    return d[d['status'] == 'live'].groupby('product')['seats'].sum()"),
    ("py-028", None, "def live_seats(d):\n    return d.groupby('product')['seats'].sum().reset_index(name='total_seats')"),
    ("py-028", None, "def live_seats(d):\n    return d[d['status'] == 'live'].groupby('product')['seats'].count()"
     ".reset_index(name='total_seats')"),
    ("py-028", "py-028-v1", "def open_per_customer(t):\n    return t[t['status'] == 'open']"
     ".groupby('customer_id').size()"),
    ("py-028", "py-028-v1", "def open_per_customer(t):\n    return t.groupby('customer_id').size()"
     ".reset_index(name='open_tickets')"),
]


@pytest.mark.parametrize("pid, vid, code", NAIVE_SQL + NAIVE_PY)
def test_foundation_checks_catch_the_naive_answer(practice_db, pid, vid, code):
    p = BY_ID[pid]
    g = grade_problem(p, code, vid, db_path=practice_db) if p.track == "sql" else grade_python(p, code, vid)
    assert not g.correct
    if p.track == "python":
        compile(code, pid, "exec")
        assert "didn't load" not in g.summary and "no function named" not in g.summary
    if p.track == "sql":
        assert g.user.ok, g.summary  # wrong because of the trap, not because it doesn't run


def test_no_hard_problems_before_the_test_stage():
    assert not [x.ref for u in F + E for x in u.problem_steps if BY_ID[x.ref].difficulty == "hard"]


def test_both_tracks_in_both_stages():
    assert {u.track for u in F} == {u.track for u in E if not u.brief} == {"sql", "python"}


@pytest.mark.parametrize("pid", sorted(x.ref for u in F for x in u.problem_steps))
def test_every_foundation_version_has_a_wrong_answer_test(pid):
    tested = {(p, v) for p, v, _ in NAIVE_SQL + NAIVE_PY}
    assert {(pid, None), *((pid, v.id) for v in BY_ID[pid].variants)} <= tested


def leaks(lesson, track, practice_db, problems=P):
    """The problems or variants that code in this lesson already answers."""
    out = set()
    for code in lesson.code_blocks(track):
        for p in problems:
            if p.track != track:
                continue
            for vid in [None, *(v.id for v in p.variants)]:
                if track == "python":
                    fn = next((v.function for v in p.variants if v.id == vid), p.function)
                    if f"def {fn}(" not in code:
                        continue
                grade = (grade_problem(p, code, vid, db_path=practice_db) if track == "sql"
                         else grade_python(p, code, vid))
                if grade.correct:
                    out.add(vid or p.id)
    return out


@pytest.mark.parametrize("lesson_id", sorted(LESSONS))
def test_no_lesson_answers_any_problem(practice_db, lesson_id):
    """No code in a lesson may be a correct answer to a problem or variant, on the path or off it."""
    track = "python" if lesson_id.startswith(("py-", "f-py-", "e-py-")) else "sql"
    assert leaks(LESSONS[lesson_id], track, practice_db) == set()


def test_the_leak_test_catches_a_real_leak(practice_db):
    from tutor.lessons import Lesson
    p = BY_ID["sql-001"]
    bad = Lesson("x", "X", f"```sql\n{p.reference}\n```\n", "", None)
    assert leaks(bad, "sql", practice_db) == {"sql-001"}
    p = BY_ID["py-022"]
    bad = Lesson("x", "X", f"```python\n{p.solution}\n```\n", "", None)
    assert leaks(bad, "python", practice_db) == {"py-022"}


@pytest.mark.parametrize("change, message", [
    ({"lesson": None}, "needs a lesson"),
    ({"lesson": "nope"}, "no lesson"),
    ({"checks": ["sql-999"]}, "unknown problem"),
    ({"checks": ["py-001"]}, "is a python problem"),
    ({"checks": []}, "at least one problem"),
    ({"checks": ["sql-003", "sql-003"]}, "already used"),
    ({"track": "concept"}, "track must be"),
    ({"guided": ["sql-017"]}, "not allowed in foundation"),
])
def test_bad_paths_are_rejected(tmp_path, change, message):
    unit = {"id": "u", "name": "U", "track": "sql", "lesson": "sql-joins-basics", "checks": ["sql-003"], **change}
    f = tmp_path / "course.yaml"
    f.write_text(yaml.safe_dump({"foundation": [unit]}))
    with pytest.raises(CourseError, match=message):
        load_course(P, set(LESSONS), f)


# --- unlocking ----------------------------------------------------------------------------

def test_a_new_user_starts_at_the_first_lesson_and_the_rest_is_locked():
    c = state()
    assert c.current_stage == "foundation"
    assert c.next_step == UNITS[0].steps[0] and c.next_step.kind == "lesson"
    assert [u.status for u in c.units] == ["current"] + ["locked"] * (len(UNITS) - 1)


def test_lesson_then_check_then_next_unit():
    u = UNITS[0]
    c = state(read=[u.lesson])
    assert c.next_step == u.problem_steps[0]
    c = state(pass_unit(u), read=[u.lesson])
    assert c.units[0].status == "passed" and c.units[1].status == "current"


def test_reading_alone_never_passes_a_unit():
    assert state(read=set(LESSONS)).units[0].status == "current"


def test_testing_out_passes_without_the_lesson_and_never_goes_back_to_it():
    u = next(u for u in F if len(u.problem_steps) > 1)
    before = [a for x in UNITS[:UNITS.index(u)] for a in pass_unit(x)]
    half = state([*before, att(u.problem_steps[0].ref)])
    assert half.next_step == u.problem_steps[1]
    assert state(pass_unit(u)).unit(u.id).status == "passed"


def test_foundation_check_rules():
    u = UNITS[0]
    assert state(pass_unit(u, clean=False, hints=3)).units[0].passed          # hints are fine
    assert not state(pass_unit(u, clean=False, revealed=True)).units[0].passed
    assert not state(pass_unit(u, clean=False, solved=False)).units[0].passed
    assert state([*pass_unit(u, clean=False, revealed=True),                  # a variant counts
                  *(att(x.ref, BY_ID[x.ref].variants[0].id) for x in u.problem_steps)]).units[0].passed


def test_independent_steps_need_no_hints():
    u = next(u for u in E if any(x.kind == "independent" for x in u.steps))
    st = state(pass_unit(u, clean=False, hints=1)).unit(u.id)
    for x in u.problem_steps:
        assert (x.key in st.done) == (x.kind == "guided")
    assert state(pass_unit(u, clean=False, hints=0)).unit(u.id).passed        # extra submits are fine


def test_skips_unlock_but_never_count_as_passes():
    c = state(skipped=[u.id for u in F])
    assert c.current_stage == "execution"
    assert all(u.status == "skipped" and not u.passed for u in c.stage("foundation"))
    assert c.next_step.unit_id == E[0].id
    assert state(skipped=[u.id for u in UNITS]).current_stage == "test"
    assert state(skipped=[u.id for u in UNITS]).next_step is None


def test_passing_a_skipped_unit_replaces_the_skip():
    u = UNITS[0]
    assert state(pass_unit(u), skipped=[u.id]).units[0].status == "passed"


def test_passed_unit_has_no_next_step():
    assert next_in_unit(state(pass_unit(UNITS[0])).units[0]) is None


# --- versions -----------------------------------------------------------------------------

def test_pick_version_moves_on_after_a_reveal_then_comes_round():
    p = BY_ID["sql-003"]
    v = p.variants[0].id
    assert pick_version(p, []) is None
    assert pick_version(p, [att("sql-003", clean=False, solved=False)]) is None  # unfinished: resume it
    one = att("sql-003", clean=False, solved=False, revealed=True, day=0)
    two = att("sql-003", v, clean=False, solved=False, revealed=True, day=1)
    assert pick_version(p, [one]) == v
    assert pick_version(p, [one, two]) is None                                   # used longest ago


# --- the log ------------------------------------------------------------------------------

def test_skips_are_stored_and_undone(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    log.skip_units(["x", "y", "x"])
    log.unskip_units(["y"])
    assert AttemptLog(tmp_path / "a.duckdb").skipped_units() == {"x"}


def test_untimed_attempts_are_never_late(tmp_path):
    from dataclasses import replace
    slow = replace(att("sql-003"), seconds_to_solve=900.0)
    assert not is_clean(slow) and "over 5:00" in reasons(slow)
    assert is_clean(replace(slow, untimed=True))


def test_an_existing_v2_log_is_upgraded_and_kept(tmp_path):
    """The columns and rows of a log from before the path existed survive."""
    path = tmp_path / "old.duckdb"
    AttemptLog(path).start(BY_ID["sql-003"])
    con = duckdb.connect(str(path))
    con.execute("DROP TABLE path_skips")
    con.execute("ALTER TABLE attempts DROP COLUMN untimed")
    con.close()
    log = AttemptLog(path)
    assert [(a.problem_id, a.untimed) for a in log.history()] == [("sql-003", False)]
    assert log.get(log.start(BY_ID["sql-003"], untimed=True)).untimed


def test_progress_leaves_untimed_attempts_out_of_the_speed_numbers():
    from dataclasses import replace
    from datetime import date
    from tutor.progress import compute
    slow = replace(att("sql-003"), seconds_to_solve=900.0, untimed=True)
    o = compute(P, [slow], date(2026, 11, 27)).overall
    assert o.under_pct is None and o.median_seconds is None and o.clean == 1
    o = compute(P, [slow, att("sql-017")], date(2026, 11, 27)).overall
    assert o.under_pct == 100 and o.median_seconds == 90
