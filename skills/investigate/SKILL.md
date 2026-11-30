---
name: investigate
description: Investigate a production issue or customer report using live production data. Use when asked to look into a bug report, a support ticket, unexplained behaviour, or "why did X happen" for a specific account, customer, or payment.
argument-hint: "[issue description or admin link]"
---

# Investigate a production issue

Answer empirical questions from production data, not by inferring from code. Code tells you what *should* happen; only the data tells you what *did* happen.

## Data sources, in the order to reach for them

The project's `CLAUDE.md`, and [sources.md](sources.md) in this folder when there is one, name the tool for each.

1. **The record's state and history.** Its live state, its audit trail (who changed what, when, through which action) and its job output. The audit trail is usually the fastest way to build a timeline of what actually happened to it.
2. **The reporting warehouse** for anything aggregate or historical. Select each row's admin link, when the warehouse keeps one, so findings are clickable. Key move: compare the affected record against the population (e.g. "did card adds work for other customers that day?") to split *systemic* from *one-off*.
3. **Request logs**: was an endpoint hit, and what did it throw. Query every region the change runs in. If a login has expired and needs the user, report it and continue with other sources rather than stalling.
4. **Anything else that holds production truth**: front-end analytics, the payment gateway's dashboard, the accounting system, email and SMS records. When you can't reach a source (no credentials, dashboard-only), say exactly what to look up and where instead of guessing.

## Method

- Build a timeline first: entity activity + related entities (refs) + logins/jobs around the incident window. Convert every claim in the report ("the customer tried on Thursday") into a verified timestamp or mark it unconfirmed.
- Read the relevant code path *after* you know what the data says, to explain the mechanism — search server handlers and the front-end flow end to end, including error handling and silent-failure paths.
- Distinguish what you **proved** from what remains **plausible**. State which discriminating evidence is still missing and which source would settle it.
- Quantify impact: how many entities/customers, how much money, how urgent. BigQuery makes this cheap — do it.
- End with admin `_link`s to the evidence, a root-cause statement (or the shortlist), the concrete next step, and the check that would have shown it before a customer did: a scheduled data check or a review-it lesson.
