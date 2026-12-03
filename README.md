# coding-tutor

A local practice app for live SQL, Python and spoken-concept interview rounds:
78 SQL problems, 41 Python problems and 17 spoken concept prompts, each with a variant
for repeat drill, arranged as one path: Foundation, then Execution, then Test.
**AI to learn, not AI to do:** the model can coach, but it never writes your answer
and never decides whether you got it right. Grading is deterministic.

## Plan of attack

Each step builds on the one before it.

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

Later: unfamiliar-dialect mode, grader and hint-leak evals, behavioral and case tracks.

## Setup

Needs Python 3.10+.

```bash
python3.10 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m tutor.datagen      # builds data/practice.duckdb
.venv/bin/python -m tutor.problems     # validates problems/
.venv/bin/python -m pytest
```

Then practice. The easiest way on a Mac is to double-click **`start-tutor.command`** in
Finder: it sets up the environment on first run, starts the app on this laptop only
(127.0.0.1:8501) and opens your browser. It always starts a fresh copy: if the tutor is
already running, it stops that copy first, so a new key or any other change is picked up.
Close its Terminal window to stop it. Or run it directly:

```bash
.venv/bin/streamlit run app.py
```

Press **Continue**, then **Start** on a problem. The prompt and (outside Foundation) the
clock appear together: the target is 5 minutes, or 10 for a hard problem.
Explain your approach in 8+ words to unlock the editor. **Run** shows your rows without
grading. **Submit** grades and logs. **Hint** shows the next of three hints. **Reveal**
unlocks after your first submit; once you've solved it, the reference answer is shown anyway
and doesn't count against you. **New attempt** starts the problem over.

**Path** (the default) has three stages, and **Continue** always opens the next thing to do:

| Stage | Each unit | A step passes when |
|---|---|---|
| **Foundation** | a lesson, then checks on it, no timer | you solve it without revealing the answer (hints are fine) |
| **Execution** | a lesson, a guided problem, then problems on your own | guided: same as a check; on your own: no hints, no AI coach, no reveal (extra submits are fine) |
| **Projects** (in Execution) | a brief, then four steps in SQL or Python, no timer; each step shows your own accepted answers so far | same as a check |
| **Test** | practice only: the mixed session and mock rounds below | open-ended |
| **Capstones** (in Test) | a brief, then four hard steps, no timer; any order | solved with no hints, no AI coach and no reveal |

**Unfamiliar ground** (the last three Execution units, and harder versions in the Test stage) is
practice for questions you haven't seen. The problems use three tables you haven't met
(`conversations`, `agent_actions` and `eval_labels`, an AI support agent's logs), and come in
three kinds:

- **A vague request first.** You see only what the client said, write the questions you'd ask,
  then see what was agreed and the questions a strong answer covers. Your questions are saved
  with the attempt, but not graded.
- **A docs card.** A short page on syntax you may not have seen (QUALIFY, PIVOT, ASOF JOIN). The
  answer must use it: right rows the long way aren't accepted.
- **Fix the AI's query.** The editor starts with a query an AI wrote for the request. It runs, and
  it's wrong, sometimes in more than one way.

The lesson for the first unit is a six-step routine for any new question: clarify, find each
table's grain, sketch the answer, name the pattern, build in steps, check.

Units unlock in order. A miss sends you back to the lesson and a different version. You can
test out of a lesson, skip a unit or skip a whole stage; a skip is recorded as a skip, never a
pass, and can be undone. Concepts are an optional track, under **Practice**. The map is
`problems/course.yaml`; the rules are `tutor/course.py`.

**Mixed session** (Practice, opens in the Test stage): 5 items across SQL and Python. Due
reviews come first (two at most), then problems at your **ramp level**, easiest first. Each
problem's title and topic stay hidden until you've finished it, as in an interview, where working
out which technique a question needs is part of the question:

| Level | You're given |
|---|---|
| 1 Warm-up | easy and medium |
| 2 Steady | medium |
| 3 Stretch | medium and hard |
| 4 Hard | hard |
| 5 Interview pace | hard, with 7:30 instead of 10:00 |

SQL and Python each have their own level. Three clean solves in your last four tries at the
level's hardest difficulty move you up. Two misses in a row move you down. Only the mixed
session and mock rounds count, and a version you solved or saw in the last week doesn't. Rules:
`tutor/ramp.py`. The map of problems to skills, and each skill's own level (shown on Progress):
`problems/skills.yaml`, `tutor/skills.py`.

**Mock rounds** (Practice, opens in the Test stage): a SQL screen, a Python screen (3 problems
each) or a mixed round (4), on one clock of 21 to 48 minutes depending on your level. Run as
often as you like, but each problem takes one submit, and you only find out how you did at the
end. No hints, coach or reveal, and the rest of the app is closed while the clock runs. A round
survives a page refresh. What isn't submitted in time counts as not answered; you pass with at
most one problem missed. The report shows your answers beside the reference ones. Rules:
`tutor/mock.py`, enforced in `tutor/attempts.py`.

**Lessons**: the idea, a worked example, common traps and a self-check. On the path the lesson
stays one click away on each problem, and **Library** lets you read any of them whenever you like. Files: `problems/lessons/<skill-id>.md`. Every code block in them
is run by the tests.

When you finish all five, the page shows a **session summary**: how each item went
(clean, with help, revealed, not solved), where you are on the ramp, level-ups, what comes back
for review and when, and what's next in each skill. You can download it as Markdown. Rules: `tutor/summary.py`.

**Review queue** (Practice): any problem you didn't solve *cleanly* (right on the first
submit, no hints or coach help, no reveal, under the time target; untimed path steps have none) goes into the queue and stays there until you do.
It offers an untried hand-written variant straight away (a new question on the same skill),
otherwise a retry of the version you did longest ago, due one day after your last attempt.
Rules: `tutor/drill.py`. The first 30 SQL problems: `docs/sql-problem-plan.md`.

