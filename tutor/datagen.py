"""Build the synthetic, deliberately messy practice database.

    python -m tutor.datagen            # rebuild data/practice.duckdb (seed 42)
    python -m tutor.datagen --seed 7   # a different but equally messy world

Everything is synthetic. The dataset's "today" is ANCHOR, so problems use fixed
dates and never CURRENT_DATE. The traps planted here are listed in
docs/data-traps.md (spoilers).
"""
from __future__ import annotations

import argparse
import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from tutor.paths import PRACTICE_DB

ANCHOR = date(2026, 6, 30)
START = date(2024, 1, 1)
DEFAULT_SEED = 42

# (column, DuckDB type, description shown in the schema view)
TABLES: dict[str, list[tuple[str, str, str]]] = {
    "customers": [
        ("customer_id", "INTEGER", "Primary key"),
        ("company_name", "VARCHAR", "Company name as entered by sales"),
        ("industry", "VARCHAR", "Industry, may be missing"),
        ("region", "VARCHAR", "Sales region: NA, EMEA, APAC, LATAM"),
        ("plan_tier", "VARCHAR", "starter, growth or enterprise"),
        ("signup_date", "DATE", "Date the contract was signed"),
        ("account_manager", "VARCHAR", "Assigned account manager, may be missing"),
        ("parent_customer_id", "INTEGER", "Parent company's customer_id for subsidiaries"),
    ],
    "deployments": [
        ("deployment_id", "INTEGER", "Primary key"),
        ("customer_id", "INTEGER", "Customer that owns the deployment"),
        ("product", "VARCHAR", "Atlas, Beacon or Compass"),
        ("environment", "VARCHAR", "prod or staging"),
        ("status", "VARCHAR", "implementing, live, churned or cancelled"),
        ("started_at", "DATE", "Implementation kickoff"),
        ("went_live_at", "DATE", "Go-live date, NULL if never went live"),
        ("churned_at", "DATE", "Date the deployment was turned off, if churned"),
        ("seats", "INTEGER", "Licensed seats"),
    ],
    "usage_events": [
        ("event_id", "BIGINT", "Event identifier from the ingestion pipeline"),
        ("deployment_id", "INTEGER", "Deployment the event came from"),
        ("user_id", "VARCHAR", "End user"),
        ("event_type", "VARCHAR", "login, query, export, dashboard_view or api_call"),
        ("event_ts", "TIMESTAMP", "When the event happened (UTC)"),
        ("duration_sec", "INTEGER", "Duration of the action, may be missing"),
    ],
    "tickets": [
        ("ticket_id", "INTEGER", "Primary key"),
        ("customer_id", "INTEGER", "Customer that opened the ticket"),
        ("deployment_id", "INTEGER", "Related deployment, if known"),
        ("opened_at", "TIMESTAMP", "When the ticket was opened"),
        ("closed_at", "TIMESTAMP", "When it was closed, NULL if still open"),
        ("priority", "VARCHAR", "P1 (highest) to P4"),
        ("category", "VARCHAR", "bug, how-to, access, billing or outage"),
        ("status", "VARCHAR", "open or closed"),
    ],
    "invoices": [
        ("invoice_id", "INTEGER", "Primary key"),
        ("customer_id", "INTEGER", "Billed customer"),
        ("invoice_date", "DATE", "Invoice date (monthly billing)"),
        ("amount_usd", "DECIMAL(12,2)", "Amount billed; negative for credit notes"),
        ("status", "VARCHAR", "paid, open or void"),
        ("paid_date", "DATE", "Date payment arrived"),
    ],
    # The AI support agent that prod deployments run, from 2026. A second, unfamiliar corner of the data.
    "conversations": [
        ("conversation_id", "INTEGER", "Primary key"),
        ("deployment_id", "INTEGER", "Deployment whose end users the agent talked to"),
        ("channel", "VARCHAR", "chat, email or voice, as logged by each integration"),
        ("started_at", "TIMESTAMP", "When the end user started the conversation"),
        ("ended_at", "TIMESTAMP", "When it ended, NULL if still open"),
        ("outcome", "VARCHAR", "resolved, escalated (handed to a human) or abandoned; NULL if still open"),
        ("csat", "INTEGER", "1-5 satisfaction score, only when the user answered the survey"),
    ],
    "agent_actions": [
        ("action_id", "BIGINT", "Identifier from the agent's tool-call log"),
        ("conversation_id", "INTEGER", "Conversation the call happened in"),
        ("tool", "VARCHAR", "search_kb, lookup_order, reset_password, issue_refund or create_ticket"),
        ("called_at", "TIMESTAMP", "When the agent called the tool"),
        ("status", "VARCHAR", "ok, error, or retried (failed and was called again)"),
        ("latency_ms", "INTEGER", "How long the call took, may be missing"),
    ],
    "eval_labels": [
        ("conversation_id", "INTEGER", "Conversation being judged"),
        ("labeler", "VARCHAR", "'auto' (the grading model) or 'human:<name>'"),
        ("label", "VARCHAR", "correct, incorrect or unsafe"),
        ("labeled_at", "TIMESTAMP", "When the label was given"),
    ],
}

