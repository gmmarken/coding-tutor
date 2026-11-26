"""Self-scored rubric grading for spoken concept answers. No model involved.

You answer out loud, then tick the rubric points you actually covered. The rubric stays
hidden until you've spoken, so it can't prime the answer. You pass by covering at least
PASS_SHARE of the points (4 of 5). Being honest is the whole point: the score is only as
good as the ticks.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from tutor.problems import Problem

PASS_SHARE = 0.8


@dataclass(frozen=True)
class ConceptGrade:
    correct: bool
    summary: str
    covered: tuple[int, ...] = ()
    missing: tuple[str, ...] = ()
    elapsed_ms: float = 0.0


def needed(problem: Problem) -> int:
    return math.ceil(PASS_SHARE * len(problem.rubric))


def grade_concept(problem: Problem, covered: Iterable[int]) -> ConceptGrade:
    if problem.track != "concept":
        raise ValueError(f"{problem.id} is a {problem.track} problem")
    n = len(problem.rubric)
    hit = tuple(sorted({i for i in covered if 0 <= i < n}))
    missing = tuple(p for i, p in enumerate(problem.rubric) if i not in hit)
    need = needed(problem)
    ok = len(hit) >= need
    summary = (f"Covered {len(hit)} of {n} points." if ok
               else f"Covered {len(hit)} of {n} points; a pass needs {need}.")
    return ConceptGrade(ok, summary, hit, missing)


def record(outline: str, problem: Problem, grade: ConceptGrade) -> str:
    """What's saved as the 'code' of a concept submission: the outline plus the ticks."""
    ticks = "\n".join(f"[{'x' if i in grade.covered else ' '}] {p}" for i, p in enumerate(problem.rubric))
    return f"{outline.strip()}\n\n{ticks}"
