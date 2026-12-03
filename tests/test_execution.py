"""Execution: the topic units, their new problems and the projects."""
from __future__ import annotations

import pandas as pd
import pytest
import yaml

from tests.test_course import BY_ID, E, LESSONS, P, UNITS, att, state
from tutor.attempts import AttemptLog
from tutor.course import CourseError, Step, attempt_passes, load_course
from tutor.grader import grade_problem
from tutor.pyrunner import grade_python

PROJECTS = [u for u in E if u.brief]
TOPICS = [u for u in E if not u.brief]
NEW = [f"sql-{n:03d}" for n in range(48, 57)] + [f"py-{n:03d}" for n in range(29, 35)]


# --- wrong answers each new problem must catch ------------------------------------------------

def avg_all(table, key):
    return (f"SELECT c.plan_tier, ROUND(1.0 * COUNT(x.{key}) / COUNT(DISTINCT c.customer_id), 1) FROM customers c "
            f"LEFT JOIN {table} x ON x.customer_id = c.customer_id GROUP BY 1")


BAND = "CASE WHEN {x} < 10000 THEN 'small' WHEN {x} < 50000 THEN 'medium' ELSE 'large' END"


def one_sided(a, b, label):
    return (f"SELECT DISTINCT a.customer_id, '{label}' FROM {a} a LEFT JOIN {b} b ON b.customer_id = a.customer_id "
            f"AND {{bc}} WHERE {{ac}} AND b.customer_id IS NULL")


def full_no_coalesce(a, ac, b, bc, la, lb):
    return (f"WITH a AS (SELECT DISTINCT customer_id FROM {a} WHERE {ac}), b AS (SELECT DISTINCT customer_id FROM {b} "
            f"WHERE {bc}) SELECT a.customer_id, CASE WHEN b.customer_id IS NULL THEN '{la}' ELSE '{lb}' END FROM a "
            "FULL OUTER JOIN b ON b.customer_id = a.customer_id WHERE a.customer_id IS NULL OR b.customer_id IS NULL")


Q2 = "t.opened_at >= TIMESTAMP '2026-04-01' AND t.opened_at < TIMESTAMP '2026-07-01'"


def account_wrong(tier, v):
    """(problem, variant, wrong answer) for the account review's four steps."""
    c = "FROM customers c"
    return [
        ("sql-051", f"SELECT c.customer_id, COALESCE(SUM(d.seats), 0) {c} LEFT JOIN deployments d ON d.customer_id = "
         f"c.customer_id WHERE d.status = 'live' AND d.environment = 'prod' AND c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-051", f"SELECT c.customer_id, SUM(d.seats) {c} LEFT JOIN deployments d ON d.customer_id = c.customer_id "
         f"AND d.status = 'live' AND d.environment = 'prod' WHERE c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-052", f"SELECT c.customer_id, COUNT(*), COUNT(CASE WHEN t.status = 'open' THEN 1 END) {c} LEFT JOIN "
         f"tickets t ON t.customer_id = c.customer_id AND {Q2} WHERE c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-052", f"SELECT c.customer_id, COUNT(t.ticket_id), COUNT(CASE WHEN t.status = 'open' THEN 1 END) {c} "
         f"LEFT JOIN tickets t ON t.customer_id = c.customer_id WHERE {Q2} AND c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-053", f"SELECT c.customer_id, COALESCE(SUM(i.amount_usd), 0), MAX(i.paid_date) {c} LEFT JOIN invoices i "
         f"ON i.customer_id = c.customer_id AND i.status = 'open' WHERE c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-053", f"SELECT c.customer_id, COALESCE(SUM(i.amount_usd), 0), MAX(i.paid_date) {c} LEFT JOIN invoices i "
         f"ON i.customer_id = c.customer_id WHERE c.plan_tier = '{tier}' GROUP BY 1"),
        ("sql-054",  # all three "many" tables joined at once
         "WITH r AS (SELECT c.customer_id, COALESCE(SUM(d.seats), 0) s, COUNT(t.ticket_id) q, "
         f"COALESCE(SUM(i.amount_usd), 0) o {c} LEFT JOIN deployments d ON d.customer_id = c.customer_id AND d.status "
         f"= 'live' AND d.environment = 'prod' LEFT JOIN tickets t ON t.customer_id = c.customer_id AND {Q2} LEFT JOIN "
         f"invoices i ON i.customer_id = c.customer_id AND i.status = 'open' WHERE c.plan_tier = '{tier}' GROUP BY 1) "
         "SELECT customer_id, s, q, o, CASE WHEN s = 0 OR (q >= 3 AND o > 0) THEN 'at risk' WHEN q >= 3 OR o > 0 "
         "THEN 'watch' ELSE 'healthy' END FROM r"),
        ("sql-054", BY_ID["sql-054"].reference.replace("enterprise", tier).replace(  # the milder label tested first
            "WHEN live_seats = 0 OR (q2_tickets >= 3 AND open_usd > 0) THEN 'at risk'\n            WHEN q2_tickets >= 3 "
            "OR open_usd > 0 THEN 'watch'", "WHEN q2_tickets >= 3 OR open_usd > 0 THEN 'watch'\n            WHEN "
            "live_seats = 0 THEN 'at risk'")),
        ("sql-054", BY_ID["sql-054"].reference.replace("enterprise", tier).replace("LEFT JOIN", "JOIN")),
    ]


