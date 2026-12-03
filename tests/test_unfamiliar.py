"""Step 17, unfamiliar ground: new tables, vague requests, syntax from a docs card, and AI-written SQL to fix.

Every version has naive answers the grader must catch. For "fix this query" problems, the
flawed starter itself is one, and so is each bug left in on its own.
"""
from __future__ import annotations

import re

import pytest
import yaml

from tests.test_course import BY_ID, LESSONS, P, UNITS
from tutor import datagen
from tutor.attempts import AttemptLog, RuleError
from tutor.grader import grade_problem
from tutor.problems import ProblemError, parse_problem
from tutor.sandbox import run_query

NEW = [f"sql-{n:03d}" for n in range(70, 79)]
B, V = None, "-v1"
STARTER = "starter"

# (problem, version, [(correct piece, naive piece)]), or STARTER for the flawed query as given.
SWAPS = [
    ("sql-070", B, [("\n  AND c.outcome IS NOT NULL", "")]),
    ("sql-070", B, [("LOWER(TRIM(c.channel))", "c.channel")]),
    ("sql-070", V, [("\n  AND outcome IS NOT NULL", "")]),
    ("sql-070", V, [("LOWER(TRIM(channel))", "channel")]),
    ("sql-071", B, [("WHERE l.rn = 1\n", "")]),
    ("sql-071", B, [("    WHERE labeler LIKE 'human:%'\n", "")]),
    ("sql-071", V, [("WHERE l.rn = 1\n", "")]),
    ("sql-071", V, [("ORDER BY labeled_at DESC", "ORDER BY labeled_at")]),
    ("sql-072", B, [("WHERE a.status <> 'retried'\n  AND", "WHERE")]),
    ("sql-072", B, [("PARTITION BY c.deployment_id ", "")]),
    ("sql-072", V, [("LOWER(TRIM(channel))", "channel")]),
    ("sql-072", V, [("PARTITION BY LOWER(TRIM(channel))", "PARTITION BY channel")]),
    ("sql-073", B, [("SELECT DISTINCT *", "SELECT *")]),
    ("sql-073", V, [("LOWER(TRIM(channel))", "channel")]),
    ("sql-074", B, STARTER),
    ("sql-074", V, STARTER),
    ("sql-074", V, [("COUNT(DISTINCT a.action_id)", "COUNT(a.action_id)")]),
    ("sql-075", B, STARTER),
    ("sql-075", B, [("COUNT(DISTINCT action_id)", "COUNT(action_id)")]),
    ("sql-075", V, STARTER),
    ("sql-076", B, [("d.environment = 'prod'", "TRUE")]),
    ("sql-076", B, [(" AND l.rn = 1", "")]),
    ("sql-076", B, [("    WHERE labeler LIKE 'human:%'\n", "")]),
    ("sql-076", V, [(" AND l.rn = 1", "")]),
    ("sql-076", V, [("d.environment = 'prod'", "TRUE")]),
    ("sql-077", B, [("ON t.customer_id = c.customer_id\n AND ", "ON ")]),
    ("sql-077", B, [("WHERE c.outcome = 'escalated'\n      AND", "WHERE")]),
    ("sql-077", V, [("ON c.customer_id = t.customer_id\n AND ", "ON ")]),
    ("sql-078", B, STARTER),
    ("sql-078", B, [("SELECT DISTINCT conversation_id", "SELECT conversation_id")]),        # fan-out left in
    ("sql-078", B, [("WHERE status = 'error'", "WHERE status IN ('error', 'retried')")]),   # retries left in
    ("sql-078", B, [("c.started_at >= TIMESTAMP '2026-06-01' AND c.started_at < TIMESTAMP '2026-07-01'",
                     "c.started_at BETWEEN '2026-06-01' AND '2026-06-30'")]),                # dates left in
    ("sql-078", V, STARTER),
]


@pytest.mark.parametrize("pid, v, swaps", SWAPS)
def test_the_naive_answer_is_caught(practice_db, pid, v, swaps):
    p = BY_ID[pid]
    vid = pid + v if v else None
    version = p.version(vid)
    if swaps == STARTER:
        code = version.starter
    else:
        code = version.reference
        for a, b in swaps:
            assert a in code, f"{a!r} isn't in the reference"
            code = code.replace(a, b)
    g = grade_problem(p, code, vid, db_path=practice_db)
    assert g.user.ok, g.summary          # it runs: wrong because of the trap
    assert not g.correct


@pytest.mark.parametrize("pid", NEW)
def test_every_version_has_a_naive_answer(pid):
    tested = {(p, v) for p, v, _ in SWAPS}
    assert len(BY_ID[pid].variants) == 1 and {(pid, B), (pid, V)} <= tested


