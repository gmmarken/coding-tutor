# Developing coding-tutor

The code layout, the problem file format and the build log. Project rules for contributors are in
[CLAUDE.md](../CLAUDE.md).

## Layout

| Path | What |
|---|---|
| `tutor/datagen.py` | Builds the synthetic practice data: customers, deployments, usage_events, tickets and invoices, plus an AI support agent's conversations, agent_actions and eval_labels. Seeded and deterministic; the dataset's "today" is 2026-06-30. |
| `tutor/problems.py` | Loads and validates `problems/<track>/<id>.yaml`. |
| `app.py` | The Streamlit practice page. |
| `tutor/sandbox.py` | Runs one user query safely: SELECT only, read-only, timeout, row cap. |
| `tutor/grader.py` | Compares result sets and builds the diff. Also a CLI. |
| `tutor/progress.py` | Progress stats and the proof-log export. |
| `tutor/pyrunner.py`, `tutor/_pychild.py` | Runs and grades Python answers in an isolated child process. |
| `tutor/ai_hints.py` | Claude-written hints, the leak check and the fallback. |
| `tutor/concepts.py` | Rubric scoring for the spoken concept prompts. |
| `tutor/skills.py` | Skill levels. |
| `tutor/ramp.py` | The Test stage's ramp and the mixed session. |
| `tutor/mock.py` | Timed mock rounds. |
| `problems/skills.yaml` | Which problems belong to which skill, in teaching order. |
| `tutor/coach.py` | The "I'm stuck" coach. |
| `tutor/course.py`, `problems/course.yaml` | The path: stages, units, unlock and skip rules. |
| `tutor/lessons.py`, `problems/lessons/` | Lessons, one per skill or path unit. |
| `tutor/summary.py` | The end-of-session summary. |
| `tutor/drill.py` | The repeat-drill queue. |
| `tutor/attempts.py` | The attempt log and the practice rules. |
| `tutor/paths.py` | File locations. Set `CODING_TUTOR_DATA_DIR` to move `data/`. |
| `problems/` | Problem files, kept in git. |
| `data/practice.duckdb` | Disposable. Rebuild any time. Not in git. |
| `data/attempts.duckdb` | Your attempt history. Never touched by a rebuild. Not in git. |
| `docs/data-traps.md` | The planted data problems. **Spoilers.** |

## Problem format

```yaml
id: sql-001                 # must match the file name
track: sql                  # sql | python | concept | behavioral | case
topic: joins/anti-join
difficulty: easy            # easy | medium | hard
title: Customers who never deployed
prompt: |
  ...
tables: [customers, deployments]     # sql only
reference: SELECT ...                # sql only; the answer the grader compares against
order_matters: false                 # sql only
hints: [nudge, concept, skeleton]    # exactly three, shown in that order
variants:                            # same skill, different question; used by repeat drill
  - id: sql-001-v1
    tables: [deployments]            # only if it uses different tables from the problem
    prompt: ...
    reference: SELECT ...
tags: [anti-join]
```

SQL problems can also have `starter` (a query shown in the editor, for "fix this query"
problems; each variant needs its own), `docs` plus `requires: [{name, pattern}]` (a docs card,
and the syntax the answer must use), and `clarify: {ask, questions}` (the vague request heard
first, and what a strong clarifier asks; a variant can have its own `ask`).

Python problems use `function`, `solution` (a working answer, shown on reveal and checked
against the tests), an optional `starter`, and `tests: [{args: [...], expected: ...}]` in
place of `tables`/`reference`. `{df: [records]}` stands for a pandas DataFrame in args and
expected values. `order_matters` defaults to true for Python. Concept, behavioral and case problems use `rubric: [...]`.


## Build log

The steps the app was built in, each building on the one before it.

1. ✅ **Foundation:** repo, synthetic data generator, problem format and loader.
2. ✅ **Grader:** SQL sandbox (SELECT only, timeout, row cap), result-set comparison, attempt log.
3. ✅ **Practice loop:** Streamlit page with the schema view, explain-first lock, timer, run/submit, diff, hint ladder, reveal after the first submit.
4. ✅ **SQL content, part 1:** topic mix set by what live technical screens test; first 15 problems; repeat-drill queue.
5. ✅ **SQL content, part 2:** last 15 problems; progress dashboard; proof-log export.
6. ✅ **Python track:** test-case runner and problems; Claude API hints with the hand-written ones as fallback.
7. ✅ **Concept track:** spoken prompts scored against a rubric.

8. ✅ **Skill map + Today session:** 15 skills with levels; a mixed daily session of reviews,
   your next step up, and new skills introduced gradually.
9. ✅ **Lessons (the learn stage):** a short primer, worked example, traps and self-check for
   each of the 15 skills.
10. ✅ **Fill the difficulty ladders:** 16 new problems (36 SQL, 20 Python, 15 concepts in all).
    Every skill now starts at easy (or follows a prerequisite that does) and has room to
    grow; window functions now run easy → medium → hard.
11. ✅ **Session feedback:** when a Today session ends, a summary of how each item went,
    level-ups, what comes back for review and when, what's next, and a Markdown download.
12. ✅ **Path and home page:** three stages with unlock rules and skipping, one Continue button,
    and the modes cut to Path, Practice, Library and Progress. Uses the existing content.
13. ✅ **Foundation content:** 18 short one-idea lessons, each with its own check and variant,
    from SELECT and basic Python to joins, dates and pandas. No lesson's code answers any problem.
14. ✅ **"I'm stuck" help:** coaching with follow-up questions on problems and lessons, with the
    answer-leak check, a check for verdicts, and hand-written questions when there's no key.
15. ✅ **Execution content:** 18 one-topic units (a lesson, a guided problem, then on your own) and
    two multi-step projects whose later steps build on your own earlier answers.
16. ✅ **Test stage:** a five-level difficulty ramp for SQL and Python that drives the mixed session,
    timed mock rounds, two capstones and 12 more hard problems.
17. ✅ **Unfamiliar ground:** new tables (an AI support agent's), a problem-solving lesson, vague requests
    you clarify first, syntax learned from a docs card, AI-written SQL to fix, titles hidden in the
    Test stage, and MCP and agent-memory concept prompts.

Later: Python on the agent tables, grader and hint-leak evals, behavioral and case tracks.