def usage_wrong(first, prev, end, last):
    month = "CAST(date_trunc('month', e.event_ts) AS DATE)"
    span = f"e.event_ts >= TIMESTAMP '{first}' AND e.event_ts < TIMESTAMP '{end}'"
    join = "FROM usage_events e JOIN deployments d ON d.deployment_id = e.deployment_id"
    return [
        ("sql-055", f"SELECT d.product, {month}, COUNT(DISTINCT e.user_id), COUNT(*) {join} WHERE {span} GROUP BY 1, 2"),
        ("sql-055", f"SELECT d.product, {month}, COUNT(DISTINCT e.user_id), COUNT(DISTINCT e.event_id) {join} "
         f"WHERE {span} GROUP BY 1, 2"),
        ("sql-056", f"WITH r AS (SELECT DISTINCT deployment_id, user_id, event_type, event_ts FROM usage_events e WHERE "
         f"{span}), m AS (SELECT d.product, {month} mo, COUNT(*) n {join.replace('usage_events', 'r')} GROUP BY 1, 2) "
         "SELECT product, mo, n, n - LAG(n) OVER (PARTITION BY product ORDER BY mo) FROM m ORDER BY 1, 2"),
        ("sql-056", BY_ID["sql-056"].reference.replace("2026-04-01", first).replace("2026-03-01", prev).replace(
            "2026-07-01", end).replace("PARTITION BY product ", "")),
    ]


