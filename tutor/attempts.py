"""Your practice history, in data/attempts.duckdb (never touched by a data rebuild).

One *attempt* is one go at a problem, from opening it to moving on. Each graded submit
inside it is a *submission*. The practice rules are enforced here, not just in the UI:

- Explain your approach before you can submit or take a hint.
- Hints come in order (nudge, concept, skeleton), three at most.
- Reveal only after at least one submit.
- An AI coach reply before you've solved it counts as help. (Before you've explained your
  approach, the coach only talks about what the question means.)
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Callable

import duckdb

from tutor.paths import ATTEMPTS_DB
from tutor.problems import HINT_LEVELS, Problem

SCHEMA_VERSION = 4  # 2: lessons_read; 3: path_skips, attempts.untimed; 4: attempts.coach_replies
MIN_EXPLAIN_WORDS = 8

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key VARCHAR PRIMARY KEY, value VARCHAR);
CREATE SEQUENCE IF NOT EXISTS attempt_ids START 1;
CREATE SEQUENCE IF NOT EXISTS submission_ids START 1;
CREATE TABLE IF NOT EXISTS attempts (
    attempt_id           BIGINT PRIMARY KEY DEFAULT nextval('attempt_ids'),
    problem_id           VARCHAR NOT NULL,
    variant_id           VARCHAR,
    track                VARCHAR NOT NULL,
    is_retry             BOOLEAN NOT NULL,
    started_at           TIMESTAMP NOT NULL,
    explained_at         TIMESTAMP,
    explain_text         VARCHAR,
    hints_used           INTEGER NOT NULL DEFAULT 0,
    revealed             BOOLEAN NOT NULL DEFAULT FALSE,
    submissions          INTEGER NOT NULL DEFAULT 0,
    first_submit_correct BOOLEAN,
    solved_at            TIMESTAMP,
    seconds_to_solve     DOUBLE
);
CREATE TABLE IF NOT EXISTS submissions (
    submission_id BIGINT PRIMARY KEY DEFAULT nextval('submission_ids'),
    attempt_id    BIGINT NOT NULL,
    submitted_at  TIMESTAMP NOT NULL,
    code          VARCHAR NOT NULL,
    correct       BOOLEAN NOT NULL,
    summary       VARCHAR,
    elapsed_ms    DOUBLE
);
CREATE TABLE IF NOT EXISTS lessons_read (
    skill_id VARCHAR PRIMARY KEY,
    read_at  TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS path_skips (
    unit_id    VARCHAR PRIMARY KEY,
    skipped_at TIMESTAMP NOT NULL
);
ALTER TABLE attempts ADD COLUMN IF NOT EXISTS untimed BOOLEAN DEFAULT FALSE;
ALTER TABLE attempts ADD COLUMN IF NOT EXISTS coach_replies INTEGER DEFAULT 0;
"""


class RuleError(ValueError):
    """The action breaks a practice rule (e.g. reveal before any submit)."""


@dataclass(frozen=True)
class Attempt:
    attempt_id: int
    problem_id: str
    variant_id: str | None
    track: str
    is_retry: bool
    started_at: datetime
    explained_at: datetime | None
    explain_text: str | None
    hints_used: int
    revealed: bool
    submissions: int
    first_submit_correct: bool | None
    solved_at: datetime | None
    seconds_to_solve: float | None
    untimed: bool = False     # a learning step on the path: the 5-minute target doesn't apply
    coach_replies: int = 0    # AI coach replies before it was solved: help, like a hint

    @property
    def helped(self) -> bool:
        """A hint or an AI coach reply was used."""
        return self.hints_used > 0 or self.coach_replies > 0

    @property
    def solved(self) -> bool:
        return self.solved_at is not None


# By name: an upgraded log can hold its columns in another order.
_COLUMNS = ", ".join(f.name for f in fields(Attempt))


