"""Drive the Streamlit page headlessly. Every test points the app at temp files, never at data/."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tutor import paths
from tutor.attempts import AttemptLog

APP = str(Path(__file__).resolve().parents[1] / "app.py")
APPROACH = "Left join customers to deployments and keep the customers where nothing matched."
WRONG = "SELECT customer_id, company_name FROM customers"
RIGHT = ("SELECT c.customer_id, c.company_name FROM customers c WHERE NOT EXISTS "
         "(SELECT 1 FROM deployments d WHERE d.customer_id = c.customer_id)")


@pytest.fixture()
def app(practice_db, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "PRACTICE_DB", practice_db)
    monkeypatch.setattr(paths, "ATTEMPTS_DB", tmp_path / "attempts.duckdb")
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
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
    assert (tmp_path / "practice.duckdb").exists() and at.button(key="start")
