# coding-tutor

A local practice app for live SQL, Python and spoken-concept interview rounds, the kind where you
work without AI help while someone watches.

**AI to learn, not AI to do.** Claude can coach you, but it never writes your answer and never
decides whether you got it right. Grading is deterministic.

![A vague request: write your clarifying questions before the SQL editor opens](docs/images/clarify.png)

![A docs card for syntax you may not have used, which the answer must use](docs/images/docs-card.png)

## What's in it

- **136 problems:** 78 SQL, 41 Python and 17 spoken concept prompts, each with a hand-written
  variant for repeat drill. They run on messy synthetic data with planted traps: stray case and
  spaces, duplicates, open records, test traffic.
- **One path, three stages.** *Foundation* teaches one idea at a time, *Execution* works through
  each topic (a lesson, a guided problem, then one on your own) plus two multi-step projects, and
  *Test* is interview practice.
- **Practice like the real round:** explain your approach before the editor unlocks, a clock, a
  three-step hint ladder, and the answer only after you've tried.
- **The Test stage:** a mixed session driven by a five-level difficulty ramp, timed mock rounds
  with one submit per problem and results only at the end, and two capstones.
- **Questions you haven't seen:** tables you haven't met, vague requests you clarify first, syntax
  learned from a docs card, and AI-written SQL to fix.
- **Progress:** clean-solve rate, time and accuracy by topic, a review queue, and an exportable
  practice record.

## Design decisions

- **Deterministic grading.** SQL answers are graded by comparing result sets with a reference
  query, in a read-only sandbox. Python answers run against test cases in an isolated process
  with a timeout. Concept answers are self-scored against a rubric. No model ever decides whether
  you're right, so a grade can't be talked into or hallucinated.
- **AI that coaches but can't answer.** Claude writes two of the three hint levels and runs the
  "I'm stuck" coach. It never sees the answer. Every reply passes deterministic checks before it's
  shown: no code, no part of the answer (even spread over several replies), and no verdict. A
  reply that fails, an API error or a missing key falls back to hand-written help.
- **Designing for questions you haven't seen.** Practising the same tables teaches the data, not
  the method. So the last units switch to new tables, hide problem titles until you've finished,
  open with a vague request, and ask you to learn syntax from docs or fix an AI's query. The tests
  check that each trap's naive answer is graded wrong.
- **Rules live in the data layer, not the page.** The attempt log enforces the practice rules:
  explain first, hints in order, no reveal before a submit, one submit in a mock round. The
  difficulty ramp is replayed from attempts, never stored, so it can't drift.
- **Safe by default.** It runs on your laptop only, the data is synthetic, and you bring your own
  API key, kept in the macOS Keychain and never in a file. A test fails if anything key-shaped
  appears in the repo.

## Quick start

Needs Python 3.10+. On a Mac, double-click `start-tutor.command`: it sets everything up on first
run and opens the app in your browser. Or:

```bash
python3.10 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m tutor.datagen
.venv/bin/streamlit run app.py
```

AI help is optional: without a key you get the hand-written hints and questions. To turn it on,
see [AI help: bring your own key](docs/guide.md#ai-help-bring-your-own-key).

## More

- [docs/guide.md](docs/guide.md): setup, every part of the app, and how grading works.
- [docs/development.md](docs/development.md): code layout, the problem format and the build log.
- [docs/data-traps.md](docs/data-traps.md): the planted data problems. **Spoilers.**

## Licence

[MIT](LICENSE). All data is synthetic. Don't put real company, employer or personal data in it.