class AttemptLog:
    def __init__(self, path: Path = ATTEMPTS_DB, now: Callable[[], datetime] = datetime.now):
        self.path = Path(path)
        self.now = now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._con() as con:
            con.execute(_SCHEMA)
            con.execute("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", [str(SCHEMA_VERSION)])

    @contextmanager
    def _con(self):
        con = duckdb.connect(str(self.path))
        try:
            yield con
        finally:
            con.close()

    # --- reads -------------------------------------------------------------------------
    def get(self, attempt_id: int) -> Attempt:
        with self._con() as con:
            cur = con.execute(f"SELECT {_COLUMNS} FROM attempts WHERE attempt_id = ?", [attempt_id])
            row = cur.fetchone()
        if row is None:
            raise KeyError(f"no attempt {attempt_id}")
        return Attempt(*row)

    def history(self, problem_id: str | None = None) -> list[Attempt]:
        sql = f"SELECT {_COLUMNS} FROM attempts"
        params: list = []
        if problem_id:
            sql += " WHERE problem_id = ?"
            params.append(problem_id)
        with self._con() as con:
            return [Attempt(*r) for r in con.execute(sql + " ORDER BY attempt_id", params).fetchall()]

    def accepted_answer(self, problem_id: str) -> tuple[str | None, str] | None:
        """Your latest accepted answer to a problem, as (version, code). A project's later steps show it."""
        with self._con() as con:
            return con.execute(
                "SELECT a.variant_id, s.code FROM submissions s JOIN attempts a USING (attempt_id) "
                "WHERE a.problem_id = ? AND s.correct ORDER BY s.submission_id DESC LIMIT 1", [problem_id]).fetchone()

    # --- the practice loop -------------------------------------------------------------
    def start(self, problem: Problem, variant_id: str | None = None, is_retry: bool = False,
              untimed: bool = False) -> int:
        if variant_id and variant_id not in {v.id for v in problem.variants}:
            raise ValueError(f"{problem.id} has no variant {variant_id}")
        with self._con() as con:
            return con.execute(
                "INSERT INTO attempts (problem_id, variant_id, track, is_retry, started_at, untimed) "
                "VALUES (?, ?, ?, ?, ?, ?) RETURNING attempt_id",
                [problem.id, variant_id, problem.track, is_retry, self.now(), untimed]).fetchone()[0]

    def explain(self, attempt_id: int, text: str) -> None:
        words = len((text or "").split())
        if words < MIN_EXPLAIN_WORDS:
            raise RuleError(f"Say a bit more about your approach (at least {MIN_EXPLAIN_WORDS} "
                            f"words; you wrote {words}): which tables, how they join, what you "
                            "group or filter on.")
        self.get(attempt_id)
        with self._con() as con:
            con.execute("UPDATE attempts SET explain_text = ?, explained_at = ? WHERE attempt_id = ?",
                        [text.strip(), self.now(), attempt_id])

    def _require_explained(self, attempt: Attempt, action: str) -> None:
        if attempt.explained_at is None:
            raise RuleError(f"Explain your approach before you {action}.")

    def hint(self, attempt_id: int) -> int:
        """Use the next hint. Returns its index (0 nudge, 1 concept, 2 skeleton)."""
        a = self.get(attempt_id)
        self._require_explained(a, "take a hint")
        if a.hints_used >= len(HINT_LEVELS):
            raise RuleError("All three hints are used. Submit an attempt, then you can reveal.")
        with self._con() as con:
            con.execute("UPDATE attempts SET hints_used = hints_used + 1 WHERE attempt_id = ?",
                        [attempt_id])
        return a.hints_used

    def coach(self, attempt_id: int) -> None:
        """Count an AI coach reply. Once it's solved or revealed, talking it over is free."""
        a = self.get(attempt_id)
        if a.solved or a.revealed:
            return
        with self._con() as con:
            con.execute("UPDATE attempts SET coach_replies = coach_replies + 1 WHERE attempt_id = ?",
                        [attempt_id])

    def submit(self, attempt_id: int, code: str, grade) -> Attempt:
        """Log a graded submit. `grade` is a GradeResult (SQL) or PyGrade (Python)."""
        a = self.get(attempt_id)
        self._require_explained(a, "submit")
        now = self.now()
        with self._con() as con:
            con.execute(
                "INSERT INTO submissions (attempt_id, submitted_at, code, correct, summary, elapsed_ms) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [attempt_id, now, code, grade.correct, grade.summary, grade.elapsed_ms])
            first = grade.correct if a.submissions == 0 else a.first_submit_correct
            solved_at, seconds = a.solved_at, a.seconds_to_solve
            if grade.correct and not a.solved:
                solved_at, seconds = now, (now - a.started_at).total_seconds()
            con.execute(
                "UPDATE attempts SET submissions = submissions + 1, first_submit_correct = ?, "
                "solved_at = ?, seconds_to_solve = ? WHERE attempt_id = ?",
                [first, solved_at, seconds, attempt_id])
        return self.get(attempt_id)

    # --- lessons ------------------------------------------------------------------------
    def mark_lesson_read(self, skill_id: str) -> None:
        """Remember that a skill's lesson was read (the first time counts)."""
        with self._con() as con:
            con.execute("INSERT OR IGNORE INTO lessons_read VALUES (?, ?)", [skill_id, self.now()])

    def lessons_read(self) -> set[str]:
        with self._con() as con:
            return {r[0] for r in con.execute("SELECT skill_id FROM lessons_read").fetchall()}

    # --- the path: skipped units ----------------------------------------------------------
    def skip_units(self, unit_ids) -> None:
        with self._con() as con:
            for uid in unit_ids:
                con.execute("INSERT OR IGNORE INTO path_skips VALUES (?, ?)", [uid, self.now()])

    def unskip_units(self, unit_ids) -> None:
        with self._con() as con:
            for uid in unit_ids:
                con.execute("DELETE FROM path_skips WHERE unit_id = ?", [uid])

    def skipped_units(self) -> set[str]:
        with self._con() as con:
            return {r[0] for r in con.execute("SELECT unit_id FROM path_skips").fetchall()}

    def reveal(self, attempt_id: int) -> None:
        a = self.get(attempt_id)
        if a.submissions == 0:
            raise RuleError("Submit at least one attempt before revealing the answer.")
        with self._con() as con:
            con.execute("UPDATE attempts SET revealed = TRUE WHERE attempt_id = ?", [attempt_id])
