"""Run one user query against the practice database, safely.

The rules:
- Exactly one statement, and DuckDB's own parser must call it a SELECT (WITH, DESCRIBE,
  SUMMARIZE and PRAGMA-as-table-function all count; INSERT, COPY, ATTACH, SET don't).
- The database is opened read-only, with file and network access off and the settings
  locked, so a SELECT can't read files (read_csv, read_text) or load extensions.
- A query that runs past the timeout is interrupted.
- At most `row_cap` rows come back; `truncated` says whether there were more.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

import duckdb

from tutor.paths import PRACTICE_DB

TIMEOUT_SEC = 5.0
ROW_CAP = 5_000

_LOCKED_DOWN = {
    "enable_external_access": False,
    "autoload_known_extensions": False,
    "autoinstall_known_extensions": False,
    "memory_limit": "1GB",
    "threads": 2,
    "lock_configuration": True,
}


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...] = ()
    rows: tuple[tuple, ...] = ()
    truncated: bool = False
    elapsed_ms: float = 0.0
    error: str | None = None  # set when the query was refused or failed

    @property
    def ok(self) -> bool:
        return self.error is None


def check_select(sql: str) -> str | None:
    """Return why the query is refused, or None if it's a single SELECT."""
    if not sql or not sql.strip():
        return "Write a query first."
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as exc:
        return f"Syntax error: {exc}"
    if len(statements) != 1:
        if sql.lstrip().upper().startswith("PIVOT"):
            return "List the values to pivot on: ON column IN ('a', 'b'). Without IN it takes a second query."
        return f"Run one statement at a time (found {len(statements)})."
    if statements[0].type != duckdb.StatementType.SELECT:
        name = statements[0].type.name
        return f"Only SELECT queries are allowed here, not {name}."
    return None


def run_query(sql: str, db_path: Path = PRACTICE_DB, *, timeout_sec: float = TIMEOUT_SEC,
              row_cap: int = ROW_CAP) -> QueryResult:
    """Run a user query in the sandbox. Never raises for a bad query: see QueryResult.error."""
    refused = check_select(sql)
    if refused:
        return QueryResult(error=refused)
    if not Path(db_path).exists():
        return QueryResult(error=f"No practice database at {db_path}. Run: python -m tutor.datagen")

    con = duckdb.connect(str(db_path), read_only=True, config=_LOCKED_DOWN)
    timer = threading.Timer(timeout_sec, con.interrupt)
    start = time.perf_counter()
    timer.start()
    try:
        cur = con.execute(sql)
        columns = tuple(d[0] for d in cur.description or ())
        rows = cur.fetchmany(row_cap + 1)
    except duckdb.InterruptException:
        return QueryResult(error=f"Stopped after {timeout_sec:g} seconds. Look for a missing join "
                                 "condition (a cross join) or a filter that should come earlier.",
                           elapsed_ms=_ms(start))
    except duckdb.Error as exc:
        return QueryResult(error=str(exc).strip(), elapsed_ms=_ms(start))
    finally:
        timer.cancel()
        con.close()
    return QueryResult(columns=columns, rows=tuple(rows[:row_cap]),
                       truncated=len(rows) > row_cap, elapsed_ms=_ms(start))


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)
