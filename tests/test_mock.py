"""Timed mock rounds: the plan, the rules the log enforces, the report, and the page."""
from __future__ import annotations

from datetime import datetime, timedelta

import duckdb
import pytest

from tests.test_app import APPROACH, app, area, fresh, goto, new_user  # noqa: F401  (fixtures)
from tests.test_course import pass_unit, state
from tests.test_course import UNITS
from tests.test_skills import BY_ID, P, S
from tutor import mock, paths
from tutor.attempts import AttemptLog, RuleError
from tutor.course import Step, attempt_passes
from tutor.drill import build_queue
from tutor.ramp import LEVELS, RampState, ramp_states


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 9)

    def __call__(self):
        return self.t


class Right:
    correct, summary, elapsed_ms = True, "ok", 1.0


class Wrong(Right):
    correct = False


@pytest.fixture()
def clock():
    return Clock()


@pytest.fixture()
def log(tmp_path, clock):
    return AttemptLog(tmp_path / "a.duckdb", now=clock)


def at_level(n):
    return {t: RampState(t, LEVELS[n - 1], 0, 0, 0) for t in ("sql", "python")}


def begin(log, n=2):
    items = [("sql-010", None), ("sql-011", "sql-011-v1")][:n]
    mid = log.start_mock("sql", items, 600)
    aids = [log.start(BY_ID[p], variant_id=v, source="mock", mock_id=mid) for p, v in items]
    for a in aids:
        log.explain(a, APPROACH)
    return mid, aids


# --- the plan ----------------------------------------------------------------------------------

@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("kind", list(mock.KINDS))
def test_a_round_can_be_planned_at_every_level(kind, level):
    items, limit = mock.plan(kind, S, P, [], at_level(level), seed=1)
    assert len(items) == (4 if kind == "mixed" else 3) and len({p for p, _ in items}) == len(items)
    ds = [BY_ID[p].difficulty for p, _ in items]
    assert limit == 60 * sum(mock.MINUTES[d] for d in ds)
    assert ds == sorted(ds, key=["easy", "medium", "hard"].index)
    tracks = {BY_ID[p].track for p, _ in items}
    assert tracks == ({"sql", "python"} if kind == "mixed" else {kind})
    path_only = {pid for s in S if s.path_only for pid in s.problem_ids}
    assert not {p for p, _ in items} & path_only


def test_rounds_get_harder_with_the_ramp():
    def hard(n):
        return sum(d == "hard" for _, d in mock.difficulties("sql", {"sql": LEVELS[n - 1]}))
    assert [hard(n) for n in range(1, 6)] == [0, 0, 1, 2, 3]


# --- the rules -----------------------------------------------------------------------------------

def test_one_submit_each_and_no_help(log):
    _, (a, b) = begin(log)
    log.submit(a, "SELECT 1", Wrong)
    with pytest.raises(RuleError, match="one submit"):
        log.submit(a, "SELECT 2", Right)
    for action in (log.hint, log.coach):
        with pytest.raises(RuleError, match="No help"):
            action(b)
    with pytest.raises(RuleError, match="No help"):
        log.reveal(a)
    assert not log.get(a).solved and log.get(b).hints_used == 0


def test_nothing_counts_after_the_clock_runs_out(log, clock):
    mid, (a, b) = begin(log)
    clock.t += timedelta(seconds=599)
    log.submit(a, "SELECT 1", Right)
    clock.t += timedelta(seconds=1)
    with pytest.raises(RuleError, match="Time's up"):
        log.submit(b, "SELECT 1", Right)
    assert log.running_mock() is None
    clock.t += timedelta(hours=3)
    log.end_mock(mid)
    assert log.get_mock(mid).ended_at == log.get_mock(mid).deadline
    with pytest.raises(RuleError):
        log.submit(b, "SELECT 1", Right)
    with pytest.raises(RuleError, match="No help"):     # its answer is in the report, not here
        log.hint(b)


def test_ending_early_stops_submits(log, clock):
    mid, (a, _) = begin(log)
    clock.t += timedelta(seconds=60)
    log.end_mock(mid)
    with pytest.raises(RuleError, match="over"):
        log.submit(a, "SELECT 1", Right)
    first_end = log.get_mock(mid).ended_at
    clock.t += timedelta(seconds=60)
    log.end_mock(mid)
    assert log.get_mock(mid).ended_at == first_end


