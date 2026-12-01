"""The Test stage's ramp and the mixed session it drives."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from tests.test_skills import BY_ID, DAY, P, S
from tests.test_skills import att as plain_att
from tutor.drill import is_clean, reasons
from tutor.problems import target_seconds
from tutor.ramp import LEVELS, build_session, ramp_state, target_at

SQL = {d: [p.id for p in P if p.track == "sql" and p.difficulty == d] for d in ("easy", "medium", "hard")}
PY = {d: [p.id for p in P if p.track == "python" and p.difficulty == d] for d in ("easy", "medium", "hard")}
START = datetime(2026, 11, 1, 9)


def att(pid, n, source="mixed", variant=None, **kw):
    """Attempt number n, in order."""
    a = plain_att(pid, variant, **kw)
    at = START + timedelta(minutes=n)
    return replace(a, attempt_id=n + 1, started_at=at, source=source,
                   solved_at=at + timedelta(seconds=90) if a.solved_at else None)


def run(*steps, source="mixed"):
    """steps: (problem, 'clean' | 'help' | 'miss')."""
    how = {"clean": {}, "help": {"clean": False, "hints": 1}, "miss": {"clean": False, "solved": False}}
    return [att(pid, n, source, **how[r]) for n, (pid, r) in enumerate(steps)]


def sql_level(attempts):
    return ramp_state("sql", BY_ID, attempts).level.number


def climb(to, pids=SQL):
    """Clean solves that take a track from level 1 to `to`."""
    steps, used = [], {"medium": 0, "hard": 0}
    for lv in LEVELS[:to - 1]:
        for _ in range(3):
            steps.append((pids[lv.top][used[lv.top]], "clean"))
            used[lv.top] += 1
    return steps


def test_levels_get_harder():
    assert [x.pool for x in LEVELS] == [("medium", "easy"), ("medium",), ("hard", "medium"), ("hard",), ("hard",)]


def test_everyone_starts_at_the_warm_up():
    s = ramp_state("sql", BY_ID, [])
    assert s.label == "Level 1 of 5 · Warm-up" and s.next_step == "0 of 3 clean medium solves towards level 2"


@pytest.mark.parametrize("to", [2, 3, 4, 5])
def test_three_clean_solves_move_you_up_a_level(to):
    steps = climb(to)
    assert sql_level(run(*steps)) == to and sql_level(run(*steps[:-1])) == to - 1


def test_the_top_level_has_nowhere_to_go():
    steps = climb(5)
    hard = [x for x in SQL["hard"] if x not in {p for p, _ in steps}]
    s = ramp_state("sql", BY_ID, run(*steps, *[(x, "clean") for x in hard[:5]]))
    assert s.level.number == 5 and s.next_step == "top level: hold it"


def test_three_of_the_last_four_is_enough():
    m = SQL["medium"]
    assert sql_level(run((m[0], "clean"), (m[1], "help"), (m[2], "clean"), (m[3], "clean"))) == 2
    assert sql_level(run((m[0], "clean"), (m[1], "help"), (m[2], "help"), (m[3], "clean"), (m[4], "clean"))) == 1


def test_only_the_hardest_difficulty_counts_up():
    assert sql_level(run(*[(x, "clean") for x in SQL["easy"][:8]])) == 1
    steps = climb(3) + [(x, "clean") for x in SQL["medium"][8:14]]
    assert sql_level(run(*steps)) == 3          # level 3 needs hard


def test_two_misses_in_a_row_move_you_down():
    h, up = SQL["hard"], climb(4)
    fresh = [x for x in h if x not in {p for p, _ in up}]
    assert sql_level(run(*up, (fresh[0], "miss"))) == 4
    assert sql_level(run(*up, (fresh[0], "miss"), (fresh[1], "help"), (fresh[2], "miss"))) == 4
    assert sql_level(run(*up, (fresh[0], "miss"), (fresh[1], "miss"))) == 3
    assert sql_level(run((SQL["medium"][0], "miss"), (SQL["medium"][1], "miss"))) == 1      # never below 1
    warned = ramp_state("sql", BY_ID, run(*up, (fresh[0], "miss")))
    assert "another miss" in warned.next_step


def test_revealing_is_a_miss():
    up = climb(2)
    rev = [replace(att(x, 90 + i, clean=False, revealed=True)) for i, x in enumerate(SQL["medium"][10:12])]
    assert sql_level(run(*up) + rev) == 1


def test_counting_starts_again_after_a_move():
    m = SQL["medium"]
    s = ramp_state("sql", BY_ID, run(*climb(2), (m[9], "clean")))
    assert (s.level.number, s.clean, s.tries) == (2, 1, 1)


@pytest.mark.parametrize("source", [None, "other"])
def test_only_mixed_sessions_and_mocks_count(source):
    assert sql_level(run(*climb(3), source=source)) == 1
    assert sql_level(run(*climb(3), source="mock")) == 3


def test_tracks_are_separate():
    mixed = run(*climb(3))
    assert ramp_state("python", BY_ID, mixed).level.number == 1
    assert ramp_state("python", BY_ID, run(*climb(3, PY))).level.number == 3


def test_a_version_you_just_saw_doesnt_count():
    m = SQL["medium"]
    again = [att(m[0], n) for n in range(5)]
    assert sql_level(again) == 1
    path = [att(x, n, source=None) for n, x in enumerate(m[:3])]           # solved on the path today
    later = [att(x, n + 10) for n, x in enumerate(m[:3])]
    assert sql_level(path + later) == 1
    assert sql_level(path + [att(x, n + 10, variant=f"{x}-v1") for n, x in enumerate(m[:3])]) == 2
    next_week = [replace(a, started_at=a.started_at + timedelta(days=8)) for a in later]
    assert sql_level(path + next_week) == 2


def test_order_in_the_list_doesnt_matter():
    a = run(*climb(3))
    assert sql_level(list(reversed(a))) == sql_level(a) == 3


# --- time targets ----------------------------------------------------------------------------

def test_hard_problems_get_longer_and_level_five_is_tighter():
    hard, medium = BY_ID[SQL["hard"][0]], BY_ID[SQL["medium"][0]]
    assert (target_seconds("easy"), target_seconds("medium"), target_seconds("hard")) == (300, 300, 600)
    assert [target_at(hard, x) for x in LEVELS] == [600, 600, 600, 600, 450]
    assert target_at(medium, LEVELS[4]) == 300


def test_clean_uses_the_attempts_own_target():
    a = replace(att(SQL["hard"][0], 0), seconds_to_solve=500.0, target_seconds=600)
    assert is_clean(a)
    b = replace(a, target_seconds=450)
    assert not is_clean(b) and reasons(b) == ("over 7:30",)


# --- the mixed session ------------------------------------------------------------------------

def difficulties(items, track):
    return [BY_ID[i.problem_id].difficulty for i in items if BY_ID[i.problem_id].track == track and i.kind == "ramp"]


def test_a_first_session_mixes_both_tracks_at_the_warm_up():
    items = build_session(S, P, [], DAY)
    assert len(items) == 5 and len({i.problem_id for i in items}) == 5
    assert sorted(difficulties(items, "sql")) == ["easy", "medium", "medium"]
    assert sorted(difficulties(items, "python")) == ["easy", "medium"]


def test_a_session_gets_harder_as_it_goes():
    rank = {"easy": 0, "medium": 1, "hard": 2}
    for salt in range(8):
        got = [rank[BY_ID[i.problem_id].difficulty] for i in build_session(S, P, run(*climb(3)), DAY, salt=salt)
               if i.kind == "ramp"]
        assert got == sorted(got)


def test_the_session_follows_each_tracks_level():
    log = run(*climb(4))
    items = build_session(S, P, log, DAY)
    assert set(difficulties(items, "sql")) == {"hard"}
    assert set(difficulties(items, "python")) <= {"easy", "medium"}
    assert any("SQL level 4 (Hard)" in i.reason for i in items)


def test_same_day_same_session_and_another_one_differs():
    assert build_session(S, P, [], DAY) == build_session(S, P, [], DAY)
    assert build_session(S, P, [], DAY) != build_session(S, P, [], DAY, salt=1)


def test_reviews_come_first_and_are_capped():
    missed = run(*[(x, "help") for x in SQL["medium"][:4]])
    items = build_session(S, P, missed, DAY)
    assert [i.kind for i in items] == ["review"] * 2 + ["ramp"] * 3
    assert "last time: 2 submits, 1 hints" in items[0].reason or "last time: 2 submits, 1 hint" in items[0].reason


def test_a_session_never_repeats_a_problem_or_a_skill_too_soon():
    for salt in range(10):
        items = [i for i in build_session(S, P, [], DAY, salt=salt)]
        assert len({i.skill_id for i in items}) == 5


def test_unused_versions_come_first():
    used = run(*[(x, "clean") for x in SQL["medium"] + SQL["easy"]], source=None)
    items = [i for i in build_session(S, P, used, DAY) if BY_ID[i.problem_id].track == "sql" and i.kind == "ramp"]
    assert items and all(i.variant_id for i in items if BY_ID[i.problem_id].difficulty != "hard")


def test_path_steps_and_concepts_are_never_picked_but_steps_come_back_for_review():
    path_only = {pid for s in S if s.path_only for pid in s.problem_ids}
    for salt in range(10):
        items = build_session(S, P, run(*climb(4)), DAY, salt=salt)
        assert not {i.problem_id for i in items} & path_only
        assert all(BY_ID[i.problem_id].track != "concept" for i in items)
    items = build_session(S, P, [att("sql-037", 0, source=None, clean=False, hints=2)], DAY)
    assert (items[0].kind, items[0].problem_id) == ("review", "sql-037")


def test_concept_reviews_stay_out_of_the_session():
    late = [plain_att("concept-001", clean=False, solved=False)]
    assert all(i.kind == "ramp" for i in build_session(S, P, late, date(2026, 12, 20)))


def test_a_full_bank_still_gives_a_session():
    everything = [att(p.id, n, variant=v) for n, (p, v) in enumerate(
        (p, v) for p in P if p.track in ("sql", "python") for v in (None, *(x.id for x in p.variants)))]
    assert len(build_session(S, P, everything, DAY)) == 5
