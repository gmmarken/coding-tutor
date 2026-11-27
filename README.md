# coding-tutor

A local practice app for live SQL, Python and spoken-concept interview rounds:
36 SQL problems, 20 Python problems and 15 spoken concept prompts, each with a variant
for repeat drill. All seven steps of the plan are built.
**AI to learn, not AI to do:** the model can coach, but it never writes your answer
and never decides whether you got it right. Grading is deterministic.

## Plan of attack

Each step builds on the one before it. With step 5 done, the SQL track is complete: 30 problems, each with a variant.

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

Pick a problem and press **Start**. The prompt and the 5-minute clock appear together.
Explain your approach in 8+ words to unlock the editor. **Run** shows your rows without
grading. **Submit** grades and logs. **Hint** shows the next of three hints. **Reveal**
unlocks after your first submit. **New attempt** starts the problem over.

**Today** (the default): a mixed session of 5 items across SQL, Python and concepts. Due
reviews come first, then new skills (in teaching order, at most two in the learning stage at
once, and only after their prerequisites), then your next step up in each skill you've
started. Each skill has a level, from New, through Learning (solved one, help is fine), to one
level per difficulty passed. Passing a difficulty takes clean solves on 2 different problems
or variants. Two misses in a row at a level step you back one difficulty. Rules:
`tutor/skills.py`; the map of problems to skills: `problems/skills.yaml`.

**Lessons**: before your first problem in a skill, a short lesson appears: the idea, a
worked example, common traps and a self-check (you can skip it). While you're still learning
the skill it stays one click away on each problem, and the **Lessons** mode lets you read any
of them whenever you like. Files: `problems/lessons/<skill-id>.md`. Every code block in them
is run by the tests.

When you finish all five, the page shows a **session summary**: how each item went
(clean, with help, revealed, not solved), level-ups, what comes back for review and when,
what's next in each skill, and which new skill unlocks next (and what it's waiting on). You
can download it as Markdown. Rules: `tutor/summary.py`.

**Drill queue** (sidebar): any problem you didn't solve *cleanly* (right on the first
submit, no hints, no reveal, under 5:00) goes into the queue and stays there until you do.
It offers an untried hand-written variant straight away (a new question on the same skill),
otherwise a retry of the version you did longest ago, due one day after your last attempt.
Rules: `tutor/drill.py`. The planned 30 problems: `docs/sql-problem-plan.md`.

**Progress** (sidebar): clean-solve rate, first-submit accuracy, share solved under 5:00,
median solve time, coverage, streak and drill queue, then the same numbers by topic and by
difficulty, with your weakest topics called out. **Download proof log** saves a Markdown
summary (counts only, no answers or code) you can share as a record of practice. From the terminal:

```bash
.venv/bin/python -m tutor.progress --out practice-log.md
```

**Python track** (sidebar **Track**): fundamentals, pandas, easy algorithm problems and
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

**AI hints** (sidebar toggle): with an Anthropic API key, Claude writes the *nudge* and
*concept* hints from your explanation, your code and the last grader result. It never sees
the answer and never grades. Every AI hint passes a code-leak check before it's shown;
anything that fails, an API error, or no key falls back to the hand-written hint. The
*skeleton* hint is always hand-written, and concept prompts never use AI. Hints use
`claude-opus-5-5` at low effort, with server-side refusal fallbacks on. They send the problem,
your explanation and your code to the Anthropic API (the data is synthetic).

### AI hints: bring your own key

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
| `tutor/datagen.py` | Builds the synthetic practice data: customers, deployments, usage_events, tickets, invoices. Seeded and deterministic; the dataset's "today" is 2026-06-30. |
| `tutor/problems.py` | Loads and validates `problems/<track>/<id>.yaml`. |
| `app.py` | The Streamlit practice page. |
| `tutor/sandbox.py` | Runs one user query safely: SELECT only, read-only, timeout, row cap. |
| `tutor/grader.py` | Compares result sets and builds the diff. Also a CLI. |
| `tutor/progress.py` | Progress stats and the proof-log export. |
| `tutor/pyrunner.py`, `tutor/_pychild.py` | Runs and grades Python answers in an isolated child process. |
| `tutor/ai_hints.py` | Claude-written hints, the leak check and the fallback. |
| `tutor/concepts.py` | Rubric scoring for the spoken concept prompts. |
| `tutor/skills.py` | Skill levels, unlock rules and the Today session. |
| `problems/skills.yaml` | Which problems belong to which skill, in teaching order. |
| `tutor/lessons.py`, `problems/lessons/` | Lessons for the learn stage, one per skill. |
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

Python problems use `function`, `solution` (a working answer, shown on reveal and checked
against the tests), an optional `starter`, and `tests: [{args: [...], expected: ...}]` in
place of `tables`/`reference`. `{df: [records]}` stands for a pandas DataFrame in args and
expected values. `order_matters` defaults to true for Python. Concept, behavioral and case problems use `rubric: [...]`.

## Data and privacy

All data is synthetic. Don't put in real company, employer or personal data.
