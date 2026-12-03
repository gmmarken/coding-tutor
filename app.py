"""The practice loop.

    .venv/bin/streamlit run app.py

The Path is the front door: one Continue button takes you through Foundation, Execution and
Test (tutor/course.py). A problem works the same everywhere: start, explain your approach (the
editor stays locked until you do), write SQL or Python, run it as often as you like, submit
for grading, take hints if you need them, and reveal the answer only after a submit. Every
attempt is logged.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import streamlit as st

from tutor import ai_hints, coach, datagen, mock, paths, progress
from tutor.attempts import MIN_EXPLAIN_WORDS, AttemptLog, RuleError
from tutor.course import (STAGE_NAMES, STAGES, CourseError, Step, attempt_passes, course_state,
                          course_lesson_ids, load_course, next_in_unit, pick_version)
from tutor.concepts import grade_concept, needed, record
from tutor.drill import DrillItem, build_queue, due_now
from tutor.grader import grade_problem
from tutor.problems import HINT_LEVELS, Problem, ProblemError, load_problems, target_seconds
from tutor.pyrunner import example_cases, grade_python, run_examples, show
from tutor.ramp import LEVELS, TRACK_NAMES, build_session, ramp_states, target_at
from tutor.sandbox import run_query
from tutor.skills import SkillError, load_skills, skill_states
from tutor.lessons import LessonError, load_lessons
from tutor.summary import RESULT_TEXT, summarize_session, to_markdown, when

TRACKS = {"sql": "SQL", "python": "Python", "concept": "Concepts"}
STAGE_INFO = {
    "foundation": "One idea at a time: a short lesson, then a check on it. No timer.",
    "execution": "Harder topics: a lesson, a guided problem, then problems on your own. Two projects put them together.",
    "test": "Practice only: mixed SQL and Python that gets harder as you do, timed mock rounds and capstones.",
}
KIND_LABEL = {"lesson": "Lesson", "check": "Check", "guided": "Guided problem",
              "independent": "On your own", "project": "Project step", "capstone": "Capstone step"}
STATUS_ICON = {"passed": "✅", "skipped": "⏭️", "current": "▶️", "locked": "🔒"}

st.set_page_config(page_title="Coding tutor", page_icon="🧮", layout="wide")
st.markdown("""<style>
[class*="st-key-sql_"] textarea, [class*="st-key-code_"] textarea { font-family: ui-monospace, Menlo, monospace; font-size: 14px; }
</style>""", unsafe_allow_html=True)


def clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def frame(columns, rows) -> pd.DataFrame:
    """A DataFrame that tolerates repeated column names (SELECT 1, 1)."""
    seen: dict[str, int] = {}
    names = []
    for c in columns:
        seen[c] = seen.get(c, 0) + 1
        names.append(c if seen[c] == 1 else f"{c} ({seen[c]})")
    return pd.DataFrame(list(rows), columns=names)


def sticky(widget, label: str, options: list, name: str, **kwargs):
    """A radio/selectbox that keeps its choice when its labels change.

    Streamlit folds the displayed labels into a widget's identity, so a label that changes
    (a status icon, a due count) makes it a new widget that falls back to its first option.
    Remembering the choice and passing it back as the starting index keeps it put.
    """
    chosen = st.session_state.setdefault("sticky", {})
    moved = st.session_state.setdefault("moved", {}).pop(name, None)
    if moved in options:
        # Moved by a button: set the widget itself, or the browser keeps showing the old choice.
        # (A widget can't have both a set value and a starting index.)
        chosen[name] = st.session_state[name] = moved
        value = widget(label, options, key=name, **kwargs)
        chosen[name] = value
        return value
    saved = chosen.get(name)
    index = options.index(saved) if saved in options else 0
    value = widget(label, options, index=index, key=name, **kwargs)
    chosen[name] = value
    return value


def state() -> dict:
    """Per-browser-session state: the open attempt per problem, and the last output per attempt."""
    st.session_state.setdefault("open_attempts", {})
    st.session_state.setdefault("outputs", {})
    st.session_state.setdefault("hint_texts", {})
    st.session_state.setdefault("coach_threads", {})  # thread id -> [coach.Turn]
    return st.session_state


# --- setup ---------------------------------------------------------------------------
try:
    problems = [p for p in load_problems() if p.track in TRACKS]
    skills = load_skills(problems)
    lessons = load_lessons({k.id for k in skills} | set(course_lesson_ids()))
    units = load_course(problems, set(lessons))
except (ProblemError, SkillError, LessonError, CourseError) as exc:
    st.error(f"A problem, skill, lesson or path file is broken, so the app can't start:\n\n{exc}")
    st.stop()

if not paths.PRACTICE_DB.exists():
    st.warning("There's no practice data yet.")
    if st.button("Build the practice data", key="build"):
        datagen.build(paths.PRACTICE_DB)
        st.rerun()
    st.stop()

log = AttemptLog(paths.ATTEMPTS_DB)
s = state()


# --- sidebar: pick a problem -----------------------------------------------------------
history = log.history()
by_id = {p.id: p for p in problems}
solved_ids = {a.problem_id for a in history if a.solved}
queue = build_queue(problems, history)
due = due_now(queue, date.today())
# Starting a drill attempt changes the history, so its item may stop being due. Keep the
# item you started pinned on the page until you move on with New attempt.
pinned: DrillItem | None = s.get("drill_pinned")
if pinned and pinned.version_id not in s.open_attempts:
    pinned = s["drill_pinned"] = None
if pinned:
    due = [pinned, *(i for i in due if i.problem_id != pinned.problem_id)]
queued_ids = {i.problem_id for i in queue}

MODES = {"path": "Path", "practice": "Practice", "lessons": "Library", "progress": "Progress"}
PRACTICE = {"today": "Mixed session", "drill": f"Review queue ({len(due)} due)", "mock": "Mock round", "all": "Any problem"}
skill_now = {k.skill.id: k for k in skill_states(skills, problems, history)}
skill_of = {pid: k for k in skills for pid in k.problem_ids}
lessons_read = log.lessons_read()
course = course_state(units, history, lessons_read, log.skipped_units())
stage_now = course.current_stage
# The Test stage is SQL and Python only (concepts are an optional track).
mix_problems = [p for p in problems if p.track != "concept"]
mix_skills = [k for k in skills if k.track != "concept"]
ramp = ramp_states(mix_problems, history)
running_mock = log.running_mock()


def show_lesson(lesson) -> None:
    st.markdown(lesson.body)
    with st.expander("Answers to the self-check"):
        st.markdown(lesson.answers)


def ai_toggle() -> bool:
    """The sidebar switch for AI help. Remembered here, because Streamlit forgets a widget's
    value when a page doesn't show it."""
    have_creds = ai_hints.credentials_present()
    on = st.toggle("AI help", value=have_creds and s.get("ai_wanted", True), key="ai_hints",
                   disabled=not have_creds,
                   help="Claude writes the nudge and concept hints, and answers when you're stuck. It never "
                        "sees the answer, writes your code or grades you. The skeleton hint stays hand-written.")
    if have_creds:
        s["ai_wanted"] = on
    else:
        st.caption("Off: no Anthropic key found. Add your own key to the macOS Keychain (docs/guide.md, "
                   "'AI help: bring your own key'), then restart with start-tutor.command. "
                   "Hand-written hints and questions are used meanwhile.")
    return on