def test_one_round_at_a_time(log):
    mid, _ = begin(log)
    with pytest.raises(RuleError, match="already running"):
        log.start_mock("sql", [("sql-010", None)], 60)
    log.end_mock(mid)
    assert log.start_mock("sql", [("sql-010", None)], 60) == mid + 1


def test_a_round_survives_a_restart(log, clock, tmp_path):
    mid, _ = begin(log)
    m = AttemptLog(tmp_path / "a.duckdb", now=clock).running_mock()
    assert m.mock_id == mid and m.items == (("sql-010", None), ("sql-011", "sql-011-v1"))


def test_other_attempts_are_unaffected_by_a_round(log):
    begin(log)
    a = log.start(BY_ID["sql-012"])
    log.explain(a, APPROACH)
    log.submit(a, "SELECT 1", Wrong)
    log.submit(a, "SELECT 1", Wrong)
    assert log.hint(a) == 0
    log.reveal(a)


# --- the report ------------------------------------------------------------------------------------

def test_report(log, clock):
    mid = log.start_mock("sql", [("sql-010", None), ("sql-011", None), ("sql-012", None)], 600)
    for pid, g in (("sql-010", Right), ("sql-011", Wrong)):
        a = log.start(BY_ID[pid], source="mock", mock_id=mid)
        log.explain(a, APPROACH)
        clock.t += timedelta(seconds=100)
        log.submit(a, "SELECT 1", g)
    log.end_mock(mid)
    r = mock.report(log.get_mock(mid), log.history(), clock.t)
    assert [o.result for o in r.outcomes] == ["correct", "wrong", "blank"]
    assert not r.passed and r.headline == "Not passed: 1 of 3 correct in 3:20"
    assert log.last_submission(r.outcomes[0].attempt.attempt_id) == ("ok", "SELECT 1")


def test_one_miss_still_passes(log, clock):
    mid, (a, b) = begin(log)
    log.submit(a, "SELECT 1", Right)
    log.end_mock(mid)
    assert mock.report(log.get_mock(mid), log.history(), clock.t).passed


def test_attempts_outside_the_round_dont_count_in_its_report(log, clock):
    mid = log.start_mock("sql", [("sql-010", None)], 600)
    a = log.start(BY_ID["sql-010"])
    log.explain(a, APPROACH)
    log.submit(a, "SELECT 1", Right)
    assert mock.report(log.get_mock(mid), log.history(), clock.t).outcomes[0].result == "blank"


def test_a_miss_in_a_round_goes_to_review_and_the_ramp(log):
    _, (a, b) = begin(log)
    log.submit(a, "SELECT 1", Wrong)
    log.submit(b, "SELECT 1", Right)
    assert [q.problem_id for q in build_queue(P, log.history())] == ["sql-010"]
    r = ramp_states(P, log.history())["sql"]
    assert (r.clean, r.tries) == (1, 2)


def test_an_older_log_is_upgraded(tmp_path):
    f = tmp_path / "old.duckdb"
    AttemptLog(f)
    con = duckdb.connect(str(f))
    for sql in ("DROP TABLE mocks", "DROP TABLE mock_items", "ALTER TABLE attempts DROP COLUMN source",
                "ALTER TABLE attempts DROP COLUMN mock_id", "ALTER TABLE attempts DROP COLUMN target_seconds",
                "INSERT INTO attempts (problem_id, track, is_retry, started_at) VALUES ('sql-001', 'sql', FALSE, now()::TIMESTAMP)"):
        con.execute(sql)
    con.close()
    log = AttemptLog(f)
    a = log.history()[0]
    assert (a.problem_id, a.source, a.mock_id, a.target_seconds) == ("sql-001", None, None, 300)
    assert log.mocks() == []
    assert log.get(log.start(BY_ID["sql-026"])).target_seconds == 600       # hard


# --- capstones -------------------------------------------------------------------------------------

CAPS = [u for u in UNITS if u.stage == "test"]
REST = [u for u in UNITS if u.stage != "test"]


def test_capstones_open_together_in_the_test_stage_and_never_block():
    c = state()
    assert all(u.status == "locked" for u in c.stage("test"))
    c = state(skipped=[u.id for u in REST])
    assert c.current_stage == "test" and c.next_step is None
    assert all(u.status == "current" for u in c.stage("test"))
    c = state(skipped=[u.id for u in UNITS])                 # a capstone can't be skipped
    assert all(u.status == "current" for u in c.stage("test"))


