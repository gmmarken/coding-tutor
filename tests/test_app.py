"""Drive the Streamlit page headlessly. Every test points the app at temp files, never at data/."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tutor import ai_hints, paths
from tutor.attempts import AttemptLog
from tutor.course import load_course
from tutor.problems import load_problems

APP = str(Path(__file__).resolve().parents[1] / "app.py")
ALL_LESSONS = [p.stem for p in (Path(__file__).resolve().parents[1] / "problems" / "lessons").glob("*.md")]
UNITS = load_course(load_problems(), set(ALL_LESSONS))
APPROACH = "Left join customers to deployments and keep the customers where nothing matched."
WRONG = "SELECT customer_id, company_name FROM customers"
RIGHT = ("SELECT c.customer_id, c.company_name FROM customers c WHERE NOT EXISTS "
         "(SELECT 1 FROM deployments d WHERE d.customer_id = c.customer_id)")


@pytest.fixture()
def app(practice_db, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PRACTICE_DB", practice_db)
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    # Never call the real API from tests, even on a machine with credentials.
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: False)
    log = AttemptLog(tmp_path / "attempts.duckdb")
    for skill_id in ALL_LESSONS:  # most tests aren't about lessons: skip the lesson gate
        log.mark_lesson_read(skill_id)
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    goto(at, "all")  # most tests drive one chosen problem
    return at


def goto(at, mode):
    """Open a mode. The mixed session is the Test stage, so get there by skipping the path."""
    if mode == "today":
        AttemptLog(paths.ATTEMPTS_DB).skip_units([u.id for u in UNITS])
        at.run()
    if mode in ("today", "drill", "all"):
        at.radio(key="mode").set_value("practice").run()
        at.radio(key="practice").set_value(mode).run()
    else:
        at.radio(key="mode").set_value(mode).run()


def area(at, prefix):
    return next(t for t in at.text_area if t.key.startswith(prefix))


def started(at):
    at.button(key="start").click().run()
    assert not at.exception
    return at


def explained(at):
    area(started(at), "explain_").input(APPROACH)
    at.button(key="lock").click().run()
    return at


def test_prompt_and_clock_wait_for_start(app):
    assert app.title[0].value == "Customers who never deployed"
    assert "Customer success" not in " ".join(m.value for m in app.markdown)
    started(app)
    assert any("Customer success" in m.value for m in app.markdown)
    assert [m.label for m in app.metric] == ["Time"]


def test_editor_locked_until_approach_explained(app):
    started(app)
    assert area(app, "sql_").disabled and app.button(key="submit").disabled
    area(app, "explain_").input("anti join").run()
    app.button(key="lock").click().run()
    assert "at least 8 words" in app.warning[0].value
    assert area(app, "sql_").disabled
    area(app, "explain_").input(APPROACH)
    app.button(key="lock").click().run()
    assert not area(app, "sql_").disabled
    assert app.info[0].value == APPROACH


def test_run_shows_rows_without_grading(app):
    explained(app)
    area(app, "sql_").input("SELECT * FROM customers LIMIT 3")
    app.button(key="run").click().run()
    assert any("not graded" in c.value for c in app.caption)
    assert not app.success and not app.error
    assert AttemptLog(paths.ATTEMPTS_DB).history()[0].submissions == 0


def test_wrong_then_hint_then_reveal_then_right(app):
    explained(app)
    assert app.button(key="reveal").disabled

    area(app, "sql_").input(WRONG)
    app.button(key="submit").click().run()
    assert "Expected 42 rows" in app.error[0].value
    assert any("Shouldn't be there" in m.value for m in app.markdown)
    assert not app.button(key="reveal").disabled

    app.button(key="hint").click().run()
    assert any(m.value.startswith("**Hint 1 · nudge:**") for m in app.markdown)
    assert app.button(key="hint").label == "Hint (1/3)"

    app.button(key="reveal").click().run()
    assert any("LEFT JOIN deployments" in c.value for c in app.code)

    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()
    assert any("Correct" in m.value for m in app.success)
    assert app.metric[0].label == "Solved in"

    a = AttemptLog(paths.ATTEMPTS_DB).history()[0]
    assert a.solved and a.first_submit_correct is False and a.hints_used == 1 and a.revealed


def test_new_attempt_starts_over(app):
    explained(app)
    app.button(key="new").click().run()
    assert app.button(key="start")
    started(app)
    assert area(app, "explain_").key == "explain_2"
    assert len(AttemptLog(paths.ATTEMPTS_DB).history()) == 2


def test_offers_to_build_missing_practice_data(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PRACTICE_DB", tmp_path / "practice.duckdb")
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert "no practice data" in at.warning[0].value
    at.button(key="build").click().run()
    assert (tmp_path / "practice.duckdb").exists()
    assert [b for b in at.button if b.key == "continue"]  # the path


def test_drill_queue_offers_the_variant_after_a_miss(app):
    explained(app)
    app.button(key="hint").click().run()
    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()  # solved, but with a hint: not clean

    goto(app, "drill")
    assert not app.exception
    assert app.radio(key="practice").format_func("drill") == "Review queue (1 due)"
    assert "new variant" in app.selectbox(key="drill_item").format_func(app.selectbox(key="drill_item").value)
    assert any("Last time: 1 hint" in c.value for c in app.sidebar.caption)

    started(app)
    assert app.title[0].value == "Variant: anti join"
    assert any("deleted from the CRM" in m.value for m in app.markdown)
    area(app, "explain_").input("Keep deployments whose customer_id has no match in the customers table.")
    app.button(key="lock").click().run()
    area(app, "sql_").input("SELECT deployment_id, customer_id FROM deployments d WHERE NOT EXISTS "
                            "(SELECT 1 FROM customers c WHERE c.customer_id = d.customer_id)")
    app.button(key="submit").click().run()
    assert any("Correct: 6 rows" in m.value for m in app.success)

    latest = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert latest.variant_id == "sql-001-v1" and latest.is_retry and latest.first_submit_correct


def test_empty_drill_queue_says_so(app):
    goto(app, "drill")
    assert "Nothing due right now." in app.sidebar.info[0].value


def test_clean_variant_solve_clears_the_queue_after_moving_on(app):
    test_drill_queue_offers_the_variant_after_a_miss(app)
    assert any("Correct" in m.value for m in app.success)  # still pinned on the page
    app.button(key="new").click().run()
    assert "Nothing due right now." in app.sidebar.info[0].value


def test_progress_view_empty_then_with_numbers(app):
    goto(app, "progress")
    assert not app.exception and "No graded attempts yet" in app.info[0].value

    goto(app, "all")
    explained(app)
    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()
    goto(app, "progress")
    assert not app.exception
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Clean solves"] == "100%" and metrics["Problems tried"] == f"1 / {len(__import__('tutor.problems').problems.load_problems())}"
    assert metrics["Streak"] == "1 day(s)"
    assert any("joins/anti-join" in str(df.value) for df in app.dataframe)


def pick_python(app, problem_id):
    app.radio(key="track").set_value("python").run()
    app.selectbox(key="problem_python").set_value(problem_id).run()
    assert not app.exception
    return app


def test_python_problem_full_loop(app):
    pick_python(app, "py-001")
    assert app.title[0].value == "Normalize a company name"
    started(app)
    assert any("normalize_name(' Acme  Co ')" in c.value for c in app.code)  # examples shown
    code = area(app, "code_")
    assert code.disabled and "def normalize_name" in code.value  # starter prefilled, locked
    area(app, "explain_").input("Lower-case it, split on whitespace, and join the pieces with single spaces.")
    app.button(key="lock").click().run()

    area(app, "code_").input("def normalize_name(name):\n    return name.lower().strip()\n")
    app.button(key="run").click().run()
    assert any("Not graded" in w.value for w in [*app.warning, *app.info])
    app.button(key="submit").click().run()
    assert app.error[0].value.startswith("Passed 3 of 5")

    area(app, "code_").input("def normalize_name(name):\n    return ' '.join(name.lower().split())\n")
    app.button(key="submit").click().run()
    assert any("All 5 test(s) passed." in s.value for s in app.success)
    assert app.button(key="reveal").disabled  # solved: the reference is shown without a reveal
    assert any('" ".join(name.lower().split())' in c.value for c in app.code)
    latest = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert latest.problem_id == "py-001" and latest.solved and latest.track == "python"


def test_ai_hints_off_without_credentials(app):
    toggle = app.toggle(key="ai_hints")
    assert toggle.value is False and toggle.disabled
    assert any("no Anthropic key found" in c.value for c in app.sidebar.caption)


def test_ai_hint_shown_when_available(app, monkeypatch):
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: True)
    seen = {}

    def fake_generate(problem, level, secret=None, client=None, **context):
        seen.update(context, level=level, secret=secret)
        return "Which customers survive an inner join?"

    monkeypatch.setattr(ai_hints, "generate", fake_generate)
    app.run()
    toggle = app.toggle(key="ai_hints")
    assert not toggle.disabled  # credentials found: the switch can be turned on
    toggle.set_value(True).run()
    explained(app)
    area(app, "sql_").input(WRONG)
    app.button(key="submit").click().run()
    app.button(key="hint").click().run()
    assert any(m.value == "**Hint 1 · nudge · AI:** Which customers survive an inner join?" for m in app.markdown)
    assert seen["code"] == WRONG and "Expected 42 rows" in seen["last_result"] and seen["level"] == 0
    assert "LEFT JOIN deployments" in seen["secret"]  # passed only for the leak check

    for _ in range(2):
        app.button(key="hint").click().run()
    assert any(m.value.startswith("**Hint 3 · skeleton:**") for m in app.markdown)  # never AI
    assert AttemptLog(paths.ATTEMPTS_DB).history()[0].hints_used == 3


def test_selection_survives_starting_and_locking(app):
    """Regression: the label's status icon changes once an attempt starts, which used to
    reset the dropdown to the first problem."""
    app.selectbox(key="problem_sql").set_value("sql-009").run()
    started(app)
    assert app.title[0].value == "Each customer's latest ticket"
    area(app, "explain_").input(APPROACH)
    app.button(key="lock").click().run()
    assert app.title[0].value == "Each customer's latest ticket"
    assert app.selectbox(key="problem_sql").value == "sql-009"
    assert "🔁 sql-009" in app.selectbox(key="problem_sql").format_func("sql-009")


def test_concept_prompt_full_loop(app):
    app.radio(key="track").set_value("concept").run()
    app.selectbox(key="problem_concept").set_value("concept-002").run()
    assert app.title[0].value == "Webhooks vs polling"
    started(app)
    assert any("rubric appears only after" in i.value for i in app.info)
    assert not app.checkbox  # rubric hidden before speaking
    area(app, "explain_").input("Polling asks on a schedule, webhooks push to us; verify, dedupe, ack fast, backfill.")
    app.button(key="lock").click().run()
    assert app.button(key="submit").disabled and not app.checkbox

    app.button(key="spoken").click().run()
    boxes = app.checkbox
    assert len(boxes) == 5 and not app.button(key="submit").disabled
    for b in boxes[:3]:
        b.check()
    app.button(key="submit").click().run()
    assert "Covered 3 of 5 points; a pass needs 4." in app.error[0].value
    assert any("Not covered" in m.value for m in app.markdown)

    app.checkbox[3].check()
    app.button(key="submit").click().run()
    assert any("Covered 4 of 5 points." in m.value for m in app.success)
    assert app.button(key="reveal").disabled  # passed: the example answer is shown without a reveal
    assert any("idempotent" in m.value for m in app.markdown)

    a = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert a.track == "concept" and a.solved and a.first_submit_correct is False


def test_concept_hints_are_hand_written_even_with_ai_on(app, monkeypatch):
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: True)
    monkeypatch.setattr(ai_hints, "generate", lambda *a, **k: pytest.fail("AI called for a concept hint"))
    app.run()
    app.toggle(key="ai_hints").set_value(True).run()
    app.radio(key="track").set_value("concept").run()
    explained(app)
    app.button(key="hint").click().run()
    assert any(m.value.startswith("**Hint 1 · nudge:**") for m in app.markdown)


# --- Today mode ---------------------------------------------------------------------------

def solve_current(app, explanation=APPROACH):
    """Start the selected item and submit the known answer for it."""
    from tutor.problems import load_problems
    probs = {p.id: p for p in load_problems()}
    version = app.selectbox(key="today_item").value
    pid = version.split("-v")[0]
    p = probs[pid]
    v = next((x for x in p.variants if x.id == version), None)
    started(app)
    if any(t.key.startswith("clarify_") for t in app.text_area):   # a vague request comes first
        area(app, "clarify_").input("Which period, which measure, and do the open conversations count?")
        app.button(key="clarify").click().run()
    area(app, "explain_").input(explanation)
    app.button(key="lock").click().run()
    if p.track == "sql":
        area(app, "sql_").input(v.reference if v else p.reference)
    else:
        area(app, "code_").input(v.solution if v else p.solution)
    app.button(key="submit").click().run()
    assert not app.exception
    return p


def test_mixed_session_is_the_test_stage(fresh):
    assert "today" not in fresh.radio(key="practice").options
    assert any("open in the Test stage" in c.value for c in fresh.sidebar.caption)
    goto(fresh, "today")
    box = fresh.selectbox(key="today_item")
    assert len(box.options) == 5
    assert any("0 of 5 done" in c.value for c in fresh.sidebar.caption)
    assert fresh.button(key="start")  # practice only: no lesson screen first
    assert not any(v.startswith("concept") for v in box.options)


def test_today_solve_then_next_and_level_up(app):
    goto(app, "today")
    first = app.selectbox(key="today_item").value
    p = solve_current(app)
    assert any("Solved in" in m.value for m in app.success)
    assert any("Skill level up!" in m.value and "Learning" in m.value for m in app.sidebar.success)
    assert any("1 of 5 done" in c.value for c in app.sidebar.caption)
    assert "✅" in app.selectbox(key="today_item").format_func(first)

    app.button(key="next_item").click().run()
    assert not app.exception and app.selectbox(key="today_item").value != first
    assert app.button(key="start")  # the next item is waiting to be started

    goto(app, "progress")
    skills_table = app.dataframe[0].value
    row = skills_table[skills_table["Level"] == "Learning"]
    assert len(row) == 1 and row.iloc[0]["Progress"].startswith("1 of ")



# --- lessons ------------------------------------------------------------------------------

@pytest.fixture()
def fresh(practice_db, tmp_path, monkeypatch):
    """The app with no lessons read yet."""
    monkeypatch.setattr(paths, "PRACTICE_DB", practice_db)
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    goto(at, "all")
    return at


def test_lesson_comes_before_a_new_skills_first_problem(fresh):
    assert any("New skill: **SQL joins, the basics**" in i.value for i in fresh.info)
    assert fresh.subheader[0].value == "SQL joins, the basics"
    assert not [b for b in fresh.button if b.key == "start"]
    fresh.button(key="lesson_done").click().run()
    assert fresh.button(key="start")
    assert AttemptLog(paths.ATTEMPTS_DB).lessons_read() == {"sql-joins-basics"}
    started(fresh)  # and the lesson stays one click away while learning
    assert any(e.label == "📖 Lesson: SQL joins, the basics" for e in fresh.expander)


def test_lesson_can_be_skipped(fresh):
    fresh.button(key="lesson_skip").click().run()
    assert fresh.button(key="start")


def test_skill_without_a_lesson_goes_straight_to_the_problem(fresh, monkeypatch):
    import tutor.lessons as lessons_mod
    real = lessons_mod.load_lessons
    monkeypatch.setattr(lessons_mod, "load_lessons",
                        lambda ids, *a, **k: {i: l for i, l in real(ids).items() if not i.startswith("c-")})
    fresh.run()
    fresh.radio(key="track").set_value("concept").run()
    assert fresh.button(key="start") and not [b for b in fresh.button if b.key == "lesson_done"]


def test_lessons_mode(fresh):
    goto(fresh, "lessons")
    assert not fresh.exception
    assert fresh.title[0].value == "SQL: choosing rows and columns"  # path order
    assert any("0 of 53 read" in c.value for c in fresh.sidebar.caption)
    fresh.button(key="mark_read").click().run()
    assert any("1 of 53 read" in c.value for c in fresh.sidebar.caption)
    goto(fresh, "progress")
    table = fresh.dataframe[0].value
    assert table.loc[table["Skill"] == "SQL joins, the basics", "Next"].item() == "read the lesson"
    assert table.loc[table["Skill"] == "Python fundamentals", "Next"].item() == "read the lesson"
    assert "SQL first steps" not in set(table["Skill"])  # Foundation checks have no levels


def test_finishing_a_session_shows_the_summary(app):
    goto(app, "today")
    for n in range(5):
        solve_current(app)
        if n < 4:
            app.button(key="next_item").click().run()
            assert not app.exception
    assert app.title[0].value == "Session done"
    assert app.subheader[0].value.startswith("5 of 5 clean")
    table = app.dataframe[0].value
    assert len(table) == 5 and set(table["Result"]) == {"✅ Clean"}
    assert any("Skill level-ups:" in m.value for m in app.success)
    ramp = [m.value for m in (*app.info, *app.success) if m.value.startswith(("**SQL:**", "**Python:**"))]
    assert len(ramp) == 2 and all("Level 1 of 5" in x for x in ramp)
    app.button(key="new_session_main").click().run()
    assert not app.exception and app.title[0].value != "Session done"
    assert any("0 of 5 done" in c.value for c in app.sidebar.caption)


# --- the path -----------------------------------------------------------------------------

@pytest.fixture()
def new_user(practice_db, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PRACTICE_DB", practice_db)
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    return at


def has(at, key):
    return any(b.key == key for b in at.button)


def answer_open_problem(at, *, right=True, hint=False):
    """Start the open path problem and submit; returns the version it was."""
    started(at)
    if any(t.key.startswith("clarify_") for t in at.text_area):   # a vague request comes first
        area(at, "clarify_").input("Which period, which measure, and do the open conversations count?")
        at.button(key="clarify").click().run()
    area(at, "explain_").input(APPROACH)
    at.button(key="lock").click().run()
    if hint:
        at.button(key="hint").click().run()
    a = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    p = next(p for p in load_problems() if p.id == a.problem_id)
    v = next((x for x in p.variants if x.id == a.variant_id), p)
    if p.track == "sql":
        area(at, "sql_").input(v.reference if right else "SELECT 1")
    else:
        area(at, "code_").input(v.solution if right else "def nope():\n    pass")
    at.button(key="submit").click().run()
    assert not at.exception
    return a.variant_id or a.problem_id


def test_new_user_lands_on_the_path_lesson_then_check(new_user):
    at = new_user
    assert at.radio(key="mode").value == "path" and at.title[0].value == "Your path"
    assert at.button(key="continue").label == "Start here"
    at.button(key="continue").click().run()
    assert at.title[0].value == "SQL: choosing rows and columns" and not has(at, "start")
    at.button(key="lesson_done").click().run()
    assert AttemptLog(paths.ATTEMPTS_DB).lessons_read() == {"f-sql-select"}
    answer_open_problem(at)
    assert not at.metric  # no clock on a check
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].untimed
    assert any("Unit passed: SQL: choosing rows and columns" in m.value for m in at.success)
    at.button(key="path_next").click().run()
    assert at.title[0].value == "Your path" and at.button(key="continue").label == "Continue"
    for title in ("Python: functions and strings", "SQL: sorting and top N"):
        at.button(key="continue").click().run()
        assert at.title[0].value == title
        at.button(key="lesson_done").click().run()
        answer_open_problem(at)
        at.button(key="path_next").click().run()
    at.button(key="continue").click().run()
    assert at.title[0].value == "Python: lists and loops"


def test_revealing_sends_you_to_another_version(new_user):
    at = new_user
    at.button(key="continue").click().run()
    at.button(key="lesson_skip").click().run()  # test out
    first = answer_open_problem(at, right=False)
    at.button(key="reveal").click().run()
    assert any("doesn't pass this step" in i.value for i in at.info)
    assert not has(at, "path_next")
    at.button(key="path_lesson").click().run()
    assert at.title[0].value == "SQL: choosing rows and columns"
    at.button(key="lesson_done").click().run()
    second = answer_open_problem(at)
    assert second != first and has(at, "path_next")


def test_both_versions_revealed_comes_round_fresh(new_user):
    at = new_user
    at.button(key="continue").click().run()
    at.button(key="lesson_skip").click().run()
    seen = []
    for _ in range(3):
        seen.append(answer_open_problem(at, right=False))
        at.button(key="reveal").click().run()
        at.button(key="path_retry").click().run()
        assert has(at, "start")
    assert seen[0] == seen[2] != seen[1]


def test_comparing_with_the_reference_after_solving_keeps_the_pass(new_user):
    at = new_user
    at.button(key="continue").click().run()
    at.button(key="lesson_skip").click().run()
    answer_open_problem(at)
    assert at.button(key="reveal").disabled
    assert any(e.label == "Reference answer" for e in at.expander)
    assert not AttemptLog(paths.ATTEMPTS_DB).history()[-1].revealed


def test_independent_step_needs_a_solve_without_hints(new_user):
    at = new_user
    at.button(key="skip_stage_foundation").click().run()
    at.button(key="continue").click().run()
    assert at.title[0].value == "SQL: building in steps (CTEs)"
    at.button(key="lesson_skip").click().run()
    answer_open_problem(at, hint=True)           # guided: a hint is fine
    at.button(key="path_next").click().run()
    first = answer_open_problem(at, hint=True)   # independent: it isn't
    assert any("solved this one with help" in i.value for i in at.info) and not has(at, "path_next")
    assert at.button(key="new").disabled
    at.button(key="path_retry").click().run()
    assert answer_open_problem(at) != first and has(at, "path_next")


def test_skip_undo_and_reaching_the_test_stage(new_user):
    at = new_user
    at.button(key="skip_f-sql-select").click().run()
    assert AttemptLog(paths.ATTEMPTS_DB).skipped_units() == {"f-sql-select"}
    at.button(key="unskip_f-sql-select").click().run()
    assert AttemptLog(paths.ATTEMPTS_DB).skipped_units() == set()
    at.button(key="skip_stage_foundation").click().run()
    at.button(key="unskip_stage_foundation").click().run()
    assert has(at, "skip_stage_foundation")
    at.button(key="skip_stage_foundation").click().run()
    at.button(key="skip_stage_execution").click().run()
    assert at.button(key="continue").label.startswith("Continue: start a mixed session")
    at.button(key="continue").click().run()
    assert at.radio(key="mode").value == "practice" and at.radio(key="practice").value == "today"
    goto(at, "progress")
    n = sum(u.stage == "foundation" for u in UNITS)
    assert any(f"0 of {n} passed ({n} skipped)" in m.value for m in at.markdown)


def test_a_new_user_can_pass_every_foundation_unit_in_order(new_user):
    at = new_user
    for u in (u for u in UNITS if u.stage == "foundation"):
        at.button(key="continue").click().run()
        assert has(at, "lesson_done"), u.id
        at.button(key="lesson_done").click().run()
        for i, _ in enumerate(u.problem_steps):
            answer_open_problem(at)
            at.button(key="path_next").click().run()
            assert not at.exception, u.id
    assert at.title[0].value == "Your path"
    at.button(key="continue").click().run()
    assert at.title[0].value == "SQL: building in steps (CTEs)"
    assert len(AttemptLog(paths.ATTEMPTS_DB).history()) == 19


def test_a_foundation_check_shows_its_lesson_off_the_path(new_user):
    at = new_user
    goto(at, "practice")
    at.radio(key="practice").set_value("all").run()
    assert not at.exception
    sql037 = next(sb for sb in at.selectbox if any("Large live deployments" in o for o in sb.options))
    sql037.set_value(next(o for o in sql037.options if "Large live deployments" in o)).run()
    assert any("SQL: choosing rows and columns" in e.label for e in at.expander)


# --- I'm stuck --------------------------------------------------------------------------------

def coach_on(at, monkeypatch, text="Which rows would an inner join drop?"):
    calls = []

    def fake_ask(system, messages, client=None):
        calls.append((system, messages))
        return text
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: True)
    monkeypatch.setattr(ai_hints, "ask", fake_ask)
    at.run()
    at.toggle(key="ai_hints").set_value(True).run()
    return calls


def test_stuck_without_a_key_asks_hand_written_questions_and_is_free(app):
    started(app)
    app.button(key="stuck").click().run()
    assert app.chat_input(key="coach_say").disabled
    app.button(key="starter_start").click().run()
    assert any("Which table has one row" in m.value for m in app.markdown)
    assert not app.exception and AttemptLog(paths.ATTEMPTS_DB).history()[-1].coach_replies == 0


def test_stuck_conversation_counts_as_help(app, monkeypatch):
    calls = coach_on(app, monkeypatch)
    explained(app)
    area(app, "sql_").input(WRONG)
    app.button(key="submit").click().run()
    app.button(key="stuck").click().run()
    app.button(key="starter_wrong").click().run()
    assert any(m.value == "Which rows would an inner join drop?" for m in app.markdown)
    app.chat_input(key="coach_say").set_value("The ones with no match?").run()
    assert not app.exception and len(calls) == 2
    sent = calls[1][1]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert WRONG in sent[-1]["content"] and "Expected 42 rows" in sent[-1]["content"]
    assert "NOT EXISTS" not in str(sent) and "IS NULL" not in str(sent)
    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()
    a = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert a.solved and a.coach_replies == 2
    assert any("coach help" in m.value for m in app.success)
    app.chat_input(key="coach_say").set_value("Why does it work?").run()
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].coach_replies == 2  # free once solved


def test_a_leaky_reply_is_never_shown(app, monkeypatch):
    leak = "Use SELECT c.customer_id FROM customers c LEFT JOIN deployments."
    coach_on(app, monkeypatch, leak)
    started(app)
    app.button(key="stuck").click().run()
    app.button(key="starter_start").click().run()
    assert not any(leak in m.value for m in app.markdown)
    assert any("held back" in c.value for c in app.caption)
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].coach_replies == 0


def test_no_coach_on_spoken_concepts(app):
    app.radio(key="track").set_value("concept").run()
    started(app)
    assert not has(app, "stuck")


def test_lesson_coach_is_free_until_its_problem_is_open(new_user, monkeypatch):
    at = new_user
    at.button(key="continue").click().run()
    calls = coach_on(at, monkeypatch, "AND binds tighter than OR. What does that do to the first condition?")
    at.button(key="stuck").click().run()
    at.button(key="starter_explain").click().run()
    assert not at.exception and "Lesson: SQL: choosing rows and columns" in calls[0][1][0]["content"]
    assert any("AND binds tighter" in m.value for m in at.markdown)
    at.button(key="lesson_done").click().run()
    started(at)
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].coach_replies == 0
    at.button(key="step_f-sql-select/lesson/f-sql-select").click().run()
    at.button(key="starter_when").click().run()
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].coach_replies == 1


def test_coach_help_on_an_independent_step_needs_another_version(new_user, monkeypatch):
    at = new_user
    at.button(key="skip_stage_foundation").click().run()
    at.button(key="continue").click().run()
    at.button(key="lesson_skip").click().run()
    answer_open_problem(at)
    at.button(key="path_next").click().run()
    coach_on(at, monkeypatch)
    started(at)
    at.button(key="stuck").click().run()
    at.button(key="starter_question").click().run()
    area(at, "explain_").input(APPROACH)
    at.button(key="lock").click().run()
    p = next(p for p in load_problems() if p.id == AttemptLog(paths.ATTEMPTS_DB).history()[-1].problem_id)
    area(at, "sql_").input(p.reference)
    at.button(key="submit").click().run()
    assert any("solved this one with help" in i.value for i in at.info) and not has(at, "path_next")


def test_library_lessons_have_the_coach_but_concepts_do_not(fresh):
    goto(fresh, "lessons")
    assert has(fresh, "stuck")
    fresh.selectbox(key="lesson_pick").set_value("c-apis").run()
    assert not fresh.exception and not has(fresh, "stuck")


# --- Execution and projects -------------------------------------------------------------------

def test_every_execution_unit_can_be_passed_in_order(new_user):
    at = new_user
    at.button(key="skip_stage_foundation").click().run()
    for u in (u for u in UNITS if u.stage == "execution"):
        at.button(key="continue").click().run()
        if u.lesson:
            at.button(key="lesson_done").click().run()
        for _ in u.problem_steps:
            answer_open_problem(at)
            at.button(key="path_next").click().run()
            assert not at.exception, u.id
        assert at.title[0].value == "Your path", u.id
    assert at.button(key="continue").label.startswith("Continue: start a mixed session")


def test_a_project_step_shows_the_brief_and_your_earlier_answers(new_user):
    at = new_user
    ids = [u.id for u in UNITS]
    AttemptLog(paths.ATTEMPTS_DB).skip_units(ids[:ids.index("e-project-accounts")])
    at.run()
    at.button(key="continue").click().run()
    assert any("Before quarterly reviews" in i.value for i in at.info)
    assert not any("Your answer to step" in e.label for e in at.expander)
    answer_open_problem(at)
    at.button(key="path_next").click().run()
    mine = [e for e in at.expander if e.label == "Your answer to step 1: Account review 1: live seats"]
    assert mine and "live_seats" in mine[0].code[0].value
    answer_open_problem(at, right=False)
    at.button(key="reveal").click().run()
    assert any("Try another version." in i.value and "lesson" not in i.value for i in at.info)
    assert not has(at, "path_lesson")
    at.button(key="path_retry").click().run()     # the variant is about another tier
    assert any("another version of the question" in c.value for c in at.caption)


def test_home_page_shows_projects(new_user):
    labels = [e.label for e in new_user.expander]
    assert any(lb.endswith("Project: account review · SQL") for lb in labels)
    assert any(lb.endswith("Project: usage report · SQL and Python") for lb in labels)


# --- step 17: unfamiliar ground ---------------------------------------------------------------

def pick_sql(app, problem_id):
    app.selectbox(key="problem_sql").set_value(problem_id).run()
    assert not app.exception
    return started(app)


def test_a_review_problem_starts_with_the_flawed_query(app):
    from tutor.problems import load_problems
    p = {x.id: x for x in load_problems()}["sql-074"]
    pick_sql(app, "sql-074")
    assert area(app, "sql_").value == p.starter
    assert any("query to check" in c.value for c in app.caption)


def test_a_docs_problem_shows_its_card_and_needs_the_syntax(app):
    pick_sql(app, "sql-072")
    assert any("Docs card" in e.label for e in app.expander)
    area(app, "explain_").input("Number each deployment's June calls slowest first and keep the first one.")
    app.button(key="lock").click().run()
    area(app, "sql_").input("""SELECT deployment_id, tool, latency_ms FROM (
        SELECT c.deployment_id, a.tool, a.latency_ms,
               ROW_NUMBER() OVER (PARTITION BY c.deployment_id ORDER BY a.latency_ms DESC, a.action_id) AS rn
        FROM agent_actions a JOIN conversations c ON c.conversation_id = a.conversation_id
        WHERE a.status <> 'retried' AND a.latency_ms IS NOT NULL
          AND a.called_at >= TIMESTAMP '2026-06-01' AND a.called_at < TIMESTAMP '2026-07-01') WHERE rn = 1""")
    app.button(key="submit").click().run()
    assert any("asks you to use QUALIFY" in e.value for e in app.error)


def test_a_vague_request_comes_before_the_spec(app):
    pick_sql(app, "sql-070")
    page = " ".join(m.value for m in app.markdown)
    assert "What you agreed" not in page and not any(t.key.startswith("explain_") for t in app.text_area)
    assert any("How's the AI agent doing" in i.value for i in app.info)
    area(app, "clarify_").input("which period?")
    app.button(key="clarify").click().run()
    assert any("at least 8 words" in w.value for w in app.warning)
    area(app, "clarify_").input("Which period, what counts as doing well, and do open conversations count?")
    app.button(key="clarify").click().run()
    page = " ".join(m.value for m in app.markdown)
    assert "What you agreed with the VP" in page and any(t.key.startswith("explain_") for t in app.text_area)
    assert any("strong answer covers" in e.label for e in app.expander)
    assert AttemptLog(paths.ATTEMPTS_DB).history()[-1].clarify_text.startswith("Which period")


def test_the_mixed_session_hides_titles_until_done(app):
    from tutor.problems import load_problems
    titles = {p.title for p in load_problems()}
    goto(app, "today")
    box = app.selectbox(key="today_item")
    labels = list(box.options)          # already formatted
    assert all(l.startswith("◻️ ") and l.split(" ", 1)[1] not in titles for l in labels)
    assert app.title[0].value not in titles
    p = solve_current(app)
    assert app.title[0].value == p.title or app.title[0].value.startswith("Variant")
