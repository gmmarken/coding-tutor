"""Load and validate problem files (problems/<track>/<id>.yaml).

    python -m tutor.problems      # validate every problem and print a summary

Every problem carries a `track`. Each track has its own answer format, and later
its own grader, so a new track (behavioral, case) needs no schema change:

  sql      -> reference: a SELECT query; order_matters: true/false. Optional:
              starter: a query shown in the editor (a flawed one, for "fix this query" problems);
              docs: a short documentation card for syntax the problem asks you to learn;
              requires: [{name, pattern}] constructs the answer must use (case-insensitive regex);
              clarify: {ask, questions}: the vague request you hear first. You write what you'd ask,
              then see the questions a good answer covers and the agreed spec (the prompt).
  python   -> function: name; solution: working code; tests: [{args: [...], expected: ...}];
              starter: optional code shown in the editor (a buggy version for bug-fix
              problems); order_matters (default true) for list and DataFrame results.
              An arg or expected value of {df: [records]} is a pandas DataFrame.
  concept  -> rubric: [3+ points a good spoken answer covers]; answer: an example answer
              (shown on reveal). Spoken, then self-scored against the rubric.
  behavioral, case -> rubric (reserved for v2)
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from tutor.datagen import TABLES
from tutor.paths import PROBLEMS_DIR

TRACKS = ("sql", "python", "concept", "behavioral", "case")
DIFFICULTIES = ("easy", "medium", "hard")
HINT_LEVELS = ("nudge", "concept", "skeleton")


def target_seconds(difficulty: str) -> int:
    """The time target for a clean solve: 5 minutes, or 10 for a hard problem."""
    return 600 if difficulty == "hard" else 300


class ProblemError(ValueError):
    """A problem file is malformed. The message starts with the file path."""


@dataclass(frozen=True)
class Variant:
    """A same-skill twin of a problem, used by repeat-drill retries."""
    id: str
    prompt: str
    reference: str | None = None
    tests: tuple[dict, ...] = ()
    tables: tuple[str, ...] = ()  # sql: the tables this variant uses (defaults to the problem's)
    function: str | None = None   # python: defaults to the problem's
    starter: str | None = None    # code shown in the editor
    solution: str | None = None   # python: a working answer (for reveal and test checks)
    answer: str | None = None     # concept: an example answer for this wording
    ask: str | None = None        # sql with clarify: this version's vague request


@dataclass(frozen=True)
class Problem:
    id: str
    track: str
    topic: str
    difficulty: str
    title: str
    prompt: str
    hints: tuple[str, str, str]  # nudge, concept, skeleton
    path: Path
    tags: tuple[str, ...] = ()
    tables: tuple[str, ...] = ()
    reference: str | None = None
    order_matters: bool = False
    function: str | None = None
    tests: tuple[dict, ...] = ()
    starter: str | None = None
    solution: str | None = None
    rubric: tuple[str, ...] = ()
    answer: str | None = None
    variants: tuple[Variant, ...] = field(default_factory=tuple)
    docs: str | None = None                          # sql: a documentation card
    requires: tuple[tuple[str, str], ...] = ()       # sql: (name, regex) the answer must use
    ask: str | None = None                           # sql: the vague request heard first
    clarify_questions: tuple[str, ...] = ()          # sql: what a good clarifier asks

    def version(self, variant_id: str | None):
        """The problem itself, or the variant with that id."""
        return next((v for v in self.variants if v.id == variant_id), self) if variant_id else self

    def ask_for(self, variant_id: str | None) -> str | None:
        """The vague request for this version, if the problem starts with one."""
        v = self.version(variant_id)
        return (v.ask if isinstance(v, Variant) and v.ask else None) or self.ask

    def missing_constructs(self, code: str) -> list[str]:
        """The required constructs this answer doesn't use."""
        return [name for name, pattern in self.requires if not re.search(pattern, code, re.I)]


def _require(cond: bool, path: Path, msg: str) -> None:
    if not cond:
        raise ProblemError(f"{path}: {msg}")


def _text(raw: dict, key: str, path: Path) -> str:
    value = raw.get(key)
    _require(isinstance(value, str) and value.strip() != "", path, f"'{key}' must be non-empty text")
    return value.strip()