def test_the_review_problems_start_from_a_flawed_query():
    review = [p for p in P if p.topic == "unfamiliar/review"]
    assert len(review) == 3
    for p in review:
        assert p.starter and all(v.starter for v in p.variants)
        assert {(p.id, B), (p.id, V)} <= {(x, v) for x, v, s in SWAPS if s == STARTER}


def test_where_they_sit():
    units = {u.id: u for u in UNITS}
    for uid, guided, alone in (("e-sql-unseen", "sql-070", "sql-071"), ("e-sql-docs", "sql-072", "sql-073"),
                               ("e-sql-review", "sql-074", "sql-075")):
        u = units[uid]
        assert u.stage == "execution" and [x.ref for x in u.problem_steps] == [guided, alone]
        assert BY_ID[guided].difficulty == BY_ID[alone].difficulty == "medium"
    assert {BY_ID[x].difficulty for x in ("sql-076", "sql-077", "sql-078")} == {"hard"}
    on_path = {x.ref for u in UNITS for x in u.problem_steps}
    assert not {"sql-076", "sql-077", "sql-078"} & on_path       # Test stage only: the mixed session and mocks


def test_new_problems_use_the_new_tables():
    agent = {"conversations", "agent_actions", "eval_labels"}
    for pid in NEW:
        p = BY_ID[pid]
        assert agent & set(p.tables) and all(agent & set(v.tables or p.tables) for v in p.variants), pid


# --- the new tables --------------------------------------------------------------------------

def test_adding_the_agent_tables_left_the_old_ones_alone():
    """The agent tables draw on their own random numbers, so every older problem's answer still holds."""
    data = datagen.generate(42)
    assert list(data)[:5] == ["customers", "deployments", "usage_events", "tickets", "invoices"]
    assert datagen._agent_tables(42, data["deployments"]) == {k: data[k] for k in
                                                              ("conversations", "agent_actions", "eval_labels")}


def test_the_agent_tables_have_their_traps(con):
    q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
    assert q("SELECT count(DISTINCT channel) FROM conversations") > 3                       # messy channel
    assert q("SELECT count(*) FROM conversations WHERE outcome IS NULL AND ended_at IS NULL") > 0   # still open
    assert q("SELECT count(*) FROM conversations WHERE (outcome IS NULL) <> (ended_at IS NULL)") == 0
    assert q("SELECT count(*) - count(DISTINCT action_id) FROM agent_actions") > 0          # rows sent twice
    assert q("SELECT count(*) FROM agent_actions WHERE status = 'retried'") > 0
    assert q("""SELECT count(*) FROM (SELECT conversation_id FROM eval_labels WHERE labeler <> 'auto'
                GROUP BY 1 HAVING count(*) > 1)""") > 0                                     # several human labels
    assert q("""SELECT count(*) FROM eval_labels h JOIN eval_labels a USING (conversation_id)
                WHERE a.labeler = 'auto' AND h.labeler <> 'auto' AND a.label <> h.label""") > 0
    assert q("SELECT count(*) FROM conversations WHERE ended_at < started_at") == 0
    assert q(f"SELECT count(*) FROM conversations WHERE started_at >= DATE '{datagen.ANCHOR}' + 1") == 0
    assert q("""SELECT count(*) FROM conversations c JOIN deployments d USING (deployment_id)
                WHERE d.environment <> 'prod'""") > 0                                      # test traffic


def test_the_asof_matches_have_no_ties(con):
    """An ASOF JOIN picks one row; a tie on the time would make the answer depend on luck."""
    assert con.execute("SELECT count(*) FROM (SELECT customer_id, opened_at FROM tickets GROUP BY ALL "
                       "HAVING count(*) > 1)").fetchone()[0] == 0
    assert con.execute("""SELECT count(*) FROM (SELECT d.customer_id, c.started_at FROM conversations c
                          JOIN deployments d USING (deployment_id) GROUP BY ALL HAVING count(*) > 1)""").fetchone()[0] == 0


# --- syntax from the docs ----------------------------------------------------------------------

def test_docs_problems_need_the_new_syntax(practice_db):
    p = BY_ID["sql-072"]
    long_way = """SELECT deployment_id, tool, latency_ms FROM (
        SELECT c.deployment_id, a.tool, a.latency_ms,
               ROW_NUMBER() OVER (PARTITION BY c.deployment_id ORDER BY a.latency_ms DESC, a.action_id) AS rn
        FROM agent_actions a JOIN conversations c ON c.conversation_id = a.conversation_id
        WHERE a.status <> 'retried' AND a.latency_ms IS NOT NULL
          AND a.called_at >= TIMESTAMP '2026-06-01' AND a.called_at < TIMESTAMP '2026-07-01') WHERE rn = 1"""
    g = grade_problem(p, long_way, db_path=practice_db)
    assert not g.correct and g.summary.startswith("Your rows match, but") and "QUALIFY" in g.summary
    g = grade_problem(p, "SELECT 1, 'x', 2", db_path=practice_db)
    assert not g.correct and g.summary.endswith("QUALIFY: see the docs card.")
    assert grade_problem(p, p.reference, db_path=practice_db).correct
    for pid in ("sql-072", "sql-073", "sql-077"):
        q = BY_ID[pid]
        assert q.docs and q.requires and not q.missing_constructs(q.reference)


