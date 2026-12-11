# Roles: who sees what, who changes what

The cockpit is one page per person. Each page holds only what that person's role
may see. Nothing outside their scope is in the page at all: it isn't hidden by a
filter, it was never exported. The matrix lives in `settings.toml` under
`[roles]`; this page explains each choice and how to change it.

## The rule

**The boundary is the team.** A team is everyone under the same manager (the
`manager` column of `cs_team.csv`). Inside the team, people see everything. The
limits are on what they can *do*, not on what they can *see* (decided 6 Nov 2026).

In the demo data:

| Team | Manager | People | Pools |
| --- | --- | --- | --- |
| UK&I and Nordics | James (`mgr_james`) | Anna, Tom, Erik; pool members Priya, Owen, Hannah, Sofie | UK&I, Nordics |
| DACH and France & Benelux | Sophie (`mgr_sophie`) | Lukas, Mia, Claire; pool members Jonas, Lena, Camille, Bram | DACH, F&B |

A team's accounts are the accounts owned by anyone in it: the CSM (`csm_owner`),
the pool (`cs_pool`) or the named pool member (`pool_owner`). An account covered
from another region belongs to its owner's team, not to its customer's region.

Only today's book counts: an account the CRM marks `status = churned` left at its
renewal and is on no page, not even the leader's (decided 12 Nov 2026, with the
12-month demo data). Its history stays in the engine's trends, not in anyone's book:
the weekly history counts it under a key of its own (`ob_1`, ...) with only its
tier, region, owner and manager, never its id or name, so a page's trend includes
it exactly when the same rule above would have put the account on that page. An
account with no CRM row (a handoff gap) has no team, so only the leader's trends
count it.

## The matrix

| | Leader | Manager | CSM | Pool member |
| --- | --- | --- | --- | --- |
| Accounts on the page | Whole book | Their team's | Their team's | Their team's |
| Accounts with no owner (Self-service, or Enterprise with no CSM yet) | Yes | Those in their team's regions | No | No |
| ARR, ARR at risk, upside | Yes | Yes | Yes | Yes |
| Colleagues' renewal forecasts | Yes | Yes | Yes, read-only | Yes, read-only |
| Set a forecast or next step | No | Team's accounts | Own accounts | Own accounts |
| Mark a to-do not needed (a growth hook: Not a fit, paused 180 days), check a next step's aim | No | Team's accounts | Own accounts | Own accounts |
| Reassign a task, approve a hand-back | No | Team's tasks | No | No |
| Confirm a handover brief | No | Team's accounts | Own accounts (outgoing owner) | Own accounts |
| "Did it work?" | By owner | By owner, their team | No (not a CSM tab since 21 Nov 2026) | No |
| Leadership tab | Yes (opens here) | Yes | No | No |
| Performance on Leadership (GRR, NRR, the forecast; was the Business case tab) | Yes, by team, then by person | Their team, by person | No | No |
| Tabs | Leadership (Performance first), Operational (CS team inside), Did it work? (the rules), Account, Programmes | Operational (CS team inside), Leadership, Did it work? (the rules), Book of business, Account, Programmes | My book, My work, Account | My book, My work, Account |
| Opens on | Leadership | Operational | My book | My book |
| Growth on Leadership (25 Nov 2026: in play by kind, biggest first, addressed or not, week by week) | Yes | Their team's accounts | No | No |
| Data missing (Leadership, 24 Nov 2026: accounts with a gap in their own data, ARR, who fixes it) | Yes | Their team's accounts | No | No |
| The queue | Operational: the funnel per team, the backlog by team, read-only | Operational: the funnel per person, the backlog with decisions | My work (by cash at stake, 18 Nov 2026) | My work |

Every change is checked twice: the page offers only what the role allows, and
`cockpit_sync.py` checks each saved decision again on our side (never trust the
page).

### Demo logins and the admin (30 Nov 2026)

