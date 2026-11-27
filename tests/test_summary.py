from __future__ import annotations

from datetime import datetime

from tests.test_skills import BY_ID, DAY, P, S, att
from tutor.skills import build_today
from tutor.summary import summarize_session, to_markdown

CREATED = datetime(2026, 11, 20, 8, 0)


def attempt_for(item, **kw):
    return att(item.problem_id, item.variant_id, **kw)


def test_first_session_summary():
    items = build_today(S, P, [], DAY)
    # items 1-2 clean, 3 solved with hints, 4 revealed, 5 never touched
    tries = [attempt_for(items[0]), attempt_for(items[1]),
             attempt_for(items[2], clean=False, hints=2),
             attempt_for(items[3], clean=False, revealed=True)]
    s = summarize_session(items, tries, CREATED, {}, S, P)

    assert [o.result for o in s.outcomes] == ["clean", "clean", "help", "revealed", "unsolved"]
    assert s.outcomes[2].detail == "2 submits, 2 hints"
    assert s.outcomes[4].detail == "not submitted"
    assert s.headline.startswith("2 of 5 clean")

    # both new skills moved from New, so both levelled up
    assert {name for name, *_ in s.level_ups} == {"Python fundamentals", "SQL joins, the basics"}
    assert all(frm == "New" for _, frm, _ in s.level_ups)

    # the two non-clean, attempted items come back for review
    assert [t for t, _ in s.reviews] == [BY_ID[items[2].problem_id].title, BY_ID[items[3].problem_id].title]
    assert {name for name, *_ in s.next_steps} == {"Python fundamentals", "SQL joins, the basics"}
    assert s.next_new_skill == "APIs and integrations (ready to start)"


def test_attempts_before_the_session_dont_count():
    items = build_today(S, P, [], DAY)
    old = att(items[0].problem_id, items[0].variant_id, day=-5)  # before CREATED
    s = summarize_session(items, [old], CREATED, {}, S, P)
    assert s.outcomes[0].result == "unsolved"


def test_latest_attempt_on_an_item_wins():
    items = build_today(S, P, [], DAY)
    first = attempt_for(items[0], clean=False, hints=1, day=0)
    retry = attempt_for(items[0], day=1)
    s = summarize_session(items, [first, retry], CREATED, {}, S, P)
    assert s.outcomes[0].result == "clean"


def test_waiting_skill_names_its_prerequisite():
    items = build_today(S, P, [], DAY)
    started = [att("py-001", clean=False, hints=1), att("sql-001", clean=False, hints=1),
               att("concept-001", clean=False, hints=1), att("sql-002", clean=False, hints=1)]
    s = summarize_session(items, started, CREATED, {}, S, P)
    # c-explaining is next in teaching order and needs sql-joins-basics at level 2
    assert s.next_new_skill == "Explaining SQL to a client (unlocks once SQL joins, the basics reaches level 2)"


def test_markdown():
    items = build_today(S, P, [], DAY)
    s = summarize_session(items, [attempt_for(items[0])], CREATED, {}, S, P)
    md = to_markdown(s, DAY)
    assert md.startswith(f"# Today's session ({DAY.isoformat()}): 1 of 5 clean · 1 level-up")
    assert "| Item | Skill | Result | Time |" in md and "✅ Clean" in md and "**Next new skill:**" in md


def test_when():
    from datetime import date
    from tutor.summary import when
    d = date(2026, 11, 26)
    assert (when(d, d), when(date(2026, 11, 27), d), when(date(2026, 12, 3), d)) == ("today", "tomorrow", "Dec 3")
