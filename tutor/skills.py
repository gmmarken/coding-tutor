"""Skills, levels and the Today session: practice that grows with you.

A skill (problems/skills.yaml) groups problems on one idea, e.g. "SQL window functions".
Its *ladder* is the difficulties it has problems at (easy, medium, hard).

Levels, worked out from the attempt log, so nothing extra is stored:
  0 New        nothing solved yet in this skill
  1 Learning   solved at least one problem, with or without help
  2+           one more level for each rung of the ladder passed, bottom up. A rung is
               passed with clean solves (first submit, no hints, no reveal, under 5:00)
               on 2 different versions at that difficulty (or all of them, if fewer).

What you're given next in a skill is its *target rung*: the lowest rung not yet passed.
If your last two attempts at the target rung were misses (unsolved or revealed), the
target steps back one rung, so you consolidate instead of piling up failures.

The Today session (build_today) mixes all tracks:
  1. review:  drill-queue items that are due (spaced repetition), at most 2
  2. new:     a new skill, in teaching order, once its prerequisites are at level 2.
              At most 2 skills are in the learning stage at once, so new material
              never piles up. (Two new skills on the very first day, one after that.)
  3. edge:    one item per skill you've started, at its target rung, least recently
              practised skills first
  4. keep:    when everything else is covered, a quick re-check of a skill you've maxed
Reviews come first, then new-skill starters, then the rest shuffled with a seed from
the date, so reloading doesn't reshuffle it.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import yaml

from tutor.attempts import Attempt
from tutor.drill import build_queue, due_now, is_clean
from tutor.paths import PROBLEMS_DIR
from tutor.problems import DIFFICULTIES, Problem

SKILLS_FILE = PROBLEMS_DIR / "skills.yaml"
SESSION_SIZE = 5
MAX_REVIEWS = 2
MAX_LEARNING = 2
RUNG_SOLVES = 2


class SkillError(ValueError):
    pass


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    track: str
    problem_ids: tuple[str, ...]
    requires: tuple[str, ...] = ()
    path_only: bool = False      # Foundation checks: never introduced by the mixed session


@dataclass(frozen=True)
class SkillState:
    skill: Skill
    ladder: tuple[str, ...]        # difficulties present, easiest first
    started: bool                  # at least one solve
    passed: int                    # rungs passed, bottom up
    target: str | None             # difficulty to work on next (None = maxed)
    stepped_back: bool
    last_practised: datetime | None

    @property
    def level(self) -> int:
        return 0 if not self.started else 1 + self.passed

    @property
    def max_level(self) -> int:
        return 1 + len(self.ladder)

    @property
    def maxed(self) -> bool:
        return self.started and self.passed == len(self.ladder)

    @property
    def label(self) -> str:
        if not self.started:
            return "New"
        if self.passed == 0:
            return "Learning"
        return f"{self.ladder[self.passed - 1].capitalize()} ✓"

    @property
    def next_step(self) -> str:
        if self.maxed:
            return "maxed: keep it fresh with reviews"
        if self.stepped_back:
            return f"back to {self.target} after two misses"
        return f"next: {self.target}"


@dataclass(frozen=True)
class TodayItem:
    problem_id: str
    variant_id: str | None
    skill_id: str
    kind: str   # review | new | edge | keep
    reason: str

    @property
    def version_id(self) -> str:
        return self.variant_id or self.problem_id


# --- loading --------------------------------------------------------------------------------

def load_skills(problems: list[Problem], path: Path = SKILLS_FILE) -> list[Skill]:
    """Load and validate the skill map: every problem in exactly one skill."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    by_id = {p.id: p for p in problems}
    skills, seen_problems, seen_skills = [], {}, set()
    for i, s in enumerate(raw.get("skills") or []):
        where = f"{path}: skills[{i}]"
        if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and s.get(k) for k in ("id", "name", "track")):
            raise SkillError(f"{where} needs id, name and track")
        if s["id"] in seen_skills:
            raise SkillError(f"{where}: duplicate skill id {s['id']}")
        seen_skills.add(s["id"])
        pids = s.get("problems") or []
        if not pids:
            raise SkillError(f"{where} ({s['id']}) has no problems")
        for pid in pids:
            if pid not in by_id:
                raise SkillError(f"{where} ({s['id']}): unknown problem {pid}")
            if by_id[pid].track != s["track"]:
                raise SkillError(f"{where} ({s['id']}): {pid} is a {by_id[pid].track} problem")
            if pid in seen_problems:
                raise SkillError(f"{where}: {pid} is already in {seen_problems[pid]}")
            seen_problems[pid] = s["id"]
        skills.append(Skill(s["id"], s["name"], s["track"], tuple(pids), tuple(s.get("requires") or ()),
                            s.get("path_only") is True))
    for s in skills:
        for r in s.requires:
            if r not in seen_skills:
                raise SkillError(f"{path}: {s.id} requires unknown skill {r}")
    missing = [p.id for p in problems if p.id not in seen_problems]
    if missing:
        raise SkillError(f"{path}: problems in no skill: {missing}")
    return skills


# --- levels ---------------------------------------------------------------------------------

def _versions(p: Problem) -> list[str | None]:
    return [None, *(v.id for v in p.variants)]


def _miss(a: Attempt) -> bool:
    return a.submissions > 0 and (not a.solved or a.revealed)