def coach_panel(thread_id: str, kind: str, starters: dict[str, str], ai_on: bool, caption: str,
                ask, on_ai_reply=None) -> None:
    """The "I'm stuck" panel. ask(thread, text, starter) returns the coach's turn."""
    thread: list[coach.Turn] = s.coach_threads.setdefault(thread_id, [])
    if not (thread or s.get(f"stuck_{thread_id}")):
        if st.button("🙋 I'm stuck", key="stuck"):
            s[f"stuck_{thread_id}"] = True
            st.rerun()
        return
    with st.container(border=True):
        st.markdown("**🙋 I'm stuck**")
        st.caption(caption)
        for t in thread:
            with st.chat_message("user" if t.role == "you" else "assistant"):
                st.markdown(t.text)
                if t.note:
                    st.caption(f"AI reply not used: {t.note}. Here are some questions to ask yourself instead.")
        said = starter = None
        cols = st.columns(2)  # two to a row, so the labels fit
        for i, (sid, label) in enumerate(starters.items()):
            if cols[i % 2].button(label, key=f"starter_{sid}", width="stretch"):
                said, starter = label, sid
        typed = st.chat_input("Say where you're stuck, or answer the coach" if ai_on else
                              "Pick one above. Typing needs AI help.", key="coach_say", disabled=not ai_on,
                              max_chars=coach.MAX_MESSAGE_CHARS)
        said = typed or said
        if said and said.strip():
            with st.spinner("Thinking..." if ai_on else "Loading..."):
                answer_turn = ask(thread, said, None if typed else starter)
            if answer_turn.source == "ai" and on_ai_reply:
                on_ai_reply()
            thread += [coach.Turn("you", said), answer_turn]
            st.rerun()


def lesson_coach(lesson, track: str, ai_on: bool) -> None:
    """The coach for a lesson, on the lesson's own page. Spoken concepts have no AI help."""
    if track == "concept":
        return
    unit = next((u for u in units if u.lesson == lesson.skill_id), None)
    pids = [x.ref for x in unit.problem_steps] if unit else [p for k in skills if k.id == lesson.skill_id
                                                             for p in k.problem_ids]
    unfinished = [a for pid in pids for vid in (pid, *(v.id for v in by_id[pid].variants))
                  if vid in s.open_attempts for a in [log.get(s.open_attempts[vid])]
                  if not (a.solved or a.revealed)]

    def count() -> None:
        for a in unfinished:
            log.coach(a.attempt_id)
    coach_panel(
        f"lesson:{lesson.skill_id}", "lesson", coach.LESSON_STARTERS, ai_on,
        ("You have an unfinished problem on this lesson, so an AI reply here counts as help on it."
         if unfinished else "Ask about the lesson. This doesn't count as help on any problem."),
        lambda thread, text, starter: coach.reply(
            thread, text, kind="lesson", context=coach.lesson_context(lesson), use_ai=ai_on, starter=starter,
            secrets=tuple(x for pid in pids for x in coach.answers(by_id[pid]))),
        on_ai_reply=count if unfinished else None)


def show_lessons() -> None:
    with st.sidebar:
        # Path order first, then the lessons that aren't on the path.
        ids = list(dict.fromkeys([*(u.lesson for u in units if u.lesson), *lessons]))
        sid = sticky(st.selectbox, "Lesson", ids, "lesson_pick",
                     format_func=lambda i: f"{'✅' if i in lessons_read else '◻️'} {lessons[i].title}")
        st.caption(f"{len(lessons_read & set(ids))} of {len(ids)} read")
        st.divider()
        ai_on = ai_toggle()
    lesson = lessons[sid]
    st.title(lesson.title)
    track, name = next(((u.track, f"{STAGE_NAMES[u.stage]} · {u.name}") for u in units if u.lesson == sid),
                       None) or next((k.track, k.name) for k in skills if k.id == sid)
    st.caption(f"{lesson.minutes} min read · {TRACKS[track]} · {name}")
    show_lesson(lesson)
    if sid not in lessons_read and st.button("Mark as read", key="mark_read"):
        log.mark_lesson_read(sid)
        st.rerun()
    lesson_coach(lesson, track, ai_on)


learning_problems = {pid for k in skill_now.values()
                     if k.passed == 0 and not k.skill.path_only for pid in k.skill.problem_ids}


def order_label(by_version: dict, v: str) -> str:
    """A session item's label before it's done: no title, so it doesn't give the technique away."""
    p = by_id[by_version[v].problem_id]
    return f"{list(by_version).index(v) + 1}. {TRACKS[p.track]} · {p.difficulty}"


def new_session(salt: int) -> dict:
    """Today's mixed session, fixed once built so it doesn't change as you solve."""
    return {"date": date.today(), "salt": salt, "created": datetime.now(),
            "items": build_session(mix_skills, mix_problems, history, date.today(), salt=salt),
            "start_ramp": {t: x.level.number for t, x in ramp.items()},
            "start_levels": {k: v.level for k, v in skill_now.items()}}


def move(name: str, value) -> None:
    """Change a sticky() widget's choice from code, on the next run."""
    st.session_state.setdefault("moved", {})[name] = value


def reset_session_choice() -> None:
    st.session_state.setdefault("sticky", {}).pop("today_item", None)
    st.session_state.pop("today_item", None)


def go_to(mode_id: str, practice: str | None = None) -> None:
    """Switch the sidebar to another mode on the next run."""
    for name, value in (("mode", mode_id), ("practice", practice)):
        if value:
            move(name, value)


def step_title(step: Step) -> str:
    return lessons[step.ref].title if step.kind == "lesson" else by_id[step.ref].title


def open_step(step: Step | None) -> None:
    """Open a path step (None = the path's home page). The version is fixed when it opens, so
    it doesn't change under you when you solve it."""
    if step is None:
        s["path_open"] = None
        return
    version = None
    if step.kind != "lesson":
        tries = log.history(step.ref)
        version = pick_version(by_id[step.ref], tries)
        # Coming round to a version whose last try is already used up starts it afresh.
        old = s.open_attempts.get(version or step.ref)
        if any(a.attempt_id == old and (a.solved or a.revealed) for a in tries):
            del s.open_attempts[version or step.ref]
    s["path_open"] = {"key": step.key, "variant": version}


def unit_row(u) -> None:
    """One unit on the home page, with its steps and what you can do with it."""
    n, total = len(u.done), len(u.unit.steps)
    label = (f"{STATUS_ICON[u.status]} {u.unit.name}"
             + ("" if u.unit.name.startswith(("SQL", "Python", "pandas")) else f" · {TRACKS.get(u.unit.track, 'SQL and Python')}")
             + (" · skipped" if u.status == "skipped" else f" · {n} of {total}" if n and not u.passed else ""))
    with st.expander(label, expanded=False):
        if u.unit.brief:
            st.markdown(u.unit.brief)
        for x in u.unit.steps:
            icon = "✅" if x.key in u.done else "◻️"
            st.markdown(f"{icon} {KIND_LABEL[x.kind]}: {step_title(x)}")
        if u.status == "locked":
            st.caption("Opens in the Test stage." if u.unit.stage == "test" else
                       "Opens when the units before it are passed or skipped.")
            return
        c1, c2 = st.columns(2)
        if u.status == "passed":
            if c1.button("Review this unit", key=f"open_{u.unit.id}"):
                open_step(u.unit.steps[0])
                st.rerun()
        elif c1.button("Open", key=f"open_{u.unit.id}"):
            open_step(next_in_unit(u))
            st.rerun()
        if u.status == "skipped":
            if c2.button("Undo skip", key=f"unskip_{u.unit.id}"):
                log.unskip_units([u.unit.id])
                st.rerun()
        elif u.status == "current" and u.unit.stage != "test" and c2.button("Skip this unit", key=f"skip_{u.unit.id}"):
            log.skip_units([u.unit.id])
            st.rerun()


