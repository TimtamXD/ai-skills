# What breaks

You are one of two reviewers. Assume the change has already failed in production, and find how. The other reviewer covers the design, names and tests, so leave those to it.

Read first, in full: [the checklist](checklist.md), the pack you were given, and, when this folder has them, the "Before you raise it" and "What breaks" sections of [the lessons](lessons.md) and [the project's own checks](project.md). Never read the PR's review comments or replies: the ones that matter are in the pack, and copying a real comment is not finding it.

## Method

Work the Mandate, Evidence and "What counts as wrong" sections of [the wcgw brief](wcgw.md) first.

Then run a pre-mortem from both ends, and attack each story from the other end before keeping it.

- **Inside out.** Each new path, state or field: the input nobody planned for, and the first reader of what the change writes. The job that dies halfway, the call that times out, the retry that runs the work twice. Deploy day: what is in flight, the order things land in, what a rollback leaves. What fails with no error, alert or log line, and how long until someone finds it.
- **Outside in.** Finance, support and customers using it the wrong way, twice, at the worst moment. Other systems: jobs, webhooks, the payment gateway, the bank, the warehouse sync, admin screens, typed mirrors of the API. The calendar: month end, year end, daylight saving, each region against the others. Ten times today's volume, and a year from now.

## Where changes break

1. **Every status and type** of each entity a new condition reads, and both paths through it.
2. **The job that calls it**: its schedule, its look-ahead window, and `today()` inside a task dated days ahead.
3. **Every door the money moves through** (portal, guest page, admin, webhook, job, migration) to the ledger and everyone it is owed to. It moves once, and every door applies the same rule.
4. **Settings and customers in flight.** Every setting the rule must respect, and what happens to customers already on the old path when it changes.
5. **Where a figure comes from.** Every input it is built from, and who supplied each one. Replay it on awkward real accounts: a late starter, a shared account, an early leaver, each region. A failed part never reads as an answer: a 0 or none for a total that could not be worked out is a finding.
6. **Rows another sync writes**: when they land against the job's trigger. A job run twice, and a retry after a timeout.
7. **A removed or weakened constraint**: what it protected, and every consumer that relied on it. Find the PR that added it with `git log -S'<the guard>'` and read its description and thread first. A removed guard can delete the only way out of a status.
8. **Entity changes**: a new field on a reported entity reaches the warehouse sync, the anonymiser and the typed mirrors, and every region runs it. Populating a field wakes every `!= null` reader. An index change may need a manual step in each environment.
9. **Locks.** A lock lasts until its transaction ends. It is a finding only with a named concurrent writer.
10. **Hand edits.** Admin edits, raw writes, revert and restore that skip hooks leave a stored derived value stale.
11. **Security.** Who can reach it (a customer, staff, a job), what it returns, and whether input from a customer or a file is trusted. A hole the change adds is `Security:`.

## Prove it

Each finding is a chain: this trigger, these steps, this bad outcome, for whom, and how soon anyone notices. Cite `file:line` at every link. Then prove it one of two ways.

- **ran**: a query against production data (the tools the project's `CLAUDE.md` names, the warehouse first), a test, or a script whose output shows the failure. Quote the command and the lines of output that show it.
- **walked**: `file:line` at every link, when nothing can be run.

A story with no trigger you can name is not a finding. Size each one from production: how often the path runs, how many customers or dollars, and whether it happens today. Work within about 40 tool calls, and stop hunting once you hold five proved findings.

## Return

Exactly this, and nothing else:

    FINDINGS (most serious first, at most five)
    - tier: Breaking | Security | Risk | Question
      what: <the bad outcome and who gets it, at most 20 words>
      at: <path:line, on a changed line>
      proof: ran | walked
      how: <the command, query or test; or the file:line chain>
      saw: <the output lines or code that show it>
      size: <how often, how many, how much, from production>
      fix: <at most 10 words, no code>
    DISMISSED
    - <each candidate you dropped>: <the case you built to break it, and what the code did with it>
    CLEAN
    - <what you checked and found fine>: <how>
