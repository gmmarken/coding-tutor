"""The "I'm stuck" coach, with a fake client: no network, no key, no cost."""
from __future__ import annotations

import anthropic
import duckdb
import pytest

from tests.test_ai_hints import FakeClient, P, _error
from tutor import coach
from tutor.attempts import AttemptLog, RuleError
from tutor.course import attempt_passes, course_lesson_ids
from tutor.drill import is_clean, reasons
from tutor.lessons import load_lessons
from tutor.skills import load_skills

LESSONS = load_lessons({s.id for s in load_skills(list(P.values()))} | set(course_lesson_ids()))
GOOD = "A row that isn't in the second table still has a place in the first. What would its columns hold?"


def ask(text="I don't know how to start", thread=(), client=None, pid="sql-045", **kw):
    p = P[pid]
    ctx = coach.problem_context(p, p.prompt, p.tables, p.function, "Keep all customers", "SELECT 1", "Expected 44 rows")
    return coach.reply(list(thread), text, kind=p.track, context=ctx, use_ai=True, secrets=coach.answers(p),
                       client=client or FakeClient(text=GOOD), **kw)


# --- what the model sees ------------------------------------------------------------------

def test_the_request_never_contains_an_answer():
    for p in P.values():
        if p.track == "concept":
            continue
        ctx = coach.problem_context(p, p.prompt, p.tables, p.function, "", "", None)
        for secret in coach.answers(p):
            assert secret not in ctx, p.id
        assert not any(h in ctx for h in p.hints if len(h) > 40), p.id


def test_lesson_context_leaves_out_the_self_check_answers():
    for lesson in LESSONS.values():
        assert lesson.answers not in coach.lesson_context(lesson)


def test_request_shape_and_system_prompt():
    c = FakeClient(text=GOOD)
    assert ask(client=c) == coach.Turn("coach", GOOD, "ai")
    call = c.calls[0]
    assert call["model"] == "claude-opus-5-5" and call["system"] == coach.PROBLEM_SYSTEM
    assert "Never write code" in call["system"] and "one follow-up question" in call["system"]
    sent = call["messages"][-1]["content"]
    assert "Expected 44 rows" in sent and "SELECT 1" in sent and sent.endswith("Their message: I don't know how to start")


def test_a_conversation_is_replayed_without_hand_written_turns():
    thread = [coach.Turn("you", "one"), coach.Turn("coach", GOOD, "ai"),
              coach.Turn("you", "two"), coach.Turn("coach", "Ask yourself", "hand-written", "held back")]
    c = FakeClient(text="It would be unknown. Which word tests for that?")
    ask("three", thread, c)
    sent = c.calls[0]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[0]["content"] == "one" and sent[1]["content"] == GOOD and sent[2]["content"].endswith("three")


def test_lessons_use_their_own_rules():
    lesson = LESSONS["f-sql-nulls"]
    c = FakeClient(text=GOOD)
    coach.reply([], "why?", kind="lesson", context=coach.lesson_context(lesson), use_ai=True, client=c)
    assert c.calls[0]["system"] == coach.LESSON_SYSTEM and "missing values" in c.calls[0]["messages"][0]["content"]


# --- what gets held back --------------------------------------------------------------------

@pytest.mark.parametrize("text, why", [
    ("Try ```sql\nSELECT 1```", "code block"),
    ("Write SELECT c.customer_id FROM customers now.", "query"),
    ("You want select customer_id from customers and a filter.", "code"),
    ("Put WHERE d.status = 'live' at the end.", "code"),
    ("Add HAVING COUNT(*) >= 2 to it.", "code"),
    ("Then AND t.ticket_id IS NULL finishes it.", "code"),
    ("Set totals[key] = totals.get(key, 0) + n each time.", "code"),
    ("Start with result = [] before it.", "code"),
    ("Use [t for t in tickets] there.", "code"),
    ("Begin with def over_limit(seats, limit): then loop.", "code"),
    ("Your query is correct. What else?", "judges"),
    ("Your query is now almost right. What else?", "judges"),
    ("That answer looks good, so what next?", "judges"),
    ("Your code isn't right yet. Why?", "judges"),
    ("That would pass. Want to submit?", "judges"),
    ("You've got it right! Next?", "judges"),
    ("x " * 600, "too long"),
])
def test_code_and_verdicts_are_held_back(text, why):
    turn = ask(client=FakeClient(text=text))
    assert turn.source == "hand-written" and turn.text.startswith("Ask yourself") and why in turn.note
    assert text.strip() not in turn.text


@pytest.mark.parametrize("text", [
    GOOD,
    "That's right: NULL means unknown, so a comparison with it is unknown too. Which rows does that drop?",
    "A LEFT JOIN keeps every row of the first table, and COUNT(column) skips missing values. Which column is never missing?",
    "Think about HAVING: it looks at a whole group. Is your second condition about one row or about the pile?",
    "Remember that = NULL never matches. What would you use to ask about a gap?",
    "Your approach keeps the customers with a match. What happens to the others?",
    "Imagine a list of fruit and a count for each. What do you need to remember as you go through it?",
    "Is the order of the rows part of what's asked? Press Submit to have it graded, and tell me what you expect.",
])
def test_ordinary_coaching_is_allowed(text):
    assert ask(client=FakeClient(text=text)).source == "ai"


