# LLM latency and cost

**Why it matters:** a working AI workflow can still fail in production for being too slow
or too expensive. Deployment roles own that trade-off with the customer.

## The idea

- **Measure first.** Log time, input tokens and output tokens for every model call, per
  item. Usually a step or two dominate.
- **Cost and latency both track tokens:** input you send, output you get back, and (for
  latency) how many calls run one after another.
- **The levers:**
  - **Fewer tokens:** trim prompts, send only the relevant context, cache the repeated
    parts of prompts (instructions, reference material).
  - **Right-size each step:** a smaller or lower-effort setting for simple steps
    (classification, extraction); the strongest only where quality needs it.
  - **Change the shape:** run independent calls in parallel, merge or drop steps, batch
    work that isn't urgent, and stream output when a person is waiting.
- **Quality guard:** check every change against the same eval set. Cheaper but wrong isn't
  an improvement.

## Worked example

> "The document pipeline makes several model calls per document. It's slow and expensive."

1. **Instrument:** time and tokens per step, per document. Find the two biggest steps.
2. **Cut tokens there:** send only the relevant sections, cache the shared instructions.
3. **Right-size:** move the simple classification step to a cheaper setting.
4. **Restructure:** run the independent steps in parallel, and batch overnight anything not needed live.
5. **Verify:** rerun the eval set and report cost per document, latency and quality, before and after.

## Traps

- **Guessing where the cost goes** instead of measuring.
- **Downgrading the model everywhere** and losing quality where it mattered.
- **Optimising cost per request when cost per *completed task* is what counts.** A cheaper
  step that needs retries isn't cheaper.

## Check yourself

1. Finance says the AI bill tripled with no new users. What do you look at first?
2. What's the difference between caching and batching?

## Answers

1. Tokens per call and calls per task, by step and over time: a prompt that grew, context that ballooned, a retry loop, or a model or setting change.
2. Caching reuses the repeated part of prompts so you don't pay full price for it again; batching sends non-urgent work together asynchronously, at lower cost but slower.
