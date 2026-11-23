from __future__ import annotations

import duckdb

from tutor import datagen


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def test_same_seed_same_data():
    assert datagen.generate(42) == datagen.generate(42)
    assert datagen.generate(42) != datagen.generate(7)


def test_schema_matches_table_definitions(con):
    for table, columns in datagen.TABLES.items():
        actual = con.execute(
            "SELECT column_name, data_type FROM duckdb_columns() "
            "WHERE table_name = ? ORDER BY column_index", [table]).fetchall()
        assert actual == [(c, t) for c, t, _ in columns], table
        assert scalar(con, f"SELECT count(*) FROM {table}") > 0


def test_nothing_after_anchor_date(con):
    anchor = datagen.ANCHOR.isoformat()
    assert scalar(con, f"SELECT count(*) FROM usage_events WHERE event_ts >= DATE '{anchor}' + 1") == 0
    assert scalar(con, f"SELECT count(*) FROM invoices WHERE invoice_date > DATE '{anchor}'") == 0
    assert scalar(con, f"SELECT count(*) FROM deployments WHERE went_live_at > DATE '{anchor}'") == 0


def test_planted_traps_exist(con):
    traps = {
        "customers with no deployment": """SELECT count(*) FROM customers c WHERE NOT EXISTS
            (SELECT 1 FROM deployments d WHERE d.customer_id = c.customer_id)""",
        "orphan deployments": """SELECT count(*) FROM deployments d WHERE NOT EXISTS
            (SELECT 1 FROM customers c WHERE c.customer_id = d.customer_id)""",
        "messy regions": "SELECT count(*) FROM customers WHERE region NOT IN ('NA','EMEA','APAC','LATAM')",
        "duplicate companies": """SELECT count(*) FROM (SELECT lower(trim(company_name)) FROM customers
            GROUP BY 1 HAVING count(*) > 1)""",
        "subsidiaries": "SELECT count(*) FROM customers WHERE parent_customer_id IS NOT NULL",
        "missing industry": "SELECT count(*) FROM customers WHERE industry IS NULL",
        "exact duplicate events": """SELECT (SELECT count(*) FROM usage_events)
            - (SELECT count(*) FROM (SELECT DISTINCT * FROM usage_events))""",
        "re-ingested events": """SELECT count(*) FROM (SELECT deployment_id, user_id, event_type, event_ts
            FROM usage_events GROUP BY ALL HAVING count(DISTINCT event_id) > 1)""",
        "pre-launch events": """SELECT count(*) FROM usage_events e JOIN deployments d USING (deployment_id)
            WHERE e.event_ts < d.went_live_at""",
        "closed before opened": "SELECT count(*) FROM tickets WHERE closed_at < opened_at",
        "messy priority": "SELECT count(*) FROM tickets WHERE priority NOT IN ('P1','P2','P3','P4')",
        "credit notes": "SELECT count(*) FROM invoices WHERE amount_usd < 0",
        "paid without date": "SELECT count(*) FROM invoices WHERE status = 'paid' AND paid_date IS NULL",
        "voided invoices": "SELECT count(*) FROM invoices WHERE status = 'void'",
    }
    missing = [name for name, sql in traps.items() if scalar(con, sql) == 0]
    assert not missing, f"traps missing from the data: {missing}"


def test_rebuild_replaces_practice_db_and_leaves_attempts_alone(tmp_path):
    practice = tmp_path / "practice.duckdb"
    attempts = tmp_path / "attempts.duckdb"
    with duckdb.connect(str(attempts)) as a:
        a.execute("CREATE TABLE attempts AS SELECT 1 AS attempt_id")
    before = attempts.read_bytes()

    datagen.build(practice, seed=1)
    datagen.build(practice, seed=2)

    assert attempts.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["attempts.duckdb", "practice.duckdb"]
