"""Test-stage problems: the hard ones and the capstone steps, each with the naive answers it must catch.

Most wrong answers are the reference with one thing done the naive way, so each shows exactly
which trap the data has to spring.
"""
from __future__ import annotations

import pytest

from tests.test_course import BY_ID, P, UNITS
from tutor.grader import grade_problem
from tutor.pyrunner import grade_python

NEW = [f"sql-{n:03d}" for n in range(57, 70)] + [f"py-{n:03d}" for n in range(35, 42)]
B, V = None, "-v1"

# (problem, version, [(correct piece, naive piece)])
SWAPS = [
    ("sql-057", B, [("PARTITION BY deployment_id ORDER BY day) > 14", "ORDER BY day) > 14")]),
    ("sql-057", B, [("> 14", ">= 14")]),
    ("sql-057", B, [("MAX(day) - MIN(day) + 1", "MAX(day) - MIN(day)")]),
    ("sql-057", V, [("PARTITION BY customer_id ORDER BY opened_at, ticket_id", "ORDER BY opened_at, ticket_id")]),
    ("sql-057", V, [("COUNT(*) >= 2", "COUNT(*) > 2")]),
    ("sql-058", B, [("t.opened_at < e.month_end + INTERVAL 1 DAY", "t.opened_at <= e.month_end")]),
    ("sql-058", B, [("t.closed_at IS NULL OR ", "")]),
    ("sql-058", B, [("UPPER(TRIM(t.priority))", "t.priority")]),
    ("sql-058", B, [("t.closed_at IS NULL OR t.closed_at >= e.month_end + INTERVAL 1 DAY", "t.status = 'open'")]),
    ("sql-058", V, [("d.churned_at IS NULL OR ", "")]),
    ("sql-058", V, [("d.churned_at IS NULL OR d.churned_at > e.month_end", "d.status = 'live'")]),
    ("sql-059", B, [("JOIN customers AS c ON c.parent_customer_id = f.customer_id",
                     "JOIN customers AS c ON c.parent_customer_id = f.customer_id AND f.level = 0")]),
    ("sql-059", B, [("COUNT(*) - 1", "COUNT(*)")]),
    ("sql-059", B, [("LEFT JOIN live", "JOIN live")]),
    ("sql-059", V, [("JOIN customers AS c ON c.parent_customer_id = f.customer_id",
                     "JOIN customers AS c ON c.parent_customer_id = f.customer_id AND f.level = 0")]),
    ("sql-060", B, [("WHERE status <> 'void' AND", "WHERE invoice_date >= DATE '2025-01-01' AND status <> 'void' AND")]),
    ("sql-060", B, [("SELECT DISTINCT", "SELECT")]),
    ("sql-060", V, [("FROM usage_events\n", "FROM usage_events WHERE event_ts >= TIMESTAMP '2026-01-01'\n")]),
    ("sql-060", V, [("SELECT DISTINCT", "SELECT")]),
    ("sql-061", B, [(" AND e.event_ts >= b.went_live_at", "")]),
    ("sql-061", B, [("LEFT JOIN", "JOIN")]),
    ("sql-061", V, [(" AND e.event_ts >= b.went_live_at", "")]),
    ("sql-061", V, [("LEFT JOIN", "JOIN")]),
    ("sql-062", B, [("UPPER(TRIM(t.priority))", "t.priority")]),
    ("sql-062", B, [("COALESCE(c.account_manager, 'unassigned')", "c.account_manager")]),
    ("sql-062", B, [("WHERE closed_at IS NOT NULL OR deadline < TIMESTAMP '2026-07-01'", "WHERE closed_at IS NOT NULL")]),
    ("sql-062", B, [("WHERE closed_at IS NOT NULL OR deadline < TIMESTAMP '2026-07-01'", "")]),
    ("sql-062", V, [("UPPER(TRIM(t.priority))", "t.priority")]),
    ("sql-062", V, [("LEFT JOIN", "JOIN")]),
    ("sql-062", V, [("WHERE closed_at IS NOT NULL OR deadline < TIMESTAMP '2026-07-01'", "")]),
    ("sql-063", B, [("so_far - billed < 0.8 * total", "so_far <= 0.8 * total")]),
    ("sql-063", B, [("status <> 'void' AND ", "")]),
    ("sql-063", V, [("so_far - events < 0.5 * total", "so_far <= 0.5 * total")]),
    ("sql-063", V, [("SUM(events) OVER (PARTITION BY product)", "SUM(events) OVER ()")]),
    *[(f"sql-{n:03d}", v, [("WHERE customer_id = real_id AND", "WHERE")]) for n in (64, 65, 66, 67) for v in (B, V)],
    ("sql-064", B, [("TRIM(company_name) AS company", "company_name AS company"), ("LOWER(TRIM(company_name))", "company_name")]),
    ("sql-065", B, [("LEFT JOIN used", "JOIN used")]),
    ("sql-065", B, [("COUNT(DISTINCT CASE", "COUNT(CASE")]),
    ("sql-065", V, [("LEFT JOIN used", "JOIN used")]),
    ("sql-066", B, [("SELECT DISTINCT customer_id, invoice_date", "SELECT customer_id, invoice_date")]),
    ("sql-066", B, [("LEFT JOIN money", "JOIN money")]),
    ("sql-066", V, [("LEFT JOIN money", "JOIN money")]),
    ("sql-066", V, [("WHERE status <> 'void'", "")]),
    ("sql-066", B, [("status = 'open' AND invoice_date", "status = 'open' AND invoice_date >= DATE '2025-07-01' AND invoice_date")]),
    ("sql-067", B, [("UPPER(TRIM(priority))", "priority"), ("t.q1_users + t.q2_users = 0 OR ", "")]),
    ("sql-067", B, [("LEFT JOIN live", "JOIN live")]),
    ("sql-067", V, [("t.q1_users + t.q2_users = 0 OR ", "")]),
    ("sql-067", V, [("points DESC, billed_12m DESC", "points DESC")]),
    ("sql-068", B, [("SELECT DISTINCT * FROM feed", "SELECT * FROM feed")]),
    ("sql-068", B, [("FROM clean WHERE event_ts", "FROM feed WHERE event_ts")]),
    ("sql-068", V, [("SELECT DISTINCT * FROM feed", "SELECT * FROM feed")]),
    ("sql-068", V, [("FROM clean WHERE duration_sec", "FROM no_repeats WHERE duration_sec")]),
    ("sql-069", B, [("LEFT JOIN clean", "JOIN clean")]),
    ("sql-069", B, [("SELECT DISTINCT d.product, e.deployment_id", "SELECT d.product, e.deployment_id")]),
    ("sql-069", B, [("COUNT(c.event_ts)", "COUNT(*)")]),
    ("sql-069", V, [("LEFT JOIN clean", "JOIN clean")]),
    ("sql-069", V, [("SELECT DISTINCT d.product, e.deployment_id", "SELECT d.product, e.deployment_id")]),
    ("py-035", B, [("unique = {e[\"id\"]: e for e in events}", "unique = dict(enumerate(events))")]),
    ("py-035", B, [("sorted(unique.values(), key=lambda e: e[\"seq\"])", "unique.values()")]),
    ("py-035", B, [("elif acct not in cancelled", "else")]),
    ("py-035", B, [("max(0, seats[acct] + e[\"seats\"])", "seats[acct] + e[\"seats\"]")]),
    ("py-035", V, [("q[0] <= t - window", "q[0] < t - window")]),
    ("py-035", V, [("    if ok:\n            q.append(t)", "    q.append(t)")]),
    ("py-036", B, [("pairs = pairs[pairs[\"day_from\"] <= pairs[\"day\"]]", "pass")]),
    ("py-036", B, [(".sort_values(\"day_from\")", "")]),
    ("py-036", V, [("gap > 30", "gap >= 30")]),
    ("py-036", V, [("df = events.sort_values([\"user\", \"minute\"])", "df = events.copy()")]),
    ("py-037", B, [("if item not in seen_items", "if True")]),
    ("py-037", B, [("cursor = page[\"next\"]", "cursor = page[\"next\"] if page[\"items\"] else None")]),
    ("py-037", V, [("[int(p) for p in version.split(\".\")]", "version.split(\".\")")]),
    ("py-037", V, [("        while parts and parts[-1] == 0:\n            parts.pop()\n", "")]),
    ("py-038", B, [("heapq.heappop(ready)", "ready.pop()")]),
    ("py-038", B, [("out if len(out) == len(needs) else None", "out")]),
    ("py-038", V, [("if s not in steps", "if s not in steps and steps[x] == 0")]),
    ("py-038", V, [("key=lambda p: (p[1], p[0])", "key=lambda p: p[0]")]),
    ("py-039", B, [("max(covered_to, end)", "end")]),
    ("py-039", B, [("sorted(shifts)", "shifts")]),
    ("py-039", B, [("    if covered_to < close_at:\n        gaps.append([covered_to, close_at])\n", "")]),
    ("py-039", V, [("ts[end] < start + width", "ts[end] <= start + width")]),
    ("py-039", V, [("end - i > best[1]", "end - i >= best[1]")]),
    ("py-040", B, [("            continue\n", "")]),
    ("py-040", B, [("sum(history[-n:]) / n", "sum(history) / len(history)")]),
    ("py-040", V, [("            continue\n", "")]),
    ("py-040", V, [("> 2 * usual", ">= 2 * usual")]),
    ("py-041", B, [("last[\"product\"] == r[\"product\"] and ", "")]),
    ("py-041", B, [("key=lambda g: (g[\"start\"], g[\"product\"])", "key=lambda g: g[\"product\"]")]),
    ("py-041", V, [("<= 2", "<= 1")]),
    ("py-041", V, [("last[\"total\"] += r[\"exports\"]", "last[\"total\"] = r[\"exports\"]")]),
]


