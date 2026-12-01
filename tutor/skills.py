"""Skills and their levels.

A skill (problems/skills.yaml) groups problems on one idea, e.g. "SQL window functions".
Its *ladder* is the difficulties it has problems at (easy, medium, hard).

Levels, worked out from the attempt log, so nothing extra is stored:
  0 New        nothing solved yet in this skill
  1 Learning   solved at least one problem, with or without help
  2+           one more level for each rung of the ladder passed, bottom up. A rung is
               passed with clean solves (first submit, no hints, no reveal, in time)
               on 2 different versions at that difficulty (or all of them, if fewer).

What you're given next in a skill is its *target rung*: the lowest rung not yet passed.
If your last two attempts at the target rung were misses (unsolved or revealed), the
target steps back one rung, so you consolidate instead of piling up failures.

The levels are for your Progress page. What the Test stage gives you is decided by the ramp
(tutor/ramp.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

from tutor.attempts import Attempt
from tutor.drill import is_clean
from tutor.paths import PROBLEMS_DIR
from tutor.problems import DIFFICULTIES, Problem

SKILLS_FILE = PROBLEMS_DIR / "skills.yaml"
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

