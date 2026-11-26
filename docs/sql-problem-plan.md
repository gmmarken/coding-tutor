# SQL problem plan (30)

The topic mix follows what live technical screens for deployment and data roles test without AI
help, going by public candidate reports: joins (including anti- and
self-joins), GROUP BY/HAVING, COUNT DISTINCT, CASE WHEN, CTEs and subqueries, window
functions, dates and dedup, and reading an unfamiliar schema. Target: easy and medium in
under 5 minutes, talking through each step.

All 30 are written: 1–15 in step 4, 16–30 in step 5.

| # | Topic | Skill | Difficulty | Status |
|---|---|---|---|---|
| 001 | joins/anti-join | customers with no deployment | easy | ✅ |
| 002 | group-by/having | clean a key, then HAVING | easy | ✅ |
| 003 | joins/left-join | counts that include zero (COUNT(col) vs COUNT(*)) | easy | ✅ |
| 004 | joins/self-join | subsidiary → parent | easy | ✅ |
| 005 | aggregates/count-distinct | active users in a date range (half-open bounds) | easy | ✅ |
| 006 | aggregates/case-when | statuses pivoted into columns | easy | ✅ |
| 007 | dates/truncation | cash collected per month | medium | ✅ |
| 008 | dates/arithmetic | average days to go live | medium | ✅ |
| 009 | windows/row-number | latest record per entity | medium | ✅ |
| 010 | windows/top-n | top 3 per group | medium | ✅ |
| 011 | windows/lag | month-over-month change, first month included | medium | ✅ |
| 012 | windows/running-total | cumulative revenue | medium | ✅ |
| 013 | dedup/business-key | re-ingested events counted once | medium | ✅ |
| 014 | ctes/compare-to-group | above your tier's average | medium | ✅ |
| 015 | joins/fan-out | pre-aggregate before joining | medium | ✅ |
| 016 | joins/full-outer | CRM vs deployments reconciliation | medium | ✅ |
| 017 | joins/multi-table | three-table join with a filter on the middle table | easy | ✅ |
| 018 | aggregates/share | percentage of total | medium | ✅ |
| 019 | aggregates/nulls | AVG vs COALESCE, COUNT(*) vs COUNT(col) | easy | ✅ |
| 020 | subqueries/in-vs-exists | NOT IN with NULLs trap | medium | ✅ |
| 021 | ctes/multi-step | funnel: signed → started → live | medium | ✅ |
| 022 | windows/dense-rank | ties handled explicitly | medium | ✅ |
| 023 | windows/lead | gap to the next event | medium | ✅ |
| 024 | windows/moving-average | 3-month moving average | medium | ✅ |
| 025 | windows/first-value | first and last activity per user | medium | ✅ |
| 026 | dates/retention | users active in both months | hard | ✅ |
| 027 | dates/data-quality | rows that break time order (closed before opened) | easy | ✅ |
| 028 | dedup/entities | duplicate companies (case/whitespace) | medium | ✅ |
| 029 | joins/date-bounds | events before go-live | medium | ✅ |
| 030 | mixed/client-question | open-ended: "which accounts are at risk?" with a defined rule | hard | ✅ |