@pytest.mark.parametrize("pid, v, swaps", SWAPS)
def test_the_naive_answer_is_caught(practice_db, pid, v, swaps):
    p = BY_ID[pid]
    vid = pid + v if v else None
    version = next((x for x in p.variants if x.id == vid), p)
    good = code = version.solution if p.track == "python" else version.reference
    for a, b in swaps:
        code = code.replace(a, b)
    assert code != good, "the swap didn't change anything"
    if p.track == "sql":
        g = grade_problem(p, code, vid, db_path=practice_db)
        assert g.user.ok, g.summary
    else:
        compile(code, pid, "exec")
        g = grade_python(p, code, vid)
        assert "didn't load" not in g.summary
    assert not g.correct


@pytest.mark.parametrize("pid", NEW)
def test_every_version_has_a_naive_answer(pid):
    tested = {(p, v) for p, v, _ in SWAPS}
    assert len(BY_ID[pid].variants) == 1 and {(pid, B), (pid, V)} <= tested


def test_there_are_twelve_new_hard_problems_and_two_capstones():
    caps = [u for u in UNITS if u.stage == "test"]
    steps = [x.ref for u in caps for x in u.steps]
    assert len(caps) == 2 and all(len(u.steps) == 4 and u.brief and u.lesson is None for u in caps)
    assert {x.kind for u in caps for x in u.steps} == {"capstone"}
    assert len([x for x in NEW if x not in steps]) == 12
    assert all(BY_ID[x].difficulty == "hard" for x in NEW if x not in steps)
    assert sum(p.difficulty == "hard" and p.track != "concept" for p in P) >= 24