The Ask box on the public site is its own tab, "Ask AI", second in the bar (4 Dec 2026), and
the top of every tab says who is signed in. It needs a login. Each one is made by the admin (Nikodem) on the
admin page (`python admin.py`, on the laptop only; its own sign-in with MFA) and sees one
person's page: the leader's by default, or any owner_id from the team. A login lasts 14 days
(extendable, at most 60 days ahead) and asks 20 questions a day. The admin can see every
login (who, why, whose page, expiry, questions today and this month, last used), extend,
resend an unused invitation, or revoke: a revoked login is refused at its next question.
Nothing is deleted; every change is in the record with a date. The admin is not a cockpit
role: the admin page shows logins and spend, never the book.

The leader's Leadership page opens on a two-sentence story and six numbers (revenue managed, GRR,
NRR, growth in euros, revenue at risk, renewals ahead with their forecast coverage), then four
questions with one finding each; the panels are folded under them (11 Dec 2026). A manager's page
skips the story and opens every section: managers zero in on the detail.

The top of every public page says "Have an invite? Sign in to Ask AI", and that link signs in
(11 Dec 2026). Signed out, the Ask tab opens with that way in, then three saved answers (8 Dec 2026, `ask_showcase.py`): real
answers from the same steps, labelled as saved, so every visitor sees what Ask AI does without
a login. The same on every public page; never on the in-house cockpit.

## Why each choice

- **Slack, visible on the page** (23 Nov 2026): every open task shows the card its owner gets
  in Slack, and its buttons can be tried there; nothing tried in the preview is saved.
- **Promises where people work** (23 Nov 2026): a CSM's My work opens with the promises
  they owe, late first; Operational shows the team's or the book's, by person or team. Closing
  one stays on the account page (Kept or Dropped), where its context is.
