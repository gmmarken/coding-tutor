# coding-tutor

A local practice app for live SQL, Python and spoken-concept interview rounds. The build plan is
the build log in `docs/development.md`.

## Rules
- **AI to learn, not AI to do.** No feature may write the user's answer or let a model judge correctness.
  Grading is deterministic: SQL result-set comparison, Python test cases, and self-scored rubrics for concepts.
- Full reveal only after at least one submit. Hints go nudge → concept → skeleton.
- Synthetic data only. No employer details, no real customer data, nothing personal. This repo may go public later.
- `data/` is never committed. Rebuilding `practice.duckdb` must never touch `attempts.duckdb`.
- Problems use fixed dates (dataset "today" = `datagen.ANCHOR`), never `CURRENT_DATE`.
- A problem with `order_matters: true` must have a reference ORDER BY that breaks every tie, and its prompt must say how ties are ordered. Otherwise a correct answer can be graded wrong.
- Reference queries must return under 5,000 rows (the sandbox cap); the grader raises if one doesn't.
- Reference answers are written by a human or verified by one.
- A variant that uses different tables from its problem must list them (`tables:`). A test checks every reference uses exactly its declared tables.
- Every new problem needs a naive wrong answer that the grader catches (the trap it teaches), checked before it's added. The topic plan is `docs/sql-problem-plan.md`. Don't add AI-generated problems or variants without a verified reference.
- Python problems: the `solution` must pass every test, and a buggy `starter` must fail at least one (tests/test_pyrunner.py checks both).
- AI hints: the model never receives the reference answer or solution, never grades, and never writes the skeleton hint. Keep the leak check deterministic. Tests must never call the real API: use a fake client or patch `ai_hints.credentials_present`.
- The "I'm stuck" coach (`tutor/coach.py`) follows the AI hint rules and never says whether an answer is right. Its checks (code, the answer, the answer in pieces, verdicts) stay deterministic. An AI reply before solving counts as help; the hand-written fallback questions don't. No coach on concepts. Tests patch `ai_hints.ask`.
- Concept prompts: self-scored rubric (5 points, pass = 4), hidden until the user has spoken. No model grades or hints on this track. Example answers must stay short enough to say in about two minutes.
- Every problem belongs to exactly one skill in `problems/skills.yaml` (a test checks). Add new problems to a skill, and keep skills in teaching order.
- Foundation checks go in a `path_only` skill, so the mixed session never introduces them. Each one needs its naive wrong answers in `tests/test_course.py`, and its lesson (`f-<track>-<topic>.md`) must not mention ideas later units haven't taught.
- Execution topic units: a lesson (`e-<track>-<topic>.md`), then guided, then independent, and the guided problem is never the harder one. Projects (a `brief` and `project:` steps) come after the topics they use, and each step's prompt must stand on its own. Project steps go in a `path_only` skill. New Execution problems need their naive wrong answers in `tests/test_execution.py`.
- The path (`problems/course.yaml`, rules in `tutor/course.py`): Foundation → Execution → Test. SQL and Python only; spoken concepts stay optional. No lesson's code may be a correct answer to any problem or variant, and no hard problem comes before Test (tests check both). A skip is never recorded as a pass. Foundation checks and guided problems are untimed.
- Unfamiliar-ground problems (`sql-unfamiliar` skill) use the agent tables. A `starter` query must run and be graded wrong (tests/test_unfamiliar.py checks it, and each bug left in on its own). A docs problem's `requires` must match its reference and every variant's, and its docs examples use made-up tables, never ours. A `clarify` problem shows only its `ask` until the attempt has clarify_text (`AttemptLog.clarify`); keep the agreed spec in `prompt`. New agent-table traps need a check in `test_the_agent_tables_have_their_traps`, and the agent tables draw on their own random stream so the older tables never change.
- The mixed session never shows a problem's title or topic before it's finished. Keep new labels there neutral (track and difficulty).
- Test stage: the ramp (`tutor/ramp.py`) is replayed from attempts whose `source` is `mixed` or `mock`, never stored. Mock rules (one submit, no help, nothing after the clock) are enforced in `AttemptLog`, and a result is never shown before the round ends. Capstones (`test:` in course.yaml) have only `capstone` steps, can't be skipped and block nothing. New hard problems and capstone steps need their naive answers in `tests/test_hard.py`.
- A `sticky()` widget is moved from code with `move()`. Never pop its session state: the browser keeps showing the old choice.
- Schema changes to `attempts.duckdb` must be additive and tested on an older log: the user's open app reruns when a file is saved, so a change reaches the real log straight away.
- Lessons (`problems/lessons/<skill-id>.md`) need the sections # Title, **Why it matters:**, ## The idea, ## Worked example, ## Traps, ## Check yourself, ## Answers. Code blocks are executed by tests: SQL must run on the practice data, Python must run; any number quoted from the data must be checked by a test.
- Secrets: no API key, token or private key in any file in this repo, ever. The app reads ANTHROPIC_API_KEY from the environment; start-tutor.command loads it from the macOS Keychain (service `coding-tutor-anthropic`). Never print, log or echo a key. tests/test_no_secrets.py enforces this; if it fires, revoke the key first, then clean up.
- Run `.venv/bin/python -m pytest` and `.venv/bin/python -m tutor.problems` before committing.
- Tests and demos must never write to the real `data/`. Point them at temp files (patch `tutor.paths`, or set `CODING_TUTOR_DATA_DIR`). `data/attempts.duckdb` is the user's real practice history.

## Build plan
The ordered steps are in the build log in `docs/development.md`. They're steps, not a schedule:
no day counts or deadlines here. Mark a step ✅ when it's done.