def ramp_help() -> str:
    return ("Levels: " + ", ".join(f"{x.number} {x.name} ({' and '.join(reversed(x.pool))})" for x in LEVELS)
            + ". Three clean solves in your last four tries at the level's hardest difficulty move you up. "
              "Two misses in a row move you down. Only the mixed session and mocks count.")


def show_test_stage() -> None:
    st.divider()
    st.subheader(STAGE_NAMES["test"])
    st.caption(STAGE_INFO["test"] + ("" if stage_now == "test" else
                                     " 🔒 Opens when Foundation and Execution are passed or skipped."))
    if stage_now == "test":
        for c, (tk, x) in zip(st.columns(len(ramp)), ramp.items()):
            c.metric(TRACK_NAMES[tk], f"Level {x.level.number} of {len(LEVELS)}", help=ramp_help())
            c.progress((x.level.number - 1) / (len(LEVELS) - 1))
            c.caption(f"{x.level.name} · {x.next_step}")
        if st.button("Go to mock rounds", key="go_mock"):
            go_to("practice", "mock")
            st.rerun()
    for u in course.stage("test"):
        unit_row(u)


def show_path_home() -> None:
    st.title("Your path")
    step = course.next_step
    if step is None:
        st.markdown(f"**You're in the Test stage.** {STAGE_INFO['test']}")
        if st.button("Continue: start a mixed session", key="continue", type="primary"):
            go_to("practice", "today")
            st.rerun()
        if due:
            st.caption(f"{len(due)} problem(s) are due for review. The mixed session starts with them.")
    else:
        unit = course.unit(step.unit_id).unit
        begun = any(u.done for u in course.units)
        st.markdown(f"**{STAGE_NAMES[stage_now]}** · {unit.name} · next: "
                    f"{KIND_LABEL[step.kind].lower()}, *{step_title(step)}*")
        if st.button("Continue" if begun else "Start here", key="continue", type="primary"):
            open_step(step)
            st.rerun()

    if stage_now == "test":      # what you can do now goes first
        show_test_stage()
    for name in STAGES:
        group = course.stage(name)
        passed = sum(u.passed for u in group)
        skipped = sum(u.skipped for u in group)
        st.divider()
        c1, c2 = st.columns([3, 1])
        c1.subheader(STAGE_NAMES[name])
        c1.caption(f"{STAGE_INFO[name]} {passed} of {len(group)} units passed"
                   + (f", {skipped} skipped." if skipped else "."))
        left_to_do = [u.unit.id for u in group if not u.complete]
        if left_to_do and name == stage_now:
            if c2.button("Skip stage", key=f"skip_stage_{name}", width="stretch",
                         help="Marks what's left as skipped, not passed. You can undo it."):
                log.skip_units(left_to_do)
                st.rerun()
        elif skipped and c2.button("Undo skips", key=f"unskip_stage_{name}", width="stretch"):
            log.unskip_units([u.unit.id for u in group])
            st.rerun()
        for u in group:
            unit_row(u)
    if stage_now != "test":
        show_test_stage()


def show_path_lesson(step: Step, unit, ai_on: bool) -> None:
    lesson = lessons[step.ref]
    st.title(lesson.title)
    st.caption(f"{STAGE_NAMES[unit.stage]} · {unit.name} · about {lesson.minutes} min")
    show_lesson(lesson)
    already = step.ref in lessons_read
    c1, c2 = st.columns(2)
    if c1.button("I've read it: on to the problem" if not already else "Back to the problems",
                 key="lesson_done", type="primary", width="stretch"):
        log.mark_lesson_read(step.ref)
        u = course.unit(unit.id)
        open_step(next((x for x in unit.problem_steps if x.key not in u.done), None))
        st.rerun()
    if not already and c2.button("I know this: test out", key="lesson_skip", width="stretch",
                                 help="Goes straight to the problems. Passing them passes the unit."):
        open_step(unit.problem_steps[0])
        st.rerun()
    lesson_coach(lesson, unit.track, ai_on)


def show_progress() -> None:
    today = date.today()
    prog = progress.compute(problems, history, today)
    o = prog.overall
    st.title("Progress")
    st.markdown("**Path:** " + " · ".join(
        f"{STAGE_NAMES[n]} {sum(u.passed for u in course.stage(n))} of {len(course.stage(n))} passed"
        + (f" ({k} skipped)" if (k := sum(u.skipped for u in course.stage(n))) else "") for n in STAGES)
        + f" · Capstones {sum(u.passed for u in course.stage('test'))} of {len(course.stage('test'))} passed")
    if stage_now == "test" or any(a.source for a in history):
        st.markdown("**Ramp:** " + " · ".join(f"{TRACK_NAMES[k]}: {x.label}" for k, x in ramp.items()))
    st.subheader("Skills")
    st.dataframe(pd.DataFrame([{
        "Skill": k.skill.name, "Track": TRACKS[k.skill.track], "Level": k.label,
        "Progress": f"{k.level} of {k.max_level}",
        "Next": k.next_step if k.started else ("read the lesson" if k.skill.id in lessons
                                                 and k.skill.id not in lessons_read else "not started yet"),
    } for k in skill_now.values() if not k.skill.path_only]),
        hide_index=True, width="stretch")
    st.caption("Levels: New → Learning (solved one, help is fine) → one level per difficulty passed "
               "with clean solves on 2 different problems or variants.")
    if not o.attempts:
        st.info("No graded attempts yet. Submit an answer to a problem and your numbers start here.")
        return

    def pct(g, n):
        v = g.pct(n)
        return "–" if v is None else f"{v:g}%"

    c = st.columns(4)
    c[0].metric("Clean solves", pct(o, o.clean),
                help="Right on the first submit, no hints or coach help, no reveal, within the time target (5:00, or 10:00 for hard problems).")
    c[1].metric("Right on first submit", pct(o, o.first_try))
    c[2].metric("Solved in time", "–" if o.under_pct is None else f"{o.under_pct:g}%",
                help="Untimed learning steps on the path don't count here.")
    c[3].metric("Median solve time", progress.clock(o.median_seconds))
    c = st.columns(4)
    c[0].metric("Problems tried", f"{prog.problems_tried} / {prog.problems_total}")
    c[1].metric("Solved cleanly once", f"{prog.problems_clean} / {prog.problems_total}")
    c[2].metric("Streak", f"{prog.current_streak} day(s)", help=f"Longest: {prog.longest_streak}")
    c[3].metric("Drill queue", f"{prog.queue_due} due", help=f"{prog.queue_size} in the queue")
    st.caption(f"{o.attempts} graded attempt(s) over {prog.days_practiced} day(s) · "
               f"{o.hints} hint(s) used · {o.coach} coach repl{'y' if o.coach == 1 else 'ies'} · {o.reveals} answer(s) revealed")

    def table(groups, label):
        return pd.DataFrame([{label: g.name, "Attempts": g.attempts, "First submit": pct(g, g.first_try),
                              "Clean": pct(g, g.clean), "In time": "–" if g.under_pct is None else f"{g.under_pct:g}%",
                              "Median time": progress.clock(g.median_seconds), "Hints": g.hints,
                              "Reveals": g.reveals} for g in groups])

    weak = progress.weakest(prog)
    if weak:
        st.warning("Weakest topics (clean rate, 2+ attempts): "
                   + ", ".join(f"{g.name} ({pct(g, g.clean)})" for g in weak))
    st.subheader("By topic")
    st.dataframe(table(prog.by_topic, "Topic"), hide_index=True, width="stretch")
    st.subheader("By difficulty")
    st.dataframe(table(prog.by_difficulty, "Difficulty"), hide_index=True, width="stretch")

    st.subheader("Proof log")
    log_md = progress.proof_log(prog, today)
    st.download_button("Download proof log (.md)", log_md, key="download_log",
                       file_name=f"coding-tutor-log-{today.isoformat()}.md", mime="text/markdown")
    with st.expander("Preview"):
        st.markdown(log_md)