def test_a_capstone_step_needs_no_help_and_has_no_clock():
    from tests.test_course import att
    step = CAPS[0].steps[0]
    assert step.untimed and Step("u", "capstone", "x").kind == "capstone"
    assert attempt_passes("capstone", att(step.ref))
    assert not attempt_passes("capstone", att(step.ref, clean=False, hints=1))
    done = state([a for u in CAPS for a in pass_unit(u)], skipped=[u.id for u in REST])
    assert all(u.passed for u in done.stage("test"))


# --- the page ----------------------------------------------------------------------------------------

def start_round(at, kind="sql"):
    goto(at, "today")
    at.radio(key="practice").set_value("mock").run()
    assert not at.exception and at.title[0].value == "Mock round"
    at.button(key=f"mock_{kind}").click().run()
    assert not at.exception
    return AttemptLog(paths.ATTEMPTS_DB).running_mock()


def answer(at, m, i, right=True):
    if len(m.items) > 1:
        at.radio(key=f"mock_pos_{m.mock_id}").set_value(i).run()
    at.button(key="mock_open").click().run()
    if any(t.key.startswith("clarify_") for t in at.text_area):     # a vague request comes first
        area(at, "clarify_").input("Which period, which measure, and do the open conversations count?")
        at.button(key="clarify").click().run()
    area(at, "explain_").input(APPROACH)
    at.button(key="lock").click().run()
    pid, vid = m.items[i]
    p = BY_ID[pid]
    v = next((x for x in p.variants if x.id == vid), p)
    good = v.solution if p.track == "python" else v.reference
    bad = f"def {v.function}(*a):\n    return 'no'" if p.track == "python" else "SELECT 1"
    area(at, "code_" if p.track == "python" else "sql_").input(good if right else bad)
    at.button(key="run").click().run()
    assert not at.exception
    at.button(key="submit").click().run()
    assert not at.exception


def test_a_whole_round(app):
    m = start_round(app, "mixed")
    for i in range(4):
        answer(app, m, i, right=i != 2)
        said = " ".join(x.value for x in (*app.success, *app.error, *app.info))
        assert "You'll see how you did when the round ends" in said
        assert "Correct" not in said and "Solved" not in said and not app.error      # no result yet
    app.button(key="mock_end").click().run()
    assert not app.exception
    assert any("Passed: 3 of 4 correct" in x.value for x in app.success)
    labels = [e.label for e in app.expander]
    assert sum(x.startswith("✅ Correct") for x in labels) == 3 and sum(x.startswith("❌ Wrong") for x in labels) == 1
    app.button(key="mock_again").click().run()
    assert app.button(key="mock_sql") and any("Passed: 3 of 4" in x.value for x in app.success)


def test_nothing_else_is_open_during_a_round(app):
    start_round(app)
    for key in ("hint", "reveal", "stuck", "continue"):
        assert not [b for b in app.button if b.key == key]
    assert not [r for r in app.radio if r.key in ("mode", "practice")]


def test_ending_early_takes_two_steps(app):
    m = start_round(app)
    assert app.button(key="mock_end").disabled
    app.checkbox(key=f"mock_early_{m.mock_id}").check().run()
    app.button(key="mock_end").click().run()
    assert any("Not passed: 0 of 3 correct" in x.value for x in app.warning)


def test_submitting_stays_on_the_problem(app):
    m = start_round(app)
    answer(app, m, 1)
    assert app.radio(key=f"mock_pos_{m.mock_id}").value == 1


def test_a_button_moves_the_sidebar_too(new_user):
    """The widget's own value changes, or the browser would keep showing the old choice."""
    AttemptLog(paths.ATTEMPTS_DB).skip_units([u.id for u in UNITS])
    new_user.run()
    new_user.button(key="go_mock").click().run()
    assert (new_user.radio(key="mode").value, new_user.radio(key="practice").value) == ("practice", "mock")
    new_user.radio(key="practice").set_value("all").run()
    assert new_user.radio(key="practice").value == "all"
    assert not new_user.exception and not new_user.warning


def test_a_draft_survives_switching_problems(app):
    m = start_round(app)
    app.button(key="mock_open").click().run()
    area(app, "explain_").input(APPROACH)
    app.button(key="lock").click().run()
    area(app, "sql_").input("SELECT 42").run()
    app.radio(key=f"mock_pos_{m.mock_id}").set_value(1).run()
    app.radio(key=f"mock_pos_{m.mock_id}").set_value(0).run()
    assert area(app, "sql_").value == "SELECT 42"


