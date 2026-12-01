"""The end-of-session summary for a mixed session. Deterministic, from the attempt log.

It answers four questions: how did each item go, what levelled up, what slipped (and when
it comes back), and what's next.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from tutor.attempts import Attempt
from tutor.drill import build_queue, is_clean, over_target, over_text
from tutor.problems import Problem
from tutor.ramp import TRACK_NAMES, SessionItem, ramp_states
from tutor.skills import Skill, SkillState, skill_states

RESULT_TEXT = {
    "clean": "✅ Clean",
    "help": "🟡 Solved with help",
    "revealed": "🔍 Answer revealed",
    "unsolved": "❌ Not solved",
}


@dataclass(frozen=True)
class ItemOutcome:
    title: str
    skill_name: str
    result: str          # clean | help | revealed | unsolved
    detail: str
    seconds: float | None


@dataclass(frozen=True)
class SessionSummary:
    outcomes: tuple[ItemOutcome, ...]
    level_ups: tuple[tuple[str, str, str], ...]     # (skill, from label, to label)
    reviews: tuple[tuple[str, date], ...]           # (title, when it comes back)
    next_steps: tuple[tuple[str, str, str], ...]    # (skill, current label, next step)
    ramp: tuple[tuple[str, str, str, str], ...]     # (track, level, next step, 'up' | 'down' | '')

    @property
    def clean(self) -> int:
        return sum(o.result == "clean" for o in self.outcomes)

    @property
    def headline(self) -> str:
        n = len(self.outcomes)
        ups = len(self.level_ups)
        text = f"{self.clean} of {n} clean"
        if ups:
            text += f" · {ups} level-up{'s' if ups > 1 else ''}"
        return text


def when(d: date, today: date) -> str:
    """'today', 'tomorrow' or 'Nov 30'."""
    if d <= today:
        return "today"
    if (d - today).days == 1:
        return "tomorrow"
    return f"{d:%b %-d}"


def level_label(state: SkillState, level: int) -> str:
    if level <= 0:
        return "New"
    if level == 1:
        return "Learning"
    return f"{state.ladder[level - 2].capitalize()} ✓"


def _outcome(a: Attempt | None) -> tuple[str, str]:
    if a is None or a.submissions == 0:
        return "unsolved", "not submitted"
    if is_clean(a):
        return "clean", "first submit, no help"
    if a.revealed:
        return "revealed", f"{a.submissions} submit(s)"
    if a.solved:
        bits = []
        if not a.first_submit_correct:
            bits.append(f"{a.submissions} submits")
        if a.hints_used:
            bits.append(f"{a.hints_used} hint{'s' if a.hints_used > 1 else ''}")
        if a.coach_replies:
            bits.append("coach help")
        if over_target(a):
            bits.append(over_text(a))
        return "help", ", ".join(bits)
    return "unsolved", f"{a.submissions} submit(s)"


def summarize_session(items: list[SessionItem], attempts: list[Attempt], created: datetime,
                      start_levels: dict[str, int], skills: list[Skill], problems: list[Problem],
                      start_ramp: dict[str, int] | None = None) -> SessionSummary:
    by_id = {p.id: p for p in problems}
    skill_by_id = {s.id: s for s in skills}
    states = {st.skill.id: st for st in skill_states(skills, problems, attempts)}
    session_attempts = [a for a in attempts if a.started_at >= created]

    outcomes = []
    for it in items:
        mine = [a for a in session_attempts if (a.problem_id, a.variant_id) == (it.problem_id, it.variant_id)]
        latest = max(mine, key=lambda a: (a.started_at, a.attempt_id)) if mine else None
        result, detail = _outcome(latest)
        title = by_id[it.problem_id].title + (" (variant)" if it.variant_id else "")
        outcomes.append(ItemOutcome(title, skill_by_id[it.skill_id].name, result, detail,
                                    latest.seconds_to_solve if latest else None))

    level_ups = tuple((st.skill.name, level_label(st, start_levels.get(sid, 0)), st.label)
                      for sid, st in states.items() if not st.skill.path_only and st.level > start_levels.get(sid, 0))

    queue = {q.problem_id: q for q in build_queue(problems, attempts)}
    reviews, seen = [], set()
    for it, o in zip(items, outcomes):
        if o.result != "clean" and it.problem_id in queue and it.problem_id not in seen:
            reviews.append((by_id[it.problem_id].title, queue[it.problem_id].due))
            seen.add(it.problem_id)

    touched = list(dict.fromkeys(it.skill_id for it in items))
    next_steps = tuple((states[s].skill.name, states[s].label, states[s].next_step)
                       for s in touched if states[s].started and not states[s].skill.path_only)

    ramp = []
    for track, r in ramp_states(problems, attempts).items():
        before = (start_ramp or {}).get(track, r.level.number)
        moved = "up" if r.level.number > before else "down" if r.level.number < before else ""
        ramp.append((TRACK_NAMES[track], r.label, r.next_step, moved))

    return SessionSummary(tuple(outcomes), level_ups, tuple(reviews), next_steps, tuple(ramp))


def to_markdown(summary: SessionSummary, day: date) -> str:
    lines = [f"# Mixed session ({day.isoformat()}): {summary.headline}", "",
             "| Item | Skill | Result | Time |", "|---|---|---|---|"]
    for o in summary.outcomes:
        t = "–" if o.seconds is None else f"{int(o.seconds) // 60}:{int(o.seconds) % 60:02d}"
        lines.append(f"| {o.title} | {o.skill_name} | {RESULT_TEXT[o.result]} ({o.detail}) | {t} |")
    if summary.level_ups:
        lines += ["", "**Level-ups:** " + "; ".join(f"{s}: {a} → {b}" for s, a, b in summary.level_ups)]
    if summary.reviews:
        lines += ["", "**Coming back for review:** "
                  + "; ".join(f"{t} ({when(d, day)})" for t, d in summary.reviews)]
    if summary.next_steps:
        lines += ["", "**Next:** " + "; ".join(f"{s} ({lbl}): {nxt}" for s, lbl, nxt in summary.next_steps)]
    lines += ["", "**Ramp:** " + "; ".join(f"{t}: {lbl} ({nxt})" for t, lbl, nxt, _ in summary.ramp)]
    return "\n".join(lines) + "\n"
