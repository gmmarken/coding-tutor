"""Drive the Streamlit page headlessly. Every test points the app at temp files, never at data/."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tutor import ai_hints, paths
from tutor.attempts import AttemptLog

APP = str(Path(__file__).resolve().parents[1] / "app.py")
ALL_LESSONS = [p.stem for p in (Path(__file__).resolve().parents[1] / "problems" / "lessons").glob("*.md")]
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
    at.radio(key="mode").set_value("all").run()  # most tests drive one chosen problem
    return at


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
    assert [b for b in at.button if b.key in ("start", "lesson_done")]  # first a lesson, or the problem


def test_drill_queue_offers_the_variant_after_a_miss(app):
    explained(app)
    app.button(key="hint").click().run()
    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()  # solved, but with a hint: not clean

    app.radio(key="mode").set_value("drill").run()
    assert not app.exception
    assert app.radio(key="mode").format_func("drill") == "Drill queue (1 due)"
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
    app.radio(key="mode").set_value("drill").run()
    assert "Nothing due right now." in app.sidebar.info[0].value


def test_clean_variant_solve_clears_the_queue_after_moving_on(app):
    test_drill_queue_offers_the_variant_after_a_miss(app)
    assert any("Correct" in m.value for m in app.success)  # still pinned on the page
    app.button(key="new").click().run()
    assert "Nothing due right now." in app.sidebar.info[0].value


def test_progress_view_empty_then_with_numbers(app):
    app.radio(key="mode").set_value("progress").run()
    assert not app.exception and "No graded attempts yet" in app.info[0].value

    app.radio(key="mode").set_value("all").run()
    explained(app)
    area(app, "sql_").input(RIGHT)
    app.button(key="submit").click().run()
    app.radio(key="mode").set_value("progress").run()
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
    app.button(key="reveal").click().run()
    assert any('" ".join(name.lower().split())' in c.value for c in app.code)
    latest = AttemptLog(paths.ATTEMPTS_DB).history()[-1]
    assert latest.problem_id == "py-001" and latest.solved and latest.track == "python"


def test_ai_hints_off_without_credentials(app):
    toggle = app.toggle(key="ai_hints")
    assert toggle.value is False and toggle.disabled
    assert any("no Anthropic credentials" in c.value for c in app.sidebar.caption)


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
    app.button(key="reveal").click().run()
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
    area(app, "explain_").input(explanation)
    app.button(key="lock").click().run()
    if p.track == "sql":
        area(app, "sql_").input(v.reference if v else p.reference)
    else:
        area(app, "code_").input(v.solution if v else p.solution)
    app.button(key="submit").click().run()
    assert not app.exception
    return p


def test_today_is_the_default_and_starts_two_new_skills(practice_db, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PRACTICE_DB", practice_db)
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    monkeypatch.setattr(ai_hints, "credentials_present", lambda: False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert at.radio(key="mode").value == "today"
    box = at.selectbox(key="today_item")
    assert len(box.options) == 5
    assert any("0 of 5 done" in c.value for c in at.sidebar.caption)
    assert any(c.value.startswith("New skill:") for c in at.sidebar.caption)
    assert any("New skill:" in i.value for i in at.info)  # no lessons read yet: the lesson comes first


def test_today_solve_then_next_and_level_up(app):
    app.radio(key="mode").set_value("today").run()
    first = app.selectbox(key="today_item").value
    p = solve_current(app)
    assert any("Solved in" in m.value for m in app.success)
    assert any("Level up!" in m.value and "Learning" in m.value for m in app.sidebar.success)
    assert any("1 of 5 done" in c.value for c in app.sidebar.caption)
    assert "✅" in app.selectbox(key="today_item").format_func(first)

    app.button(key="next_item").click().run()
    assert not app.exception and app.selectbox(key="today_item").value != first
    assert app.button(key="start")  # the next item is waiting to be started

    app.radio(key="mode").set_value("progress").run()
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
    at.radio(key="mode").set_value("all").run()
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
    fresh.radio(key="mode").set_value("lessons").run()
    assert not fresh.exception
    assert fresh.title[0].value == "Python fundamentals"
    assert any("0 of 15 read" in c.value for c in fresh.sidebar.caption)
    fresh.button(key="mark_read").click().run()
    assert any("1 of 15 read" in c.value for c in fresh.sidebar.caption)
    fresh.radio(key="mode").set_value("progress").run()
    table = fresh.dataframe[0].value
    assert table.loc[table["Skill"] == "SQL joins, the basics", "Next"].item() == "read the lesson"
    assert table.loc[table["Skill"] == "Python fundamentals", "Next"].item() == "not started yet"


def test_finishing_a_session_shows_the_summary(app):
    app.radio(key="mode").set_value("today").run()
    for n in range(5):
        solve_current(app)
        if n < 4:
            app.button(key="next_item").click().run()
            assert not app.exception
    assert app.title[0].value == "Session done"
    assert app.subheader[0].value.startswith("5 of 5 clean")
    table = app.dataframe[0].value
    assert len(table) == 5 and set(table["Result"]) == {"✅ Clean"}
    assert any("Level-ups:" in m.value for m in app.success)
    assert any(m.value.startswith("**Next new skill:**") for m in app.markdown)
    app.button(key="new_session_main").click().run()
    assert not app.exception and app.title[0].value != "Session done"
    assert any("0 of 5 done" in c.value for c in app.sidebar.caption)