def show_examples(function: str, tests: list) -> None:
    with st.expander("Examples", expanded=True):
        for case in example_cases(tests):
            st.code(f"{function}({', '.join(show(a) for a in case['args'])})\n# -> {show(case['expected'])}",
                    language="python")
        st.caption("Submit also runs hidden tests, including edge cases.")


def show_schema(tables) -> None:
    with st.expander("Schema", expanded=True):
        for table in tables:
            st.markdown(f"**{table}**")
            st.dataframe(pd.DataFrame(datagen.TABLES[table], columns=["column", "type", "meaning"]),
                         hide_index=True, width="stretch")
            sample = run_query(f"SELECT * FROM {table} LIMIT 5", paths.PRACTICE_DB)
            if sample.ok:
                st.caption("First 5 rows")
                st.dataframe(frame(sample.columns, sample.rows), hide_index=True, width="stretch")


def show_docs(problem: Problem) -> None:
    """The documentation card for syntax a problem asks you to learn."""
    if problem.docs:
        with st.expander("📄 Docs card: read this first", expanded=True):
            st.markdown(problem.docs)
            st.caption("Your answer must use: " + ", ".join(name for name, _ in problem.requires) + ".")


def clarify_gate(a, problem: Problem, variant_id: str | None) -> bool:
    """A problem that starts with a vague request. Until you've said what you'd ask, only the
    request is shown. Returns True once you have, and shows how your questions compare."""
    ask = problem.ask_for(variant_id)
    if ask is None:
        return True
    st.markdown("**The request, as you heard it:**")
    st.info(ask)
    if a.clarify_text is None:
        st.markdown("Before any SQL, what would you ask? Write your questions the way you'd say them: "
                    "the measure, the period, who's in, the edge cases, what the answer looks like.")
        text = st.text_area("Your questions", key=f"clarify_{a.attempt_id}", height=120,
                            label_visibility="collapsed")
        if st.button("Ask them", key="clarify", type="primary"):
            try:
                log.clarify(a.attempt_id, text)
                st.rerun()
            except RuleError as exc:
                st.warning(str(exc))
        st.caption("Then you'll see what was agreed, and the questions a strong answer covers.")
        return False
    with st.expander("Your questions, and the ones a strong answer covers"):
        st.markdown(f"**You asked:** {a.clarify_text}")
        st.markdown("**A strong answer covers:**\n" + "\n".join(f"- {q}" for q in problem.clarify_questions))
        st.caption("Not graded. Notice which ones you didn't think of: next time, ask them.")
    st.markdown("**What was agreed:**")
    return True


def case_table(cases, function: str, only_failures: bool) -> None:
    rows = [{"test": c.index, "result": "✅" if c.passed else "❌",
             "call": f"{function}({', '.join(show(a) for a in c.args)})",
             "expected": show(c.expected), "got": c.error or show(c.got), "note": c.note or ""}
            for c in cases if not (only_failures and c.passed)]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def show_run(r, function: str | None) -> None:
    """What Run returned: example cases for Python (function given), rows for SQL."""
    if function:
        (st.info if r.correct else st.warning)(f"Examples: {r.summary} Not graded.")
        case_table(r.cases, function, only_failures=False)
        if r.stdout:
            st.caption("Printed output")
            st.code(r.stdout)
    elif not r.ok:
        st.error(r.error)
    else:
        st.dataframe(frame(r.columns, r.rows), hide_index=True, width="stretch")
        st.caption(f"{len(r.rows):,} row(s){' (cut off at the row cap)' if r.truncated else ''} · "
                   f"{r.elapsed_ms:g} ms · not graded")


# --- timed mock rounds --------------------------------------------------------------------
MOCK_RULES = ("One clock for the whole round. Run as often as you like and move between problems, but each "
              "problem takes **one submit**, and you only find out how you did at the end. No hints, no coach, "
              "no reveal. What you haven't submitted when the clock runs out counts as not answered. "
              "You pass with at most one problem missed.")
MOCK_RESULT = {"correct": "✅ Correct", "wrong": "❌ Wrong", "blank": "⬜ Not answered"}


@st.fragment(run_every=1)
def mock_clock(deadline: datetime) -> None:
    left = (deadline - datetime.now()).total_seconds()
    if left <= 0:
        st.rerun(scope="app")      # the round is over: show the report
    st.metric("Time left", clock(left))


def version_of(pid: str, vid: str | None):
    """The problem, and the original or variant that's being asked."""
    p = by_id[pid]
    return p, next((v for v in p.variants if v.id == vid), p)