def test_the_report_shows_even_after_a_page_refresh(app):
    from streamlit.testing.v1 import AppTest
    from tests.test_app import APP
    m = start_round(app)
    again = AppTest.from_file(APP, default_timeout=30).run()      # a new browser session
    again.checkbox(key=f"mock_early_{m.mock_id}").check().run()
    again.button(key="mock_end").click().run()
    assert not again.exception and again.title[0].value == "Mock round"
    assert any("Not passed: 0 of 3" in x.value for x in again.warning)


def test_when_time_runs_out_the_report_shows(app):
    m = start_round(app)
    answer(app, m, 0)
    con = duckdb.connect(str(paths.ATTEMPTS_DB))
    con.execute("UPDATE mocks SET started_at = started_at - INTERVAL 2 HOUR")
    con.close()
    app.run()
    assert not app.exception
    assert any("Not passed: 1 of 3 correct" in x.value for x in app.warning)
    assert sum(e.label.startswith("⬜ Not answered") for e in app.expander) == 2


def test_the_test_stage_shows_the_ramp_the_mocks_and_the_capstones(new_user):
    assert not [b for b in new_user.button if b.key == "go_mock"]
    AttemptLog(paths.ATTEMPTS_DB).skip_units([u.id for u in UNITS])
    new_user.run()
    assert [(m.label, m.value) for m in new_user.metric] == [("SQL", "Level 1 of 5"), ("Python", "Level 1 of 5")]
    assert any(e.label.endswith("Capstone: the renewal desk · SQL") for e in new_user.expander)
    assert not [b for b in new_user.button if b.key == "skip_t-renewals"]
    new_user.button(key="go_mock").click().run()
    assert new_user.title[0].value == "Mock round"


def test_a_capstone_can_be_worked_through(new_user):
    from tests.test_app import answer_open_problem
    AttemptLog(paths.ATTEMPTS_DB).skip_units([u.id for u in UNITS])
    new_user.run()
    for u in CAPS:
        new_user.button(key=f"open_{u.id}").click().run()
        for i, _ in enumerate(u.steps):
            answer_open_problem(new_user)
            assert len([e for e in new_user.expander if e.label.startswith("Your answer to step")]) == i
            new_user.button(key="path_next").click().run()
            assert not new_user.exception
        assert new_user.title[0].value == "Your path"
    assert all(u.passed for u in state(AttemptLog(paths.ATTEMPTS_DB).history()).stage("test"))


def test_the_mixed_session_marks_its_attempts(app):
    goto(app, "today")
    app.button(key="start").click().run()
    a = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert a.source == "mixed" and a.mock_id is None


def test_a_try_started_elsewhere_isnt_reused_by_the_session(app):
    goto(app, "today")
    vid = app.selectbox(key="today_item").value
    pid = next(p.id for p in P if vid == p.id or vid in {v.id for v in p.variants})
    goto(app, "all")
    if BY_ID[pid].track != "sql":
        app.radio(key="track").set_value(BY_ID[pid].track).run()
    app.selectbox(key=f"problem_{BY_ID[pid].track}").set_value(pid).run()
    app.button(key="start").click().run()
    app.radio(key="practice").set_value("today").run()
    assert app.button(key="start") and not app.exception      # the session still needs its own start


def test_a_round_asks_for_questions_first_and_keeps_the_flawed_query(app):
    goto(app, "today")
    log = AttemptLog(paths.ATTEMPTS_DB)
    mid = log.start_mock("sql", [("sql-070", None), ("sql-074", None)], 900)
    app.run()
    app.button(key="mock_open").click().run()
    assert any(t.key.startswith("clarify_") for t in app.text_area)
    assert not any(t.key.startswith("explain_") for t in app.text_area)
    area(app, "clarify_").input("Which period, which measure, and do the open conversations count?")
    app.button(key="clarify").click().run()
    assert any(t.key.startswith("explain_") for t in app.text_area)
    app.radio(key=f"mock_pos_{mid}").set_value(1).run()
    app.button(key="mock_open").click().run()
    area(app, "explain_").input(APPROACH)
    app.button(key="lock").click().run()
    assert area(app, "sql_").value == BY_ID["sql-074"].starter