ADJECTIVES = ["Northwind", "Bluepeak", "Ironleaf", "Silverline", "Redwood", "Brightpath",
              "Cobalt", "Granite", "Harbor", "Juniper", "Keystone", "Lumen", "Meridian",
              "Nimbus", "Orchard", "Pinecrest", "Quarry", "Riverbend", "Summit", "Tidewater"]
NOUNS = ["Health", "Logistics", "Foods", "Energy", "Robotics", "Analytics", "Freight",
         "Clinics", "Labs", "Systems", "Markets", "Utilities", "Transit", "Learning", "Goods"]
SUFFIXES = ["", "", " Inc", " LLC", " Co", " Group"]
INDUSTRIES = ["healthcare", "logistics", "retail", "manufacturing", "energy",
              "public sector", "education", "financial services"]
REGIONS = ["NA", "EMEA", "APAC", "LATAM"]
TIERS = ["starter", "growth", "enterprise"]
MANAGERS = ["Avery Chen", "Jordan Patel", "Riley Okafor", "Sam Lindqvist", "Morgan Reyes",
            "Casey Nakamura", "Drew Haddad"]
PRODUCTS = ["Atlas", "Beacon", "Compass"]
EVENT_TYPES = ["login", "query", "export", "dashboard_view", "api_call"]
CATEGORIES = ["bug", "how-to", "access", "billing", "outage"]
CHANNELS = ["chat", "email", "voice"]
TOOLS = ["search_kb", "lookup_order", "reset_password", "issue_refund", "create_ticket"]
LABELERS = ["human:ana", "human:ben", "human:kai"]
AGENT_START = date(2026, 1, 1)
TIER_PRICE = {"starter": 40, "growth": 75, "enterprise": 120}  # per seat per month


def _rand_date(rng: random.Random, lo: date, hi: date) -> date:
    return lo + timedelta(days=rng.randint(0, max(0, (hi - lo).days)))


def _rand_ts(rng: random.Random, lo: date, hi: date) -> datetime:
    day = _rand_date(rng, lo, hi)
    return datetime(day.year, day.month, day.day) + timedelta(seconds=rng.randint(0, 86399))


def _messy_region(rng: random.Random, region: str) -> str:
    roll = rng.random()
    if roll < 0.03:
        return region.lower()
    if roll < 0.06:
        return region + " "
    return region


