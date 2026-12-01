"""The learning path: Foundation -> Execution -> Test.

The path (problems/course.yaml) is a list of *units* in two stages, and then an open-ended
Test stage: the mixed session and mock rounds (tutor/ramp.py, tutor/mock.py), plus capstones. A unit is a lesson followed by problems; each of those is a *step*.

When a step is done:
  lesson       you pressed "I've read it" (or "I know this").
  check        solved without revealing the answer. Hints and extra submits are fine. No timer.
  guided       the same rule as a check.
  project      one step of a project: the same rule as a check.
  capstone     one step of a capstone: the same rule as independent. No timer.
  independent  solved with no hints, no AI coach replies and no reveal. Extra submits are fine.

Unlocking is in order: a unit opens when every unit before it is passed or skipped, and a
stage opens when every unit of the stage before it is. You can skip a lesson, a unit or a
whole stage. Capstones open in the Test stage, in any order, and have nothing to skip. A skip is stored as a skip, never as a pass, and can be undone.

Passes are worked out from the attempt log, so solving a step's problem anywhere in the app
counts. A miss sends you to a version you haven't used up yet (`pick_version`).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from tutor.attempts import Attempt
from tutor.paths import PROBLEMS_DIR
from tutor.problems import Problem

COURSE_FILE = PROBLEMS_DIR / "course.yaml"
STAGES = ("foundation", "execution")             # the stages you work through in order
ALL_STAGES = (*STAGES, "test")                   # Test holds the capstones
STAGE_NAMES = {"foundation": "Foundation", "execution": "Execution", "test": "Test"}
ROLES = {"foundation": ("check",), "execution": ("guided", "independent", "project"), "test": ("capstone",)}
_FIELD = {"check": "checks", "guided": "guided", "independent": "independent", "project": "project",
          "capstone": "capstone"}
PATH_TRACKS = ("sql", "python")
MIXED = "mixed"           # a project or capstone whose steps use both tracks


class CourseError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    unit_id: str
    kind: str                 # lesson | check | guided | independent | project | capstone
    ref: str                  # lesson id or problem id

    @property
    def key(self) -> str:
        return f"{self.unit_id}/{self.kind}/{self.ref}"

    @property
    def untimed(self) -> bool:
        return self.kind in ("check", "guided", "project", "capstone")


@dataclass(frozen=True)
class Unit:
    id: str
    name: str
    track: str
    stage: str
    lesson: str | None
    steps: tuple[Step, ...]
    brief: str | None = None   # a project's or capstone's scenario

    @property
    def problem_steps(self) -> tuple[Step, ...]:
        return tuple(x for x in self.steps if x.kind != "lesson")


@dataclass(frozen=True)
class UnitState:
    unit: Unit
    done: frozenset[str]      # keys of the steps that are done
    skipped: bool             # skipped, and not passed
    unlocked: bool

    @property
    def passed(self) -> bool:
        """Every problem is passed. The lesson is optional: you can test out."""
        return all(x.key in self.done for x in self.unit.problem_steps)

    @property
    def complete(self) -> bool:
        return self.passed or self.skipped

    @property
    def status(self) -> str:
        if self.passed:
            return "passed"
        if self.skipped:
            return "skipped"
        if not self.unlocked:
            return "locked"
        return "current"


@dataclass(frozen=True)
class CourseState:
    units: tuple[UnitState, ...]

    def stage(self, name: str) -> tuple[UnitState, ...]:
        return tuple(u for u in self.units if u.unit.stage == name)

    def stage_complete(self, name: str) -> bool:
        return all(u.complete for u in self.stage(name))

    @property
    def current_stage(self) -> str:
        return next((x for x in STAGES if not self.stage_complete(x)), "test")

    @property
    def next_step(self) -> Step | None:
        """What Continue opens: the first unfinished step of the first unfinished unit."""
        u = next((u for u in self.units if not u.complete and u.unit.stage in STAGES), None)
        return next_in_unit(u) if u else None

    def unit(self, unit_id: str) -> UnitState:
        return next(u for u in self.units if u.unit.id == unit_id)


def next_in_unit(u: UnitState) -> Step | None:
    if u.passed:
        return None
    tested_out = any(x.key in u.done for x in u.unit.problem_steps)  # no need to go back to the lesson
    return next((x for x in (u.unit.problem_steps if tested_out else u.unit.steps)
                 if x.key not in u.done), None)


# --- loading --------------------------------------------------------------------------------

def course_lesson_ids(path: Path = COURSE_FILE) -> list[str]:
    """The lessons the path uses, in path order. They need not belong to a skill."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return [u["lesson"] for stage in ALL_STAGES for u in raw.get(stage) or []
            if isinstance(u, dict) and isinstance(u.get("lesson"), str)]