WRONG = [
    ("sql-048", None, avg_all("tickets", "ticket_id")),
    ("sql-048", "sql-048-v1", avg_all("deployments", "deployment_id")),
    ("sql-049", None, f"SELECT {BAND.format(x='amount_usd')}, COUNT(DISTINCT customer_id) FROM invoices WHERE status <> "
     "'void' AND invoice_date >= DATE '2025-01-01' AND invoice_date < DATE '2026-01-01' GROUP BY 1"),
    ("sql-049", None, "WITH b AS (SELECT customer_id, SUM(amount_usd) x FROM invoices WHERE status <> 'void' GROUP BY 1) "
     f"SELECT {BAND.format(x='x')}, COUNT(*) FROM b GROUP BY 1"),
    ("sql-049", "sql-049-v1", "WITH b AS (SELECT deployment_id, COUNT(*) n FROM usage_events WHERE event_ts >= "
     "'2026-06-01' AND event_ts < '2026-07-01' GROUP BY 1) SELECT CASE WHEN n <= 10 THEN 'quiet' WHEN n <= 25 THEN "
     "'normal' ELSE 'busy' END, COUNT(*) FROM b GROUP BY 1"),
    ("sql-050", None, one_sided("invoices", "deployments", "paid, not live").format(bc="b.status = 'live'",
                                                                                   ac="a.status = 'paid'")),
    ("sql-050", None, full_no_coalesce("invoices", "status = 'paid'", "deployments", "status = 'live'",
                                       "paid, not live", "live, not paid")),
    ("sql-050", "sql-050-v1", one_sided("tickets", "invoices", "ticket only").format(bc="b.status = 'open'",
                                                                                    ac="a.status = 'open'")),
    ("sql-050", "sql-050-v1", full_no_coalesce("tickets", "status = 'open'", "invoices", "status = 'open'",
                                               "ticket only", "invoice only")),
    *[(pid, None, q) for pid, q in account_wrong("enterprise", None)],
    *[(pid, f"{pid}-v1", q) for pid, q in account_wrong("growth", "v1")],
    *[(pid, None, q) for pid, q in usage_wrong("2026-04-01", "2026-03-01", "2026-07-01", "2026-06-30")],
    *[(pid, f"{pid}-v1", q) for pid, q in usage_wrong("2026-01-01", "2025-12-01", "2026-04-01", "2026-03-31")],
    ("py-029", None, "def ticket_counts(c, t):\n    n = t.groupby('customer_id').size().reset_index(name='tickets')\n"
     "    return c.merge(n, on='customer_id')[['customer_id', 'tickets']]"),
    ("py-029", None, "def ticket_counts(c, t):\n    m = c.merge(t, on='customer_id', how='left')\n"
     "    return m.groupby('customer_id').size().reset_index(name='tickets')"),
    ("py-029", "py-029-v1", "def seat_totals(c, d):\n    n = d.groupby('customer_id')['seats'].sum()"
     ".reset_index(name='seats')\n    return c.merge(n, on='customer_id', how='left')[['company_name', 'seats']]"),
    ("py-030", None, "import pandas as pd\ndef by_environment(d):\n"
     "    return pd.crosstab(d['product'], d['environment']).reset_index()"),
    ("py-030", None, "def by_environment(d):\n    return d.groupby('product').size().reset_index(name='prod')"),
    ("py-030", "py-030-v1", "import pandas as pd\ndef by_outcome(t):\n"
     "    return pd.crosstab(t['category'], t['status']).reset_index()"),
    ("py-031", None, "from datetime import date\ndef days_open(ts, today):\n    return {t['id']: (date.fromisoformat("
     "t['opened']) - date.fromisoformat(t['closed'] or today)).days for t in ts}"),
    ("py-031", None, "from datetime import date\ndef days_open(ts, today):\n    return {t['id']: (date.fromisoformat("
     "t['closed']) - date.fromisoformat(t['opened'])).days for t in ts if t['closed']}"),
    ("py-031", "py-031-v1", "from datetime import date, timedelta\ndef renewing_soon(cs, today, days):\n"
     "    a = date.fromisoformat(today)\n    return [c['name'] for c in cs if c['renews'] and a <= date.fromisoformat("
     "c['renews']) < a + timedelta(days=days)]"),
    ("py-031", "py-031-v1", "from datetime import date\ndef renewing_soon(cs, today, days):\n    a = date.fromisoformat("
     "today)\n    return [c['name'] for c in cs if c['renews'] and (date.fromisoformat(c['renews']) - a).days <= days]"),
    ("py-032", None, "def name_tickets(ts, cs):\n    d = {i: n for i, n in cs}\n    return [[t, d[c]] for t, c in ts]"),
    ("py-032", None, "def name_tickets(ts, cs):\n    d = {i: n for i, n in cs}\n"
     "    return [[t, d[c]] for t, c in ts if c in d]"),
    ("py-032", "py-032-v1", "def bill_lines(ls, ps):\n    d = {p: x for p, x in ps}\n"
     "    return [[p, s * d[p]] for p, s in ls if d.get(p)]"),
    ("py-033", None, "def by_product(rows):\n    g = {}\n    for r in rows:\n"
     "        g.setdefault(r['product'], []).append(r['events'])\n    return g"),
    ("py-033", None, "def by_product(rows):\n    g = {}\n    for r in sorted(rows, key=lambda r: r['month']):\n"
     "        g[r['product']] = [r['events']]\n    return g"),
    ("py-033", "py-033-v1", "def by_region(rows):\n    g = {}\n    for r in sorted(rows, key=lambda r: r['week']):\n"
     "        g.setdefault(r['region'], []).append(r['tickets'])\n    return g"),
    ("py-034", None, "def summary_lines(h):\n    return [f'{p}: {m[-2]} -> {m[-1]} ({100 * (m[-1] - m[-2]) / m[-2]:+.1f}%)'"
     " for p, m in sorted(h.items()) if len(m) > 1]"),
    ("py-034", None, "def summary_lines(h):\n    out = []\n    for p, m in sorted(h.items()):\n        if not m:\n"
     "            continue\n        if len(m) == 1:\n            out.append(f'{p}: {m[0]} (no earlier month)')\n"
     "            continue\n        a, b = m[-2], m[-1]\n        c = f'{100 * (b - a) / b:+.1f}%' if a and b else 'new'\n"
     "        out.append(f'{p}: {a} -> {b} ({c})')\n    return out"),
    ("py-034", "py-034-v1", "def drop_alerts(h, limit):\n    out = []\n    for r, w in sorted(h.items()):\n"
     "        if len(w) < 2 or not w[-2]:\n            continue\n        d = 100 * (w[-2] - w[-1]) / w[-2]\n"
     "        if d > limit:\n            out.append(f'{r}: down {d:.1f}% ({w[-2]} -> {w[-1]})')\n    return out"),
    ("py-034", "py-034-v1", "def drop_alerts(h, limit):\n    out = []\n    for r, w in h.items():\n"
     "        if len(w) < 2 or not w[-2]:\n            continue\n        d = 100 * (w[-2] - w[-1]) / w[-2]\n"
     "        if d >= limit:\n            out.append(f'{r}: down {d:.1f}% ({w[-2]} -> {w[-1]})')\n    return out"),
]