def test_a_pivot_without_its_values_gets_a_helpful_message(practice_db):
    r = run_query("PIVOT agent_actions ON status USING count(*) GROUP BY tool", practice_db)
    assert not r.ok and "IN (" in r.error


def test_doc_cards_dont_give_the_answer(practice_db):
    """The examples in a docs card are about made-up tables, so none of them runs here."""
    for pid in ("sql-072", "sql-073", "sql-077"):
        for block in re.findall(r"```\n(.*?)```", BY_ID[pid].docs, flags=re.DOTALL):
            if block.lstrip().upper().startswith(("SELECT", "PIVOT")):
                assert not run_query(block, practice_db).ok


# --- vague requests ----------------------------------------------------------------------------

def test_a_vague_request_comes_before_the_spec(tmp_path):
    p = BY_ID["sql-070"]
    assert p.ask and len(p.clarify_questions) >= 3 and p.ask_for("sql-070-v1") != p.ask
    log = AttemptLog(tmp_path / "a.duckdb")
    aid = log.start(p)
    assert log.get(aid).needs_clarify and not log.get(aid).clarified
    with pytest.raises(RuleError, match="what you'd ask"):
        log.explain(aid, "Group the finished conversations by the cleaned channel and count.")
    with pytest.raises(RuleError, match="at least 8 words"):
        log.clarify(aid, "which period?")
    log.clarify(aid, "Which period, do open ones count, and what does doing well mean here?")
    log.explain(aid, "Group the finished conversations by the cleaned channel and count.")
    a = log.get(aid)
    assert a.clarified and a.clarify_text.startswith("Which period")
    plain = log.start(BY_ID["sql-071"])
    assert log.get(plain).clarified       # nothing to clarify


def test_an_older_log_gets_the_new_columns(tmp_path):
    import duckdb
    path = tmp_path / "a.duckdb"
    log = AttemptLog(path)
    aid = log.start(BY_ID["sql-001"])
    with duckdb.connect(str(path)) as con:
        con.execute("ALTER TABLE attempts DROP COLUMN clarify_text")
        con.execute("ALTER TABLE attempts DROP COLUMN needs_clarify")
    a = AttemptLog(path).get(aid)
    assert a.problem_id == "sql-001" and a.clarified


# --- the loader --------------------------------------------------------------------------------

def base(**extra):
    return {"id": "sql-900", "track": "sql", "topic": "t/t", "difficulty": "easy", "title": "T", "prompt": "P",
            "tables": ["conversations"], "reference": "SELECT 1 AS x QUALIFY 1 = 1", "hints": ["a", "b", "c"], **extra}


@pytest.mark.parametrize("extra, message", [
    ({"requires": [{"name": "QUALIFY", "pattern": r"\bqualify\b"}]}, "needs docs"),
    ({"docs": "d", "requires": [{"name": "PIVOT", "pattern": r"\bpivot\b"}]}, "doesn't use PIVOT"),
    ({"docs": "d", "requires": [{"name": "X", "pattern": "("}]}, "bad pattern"),
    ({"starter": "DROP TABLE conversations"}, "starter must start with"),
    ({"clarify": {"ask": "How are we doing?", "questions": ["a", "b"]}}, "at least 3"),
    ({"variants": [{"id": "sql-900-v1", "prompt": "p", "reference": "SELECT 2", "starter": "SELECT 3"}]},
     "starter exactly when"),
    ({"variants": [{"id": "sql-900-v1", "prompt": "p", "reference": "SELECT 2", "ask": "a"}]}, "needs clarify"),
])
def test_bad_new_fields_are_rejected(tmp_path, extra, message):
    path = tmp_path / "sql" / "sql-900.yaml"
    path.parent.mkdir()
    with pytest.raises(ProblemError, match=message):
        parse_problem(yaml.safe_load(yaml.safe_dump(base(**extra))), path)


# --- lessons ---------------------------------------------------------------------------------------

def test_the_new_lessons_are_on_the_path():
    assert {"sql-unfamiliar", "e-sql-docs", "e-sql-review"} <= set(LESSONS)
    llm = LESSONS["c-llm"].body
    assert "MCP" in llm and "context window" in llm
