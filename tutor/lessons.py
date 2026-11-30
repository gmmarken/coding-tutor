"""Lessons: one Markdown file each, problems/lessons/<id>.md.

A lesson belongs to a skill (the id is the skill's) or to a unit of the path (course.yaml):

    # Title
    **Why it matters:** ...
    ## The idea / ## Worked example / ## Traps / ## Check yourself
    ## Answers            <- shown folded, after the self-check questions

A skill without a lesson file simply skips the lesson screen. Every code block in a lesson
is run by the tests (Python is executed; SQL runs against the practice data), so the worked
examples can't drift into being wrong.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from tutor.paths import PROBLEMS_DIR

LESSONS_DIR = PROBLEMS_DIR / "lessons"
REQUIRED_SECTIONS = ("## The idea", "## Worked example", "## Traps", "## Check yourself", "## Answers")
WORDS_PER_MINUTE = 180


class LessonError(ValueError):
    pass


@dataclass(frozen=True)
class Lesson:
    skill_id: str
    title: str
    body: str      # everything before ## Answers
    answers: str   # the ## Answers section, without its heading
    path: Path

    @property
    def minutes(self) -> int:
        return max(1, round(len((self.body + self.answers).split()) / WORDS_PER_MINUTE))

    def code_blocks(self, language: str) -> list[str]:
        return re.findall(rf"```{language}\n(.*?)```", self.body, flags=re.DOTALL)


def parse_lesson(text: str, path: Path) -> Lesson:
    lines = text.strip().splitlines()
    if not lines or not lines[0].startswith("# "):
        raise LessonError(f"{path}: the first line must be '# Title'")
    missing = [s for s in REQUIRED_SECTIONS if f"\n{s}\n" not in f"\n{text}\n"]
    if missing:
        raise LessonError(f"{path}: missing sections {missing}")
    if "**Why it matters:**" not in text:
        raise LessonError(f"{path}: missing the '**Why it matters:**' line")
    head, answers = text.split("\n## Answers\n", 1)
    body = head.split("\n", 1)[1].strip()  # drop the title line
    return Lesson(path.stem, lines[0][2:].strip(), body, answers.strip(), path)


def load_lessons(known_ids: set[str], root: Path = LESSONS_DIR) -> dict[str, Lesson]:
    """Lessons by id. A file that no skill and no path unit uses is an error."""
    lessons = {}
    for path in sorted(Path(root).glob("*.md")):
        if path.stem not in known_ids:
            raise LessonError(f"{path}: no skill or path unit uses the lesson {path.stem!r}")
        lessons[path.stem] = parse_lesson(path.read_text(encoding="utf-8"), path)
    return lessons
