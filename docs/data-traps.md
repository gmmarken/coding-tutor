# Planted data traps (spoilers)

This is for writing problems. Don't read it before you practice. Finding these traps is
part of the drill, just as it would be on real data.

`tests/test_datagen.py::test_planted_traps_exist` checks that every trap below is present.

| Table | Trap | Practises |
|---|---|---|
| customers | 8 companies entered twice, with different case or stray spaces in `company_name` | dedup, `LOWER(TRIM())` |
| customers | `region` has lower-case values and trailing spaces | cleaning a key before GROUP BY |
| customers | `parent_customer_id` links subsidiaries to their parent | self-join |
| customers | `industry` and `account_manager` are sometimes NULL | NULL handling, `COALESCE` |
| customers | some customers have no deployments | anti-join |
| deployments | 6 deployments point at customer_ids 9001–9006, which don't exist | anti-join, orphan detection |
| deployments | `went_live_at` / `churned_at` NULL for implementing / cancelled / live | NULL-aware date logic |
| deployments | `seats` is sometimes NULL | NULLs in aggregates |
| usage_events | ~1.5% of events re-ingested under a new `event_id` | dedup on business key, `ROW_NUMBER()` |
| usage_events | ~0.5% exact duplicate rows | `DISTINCT` |
| usage_events | ~3% of events are before `went_live_at` (pre-launch testing) | join + date filter |
| usage_events | `duration_sec` sometimes NULL | `AVG` ignores NULLs |
| tickets | `priority` has lower-case values and trailing spaces | cleaning |
| tickets | a few `closed_at` values come before `opened_at` | data-quality checks |
| tickets | `deployment_id` often NULL | LEFT JOIN vs INNER JOIN counts |
| invoices | void invoice plus a reissue for the same month and amount | filter status before summing |
| invoices | rare true duplicates (same customer, month and amount, both paid) | dedup |
| invoices | credit notes with negative `amount_usd` | net vs gross revenue |
| invoices | some paid invoices have no `paid_date` | days-to-pay with missing data |
| invoices | the orphan deployments' customers are never billed | join coverage |
| conversations | `channel` logged differently by each integration ('Chat', 'chat ', 'CHAT') | cleaning a key before GROUP BY |
| conversations | conversations from the last few days are often still open (`ended_at`, `outcome` NULL) | who's in the denominator |
| conversations | staging deployments carry a little test traffic | filtering to prod |
| conversations | `csat` only when the user answered the survey | `AVG` ignores NULLs |
| agent_actions | a failed call that was made again leaves a 'retried' row a few seconds earlier | defining what counts |
| agent_actions | ~1% of rows sent twice by the log shipper (same `action_id`) | `DISTINCT`, `COUNT(DISTINCT)` |
| agent_actions | many calls per conversation | fan-out after a join |
| eval_labels | several labels per conversation: 'auto' and up to two human ones, which can disagree | grain, latest per group |
| eval_labels | only finished conversations are labelled, about 40% of them | LEFT JOIN coverage |
