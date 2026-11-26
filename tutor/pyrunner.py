"""Run and grade Python answers against a problem's test cases. No model involved.

    python -m tutor.pyrunner py-001 --file my_answer.py [--variant py-001-v1]

Your code runs in a separate Python process (isolated mode, a throwaway working folder,
CPU and file-size limits, a timeout), so an infinite loop or a crash can't take the app
down. The child only reports what your function returned; this module compares.

Comparison rules:
- Numbers at 2 decimal places (5 == 5.0); text exactly; lists and tuples alike.
- Lists and DataFrame rows in order, unless the problem sets order_matters: false.
- DataFrames by column name (column order doesn't matter) and row values. A named
  index (e.g. after groupby) becomes columns, as reset_index() would; an unnamed one
  (left over from filtering or sorting) is ignored.
- Dicts and sets ignore order.
"""
from __future__ import annotations

import argparse
import json
import resource
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from tutor.grader import normalize as _norm_scalar
from tutor.problems import Problem, load_problems

TIMEOUT_SEC = 10.0
CHILD = Path(__file__).with_name("_pychild.py")
EXAMPLES_DEFAULT = 2


@dataclass(frozen=True)
class CaseResult:
    index: int            # 1-based, as shown to the user
    args: list
    expected: object
    got: object = None    # what the function returned (encoded), if it returned
    error: str | None = None
    passed: bool = False
    note: str | None = None


@dataclass(frozen=True)
class PyGrade:
    correct: bool
    summary: str
    cases: tuple[CaseResult, ...] = ()
    elapsed_ms: float = 0.0
    stdout: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)


# --- comparison --------------------------------------------------------------------------

def _is_marker(v, key):
    return isinstance(v, dict) and set(v) == {key}


def normalize(v, ordered: bool = True):
    """Turn a value (expected from YAML, or got from the child) into a comparable form."""
    if _is_marker(v, "df"):
        rows = v["df"] or []
        cols = tuple(sorted({str(c) for r in rows for c in r}))
        body = [tuple(normalize(r.get(c), ordered) for c in cols) for r in rows]
        return ("df", cols, tuple(body) if ordered else tuple(sorted(body, key=repr)))
    if _is_marker(v, "set"):
        return ("set", tuple(sorted((normalize(x) for x in v["set"]), key=repr)))
    if _is_marker(v, "dict"):
        return ("dict", tuple(sorted(((normalize(k), normalize(x)) for k, x in v["dict"]), key=repr)))
    if _is_marker(v, "series"):
        return ("series", tuple(normalize(tuple(p)) for p in v["series"]["items"]))
    if isinstance(v, dict):  # a plain mapping in YAML is an expected dict
        return ("dict", tuple(sorted(((normalize(k), normalize(x)) for k, x in v.items()), key=repr)))
    if isinstance(v, (list, tuple)):
        items = [normalize(x) for x in v]
        return tuple(items) if ordered else tuple(sorted(items, key=repr))
    return _norm_scalar(v)


def _note(expected, got) -> str | None:
    if _is_marker(expected, "df") and _is_marker(got, "series"):
        return "You returned a Series; the answer is a DataFrame. Try .reset_index() or .to_frame()."
    if _is_marker(expected, "df") and _is_marker(got, "df"):
        want = {c for r in expected["df"] for c in r}
        have = {c for r in got["df"] for c in r}
        if want != have:
            return f"Columns differ: expected {sorted(want)}, got {sorted(have)}."
        if len(expected["df"]) != len(got["df"]):
            return f"Expected {len(expected['df'])} rows, got {len(got['df'])}."
    if isinstance(expected, list) and isinstance(got, list) and len(expected) != len(got):
        return f"Expected {len(expected)} items, got {len(got)}."
    return None


def show(v) -> str:
    """A compact, readable rendering of an encoded value."""
    if _is_marker(v, "df"):
        return f"DataFrame({json.dumps(v['df'], default=str)})"
    if _is_marker(v, "set"):
        return "{" + ", ".join(show(x) for x in v["set"]) + "}"
    if _is_marker(v, "dict"):
        return "{" + ", ".join(f"{show(k)}: {show(x)}" for k, x in v["dict"]) + "}"
    if _is_marker(v, "series"):
        return f"Series({v['series']['items']})"
    if _is_marker(v, "repr"):
        return v["repr"]
    if isinstance(v, dict):
        return "{" + ", ".join(f"{show(k)}: {show(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(show(x) for x in v) + "]"
    return repr(v)


