"""Timed mock rounds: a set of problems, one clock, no help, no results until the end.

Three kinds: a SQL screen, a Python screen and a mixed round. How hard they are follows the
ramp (tutor/ramp.py), and the time allowed follows how hard they are.

In a round:
- you can run your code as often as you like and move between problems, but each problem
  takes ONE submit, and you aren't told whether it was right until the round ends;
- there are no hints, no AI coach and no reveal;
- when the clock runs out, the round is over. Anything not submitted counts as not answered.

The attempt log enforces these (AttemptLog.start_mock, submit, hint, coach, reveal), and a
round survives a page refresh. A round passes with at most one problem missed.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime

from tutor.attempts import Attempt, Mock
from tutor.problems import DIFFICULTIES, Problem
from tutor.ramp import Level, Picker, RampState
from tutor.skills import Skill

KINDS = {"sql": "SQL screen", "python": "Python screen", "mixed": "Mixed round"}
MINUTES = {"easy": 5, "medium": 8, "hard": 12}
# Three problems' difficulties at each ramp level. A mixed round takes the last two per track.
SHAPE = {1: ("easy", "medium", "medium"), 2: ("medium", "medium", "medium"), 3: ("medium", "medium", "hard"),
         4: ("medium", "hard", "hard"), 5: ("hard", "hard", "hard")}
ALLOWED_MISSES = 1


def difficulties(kind: str, levels: dict[str, Level]) -> list[tuple[str, str]]:
    """(track, difficulty) for each problem, easiest first."""
    wanted = ([(t, d) for t in ("sql", "python") for d in SHAPE[levels[t].number][1:]] if kind == "mixed"
              else [(kind, d) for d in SHAPE[levels[kind].number]])
    return sorted(wanted, key=lambda x: DIFFICULTIES.index(x[1]))


def minutes(kind: str, levels: dict[str, Level]) -> int:
    return sum(MINUTES[d] for _, d in difficulties(kind, levels))


def plan(kind: str, skills: list[Skill], problems: list[Problem], attempts: list[Attempt],
         ramp: dict[str, RampState], seed: int | None = None) -> tuple[list[tuple[str, str | None]], int]:
    """The round's versions and its time limit in seconds. Versions you haven't used come first."""
    levels = {t: r.level for t, r in ramp.items()}
    pick = Picker(skills, problems, attempts, random.Random(seed))
    items = [pick.pick(t, d) for t, d in difficulties(kind, levels)]
    if None in items:
        raise ValueError("there aren't enough problems for this round")
    return items, minutes(kind, levels) * 60


@dataclass(frozen=True)
class MockOutcome:
    problem_id: str
    variant_id: str | None
    result: str                    # correct | wrong | blank
    attempt: Attempt | None


@dataclass(frozen=True)
class MockReport:
    outcomes: tuple[MockOutcome, ...]
    seconds: float

    @property
    def correct(self) -> int:
        return sum(o.result == "correct" for o in self.outcomes)

    @property
    def passed(self) -> bool:
        return len(self.outcomes) - self.correct <= ALLOWED_MISSES

    @property
    def headline(self) -> str:
        s = int(self.seconds)
        return (f"{'Passed' if self.passed else 'Not passed'}: {self.correct} of {len(self.outcomes)} correct "
                f"in {s // 60}:{s % 60:02d}")


def report(mock: Mock, attempts: list[Attempt], now: datetime) -> MockReport:
    mine = {(a.problem_id, a.variant_id): a for a in attempts if a.mock_id == mock.mock_id}
    out = []
    for pid, vid in mock.items:
        a = mine.get((pid, vid))
        result = "blank" if a is None or not a.submissions else "correct" if a.solved else "wrong"
        out.append(MockOutcome(pid, vid, result, a))
    end = mock.ended_at or min(now, mock.deadline)
    return MockReport(tuple(out), (end - mock.started_at).total_seconds())