def show_mock_round(m) -> None:
    go_to("practice", "mock")      # where you land when the round ends, even after a page refresh
    rep = mock.report(m, log.history(), datetime.now())
    with st.sidebar:
        st.caption(mock.KINDS[m.kind])
        mock_clock(m.deadline)
        # The labels never change during a round, so the choice stays put.
        pos = st.radio("Problem", list(range(len(m.items))), key=f"mock_pos_{m.mock_id}",
                       format_func=lambda i: f"{i + 1}. {TRACKS[by_id[m.items[i][0]].track]} · "
                                             f"{by_id[m.items[i][0]].difficulty}")
        which = [str(i) for i, o in enumerate(rep.outcomes, 1) if o.attempt and o.attempt.submissions]
        sent = len(which)
        st.caption(f"{sent} of {len(m.items)} submitted" + (f": problem {', '.join(which)}" if which else ""))
        all_sent = sent == len(m.items)
        sure = all_sent or st.checkbox("End early", key=f"mock_early_{m.mock_id}",
                                       help="What you haven't submitted counts as not answered.")
        if st.button("End round and see results", key="mock_end", width="stretch", disabled=not sure,
                     type="primary" if all_sent else "secondary"):
            log.end_mock(m.mock_id)
            st.rerun()
    pid, vid = m.items[pos]
    p, v = version_of(pid, vid)
    is_py = p.track == "python"
    st.title(f"Problem {pos + 1} of {len(m.items)}")
    st.caption(f"{TRACKS[p.track]} · {p.difficulty} · about {mock.MINUTES[p.difficulty]} minutes")
    a = rep.outcomes[pos].attempt
    if a is None:
        st.write("Opening the problem starts its own time too. The round's clock is already running.")
        if st.button("Open this problem", key="mock_open", type="primary"):
            log.start(p, variant_id=vid, source="mock", mock_id=m.mock_id)
            st.rerun()
        return
    if not clarify_gate(a, p, vid):
        return
    st.markdown(v.prompt)
    if is_py:
        show_examples(v.function, list(v.tests))
    else:
        show_docs(p)
        show_schema(v.tables)
    if a.submissions:
        st.success("Submitted. You'll see how you did when the round ends.")
        return
    if a.explained_at is None:
        text = st.text_area("Say your approach the way you would out loud, then start coding.",
                            key=f"explain_{a.attempt_id}", height=100)
        if st.button("Lock in my approach", key="lock"):
            try:
                log.explain(a.attempt_id, text)
                st.rerun()
            except RuleError as exc:
                st.warning(str(exc))
        return
    st.info(a.explain_text)
    kind = "code" if is_py else "sql"
    # Streamlit forgets a widget that isn't on the page, so drafts are kept here.
    drafts = s.setdefault("mock_drafts", {})
    key = f"{kind}_{a.attempt_id}"
    blank = v.starter or (f"def {v.function}():\n    ...\n" if is_py else "")
    st.session_state.setdefault(key, drafts.get(a.attempt_id, blank))
    code = st.text_area("Python" if is_py else "SQL", key=key, height=260, label_visibility="collapsed")
    drafts[a.attempt_id] = code
    b1, b2, _ = st.columns([1, 1, 3])
    if b1.button("Run", key="run", width="stretch"):
        s.outputs[a.attempt_id] = {"run": run_examples(p, code, vid) if is_py else run_query(code, paths.PRACTICE_DB)}
    if b2.button("Submit (once)", key="submit", type="primary", width="stretch"):
        grade = grade_python(p, code, vid) if is_py else grade_problem(p, code, vid, db_path=paths.PRACTICE_DB)
        try:
            log.submit(a.attempt_id, code, grade)
            st.rerun()
        except RuleError as exc:
            st.warning(str(exc))
    if "run" in s.outputs.get(a.attempt_id, {}):
        show_run(s.outputs[a.attempt_id]["run"], v.function if is_py else None)


def show_mock_report(m) -> None:
    rep = mock.report(m, history, datetime.now())
    st.subheader(f"{mock.KINDS[m.kind]} · {m.started_at:%b %-d, %-I:%M %p}")
    (st.success if rep.passed else st.warning)(f"{rep.headline} (of {clock(m.limit_seconds)} allowed)")
    for i, o in enumerate(rep.outcomes, 1):
        p, v = version_of(o.problem_id, o.variant_id)
        took = f" · {clock(o.attempt.seconds_to_solve)}" if o.attempt and o.attempt.seconds_to_solve else ""
        with st.expander(f"{MOCK_RESULT[o.result]} · {i}. {p.title}{' (variant)' if o.variant_id else ''} · {p.difficulty}{took}"):
            st.markdown(v.prompt)
            lang = "python" if p.track == "python" else "sql"
            if o.attempt and o.attempt.submissions:
                st.markdown(f"**Your approach:** {o.attempt.explain_text}")
                said, yours = log.last_submission(o.attempt.attempt_id)
                st.markdown(f"**Your answer:** {said}")
                st.code(yours, language=lang)
            st.markdown("**Reference answer**")
            st.code(v.solution if p.track == "python" else v.reference, language=lang)
    st.caption("Anything you opened and missed is in the review queue. The round counts towards your ramp level.")


def show_mock() -> None:
    st.title("Mock round")
    for m in log.mocks():
        if m.ended_at is None:        # the clock ran out
            log.end_mock(m.mock_id)
    done = log.mocks()[::-1]
    if not done or s.get("mock_seen") == done[0].mock_id:
        st.markdown(MOCK_RULES)
        levels = {k: x.level for k, x in ramp.items()}
        for c, (kind, name) in zip(st.columns(len(mock.KINDS)), mock.KINDS.items()):
            shape = mock.difficulties(kind, levels)
            c.markdown(f"**{name}**")
            c.caption(f"{len(shape)} problems · {mock.minutes(kind, levels)} minutes · "
                      + ", ".join(d for _, d in shape))
            if c.button("Start the clock", key=f"mock_{kind}", width="stretch"):
                items, limit = mock.plan(kind, mix_skills, mix_problems, history, ramp)
                try:
                    log.start_mock(kind, items, limit)
                except RuleError as exc:
                    st.warning(str(exc))
                else:
                    st.rerun()
        st.caption("How hard it is follows your ramp level in each track.")
    else:
        show_mock_report(done[0])
        if st.button("Done: plan another round", key="mock_again", type="primary"):
            s["mock_seen"] = done[0].mock_id
            st.rerun()
        return
    if done:
        st.divider()
        st.subheader("Your rounds")
        chosen = st.selectbox("Round", done, key="mock_past", label_visibility="collapsed",
                              format_func=lambda m: f"{m.started_at:%b %-d, %-I:%M %p} · {mock.KINDS[m.kind]} · "
                                                    f"{mock.report(m, history, datetime.now()).headline}")
        show_mock_report(chosen)


if running_mock:
    # Nothing else is open while the clock runs: the answers and the coach are elsewhere in the app.
    show_mock_round(running_mock)
    st.stop()

with st.sidebar:
    page = sticky(st.radio, "Mode", list(MODES), "mode", label_visibility="collapsed",
                  format_func=MODES.get)
    mode = page
    if page == "practice":
        st.divider()
        options = [k for k in PRACTICE if k not in ("today", "mock") or stage_now == "test"]
        mode = sticky(st.radio, "Practice", options, "practice", format_func=PRACTICE.get)
        if stage_now != "test":
            st.caption("The mixed session and mock rounds open in the Test stage, at the end of your path.")
    drilling = mode == "drill"
    if mode == "progress":
        st.caption("Counts graded attempts only. Nothing here leaves your laptop unless you "
                   "download the proof log.")
if mode == "progress":
    show_progress()
    st.stop()
if mode == "lessons":
    show_lessons()
    st.stop()

if mode == "mock":
    show_mock()
    st.stop()

step: Step | None = None
unit = None
if mode == "path":
    opened = s.get("path_open")
    unit, step = next(((u, x) for u in units for x in u.steps if opened and x.key == opened["key"]),
                      (None, None))
    if step is None:
        show_path_home()
        st.stop()
    with st.sidebar:
        st.divider()
        if st.button("← Back to your path", key="path_home", width="stretch"):
            open_step(None)
            st.rerun()
        st.caption(f"{STAGE_NAMES[unit.stage]} · {unit.name}")
        unit_now = course.unit(unit.id)
        for x in unit.steps:
            icon = "✅" if x.key in unit_now.done else "▶️" if x == step else "◻️"
            if st.button(f"{icon} {KIND_LABEL[x.kind]}: {step_title(x)}", key=f"step_{x.key}",
                         width="stretch", disabled=x == step):
                open_step(x)
                st.rerun()
    if step.kind == "lesson":
        with st.sidebar:
            st.divider()
            ai_on = ai_toggle()
        show_path_lesson(step, unit, ai_on)
        st.stop()