@pytest.mark.parametrize("pid, vid, code", WRONG)
def test_new_problems_catch_the_naive_answer(practice_db, pid, vid, code):
    p = BY_ID[pid]
    if p.track == "sql":
        v = next((x for x in p.variants if x.id == vid), None)
        assert code.split() != (v or p).reference.split(), "the wrong answer is the reference"
        g = grade_problem(p, code, vid, db_path=practice_db)
        assert g.user.ok, g.summary
    else:
        compile(code, pid, "exec")
        g = grade_python(p, code, vid)
        assert "didn't load" not in g.summary and "no function named" not in g.summary
    assert not g.correct


@pytest.mark.parametrize("pid", NEW)
def test_every_new_version_has_a_wrong_answer_test(pid):
    tested = {(p, v) for p, v, _ in WRONG}
    assert {(pid, None), *((pid, v.id) for v in BY_ID[pid].variants)} <= tested


# --- the units --------------------------------------------------------------------------------

def test_topic_units_have_a_lesson_then_guided_then_independent():
    for u in TOPICS:
        assert [x.kind for x in u.steps][:2] == ["lesson", "guided"] and u.steps[-1].kind == "independent", u.id
    assert len(TOPICS) == 21 and len(PROJECTS) == 2


def test_a_guided_problem_is_never_harder_than_the_ones_after_it():
    rank = {"easy": 0, "medium": 1}
    for u in TOPICS:
        guided = max(rank[BY_ID[x.ref].difficulty] for x in u.problem_steps if x.kind == "guided")
        assert guided <= min(rank[BY_ID[x.ref].difficulty] for x in u.problem_steps if x.kind == "independent"), u.id


def test_execution_lessons_say_what_the_code_does(con):
    blocks = {k: v.code_blocks("sql") for k, v in LESSONS.items() if k.startswith("e-sql-")}
    rows = con.execute(blocks["e-sql-running"][0]).fetchall()
    assert len(rows) == 12 and rows[-1][2] == sum(r[1] for r in rows)        # "the last row is the whole year"
    rows = con.execute(blocks["e-sql-lag"][0]).fetchall()
    assert len(rows) == 6 and rows[0][2] is not None                          # January has December to compare with
    raw, real = con.execute(blocks["e-sql-dedup"][0]).fetchone()
    assert raw > real
    assert con.execute("SELECT COUNT(*) FROM deployments").fetchone()[0] == 278
    assert "278 rows go in" in LESSONS["e-sql-window"].body
    ids = [r[0] for r in con.execute(blocks["e-sql-reconcile"][0]).fetchall()]
    assert len(ids) == len(set(ids)) and None not in ids
    ids = [r[0] for r in con.execute(blocks["e-sql-fan-out"][0]).fetchall()]
    assert len(ids) == len(set(ids)) == 44
    assert con.execute("SELECT 5 NOT IN (1, NULL)").fetchone()[0] is None     # the NOT IN trap


def load(lesson):
    ns = {}
    for block in LESSONS[lesson].code_blocks("python"):
        exec(block, ns)
    return ns