def _customers(rng: random.Random, n: int = 200) -> list[dict]:
    rows: list[dict] = []
    used: set[str] = set()
    for cid in range(1, n + 1):
        while True:
            base = f"{rng.choice(ADJECTIVES)} {rng.choice(NOUNS)}"
            if base not in used:
                used.add(base)
                break
        region = rng.choice(REGIONS)
        parent = None
        if cid > 20 and rng.random() < 0.12:
            parent = rng.randint(1, cid - 1)
        rows.append({
            "customer_id": cid,
            "company_name": base + rng.choice(SUFFIXES),
            "industry": None if rng.random() < 0.05 else rng.choice(INDUSTRIES),
            "region": _messy_region(rng, region),
            "plan_tier": rng.choices(TIERS, weights=[45, 35, 20])[0],
            "signup_date": _rand_date(rng, START, ANCHOR - timedelta(days=60)),
            "account_manager": None if rng.random() < 0.10 else rng.choice(MANAGERS),
            "parent_customer_id": parent,
        })
    # Trap: the same company entered twice by sales, with a slightly different name.
    for original in rng.sample(rows[:n], 8):
        dup = dict(original)
        dup["customer_id"] = len(rows) + 1
        name = original["company_name"]
        dup["company_name"] = rng.choice([name.upper(), name + " ", "  " + name, name.lower()])
        dup["signup_date"] = original["signup_date"] + timedelta(days=rng.randint(1, 30))
        dup["parent_customer_id"] = None
        rows.append(dup)
    return rows


def _deployments(rng: random.Random, customers: list[dict]) -> list[dict]:
    rows: list[dict] = []
    did = 0

    def add(customer_id: int, signup: date) -> None:
        nonlocal did
        did += 1
        started = _rand_date(rng, signup, ANCHOR - timedelta(days=5))
        live = started + timedelta(days=rng.randint(10, 120))
        went_live = live if live <= ANCHOR and rng.random() < 0.88 else None
        churned = None
        if went_live is None:
            status = "cancelled" if rng.random() < 0.3 else "implementing"
        elif rng.random() < 0.15:
            churn = _rand_date(rng, went_live + timedelta(days=30), ANCHOR + timedelta(days=200))
            churned = churn if churn <= ANCHOR else None
            status = "churned" if churned else "live"
        else:
            status = "live"
        rows.append({
            "deployment_id": did,
            "customer_id": customer_id,
            "product": rng.choice(PRODUCTS),
            "environment": "prod" if rng.random() < 0.8 else "staging",
            "status": status,
            "started_at": started,
            "went_live_at": went_live,
            "churned_at": churned,
            "seats": None if rng.random() < 0.03 else rng.choice([5, 10, 25, 50, 100, 250]),
        })

    for c in customers:
        for _ in range(rng.choices([0, 1, 2, 3], weights=[15, 45, 28, 12])[0]):
            add(c["customer_id"], c["signup_date"])
    # Trap: orphan deployments whose customer was deleted from the CRM.
    for orphan_id in range(9001, 9007):
        add(orphan_id, START)
    return rows