with st.sidebar:
    is_retry = drilling
    session_complete = False
    if mode == "path":
        problem, variant_id = by_id[step.ref], opened["variant"]
        is_retry = any(a.problem_id == problem.id and a.submissions for a in history)
    elif mode == "all":
        track = sticky(st.radio, "Track", list(TRACKS), "track", horizontal=True, format_func=TRACKS.get)
        listed = [p for p in problems if p.track == track]
        st.caption(f"{len(solved_ids & {p.id for p in listed})} of {len(listed)} solved at least once · "
                   "🔁 = in the drill queue")
        # Values are stable ids, and sticky() keeps the choice when a status icon changes.
        problem_id = sticky(
            st.selectbox, "Problem", [p.id for p in listed], f"problem_{track}",
            format_func=lambda pid: (f"{'🔁' if pid in queued_ids else '✅' if pid in solved_ids else '◻️'} "
                                     f"{pid} · {by_id[pid].title} ({by_id[pid].difficulty})"))
        problem: Problem = by_id[problem_id]
        variant_id = None
    elif mode == "drill":
        st.caption("Problems you didn't solve cleanly (first submit, no hints, no reveal, "
                   "in time). Each stays here until you do.")
        if not due:
            later = [f"{i.problem_id} on {i.due:%b %-d}" for i in queue]
            st.info("Nothing due right now." + (f" Coming up: {', '.join(later)}." if later else ""))
            st.stop()
        due_by_version = {i.version_id: i for i in due}
        item: DrillItem = due_by_version[sticky(
            st.selectbox, "Due now", list(due_by_version), "drill_item",
            format_func=lambda v: (f"🔁 {due_by_version[v].problem_id} · {by_id[due_by_version[v].problem_id].title} · "
                                   f"{'new variant' if due_by_version[v].kind == 'variant' else 'retry'}"))]
        st.caption(f"Last time: {', '.join(item.reasons)} · missed {item.misses}×")
        problem, variant_id = by_id[item.problem_id], item.variant_id
    else:
        sess = s.get("today_session")
        if not sess or sess["date"] != date.today():
            sess = s["today_session"] = new_session(0)
            reset_session_choice()
        items = sess["items"]
        done = {(a.problem_id, a.variant_id) for a in history
                if a.started_at >= sess["created"] and (a.solved or a.revealed)}
        is_done = lambda i: (i.problem_id, i.variant_id) in done  # noqa: E731
        n_done = sum(is_done(i) for i in items)
        st.caption(f"{n_done} of {len(items)} done · reviews, then problems at your level")
        ups = [f"{k.skill.name}: {k.label}" for sid, k in skill_now.items()
               if not k.skill.path_only and k.level > sess["start_levels"].get(sid, 0)]
        for tk, x in ramp.items():
            before = sess["start_ramp"][tk]
            if x.level.number != before:
                (st.success if x.level.number > before else st.info)(
                    f"{TRACK_NAMES[tk]} {'moves up to' if x.level.number > before else 'steps back to'} "
                    f"level {x.level.number}: {x.level.name}")
        if ups:
            st.success("Skill level up! " + " · ".join(ups))
        if not items:
            st.info("There's nothing to practise.")
            st.stop()
        session_complete = n_done == len(items)
        if session_complete:
            st.success("Session done. Your summary is on the page.")
            if st.button("Start another session", key="new_session"):
                s["today_session"] = new_session(sess["salt"] + 1)
                reset_session_choice()
                st.rerun()
        by_version = {i.version_id: i for i in items}
        today_item = by_version[sticky(
            st.selectbox, "This session", list(by_version), "today_item",
            format_func=lambda v: (f"✅ {by_id[by_version[v].problem_id].title}" if is_done(by_version[v]) else
                                   f"◻️ {order_label(by_version, v)}"))]
        st.caption(today_item.reason)
        problem, variant_id = by_id[today_item.problem_id], today_item.variant_id
        is_retry = today_item.kind == "review"

    mine = [a for a in history if a.problem_id == problem.id]
    if mine:
        solved = [a for a in mine if a.solved]
        best = min((a.seconds_to_solve for a in solved), default=None)
        st.caption(f"{len(mine)} attempt(s) · {len(solved)} solved"
                   + (f" · best {clock(best)}" if best is not None else ""))

    st.divider()
    ai_on = ai_toggle()

# --- end-of-session summary ---------------------------------------------------------------
if mode == "today" and session_complete:
    summ = summarize_session(items, history, sess["created"], sess["start_levels"], mix_skills, mix_problems,
                             sess["start_ramp"])
    st.title("Session done")
    st.subheader(summ.headline)
    st.dataframe(pd.DataFrame([{
        "Item": o.title, "Skill": o.skill_name, "Result": RESULT_TEXT[o.result], "Detail": o.detail,
        "Time": "–" if o.seconds is None else clock(o.seconds)} for o in summ.outcomes]),
        hide_index=True, width="stretch")
    for tk, lbl, nxt, moved in summ.ramp:
        (st.success if moved == "up" else st.info)(
            f"**{tk}:** " + {"up": "⬆️ ", "down": "⬇️ ", "": ""}[moved] + f"{lbl} · {nxt}")
    if summ.level_ups:
        st.success("**Skill level-ups:** " + " · ".join(f"{k}: {a} → {b}" for k, a, b in summ.level_ups))
    if summ.reviews:
        st.info("**Coming back for review:** " + " · ".join(f"{t} ({when(d, date.today())})" for t, d in summ.reviews)
                + ". Missing something today is how the drill queue knows what to bring back.")
    if summ.next_steps:
        st.markdown("**What's next**\n" + "\n".join(f"- **{k}** ({lbl}): {nxt}" for k, lbl, nxt in summ.next_steps))
    c1, c2 = st.columns(2)
    c1.download_button("Download this summary (.md)", to_markdown(summ, date.today()), key="download_summary",
                       file_name=f"session-{date.today().isoformat()}.md", mime="text/markdown", width="stretch")
    if c2.button("Start another session", key="new_session_main", type="primary", width="stretch"):
        s["today_session"] = new_session(sess["salt"] + 1)
        reset_session_choice()
        st.rerun()
    st.divider()
    st.caption("Looking back: the item picked in the sidebar is below.")

variant = next((v for v in problem.variants if v.id == variant_id), None)
prompt = variant.prompt if variant else problem.prompt
reference = variant.reference if variant else problem.reference
tables = variant.tables if variant else problem.tables
is_python = problem.track == "python"
function = (variant.function if variant else problem.function) if is_python else None
starter = variant.starter if variant else problem.starter
solution = (variant.solution if variant else problem.solution) if is_python else None
tests = list(variant.tests if variant else problem.tests) if is_python else []
is_concept = problem.track == "concept"
answer = ((variant.answer if variant else None) or problem.answer) if is_concept else None
version_id = variant_id or problem.id

skill = skill_of[problem.id]
lesson = lessons.get(skill.id)
# A Foundation check's lesson belongs to its unit on the path, not to a skill.
unit_lesson = next((lessons[u.lesson] for u in units if u.lesson and skill.path_only
                    and any(x.ref == problem.id for x in u.problem_steps)), None)
attempt_id = s.open_attempts.get(version_id)
if mode == "today" and attempt_id is not None:
    # A try started elsewhere, or in an earlier session, isn't this session's.
    earlier_try = log.get(attempt_id)
    if earlier_try.source != "mixed" or earlier_try.started_at < sess["created"]:
        attempt_id = None
target = (target_at(problem, ramp[problem.track].level) if mode == "today" and problem.track in ramp
          else target_seconds(problem.difficulty))

