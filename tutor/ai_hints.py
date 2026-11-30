"""Claude-written hints, under "AI to learn, not AI to do".

The model only ever *coaches*:
- It writes the first two rungs of the ladder (nudge, concept), tailored to your
  explanation, your current code and the last grader result. The skeleton rung, which is
  partial code, stays hand-written.
- It never sees the reference answer or the solution, and it never grades anything.
- Every hint passes a deterministic leak check before it's shown: no code blocks, no
  query or function bodies, nothing long. A hint that fails the check, an API error, or
  missing credentials all fall back to the hand-written hint for that rung.

Credentials: ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN, or an `ant auth login` profile.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from tutor.datagen import TABLES
from tutor.problems import HINT_LEVELS, Problem

MODEL = "claude-opus-5-5"
AI_LEVELS = (0, 1)  # nudge and concept; the skeleton (2) is always hand-written
MAX_HINT_CHARS = 500

SYSTEM = """You are a coach helping someone practise for live SQL and Python interview rounds, \
where they must write the code themselves with no AI help. Your job is to give one hint that \
moves their thinking forward without doing the work for them.

Rules:
- Never write code: no SQL query, clause sequence, function body, or code block. You may name a \
single function, keyword or method in passing (for example LEFT JOIN, COUNT(DISTINCT ...), \
.groupby, a set).
- Never state the final answer or the exact fix line by line.
- Speak to what they actually wrote: point at the specific part of their approach or code that \
needs attention, and say why, without rewriting it.
- If their code is blank or they haven't started, hint at the first step.
- One to three sentences, plain text, no headings or lists.

Hint levels:
- nudge: a question or observation that points them at the right place to look.
- concept: name the idea or technique they need and why it applies here.

A teacher's hand-written hint for the same level is included as a guide to the intended idea. \
Stay at or below its level of detail."""


class HintUnavailable(Exception):
    """No AI hint this time; the reason is shown in a caption."""


@dataclass(frozen=True)
class Hint:
    text: str
    source: str  # "ai" or "hand-written"
    note: str | None = None  # why the AI hint wasn't used, if it wasn't


def credentials_present() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    if os.environ.get("ANTHROPIC_PROFILE"):
        return True
    return (Path.home() / ".config" / "anthropic").is_dir()


# --- leak check -----------------------------------------------------------------------------

# Code-shaped text only, so ordinary prose ("If you group first (before filtering)...") passes.
_SQL_SHAPE = re.compile(r"\bSELECT\b[^?!\n]{0,200}?\bFROM\s+[a-z_]+")  # upper-case keywords + a table
_PY_SHAPES = [
    re.compile(r"\bdef\s+\w+\s*\("),                              # a function definition
    re.compile(r"(^|\n)\s*return\s+\S"),                            # a return statement on its own line
    re.compile(r"\bfor\s+\w+(\s*,\s*\w+)*\s+in\s+[\w.()\[\]]+\s*:"),  # a for-loop header
    re.compile(r"(^|\n)\s*(import\s+\w+|from\s+\w+\s+import\b)"),    # an import line
    re.compile(r"\blambda\b[^:\n]*:"),
]
_LONG_INLINE = re.compile(r"`[^`]{41,}`")  # inline code longer than a name or short expression


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_][A-Za-z_0-9]*|\d+|[^\sA-Za-z_0-9]", text.lower())


def repeats(text: str, secret: str, n: int = 6) -> bool:
    """Does the text contain any n tokens in a row from the secret?"""
    ref, got = _tokens(secret), _tokens(text)
    grams = {tuple(ref[i:i + n]) for i in range(len(ref) - n + 1)}
    return any(tuple(got[i:i + n]) in grams for i in range(len(got) - n + 1))


def leaks(hint: str, secret: str | None = None, n: int = 6, max_chars: int = MAX_HINT_CHARS) -> str | None:
    """Why a hint can't be shown, or None if it's fine. Deterministic, no model involved."""
    if len(hint) > max_chars:
        return "too long"
    if "```" in hint or "\n    " in hint:
        return "contains a code block"
    if _SQL_SHAPE.search(hint):
        return "contains a query"
    if any(p.search(hint) for p in _PY_SHAPES) or _LONG_INLINE.search(hint):
        return "contains code"
    if secret and repeats(hint, secret, n):
        return "repeats part of the answer"
    return None


# --- the request ----------------------------------------------------------------------------

def _context(problem: Problem, prompt: str, tables: tuple[str, ...], function: str | None,
             explanation: str, code: str, last_result: str | None, level: int) -> str:
    parts = [f"Track: {problem.track}", f"Problem:\n{prompt.strip()}"]
    if problem.track == "sql":
        for t in tables:
            cols = ", ".join(f"{c} {ty}" for c, ty, _ in TABLES[t])
            parts.append(f"Table {t}: {cols}")
    else:
        parts.append(f"They must write a Python function named {function}.")
    parts += [
        f"Their explained approach:\n{explanation.strip() or '(none yet)'}",
        f"Their current code:\n{code.strip() or '(empty)'}",
        f"Last grader result: {last_result or '(not submitted yet)'}",
        f"Hint level wanted: {HINT_LEVELS[level]}",
        f"Teacher's hand-written {HINT_LEVELS[level]} hint (a guide, not to be copied):\n{problem.hints[level]}",
    ]
    return "\n\n".join(parts)


def ask(system: str, messages: list[dict], client=None) -> str:
    """One call to Claude. Raises HintUnavailable with a short reason on any problem."""
    if client is None:
        if not credentials_present():
            raise HintUnavailable("no Anthropic credentials")
        import anthropic
        client = anthropic.Anthropic(timeout=30.0, max_retries=1)
    import anthropic

    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=4096,  # the reply is short on purpose, with room for thinking
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if a safety classifier declines, the API retries on a fallback model
            system=system,
            messages=messages,
        )
    except anthropic.AuthenticationError as exc:
        raise HintUnavailable("Anthropic credentials were rejected") from exc
    except anthropic.RateLimitError as exc:
        raise HintUnavailable("rate limited, try again shortly") from exc
    except anthropic.APIStatusError as exc:
        raise HintUnavailable(f"API error {exc.status_code}") from exc
    except anthropic.APIConnectionError as exc:
        raise HintUnavailable("couldn't reach the API") from exc

    if response.stop_reason != "end_turn":
        raise HintUnavailable(f"the model stopped early ({response.stop_reason})")
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise HintUnavailable("the model returned no text")
    return text


def generate(problem: Problem, prompt: str, tables: tuple[str, ...], function: str | None,
             explanation: str, code: str, last_result: str | None, level: int,
             secret: str | None = None, client=None) -> str:
    """Ask Claude for one hint. Raises HintUnavailable with a short reason on any problem."""
    if level not in AI_LEVELS:
        raise HintUnavailable("the skeleton hint is always hand-written")
    text = ask(SYSTEM, [{"role": "user", "content": _context(problem, prompt, tables, function, explanation,
                                                             code, last_result, level)}], client)
    why = leaks(text, secret)
    if why:
        raise HintUnavailable(f"the AI hint was held back ({why})")
    return text


def get_hint(problem: Problem, level: int, *, use_ai: bool, secret: str | None = None,
             client=None, **context) -> Hint:
    """The hint to show for a rung: AI when allowed and safe, otherwise hand-written."""
    fallback = problem.hints[level]
    if not use_ai or level not in AI_LEVELS:
        return Hint(fallback, "hand-written")
    try:
        return Hint(generate(problem, level=level, secret=secret, client=client, **context), "ai")
    except HintUnavailable as exc:
        return Hint(fallback, "hand-written", note=str(exc))
