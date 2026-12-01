"""The Test stage's ramp, and the mixed session it drives.

SQL and Python each have a ramp level, 1 to 5, worked out from the attempt log (nothing extra
is stored). A level says which difficulties you're given:

  1 Warm-up         easy and medium
  2 Steady          medium
  3 Stretch         medium and hard
  4 Hard            hard
  5 Interview pace  hard, with a shorter time target

Only mixed-session and mock attempts move it (not the path, Practice > Any problem or the
review queue). Counting starts again at each level:

  up    3 clean solves in your last 4 tries at the level's hardest difficulty
  down  2 misses in a row (not solved, or revealed) on problems at the level

A version you solved or saw the answer to in the week before doesn't count: that would be
memory, not skill.

A session is 5 items: due reviews first (at most 2), then problems at your level in each
track, easiest first. Skills you've practised least recently come first, and versions you
haven't used come before ones you have.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from tutor.attempts import Attempt
from tutor.drill import build_queue, due_now, is_clean
from tutor.problems import DIFFICULTIES, Problem, target_seconds
from tutor.skills import Skill

TRACKS = ("sql", "python")
TRACK_NAMES = {"sql": "SQL", "python": "Python"}
COUNTED = ("mixed", "mock")          # the attempt sources that move the ramp
UP_CLEAN, UP_WINDOW, DOWN_MISSES = 3, 4, 2
FRESH_AFTER = timedelta(days=7)
SESSION_SIZE = 5
MAX_REVIEWS = 2
PACE_SECONDS = 450                   # level 5's target on a hard problem


@dataclass(frozen=True)
class Level:
    number: int
    name: str
    pool: tuple[str, ...]            # difficulties, hardest first

    @property
    def top(self) -> str:
        return self.pool[0]


LEVELS = (Level(1, "Warm-up", ("medium", "easy")), Level(2, "Steady", ("medium",)),
          Level(3, "Stretch", ("hard", "medium")), Level(4, "Hard", ("hard",)),
          Level(5, "Interview pace", ("hard",)))


@dataclass(frozen=True)
class RampState:
    track: str
    level: Level
    clean: int       # clean solves in the window that counts towards the next level
    tries: int       # tries in that window
    misses: int      # misses in a row

    @property
    def label(self) -> str:
        return f"Level {self.level.number} of {len(LEVELS)} · {self.level.name}"

    @property
    def next_step(self) -> str:
        if self.level.number == len(LEVELS):
            text = "top level: hold it"
        else:
            text = (f"{self.clean} of {UP_CLEAN} clean {self.level.top} solves towards "
                    f"level {self.level.number + 1}")
        if self.misses and self.level.number > 1:
            text += " · another miss steps you back a level"
        return text


@dataclass(frozen=True)
class SessionItem:
    problem_id: str
    variant_id: str | None
    skill_id: str
    kind: str        # review | ramp
    reason: str

    @property
    def version_id(self) -> str:
        return self.variant_id or self.problem_id


def is_miss(a: Attempt) -> bool:
    return a.submissions > 0 and (not a.solved or a.revealed)


def ramp_state(track: str, by_id: dict[str, Problem], attempts: list[Attempt]) -> RampState:
    """Replay the log, oldest first."""
    level, window, misses = 0, [], 0
    seen: dict[tuple, datetime] = {}       # version -> when it was last solved or revealed
    for a in sorted(attempts, key=lambda a: (a.started_at, a.attempt_id)):
        p = by_id.get(a.problem_id)
        if p is None or p.track != track:
            continue
        key = (a.problem_id, a.variant_id)
        remembered = key in seen and a.started_at - seen[key] < FRESH_AFTER
        if a.solved or a.revealed:
            seen[key] = a.started_at
        now = LEVELS[level]
        if a.source not in COUNTED or not a.submissions or remembered or p.difficulty not in now.pool:
            continue
        misses = misses + 1 if is_miss(a) else 0
        if p.difficulty == now.top:
            window = [*window, is_clean(a)][-UP_WINDOW:]
        if sum(window) >= UP_CLEAN and level < len(LEVELS) - 1:
            level, window, misses = level + 1, [], 0
        elif misses >= DOWN_MISSES:
            level, window, misses = max(0, level - 1), [], 0
    return RampState(track, LEVELS[level], sum(window), len(window), misses)


def ramp_states(problems: list[Problem], attempts: list[Attempt]) -> dict[str, RampState]:
    by_id = {p.id: p for p in problems}
    return {t: ramp_state(t, by_id, attempts) for t in TRACKS}


def target_at(problem: Problem, level: Level) -> int:
    """The time target for a mixed-session problem. Level 5 is shorter on hard problems."""
    usual = target_seconds(problem.difficulty)
    return min(usual, PACE_SECONDS) if level.number == len(LEVELS) else usual


class Picker:
    """Chooses versions: the least recently practised skills first, and the freshest versions."""

    def __init__(self, skills: list[Skill], problems: list[Problem], attempts: list[Attempt], rng: random.Random):
        self.by_id = {p.id: p for p in problems}
        self.skills = [k for k in skills if not k.path_only]
        self.skill_of = {pid: k for k in skills for pid in k.problem_ids}
        self.rng = rng
        self.used: dict[tuple, datetime] = {}
        self.practised: dict[str, datetime] = {}
        for a in attempts:
            key = (a.problem_id, a.variant_id)
            if a.solved or a.revealed:
                self.used[key] = max(self.used.get(key, a.started_at), a.started_at)
            if a.submissions and a.problem_id in self.skill_of:
                sid = self.skill_of[a.problem_id].id
                self.practised[sid] = max(self.practised.get(sid, a.started_at), a.started_at)
        self.taken: set[str] = set()           # problems already chosen
        self.skill_count: dict[str, int] = {}

    def take(self, problem_id: str) -> None:
        self.taken.add(problem_id)
        sid = self.skill_of[problem_id].id
        self.skill_count[sid] = self.skill_count.get(sid, 0) + 1

    def pick(self, track: str, difficulty: str) -> tuple[str, str | None] | None:
        options = [(k, pid, v) for k in self.skills if k.track == track for pid in k.problem_ids
                   if pid not in self.taken and self.by_id[pid].difficulty == difficulty
                   for v in (None, *(x.id for x in self.by_id[pid].variants))]
        if not options:
            return None
        self.rng.shuffle(options)
        k, pid, v = min(options, key=lambda o: (
            self.skill_count.get(o[0].id, 0), (o[1], o[2]) in self.used,
            self.practised.get(o[0].id, datetime.min),
            self.used.get((o[1], o[2]), datetime.min), o[2] is not None))
        self.take(pid)
        return pid, v


def build_session(skills: list[Skill], problems: list[Problem], attempts: list[Attempt], today: date,
                  size: int = SESSION_SIZE, salt: int = 0) -> list[SessionItem]:
    """The mixed session. Same day, log and salt: same session."""
    problems = [p for p in problems if p.track in TRACKS]
    skills = [k for k in skills if k.track in TRACKS]
    rng = random.Random(today.toordinal() * 1000 + salt)
    states = ramp_states(problems, attempts)
    pick = Picker(skills, problems, attempts, rng)
    reviews = []
    for d in due_now(build_queue(problems, attempts), today)[:MAX_REVIEWS]:
        k = pick.skill_of[d.problem_id]
        pick.take(d.problem_id)
        reviews.append(SessionItem(d.problem_id, d.variant_id, k.id, "review",
                                   f"Review · {k.name} · last time: {', '.join(d.reasons)}"))
    counts = {t: sum(pick.by_id[i.problem_id].track == t for i in reviews) for t in TRACKS}
    given = {t: 0 for t in TRACKS}
    items: list[SessionItem] = []
    while len(reviews) + len(items) < size:
        # The track with fewer items so far goes next, SQL first on a tie.
        for t in sorted(TRACKS, key=lambda t: counts[t]):
            level = states[t].level
            n = given[t] % len(level.pool)
            want = [*level.pool[n:], *level.pool[:n]]
            want += sorted((d for d in DIFFICULTIES if d not in want), reverse=True,
                           key=DIFFICULTIES.index)        # nothing left at the level: the next best
            got = next((g for d in want if (g := pick.pick(t, d))), None)
            if got:
                break
        else:
            break
        counts[t] += 1
        given[t] += 1
        p = pick.by_id[got[0]]
        k = pick.skill_of[p.id]
        items.append(SessionItem(p.id, got[1], k.id, "ramp",
                                 f"{TRACK_NAMES[t]} level {level.number} ({level.name}) · {k.name} · {p.difficulty}"))
    items.sort(key=lambda i: DIFFICULTIES.index(pick.by_id[i.problem_id].difficulty))
    return reviews + items