**Progress** (sidebar): clean-solve rate, first-submit accuracy, share solved in time,
median solve time, coverage, streak and drill queue, then the same numbers by topic and by
difficulty, with your weakest topics called out. **Download proof log** saves a Markdown
summary (counts only, no answers or code) you can share as a record of practice. From the terminal:

```bash
.venv/bin/python -m tutor.progress --out practice-log.md
```

**Python track**: fundamentals, pandas, easy algorithm problems and
bug-fix problems. The editor starts with a stub (or the buggy code, for bug-fix problems).
**Run** checks the examples shown with the prompt; **Submit** runs every test, including
hidden edge cases. Your code runs in a separate, isolated Python process with a timeout and
CPU and file-size limits, so an infinite loop can't freeze the app.

**Concepts track**: interview-style questions to answer out loud (APIs, webhooks,
integrations, RAG, evals, fine-tuning vs retrieval, guardrails, checking AI-written code,
latency and cost, explaining joins to a client). Outline your points, say the answer, then
press **I've said it** to see the rubric. It stays hidden until then so it can't steer you.
Tick only what you actually said. 4 of 5 points is a pass, and **Reveal** shows an example
answer. Scoring is yours: no model is involved, and AI hints are off for this track.

**I'm stuck** (on every SQL and Python problem, and their lessons): say where you're stuck, or
pick a button. Claude answers in a few sentences and asks you a follow-up question, and you can
keep talking (8 replies at most). It sees the question, your approach, your code and the last
grader result, or the lesson. It never sees an answer, writes code or says whether you're right.
A reply with code in it, part of the answer (even spread over several replies) or a verdict isn't
shown. Then, or with no key, you get hand-written questions to ask yourself instead.

An AI reply on a problem counts as help, like a hint: not a clean solve, and it doesn't pass an
on-your-own step. It's free after you've solved it, and on a lesson, unless one of that lesson's
problems is open and unfinished. The hand-written questions are always free. Before you lock in
an approach, the coach is told to talk only about what the question means. Rules:
`tutor/coach.py`.

**AI hints** (the sidebar's **AI help** switch): with an Anthropic API key, Claude writes the *nudge* and
*concept* hints from your explanation, your code and the last grader result. It never sees
the answer and never grades. Every AI hint passes a code-leak check before it's shown;
anything that fails, an API error, or no key falls back to the hand-written hint. The
*skeleton* hint is always hand-written, and concept prompts never use AI. Hints use
`claude-opus-5-5` at low effort, with server-side refusal fallbacks on. They send the problem,
your explanation and your code to the Anthropic API (the data is synthetic).

### AI help: bring your own key

The app never reads a key from a file in this repo. It uses `ANTHROPIC_API_KEY` from the
environment, or an `ant auth login` profile. On a Mac, the easiest safe setup is the Keychain:

1. In the Anthropic Console, create a key just for this tutor and set a low monthly spend
   limit on it, so a leak is cheap and easy to revoke.
2. Store it in your Keychain. This prompts for the key, so it never lands in your shell history:
   ```bash
   security add-generic-password -a "$USER" -s coding-tutor-anthropic -w
   ```
3. Start the tutor with `start-tutor.command`. It loads the key from the Keychain into the
   app's environment and prints whether AI hints are on. It never prints the key.

To remove it: `security delete-generic-password -s coding-tutor-anthropic`.

**Never** put a key in this repo: not in code, not in `.streamlit/` config, not in a
committed `.env` (`.env` is git-ignored, but the Keychain is safer). `tests/test_no_secrets.py`
fails if anything key-shaped appears in a file git would commit. Don't host this app publicly
with your key either: visitors would spend it, and the Python track runs submitted code on the
host.

You can also grade an answer from the terminal:

```bash
.venv/bin/python -m tutor.grader sql-001 --sql "SELECT ..."
.venv/bin/python -m tutor.pyrunner py-001 --file my_answer.py
```

## How grading works

No model is involved. Your query and the problem's reference query both run in the
sandbox, and the result sets are compared:

- **Sandbox:** one statement, which DuckDB's parser must class as a SELECT (WITH, DESCRIBE
  and SUMMARIZE are fine). The database is read-only, file and network access are off, and
  the settings are locked. A query is stopped after 5 seconds, and at most 5,000 rows come back.
- **Columns** are compared by position. Names don't count.
- **Numbers** are compared at 2 decimal places (5 = 5.0).
- **Text** is compared exactly: stray spaces and case are part of the answer.
- **Rows** are compared as a multiset, so duplicates count. Order only counts when the
  problem sets `order_matters: true`.
- A wrong answer shows which rows are missing and which shouldn't be there.

The attempt log (`tutor/attempts.py`) enforces the practice rules too. You have to explain
your approach (8+ words) before you submit or take a hint. Hints come in order, three at
most. Reveal unlocks only after a submit.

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

## Data and privacy

All data is synthetic. Don't put in real company, employer or personal data.
