"""The practice loop.

    .venv/bin/streamlit run app.py

Pick a problem, start the clock, explain your approach (the editor stays locked until you
do), write SQL or Python, run it as often as you like, submit for grading, take hints if
you need them, and reveal the answer only after a submit. Every attempt is logged.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import streamlit as st

from tutor import ai_hints, datagen, paths, progress
from tutor.attempts import MIN_EXPLAIN_WORDS, AttemptLog, RuleError
from tutor.concepts import grade_concept, needed, record
from tutor.drill import TARGET_SECONDS, DrillItem, build_queue, due_now
from tutor.grader import grade_problem
from tutor.problems import HINT_LEVELS, Problem, ProblemError, load_problems
from tutor.pyrunner import example_cases, grade_python, run_examples, show
from tutor.sandbox import run_query
from tutor.skills import SkillError, build_today, load_skills, skill_states
from tutor.lessons import LessonError, load_lessons
from tutor.summary import RESULT_TEXT, summarize_session, to_markdown, when

TRACKS = {"sql": "SQL", "python": "Python", "concept": "Concepts"}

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
    return st.session_state


# --- setup ---------------------------------------------------------------------------
try:
    problems = [p for p in load_problems() if p.track in TRACKS]
    skills = load_skills(problems)
    lessons = load_lessons({k.id for k in skills})
except (ProblemError, SkillError, LessonError) as exc:
    st.error(f"A problem, skill or lesson file is broken, so the app can't start:\n\n{exc}")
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

MODES = {"today": "Today", "all": "All problems", "drill": f"Drill queue ({len(due)} due)",
         "lessons": "Lessons", "progress": "Progress"}
skill_now = {k.skill.id: k for k in skill_states(skills, problems, history)}
skill_of = {pid: k for k in skills for pid in k.problem_ids}
lessons_read = log.lessons_read()


def show_lesson(lesson) -> None:
    st.markdown(lesson.body)
    with st.expander("Answers to the self-check"):
        st.markdown(lesson.answers)


def show_lessons() -> None:
    with st.sidebar:
        ids = [k.id for k in skills if k.id in lessons]
        sid = sticky(st.selectbox, "Lesson", ids, "lesson_pick",
                     format_func=lambda i: f"{'✅' if i in lessons_read else '◻️'} {lessons[i].title}")
        st.caption(f"{len(lessons_read & set(ids))} of {len(ids)} read")
    lesson = lessons[sid]
    st.title(lesson.title)
    for_skill = next(k for k in skills if k.id == sid)
    st.caption(f"{lesson.minutes} min read · {TRACKS[for_skill.track]} · {for_skill.name}")
    show_lesson(lesson)
    if sid not in lessons_read and st.button("Mark as read", key="mark_read"):
        log.mark_lesson_read(sid)
        st.rerun()
learning_problems = {pid for k in skill_now.values() if k.passed == 0 for pid in k.skill.problem_ids}


def new_session(salt: int) -> dict:
    """Today's mixed session, fixed once built so it doesn't change as you solve."""
    return {"date": date.today(), "salt": salt, "created": datetime.now(),
            "items": build_today(skills, problems, history, date.today(), salt=salt),
            "start_levels": {k: v.level for k, v in skill_now.items()}}


def reset_session_choice() -> None:
    st.session_state.setdefault("sticky", {}).pop("today_item", None)
    st.session_state.pop("today_item", None)


def show_progress() -> None:
    today = date.today()
    prog = progress.compute(problems, history, today)
    o = prog.overall
    st.title("Progress")
    st.subheader("Skills")
    st.dataframe(pd.DataFrame([{
        "Skill": k.skill.name, "Track": TRACKS[k.skill.track], "Level": k.label,
        "Progress": f"{k.level} of {k.max_level}",
        "Next": k.next_step if k.started else ("read the lesson" if k.skill.id in lessons
                                                 and k.skill.id not in lessons_read else "not started yet"),
    } for k in skill_now.values()]),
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
                help="Right on the first submit, no hints, no reveal, under 5:00.")
    c[1].metric("Right on first submit", pct(o, o.first_try))
    c[2].metric("Solved under 5:00", pct(o, o.under_target))
    c[3].metric("Median solve time", progress.clock(o.median_seconds))
    c = st.columns(4)
    c[0].metric("Problems tried", f"{prog.problems_tried} / {prog.problems_total}")
    c[1].metric("Solved cleanly once", f"{prog.problems_clean} / {prog.problems_total}")
    c[2].metric("Streak", f"{prog.current_streak} day(s)", help=f"Longest: {prog.longest_streak}")
    c[3].metric("Drill queue", f"{prog.queue_due} due", help=f"{prog.queue_size} in the queue")
    st.caption(f"{o.attempts} graded attempt(s) over {prog.days_practiced} day(s) · "
               f"{o.hints} hint(s) used · {o.reveals} answer(s) revealed")

    def table(groups, label):
        return pd.DataFrame([{label: g.name, "Attempts": g.attempts, "First submit": pct(g, g.first_try),
                              "Clean": pct(g, g.clean), "Under 5:00": pct(g, g.under_target),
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


with st.sidebar:
    mode = sticky(st.radio, "Mode", list(MODES), "mode", label_visibility="collapsed",
                  format_func=MODES.get)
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

with st.sidebar:
    is_retry = drilling
    session_complete = False
    if mode == "all":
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
                   "under 5:00). Each stays here until you do.")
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
        st.caption(f"{n_done} of {len(items)} done · reviews, your next step up and new skills, mixed")
        ups = [f"{k.skill.name}: {k.label}" for sid, k in skill_now.items()
               if k.level > sess["start_levels"].get(sid, 0)]
        if ups:
            st.success("Level up! " + " · ".join(ups))
        if not items:
            st.info("Nothing to practise right now. Every skill is maxed and nothing is due.")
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
            st.selectbox, "Today's session", list(by_version), "today_item",
            format_func=lambda v: (f"{'✅' if is_done(by_version[v]) else '◻️'} "
                                   f"{by_id[by_version[v].problem_id].title}"
                                   f"{' (variant)' if by_version[v].variant_id else ''}"))]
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
    have_creds = ai_hints.credentials_present()
    ai_on = st.toggle("AI hints", value=have_creds, key="ai_hints", disabled=not have_creds,
                      help="Claude writes the nudge and concept hints from your approach and code. "
                           "It never sees the answer or grades you. The skeleton hint stays hand-written.")
    if not have_creds:
        st.caption("Off: no Anthropic key found. Add your own key to the macOS Keychain (README, "
                   "'AI hints: bring your own key'), then restart with start-tutor.command. "
                   "Hand-written hints are used meanwhile.")

# --- end-of-session summary ---------------------------------------------------------------
if mode == "today" and session_complete:
    summ = summarize_session(items, history, sess["created"], sess["start_levels"], skills, problems)
    st.title("Session done")
    st.subheader(summ.headline)
    st.dataframe(pd.DataFrame([{
        "Item": o.title, "Skill": o.skill_name, "Result": RESULT_TEXT[o.result], "Detail": o.detail,
        "Time": "–" if o.seconds is None else clock(o.seconds)} for o in summ.outcomes]),
        hide_index=True, width="stretch")
    if summ.level_ups:
        st.success("**Level-ups:** " + " · ".join(f"{k}: {a} → {b}" for k, a, b in summ.level_ups))
    if summ.reviews:
        st.info("**Coming back for review:** " + " · ".join(f"{t} ({when(d, date.today())})" for t, d in summ.reviews)
                + ". Missing something today is how the drill queue knows what to bring back.")
    if summ.next_steps:
        st.markdown("**What's next**\n" + "\n".join(f"- **{k}** ({lbl}): {nxt}" for k, lbl, nxt in summ.next_steps))
    if summ.next_new_skill:
        st.markdown(f"**Next new skill:** {summ.next_new_skill}")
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
starter = (variant.starter if variant else problem.starter) if is_python else None
solution = (variant.solution if variant else problem.solution) if is_python else None
tests = list(variant.tests if variant else problem.tests) if is_python else []
is_concept = problem.track == "concept"
answer = ((variant.answer if variant else None) or problem.answer) if is_concept else None
version_id = variant_id or problem.id

st.title(f"Variant: {problem.topic.split('/')[-1].replace('-', ' ')}" if variant else problem.title)
st.caption(f"{version_id} · {problem.topic} · {problem.difficulty} · "
           + (f"function: {function}" if is_python
              else f"spoken · pass = {needed(problem)} of {len(problem.rubric)} rubric points" if is_concept
              else f"tables: {', '.join(tables)}"))

skill = skill_of[problem.id]
lesson = lessons.get(skill.id)
attempt_id = s.open_attempts.get(version_id)

# The learn stage: a skill's lesson comes before its first problem (skippable).
if (lesson and skill.id not in lessons_read and not skill_now[skill.id].started
        and attempt_id is None and mode in ("today", "all")):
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

if problem.id in learning_problems:
    st.caption("🌱 Learning stage for this skill: hints are welcome, and solving at all is progress. "
               "Clean solves (no hints, first submit) come next and move you up a level.")
    if lesson:
        with st.expander(f"📖 Lesson: {lesson.title}"):
            show_lesson(lesson)

if attempt_id is None:
    st.write("The prompt and the clock start together. Target: under "
             f"{clock(TARGET_SECONDS)}, including explaining your approach.")
    if st.button("Start", type="primary", key="start"):
        s.open_attempts[version_id] = log.start(problem, variant_id=variant_id, is_retry=is_retry)
        if drilling:
            s["drill_pinned"] = item
        st.rerun()
    st.stop()

attempt = log.get(attempt_id)
out = s.outputs.setdefault(attempt_id, {})


# --- clock ---------------------------------------------------------------------------
@st.fragment(run_every=1)
def show_clock(started_at: datetime, solved_seconds: float | None) -> None:
    if solved_seconds is not None:
        st.metric("Solved in", clock(solved_seconds),
                  delta="under target" if solved_seconds <= TARGET_SECONDS else "over target",
                  delta_color="normal" if solved_seconds <= TARGET_SECONDS else "inverse",
                  delta_arrow="off")
        return
    elapsed = (datetime.now() - started_at).total_seconds()
    over = elapsed > TARGET_SECONDS
    st.metric("Time", clock(elapsed),
              delta=f"{clock(elapsed - TARGET_SECONDS)} over" if over else f"{clock(TARGET_SECONDS - elapsed)} left",
              delta_color="inverse" if over else "off", delta_arrow="off")


left, right = st.columns([4, 1])
with right:
    show_clock(attempt.started_at, attempt.seconds_to_solve)
with left:
    st.markdown(prompt)

if is_concept:
    st.info("Answer out loud, as you would to the interviewer, in about two minutes. "
            "The rubric appears only after you've spoken, so it can't steer your answer.")
elif is_python:
    with st.expander("Examples", expanded=True):
        for case in example_cases(tests):
            st.code(f"{function}({', '.join(show(a) for a in case['args'])})\n# -> {show(case['expected'])}",
                    language="python")
        st.caption("Submit also runs hidden tests, including edge cases.")
else:
    with st.expander("Schema", expanded=True):
        for table in tables:
            st.markdown(f"**{table}**")
            st.dataframe(pd.DataFrame(datagen.TABLES[table], columns=["column", "type", "meaning"]),
                         hide_index=True, width="stretch")
            sample = run_query(f"SELECT * FROM {table} LIMIT 5", paths.PRACTICE_DB)
            if sample.ok:
                st.caption("First 5 rows")
                st.dataframe(frame(sample.columns, sample.rows), hide_index=True, width="stretch")


# --- 1. explain your approach -------------------------------------------------------------
st.subheader("1 · Outline your answer" if is_concept else "1 · Explain your approach")
if attempt.explained_at is None:
    text = st.text_area(
        ("Jot down the points you plan to make, in the order you'll make them." if is_concept else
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
    code = st.text_area("SQL", key=f"sql_{attempt_id}", height=220, disabled=locked,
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
                           disabled=attempt.submissions == 0 or attempt.revealed,
                           help="Unlocks after your first submit.", width="stretch")
new_clicked = b5.button("New attempt", key="new", width="stretch")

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

def case_table(cases, only_failures: bool):
    rows = [{"test": c.index, "result": "✅" if c.passed else "❌",
             "call": f"{function}({', '.join(show(a) for a in c.args)})",
             "expected": show(c.expected), "got": c.error or show(c.got), "note": c.note or ""}
            for c in cases if not (only_failures and c.passed)]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


if "run" in out and is_python:
    r = out["run"]
    (st.info if r.correct else st.warning)(f"Examples: {r.summary} Not graded.")
    case_table(r.cases, only_failures=False)
    if r.stdout:
        st.caption("Printed output")
        st.code(r.stdout)
elif "run" in out:
    r = out["run"]
    if not r.ok:
        st.error(r.error)
    else:
        st.dataframe(frame(r.columns, r.rows), hide_index=True, width="stretch")
        st.caption(f"{len(r.rows):,} row(s){' (cut off at the row cap)' if r.truncated else ''} · "
                   f"{r.elapsed_ms:g} ms · not graded")

if "grade" in out and is_concept:
    g = out["grade"]
    (st.success if g.correct else st.error)(g.summary)
    if g.missing:
        st.markdown("**Not covered:**\n" + "\n".join(f"- {p}" for p in g.missing))
elif "grade" in out and is_python:
    g = out["grade"]
    (st.success if g.correct else st.error)(g.summary)
    case_table(g.cases, only_failures=True)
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
    st.success(f"Solved in {clock(attempt.seconds_to_solve)} · {first} · "
               f"{attempt.hints_used} hint(s){' · answer revealed' if attempt.revealed else ''}")

if mode == "today" and (attempt.solved or attempt.revealed):
    order = [i.version_id for i in items]
    pos = order.index(version_id)
    upcoming = [v for v in order[pos + 1:] + order[:pos] if not is_done(by_version[v])]
    if upcoming and st.button("Next in today's session →", key="next_item", type="primary"):
        st.session_state.setdefault("sticky", {})["today_item"] = upcoming[0]
        st.session_state.pop("today_item", None)
        st.rerun()

if attempt.revealed:
    with st.expander("Example answer" if is_concept else "Reference answer", expanded=True):
        if is_concept:
            st.markdown(answer)
            st.caption("One good answer. Yours doesn't need the same words, just the same points.")
        else:
            st.code(solution if is_python else reference, language="python" if is_python else "sql")
