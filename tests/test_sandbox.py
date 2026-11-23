from __future__ import annotations

import pytest

from tutor.sandbox import check_select, run_query


@pytest.mark.parametrize("sql", [
    "SELECT 1",
    "with x as (select 1 as a) select a from x",
    "DESCRIBE customers",
    "SUMMARIZE invoices",
    "SELECT * FROM customers -- trailing comment",
    "SELECT 1;",
])
def test_select_like_queries_are_allowed(sql):
    assert check_select(sql) is None


@pytest.mark.parametrize("sql, reason", [
    ("", "Write a query"),
    ("DROP TABLE customers", "not DROP"),
    ("INSERT INTO customers (customer_id) VALUES (1)", "not INSERT"),
    ("UPDATE customers SET region = 'NA'", "not UPDATE"),
    ("COPY customers TO 'out.csv'", "not COPY"),
    ("ATTACH 'other.duckdb'", "not ATTACH"),
    ("SET threads = 64", "not SET"),
    ("SELECT 1; SELECT 2", "one statement"),
    ("SELECT 1; DROP TABLE customers", "one statement"),
    ("SELEC 1", "Syntax error"),
])
def test_everything_else_is_refused(sql, reason):
    assert reason in check_select(sql)


def test_runs_a_query(practice_db):
    r = run_query("SELECT customer_id, region FROM customers ORDER BY customer_id LIMIT 3", practice_db)
    assert r.ok and r.columns == ("customer_id", "region") and len(r.rows) == 3 and not r.truncated


@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_csv('/etc/hosts')",
    "SELECT * FROM read_text('README.md')",
])
def test_no_file_access_from_inside_a_select(practice_db, sql):
    r = run_query(sql, practice_db)
    assert not r.ok and "Permission" in r.error


def test_the_sandbox_connection_itself_refuses_writes_and_unlocking(practice_db):
    # Second line of defence: even if check_select let something through, the connection
    # is read-only and its settings can't be changed.
    import duckdb
    from tutor.sandbox import _LOCKED_DOWN

    con = duckdb.connect(str(practice_db), read_only=True, config=_LOCKED_DOWN)
    try:
        with pytest.raises(duckdb.Error):
            con.execute("CREATE TABLE x AS SELECT 1")
        with pytest.raises(duckdb.Error):
            con.execute("SET enable_external_access = true")
    finally:
        con.close()


def test_runaway_query_is_stopped(practice_db):
    r = run_query("SELECT count(*) FROM range(100000000) a, range(100000) b", practice_db,
                  timeout_sec=0.3)
    assert not r.ok and "Stopped after" in r.error


def test_row_cap(practice_db):
    r = run_query("SELECT * FROM usage_events", practice_db, row_cap=100)
    assert r.ok and len(r.rows) == 100 and r.truncated


def test_sql_errors_come_back_as_messages(practice_db):
    r = run_query("SELECT nope FROM customers", practice_db)
    assert not r.ok and "nope" in r.error


def test_missing_database(tmp_path):
    r = run_query("SELECT 1", tmp_path / "missing.duckdb")
    assert not r.ok and "tutor.datagen" in r.error