def _check_sql(query: str, path: Path, where: str) -> None:
    first = query.lstrip().split(None, 1)[0].upper() if query.strip() else ""
    _require(first in ("SELECT", "WITH", "PIVOT"), path, f"{where} must start with SELECT, WITH or PIVOT")


def _check_tests(tests: Any, path: Path, where: str) -> tuple[dict, ...]:
    _require(isinstance(tests, list) and tests, path, f"{where} must be a non-empty list")
    for i, case in enumerate(tests):
        _require(isinstance(case, dict) and "args" in case and "expected" in case,
                 path, f"{where}[{i}] needs 'args' and 'expected'")
        _require(isinstance(case["args"], list), path, f"{where}[{i}].args must be a list")
    return tuple(tests)


def parse_problem(raw: Any, path: Path) -> Problem:
    """Validate one parsed YAML document and turn it into a Problem."""
    _require(isinstance(raw, dict), path, "top level must be a mapping")
    pid = _text(raw, "id", path)
    _require(path.stem == pid, path, f"file name must match id '{pid}'")
    track = raw.get("track")
    _require(track in TRACKS, path, f"track must be one of {TRACKS}")
    _require(path.parent.name == track, path, f"file must live in problems/{track}/")
    difficulty = raw.get("difficulty")
    _require(difficulty in DIFFICULTIES, path, f"difficulty must be one of {DIFFICULTIES}")

    hints = raw.get("hints")
    _require(isinstance(hints, list) and len(hints) == 3
             and all(isinstance(h, str) and h.strip() for h in hints),
             path, f"hints must be exactly 3 non-empty strings: {HINT_LEVELS}")

    fields: dict[str, Any] = {}
    if track == "sql":
        tables = raw.get("tables")
        _require(isinstance(tables, list) and tables, path, "sql problems need a 'tables' list")
        unknown = [t for t in tables if t not in TABLES]
        _require(not unknown, path, f"unknown tables {unknown}; known: {list(TABLES)}")
        reference = _text(raw, "reference", path)
        _check_sql(reference, path, "reference")
        order = raw.get("order_matters", False)
        _require(isinstance(order, bool), path, "order_matters must be true or false")
        fields.update(tables=tuple(tables), reference=reference, order_matters=order)
        starter = raw.get("starter")
        if starter is not None:
            _require(isinstance(starter, str) and starter.strip(), path, "starter must be non-empty SQL if given")
            _check_sql(starter, path, "starter")
            fields["starter"] = starter.strip()
        if raw.get("docs") is not None:
            fields["docs"] = _text(raw, "docs", path)
        requires = raw.get("requires") or []
        _require(isinstance(requires, list) and all(
            isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("pattern"), str)
            for r in requires), path, "requires must be a list of {name, pattern}")
        for r in requires:
            try:
                re.compile(r["pattern"])
            except re.error as exc:
                raise ProblemError(f"{path}: bad pattern for {r['name']}: {exc}") from exc
            _require(re.search(r["pattern"], reference, re.I) is not None, path,
                     f"the reference doesn't use {r['name']}")
        fields["requires"] = tuple((r["name"], r["pattern"]) for r in requires)
        _require(not requires or "docs" in fields, path, "a problem that requires syntax needs docs")
        clarify = raw.get("clarify")
        if clarify is not None:
            _require(isinstance(clarify, dict), path, "clarify must be a mapping with ask and questions")
            questions = clarify.get("questions")
            _require(isinstance(questions, list) and len(questions) >= 3
                     and all(isinstance(q, str) and q.strip() for q in questions),
                     path, "clarify.questions must list at least 3 questions")
            fields.update(ask=_text(clarify, "ask", path), clarify_questions=tuple(q.strip() for q in questions))
    elif track == "python":
        starter = raw.get("starter")
        _require(starter is None or (isinstance(starter, str) and starter.strip()), path,
                 "starter must be non-empty code if given")
        order = raw.get("order_matters", True)
        _require(isinstance(order, bool), path, "order_matters must be true or false")
        fields.update(function=_text(raw, "function", path), solution=_text(raw, "solution", path),
                      starter=starter, order_matters=order,
                      tests=_check_tests(raw.get("tests"), path, "tests"))
    else:
        rubric = raw.get("rubric")
        _require(isinstance(rubric, list) and len(rubric) >= 3
                 and all(isinstance(r, str) and r.strip() for r in rubric),
                 path, f"{track} problems need a 'rubric' list of at least 3 points")
        fields.update(rubric=tuple(r.strip() for r in rubric),
                      answer=_text(raw, "answer", path) if track == "concept" else raw.get("answer"))

    variants = []
    for i, v in enumerate(raw.get("variants") or []):
        where = f"variants[{i}]"
        _require(isinstance(v, dict), path, f"{where} must be a mapping")
        vid = _text(v, "id", path)
        _require(vid.startswith(pid + "-v"), path, f"{where}.id must look like '{pid}-v1'")
        if track == "sql":
            ref = _text(v, "reference", path)
            _check_sql(ref, path, f"{where}.reference")
            v_tables = v.get("tables", list(fields["tables"]))
            _require(isinstance(v_tables, list) and v_tables, path, f"{where}.tables must be a list")
            unknown = [t for t in v_tables if t not in TABLES]
            _require(not unknown, path, f"{where}: unknown tables {unknown}; known: {list(TABLES)}")
            for r_name, pattern in fields["requires"]:
                _require(re.search(pattern, ref, re.I) is not None, path, f"{where}.reference doesn't use {r_name}")
            v_starter = v.get("starter")
            _require(v_starter is None or (isinstance(v_starter, str) and v_starter.strip()), path,
                     f"{where}.starter must be non-empty SQL if given")
            if v_starter:
                _check_sql(v_starter, path, f"{where}.starter")
            _require((v_starter is None) == ("starter" not in fields), path,
                     f"{where} needs a starter exactly when the problem has one")
            _require(v.get("ask") is None or "ask" in fields, path, f"{where}.ask needs clarify on the problem")
            variants.append(Variant(vid, _text(v, "prompt", path), reference=ref, tables=tuple(v_tables),
                                    starter=v_starter.strip() if v_starter else None,
                                    ask=_text(v, "ask", path) if v.get("ask") is not None else None))
        elif track == "python":
            v_starter = v.get("starter")
            _require(v_starter is None or (isinstance(v_starter, str) and v_starter.strip()), path,
                     f"{where}.starter must be non-empty code if given")
            variants.append(Variant(vid, _text(v, "prompt", path),
                                    tests=_check_tests(v.get("tests"), path, f"{where}.tests"),
                                    function=v.get("function") or fields["function"],
                                    starter=v_starter, solution=_text(v, "solution", path)))
        else:
            v_answer = v.get("answer")
            _require(v_answer is None or (isinstance(v_answer, str) and v_answer.strip()), path,
                     f"{where}.answer must be non-empty text if given")
            variants.append(Variant(vid, _text(v, "prompt", path),
                                    answer=v_answer.strip() if v_answer else None))

    tags = raw.get("tags") or []
    _require(isinstance(tags, list), path, "tags must be a list")
    return Problem(
        id=pid, track=track, topic=_text(raw, "topic", path), difficulty=difficulty,
        title=_text(raw, "title", path), prompt=_text(raw, "prompt", path),
        hints=tuple(h.strip() for h in hints), path=path, tags=tuple(tags),
        variants=tuple(variants), **fields,
    )


def load_problems(root: Path = PROBLEMS_DIR) -> list[Problem]:
    """Load every problem under root, sorted by id. Raises ProblemError on the first bad file."""
    problems: list[Problem] = []
    seen: dict[str, Path] = {}
    for path in sorted(Path(root).glob("*/*.yaml")):
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ProblemError(f"{path}: invalid YAML: {exc}") from exc
        problem = parse_problem(raw, path)
        for item_id in [problem.id, *(v.id for v in problem.variants)]:
            _require(item_id not in seen, path, f"id '{item_id}' already used in {seen.get(item_id)}")
            seen[item_id] = path
        problems.append(problem)
    return sorted(problems, key=lambda p: p.id)


def main() -> int:
    try:
        problems = load_problems()
    except ProblemError as exc:
        print(f"Invalid problem: {exc}", file=sys.stderr)
        return 1
    print(f"{len(problems)} problems, {sum(len(p.variants) for p in problems)} variants")
    for (track, topic), n in sorted(Counter((p.track, p.topic) for p in problems).items()):
        print(f"  {track:<8} {topic:<28} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