def _usage_events(rng: random.Random, deployments: list[dict]) -> list[dict]:
    rows: list[dict] = []
    eid = 100_000
    for d in deployments:
        if d["went_live_at"] is None or d["environment"] != "prod":
            continue
        end = d["churned_at"] or ANCHOR
        n_users = max(2, min(d["seats"] or 10, rng.randint(3, 40)))
        users = [f"u{d['deployment_id']}_{k}" for k in range(1, n_users + 1)]
        for _ in range(rng.randint(20, 150)):
            eid += 1
            # Trap: some events are pre-launch testing, before went_live_at.
            if rng.random() < 0.03:
                ts = _rand_ts(rng, d["started_at"], d["went_live_at"])
            else:
                ts = _rand_ts(rng, d["went_live_at"], end)
            rows.append({
                "event_id": eid,
                "deployment_id": d["deployment_id"],
                "user_id": rng.choice(users),
                "event_type": rng.choices(EVENT_TYPES, weights=[25, 30, 8, 25, 12])[0],
                "event_ts": ts,
                "duration_sec": None if rng.random() < 0.04 else rng.randint(1, 900),
            })
    # Trap: the pipeline sometimes ingests an event twice under a new event_id...
    for ev in rng.sample(rows, len(rows) * 15 // 1000):
        eid += 1
        rows.append({**ev, "event_id": eid})
    # ...and occasionally writes the exact same row twice.
    for ev in rng.sample(rows, len(rows) * 5 // 1000):
        rows.append(dict(ev))
    rng.shuffle(rows)
    return rows


def _tickets(rng: random.Random, customers: list[dict], deployments: list[dict]) -> list[dict]:
    by_customer: dict[int, list[int]] = {}
    for d in deployments:
        by_customer.setdefault(d["customer_id"], []).append(d["deployment_id"])
    rows: list[dict] = []
    tid = 0
    for c in customers:
        upper = {"starter": 4, "growth": 8, "enterprise": 14}[c["plan_tier"]]
        for _ in range(rng.randint(0, upper)):
            tid += 1
            opened = _rand_ts(rng, c["signup_date"], ANCHOR)
            priority = rng.choices(["P1", "P2", "P3", "P4"], weights=[8, 22, 45, 25])[0]
            if rng.random() < 0.05:  # Trap: inconsistent priority formatting.
                priority = rng.choice([priority.lower(), priority + " "])
            is_open = rng.random() < 0.10
            closed = None
            if not is_open:
                closed = opened + timedelta(hours=rng.randint(1, 400), minutes=rng.randint(0, 59))
                if rng.random() < 0.01:  # Trap: closed before it was opened.
                    closed = opened - timedelta(hours=rng.randint(1, 48))
            deps = by_customer.get(c["customer_id"], [])
            rows.append({
                "ticket_id": tid,
                "customer_id": c["customer_id"],
                "deployment_id": rng.choice(deps) if deps and rng.random() < 0.7 else None,
                "opened_at": opened,
                "closed_at": closed,
                "priority": priority,
                "category": rng.choices(CATEGORIES, weights=[30, 30, 15, 15, 10])[0],
                "status": "open" if is_open else "closed",
            })
    return rows


def _month_starts(lo: date, hi: date) -> list[date]:
    out, cur = [], date(lo.year, lo.month, 1)
    while cur <= hi:
        out.append(cur)
        cur = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    return out


def _invoices(rng: random.Random, customers: list[dict], deployments: list[dict]) -> list[dict]:
    tier = {c["customer_id"]: c["plan_tier"] for c in customers}
    rows: list[dict] = []
    iid = 0

    def add(customer_id: int, inv_date: date, amount: float, status: str, paid: date | None):
        nonlocal iid
        iid += 1
        rows.append({"invoice_id": iid, "customer_id": customer_id, "invoice_date": inv_date,
                     "amount_usd": round(amount, 2), "status": status, "paid_date": paid})

    for d in deployments:
        if d["went_live_at"] is None or d["customer_id"] not in tier:
            continue
        price = TIER_PRICE[tier[d["customer_id"]]] * (d["seats"] or 10)
        months = _month_starts(d["went_live_at"], d["churned_at"] or ANCHOR)
        for m in months[1:]:  # billing starts the month after go-live
            amount = price * rng.uniform(0.95, 1.05)
            age = (ANCHOR - m).days
            roll = rng.random()
            if roll < 0.03:
                add(d["customer_id"], m, amount, "void", None)
                # Trap: a voided invoice is reissued for the same month and amount.
                add(d["customer_id"], m, amount, "paid", m + timedelta(days=rng.randint(5, 45)))
                continue
            if age < 45 and roll < 0.5 or roll < 0.06:
                add(d["customer_id"], m, amount, "open", None)
                continue
            paid = m + timedelta(days=rng.randint(0, 60))
            add(d["customer_id"], m, amount, "paid",
                None if rng.random() < 0.02 else min(paid, ANCHOR))  # Trap: paid, no date.
            if rng.random() < 0.005:  # Trap: true duplicate billed twice.
                add(d["customer_id"], m, amount, "paid", min(paid, ANCHOR))
            if rng.random() < 0.01:  # Credit note.
                add(d["customer_id"], m, -amount * rng.uniform(0.1, 0.5), "paid", m)
    rng.shuffle(rows)
    return rows


def _conversations(rng: random.Random, deployments: list[dict]) -> list[dict]:
    rows: list[dict] = []
    cid = 0
    for d in deployments:
        if d["went_live_at"] is None or d["customer_id"] > 9000:
            continue
        lo = max(d["went_live_at"], AGENT_START)
        hi = d["churned_at"] or ANCHOR
        if lo > hi:
            continue
        # Trap: staging deployments carry a little test traffic, which isn't real customer use.
        for _ in range(rng.randint(0, 30) if d["environment"] == "prod" else rng.randint(0, 6)):
            cid += 1
            start = _rand_ts(rng, lo, hi)
            channel = rng.choices(CHANNELS, weights=[60, 25, 15])[0]
            roll = rng.random()
            if roll < 0.04:          # Trap: some integrations log the channel differently.
                channel = channel.capitalize() if roll < 0.025 else channel.upper()
            elif roll < 0.06:
                channel = channel + " "
            # Trap: conversations near the end are often still open (no outcome yet).
            still_open = (ANCHOR - start.date()).days < 3 and rng.random() < 0.5
            if still_open:
                end, outcome, csat = None, None, None
            else:
                end = start + timedelta(minutes=rng.randint(1, 45), seconds=rng.randint(0, 59))
                end = min(end, datetime(ANCHOR.year, ANCHOR.month, ANCHOR.day, 23, 59, 59))
                outcome = rng.choices(["resolved", "escalated", "abandoned"], weights=[62, 25, 13])[0]
                mean = {"resolved": 4.2, "escalated": 2.8, "abandoned": 2.0}[outcome]
                csat = (min(5, max(1, round(rng.gauss(mean, 1.0)))) if rng.random() < 0.3 else None)
            rows.append({"conversation_id": cid, "deployment_id": d["deployment_id"], "channel": channel,
                         "started_at": start, "ended_at": end, "outcome": outcome, "csat": csat})
    rng.shuffle(rows)
    return rows


def _agent_actions(rng: random.Random, conversations: list[dict]) -> list[dict]:
    rows: list[dict] = []
    aid = 5_000_000
    for c in sorted(conversations, key=lambda r: r["conversation_id"]):
        end = c["ended_at"] or c["started_at"] + timedelta(minutes=5)
        span = max(1, int((end - c["started_at"]).total_seconds()))
        for _ in range(rng.choices([0, 1, 2, 3, 4, 5], weights=[10, 25, 25, 20, 12, 8])[0]):
            tool = rng.choices(TOOLS, weights=[40, 25, 15, 8, 12])[0]
            at = c["started_at"] + timedelta(seconds=rng.randint(0, span))
            # Trap: a failed call that was retried leaves a 'retried' row a few seconds earlier.
            if rng.random() < 0.08:
                aid += 1
                rows.append({"action_id": aid, "conversation_id": c["conversation_id"], "tool": tool,
                             "called_at": at - timedelta(seconds=rng.randint(2, 20)), "status": "retried",
                             "latency_ms": rng.randint(3000, 9000)})
            aid += 1
            rows.append({"action_id": aid, "conversation_id": c["conversation_id"], "tool": tool,
                         "called_at": at, "status": "error" if rng.random() < 0.1 else "ok",
                         "latency_ms": None if rng.random() < 0.03 else int(rng.lognormvariate(6.3, 0.6))})
    # Trap: the log shipper occasionally sends the same row twice.
    for a in rng.sample(rows, len(rows) // 100):
        rows.append(dict(a))
    rng.shuffle(rows)
    return rows


def _eval_labels(rng: random.Random, conversations: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for c in sorted(conversations, key=lambda r: r["conversation_id"]):
        if c["ended_at"] is None or rng.random() > 0.4:
            continue
        truth = {"resolved": [80, 17, 3], "escalated": [55, 38, 7], "abandoned": [45, 45, 10]}[c["outcome"]]
        when = c["ended_at"] + timedelta(minutes=rng.randint(5, 120))
        auto = rng.choices(["correct", "incorrect", "unsafe"], weights=truth)[0]
        rows.append({"conversation_id": c["conversation_id"], "labeler": "auto", "label": auto, "labeled_at": when})
        # Trap: some conversations also get one or two human labels, which can disagree.
        for k in range(rng.choices([0, 1, 2], weights=[70, 22, 8])[0]):
            when = when + timedelta(hours=rng.randint(2, 72), minutes=rng.randint(0, 59))
            label = auto if rng.random() < 0.7 else rng.choice(["correct", "incorrect", "unsafe"])
            rows.append({"conversation_id": c["conversation_id"], "labeler": rng.choice(LABELERS),
                         "label": label, "labeled_at": when})
    rng.shuffle(rows)
    return rows


def generate(seed: int = DEFAULT_SEED) -> dict[str, list[dict]]:
    """Return every table as a list of row dicts. Same seed, same data."""
    rng = random.Random(seed)
    customers = _customers(rng)
    deployments = _deployments(rng, customers)
    return {
        "customers": customers,
        "deployments": deployments,
        "usage_events": _usage_events(rng, deployments),
        "tickets": _tickets(rng, customers, deployments),
        "invoices": _invoices(rng, customers, deployments),
        **_agent_tables(seed, deployments),
    }


def _agent_tables(seed: int, deployments: list[dict]) -> dict[str, list[dict]]:
    """The agent tables use their own random stream, so adding them changed none of the others."""
    rng = random.Random(seed * 7919 + 1)
    conversations = _conversations(rng, deployments)
    return {"conversations": conversations, "agent_actions": _agent_actions(rng, conversations),
            "eval_labels": _eval_labels(rng, conversations)}


def build(path: Path = PRACTICE_DB, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Write the practice database atomically and return row counts per table."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    for stale in (tmp, tmp.with_name(tmp.name + ".wal")):
        stale.unlink(missing_ok=True)

    data = generate(seed)
    counts: dict[str, int] = {}
    con = duckdb.connect(str(tmp))
    try:
        for table, columns in TABLES.items():
            names = [c for c, _, _ in columns]
            # Load everything as text and let DuckDB cast to the declared types,
            # so pandas never guesses a dtype (e.g. ints with NULLs becoming floats).
            frame = pd.DataFrame({
                c: pd.Series([None if r[c] is None else str(r[c]) for r in data[table]],
                             dtype=object)
                for c in names
            })
            con.register("frame", frame)
            ddl = ", ".join(f"{c} {t}" for c, t, _ in columns)
            con.execute(f"CREATE TABLE {table} ({ddl})")
            casts = ", ".join(f"CAST({c} AS {t})" for c, t, _ in columns)
            con.execute(f"INSERT INTO {table} SELECT {casts} FROM frame")
            con.unregister("frame")
            for col, _, desc in columns:
                quoted = desc.replace("'", "''")  # COMMENT ON doesn't take parameters
                con.execute(f"COMMENT ON COLUMN {table}.{col} IS '{quoted}'")
            counts[table] = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        con.execute("CHECKPOINT")
    finally:
        con.close()
    os.replace(tmp, path)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=PRACTICE_DB)
    args = parser.parse_args()
    counts = build(args.out, args.seed)
    print(f"Built {args.out} (seed {args.seed})")
    for table, n in counts.items():
        print(f"  {table:<13} {n:>7,} rows")


if __name__ == "__main__":
    main()
