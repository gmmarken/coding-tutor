"""Progress stats and the proof-log export. Pure functions over the attempt log.

    python -m tutor.progress                 # print the proof log (Markdown)
    python -m tutor.progress --out log.md    # write it to a file

An attempt counts once it has at least one graded submit. Started-and-abandoned
attempts are left out of the accuracy and time numbers (they still drive the drill
queue). "Clean" means right on the first submit, no hints or coach help, no
reveal, under the time target (5:00, or 10:00 for hard problems).
"""
from __future__ import annotations

import argparse
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from tutor import paths
from tutor.attempts import Attempt, AttemptLog
from tutor.drill import build_queue, due_now, is_clean
from tutor.problems import Problem, load_problems


@dataclass(frozen=True)
class Group:
    """Stats for one slice of attempts (all of them, one topic, one difficulty)."""
    name: str
    attempts: int
    solved: int
    first_try: int
    clean: int
    under_target: int
    hints: int
    coach: int
    reveals: int
    median_seconds: float | None
    timed: int = 0            # attempts a time target applies to

    def pct(self, n: int) -> float | None:
        return round(100 * n / self.attempts, 1) if self.attempts else None

    @property
    def under_pct(self) -> float | None:
        return round(100 * self.under_target / self.timed, 1) if self.timed else None


@dataclass(frozen=True)
class Progress:
    overall: Group
    by_topic: tuple[Group, ...]
    by_difficulty: tuple[Group, ...]
    problems_total: int
    problems_tried: int
    problems_clean: int      # solved cleanly at least once
    days_practiced: int
    current_streak: int
    longest_streak: int
    first_day: date | None
    last_day: date | None
    queue_size: int
    queue_due: int


def _group(name: str, attempts: list[Attempt]) -> Group:
    timed = [a for a in attempts if not a.untimed]  # untimed learning steps aren't raced
    times = [a.seconds_to_solve for a in timed if a.solved]
    return Group(
        name=name,
        attempts=len(attempts),
        solved=sum(a.solved for a in attempts),
        first_try=sum(bool(a.first_submit_correct) for a in attempts),
        clean=sum(is_clean(a) for a in attempts),
        under_target=sum(a.solved and a.seconds_to_solve <= a.target_seconds for a in timed),
        hints=sum(a.hints_used for a in attempts),
        coach=sum(a.coach_replies for a in attempts),
        reveals=sum(a.revealed for a in attempts),
        median_seconds=statistics.median(times) if times else None,
        timed=len(timed),
    )


def streaks(days: set[date], today: date) -> tuple[int, int]:
    """(current, longest) runs of consecutive practice days. The current run may end
    yesterday: it isn't broken until a whole day passes with no practice."""
    longest = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        longest = max(longest, run)
        prev = d
    current = 0
    d = today if today in days else today - timedelta(days=1)
    while d in days:
        current += 1
        d -= timedelta(days=1)
    return current, longest


def compute(problems: list[Problem], attempts: list[Attempt], today: date) -> Progress:
    by_id = {p.id: p for p in problems}
    graded = [a for a in attempts if a.submissions > 0 and a.problem_id in by_id]

    topics: dict[str, list[Attempt]] = defaultdict(list)
    levels: dict[str, list[Attempt]] = defaultdict(list)
    for a in graded:
        topics[by_id[a.problem_id].topic].append(a)
        levels[by_id[a.problem_id].difficulty].append(a)
    order = {"easy": 0, "medium": 1, "hard": 2}

    days = {a.started_at.date() for a in graded}
    current, longest = streaks(days, today)
    queue = build_queue(problems, attempts)
    return Progress(
        overall=_group("All", graded),
        by_topic=tuple(_group(t, topics[t]) for t in sorted(topics)),
        by_difficulty=tuple(_group(d, levels[d]) for d in sorted(levels, key=order.get)),
        problems_total=len(problems),
        problems_tried=len({a.problem_id for a in graded}),
        problems_clean=len({a.problem_id for a in graded if is_clean(a)}),
        days_practiced=len(days),
        current_streak=current,
        longest_streak=longest,
        first_day=min(days, default=None),
        last_day=max(days, default=None),
        queue_size=len(queue),
        queue_due=len(due_now(queue, today)),
    )


def clock(seconds: float | None) -> str:
    if seconds is None:
        return "–"
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _pct(g: Group, n: int) -> str:
    v = g.pct(n)
    return "–" if v is None else f"{v:g}%"


def _under(g: Group) -> str:
    return "–" if g.under_pct is None else f"{g.under_pct:g}%"


def weakest(p: Progress, min_attempts: int = 2, limit: int = 3) -> list[Group]:
    """Topics with the lowest clean-solve rate, among topics tried at least twice."""
    tried = [g for g in p.by_topic if g.attempts >= min_attempts]
    return sorted(tried, key=lambda g: (g.clean / g.attempts, -g.attempts, g.name))[:limit]


def proof_log(p: Progress, today: date) -> str:
    """A Markdown summary for the proof log. Only counts; no answers or code."""
    o = p.overall
    lines = [f"# Coding tutor: practice log ({today.isoformat()})", ""]
    if not o.attempts:
        return "\n".join(lines + ["No graded attempts yet.", ""])
    lines += [
        f"- **Period:** {p.first_day:%b %-d, %Y} to {p.last_day:%b %-d, %Y} · "
        f"{p.days_practiced} day(s) practiced · current streak {p.current_streak}, "
        f"longest {p.longest_streak}",
        f"- **Coverage:** {p.problems_tried} of {p.problems_total} problems tried, "
        f"{p.problems_clean} solved cleanly at least once",
        f"- **Attempts:** {o.attempts} · right on the first submit {_pct(o, o.first_try)} · "
        f"clean {_pct(o, o.clean)} · solved in time {_under(o)}",
        f"- **Median solve time:** {clock(o.median_seconds)} · hints used {o.hints} · coach replies {o.coach} · "
        f"answers revealed {o.reveals}",
        f"- **Drill queue:** {p.queue_size} problem(s), {p.queue_due} due now",
        "",
        "Clean = right on the first submit, no hints or coach help, no reveal, in time (5:00, 10:00 for hard). "
        "Graded by result-set comparison; no AI involved in grading.",
        "",
        "## By topic",
        "",
        "| Topic | Attempts | First submit | Clean | In time | Median time |",
        "|---|---|---|---|---|---|",
    ]
    for g in p.by_topic:
        lines.append(f"| {g.name} | {g.attempts} | {_pct(g, g.first_try)} | {_pct(g, g.clean)} | "
                     f"{_under(g)} | {clock(g.median_seconds)} |")
    weak = weakest(p)
    if weak:
        lines += ["", "**Weakest topics (clean rate, 2+ attempts):** "
                  + ", ".join(f"{g.name} ({_pct(g, g.clean)})" for g in weak)]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Print or save the practice proof log.")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    today = date.today()
    text = proof_log(compute(load_problems(), AttemptLog(paths.ATTEMPTS_DB).history(), today), today)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
