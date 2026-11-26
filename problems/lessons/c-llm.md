# LLM systems: RAG, evals, fine-tuning

**Why it matters:** AI deployment loops ask you to scope, debug and judge LLM features. The
three ideas below come up in almost every one.

## The idea

- **RAG (retrieval-augmented generation):** before the model answers, search the customer's
  documents for the most relevant passages and put them in the prompt. Use it when answers
  depend on private or changing knowledge. Most failures are retrieval failures: bad
  chunking, the wrong passage ranked first, or the answer not being in the documents. Tell the model to answer only from
  the sources and to say "I don't know".
- **Evals:** a set of real questions with expected answers or grading criteria, including
  hard and edge cases. Agree the success bar *before* looking at results, rerun on every
  prompt or model change to catch regressions, and keep adding real failures to the set.
- **Fine-tune vs retrieval vs prompt:** diagnose first. *Missing or outdated facts* means
  fixing retrieval or data; fine-tuning won't add up-to-date facts. *Right facts, wrong
  behaviour or format* means fixing the prompt and examples first, because that's the
  cheapest lever. *Fine-tuning* fits a consistent style or narrow task with many good
  examples, once prompting has plateaued.

## Worked example

> "Our assistant's answers aren't good enough. Should we fine-tune?"

1. **Diagnose:** pull 30–50 failing examples and sort them by *why* they failed.
2. **Match each failure type to a fix:** knowledge gap → retrieval/data; behaviour → prompt
   and examples; very consistent style at volume → maybe fine-tuning.
3. **Measure:** compare every option on the same eval set, so the choice comes from data.
4. **State the trade-offs:** fine-tuning costs data preparation, time and retraining as
   things change.

## Traps

- **"Just fine-tune it on our docs"** to teach facts. It doesn't reliably do that; retrieval does.
- **"It feels better"** as evidence. Use the eval set.
- **Blaming the model when retrieval failed.** Check whether the right passage was even in
  the prompt.

## Check yourself

1. The assistant gives confident wrong answers about a policy updated last week. What's the likely cause?
2. What makes an eval set trustworthy?

## Answers

1. Retrieval or data: the updated document isn't indexed, or an old version ranks first. Check what was actually retrieved before touching the model.
2. Real questions (including hard and edge cases), a success bar agreed in advance, consistent grading (checked for agreement), and reruns on every change.