def test_a_point_in_time_count_matches_a_count_by_hand(con):
    """The backlog at the end of March, worked out the long way."""
    rows = con.execute("SELECT opened_at, closed_at FROM tickets").fetchall()
    from datetime import date, datetime
    end = datetime(2026, 4, 1)
    by_hand = sum(o < end and (c is None or c >= end) for o, c in rows)
    got = {r[0]: r[1] for r in con.execute(BY_ID["sql-058"].reference).fetchall()}
    assert got[date(2026, 3, 31)] == by_hand


def test_the_feed_audit_adds_up(con):
    raw = con.execute("SELECT COUNT(*) FROM usage_events e JOIN deployments d USING (deployment_id) "
                      "WHERE d.product = 'Atlas'").fetchone()[0]
    keys = con.execute("SELECT COUNT(*) FROM (SELECT DISTINCT e.deployment_id, user_id, event_type, event_ts, "
                       "duration_sec FROM usage_events e JOIN deployments d USING (deployment_id) "
                       "WHERE d.product = 'Atlas')").fetchone()[0]
    n = dict(con.execute(BY_ID["sql-068"].reference).fetchall())
    assert n["exact repeats"] + n["re-sent"] == raw - keys and min(n.values()) > 0


def test_the_call_list_uses_every_rule(con):
    for q in (BY_ID["sql-067"].reference, BY_ID["sql-067"].variants[0].reference):
        points = {r[3] for r in con.execute(q).fetchall()}
        assert len(points) >= 4 and min(points) >= 2
