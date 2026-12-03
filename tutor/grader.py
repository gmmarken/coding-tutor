"""Deterministic SQL grading: compare your result set with the reference query's.

    python -m tutor.grader sql-001 --sql "SELECT ..."
    python -m tutor.grader sql-001 --file my_answer.sql [--variant sql-001-v1]

The rules (no model involved, ever):
- Columns are compared by position. Names don't count, so aliases are up to you.
- Numbers are compared at 2 decimal places, so 5 = 5.0 and 0.3333333 = 0.33.
- A timestamp at exactly midnight equals the same date, so date_trunc and CAST(... AS DATE) agree.
- Text is compared exactly. Stray spaces and case are part of the answer.
- Rows are compared as a multiset: duplicates count. Order only counts when the problem
  says order_matters, and then the reference must break every tie.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path

from tutor.paths import PRACTICE_DB
from tutor.problems import Problem, load_problems
from tutor.sandbox import ROW_CAP, QueryResult, run_query

DECIMALS = 2
SHOW_ROWS = 10


@dataclass(frozen=True)
class GradeResult:
    correct: bool
    summary: str
    user: QueryResult
    expected_columns: tuple[str, ...] = ()
    expected_count: int = 0
    missing: tuple[tuple, ...] = ()   # in the answer, not in yours (first SHOW_ROWS)
    extra: tuple[tuple, ...] = ()     # in yours, not in the answer (first SHOW_ROWS)
    missing_count: int = 0
    extra_count: int = 0
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def elapsed_ms(self) -> float:
        return self.user.elapsed_ms


def normalize(value):
    """Make equal-looking values compare equal: 5 == 5.0, Decimal('1.50') == 1.5."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float, Decimal)):
        rounded = round(float(value), DECIMALS)
        return 0.0 if rounded == 0 else rounded  # fold -0.0 into 0.0
    if isinstance(value, (list, tuple)):  # LIST / ARRAY columns, e.g. from array_agg
        return tuple(normalize(v) for v in value)
    if isinstance(value, dict):  # STRUCT / MAP columns
        return tuple(sorted((str(k), normalize(v)) for k, v in value.items()))
    if isinstance(value, datetime) and value.tzinfo is None and value.time() == time(0):
        return value.date()  # date_trunc('month', ...) gives a TIMESTAMP; treat it as the DATE
    return value


def _norm_rows(rows) -> list[tuple]:
    return [tuple(normalize(v) for v in row) for row in rows]


def _rows_word(n: int) -> str:
    return f"{n:,} row{'' if n == 1 else 's'}"