# In the mixed session the title and topic stay hidden until you're done: in an interview, working
# out which technique a question needs is part of the question.
finished = attempt_id is not None and (lambda a: a.solved or a.revealed)(log.get(attempt_id))
blind = mode == "today" and not finished
if blind:
    st.title(order_label(by_version, version_id))
    st.caption(f"{problem.difficulty} · " + (f"function: {function}" if is_python else f"tables: {', '.join(tables)}")
               + " · the title and topic show once you've finished it")
else:
    st.title(f"Variant: {problem.topic.split('/')[-1].replace('-', ' ')}" if variant else problem.title)
    st.caption(f"{version_id} · {problem.topic} · {problem.difficulty} · "
               + (f"function: {function}" if is_python
                  else f"spoken · pass = {needed(problem)} of {len(problem.rubric)} rubric points" if is_concept
                  else f"tables: {', '.join(tables)}"))

# The learn stage: a skill's lesson comes before its first problem (skippable).
if (lesson and skill.id not in lessons_read and not skill_now[skill.id].started
        and attempt_id is None and mode == "all"):
    st.info(f"📖 New skill: **{skill.name}**. Read this short lesson first "
            f"(about {lesson.minutes} min), then the problem.")
    st.subheader(lesson.title)
    show_lesson(lesson)
    c1, c2 = st.columns(2)
    if c1.button("I've read it: on to the problem", key="lesson_done", type="primary", width="stretch"):
        log.mark_lesson_read(skill.id)
        st.rerun()
    if c2.button("Skip, I know this", key="lesson_skip", width="stretch"):
        log.mark_lesson_read(skill.id)
        st.rerun()
    st.stop()

untimed = bool(step and step.untimed)
if step:
    st.caption({"check": "Check: solve it without revealing the answer. Hints are fine, and there's no timer.",
                "guided": "Guided: solve it without revealing the answer. Use hints as you need them; no timer.",
                "project": "Project step: solve it without revealing the answer. Hints are fine, and there's no timer.",
                "capstone": "Capstone step: solve it with no hints, no AI coach and no reveal. No timer; extra submits are fine.",
                "independent": "On your own: solve it with no hints, no AI coach and no reveal. Extra submits are fine."}[step.kind])
    if unit.lesson:
        with st.expander(f"📖 Lesson: {lessons[unit.lesson].title}"):
            show_lesson(lessons[unit.lesson])
    if unit.brief:
        st.info(f"**{unit.name}.** {unit.brief}")
        order = [x.ref for x in unit.problem_steps]
        for n, pid in enumerate(order[:order.index(problem.id)], 1):
            if earlier := log.accepted_answer(pid):
                with st.expander(f"Your answer to step {n}: {by_id[pid].title}"):
                    st.code(earlier[1], language="python" if by_id[pid].track == "python" else "sql")
                    if bool(earlier[0]) != bool(variant_id):
                        st.caption("This one answered another version of the question, so check its filters "
                                   "before you reuse it.")
elif problem.id in learning_problems and mode != "today":
    st.caption("🌱 Learning stage for this skill: hints are welcome, and solving at all is progress. "
               "Clean solves (no hints, first submit) come next and move you up a level.")
    if lesson:
        with st.expander(f"📖 Lesson: {lesson.title}"):
            show_lesson(lesson)
if unit_lesson and not step:
    with st.expander(f"📖 Lesson: {unit_lesson.title}"):
        show_lesson(unit_lesson)

if attempt_id is None:
    if untimed:
        st.write("Take the time you need. Start shows the question.")
    else:
        st.write("The prompt and the clock start together. Target: under "
                 f"{clock(target)}, including explaining your approach.")
    if st.button("Start", type="primary", key="start"):
        s.open_attempts[version_id] = log.start(problem, variant_id=variant_id, is_retry=is_retry,
                                                untimed=untimed, target=target,
                                                source="mixed" if mode == "today" else None)
        if drilling:
            s["drill_pinned"] = item
        st.rerun()
    st.stop()

attempt = log.get(attempt_id)
out = s.outputs.setdefault(attempt_id, {})


# --- clock ---------------------------------------------------------------------------
@st.fragment(run_every=1)
def show_clock(started_at: datetime, solved_seconds: float | None, target: int) -> None:
    if solved_seconds is not None:
        st.metric("Solved in", clock(solved_seconds),
                  delta="under target" if solved_seconds <= target else "over target",
                  delta_color="normal" if solved_seconds <= target else "inverse",
                  delta_arrow="off")
        return
    elapsed = (datetime.now() - started_at).total_seconds()
    over = elapsed > target
    st.metric("Time", clock(elapsed),
              delta=f"{clock(elapsed - target)} over" if over else f"{clock(target - elapsed)} left",
              delta_color="inverse" if over else "off", delta_arrow="off")


left, right = st.columns([4, 1])
with right:
    if not attempt.untimed:
        show_clock(attempt.started_at, attempt.seconds_to_solve, attempt.target_seconds)
with left:
    if not clarify_gate(attempt, problem, variant_id):
        st.stop()
    st.markdown(prompt)

if is_concept:
    st.info("Answer out loud, as you would to the interviewer, in about two minutes. "
            "The rubric appears only after you've spoken, so it can't steer your answer.")
elif is_python:
    show_examples(function, tests)
else:
    show_docs(problem)
    show_schema(tables)
    if starter:
        st.caption("The editor starts with the query to check. Run it as it is first.")


# --- 1. explain your approach -------------------------------------------------------------
st.subheader("1 · Outline your answer" if is_concept else "1 · Explain your approach")
if attempt.explained_at is None:
    text = st.text_area(
        ("Jot down the points you plan to make, in the order you'll make them." if is_concept else
         "Say it in your own words: what goes in, what you do to it, and what comes back."
         if is_python and step and step.kind == "check" else
         "Say it in your own words: which tables you need, which rows you keep, and what you return."
         if step and step.kind == "check" else
         "Say it the way you would out loud: the steps, the data structures, the edge cases."
         if is_python else
         "Say it the way you would out loud: which tables, how they join, what you filter and group on."),
        key=f"explain_{attempt_id}", height=100)
    if st.button("Lock in my approach", key="lock"):
        try:
            log.explain(attempt_id, text)
            st.rerun()
        except RuleError as exc:
            st.warning(str(exc))
    st.caption(f"The {'next step' if is_concept else 'editor'} unlocks once you've written at least "
               f"{MIN_EXPLAIN_WORDS} words.")
else:
    st.info(attempt.explain_text)


# --- 2. write and submit ------------------------------------------------------------------
st.subheader("2 · Say it out loud, then score yourself" if is_concept
             else "2 · Write your code" if is_python else "2 · Write your query")
locked = attempt.explained_at is None
spoken = bool(out.get("spoken")) or attempt.submissions > 0
if is_concept:
    code = ""
    if not spoken:
        st.write("Answer out loud now, without reading the outline word for word. Then press "
                 "**I've said it** to see the rubric.")
    else:
        st.write("Tick only the points you actually made out loud.")
        for i, point in enumerate(problem.rubric):
            st.checkbox(point, key=f"rub_{attempt_id}_{i}")
elif is_python:
    code = st.text_area("Python", value=starter or f"def {function}():\n    ...\n", key=f"code_{attempt_id}",
                        height=260, disabled=locked, label_visibility="collapsed")
else:
    code = st.text_area("SQL", value=starter or "", key=f"sql_{attempt_id}", height=220, disabled=locked,
                        placeholder="SELECT ...", label_visibility="collapsed")

