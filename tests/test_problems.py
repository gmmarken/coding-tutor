from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tutor.problems import ProblemError, load_problems, parse_problem

VALID_SQL = {
    "id": "sql-900",
    "track": "sql",
    "topic": "joins/inner",
    "difficulty": "easy",
    "title": "Example",
    "prompt": "Return every customer_id.",
    "tables": ["customers"],
    "reference": "SELECT customer_id FROM customers",
    "hints": ["nudge", "concept", "skeleton"],
}


def sql_path(pid="sql-900"):
    return Path("problems/sql") / f"{pid}.yaml"


def test_repo_problems_load():
    problems = load_problems()
    assert problems, "no problems found"
    assert all(p.track in ("sql", "python", "concept", "behavioral", "case") for p in problems)


def test_every_sql_reference_runs_and_returns_rows(con):
    for p in load_problems():
        if p.track != "sql":
            continue
        for item_id, query in [(p.id, p.reference), *((v.id, v.reference) for v in p.variants)]:
            rows = con.execute(query).fetchall()
            assert rows, f"{item_id}: reference returned no rows"


def test_references_use_only_their_declared_tables():
    import re
    from tutor.datagen import TABLES
    for p in load_problems():
        if p.track != "sql":
            continue
        for item_id, query, declared in [(p.id, p.reference, p.tables),
                                         *((v.id, v.reference, v.tables) for v in p.variants)]:
            used = {t for t in TABLES if re.search(rf"\b{t}\b", query)}
            assert used == set(declared), f"{item_id}: uses {sorted(used)}, declares {sorted(declared)}"


def test_valid_problem_parses():
    p = parse_problem(dict(VALID_SQL), sql_path())
    assert p.track == "sql" and p.tables == ("customers",) and not p.order_matters


@pytest.mark.parametrize("change, message", [
    ({"track": "sports"}, "track must be one of"),
    ({"difficulty": "brutal"}, "difficulty"),
    ({"hints": ["only one"]}, "exactly 3"),
    ({"tables": ["customer"]}, "unknown tables"),
    ({"reference": "DELETE FROM customers"}, "must start with SELECT, WITH or PIVOT"),
    ({"prompt": "  "}, "'prompt' must be non-empty"),
    ({"id": "sql-901"}, "file name must match id"),
    ({"variants": [{"id": "sql-900-x", "prompt": "p", "reference": "SELECT 1"}]}, "sql-900-v1"),
])
def test_invalid_problems_are_rejected(change, message):
    with pytest.raises(ProblemError, match=message):
        parse_problem({**VALID_SQL, **change}, sql_path())


def test_other_tracks_need_their_own_answer_format():
    base = {k: v for k, v in VALID_SQL.items() if k not in ("tables", "reference")}
    with pytest.raises(ProblemError, match="tests"):
        parse_problem({**base, "id": "py-900", "track": "python", "function": "f", "solution": "def f(): pass"},
                      Path("problems/python/py-900.yaml"))
    cpath = Path("problems/concept/concept-900.yaml")
    concept = parse_problem({**base, "id": "concept-900", "track": "concept",
                             "rubric": ["a", "b", "c"], "answer": "An example."}, cpath)
    assert concept.rubric == ("a", "b", "c") and concept.answer == "An example."
    with pytest.raises(ProblemError, match="at least 3 points"):
        parse_problem({**base, "id": "concept-900", "track": "concept", "rubric": ["a"], "answer": "x"}, cpath)
    with pytest.raises(ProblemError, match="'answer'"):
        parse_problem({**base, "id": "concept-900", "track": "concept", "rubric": ["a", "b", "c"]}, cpath)


def test_duplicate_ids_across_tracks_are_rejected(tmp_path):
    (tmp_path / "sql").mkdir()
    (tmp_path / "concept").mkdir()
    (tmp_path / "sql" / "sql-900.yaml").write_text(yaml.safe_dump(VALID_SQL))
    assert len(load_problems(tmp_path)) == 1

    same_id = {k: v for k, v in VALID_SQL.items() if k not in ("tables", "reference")}
    same_id.update(track="concept", rubric=["a", "b", "c"], answer="An example.")
    (tmp_path / "concept" / "sql-900.yaml").write_text(yaml.safe_dump(same_id))
    with pytest.raises(ProblemError, match="already used"):
        load_problems(tmp_path)