def load_course(problems: list[Problem], lesson_ids: set[str], path: Path = COURSE_FILE) -> list[Unit]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    by_id = {p.id: p for p in problems}
    if unknown := set(raw) - set(ALL_STAGES):
        raise CourseError(f"{path}: unknown stage(s) {sorted(unknown)}")
    units: list[Unit] = []
    seen: set[str] = set()         # unit ids, lesson ids and problem ids never clash

    def once(value: str, where: str) -> None:
        if value in seen:
            raise CourseError(f"{where}: {value} is already used on the path")
        seen.add(value)

    for stage in ALL_STAGES:
        for i, u in enumerate(raw.get(stage) or []):
            where = f"{path}: {stage}[{i}]"
            if not isinstance(u, dict) or not all(isinstance(u.get(k), str) and u.get(k)
                                                  for k in ("id", "name", "track")):
                raise CourseError(f"{where} needs id, name and track")
            where = f"{where} ({u['id']})"
            is_project = stage == "test" or stage == "execution" and bool(u.get("project"))
            if u["track"] not in PATH_TRACKS and not (is_project and u["track"] == MIXED):
                raise CourseError(f"{where}: track must be one of {PATH_TRACKS}, or {MIXED} for a project")
            brief = u.get("brief")
            if is_project and (not isinstance(brief, str) or not brief.strip()):
                raise CourseError(f"{where}: a project or capstone needs a brief")
            if is_project and (u.get("lesson") or u.get("guided") or u.get("independent")):
                raise CourseError(f"{where}: a project or capstone has only its own steps")
            if brief and not is_project:
                raise CourseError(f"{where}: only a project or capstone has a brief")
            allowed = {"id", "name", "track", "lesson", "brief", *(_FIELD[r] for r in ROLES[stage])}
            if extra := set(u) - allowed:
                raise CourseError(f"{where}: {sorted(extra)} not allowed in {stage}")
            once(u["id"], where)
            lesson = u.get("lesson")
            steps = []
            if lesson:
                if lesson not in lesson_ids:
                    raise CourseError(f"{where}: no lesson {lesson}")
                once(f"lesson {lesson}", where)
                steps.append(Step(u["id"], "lesson", lesson))
            elif stage == "foundation":
                raise CourseError(f"{where}: a Foundation unit needs a lesson")
            for role in ROLES[stage]:
                for pid in u.get(_FIELD[role]) or []:
                    if pid not in by_id:
                        raise CourseError(f"{where}: unknown problem {pid}")
                    if by_id[pid].track not in PATH_TRACKS or u["track"] not in (MIXED, by_id[pid].track):
                        raise CourseError(f"{where}: {pid} is a {by_id[pid].track} problem")
                    if not by_id[pid].variants:
                        raise CourseError(f"{where}: {pid} needs a variant, for a second try")
                    once(pid, where)
                    steps.append(Step(u["id"], role, pid))
            if not any(x.kind != "lesson" for x in steps):
                raise CourseError(f"{where}: needs at least one problem")
            units.append(Unit(u["id"], u["name"], u["track"], stage, lesson, tuple(steps),
                              brief.strip() if brief else None))
    return units


# --- state ----------------------------------------------------------------------------------

def attempt_passes(kind: str, a: Attempt) -> bool:
    if not a.solved or a.revealed:
        return False
    return kind not in ("independent", "capstone") or not a.helped


def step_done(step: Step, attempts: list[Attempt], lessons_read: set[str]) -> bool:
    if step.kind == "lesson":
        return step.ref in lessons_read
    return any(a.problem_id == step.ref and attempt_passes(step.kind, a) for a in attempts)


def course_state(units: list[Unit], attempts: list[Attempt], lessons_read: set[str],
                 skipped: set[str]) -> CourseState:
    out: list[UnitState] = []
    unlocked = True
    for u in units:
        done = frozenset(x.key for x in u.steps if step_done(x, attempts, lessons_read))
        if u.stage not in STAGES:       # capstones: all open together, and never skipped
            out.append(UnitState(u, done, False, unlocked))
            continue
        st = UnitState(u, done, u.id in skipped, unlocked)
        if st.passed:
            st = UnitState(u, done, False, unlocked)
        out.append(st)
        unlocked = unlocked and st.complete
    return CourseState(tuple(out))


def pick_version(problem: Problem, attempts: list[Attempt]) -> str | None:
    """The version to give next (None = the original).

    A version is used up once you've solved it or seen its answer. Take the first one that
    isn't, so an unfinished try resumes on the same question; when all are used up, take the
    one you used longest ago.
    """
    used: dict[str | None, tuple] = {}
    for a in attempts:
        if a.problem_id == problem.id and (a.solved or a.revealed):
            stamp = (a.started_at, a.attempt_id)
            used[a.variant_id] = max(stamp, used.get(a.variant_id, stamp))
    versions = [None, *(v.id for v in problem.variants)]
    fresh = [v for v in versions if v not in used]
    return fresh[0] if fresh else min(versions, key=lambda v: used[v])