# --- running -------------------------------------------------------------------------------

def _limits() -> None:  # runs in the child before exec
    resource.setrlimit(resource.RLIMIT_CPU, (int(TIMEOUT_SEC) + 1, int(TIMEOUT_SEC) + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))


def run_cases(code: str, function: str, cases: list[dict], *, ordered: bool = True,
              timeout_sec: float = TIMEOUT_SEC) -> PyGrade:
    """Run the code against the cases and compare. Never raises for bad user code."""
    if not code or not code.strip():
        return PyGrade(False, "Write some code first.")
    job = json.dumps({"code": code, "function": function, "cases": [{"args": c["args"]} for c in cases]},
                     default=str)
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="tutor-run-") as tmp:
        try:
            proc = subprocess.run([sys.executable, "-I", str(CHILD)], input=job, capture_output=True,
                                  text=True, timeout=timeout_sec, cwd=tmp,
                                  env={"PATH": "/usr/bin:/bin", "HOME": tmp}, preexec_fn=_limits)
        except subprocess.TimeoutExpired:
            return PyGrade(False, f"Stopped after {timeout_sec:g} seconds. Look for a loop that never ends.",
                           elapsed_ms=_ms(start))
    elapsed = _ms(start)
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        tail = (proc.stderr or "").strip().splitlines()[-1:] or ["no output"]
        return PyGrade(False, f"Your code crashed the runner: {tail[0]}", elapsed_ms=elapsed)
    if out["load_error"]:
        return PyGrade(False, f"Your code didn't load: {out['load_error']}", elapsed_ms=elapsed,
                       stdout=out["stdout"])

    results = []
    for i, (case, res) in enumerate(zip(cases, out["cases"]), start=1):
        if not res["ok"]:
            results.append(CaseResult(i, case["args"], case["expected"], error=res["error"]))
            continue
        passed = normalize(res["value"], ordered) == normalize(case["expected"], ordered)
        results.append(CaseResult(i, case["args"], case["expected"], got=res["value"], passed=passed,
                                  note=None if passed else _note(case["expected"], res["value"])))
    n_pass = sum(r.passed for r in results)
    if n_pass == len(results):
        summary = f"All {len(results)} test(s) passed."
    else:
        first = next(r for r in results if not r.passed)
        what = first.error or first.note or "wrong result"
        summary = f"Passed {n_pass} of {len(results)} test(s). First failure: test {first.index} ({what})."
    return PyGrade(n_pass == len(results), summary, tuple(results), elapsed, out["stdout"])


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def version(problem: Problem, variant_id: str | None = None):
    """(function, tests) for the problem or one of its variants."""
    if not variant_id:
        return problem.function, list(problem.tests)
    v = next((v for v in problem.variants if v.id == variant_id), None)
    if v is None:
        raise ValueError(f"{problem.id} has no variant {variant_id}")
    return v.function, list(v.tests)


def example_cases(tests: list[dict]) -> list[dict]:
    """The cases Run shows: those marked example: true, else the first two."""
    marked = [t for t in tests if t.get("example")]
    return marked or tests[:EXAMPLES_DEFAULT]


def grade_python(problem: Problem, code: str, variant_id: str | None = None) -> PyGrade:
    """Submit: every test case."""
    function, tests = version(problem, variant_id)
    return run_cases(code, function, tests, ordered=problem.order_matters)


def run_examples(problem: Problem, code: str, variant_id: str | None = None) -> PyGrade:
    """Run: only the example cases (shown in the prompt), not graded or logged."""
    function, tests = version(problem, variant_id)
    return run_cases(code, function, example_cases(tests), ordered=problem.order_matters)


def main() -> int:
    parser = argparse.ArgumentParser(description="Grade a Python answer against a problem.")
    parser.add_argument("problem_id")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--variant")
    args = parser.parse_args()
    problems = {p.id: p for p in load_problems()}
    if args.problem_id not in problems:
        print(f"No problem {args.problem_id}.", file=sys.stderr)
        return 2
    g = grade_python(problems[args.problem_id], args.file.read_text(encoding="utf-8"), args.variant)
    print(("✅ " if g.correct else "❌ ") + g.summary)
    for c in g.cases:
        if not c.passed:
            print(f"   test {c.index}: args={show(c.args)} expected={show(c.expected)} "
                  + (f"error={c.error}" if c.error else f"got={show(c.got)}"))
    return 0 if g.correct else 1


if __name__ == "__main__":
    sys.exit(main())