def grade_sql(user_sql: str, reference_sql: str, order_matters: bool = False,
              db_path: Path = PRACTICE_DB, row_cap: int = ROW_CAP) -> GradeResult:
    user = run_query(user_sql, db_path, row_cap=row_cap)
    if not user.ok:
        return GradeResult(False, user.error, user)

    ref = run_query(reference_sql, db_path, row_cap=row_cap)
    if not ref.ok or ref.truncated:
        why = ref.error or f"it returns more than {row_cap:,} rows"
        raise RuntimeError(f"The reference query is broken ({why}). Fix the problem file.")
    expected_columns, expected = ref.columns, _norm_rows(ref.rows)

    if user.truncated:
        return GradeResult(False, f"Your query returned more than {row_cap:,} rows; the answer has "
                                  f"{_rows_word(len(expected))}. Check your joins and filters.",
                           user, expected_columns, len(expected))

    if len(user.columns) != len(expected_columns):
        return GradeResult(
            False,
            f"Expected {len(expected_columns)} column(s) ({', '.join(expected_columns)}); "
            f"you returned {len(user.columns)} ({', '.join(user.columns)}).",
            user, expected_columns, len(expected))

    notes = []
    if [c.lower() for c in user.columns] != [c.lower() for c in expected_columns]:
        notes.append(f"Column names differ from the reference ({', '.join(expected_columns)}). "
                     "That's fine here; only the values are graded.")

    got = _norm_rows(user.rows)
    want_bag, got_bag = Counter(expected), Counter(got)
    missing_bag, extra_bag = want_bag - got_bag, got_bag - want_bag
    missing_n, extra_n = sum(missing_bag.values()), sum(extra_bag.values())

    # Compare normalized values, but show rows as the queries actually returned them.
    shown: dict[tuple, tuple] = {}
    for norm, raw in [*zip(expected, ref.rows), *zip(got, user.rows)]:
        shown.setdefault(norm, tuple(raw))

    def first(bag: Counter) -> tuple[tuple, ...]:
        return tuple(shown[r] for r in list(bag.elements())[:SHOW_ROWS])

    def result(correct, summary):
        return GradeResult(correct, summary, user, expected_columns, len(expected),
                           first(missing_bag), first(extra_bag), missing_n, extra_n, tuple(notes))

    if not missing_n and not extra_n:
        if order_matters and got != expected:
            return result(False, "Right rows, wrong order. Check your ORDER BY, including the "
                                 "direction and the tie-breaker.")
        return result(True, f"Correct: {_rows_word(len(expected))}.")

    if set(want_bag) == set(got_bag):
        return result(False, f"Expected {_rows_word(len(expected))}, you returned "
                             f"{_rows_word(len(got))}. The same rows appear, but some show up a "
                             "different number of times. Look for duplicates: DISTINCT, or a "
                             "join that fans out.")
    if len(got) == len(expected):
        # Same count: the problem is the values (a filter, a cleaning step, an aggregate).
        wrong = missing_n
        return result(False, f"Right number of rows ({len(expected):,}), but {_rows_word(wrong)} "
                             f"{'has' if wrong == 1 else 'have'} different values from the answer. "
                             "See which rows differ.")
    parts = [f"Expected {_rows_word(len(expected))}, you returned {_rows_word(len(got))}."]
    if missing_n:
        parts.append(f"{_rows_word(missing_n)} from the answer {'is' if missing_n == 1 else 'are'} missing.")
    if extra_n:
        parts.append(f"{_rows_word(extra_n)} shouldn't be there.")
    return result(False, " ".join(parts))


def grade_problem(problem: Problem, user_sql: str, variant_id: str | None = None,
                  db_path: Path = PRACTICE_DB) -> GradeResult:
    """Grade a SQL problem, or one of its variants."""
    if problem.track != "sql":
        raise ValueError(f"{problem.id} is a {problem.track} problem; grade_problem handles sql only")
    reference = problem.reference
    if variant_id:
        matches = [v for v in problem.variants if v.id == variant_id]
        if not matches:
            raise ValueError(f"{problem.id} has no variant {variant_id}")
        reference = matches[0].reference
    result = grade_sql(user_sql, reference, problem.order_matters, db_path)
    missing = problem.missing_constructs(user_sql)
    if missing and result.user.ok:
        # A docs problem is practice at learning syntax, so the answer must use it.
        ask = f"this one asks you to use {' and '.join(missing)}: see the docs card."
        return replace(result, correct=False,
                       summary=f"Your rows match, but {ask}" if result.correct else f"{result.summary} Also, {ask}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Grade a SQL answer against a problem.")
    parser.add_argument("problem_id")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sql")
    source.add_argument("--file", type=Path)
    parser.add_argument("--variant")
    args = parser.parse_args()

    problems = {p.id: p for p in load_problems()}
    if args.problem_id not in problems:
        print(f"No problem {args.problem_id}. Known: {', '.join(problems)}", file=sys.stderr)
        return 2
    sql = args.sql if args.sql is not None else args.file.read_text(encoding="utf-8")
    g = grade_problem(problems[args.problem_id], sql, args.variant)
    print(("✅ " if g.correct else "❌ ") + g.summary)
    for note in g.notes:
        print(f"   note: {note}")
    for label, rows, n in (("missing", g.missing, g.missing_count), ("extra", g.extra, g.extra_count)):
        if rows:
            more = f" (showing {len(rows)} of {n})" if n > len(rows) else ""
            print(f"   {label}{more}:")
            for row in rows:
                print(f"     {row}")
    return 0 if g.correct else 1


if __name__ == "__main__":
    sys.exit(main())
