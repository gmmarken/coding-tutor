from __future__ import annotations

from datetime import datetime

from tests.test_skills import BY_ID, DAY, P, S, att
from tutor.ramp import build_session
from tutor.summary import summarize_session, to_markdown

CREATED = datetime(2026, 11, 20, 8, 0)


def attempt_for(item, **kw):
    return att(item.problem_id, item.variant_id, **kw)


def test_first_session_summary():
    items = build_session(S, P, [], DAY)
    # items 1-2 clean, 3 solved with hints, 4 revealed, 5 never touched
    tries = [attempt_for(items[0]), attempt_for(items[1]),
             attempt_for(items[2], clean=False, hints=2),
             attempt_for(items[3], clean=False, revealed=True)]
    s = summarize_session(items, tries, CREATED, {}, S, P)

    assert [o.result for o in s.outcomes] == ["clean", "clean", "help", "revealed", "unsolved"]
    assert s.outcomes[2].detail == "2 submits, 2 hints"
    assert s.outcomes[4].detail == "not submitted"
    assert s.headline.startswith("2 of 5 clean")

    # solving anything in a new skill takes it from New to Learning
    assert {name for name, *_ in s.level_ups} == {o.skill_name for o in s.outcomes[:3]} | {s.outcomes[3].skill_name}
    assert all(frm == "New" for _, frm, _ in s.level_ups)

    # the two non-clean, attempted items come back for review
    assert [t for t, _ in s.reviews] == [BY_ID[items[2].problem_id].title, BY_ID[items[3].problem_id].title]
    assert [(r[0], r[1], r[3]) for r in s.ramp] == [("SQL", "Level 1 of 5 · Warm-up", ""), ("Python", "Level 1 of 5 · Warm-up", "")]


def test_attempts_before_the_session_dont_count():
    items = build_session(S, P, [], DAY)
    old = att(items[0].problem_id, items[0].variant_id, day=-5)  # before CREATED
    s = summarize_session(items, [old], CREATED, {}, S, P)
    assert s.outcomes[0].result == "unsolved"


def test_latest_attempt_on_an_item_wins():
    items = build_session(S, P, [], DAY)
    first = attempt_for(items[0], clean=False, hints=1, day=0)
    retry = attempt_for(items[0], day=1)
    s = summarize_session(items, [first, retry], CREATED, {}, S, P)
    assert s.outcomes[0].result == "clean"


def test_ramp_moves_are_reported():
    items = build_session(S, P, [], DAY)
    s = summarize_session(items, [], CREATED, {}, S, P, {"sql": 2, "python": 1})
    assert [r[3] for r in s.ramp] == ["down", ""]


def test_markdown():
    items = build_session(S, P, [], DAY)
    s = summarize_session(items, [attempt_for(items[0])], CREATED, {}, S, P)
    md = to_markdown(s, DAY)
    assert md.startswith(f"# Mixed session ({DAY.isoformat()}): 1 of 5 clean · 1 level-up")
    assert "| Item | Skill | Result | Time |" in md and "✅ Clean" in md and "**Ramp:**" in md


def test_when():
    from datetime import date
    from tutor.summary import when
    d = date(2026, 11, 26)
    assert (when(d, d), when(date(2026, 11, 27), d), when(date(2026, 12, 3), d)) == ("today", "tomorrow", "Dec 3")
