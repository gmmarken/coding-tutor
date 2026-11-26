from __future__ import annotations

import pytest

from tutor.concepts import grade_concept, needed, record
from tutor.problems import load_problems

C = [p for p in load_problems() if p.track == "concept"]
P = next(p for p in C if p.id == "concept-001")


def test_ten_concept_prompts_with_five_point_rubrics_and_answers():
    assert len(C) == 10
    for p in C:
        assert len(p.rubric) == 5 and p.answer and p.variants, p.id
        assert len(p.answer.split()) <= 200, f"{p.id}: example answer too long to say in ~2 minutes"


def test_pass_needs_four_of_five():
    assert needed(P) == 4
    assert grade_concept(P, [0, 1, 2, 3]).correct
    g = grade_concept(P, [0, 2, 4])
    assert not g.correct and g.summary == "Covered 3 of 5 points; a pass needs 4."
    assert g.missing == (P.rubric[1], P.rubric[3])


def test_ticks_are_cleaned():
    g = grade_concept(P, [4, 4, 0, 99, -1])
    assert g.covered == (0, 4)


def test_record_keeps_outline_and_ticks():
    text = record("my outline", P, grade_concept(P, [0]))
    assert text.startswith("my outline") and f"[x] {P.rubric[0]}" in text and f"[ ] {P.rubric[1]}" in text


def test_only_concept_problems():
    sql = next(p for p in load_problems() if p.track == "sql")
    with pytest.raises(ValueError):
        grade_concept(sql, [0])