def skill_state(skill: Skill, by_id: dict[str, Problem], attempts: list[Attempt]) -> SkillState:
    probs = [by_id[pid] for pid in skill.problem_ids]
    ladder = tuple(d for d in DIFFICULTIES if any(p.difficulty == d for p in probs))
    mine = sorted((a for a in attempts if a.problem_id in skill.problem_ids),
                  key=lambda a: (a.started_at, a.attempt_id))
    started = any(a.solved for a in mine)

    passed = 0
    for d in ladder:
        versions = {(p.id, v) for p in probs if p.difficulty == d for v in _versions(p)}
        clean = {(a.problem_id, a.variant_id) for a in mine
                 if is_clean(a) and by_id[a.problem_id].difficulty == d}
        if len(clean & versions) >= min(RUNG_SOLVES, len(versions)):
            passed += 1
        else:
            break

    target, stepped_back = (ladder[passed] if passed < len(ladder) else None), False
    if target is not None and passed > 0:
        at_target = [a for a in mine if a.submissions > 0 and by_id[a.problem_id].difficulty == target]
        if len(at_target) >= 2 and all(_miss(a) for a in at_target[-2:]):
            target, stepped_back = ladder[passed - 1], True
    graded = [a for a in mine if a.submissions > 0]
    return SkillState(skill, ladder, started, passed, target, stepped_back,
                      graded[-1].started_at if graded else None)


def skill_states(skills: list[Skill], problems: list[Problem], attempts: list[Attempt]) -> list[SkillState]:
    by_id = {p.id: p for p in problems}
    return [skill_state(s, by_id, attempts) for s in skills]


# --- the Today session ----------------------------------------------------------------------

def _pick_version(skill: Skill, difficulty: str, by_id, attempts, taken: set, rng: random.Random):
    """A version at this difficulty: not yet solved cleanly first, originals before
    variants (variants are kept for the drill queue), then least recently tried."""
    last: dict[tuple, datetime] = {}
    clean: set[tuple] = set()
    for a in attempts:
        key = (a.problem_id, a.variant_id)
        last[key] = max(last.get(key, a.started_at), a.started_at)
        if is_clean(a):
            clean.add(key)
    options = [(p.id, v) for pid in skill.problem_ids for p in [by_id[pid]]
               if p.difficulty == difficulty for v in _versions(p) if (p.id, v) not in taken]
    if not options:
        return None
    rng.shuffle(options)
    options.sort(key=lambda k: (k in clean, k[1] is not None, last.get(k, datetime.min)))
    return options[0]


def build_today(skills: list[Skill], problems: list[Problem], attempts: list[Attempt], today: date,
                size: int = SESSION_SIZE, salt: int = 0) -> list[TodayItem]:
    by_id = {p.id: p for p in problems}
    skill_of = {pid: s for s in skills for pid in s.problem_ids}
    skills = [s for s in skills if not s.path_only]  # reviews can still bring a basic back
    states = {st.skill.id: st for st in skill_states(skills, problems, attempts)}
    rng = random.Random(today.toordinal() * 1000 + salt)
    items: list[TodayItem] = []
    taken: set[tuple] = set()

    def add(problem_id, variant_id, kind, reason):
        items.append(TodayItem(problem_id, variant_id, skill_of[problem_id].id, kind, reason))
        taken.add((problem_id, variant_id))

    # 1. review: due drill items
    for d in due_now(build_queue(problems, attempts), today)[:MAX_REVIEWS]:
        add(d.problem_id, d.variant_id, "review",
            f"Review · {skill_of[d.problem_id].name} · last time: {', '.join(d.reasons)}")

    # 2. new skills, in teaching order, paced
    tried = {a.problem_id for a in attempts if a.submissions}

    def in_progress(st: SkillState) -> bool:
        return st.started or any(pid in tried for pid in st.skill.problem_ids)

    learning = [st for st in states.values() if in_progress(st) and st.passed == 0]
    any_started = any(in_progress(st) for st in states.values())
    new_budget = min(2 if not any_started else 1, MAX_LEARNING - len(learning))
    introduced: list[SkillState] = []
    for s in skills:
        if new_budget <= 0 or len(items) >= size:
            break
        st = states[s.id]
        ready = all(states[r].level >= 2 for r in s.requires)
        if in_progress(st) or not ready:
            continue
        pick = _pick_version(s, st.ladder[0], by_id, attempts, taken, rng)
        if pick:
            add(*pick, "new", f"New skill: {s.name} · start here, hints are welcome")
            introduced.append(st)
            new_budget -= 1

    # 3. edge: one item per skill in progress at its target rung, stalest first; a second
    #    item per skill only if the session still has room after every skill got one
    active = [st for st in states.values() if in_progress(st) and not st.maxed]
    active.sort(key=lambda st: (st.last_practised or datetime.min, st.skill.id))
    active += introduced  # a new skill gets a second, easy item if there's room
    for _round in range(2):
        for st in active:
            if len(items) >= size:
                break
            target = st.target or st.ladder[0]
            pick = _pick_version(st.skill, target, by_id, attempts, taken, rng)
            if not pick:
                continue
            stage = "learning, hints are welcome" if st.passed == 0 else f"{st.label} → working on {target}"
            note = f" (stepping back to {target} after two misses)" if st.stepped_back else ""
            add(*pick, "edge", f"{st.skill.name} · {stage}{note}")

    # 4. keep: re-check maxed skills if there's still room
    for st in [st for st in states.values() if st.maxed]:
        if len(items) >= size:
            break
        pick = _pick_version(st.skill, st.ladder[-1], by_id, attempts, taken, rng)
        if pick:
            add(*pick, "keep", f"{st.skill.name} · maxed, keeping it fresh")

    # Reviews first, then the 'start here' items for new skills, then the rest shuffled.
    reviews = [i for i in items if i.kind == "review"]
    new = [i for i in items if i.kind == "new"]
    rest = [i for i in items if i.kind not in ("review", "new")]
    rng.shuffle(rest)
    return (reviews + new + rest)[:size]
