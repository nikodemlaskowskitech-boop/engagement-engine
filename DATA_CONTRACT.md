# Data contract

What the engine needs to run on someone else's book of business: seven inputs,
their columns, what each column means, and which flags stop working without it.
Today `generate_events.py` writes the first six and the cockpit the seventh. A real team would export them from
their product analytics, CRM and CS tools instead, in this shape.

The rule of thumb: **the engine reads the CRM, it doesn't replace it.** Facts the
pipeline creates (actions, "covered by the QBR") go in its own action log, never
back into these inputs.

Before the first run on new data, check it: `python check_inputs.py <folder>`
reads every input below, reports what's missing or broken in plain English,
and ends with what the engine can and can't do with that data.

## At a glance

| Input | File | Required? | Without it |
| --- | --- | --- | --- |
| Product events | `data/events/*.jsonl` | Yes | Nothing runs |
| CRM accounts | `data/crm_accounts.csv` | Yes | Nothing runs (accounts with events but no row show as Handoff gap) |
| CS team | `data/cs_team.csv` | Yes, if any tier has people | Tasks can't name an owner or a manager; no escalations, no team report |
| Engagement history | `data/engagement/*.jsonl` | No | No journeys, no time to action, no "last touch"; flags still work |
| Onboarding holdout | `data/onboarding_holdout.csv` | No | Everyone gets onboarding emails; no welcomed vs. control report |
| Renewal outcomes | `data/renewal_outcomes.csv` | No | No backtest (recall, precision, warning time) |
| Renewal history | `data/renewal_history.csv` | No | GRR and NRR count churn only: no downsell or expansion before today's ARR |
| ARR bridge, the year before | `data/arr_bridge_history.csv` | No | No year-before comparison on the business case |
| Cockpit decisions | `data/cockpit_decisions.json` | No | Managers can't reassign tasks or approve hand-backs from the cockpit (Slack still can); renewal forecasts stay in the cockpit only |

## 1. Product events

One JSON object per line, one file per day (any file name ending `.jsonl`).
Timestamps in UTC. The schema is declared in `cairnpath_db.py`, so a file that
breaks it fails loudly instead of quietly.

| Field | Type | Meaning |
| --- | --- | --- |
| event_id | text | Unique per event (a UUID) |
| event_name | text | What happened (list below) |
| event_type | text | `product` (a person did it) or `system` (the platform reports it) |
| timestamp | ISO 8601, UTC | When it happened |
| account_id | text | The customer account; must match the CRM |
| user_id | text | Product events only: who did it. Pseudonymous IDs are fine |
| properties | object | Per event, below |
| context | object | Optional (SDK version, source); not used by the flags |

Events the flags read:

| event_name | Used for | If missing |
| --- | --- | --- |
| `daily_event_volume` (properties.event_count) | Utilisation: the basis of churn, Shelfware and expansion | Required |
| `sdk_installed` | Activation: when the customer went live | Activation can't say Activated or Stalled |
| any product event with a user_id | Active users: activation, churn breadth, expansion breadth, champions | Required |
| `ingestion_error` (properties.error_code) | "Technical check first" on churn | That push to Act is off |
| `experiment_launched` | Underused add-ons in the QBR pack | An experiments add-on always reads as unused |
| `cohort_created`, `dashboard_shared` (properties.viewers: how many people it went to, optional) | Growth hooks (whitespace, 25 Nov 2026, being built): the behaviour that comes before an add-on, a dashboard read by many who never log in | No hook from them: no growth line (no hook, no pitch) |

Go-live is never sent: it's the first event we see from the account.

Example:
```json
{"event_id": "524dbd76-33c7-4f58-abf0-493343b30489", "event_name": "sdk_installed", "event_type": "product", "timestamp": "2026-07-24T16:04:43Z", "account_id": "acc_203", "user_id": "acc_203_usr_01", "properties": {}, "context": {"sdk_version": "2.1.0"}}
{"event_id": "abd1b84d-0976-41e4-af25-453290fa8066", "event_name": "daily_event_volume", "event_type": "system", "timestamp": "2026-10-18T07:00:11Z", "account_id": "acc_299", "user_id": null, "properties": {"event_count": 16879}}
```