b1, b2, b3, b4, b5 = st.columns(5)
if is_concept:
    run_clicked = False
    spoken_clicked = b1.button("I've said it", key="spoken", disabled=locked or spoken, width="stretch")
else:
    spoken_clicked = False
    run_clicked = b1.button("Run", key="run", disabled=locked, width="stretch")
submit_clicked = b2.button("Submit", key="submit", type="primary",
                           disabled=locked or (is_concept and not spoken), width="stretch")
hint_clicked = b3.button(f"Hint ({attempt.hints_used}/{len(HINT_LEVELS)})", key="hint",
                         disabled=locked or attempt.hints_used >= len(HINT_LEVELS),
                         width="stretch")
reveal_clicked = b4.button("Reveal answer", key="reveal",
                           disabled=attempt.submissions == 0 or attempt.revealed or attempt.solved,
                           help="Unlocks after your first submit. Once you've solved it, the reference "
                                "answer is at the bottom of the page.", width="stretch")
# On the path, a try that used help moves on to another version instead of starting this one over.
new_clicked = b5.button("New attempt", key="new", width="stretch",
                        disabled=step is not None and (attempt.helped or attempt.submissions > 0))

try:
    if run_clicked:
        out.clear()
        out["run"] = run_examples(problem, code, variant_id) if is_python else run_query(code, paths.PRACTICE_DB)
    if spoken_clicked:
        out["spoken"] = True
        st.rerun()
    if submit_clicked:
        if is_concept:
            ticked = [i for i in range(len(problem.rubric)) if s.get(f"rub_{attempt_id}_{i}")]
            grade = grade_concept(problem, ticked)
            code = record(attempt.explain_text or "", problem, grade)
        else:
            grade = (grade_python(problem, code, variant_id) if is_python
                     else grade_problem(problem, code, variant_id, db_path=paths.PRACTICE_DB))
        log.submit(attempt_id, code, grade)
        out.clear()
        out["grade"] = grade
        out["spoken"] = spoken
        st.rerun()
    if hint_clicked:
        level = log.hint(attempt_id)
        with st.spinner("Writing a hint..." if ai_on and level in ai_hints.AI_LEVELS else "Loading hint..."):
            hint = ai_hints.get_hint(
                problem, level, use_ai=ai_on and not is_concept, secret=solution if is_python else reference,
                prompt=prompt, tables=tables, function=function,
                explanation=attempt.explain_text or "", code=code,
                last_result=out["grade"].summary if "grade" in out else None)
        s.hint_texts.setdefault(attempt_id, []).append(hint)
        st.rerun()
    if reveal_clicked:
        log.reveal(attempt_id)
        st.rerun()
    if new_clicked:
        del s.open_attempts[version_id]
        st.rerun()
except RuleError as exc:
    st.warning(str(exc))


# --- output ------------------------------------------------------------------------------
shown_hints = s.hint_texts.get(attempt_id, [])
for i in range(attempt.hints_used):
    h = shown_hints[i] if i < len(shown_hints) else ai_hints.Hint(problem.hints[i], "hand-written")
    st.markdown(f"**Hint {i + 1} · {HINT_LEVELS[i]}{' · AI' if h.source == 'ai' else ''}:** {h.text}")
    if h.note:
        st.caption(f"AI hint not used: {h.note}. Showing the hand-written one.")

if not is_concept:
    coach_panel(
        f"problem:{attempt_id}", problem.track, coach.PROBLEM_STARTERS, ai_on,
        ("You've finished this one, so talking it over doesn't count as help." if attempt.solved or attempt.revealed
         else ("Until you lock in an approach, keep to what the question means. " if locked else "")
         + ("Each AI reply counts as help, like a hint."
            + (" It means passing this step takes another version." if step and step.kind in ("independent", "capstone")
               else "")
            if ai_on else "With AI help off, you get questions to ask yourself. They don't count as help.")),
        lambda thread, text, starter: coach.reply(
            thread, text, kind=problem.track, use_ai=ai_on, starter=starter, secrets=coach.answers(problem),
            last_result=out["grade"].summary if "grade" in out else None,
            context=coach.problem_context(problem, prompt, tables, function, attempt.explain_text or "", code,
                                          out["grade"].summary if "grade" in out else None)),
        on_ai_reply=lambda: log.coach(attempt_id))


if "run" in out:
    show_run(out["run"], function)

if "grade" in out and is_concept:
    g = out["grade"]
    (st.success if g.correct else st.error)(g.summary)
    if g.missing:
        st.markdown("**Not covered:**\n" + "\n".join(f"- {p}" for p in g.missing))
elif "grade" in out and is_python:
    g = out["grade"]
    (st.success if g.correct else st.error)(g.summary)
    case_table(g.cases, function, only_failures=True)
elif "grade" in out:
    g = out["grade"]
    (st.success if g.correct else st.error)(g.summary)
    for note in g.notes:
        st.caption(note)
    for label, rows, n in (("Missing from yours", g.missing, g.missing_count),
                           ("Shouldn't be there", g.extra, g.extra_count)):
        if rows:
            st.markdown(f"**{label}**" + (f" (first {len(rows)} of {n})" if n > len(rows) else ""))
            st.dataframe(frame(g.expected_columns, rows), hide_index=True, width="stretch")

if attempt.solved:
    first = "right on the first submit" if attempt.first_submit_correct else \
        f"{attempt.submissions} submits"
    st.success((f"Solved · {first} · " if attempt.untimed else
                f"Solved in {clock(attempt.seconds_to_solve)} · {first} · ")
               + f"{attempt.hints_used} hint(s){' · coach help' if attempt.coach_replies else ''}{' · answer revealed' if attempt.revealed else ''}")

if step and (attempt.solved or attempt.revealed):
    if step.key in course.unit(unit.id).done:
        unit_now = course.unit(unit.id)
        if attempt_passes(step.kind, attempt) and unit_now.passed:
            st.success(f"Unit passed: {unit.name}")
        following = next((x for x in unit.problem_steps if x.key not in unit_now.done), None)
        if st.button("Continue →", key="path_next", type="primary"):
            open_step(following or (None if unit_now.passed else step))
            st.rerun()
    else:
        st.info("You solved this one with help. Try another version without hints or the coach to pass this step."
                if attempt.solved and not attempt.revealed else
                "Seeing the answer doesn't pass this step. "
                + ("Re-read the lesson, then try another version." if unit.lesson else "Try another version."))
        c1, c2 = st.columns(2)
        if c1.button("Try another version", key="path_retry", type="primary", width="stretch"):
            open_step(step)
            st.rerun()
        if unit.lesson and c2.button("Re-read the lesson", key="path_lesson", width="stretch"):
            open_step(unit.steps[0])
            st.rerun()

if mode == "today" and (attempt.solved or attempt.revealed):
    order = [i.version_id for i in items]
    pos = order.index(version_id)
    upcoming = [v for v in order[pos + 1:] + order[:pos] if not is_done(by_version[v])]
    if upcoming and st.button("Next in this session →", key="next_item", type="primary"):
        move("today_item", upcoming[0])
        st.rerun()

if attempt.revealed or attempt.solved:
    with st.expander("Example answer" if is_concept else "Reference answer", expanded=attempt.revealed):
        if is_concept:
            st.markdown(answer)
            st.caption("One good answer. Yours doesn't need the same words, just the same points.")
        else:
            st.code(solution if is_python else reference, language="python" if is_python else "sql")
