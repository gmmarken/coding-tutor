from __future__ import annotations

import pytest

from tutor.problems import load_problems
from tutor.pyrunner import example_cases, grade_python, normalize, run_cases, run_examples, show

PY = [p for p in load_problems() if p.track == "python"]
CASES = [{"args": [" Acme  Co "], "expected": "acme co"}, {"args": ["X"], "expected": "x"}]


def _versions():
    for p in PY:
        yield p, None, p.solution, p.starter
        for v in p.variants:
            yield p, v.id, v.solution, v.starter


@pytest.mark.parametrize("problem, variant_id, solution, starter", list(_versions()),
                         ids=lambda x: getattr(x, "id", x) if not isinstance(x, str) or len(x) < 20 else "")
def test_every_solution_passes_and_every_bug_starter_fails(problem, variant_id, solution, starter):
    g = grade_python(problem, solution, variant_id)
    assert g.correct, f"{variant_id or problem.id}: solution fails: {g.summary}"
    body = [line.strip() for line in (starter or "").splitlines()
            if line.strip() and not line.strip().startswith(("import ", "from ", "def "))]
    if body and body != ["..."]:  # a real (buggy) starter, not a stub
        assert not grade_python(problem, starter, variant_id).correct, \
            f"{variant_id or problem.id}: the buggy starter passes every test"


def test_python_problems_in_the_planned_mix():
    topics = [p.topic.split("/")[0] for p in PY]
    assert len(PY) == 41
    assert (topics.count("fundamentals"), topics.count("pandas"), topics.count("dsa"),
            topics.count("debugging"), topics.count("project"), topics.count("capstone")) == (16, 11, 6, 4, 2, 2)
    assert {p.difficulty for p in PY} == {"easy", "medium", "hard"}


def test_pass_fail_and_messages():
    assert run_cases("def f(s):\n    return ' '.join(s.lower().split())", "f", CASES).correct
    g = run_cases("def f(s):\n    return s.lower()", "f", CASES)
    assert not g.correct and g.summary.startswith("Passed 1 of 2") and g.cases[0].got == " acme  co "


@pytest.mark.parametrize("code, message", [
    ("", "Write some code first"),
    ("def f(s) return", "SyntaxError"),
    ("def g(s): return s", "no function named 'f'"),
    ("def f(s):\n    return 1/0", "ZeroDivisionError: division by zero (line 2"),
    ("def f(s):\n    open('x.txt', 'w').write('a' * 20_000_000)", "File too large"),
])
def test_errors_are_reported_not_raised(code, message):
    assert message in run_cases(code, "f", CASES).summary


def test_infinite_loop_is_stopped():
    g = run_cases("def f(s):\n    while True:\n        pass", "f", CASES, timeout_sec=2)
    assert not g.correct and "Stopped after 2 seconds" in g.summary


def test_prints_are_captured_not_mixed_into_results():
    g = run_cases("def f(s):\n    print('debug', s)\n    return s.lower().strip()", "f", CASES[1:])
    assert g.correct and "debug X" in g.stdout


def test_dataframes_compare_by_values_and_explain_series():
    df_case = [{"args": [{"df": [{"p": "P1"}, {"p": "p1 "}, {"p": "P2"}]}],
                "expected": {"df": [{"priority": "P1", "n": 2}, {"priority": "P2", "n": 1}]}}]
    good = ("def f(df):\n    s = df.p.str.strip().str.upper()\n"
            "    return s.value_counts().rename_axis('priority').reset_index(name='n')")
    assert run_cases(good, "f", df_case, ordered=False).correct
    series = "def f(df):\n    return df.p.str.strip().str.upper().value_counts()"
    assert "returned a Series" in run_cases(series, "f", df_case, ordered=False).summary
    # a groupby result with the key still in the index counts as a column
    index_kept = ("def f(df):\n    s = df.p.str.strip().str.upper()\n"
                  "    return s.groupby(s).size().rename('n').rename_axis('priority').to_frame()")
    assert run_cases(index_kept, "f", df_case, ordered=False).correct


def test_normalize_rules():
    assert normalize([1, 2.0]) == normalize((1.0, 2))
    assert normalize([2, 1], ordered=False) == normalize([1, 2], ordered=False)
    assert normalize({"dict": [[5, "a"]]}) == normalize({5: "a"})
    assert normalize({"set": [2, 1]}) == normalize({"set": [1, 2]})
    assert show({"dict": [["a", 1]]}) == "{'a': 1}"


def test_run_shows_only_examples():
    p = next(p for p in PY if p.id == "py-001")
    assert len(example_cases(list(p.tests))) == 2
    g = run_examples(p, p.solution)
    assert g.correct and len(g.cases) == 2
