"""The repeat-drill queue: drill a problem until you solve it cleanly.

A *clean* solve is right on the first submit, with no hints or coach help, no reveal,
and under the time target (5 minutes, 10 for hard problems; untimed path steps have no target). A problem enters the
queue when your latest attempt at it (the original or any variant) wasn't clean, including
one you started and never solved. It leaves the queue as soon as a later attempt is clean.

What to retry:
- a hand-written variant you haven't tried yet: due straight away (a new question, so
  you can't just remember the answer);
- otherwise the version you tried longest ago: due one day after your latest attempt, so
  the retry tests recall rather than short-term memory.

New problems you've never attempted aren't in the queue; they're in the normal list.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from tutor.attempts import Attempt
from tutor.problems import Problem

RETRY_AFTER = timedelta(days=1)


@dataclass(frozen=True)
class DrillItem:
    problem_id: str
    variant_id: str | None   # None = the original problem
    kind: str                # "variant" (an untried variant) or "retry"
    due: date
    reasons: tuple[str, ...]  # why the latest attempt wasn't clean
    misses: int              # attempts at this problem that weren't clean

    @property
    def version_id(self) -> str:
        return self.variant_id or self.problem_id


def over_target(a: Attempt) -> bool:
    """Solved, but too slowly. Untimed attempts (learning steps on the path) are never late."""
    return a.solved and not a.untimed and (a.seconds_to_solve or 0) > a.target_seconds


def over_text(a: Attempt) -> str:
    return f"over {a.target_seconds // 60}:{a.target_seconds % 60:02d}"


def is_clean(a: Attempt) -> bool:
    return (a.solved and bool(a.first_submit_correct) and not a.helped
            and not a.revealed and not over_target(a))


def reasons(a: Attempt) -> tuple[str, ...]:
    """Why an attempt wasn't clean, in plain words."""
    out = []
    if not a.solved:
        out.append("not solved")
    elif not a.first_submit_correct:
        out.append(f"{a.submissions} submits")
    if a.hints_used:
        out.append(f"{a.hints_used} hint{'s' if a.hints_used > 1 else ''}")
    if a.coach_replies:
        out.append("coach help")
    if a.revealed:
        out.append("answer revealed")
    if over_target(a):
        out.append(over_text(a))
    return tuple(out)


def build_queue(problems: list[Problem], attempts: list[Attempt]) -> list[DrillItem]:
    """Every problem that needs drilling, soonest due first."""
    by_problem: dict[str, list[Attempt]] = {}
    for a in sorted(attempts, key=lambda a: (a.started_at, a.attempt_id)):
        by_problem.setdefault(a.problem_id, []).append(a)

    queue = []
    for p in problems:
        tried = by_problem.get(p.id)
        if not tried or is_clean(tried[-1]):
            continue
        latest = tried[-1]
        last_tried: dict[str | None, Attempt] = {a.variant_id: a for a in tried}
        untried = [v.id for v in p.variants if v.id not in last_tried]
        if untried:
            variant_id, kind, due = untried[0], "variant", latest.started_at.date()
        else:
            versions = [None, *(v.id for v in p.variants)]
            variant_id = min(versions, key=lambda v: (last_tried[v].started_at, last_tried[v].attempt_id)
                             if v in last_tried else (latest.started_at.min, 0))
            kind, due = "retry", (latest.started_at + RETRY_AFTER).date()
        queue.append(DrillItem(p.id, variant_id, kind, due, reasons(latest),
                               sum(not is_clean(a) for a in tried)))
    return sorted(queue, key=lambda i: (i.due, i.problem_id))


def due_now(queue: list[DrillItem], today: date) -> list[DrillItem]:
    return [i for i in queue if i.due <= today]