def test_execution_python_lessons_say_what_the_code_does():
    f = load("e-py-ranking")["busiest_cities"]
    assert f(["Rome", "Oslo", "Rome", "Lima"], 2) == [["Rome", 2], ["Lima", 1]]
    f = load("e-py-dates")["days_overdue"]
    assert f([{"id": 1, "due": "2026-06-28"}, {"id": 2, "due": "2026-06-30"}], "2026-06-30") == {1: 2}
    f = load("e-py-lookups")["add_country"]
    assert f([["Ann", "Oslo"], ["Bo", "Mars"]], [["Oslo", "Norway"]]) == [["Ann", "Norway"]]
    f = load("e-py-pandas-merge")["store_totals"]
    out = f(pd.DataFrame({"store_id": [1, 2], "city": ["Rome", "Oslo"]}),
            pd.DataFrame({"store_id": [1, 1], "amount": [5, 6]}))
    assert out.to_dict("records") == [{"store_id": 1, "city": "Rome", "total": 11},
                                      {"store_id": 2, "city": "Oslo", "total": 0}]
    f = load("e-py-pandas-clean")["clean_readings"]
    out = f(pd.DataFrame({"reading_id": [2, 1, 3], "sensor": ["a"] * 3, "taken_at": ["x", "x", "y"],
                          "temp": [10.0, 50.0, None]}))
    assert out["reading_id"].tolist() == [2, 3] and out["temp"].tolist() == [10.0, 10.0]
    f = load("e-py-pandas-reshape")["sizes_by_store"]
    out = f(pd.DataFrame({"store": ["A", "A", "B"], "size": ["S", "S", "M"]}))
    assert out.to_dict("records") == [{"store": "A", "S": 2, "M": 0, "L": 0}, {"store": "B", "S": 0, "M": 1, "L": 0}]


# --- projects ---------------------------------------------------------------------------------

def test_projects_have_a_brief_and_at_least_four_steps():
    for u in PROJECTS:
        assert u.lesson is None and len(u.steps) >= 4 and {x.kind for x in u.steps} == {"project"}
    assert {BY_ID[x.ref].track for x in PROJECTS[1].steps} == {"sql", "python"}


def test_a_project_comes_after_the_topics_it_uses():
    order = [u.id for u in UNITS]
    assert order.index("e-project-accounts") > max(order.index(x) for x in ("e-sql-ctes", "e-sql-fan-out", "f-sql-dates"))
    assert order.index("e-project-usage") > max(order.index(x) for x in ("e-sql-dedup", "e-sql-lag", "e-py-ranking"))


def test_project_steps_pass_like_guided_problems():
    step = PROJECTS[0].steps[0]
    assert step.untimed
    assert attempt_passes("project", att(step.ref, clean=False, hints=2))
    assert not attempt_passes("project", att(step.ref, clean=False, revealed=True))
    done = state([att(x.ref) for x in PROJECTS[0].steps]).unit("e-project-accounts")
    assert done.passed
    assert not state([att(x.ref) for x in PROJECTS[0].steps[:-1]]).unit("e-project-accounts").passed


@pytest.mark.parametrize("change, message", [
    ({"brief": None}, "needs a brief"),
    ({"lesson": "e-sql-ctes"}, "only its own steps"),
    ({"track": "sql"}, "is a python problem"),
    ({"project": None, "guided": ["sql-051"]}, "track must be one of"),
    ({"project": None, "guided": ["sql-051"], "track": "sql"}, "only a project or capstone has a brief"),
])
def test_bad_projects_are_rejected(tmp_path, change, message):
    unit = {"id": "p", "name": "P", "track": "mixed", "brief": "B", "project": ["sql-051", "py-033"], **change}
    f = tmp_path / "course.yaml"
    f.write_text(yaml.safe_dump({"execution": [{k: v for k, v in unit.items() if v is not None}]}))
    with pytest.raises(CourseError, match=message):
        load_course(P, set(LESSONS), f)


def test_your_latest_accepted_answer_is_kept(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    assert log.accepted_answer("sql-051") is None

    def submit(code, correct, variant=None):
        aid = log.start(BY_ID["sql-051"], variant_id=variant)
        log.explain(aid, "keep every customer and add up the seats of live prod")

        class G:
            summary, elapsed_ms = "s", 1.0
        G.correct = correct
        log.submit(aid, code, G)
    submit("SELECT 1", False)
    assert log.accepted_answer("sql-051") is None
    submit("SELECT 2", True)
    submit("SELECT 3", False)
    assert log.accepted_answer("sql-051") == (None, "SELECT 2")
    submit("SELECT 4", True, "sql-051-v1")
    assert log.accepted_answer("sql-051") == ("sql-051-v1", "SELECT 4")


def test_step_kinds():
    assert Step("u", "project", "sql-051").untimed and not Step("u", "independent", "x").untimed
