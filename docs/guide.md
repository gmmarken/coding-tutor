# Using coding-tutor

How to set it up, what each part of the app does, and how grading works. For what the project is
and why, see the [README](../README.md). For the code layout and the problem format, see
[development.md](development.md).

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

## Using the app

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

## Grading from the terminal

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