- **Retention drills down: book, team, person** (22 Nov 2026, Nikodem: "I should be
  able to drill down to individual CSM metrics as well as have a view of team or
  total book"). The leader sees GRR and NRR by team and, one click further, by
  person; a manager sees their own team by person. A manager's page holds only
  their team's accounts and none of the book's totals. A person's rates on under 10
  customers are greyed (one account moves them 10 points or more), and the finding
  names the money lost, not a rank. A CSM's own page stays team totals: commission
  can ride on account assignment.

- **Operational replaces Overview and Tasks** (22 Nov 2026, the leadership design).
  One place to run the work: the funnel from "a person is needed" to the right
  meeting (with "aim checked" as a share of Done), then the backlog in the CSM's
  order. The director sees it per team and acts through the team lead, so there
  is no reassigning at book level; a team lead sees it per person and reassigns
  or approves hand-backs. Book of business left the leader's page; Onboarding stays
  until it becomes Programmes. PR2 (same day) added signals that fired and coverage
  in value, and folded CS team into Operational ([roles.*] fold): speed to call and
  room to take more are part of running the work, not a place of their own.
- **Did it work? is the page for rule changes; Onboarding is Programmes** (22 Nov
  2026, Operational PR3). The evidence on calls ("Did a churn call help?") sits in
  Operational, where the call is decided. Did it work? keeps the backtest and opens
  with one line per rule (catch rate, precision, warning time): its evidence, its
  bar ([backtest] in settings) and keep or change, naming the setting. ARR at risk
  vs. really lost is a lesson-learned table, not a rule to tune. Programmes is CS's one-to-many work; today the
  welcome programme and its control group.

- **The owner checks an aim; the team lead sees it** (22 Nov 2026). Did a next
  step achieve its aim is the CSM's own answer. The team lead has visibility,
  never an approval step: "approval feels like micromanaging" (Nikodem).
- **The leader sees where a manager is needed, not the queues** (21 Nov 2026).
  Not reached, Not picked up and No CSM are a manager's work lists; the leader's
  page has one line naming the team that holds most of what's late.
- **Three places for a CSM** (21 Nov 2026, Nikodem's CSM route). My book (where I
  stand, in the leader's KPIs), My work (what to pick up, by cash at stake) and the
  account (know it, act). Overview, Did it work?, CS team, Book of business and
  Onboarding are team-wide views: the manager's and the leader's. The CSM still
  sees team medians on My book, and activation work arrives in My work.
- **Visibility inside the team, limits on actions** (6 Nov 2026). Cover,
  handovers and peer help need the whole team's picture. What goes wrong in
  practice is someone changing what isn't theirs, so that is what's limited.
- **ARR for everyone** (6 Nov 2026). The work is driven by value; a CSM who
  can't see what's at stake can't prioritise.
- **Colleagues' forecasts, read-only** (6 Nov 2026). Transparency inside the
  team. The cost, anchoring (seeing a colleague's call pulls yours towards it),
  is accepted; forecasts already sit next to the data's own number.
- **The leader is read-only** (6 Nov 2026). A leader doesn't override someone
  else's forecast; they ask the owner or the manager.
- **Outcomes by owner only for managers and the leader** (6 Nov 2026). Where
  account assignment drives commission, per-owner results next to colleagues'
  invite comparison on luck of the draw. Below manager level, the team total.
- **The business case is the leader's** (12 Nov 2026, from a senior CS leader's
  feedback: tie the work to GRR and NRR). It's the page for the CFO and the board,
  on the whole book; Leadership stays the operational page. Its data (the whole
  book's cohort and renewals) is only on pages with its tab.
- **No Leadership tab below manager** (confirmed 6 Nov 2026). It compares owners
  against the median: a management view.
- **Self-service only for managers and the leader** (confirmed 6 Nov 2026). Those
  accounts have no owner; they go to the Self-service report, not to a person.
  The same for an Enterprise account with no CSM yet (6 Nov 2026, from the code
  review): its "No CSM assigned" alert is the manager's to act on, so it sits on
  the managers' pages for its region; nobody can forecast it until it has an owner.
- **Small groups show no sums** (6 Nov 2026, from the code review). Below manager
  level "Did it work?" is team totals, but a total over one or two accounts is
  someone's own result. Groups smaller than `[roles] min_group` (5) show their
  count only, and then the "All renewals" sums go too (total minus the other rows
  would give the hidden one back); in the two-row calls table, both go. The
  matrix and warning counts stay: counts, no money, no names.
- **Call speed by owner is for managers** (6 Nov 2026, from the code review).
  Below manager level the CS team tab shows the team's accounts, not an
  owner-by-owner table; My book shows your own number next to a median.
- **Medians from the whole book** (6 Nov 2026, found in the acceptance check). A
  page holds only its team, so "against the median" on it compared people with
  their team alone (Mia's "median for CSMs" read 0.5 on her page, 1 on the full
  cockpit). roles.py now works the medians out once on the whole export and puts
  only the numbers on each page. `[roles] peer_median = "team"` switches to the
  team's own medians; the leader always gets the book's.
- **The open account goes with a switch** (6 Nov 2026, from the acceptance
  check). Switching person while an account is open on the timeline opens it on
  the new page if it's there; if not, a note says it isn't on that person's page
  and the page opens as usual. Only the id travels, so the boundary shows without
  anything crossing it. Every switch starts the new page on its own defaults,
  never a filter saved earlier.
- **Pinned accounts** (6 Nov 2026, Nikodem's idea). The Find box in the segment
  bar pins an account as a chip; pin several, and every tab shows exactly the
  pinned ones, whatever the other filters say, until they're unpinned (x) or
  "Whole book". They stay across tabs and visits, and travel with a switch: the
  ones on the new page are kept, the rest left behind and counted in a note (ids
  only, never a name).
- **A small book in full sight** (6 Nov 2026, same check). My book folds accounts
  with no flags away, risk first; in a book of `[cockpit] open_no_flags_up_to`
  (15) or fewer they're listed open, so a CSM sees all of theirs at a glance.
- **Landing on the leader's page, a dropdown to the others** (5 Nov 2026). For
  the demo only, so a visitor can switch views. In real use each person gets
  their own page's link, or signs in (SSO) and is sent to it; the dropdown and
  the other pages are not theirs to open. See THREAT_MODEL.md.

## What a page must never contain

A test checks the raw HTML of each page, not what the screen shows, so a hidden
element still counts.

- An account ID or name outside the person's scope.
- A forecast, next step, task or handover brief on such an account.
- Below manager level: any per-owner outcome (caught / missed, warning time,
  calls by owner), or a renewal outcome row per account (totals only, and no
  sums for groups under `[roles] min_group`).
- Once published: a decision (forecast, next step, handover confirm) on an
  account outside the page's scope, read from the shared database. The page
  reads only its own accounts' decisions; a real deployment keeps one database
  per team (see THREAT_MODEL.md).
- A real customer user ID (true of every page already).

## Where to change it

| To change | Edit |
| --- | --- |
| What a role sees or opens on | `settings.toml` `[roles.<role>] tabs` (first = opens on) |
| Whole book vs. team | `[roles.<role>] scope` = `"book"` or `"team"` |
| Self-service on the page | `[roles.<role>] self_service` |
| What a role may change | `[roles.<role>] edit` = `{ forecast = "own" \| "team", ... }`; a missing entry = can't |
| Outcomes by owner or team total | `[roles.<role>] outcomes` = `"by_owner"` or `"team_total"` |
| Medians: the whole book's or the team's | `[roles] peer_median` = `"book"` or `"team"` |
| Who is in which team | `cs_team.csv` `manager` column (your own data: `[columns.team]`) |
| The leader's name | `[roles] leader_name` |

A different operating model, for example regions as the boundary instead of
managers, is a change to how a team is worked out, not to the matrix.

## Build contract (what the tests may rely on)

The pages are tested as a black box, from this page and the inputs only.

- `python export_views.py` writes one page per person to `data/pages/`:
  `<owner_id>.html` for every manager, CSM and pool member in `cs_team.csv`
  (pools are queues, not people: no page), `leader.html` for the leader
  (`[roles] leader_id`), and `index.html`, a copy of the landing page.
- Managers are the ids in the `manager` column (they have no row of their own);
  their name is their id without `mgr_`, capitalised (`mgr_sophie` = Sophie).
- Every page carries one `<script type="application/json" id="page-meta">` with:
  `person` (id), `role` (leader | manager | csm | member), `tabs` (in order,
  the first is where it opens), `accounts` (every account id on the page),
  `edit` (for each action in the role's `edit`, the account ids it is allowed
  on), `outcomes` (by_owner | team_total).
- Every page has a page switcher (`<select id="page-switch">`) whose options
  link to the other pages' file names. In the demo it lists every page.
- Every page carries its data in `<script type="application/json" id="views-data">`.
  On a team-total page its `renewals` list is empty and `outcomes_total` holds
  the team's totals; any group there (in `value` or `calls`) with `n` under
  `[roles] min_group` has `small: true` and no sums (`arr`, `at_risk`, `lost`,
  `churned`, `kept` are null); so does the "All renewals" total in `value` when
  any group is small, and every `calls` row when either is.
- Account ids look like `acc_123`. Any `acc_` id in a page's raw HTML,
  anywhere, counts as being on the page.
- `cockpit_sync.py` refuses a decision the role may not make, by the person in
  `by` (or `manager` for an assignment), on top of its existing checks.

## How it's built and tested (the independent way)

1. This spec.
2. A separate agent, who hasn't seen the code, writes the acceptance tests
   from this page only.
3. The pages are built until those tests pass.
4. Another separate agent reviews the code.
5. Nikodem's acceptance check.

Built 6 Nov 2026: `roles.py` cuts the export per person (export_views.py calls it);
`tests/roles_test.py` (the separate agent's, from this page only) and
`tests/role_pages_test.js` (the pages in a browser) check it. The tests found one
leak before anything shipped: an example account id in a code comment of the
template, on every page of the other team.