def test_an_answer_in_pieces_is_held_back():
    ref = P["sql-045"].reference
    first = "Think of deployments AS d"      # the reference: deployments AS d ON d.customer_id = ...
    assert coach.held_back(first, [], (ref,)) is None
    assert coach.held_back("ON d.customer_id, what is it?", [], (ref,)) is None
    assert coach.held_back("ON d.customer_id, what is it?", [first], (ref,)) == "repeats part of the answer"


def test_every_version_of_the_answer_is_checked():
    p = P["py-024"]
    assert p.solution in coach.answers(p) and p.variants[0].solution in coach.answers(p)
    assert coach.held_back("sorted(set(trained) & set(certified)) maybe?", [], coach.answers(p))


# --- falling back -------------------------------------------------------------------------

@pytest.mark.parametrize("client, why", [
    (FakeClient(stop="refusal"), "stopped early"),
    (FakeClient(error=_error(anthropic.RateLimitError)), "rate limited"),
    (FakeClient(error=_error(anthropic.APIConnectionError)), "couldn't reach"),
    (FakeClient(text=""), "no text"),
])
def test_api_problems_give_the_hand_written_questions(client, why):
    turn = ask(client=client)
    assert turn.source == "hand-written" and why in turn.note


def test_ai_off_makes_no_call():
    c = FakeClient()
    turn = coach.reply([], "x", kind="sql", context="", use_ai=False, starter="start", client=c)
    assert turn.source == "hand-written" and turn.note is None and "Which table has one row" in turn.text and not c.calls


def test_offline_questions_exist_for_every_button_and_never_hold_code():
    for kind, starters in (("sql", coach.PROBLEM_STARTERS), ("python", coach.PROBLEM_STARTERS),
                           ("lesson", coach.LESSON_STARTERS)):
        seen = {coach.offline(kind, sid) for sid in starters}
        assert len(seen) == len(starters)
        assert all("```" not in t and not any(p.search(t) for p in coach._FRAGMENTS) for t in seen)
    assert "Expected 44 rows" in coach.offline("sql", "wrong", "Expected 44 rows")
    assert "Too many" in coach.offline("sql", None, "Expected 44 rows")   # typed, after a wrong submit


def test_the_conversation_has_a_limit():
    thread = [coach.Turn("you", "q"), coach.Turn("coach", GOOD, "ai")] * coach.MAX_AI_REPLIES
    c = FakeClient(text=GOOD)
    turn = ask(thread=thread, client=c)
    assert turn.source == "hand-written" and "replies here" in turn.note and not c.calls


def test_long_messages_are_cut():
    c = FakeClient(text=GOOD)
    ask("z" * 9000, client=c)
    assert c.calls[0]["messages"][-1]["content"].count("z") <= coach.MAX_MESSAGE_CHARS + 50


# --- it counts as help ------------------------------------------------------------------------

def solved(log, help_first=False, help_after=False):
    aid = log.start(P["sql-045"])
    if help_first:
        log.coach(aid)
    log.explain(aid, "keep every customer and count the live deployments of each")

    class G:
        correct, summary, elapsed_ms = True, "ok", 1.0
    a = log.submit(aid, "SELECT 1", G)
    if help_after:
        log.coach(aid)
        a = log.get(aid)
    return a


def test_coach_help_is_not_clean_and_does_not_pass_an_independent_step(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    a = solved(log, help_first=True)
    assert a.coach_replies == 1 and a.helped and not is_clean(a) and "coach help" in reasons(a)
    assert attempt_passes("check", a) and attempt_passes("guided", a) and not attempt_passes("independent", a)


def test_talking_after_solving_is_free(tmp_path):
    a = solved(AttemptLog(tmp_path / "a.duckdb"), help_after=True)
    assert a.coach_replies == 0 and is_clean(a) and attempt_passes("independent", a)


def test_hints_still_need_an_approach_first(tmp_path):
    log = AttemptLog(tmp_path / "a.duckdb")
    aid = log.start(P["sql-045"])
    log.coach(aid)                          # the coach can explain the question...
    with pytest.raises(RuleError):
        log.hint(aid)                       # ...but hints and submits still wait


def test_a_version_3_log_is_upgraded_and_kept(tmp_path):
    path = tmp_path / "old.duckdb"
    log = AttemptLog(path)
    log.start(P["sql-045"], untimed=True)
    con = duckdb.connect(str(path))
    con.execute("ALTER TABLE attempts DROP COLUMN coach_replies")
    con.close()
    log = AttemptLog(path)
    a = log.history()[0]
    assert (a.problem_id, a.untimed, a.coach_replies) == ("sql-045", True, 0)
    log.coach(a.attempt_id)
    assert log.get(a.attempt_id).coach_replies == 1