## 2. CRM accounts

One row per account, CSV with a header.

| Column | Type | Required? | Meaning |
| --- | --- | --- | --- |
| account_id | text | Yes | Same ID as in the events |
| account_name | text | Yes | Shown on every task |
| tier | text | Yes | `Enterprise`, `Scale` or `Self-service`; decides routing |
| region | text | Yes | Sub-region; for reports and the local email hour |
| contract_start | date | Yes | Activation window starts here |
| renewal_date | date | Yes | Expansion and Shelfware timing ("renewal in 8 weeks"). Write it YYYY-MM-DD: a row the engine can't read (26/06/2027) shows "Renewal date unreadable" and loses its renewal timing, never the whole column |
| contracted_events | number | Yes | Annual committed volume: the bottom of the utilisation sum. Empty or unreadable on a row = that account shows "No contract volume" (data missing) and gets no usage flags; the run goes on |
| add_ons | text | No | Paid add-ons, e.g. `experiments`; for the QBR pack |
| csm_owner | text | Enterprise | The named CSM's owner_id; empty = "No CSM assigned" |
| cs_pool | text | Scale | The pool's owner_id: the regional queue its tasks go to |
| pool_owner | text | No | A Scale account's named owner (a pool member's owner_id): their forecasts, next steps and My book. Tasks still go to the pool queue. Empty = the pool owns it |
| last_qbr_date | date | No | QBR overdue |
| next_qbr_date | date | No | QBR coming up, and QBR first |
| arr | number | No | Annual recurring revenue (some CRMs call it annual order value). Missing = estimated from contracted volume x the list price in settings.toml [money], marked as an estimate. Name the column in [money] arr_column |
| status | text | No | `active` (or empty) or `churned`: a customer that left at its renewal (its `renewal_date` is the day it left). Churned accounts are on no page and raise no flag, but their events stay in the history, so they aren't mistaken for a handoff gap. Missing column = everyone active |
| customer_since | date | No | When the account first signed (a renewal keeps it). The trends (history.py) count an account in the book from this day. Missing = from the current term's `contract_start`, so a renewed account counts only from its latest renewal |
| csm_since | date | No | When the current CSM took the account (a CRM's owner-field history). The trends count an Enterprise account as "no CSM" before this day. Missing = it always had one |

Example:
```csv
account_id,account_name,tier,region,contract_start,renewal_date,contracted_events,add_ons,csm_owner,cs_pool,last_qbr_date,next_qbr_date,arr
acc_003,Driftwood Banking,Enterprise,UK&I,2026-02-10,2027-02-10,300000000,experiments,csm_anna,,2026-07-01,2026-10-26,135000
```

## 3. CS team

| Column | Meaning |
| --- | --- |
| owner_id | Matches csm_owner / cs_pool / pool_owner in the CRM |
| owner_name | Shown on tasks |
| owner_type | `csm`, `pool` (a regional queue) or `member` (a person in a pool) |
| region | The region they sit in: their team. Not always the region of their accounts (a CSM can cover a customer elsewhere) |
| manager | Who gets the escalations (e.g. `mgr_james`) |
| pool | Optional. For a `member`: the pool they work in (e.g. `pool_uki`) |

```csv
owner_id,owner_name,owner_type,region,manager,pool
csm_anna,Anna Whitfield,csm,UK&I,mgr_james,
pool_uki,UK&I Scale team,pool,UK&I,mgr_james,
pm_priya,Priya Shah,member,UK&I,mgr_james,pool_uki
```

## 4. Engagement history (optional)

Same JSON shape as the events, `event_type` = `engagement`. This is what CS did
and how customers responded; the pipeline appends to it (emails it sends,
Slack clicks), so it grows over time.

This is usually the hardest input to get. In most companies the CRM holds it,
but sales-shaped: emails auto-logged by a plugin, calls as generic "activities",
no topic, no outcome. Good enough to start: **meetings and emails with account,
date and owner**, plus a topic where one exists (often from the activity subject
or type). Without a topic, journeys still work, but time to action can't tell a
churn call from a check-in. Going forward, the pipeline's own actions and Slack
clicks write proper engagement events, so the history gets better every day the
engine runs.

| event_name | properties | Meaning |
| --- | --- | --- |
| `email_sent` | owner_id, topic | An email went out (`automated` or a person) |
| `email_opened` | owner_id, topic | The customer opened it (user_id = who) |
| `workshop_attended` | owner_id, topic | A customer user attended |
| `meeting_held` | owner_id, topic (+ outcome, note, slack_user from Slack; the demo generator writes outcome and note too, 18 Nov 2026) | A call or meeting took place |
| `task_claimed` | owner_id, topic, slack_user | Someone took a task in Slack |
| `task_assigned` | owner_id (the new owner), topic (the flag), status, manager | A manager gave a task to someone else in the cockpit |
| `handback_approved` | owner_id (the manager), topic `handback`, slack_user or manager | A manager approved handing a follow-up back to the pool |
| `next_step_set` | owner_id (who), topic `next_step`, status (call, qbr, email, internal), due (date), note, outcome (owner or manager), intended (what it should achieve: [work] intended_outcomes, optional) | The next step planned on an account ("action planned"). Internal |
| `recommendation_declined` | owner_id (who; from Slack: the task's owner, slack_user = who clicked), topic (the flag), status (its status), outcome (the reason: [work] decline_reasons), due (snooze date, for "later"), note (required for "other") | A flag's to-do judged not needed (22 Nov 2026). It leaves My work while the flag keeps that status, or until the snooze date. Internal |
| `outcome_checked` | owner_id (who), topic `outcome_check`, intended (the aim), status (yes, partly, no: [work] outcome_results), note, outcome (owner or manager) | Did a next step achieve its aim, answered by its owner; the team lead sees it, nothing to approve (22 Nov 2026). Internal |
| `commitment_made` | owner_id (who), topic `commitment`, note (what was promised, up to 200 characters), due (by when), outcome (where: [work] commitment_sources; empty from Slack = meeting), status (the document it was tracked from: E2, C1), slack_user | A promise to the customer (22 Nov 2026): from the Slack call form's optional "We committed to…", or tracked in the cockpit (added, or from a possible promise in the documents). Internal |
| `commitment_closed` | owner_id (who), topic (the commitment's event id), status (kept or dropped: [work] commitment_results), note | How a promise ended. Open past its date = late, worked out on the page. Internal |
| `forecast_set` | owner_id (who), topic `renewal_forecast`, amount (what will renew), confidence (probable, best_case, at_risk; since 11 Dec 2026), status (what the amount means: renew, downsize, churn, expand), note (reason), outcome (owner or manager) | An owner or their manager set the account's renewal forecast, due 90 days before every renewal ([money] forecast_due_days). Only one made in the account's current term counts (an older one was about the last renewal). Internal: never a customer touch |

Topics that matter: `getting_started` (journeys), `churn_call`, `growth_call`,
`activation_call` (time to action), `qbr` (QBR first and slips), `check_in`.
`context.source` says who wrote the row: `cs_history`, `actions.py`, `slack` or `cockpit`.

## 5. Onboarding holdout (optional)

The control group of the onboarding programme: these accounts get no onboarding
emails, so the welcomed vs. control report can measure the effect.

```csv
account_id,held_out_since
acc_074,2026-08-09
```

## 6. Renewal outcomes (optional, for the backtest)

Optional column `renewal_arr`: what the account renewed at (0 if it churned).
With it, the backtest compares the ARR the data put at risk, and the owners'
forecasts, with the ARR really lost. Without it, only the counts.

Optional column `reason` (22 Nov 2026): the closed-lost reason on a churned or
downsized renewal, in the CRM's own words (the demo: moved to a competitor,
champion left, budget cut, never rolled out, smaller scope, acquired). With it,
"Did it work?" shows why accounts left and which reasons the flags saw coming.
Empty on renewals that weren't lost.

What happened at each renewal: the CRM's closed renewals, exported. Without it
the engine still runs; you just can't measure how well the flags predict.

```csv
account_id,renewal_date,outcome
acc_003,2027-02-10,downsized
```

`outcome` is one of `renewed`, `expanded`, `downsized`, `churned`.

## 6b. Renewal history (optional, for GRR and NRR)

The closed renewals inside the data window, with the ARR before and after: the
same CRM export as the outcomes, for the past. retention.py works out each
account's ARR on any day from it (before a renewal: its `arr_before`; after the
last one: today's ARR in the CRM).

```csv
account_id,renewal_date,outcome,renewal_arr,arr_before
acc_154,2025-10-26,expanded,48000,34100
acc_514,2026-02-12,churned,0,22000
```

`outcome` is one of `renewed`, `expanded`, `downsized`, `churned`. A churned
account's `renewal_date` is the day it left (the CRM row has `status = churned`).

## 6c. The year before: finance's ARR bridge (optional)

The year before the data, top line only, as finance reports it: one row per
period (quarters in the demo), no accounts. The business case shows its GRR and
NRR next to this year's (1 - (churn + downsell) / starting ARR; NRR adds
expansion). It should end on the book's ARR on the first day of the data.

```csv
period_start,period_end,starting_arr,new_logo_arr,expansion_arr,contraction_arr,churned_arr,ending_arr
2024-10-19,2025-01-17,7524706,312000,219600,73500,208400,7774406
```

## 7. Cockpit decisions (optional)

What managers decided in the published cockpit's Tasks tab. The page keeps them
in its own small database; today Claude copies them to this file before a run
(with a real backend, the pipeline reads the store directly). `cockpit_sync.py`
turns them into `task_assigned` and `handback_approved` events in
`data/engagement/cockpit.jsonl`; decisions made on older data (another
`as_of`) are skipped.

```json
[{"kind": "assign", "account_id": "acc_018", "flag": "churn", "status": "Act",
  "from_owner": "pool_dach", "to_owner": "csm_lukas", "manager": "mgr_sophie",
  "as_of": "2026-10-18", "decided_at": "2026-10-23T11:21:07Z", "decided_by": "<viewer id>"}]
```

`kind` is `assign` (with `to_owner`) or `handback`. The latest decision per task wins.

Renewal forecasts (`kind` `forecast`: `amount`, `confidence`, `reason`; since
11 Dec 2026 the outcome is worked out from the amount on our side, whatever
`call` says; older ones without `confidence` keep their `call`) and next steps (`kind` `next_step`, with
`type`, `due`, `note`, `by`, `role`) sit in the same file. Every one is kept
(the history shows how a forecast moved) and none is skipped for older data:
like a CRM forecast field, it's about the renewal, not today's numbers.

Handover confirms (`kind` `handover_confirm`, with `version`, `from`, `to`,
`note`, `by`, `role`) live only in the page's database: the cockpit compares
`version` with the brief's `written_at` to show Confirmed or Draft. The
pipeline doesn't read them yet.

```json
[{"kind": "forecast", "account_id": "acc_024", "call": "downsize", "amount": 150000,
  "reason": "Budget cut, keeps the core team", "by": "csm_mia", "role": "owner",
  "data_at_risk": 234400, "as_of": "2026-10-18", "decided_at": "2026-10-30T10:00:00Z"}]
```

## 8. Handover sources (optional, for the handover brief)

Unstructured context for `handover.py`, kept apart on purpose, like the silos
a real team has: each one names the customer its own way, and
`stories/directory.csv` is the join table.

| Source | File | Joined by | Holds |
| --- | --- | --- | --- |
| Directory | `stories/directory.csv` | `account_id` | `company`, `email_domain`, `helpdesk_org`, `handover_from`, `handover_to` |
| Support cases | `stories/support_cases.csv` | `helpdesk_org` (the helpdesk's organisation name) | ticket_id, organization, requester_name, requester_email, created_at, updated_at, priority, type, status, subject, description, latest_comment |
| Emails | `stories/emails/*.eml` | the sender's or recipients' `email_domain` | standard .eml files (From, To, Date, Subject, body); optional In-Reply-To and References (a thread), X-Team (CS or Implementation; default CS) and X-Logged-By (who logged it in the CRM; default CS). The same Message-ID twice = one email logged by two people, kept once (23 Nov 2026) |
| Call transcripts | `stories/calls/*.txt` | `CRM account: acc_xxx` in the header | Title, Date, Participants (an "(Your company, Implementation ...)" participant makes it Implementation's), optional `Related case: <ticket id>` (the CRM's link to a case), then `[hh:mm:ss] Name: text` lines |
| Contacts (optional) | `stories/contacts.csv` ([handover] contacts_file) | `account_id` | account_id, name, email, side (customer or cs; empty = customer): the CRM's contact export. Redaction finds each listed person anywhere in the text, even by first name; without it, people are found only in headers, participant lists and speaker lines, and the leak check stops a brief that names anyone else |

The search corpus (`generate_documents.py`, demo only) is written in the same shape
to `data/corpus/`, for 30 more accounts.

Without them the handover brief has nothing to read; the rest of the engine is
unaffected. Names, emails and phone numbers in them are redacted before
anything reaches the model; the redaction key stays in `data/handover/`.

## What the engine writes

Never into the inputs above: flags (`data/flags_*.csv`), the action log
(`data/action_log.csv`, which also drives QBR slips), new engagement events
(appended, never edited), QBR packs and briefs, and the views page.

## CRM write-back (designed, not built)

The demo has no CRM, so nothing is sent back. With a real one it's a small,
safe step, because every engagement event already carries what a CRM activity
needs:

| Engagement event | CRM record | Fields |
| --- | --- | --- |
| `meeting_held` | Activity (meeting or call) on the account | date, owner, subject = topic, description = outcome + note |
| `email_sent` | Activity (email) | date, owner (or "automated"), subject = topic |
| `task_claimed` | Task owner update | who took it, when |
| `task_assigned` | Task owner update | the new owner, the manager who decided, when |
| `forecast_set` | Renewal opportunity forecast | amount, forecast category (best case, probable, at risk), reason, who |

Each event's `event_id` goes into an external-ID field, so a re-run never
creates duplicates. The direction stays one-way for CS facts: the engine is
the record for engagement, and the CRM gets a copy so sales and leadership see
it where they already work.

## Running on your own data

1. Copy `settings.local.example.toml` to `settings.local.toml` (git-ignored, so
   a pull never overwrites it). Anything in it replaces the same key in
   `settings.toml`.
2. Under `[data]`, point `inputs` at the folder with your exports and name
   your files (`crm_file`, `team_file`, `events_glob`, and the optional
   `engagement_glob`, `holdout_file`, `outcomes_file`).
3. Under `[columns.crm]` and `[columns.team]`, map your column names to the
   engine's (`"Account ID" = "account_id"`). Only the ones that differ.
4. Map your tier names under `[tiers]` and your regions under `[regions]`.
5. Run `python check_inputs.py`: it reads the same settings and tells you
   what's missing and what the engine can and can't do with your data.

Your export folder is only ever read. Everything the engine produces (flags,
the action log, new engagement events, the views) goes to `data/`. Without CS
history the flags still run; journeys and time to action stay empty. Without
an answer key, `check_flags.py` is skipped: the backtest against your closed
renewals is the real test.

## Fitting it to your company (settings.toml)

Without touching the SQL:
- **Tier names** (`[tiers]`): map your CRM's tiers onto the three coverage
  models (tech touch, pooled, named CSM). Reports use the engine's names; your
  own stays in the `crm_tier` column.
- **What utilisation means** (`[utilisation]`): the daily usage event and the
  CRM column with the annual commitment. Volume-based or spend-based both fit.
- **Regions and time zones** (`[regions]`): for sending emails at a local hour.
- Every threshold and time window.

Still fixed: the events' JSON field names (event_name, timestamp, account_id,
user_id and the usage amount in `properties.event_count`: convert your
events to this shape once, e.g. in the warehouse export), and seat-based
utilisation (active seats / bought seats), which would need a different
formula. The cockpit shows the engine's tier names (your own stay in
`crm_tier`).
