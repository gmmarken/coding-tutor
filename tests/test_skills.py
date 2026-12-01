from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
import yaml

from tutor.attempts import Attempt
from tutor.problems import load_problems
from tutor.skills import SkillError, load_skills, skill_state, skill_states

P = load_problems()
BY_ID = {p.id: p for p in P}
S = load_skills(P)
SK = {s.id: s for s in S}
DAY = date(2026, 11, 27)
_ids = iter(range(1, 100_000))


def att(pid, variant=None, *, day=0, clean=True, solved=True, revealed=False, hints=0):
    start = datetime(2026, 11, 20, 9) + timedelta(days=day, minutes=next(_ids) % 500)
    first = clean
    subs = 1 if clean else 2
    return Attempt(next(_ids), pid, variant, BY_ID[pid].track, False, start, start, "x" * 40,
                   0 if clean else hints, revealed, subs, first,
                   start + timedelta(seconds=90) if solved else None, 90.0 if solved else None)


def state(skill_id, attempts):
    return skill_state(SK[skill_id], BY_ID, attempts)


# --- the map ------------------------------------------------------------------------------

def test_every_problem_is_in_exactly_one_skill():
    mapped = [pid for s in S for pid in s.problem_ids]
    assert sorted(mapped) == sorted(p.id for p in P) and len(mapped) == len(set(mapped))
    assert len(S) == 19 and sum(s.path_only for s in S) == 4 and {s.track for s in S} == {"sql", "python", "concept"}


def test_bad_maps_are_rejected(tmp_path):
    def check(doc, message):
        f = tmp_path / "skills.yaml"
        f.write_text(yaml.safe_dump(doc))
        with pytest.raises(SkillError, match=message):
            load_skills(P, f)
    good = yaml.safe_load(open("problems/skills.yaml"))
    check({"skills": good["skills"][:-1]}, "problems in no skill")  # drop c-cost
    bad = yaml.safe_load(open("problems/skills.yaml"))
    next(k for k in bad["skills"] if k["id"] == "py-fundamentals")["problems"].append("sql-001")
    check(bad, "sql-001 is a sql problem")
    bad = yaml.safe_load(open("problems/skills.yaml"))
    bad["skills"][0]["requires"] = ["nope"]
    check(bad, "unknown skill nope")


# --- levels ---------------------------------------------------------------------------------

def test_new_learning_then_rungs():
    s = state("sql-aggregates", [])
    assert (s.level, s.label, s.target, s.max_level) == (0, "New", "easy", 4)  # easy, medium, hard

    s = state("sql-aggregates", [att("sql-002", clean=False, hints=2)])  # solved with help
    assert (s.level, s.label, s.target) == (1, "Learning", "easy")

    s = state("sql-aggregates", [att("sql-002"), att("sql-002")])  # same version twice
    assert s.level == 1  # a rung needs two *different* versions

    s = state("sql-aggregates", [att("sql-002"), att("sql-005")])
    assert (s.level, s.label, s.target, s.next_step) == (2, "Easy ✓", "medium", "next: medium")

    s = state("sql-aggregates", [att("sql-002"), att("sql-005"), att("sql-018"), att("sql-021", "sql-021-v1")])
    assert (s.level, s.label, s.maxed, s.target) == (3, "Medium ✓", False, "hard")

    s = state("sql-aggregates", [att("sql-002"), att("sql-005"), att("sql-018"), att("sql-021", "sql-021-v1"),
                                 att("sql-035"), att("sql-035", "sql-035-v1")])
    assert (s.level, s.label, s.maxed, s.target) == (4, "Hard ✓", True, None)


def test_rungs_pass_bottom_up_only():
    s = state("sql-aggregates", [att("sql-018"), att("sql-021")])  # medium before easy
    assert s.passed == 0 and s.level == 1 and s.target == "easy"


def test_two_misses_at_target_step_back_one_rung():
    base = [att("sql-002"), att("sql-005")]
    misses = [att("sql-018", day=1, clean=False, solved=False), att("sql-021", day=2, clean=False, revealed=True)]
    s = state("sql-aggregates", base + misses)
    assert s.stepped_back and s.target == "easy" and s.next_step == "back to easy after two misses"
    s = state("sql-aggregates", base + misses + [att("sql-018", day=3, clean=False, hints=1)])  # solved w/ hint
    assert not s.stepped_back and s.target == "medium"


def test_single_version_rung_passes_with_what_exists():
    s = state("c-explaining", [att("concept-010")])  # 1 problem, 1 variant: needs 2 versions
    assert s.passed == 0
    s = state("c-explaining", [att("concept-010"), att("concept-010", "concept-010-v1")])
    assert s.passed == 1 and s.label == "Easy ✓" and s.target == "medium" and not s.maxed


def test_skill_states_cover_all_skills():
    assert [st.skill.id for st in skill_states(S, P, [])] == [s.id for s in S]


def test_ladders_never_start_above_where_you_are():
    """No skill should drop you in over your head: a skill starts at easy unless it follows
    a prerequisite skill (whose own rungs cover the easier ground), and every skill but the
    deliberately easy-only 'joins, the basics' has room to grow past its first rung."""
    for s in S:
        if s.path_only:
            continue
        ladder = skill_state(s, BY_ID, []).ladder
        if not s.requires:
            assert ladder[0] == "easy", f"{s.id} starts at {ladder[0]} with no prerequisite"
        if s.id != "sql-joins-basics":
            assert len(ladder) >= 2, f"{s.id} has only {ladder}"
    windows = skill_state(SK["sql-windows"], BY_ID, []).ladder
    assert windows == ("easy", "medium", "hard")
