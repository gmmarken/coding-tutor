# APIs and integrations

**Why it matters:** deployment roles live between systems. You'll be asked to explain APIs
to non-engineers and to design how data moves between two companies, out loud.

## The idea

- **An API** is a contract that lets one system ask another for data or actions. A **REST
  API** does it over HTTP: each kind of thing (customers, invoices) has a URL, the
  **endpoint**, and the **method** says what you want (GET reads; POST, PUT/PATCH and DELETE
  change things).
- **Auth** proves who's calling and limits what they can do: an **API key** (one secret per
  app) or **OAuth** (scoped tokens, often on a user's behalf, that can be revoked).
- **Responses** are usually JSON plus a **status code**: 2xx worked, 4xx the request was
  wrong, 5xx their side failed.
- **At scale:** **pagination** (results come in pages), **rate limits** (back off and
  retry), and **idempotency** (a retry mustn't create a duplicate).
- **Polling vs webhooks:** polling asks on a schedule ("anything new?"). A webhook is them
  calling *your* URL when something happens: faster and lighter, but you must verify it's
  really them, handle duplicates, and backfill anything you missed.

## Worked example

> "How would you sync a customer's CRM accounts into our platform every day?"

A structure that works for any integration question:

1. **Clarify:** which objects and fields, how fresh, which system wins a conflict.
2. **Access:** a least-privilege service account or OAuth app, with the secret in a vault.
3. **Mapping:** match IDs between the systems, transform fields, decide what happens to
   records that don't map.
4. **The run:** incremental ("changed since the last cursor"), with upserts on a stable
   external id so reruns are safe.
5. **Trust:** row counts and reconciliation after every run, alerts, and a way to replay a
   bad day. Name the usual failures: expired credentials, schema changes, rate limits.

## Traps

- **Jumping to tools** ("I'd use Zapier") before clarifying the need.
- **Forgetting the unhappy path:** retries, duplicates, missed events, partial failures.
- **Too much jargon for a business audience.** Start plain, then go technical if asked.

## Check yourself

1. Why does a webhook receiver need to be idempotent?
2. API key vs OAuth: when would you insist on OAuth?

## Answers

1. Senders retry, so the same event can arrive twice (or out of order). Deduplicate on the event id so processing it twice changes nothing.
2. When acting on behalf of individual users, or when you need narrow scopes and the ability to revoke access without rotating a shared secret.
