# Reference: every file in detail

The full description of each file and each dated decision, moved here from
CLAUDE.md on 13 Nov 2026 (ARCHITECTURE.md fix G) so CLAUDE.md can stay short.
CLAUDE.md has the rules, the shape and a one-line map; this page has the detail.
Read a file's entry before changing that file, and update the entry in the same PR.

## Files

- Phase 9 so far (moved word for word from CLAUDE.md "Planned next", 25 Nov 2026):
  Phase 9, AI on unstructured data: account search built 13 Nov 2026 (BM25 in SQL,
  the corpus; recall 57% on keywords, 95% with the [search.synonyms] vocabulary (18 Nov: three wordings per topic),
  optimistic: written knowing the corpus; on a held-out set written apart, 72% -> 90%); redacted
  results (search.redacted, PRIVACY.md §6) built the same day; the public search on the demo site
  (#166-169) and the local MCP server (mcp_server.py) the same day; "ask about this account" (ask.py) 14 Nov 2026; vectors next to
  keywords built 22 Nov 2026 (embed.py, Titan on Bedrock; held-out recall keywords 90%, meaning 94%,
  hybrid 96%, so hybrid for ask.py and the MCP server since 23 Nov, and the public search too (Titan per question, kill switch [aws] search_meaning); the corpus grown to 45 accounts in six voices 25 Nov: keywords with synonyms 95% -> 92%, the meaning search to measure on the laptop); the AI
  cost demo (ai_cost.py) 23 Nov; the public remote MCP server (POST /mcp, no sign-in, keywords only) 24 Nov; last a live Ask box in the cockpit.
- `DATA_CONTRACT.md`: the inputs, their columns and meaning, which
  are required, what stops working without each, and what is still
  hard-coded. Update it whenever an input or a column changes.
- `PRIVACY.md`: how the handover briefs keep people's details from the model,
  step by step (gather, identify by position, label, clean, model, check,
  restore), where each piece lives (laptop / AWS), how the tests prove it and
  what they can't see, the known gaps and the upgrades in order of value
  (leak check, contact list, PII detector, ...). Update it whenever redaction,
  its inputs or where its outputs live change.
- `THREAT_MODEL.md`: one page: what we protect, the ways in, each threat with
  its control, the test that proves it and what's left, and the risks we
  accept on purpose. Update it when a new way in is added (a public address,
  a secret, a new place data goes).
- `ROLES.md`: the role matrix (leader, manager, CSM, pool member): the team is
  the boundary (everyone under one manager), full visibility inside it, limits on
  actions; what each role sees, changes and opens on, why (dated decisions), what
  a page must never contain, and where to change it (settings.toml [roles]).
  Spec for the per-person pages (6 Nov 2026), built the independent way: tests by
  a separate agent from the spec only, then the build, then a separate review.
  Update it whenever a role, a tab or an edit right changes.
- `ARCHITECTURE.md`: the architecture review of 13 Nov 2026: the shape today (a
  diagram), what five weeks of organic growth cost us (every step re-reads 485 MB
  of events; steps talk through hand-typed CSV paths; rules leak into the page; one
  export shaped for one page; no home for unstructured data; scripts built three
  ways; this file a changelog), and a decision per fix: Do now (one DuckDB file per
  run with daily roll-ups, tables between steps and one pipeline list, a facts
  layer facts.py, one documents table, a short CLAUDE.md), Later (rules out of the
  page tab by tab, add_views + main() everywhere, the cockpit split when the Ask box
  comes) or Not worth it (another database, a framework, Step Functions, a new
  generator). Order: measure step times, then A+B, C+D, G, then Phase 9. Update it
  when a fix lands or a decision changes.
- `AI_COST.md`: every way to cut the cost of a model over unstructured text, each
  with a decision (Done / Planned / Not now), the reason, and for "Not now" what
  would change our mind (13 Nov 2026: call only on change and the output cap done;
  text cleanup, RAG, prompt caching where it pays, Haiku extraction stored as rows
  planned; batch and layered summaries not now). Update it when a technique is
  built or a decision changes.
- `DEMO.md`: the 3-minute walkthrough (what to click and say, numbers as of the
  demo data; check them after a regenerate), linked from the README.
- `ENGAGEMENT_LOGIC.md`: the logic by tier as Mermaid diagrams (GitHub
  renders them): coverage table, overview, Self-service journey, Scale
  queue and hand-back, Enterprise QBR first, action status. Update it when
  routing, follow-ups or escalations change.
- `check_inputs.py` feed check (24 Nov 2026): a WARN for accounts whose daily_event_volume
  stopped [data_quality] feed_gap_days+ days ago while product events keep coming (they show as
  Volume feed stopped). The no-pool warning now says their tasks go to CS ops.
- `check_inputs.py`: checks a folder of inputs against the data contract
  before anything runs (plain Python, no DuckDB): missing columns, duplicate
  IDs, unreadable dates, tiers or regions not in settings, accounts in the
  events but not the CRM, too few days of data; ends with what the engine can
  and can't do with this data. `python check_inputs.py [folder]`. ERROR = exit
  1 (run_all stops), WARN = runs with gaps. First step of run_all.
- Your own data: `settings.local.toml` (git-ignored; copy
  `settings.local.example.toml`) overrides settings.toml key by key. [data]
  says where the inputs live (folder and file names) and [columns.crm] /
  [columns.team] map a company's column names to the engine's (a RENAME in
  the crm and cs_team views). The input folder is only read; outputs always
  go to data/. settings.py exposes INPUTS, OUTPUTS, DEMO and input_path();
  no CS history = an empty engagement view; check_flags skips off the demo.
- `settings.toml` + `settings.py`: every threshold and time window in one
  place (activation, churn, expansion, QBR, journeys, team report, email
  hour, follow-ups), plus how the engine fits a company: [tiers] maps the
  CRM's tier names onto the three coverage models, [utilisation] says which
  usage event and CRM commitment column define utilisation, [regions] the
  time zones, [slack] and [slack.users] the workspace (channels, who gets
  cards or DMs, member IDs, the cockpit link), [llm] the provider, model and
  price, [aws] the profile, region and account,
  [money] the currency, ARR column, list price and value rules.
  The crm view (cairnpath_db.py) applies [tiers] and
  [utilisation], so the SQL downstream always speaks the engine's names
  (Self-service, Scale, Enterprise; contracted_events). Scripts read
  `SETTINGS[...]`; never hard-code a number in a script. One pipeline list
  (13 Nov 2026, ARCHITECTURE.md fix B): [pipeline] steps, each where = both /
  laptop / aws, when = regenerate / actions, optional; run_all.ps1 reads it
  (`python settings.py --steps laptop [regenerate] [actions]`, optional steps
  marked "?") and settings.py derives [aws] engine_steps and
  engine_optional_steps from it, so the two can't drift. The files one step hands
  to the next have names in [outputs]: `output_file(name)` / `out_sql(name)`,
  never a path typed into SQL. `tests/pipeline_test.py`: both lists from one
  source, every step a real script, no typed hand-off path left.
- `generate_events.py` year one (24 Nov 2026, Nikodem: two years of history): write_year_one()
  adds the year before START_DATE (HISTORY_START) after everything else, with its own random
  streams (SEED+21 usage, SEED+22 CS history), so today's year is exactly as before: the same
  flags, values, outcomes and action log (checked file by file). Accounts known to the CRM and
  customers then (in_year_one): usage at the level they started today's year at (a renewed
  account at its previous contract), accounts signed in year one onboard and ramp up, about 1
  in 10 has a dip that recovers (YEAR_ONE_DIPS); an Enterprise QBR about every quarter, a Scale
  check-in about every four months, a kickoff or onboarding workshop after signing, owned by
  another CSM of the region before csm_since. No notes or promises; year one's renewals stay in
  the finance bridge for now (the hero accounts get theirs). Today's day-one invites of a team
  that was already there are drawn as before but not written. The events folder now spans 730
  days; ingest, flags and the windows are unchanged; history.py replays both years (about 3x
  slower: 22s -> 65s in the sandbox).
- `generate_events.py` growth hooks (25 Nov 2026, whitespace step 1 of 3; Nikodem: at
  Salesforce the list was "they don't use it, sell it", with no hook, so it became fatigue: "you
  won't pitch something without a hook"). Features now follow what was bought: experiment_launched
  only with the experiments add-on (power users without it had been launching experiments), and
  holders use it on about one action in eight (74 of 74 active ones do). GROWTH_HOOKS plants 19
  hooks by a hash like the data gaps (no random draw moves; feature_mix() rewrites event names
  after the draw, by a coin from the event's own ID): 9 add-on hooks (cohorts become half of the
  last 90 days' actions, no add-on; one on a Scale account at churn Act and one on Scale shelfware,
  which the engine must hold back), 5 people hooks (dashboards shared to over twice the team that logs in,
  properties.viewers; everyone else 1-4), 5 unused add-ons (bought, never used: negative
  whitespace). Answer key: growth_hook, hook_expected. tests/growth_hooks_test.py: the hooks are
  there and only there (no other CRM account above 45% cohorts; natural ones top out at 41%, and
  only on handoff gaps). Every flag and check unchanged. Next: the engine's whitespace (step 2),
  then the cockpit (step 3).
- `generate_events.py` heroes and terms (24 Nov 2026): HEROES, four accounts a demo walks
  through, each with its two-year arc (Nettle Foods growth, Yarrow Studio churn caught early,
  Driftwood Labs shelfware renewed flat twice, Alder Media the missed signal). Their renewal in
  today's year is set (outcome and ratio) after the same draw, and their year one has no random
  dip (drawn all the same; year one's other accounts move a little, today's year doesn't). Most
  of the arcs were already there by chance; tests/heroes_test.py now holds them in place,
  chapter by chapter, against what a full run wrote (history, renewals, meetings, the corpus).
  Usage before an in-year renewal that changed the ARR is now sent at the same rate of the
  term before (it had jumped or sagged at the renewal), scaled after the draw.
- `generate_events.py` planted bad data (24 Nov 2026): DATA_ISSUES gives a few settled accounts
  one gap each, picked by a hash of the account ID (no random draw moves; accounts the tests,
  the demo and the stories name are spared): contracted_events left empty, renewal_date typed
  dd/mm/yyyy, cs_pool left empty (crm_cell(), at write time), or the daily_event_volume feed
  stopped for the last FEED_STOP_DAYS (filtered after the draw). The answer key's data_issue
  column names them for check_flags.py. Every other file is unchanged (checked: the CRM differs
  in those 5 cells, the events only in the 12 days of the two stopped feeds).
- `generate_events.py`: ~500 fake accounts with personalities (healthy,
  (18 Nov 2026: meetings carry what a CSM would log in Slack, for Last in My work: meeting_log()
  gives about 8 in 10 an outcome from slack_loop.OUTCOMES, at risk mostly for the at-risk
  personalities, 1 in 4 the other way, and 3 in 4 of those a note composed from two parts (36
  different). Taken from the meeting's own ID, never a random draw: every other output came
  out byte for byte the same; no rule reads them. tests/meeting_log_test.py.)
  declining, slipping (volume sliding, users steady: one signal, churn Watch),
  power_user, new_customer, shelfware, stalled, never_onboarded,
  handoff_gap) mixed by weight (tuned 12 Nov 2026 so today reads like a real book:
  about 5% at churn Act, 69% healthy; STORY_ACCOUNTS and STORY_RENEWALS pin the three
  handover stories' accounts to their personality and renewal date) (new customers sign all through the window
  and ramp their volume up over the first month; shelfware is flat at about
  a quarter of the contract;
  stalled and silent ones are recent), 365 days of events (12 Nov 2026: was 90),
  the CRM table and the CS team table. Each personality's story plays out over the
  last ARC_DAYS (90); before that the account sits at its normal level, so today's
  flags read as before. The year before: new logos (FIRST_YEAR_SHARE of the existing
  accounts whose term started during the year signed then, onboarding and ramping
  up, with the welcome email or the control group), and EPISODES (110) dips (start
  by EPISODE_LAST_START; a dip thins the team out faster than the volume, so it
  reaches Act): the owner's style decides whether and when they call; called within
  14 days the account recovers 80% of the time, otherwise 55% (a planted effect,
  like the welcome email's). Tuned 12 Nov 2026 to a believable top line: GRR about
  89% and NRR about 102% on the customers of day one (the generator prints both).
  In-year renewals of accounts that stayed renew flat, expand or downsize
  (RENEWAL_CHANGE_ODDS by tier; a dip makes a downsize likelier; renewal_history.csv
  has renewal_arr and arr_before). The year before the data: data/arr_bridge_history.csv,
  a quarterly ARR bridge, top line only (starting ARR, new logo, expansion,
  contraction, churn, ending ARR; [PRIOR_YEAR] GRR 87%, NRR 99%), ending on day
  one's ARR. Recovered: the dip sits on one of today's healthy accounts. Not
  recovered: a lost account (same tier, owner and region) that churns at its
  renewal and leaves the book: CRM status = churned, renewal_date = the day it left,
  no events after. Quarterly QBRs across the year. CRM customer_since (first signed)
  and csm_since: a new Enterprise logo's CSM comes 1-6 days after signing, now and
  then [SLOW_HANDOFF] 18-40 days (its kickoff waits for the CSM; own generator,
  SEED + 13). Writes data/renewal_history.csv
  (the renewals inside the year: renewed, or churned for the lost accounts). Tasks
  and growth calls for a personality's story only look at the last 90 days
  (visible_day story_only), so a power user above 80% all year didn't become a
  growth task in November. Three Enterprise accounts are covered from
  another region (CROSS_REGION_COVER), so team and region differ. About 4 in 10 accounts have a champion (one user far more
  active than the rest). Product use follows a working week (quiet
  weekends); event volume doesn't (the customer's end users never stop).
  Seeded, so output is repeatable.
  Also writes the CS history to `data/engagement/` (own random generator):
  getting-started emails and opens, fortnightly Scale workshops, QBRs on
  the CRM dates, kickoffs, check-ins, churn and growth calls and follow-ups, each owner with their
  own speed, reacting to the day each account's problem shows in its
  numbers. 1 in 5 new Self-service/Scale accounts is a control group (no
  email; planted effect: SDK in after 5 days, not 2). Working hours, local
  time, no weekend meetings.
  Also writes `data/onboarding_holdout.csv`: the control group as a
  real-world fact (the programme's own list), which every sender checks.
  Also writes `data/renewal_outcomes.csv` (the renewals after the data
  ends, with renewal_arr = what each renewed at, for backtest.py; a real team
  exports closed renewals from the CRM).
  Also writes `data/answer_key.csv` (each account's personality and
  welcome group): for testing only, the flags must never read it.
  A planted trend (21 Nov 2026, Nikodem: "this is a demo, we are telling a story and we want these
  points to appear"): PLANTED_TREND turns about half of the healthy new logos signed 60 to 200 days
  before the end of the data into shelfware (by a hash of the ID, no random draw). The leadership
  brief's own example: new customers ramping worse than the book. The answer key's "planted"
  column names them; the page must say the trend was planted. share = 0 turns it off. The
  regenerate moved some numbers (DEMO.md checked: reached in time 72% vs 37% on 13 and 16
  accounts; Yarrow Studio's users -63%).
  The data lab (22 Nov 2026): every story used to start 90 days before the end, so the flags piled
  up at the year's end and nothing got better. Now a declining, slipping or power-user account's
  story lasts its own STORY_DAYS (45 to 150, by a hash of its ID; the handover stories' accounts
  keep 90), and RECOVERY plants about 7% of healthy Enterprise and Scale accounts (not new, no dip)
  that sat at 30% of their contract all year and recover to about 66% over the last 90 days:
  Shelfware three months ago, no flag today. The answer key keeps them "healthy" with planted =
  "recovered"; check_flags checks they carry no churn flag, role_pages_test that Leadership's What
  moved has both sides. renewal_outcomes.csv gains a reason (LOSS_REASONS: the closed-lost reason
  its story makes likely, by a hash) on churned and downsized rows; backtest carries it and Did
  it work? shows "Why they left, and what the flags saw". The regenerate moved some numbers
  (DEMO.md checked: reached in time 60% vs 43% on 14 and 15 accounts; the backtest caught 32 of 50).
- `cairnpath_db.py` contract_terms (24 Nov 2026, two years of data): the contract volume in
  force on any day. The CRM holds only today's term, so every week before an expansion read
  usage against a contract not yet bought: history.py had Yarrow Studio Shelfware, then churn
  Watch ("53%, then 52%, then 32%, falling"), all through 2025, and healthy accounts carried
  650 churn Watch weeks in 2025 (90 after the fix, most of them real year-one dips). A closed
  renewal's ARR before and after gives the term before it (volume x arr_before / today's ARR:
  list price per event). daily_util_30d joins the term of each day, monthly_usage sums each
  day's share of its own term (a month that straddles a renewal is neither a fall nor a jump),
  utilisation uses contract_on(account, as_of) (also right inside history.py's replay).
  Year-one renewals are only in the finance bridge, so year one is one term.
  tests/contract_terms_test.py.
  Speed (same day): history.py went from 56 s to 89 s in the sandbox (202 s on the laptop):
  monthly_usage joined every event of two years to its term. Now it joins only the last 90
  days (every sum is in them), and utilisation joins the term instead of a per-row macro
  (contract_on, removed): 61 s, outputs identical.
- `cairnpath_db.py` try_cast (24 Nov 2026, planted bad data): the crm view reads contract_start,
  renewal_date, the contract volume and ARR with try_cast. One cell typed '26/06/2027' turns
  read_csv_auto's whole column into text, and every date sum after it fails; now the bad cell is
  empty and flags.py's data_gaps names it. daily_util_30d leaves out accounts with no contract
  volume (no utilisation rather than a null one). flag_names = settings.TASK_FLAGS.
- `cairnpath_db.py`: shared DuckDB setup. `connect()` returns a connection
  with the views events (schema declared explicitly), engagement (the CS
  history, same schema), crm (today's book: churned accounts left out), crm_all
  (with them, so their old events aren't a handoff gap), cs_team, as_of
  and utilisation, monthly_usage (utilisation and users per 30-day month; month 1
  has a start, as_of - 90), weekly_users (active users this week vs. the average of
  the last 13 weeks; the churn flag's breadth signal),
  qbr_schedule (QBR coming up / overdue), qbr_slips (flags handed to a
  QBR that didn't happen, from the action log), action_status (every task
  sent to a person: Open, Claimed, Done or Resolved, and its age; routed_to
  is whoever has it now, after a manager's reassignment; today's book only),
  daily_util_30d (30-day
  utilisation on every day, rounded like the flags), last_touch (last CS touch,
  last meeting, getting-started email opened or not, per account).
  Every script uses it; define views here, once.
- `ingest.py`: the events store (13 Nov 2026, ARCHITECTURE.md fix A): reads the
  product events once per run, with the agreed schema, into one Parquet file
  (data/<[data] store_folder>/events.parquet) plus a stamp of the input files it
  came from (name, size, time changed). connect() reads the store when the stamp
  matches the event files, otherwise the JSON (slower, never stale). Runs after
  cockpit_sync in run_all and first in [aws] engine_steps; the engine Lambda
  never uploads the store. `tests/store_test.py`: same rows and types as the JSON,
  a new, edited or removed file or a missing stamp means the JSON again.
- `facts.py`: the facts layer (13 Nov 2026, ARCHITECTURE.md fix C): the questions the
  (18 Nov 2026: touches carry the outcome and note a CSM logged with a meeting in Slack, for
  Last in My work; the public site and the MCP timeline drop the note, free text that could
  name anyone.)
  product answers, asked one way. Building blocks the cockpit export uses for the
  whole book (accounts with util, weekly users and flags with their value; touches;
  forecasts; next steps; tasks; time_to_action), and the questions the MCP server and
  the Ask box will ask: account(id) (the cockpit's facts plus "called"), at_risk(owner /
  manager / region / tier, biggest ARR at risk first), timeline(id) (newest first),
  tasks(owner) (a pool member's include pool-queue tasks on their accounts). Plain
  dicts, dates as text; only IDs reach the SQL (_id). `tests/facts_test.py`: each
  answer equals the cockpit's for the same accounts.
- `documents.py`: one home for the unstructured data (13 Nov 2026, fix D): support
  tickets, emails and call notes, each joined by its own key (helpdesk organisation,
  email domain, CRM account ID via stories/directory.csv), in one shape (kind, source,
  date, title, text, citation id S1/E1/C1, oldest first). for_account(id),
  all_documents(), add_table(con) (a DuckDB table "documents"). Raw text: redact
  before anything leaves (handover.py does). handover.py reads them only through it.
  File names in [handover]. `tests/documents_test.py`: the joins, the shape, the
  citations, one way to read them, the table.
  Cases, teams, dedup (23 Nov 2026, Nikodem: "10 emails on one case, are we showing them all?";
  "a ticket, a CSM email and an implementation email, all in the CRM"): each document also
  has case, team and logged_by. A case = documents joined by a key both carry, never by
  topic or date: In-Reply-To/References, "Re:" on the same subject, a ticket number of the
  account or an INV- number quoted in another document, a call's "Related case:" header.
  Union-find per account; named by the oldest document's citation. team: Support (tickets),
  CS, Implementation (an email's X-Team, a call with "(Cairnpath, Implementation" among the
  participants). An email in the archive twice with one Message-ID (logged by two people) is
  kept once, X-Logged-By of each copy in logged_by. The table adds case_id, team, logged_by.
- `generate_documents.py` voices and scale (25 Nov 2026, the persona matrix; Nikodem: "mix and
  match certain styles and personas"). `doc_personas.py` holds six ways customers write (plain,
  brisk, formal, warm, blunt, second_language): each topic's email in each voice, the same facts
  in other words, written by Claude and reviewed like code (nothing generated at run time), a
  voice around each ticket (subject kept: Support triages on it), and a sign-off. Which customer
  writes in which voice: pick_voice(), greedy pairwise (the voice covering the most unseen pairs
  of voice x topic, region, tier; no random draw), the method from hamelsmu/evals-skills'
  dimensions and tuples. Coverage: tier 12 of 12, region 22 of 24, topic 45 of 54 (where a topic
  has fewer accounts than voices, not every pair can exist). Names: the customer's region's list
  (doc_personas.NAMES, curated, instead of a fake-name package: no new dependency); addresses
  ASCII (mailbox()). 45 accounts (30 before), and Alder Media always in (HERO_DOCS): its first
  year's ordinary documents and its story's on its story's days. What the scale and the voices
  did to the search (tests/search_test.py, keywords at top 10): recall with synonyms 95% of 38
  -> 92% of 52; keywords alone 55% -> 60%; precision 40% -> 53%. Misses: a brisk competitor
  ticket, a formal and a warm capacity request, a warm stuck start. No synonym was added for
  them: that would be tuning the vocabulary to the test. The meaning search (embed.py, on the
  laptop) is the fair measure of whether vectors close the gap. search_test's per-question
  check is now "at least as many right accounts with synonyms": in a top 10 the synonyms'
  extra matches can push one right account out while bringing two in (capacity: 4 -> 6 of 8).
- `generate_documents.py` cases (23 Nov 2026): threads(), with its own random stream (rx) so
  no earlier document moves: the CS owner replies to each topic's email (In-Reply-To, "Re:"),
  quoting the topic's ticket when there is one; half the time the customer asks again; the
  topic's call gets "Related case: <ticket>"; a stuck start brings an implementation lead (a
  contact, side cs, so the redaction labels them CS n) onto the thread, and the CSM's reply is
  written twice (X-Logged-By CS, then Implementation). search_key.json lists each case's
  files; corpus_test checks documents.py makes exactly those cases. Same day: same_invoice()
  (a subject and its body quoted two invoice numbers) and call titles by purpose (account
  review, growth planning, onboarding check, check-in) instead of "call".
- `generate_documents.py`: the search corpus (Phase 9, 13 Nov 2026). Support tickets,
  emails and call notes for 30 accounts of the demo book (Enterprise and Scale with a
  named owner, not the three story accounts), written to data/<[search] corpus_folder>/
  in the shape of stories/ (directory.csv, support_cases.csv, emails/, calls/,
  contacts.csv), so documents.py reads them the same way. Each account's documents fit
  its personality: declining talks budget cuts, a competitor (Lumen Analytics, Northbeam
  Insights) or a champion leaving, taken in turn; slipping missing data; shelfware a
  rollout that never happened; power users hitting the limit; new customers stuck
  starting; half the time a second topic. Each topic is written three ways (ticket, email,
  call) in different words, two of them per account, so a search has to match meaning,
  not just the question's words. 18 Nov 2026 (Nikodem spotted three accounts with the same
  "Volume for next year" email): each topic and channel has three wordings (WORDINGS:
  TEMPLATES plus MORE_WORDINGS), taken in turn across the corpus, never drawn, and calls
  keep their number of lines, so dates, people and meetings stay byte for byte the same. Every account gets two routine documents (password reset,
  webinar thanks), and three healthy accounts a trap (a question's words without its
  meaning: "budget approved", "looked at a competitor two years ago", an invoice copy).
  Writes [search] key_file: nine CS questions in a CS person's words, the accounts that
  answer each and the traps; for tests only, search never reads it. Our people are side
  "cs" in contacts.csv (redaction labels them CS 1). Reads the generator's answer key
  (personalities): a generator, never an engine step; in [pipeline] with -Regenerate,
  laptop only. Own seed (7). Every call note is also a logged meeting (14 Nov 2026: the
  first "ask about this account" answer found call notes the engine didn't know, so
  "not called" was understated): data/engagement/document_calls.jsonl, rewritten whole each
  run, meeting_held by the account's owner (a Scale account's named member), on the call's
  day (calls moved off weekends, like generate_events), topic by purpose (CALL_TOPIC:
  churn worries = churn_call, more volume = growth_call, stuck = activation_call, the rest
  check_in), source cs_history. Effect: Act accounts called 8 -> 10 of 12 (DEMO.md). Detecting
  calls recorded but never logged is a feature request in the spec. Nothing before the
  customer signed (16 Nov 2026, found by hand: 22 documents on 3 young accounts, so their
  meetings too, e.g. an activation call in July for a customer signed in October): a date
  that falls before customer_since (or contract_start) is spread over the account's own
  days instead, with the same random draws, so no other account moves. `tests/corpus_test.py`: seeded, read through documents.py,
  every key account has a document on its topic, routine documents everywhere, no trap
  is an answer, every person named in contacts.csv on the right side, every call note a
  logged meeting (same account and day, the owner's, never a weekend) and no meeting extra.
- `search.py`: account search (Phase 9, 13 Nov 2026). add_views(con) loads the documents
  (stories/ and, when generated, the search corpus) through documents.add_table (which
  now takes a list of folders) and indexes them: doc_terms (each stemmed word's count per
  document), doc_len, doc_stats. search(con, question, k, account_id) ranks documents by
  BM25 ([search] bm25_k1 1.2, bm25_b 0.75): rare words count more, a long document is
  marked down, repeats saturate; each hit has its citation ID, the words matched and the
  line that matched best. accounts(con, question, k): each account once, by its best
  document. Plain SQL, not DuckDB's fts extension: the extension downloads on first use,
  which the sandbox can't and the AWS engine shouldn't (no code fetched at run time).
  Words: lower case, split on non-letters, [search] stop_words out ("account" and
  "customer" included: every CS question has them), a Porter-lite stem (-ing, -ed, -ies,
  -s, then -e). Only letters, digits and spaces reach the SQL; an account ID must be one.
  Raw text: results stay on the laptop; anything that leaves gets redacted first.
  Baseline, 13 Nov 2026: recall 19 of 37 accounts (51%) in the top 10 over the nine
  questions; perfect where people use the question's words (onboarding, security, a
  champion leaving), 0 of 6 on competitors and on budget pressure, where the documents
  say "benchmark Lumen Analytics" or "the CFO is going through every subscription", and
  it fell for the traps there.
  Synonyms, same day: [search.synonyms], a CS-owned vocabulary (a question word -> the
  words it also stands for, stemmed into a table "synonyms"), each counting [search]
  synonym_weight (0.6) of the question's own word, so a document using the question's
  words still ranks first; search(..., synonyms=False) and `--exact` turn it off.
  Recall 37 of 37 (100%), precision 42% in a top 10 (most questions have 3 to 6 answers).
  Optimistic: the list was written by someone who had seen the corpus, generic words but
  not blind; a held-out set written apart is the fair test, before vectors are compared.
  18 Nov 2026, with three wordings per topic (generate_documents.py): keywords 21 of 37
  (57%), synonyms 35 of 37 (95%), precision 40%. The two misses are paraphrase, the new
  text the vocabulary wasn't written for: "three quotes ... talking to Lumen Analytics" and
  "move our analytics to another platform" (competitor, acc_076); "barely used outside the
  analytics team" (not rolled out, acc_013). Left unfixed on purpose: synonyms fitted to
  these lines would make the score flattering again; it's the case for vectors.
  Traps: the budget ones rank below all six answers; the competitor trap still ranks
  above three of them.
  Held-out, same day: tests/heldout/ (18 accounts acc_h01-h18, 75 documents, 4 traps,
  key.json with each question and two rewordings) written by a separate agent that never
  saw the vocabulary, the corpus or the search, in the stories/ format; committed, fixed.
  Recall over 27 wordings x 3 accounts: keywords 58 of 81 (72%), synonyms 73 of 81 (90%).
  The nine original questions: 12 of 27 on keywords, 27 of 27 with synonyms, so the
  vocabulary carries to new documents. The misses are all on rewordings, whose words the
  vocabulary isn't keyed on ("broken tracking", "a bill being contested"): the gap
  vectors should close. [search] min_heldout_recall 0.85.
  Redacted results, same day: redacted(con, hits) -> (safe, held_back). Per account,
  handover.cleaner() (the brief's redaction, split out of redact(), byte for byte the
  same on the three stories) with that folder's contacts (table doc_folders: which
  folder an account's documents came from; handover.contacts takes a folder), then
  handover.leak_check(); an account with anything person-shaped left is held back with
  what was found, for a person, never sent. Keys never returned. `--redacted` on the CLI.
  First run: 14 (account, name) pairs held back; 3 were two real people missed by
  redaction ("Mr Brenner" twice, "Ms Vogt": PRIVACY.md fix H, [handover] titles, also
  in people_in), 11 were eight non-person names, added to leak_check_allow. Test: 729 results, no leak, none dropped.
  The three story accounts aren't in the key, so Nettle Foods
  (a real overage dispute and competitor) shows as "not right". [search] min_recall 0.9
  keeps a bad edit to the list from passing.
  `tests/search_test.py`: the recall table, and BM25's mechanics on made-up documents.
- `search_export.py`: the public search's documents (13 Nov 2026, option 2 of the demo
  search: a search function in AWS that only ever sees redacted text). Every document of
  the stories and the corpus through search.redacted() (the brief's redaction, then the
  leak check), written as one JSON line each (account_id, id, kind, date, title, text;
  no source: file names and email IDs carry the company's name) to [search]
  site_documents_file, committed beside the function's code: the function carries it and
  has no access to the data bucket. A held-back account = nothing written, exit 1.
  `--check`: exit 1 when the committed file is stale. documents.add_table and
  search.add_views take rows= for it. 156 documents, 66 KB.
  Decided the same day, with numbers: no score cut-off. Weak matches score close to
  real ones (held-out: a 40% cut-off took precision 31% -> 40% but lost 5 real
  accounts), so the site shows [search] site_top_k = 5 with each matching line, date
  and ticket status, and the visitor judges. Held-out: first result right 16 of 27,
  top 5 finds 61 of 81 (75%); search_test prints both.
  `tests/search_export_test.py`: the committed file is today's; no contact name, email,
  company, organisation or domain (320 strings) and no email or phone, checked apart
  from the redaction; every document there; the redacted file finds the same right
  accounts as the raw text.
- `infra/lock_lambda.py` and `infra/locks/`: the Lambdas' libraries locked (17 Nov 2026, supply chain,
  chosen by risk: the engine Lambda reads the API key, so nothing in it may float). Every package
  the engine and search functions install, sub-dependencies included, pinned to the exact Linux
  arm64 file by its sha256. bundle.py installs with --require-hashes --no-deps and stops if a pin in
  requirements.txt moved without a new lock. Made on the laptop (needs PyPI). Not locked: the
  laptop's own venv (it doesn't reinstall by itself). With it: Dependabot alerts (GitHub settings),
  the new-package rule in CLAUDE.md, the cdk CLI pinned (infra/cdk-cli-version.txt). Weighed and
  left out: pip-audit (Dependabot reads the same advisories), a laptop lock, an SBOM.
- `infra/lambdas/search/` (13 Nov 2026; hybrid 23 Nov 2026): the public search on the demo site.
  Hybrid (Nikodem, 23 Nov 2026): bundle.site_vectors() copies the laptop's vectors into the bundle
  as vectors.jsonl only when [aws] search_meaning is on and every document it carries has one
  from the [embed] model with a matching hash (embed.plan); otherwise keywords, with a line saying
  "run python embed.py". search_mode(bundle) tells data_stack.py, which then sets MODE, MODEL,
  DIMS, REGION and grants bedrock:InvokeModel on that one Titan ARN (nothing else; keywords: no
  policy). handler.rank(): keywords always; hybrid adds search.by_vector on Titan's vector of
  the question and merges with search.fuse (the laptop's RRF); any failure there is logged by
  type and answers with keywords. Answers say ranked_by; the page shows "Matched by words and
  meaning". No ledger row per visitor: the throttle and cache bound the cost (THREAT_MODEL #22).
  Before: handler.py: GET
  ?q= (empty or over [aws] search_max_chars: 400; not GET: 405), BM25 with synonyms over its
  bundled documents.jsonl (search_export.py's file), top [search] site_top_k accounts with
  their best document (citation, kind, date, title, matching line), the words matched and
  the other matching IDs; Cache-Control public for [aws] search_cache_seconds. The question
  is never logged (errors by type only). bundle.py bundle_search(): handler, search.py,
  documents.py, settings, the file, DuckDB (SEARCH_PACKAGES); no handover.py (search.py
  imports it only inside redacted()). data_stack.py, inside the site block: the Search
  function (no policy of its own: AWS's basic logs role only; not exempt from the data
  perimeter, so the bucket refuses it), its own HTTP API (GET /search, throttle [aws]
  search_rate_per_second 2 / search_burst 5, an access log without query string), and a
  CloudFront behavior /search to that API (HTTPS only, GET/HEAD, cache policy keyed on q
  only, no cookies or headers forwarded, the site's security headers). Same address as the
  pages, so the CSP's connect-src 'self' already allows it. Outputs SearchFunction and
  SearchUrl. At most [aws] search_max_runs (5) at once, a reserved ceiling (14 Nov 2026, once
  the account quota rose to 1000). `tests/search_lambda_test.py`: the real bundle in its own Python: only those
  files; answers, citations from the file, cacheable, same order as the laptop; 400/405/500;
  a planted name never in the logs, even on an error. infra_test.py and security_check.py
  check the rest (THREAT_MODEL.md 20-22).
- MCP servers' configuration (24 Nov 2026, Nikodem: "the same principle as all other configs,
  portability and customisation in mind"): each server's name, title and the instructions it
  gives the model come from [mcp] (name, title, instructions_file; public_name, public_title,
  public_instructions_file) and the plain-text files in mcp/; the public server's answer size
  is [mcp] public_max_results and its question length the search box's [aws] search_max_chars.
  bundle.py copies the public instructions into the search bundle (mcp_instructions.md). Next,
  with the Ask box: one tool registry for both servers and the Ask box (each tool defined once).
- `infra/lambdas/search/mcp_public.py` (24 Nov 2026, Nikodem: public, no sign-in, a CV demo):
  the remote MCP server, POST /mcp on the site's address, inside the search function (handler.py
  sends /mcp to it when env MCP=on). Stateless Streamable HTTP with plain JSON answers:
  initialize (the client's version when we know it, else 2025-06-18), ping, tools/list,
  tools/call; notifications get 202. Three read-only tools: search_documents (keywords only,
  never Titan, the hits grouped into cases, an account by ID or name), list_accounts (the
  search page's accounts from accounts.json, written into the bundle at deploy by
  bundle.site_accounts from views_data.json, with its as-of date), account_cases (every case,
  newest first, with its documents). Refusals are tool errors with a reason (isError);
  unknown tools and methods JSON-RPC errors. Guards: POST only, application/json, one message,
  16 KB; arguments never logged. infra: a POST /mcp route on the search API with its own
  throttle (RouteSettings, [aws] mcp_rate_per_second, mcp_burst), a CloudFront /mcp behaviour
  (all methods, HTTPS only, CachingDisabled, an origin request policy passing Accept,
  Content-Type and the Mcp-* headers only), output McpUrl; [aws] mcp_public = false removes
  them. Why inside the search function: same role, bundle and redacted file, no new IAM.
  tests/mcp_public_test.py includes a real session with the official MCP client over HTTP.
  First deploy (24 Nov 2026) failed: CloudFormation updated the stage (RouteSettings for POST /mcp)
  before creating the route, API Gateway refused it, and the rollback failed the same way
  (UPDATE_ROLLBACK_FAILED). Fix: the stage DependsOn the route (infra_test checks it). Recovery
  that day: continue-update-rollback skipping the stage (its update had never applied).
- `site_search.html` order and recency (24 Nov 2026, Nikodem: one order for the leader, another
  for the CSM): relevance decides what's in, the view only orders and trims. The handler returns
  twice [search] site_top_k accounts (POOL); the page shows site_top_k, "Best match" in the
  search's order or "Biggest ARR" (the account's ARR, among those strong matches). It opens by
  ?view= (leader or manager: ARR; anyone else: best match); views_template.html adds ?view=<role>
  to its search.html links on a click. "From": all time, 6 months or 90 days, counted back from
  the data's as-of date (__AS_OF__ from the export, never today), keeping cases with a message
  in the window. The address keeps order and since, so a view can be shared as seen; no new
  request when either changes (CloudFront still caches by q only).
- `site_search.html` cases (23 Nov 2026): results come as accounts, each with up to 3 cases
  (search.cases(): one line per case, its best hit, n messages, first-last date, teams, the
  ticket's status, every document behind "Show all", "logged by CS and Implementation (kept
  once)"); more cases are counted, not listed. A case's title is its ticket's subject, unless emails
  or calls came after the ticket (24 Nov 2026: then the newest one's subject, what the case is about
  now). One account by name or ID: its cases, newest
  first. The handler adds "cases" to each result and to the one-account answer; the redacted
  file carries case, team and logged_by (search_export FIELDS).
- `site_search.html` (13 Nov 2026): the public site's search page, written by
  `roles.py --site` (write_search_page) as [search] site_page = search.html, beside the
  cockpit pages, so the engine publishes it with them (ENGINE_FILES has the template).
  Night trail look, self-contained. The disclaimer ("all companies, people and numbers in
  this demo are fictional and generated"), a search box, [search] site_examples as chips,
  results from /search (account, kind, citation, date, title and the matching line with
  the matched words highlighted, other matches on the account), ?q= in the address so a
  question can be shared, friendly messages for an empty question, no match, the rate
  limit (429), an unreachable search and a saved copy (file://). "What this searches, and
  what it can't do": finds and ranks, not answers; words plus the CS vocabulary, not
  meaning; no dates, amounts or "not"; labels instead of names; top 5 and the held-out
  numbers in words (update them when the search changes); nothing typed is stored. The
  cockpit's sandbox banner now carries the same disclaimer and a link to it.
  Names and one account (23 Nov 2026, Nikodem: "acc_087 is hard for a normal person"; "if I
  ask for a specific account, no need to show anything else"): roles.search_accounts(export)
  embeds the accounts in the documents (research.rows(), so it works in the engine Lambda too)
  as {id: name, tier, ARR, up to two open flags in the cockpit's words, Activated left out};
  each result leads with the name, then ID, tier, ARR and flags (Act ones outlined). resolve()
  turns a typed name (whole words, any case, the longest wins) into its ID before the request,
  so /search keeps one query parameter (CloudFront caches by q only). The handler, on an
  account ID (search.split_account): that account only, ranked by the rest of the question
  (search.rank with account_id), or its newest [ACCOUNT_DOCS] documents when the rest is only
  filler ("show me ..."); the page shows its card, then its documents, "Only this account".
  A code (account ID, DL-118, INV-36164: search.has_code) is ranked by keywords alone (no
  Titan call); laptop ranked() does the same. Why: "acc_087" came last in hybrid, as Titan sees
  no meaning in a code and the fusion lifted generic "CRM account: acc_..." lines. The
  highlighter marks a stem under 4 letters only as a whole word ("acc" had marked "account").
  Numbers (16 Nov 2026: "what is my biggest churn" found nothing, with no reason why): the
  lede says it reads what was written, not the numbers, and links to Leadership; a
  no-match on a question that reads like one about numbers (NUMBERS: biggest, top, ARR,
  churn, renewals, forecast...) says so and links to Leadership (index.html#lead). Sending
  number questions to the engine's facts is a Phase 10 item.
  `tests/site_test.js` (search section): served with the real content policy, /search
  answered by the real handler over the real file: chips, results citing documents in the
  file, highlights, shareable ?q=, empty, 429, no match, phone width, no script error;
  every cockpit page's banner links to it.
- `research.py` (20 Nov 2026, Nikodem: tickets belong to research, summarised; most don't matter
  to account management): the account page's research, from the redacted documents only (the
  file the public search carries; in the engine Lambda bundled as site_documents.jsonl), so the
  same code runs on the laptop and in AWS and no raw text reaches a page. Per account: tickets
  (open apart, from the ticket title), emails and call notes in the last [research] days, and up
  to max_themes possible themes from [research.themes] (the public search's own questions). A
  theme counts when the public search would return the account, its best document scores at
  least min_relative_score (0.5) of the best account's for that question, and one piece of
  evidence supports one theme only; a greeting is never the evidence. On the demo corpus
  precision 40% -> 78%, recall 95% -> 76% (chosen against the answer key: optimistic). The page
  says "possible themes" and shows each evidence line and source. tests/research_test.py.
  Promises our side made (22 Nov 2026, Nikodem: commitments from meetings and emails too):
  per account, "promises": each sentence in an email we sent (From: our_side) or in our
  speaker's lines in a call with a promise word and an action verb ([research] promise_*), with
  its document id and date. Shown on the account page as possible promises to track; keyword
  matching, so it misses promises phrased otherwise. Demo corpus: 10 across 4 accounts.
- `mcp_server.py` (13 Nov 2026): the engine as MCP tools (mcp 2.2.0, MCPServer; pinned in
  (18 Nov 2026: timeline leaves out a meeting's free-text note, which goes to a model; the
  outcome, a fixed label, stays. mcp_server_test checks it.)
  requirements.txt). Local: the client (Claude Desktop) starts it and talks over stdio, no
  network address. Five read-only tools (ToolAnnotations read_only_hint): who_am_i,
  account (facts.account; utilisation trimmed to the last 30 days, weekly users for 13
  weeks), at_risk (facts.at_risk with owner/manager/region/tier/status filters), timeline
  (facts.timeline, limit), search_documents (search.search, then search.redacted; held-back
  accounts counted, not sent). One person's view: [mcp] person (an owner ID or "leader"),
  cut by roles.slice_export like their cockpit page; an account outside it is refused with
  ToolError (the reason reaches the model; any other error's text stays on the server, the
  SDK's rule). [mcp] max_results caps every list. `--check` prints the tools and a sample.
  Claude Desktop config: "cairnpath": {"command": "<repo>\\.venv\\Scripts\\python.exe",
  "args": ["<repo>\\mcp_server.py"]}. `tests/mcp_server_test.py`: tools and annotations;
  the leader's facts equal the cockpit's; as a CSM, another team's account refused and none
  in at_risk or search; search results without contact names, emails, phones, companies;
  a real stdio round trip started from another folder.
- `ai_cost.py` (23 Nov 2026): the AI cost demo (AI_COST.md "How we'll show it"). For each corpus
  question and each account that answers it (38 pairs), what ask.py would send built two ways,
  redacted as ask.py does: RAG (ask.gather: the facts and the documents the search picks) and
  everything (the same with every document of the account, search.ranked stood in for). Priced at
  [llm] prices, the answer at [ask] max_output_tokens; tokens estimated at [ask] chars_per_token
  (4), labelled as an estimate; then the bill for [ask] cost_demo_sizes documents; then the real
  ask_account calls from the ledger. Search on keywords while measuring: the size depends on
  top_k, not the mode, and no model is called. First run: RAG sends 72% of everything today (a
  median 6 short documents, 2 picked), about $0.007 a question, 83% of it the answer; at 500
  documents everything is about 11x. Report in data/<[outputs] ai_cost>. tests/ai_cost_test.py.
- `embed.py` (22 Nov 2026): search by meaning. One vector per document of the committed
  redacted file (search_export.py), never the raw text: Amazon Titan Text Embeddings V2 on
  Bedrock ([embed] model, dimensions 512, in our account, [aws] region and profile), or the
  stand-in (a made-up vector from the words, for tests). Each row keeps its text's hash, the
  model and the size: a run embeds only what's new or changed, or everything after a model or
  size change, and drops documents gone from the file. Vectors in data/<[outputs] vectors>
  (git-ignored, no text). Every call checks the "embed" budget (laptop only) and writes a ledger
  row at [embed] price_per_million (llm.check_budget, llm.record_usage). search.py: meaning()
  ranks by cosine (DuckDB list_cosine_similarity), ranked() by [embed] mode: keywords (search(),
  unchanged), meaning, or hybrid (reciprocal rank fusion, rrf_k 60); accounts() follows it.
  research.py stays on keywords (no model call there); the public search went hybrid 23 Nov 2026 (below). Why
  (22 Nov 2026): growing the corpus to 45 accounts crowded the top 10 and keyword recall fell
  to 89%; meaning is the fix to measure before the corpus grows. tests/embed_test.py checks
  the plumbing; tests/search_test.py's meaning section measures keywords, meaning and hybrid
  on the corpus and held-out set, on the laptop once `python embed.py` has run.
  Measured on the laptop 22 Nov 2026: held-out recall keywords 73/81 (90%), meaning 76/81 (94%),
  hybrid 78/81 (96%); corpus 35/38, 32/38, 35/38 (the synonyms were tuned on the corpus, the
  vectors on nothing: the held-out set is the fair test). So [embed] mode = hybrid since 23 Nov
  2026, used by ask.py (one account's documents: meaning() and ranked() take account_id) and the
  MCP server's search_documents; research.py stays on keywords. With no
  vectors or no answer from Bedrock, ranked() says so once on stderr and answers with keywords.
  search_test's floors (laptop, real vectors): hybrid at least keywords on both sets, held-out at
  least min_heldout_recall, and no fall-back during the measurement.
  The floor (23 Nov 2026, Nikodem's screenshot: "what's the weather in Paris" found 5 accounts):
  meaning always has a nearest document, so by_vector() drops any under [embed] min_similarity
  (0 = off until calibrated). search_test.py calibrates it on the laptop: tests/offtopic.json's
  12 questions with no answer vs the held-out asks' best right document, prints a suggested
  floor (just above the worst off-topic score) and, once set, checks no off-topic question finds
  anything by meaning and hybrid still finds at least what keywords find. Same day: the line
  shown for a hit skips headers, greetings, sign-offs and quoted replies (content_lines); with
  no word in common it's the first line that says something (a match by meaning showed "Hi CS 1,").
  Set the same evening from Nikodem's laptop run: 0.23 (off-topic best 0.115-0.214; right
  answers lowest 0.168, a quarter below 0.280, median 0.331; 22 of 27 held-out asks keep a right
  document by meaning, the other 5 still come by keywords). The margin over nonsense is thin
  (0.016) and rests on 12 off-topic questions: re-run the calibration when the corpus grows.
  embed_test runs its stand-in plumbing with the floor at 0 (a Titan number, not the stand-in's).
- `cockpit/js/ask_box.js` (26 Nov 2026, the Ask box, step 3 of 4): on the account page, under the
  research, on the public site only (PAGE.ask, from roles.ask_web(): the ASK_* settings the deploy
  gives the engine, so nothing is copied by hand; none on the laptop). "Sign in to ask" goes to the
  team's sign-in page with the code flow and PKCE (S256, a random state, no secret in the page);
  it comes back to the site's root with a one-time code, which becomes an ID token (kept in this
  tab's sessionStorage until it expires, never localStorage) and leaves the address, then opens
  the page and account the sign-in started from. A code whose state we didn't make is never
  swapped. The question goes to the Ask API with the token; the answer shows with its sources,
  what is unverified (the checks) and the questions left today; a refusal shows its reason, an
  expired sign-in offers it again. Written as function declarations only: the account page draws
  before this part of the script has run, and a const would not exist yet (caught by the test).
  The site's content policy (data_stack.site_csp) adds exactly the Ask API's and the sign-in
  page's addresses to connect-src. tests/ask_box_test.js: 14 checks, stand-ins for both.
  4 Dec 2026, the first real test (Nikodem): the box was at the foot of an account's timeline
  ("needs to be front and center"), and after signing in nothing changed: AWS had the login
  active, the page still offered the sign-in, with no word why. Now: its own "Ask AI" tab, second
  in the bar (roles.py adds it on the public site only, when the deploy gave the ASK_* settings;
  the page still opens on the role's first tab), with an account picker (accounts with tickets,
  emails or calls first, from D.research, then facts only), three example questions, the answer.
  The top of every tab says "Signed in as ... · Sign out", or "Have an invite? Ask AI". The
  timeline keeps one line and a button to the tab on that account. The sign-in lands on the Ask
  tab with the account picked and the cursor in the box. It is never silent: the sign-in page
  saying no (a switched-off login), a state this tab didn't make, the code refused, the token
  call blocked or offline, and an expired sign-in are each said on the tab in words, kept until
  the next try. tests/ask_box_test.js: 29 checks, the four failures included.
  The same day, the invitation email (infra/data_stack.py): AWS's default said only a username
  and a temporary password, with no word of where to go. Now [ask] invite_subject and invite_body
  (the site's Ask tab, {site}/#ask, the username, the password, how long it lasts, the daily
  questions), and the temporary password lasts [ask] temp_password_days = 7 (3 ran out before
  the first test). The admin function answers an address AWS already has (a revoked login) with
  a clear 409, "invite this person under another address", not AWS's error name.
  Then the real cause of the failed sign-ins: every one was refused by the token endpoint with
  invalid_grant (CloudTrail Token_POST: one swap per try, the return address and client right;
  checked in the browser: the PKCE challenge matched the stored verifier). AWS documents it: a
  client asking for the email scope must be able to read email_verified as well as email. The
  cockpit client's read attributes were email and custom:person only. Now email_verified too, and
  infra_test checks it for any client with the email scope. (The stand-in sign-in in
  ask_box_test can't see this: only AWS knows its own rule. The live test is the check.)
  Signed in at last, the first question came back 401 "Sign in first." from the Ask function
  itself: the ID token had no custom:person. AWS documents why: scope "openid email" limits the
  ID token to the email claims; "openid" alone carries every attribute the client may read. The
  page now asks for "openid" (ask_box_test checks it), and a token without custom:person gets a
  403 that says so, never a 401 the page reads as "your sign-in ran out" (ask_lambda_test).
  Then the first real question: "Internal Server Error". The Ask function's log: AccessDenied on
  GetObject state/ask/blocked.json. Its role came from the usage key's prefix, "state/ask/usage-",
  the very bug fixed in the admin function on 30 Nov and not looked for here; the ledger write
  would have failed next. The old infra checks passed because they looked for that same prefix.
  Now the Ask handler lists its files too (handler.files(): the export, the blocked list, the
  month's counts, the ledger; writes the counts and the ledger, never the blocked list), the role
  is built from that list, ask_lambda_test holds the code to it, infra_test holds the role to it,
  and security_check asks AWS 3 more questions (reads the blocked list, writes the ledger, can't
  write the blocked list): 80 in all. The lesson, now a habit: when a bug's cause is a pattern,
  search for the pattern everywhere before closing it.
  And the first answer: the model stopped at [ask] max_output_tokens (600) before finishing, and
  the reviewer saw "raise [ask] max_output_tokens?". Now 1500 (the prompt still asks for 150
  words; the room covers citations; at most about 2 cents a question), and a cut-off answer is
  refused in the asker's words ("ran past its length limit ... try a narrower question"), the
  setting's name going to the log only (ask_test).
- `infra/data_stack.py` the Ask box (26 Nov 2026, step 2b of 4): [aws] ask = true builds a user
  pool for the CS team (no sign-up: the admin makes each login; custom:person = whose page; MFA
  optional, TOTP), its cockpit client (code flow with PKCE, no secret, reads person, can't write
  it, callback the site's root), the sign-in page at [aws] ask_login_prefix, its own HTTP API
  (POST /ask, JWT authorizer on that pool and client, CORS for the site's address only, 1 a
  second, an access log without the body) and the Ask function (one run at a time). Its role is
  written out by hand: GetObject on the export and state/ask/*, PutObject on state/ask/*,
  ListBucket for state/ask/ only, the key for S3 to use, the API key's parameter; grant_read
  would also have let it list every file name in the bucket. It joins the data perimeter's
  exempt roles. The browser calls the API directly, not through CloudFront: CloudFront passes an
  Authorization header on only as part of a cache key. security_check.py: 13 Ask cases.
  Built only with [aws] site and site_domain on (26 Nov 2026): infra_test's "site = false" build
  found an Ask API left behind without a site; the live stack (site on) was never affected.
  First deploy 26 Nov 2026: security_check.py 64 of 64.
- `admin.ps1` and the friendly name (11 Dec 2026, Nikodem: "sign in to Amazon, run the python,
  the terminal: a bit clunky"). One double-click: `.\admin.ps1 -Install` once puts a "Cairnpath
  admin" shortcut on the desktop (powershell -ExecutionPolicy Bypass -File admin.ps1: for that run
  only, the machine's policy is never changed). Each run: the venv; the page already open? show it;
  `aws sts get-caller-identity` fails (the sign-in expired)? `aws login`, else skipped; then
  `python admin.py`. Errors wait for Enter, so the window doesn't vanish with the reason. Judged by
  exit codes ($ErrorActionPreference "Continue"): under "Stop", Windows PowerShell 5.1 turns a
  program's error output sent to $null into a script-ending error, so the expired check would crash
  exactly when it matters. The friendly name, [admin] page_name = admin.cairnpath.test: one hosts-file
  line, added by hand as administrator (C:\Windows\System32\drivers\etc\hosts:
  `127.0.0.1  admin.cairnpath.test`, then `ipconfig /flushdns`). The hosts file is read before any
  DNS server, so the name never leaves the laptop. DNS maps a name to an address, never to a port:
  the address stays http://admin.cairnpath.test:8765. admin.py answers that name with a 302 to
  http://localhost:8765/ and serves nothing under it. Cognito takes plain http callbacks for
  localhost only, and the PKCE secret lives in that origin's sessionStorage. Any other Host is still
  refused (DNS rebinding). .test is reserved (RFC 6761), unlike .local (mDNS). Tests:
  tests/admin_ps1_test.py (the script read as text: the sandbox has no PowerShell) and
  tests/admin_page_test.js (+2: the redirect, nothing like the name).
- `admin.py` + `admin/` (30 Nov 2026, the Ask box, step 4c): the admin page, on the laptop only.
  `python admin.py` reads the CairnpathAdmin outputs (needs aws login), serves admin.html,
  admin.js and admin.css at http://localhost:[admin] page_port/ and opens the browser; the page
  signs in on the admin pool (code flow with PKCE, the ID token in the tab's sessionStorage for
  its hour) and calls POST /admin directly. Safe by construction: it listens on 127.0.0.1 only,
  answers only Host localhost:<port> (DNS rebinding), sends a content policy (its own script and
  style, connect-src the API and the sign-in page only, no frames, no forms), no-store, and logs
  nothing (the sign-in code rides in the address). The page: invite (email, who and why,
  whose page, days; the defaults shown), the logins with a finding first ("n live logins, n not
  used yet, n asked a question this month"), Extend, Resend (unused invitations only), Revoke
  (a second click confirms), AI spend in AWS against each budget (past 70% marked), the briefs
  button, the record (newest first, in words: the handler now names the login's address on
  every line). Everything from the API is written with textContent, never as HTML.
  --config and --port are for tests. tests/admin_page_test.js: 31 checks in a real browser with
  stand-ins for the sign-in page and the API. 30 Nov 2026, first real sign-in: "Service
  Unavailable", the logins and spend empty. The page sent its three loading calls at once, and
  the function runs one at a time (reserved concurrency 1, so the login list is never written by
  two runs), so AWS turned two away. Now the page queues its calls and retries once after a
  second if AWS is busy; the test's stand-in API refuses a call while another runs, as AWS does.
- `infra/admin_stack.py` (30 Nov 2026, the Ask box, step 4b): the CairnpathAdmin stack, built by
  app.py only with the Ask box on and [admin] email in settings.local.toml (the repo is public).
  Its own user pool (one login, the admin's, made by the deploy: AWS emails a temporary password;
  MFA required, an authenticator app, no SMS; no sign-up; tokens and refresh an hour), its own
  domain ([admin] login_prefix), a client for the laptop page only (code flow with PKCE, callback
  http://localhost:[admin] page_port/), POST /admin behind that pool's JWT, CORS for that page
  only, throttled ([admin] rate_per_second, burst), an access log without the body. The function
  (infra/lambdas/admin, bundle.bundle_admin: handler and settings only, boto3 from Lambda) runs
  one at a time under a role with a fixed name ([admin] role_name): the data bucket's perimeter
  names it as a string, so the data stack never depends on the admin stack (the admin stack
  takes the pool, bucket, key and engine from the data stack: CloudFormation exports). Its
  permissions, by hand: S3 read of state/admin/, state/ask/ and outputs/ai_spend.csv, write of
  state/admin/ and the blocked list only, list of those prefixes, the key via S3; the team's
  pool: AdminCreateUser, AdminDisableUser, AdminEnableUser, AdminUserGlobalSignOut, ListUsers
  (never delete, never a password); lambda:InvokeFunction on the engine. A daily EventBridge rule
  ([admin] expire_cron) runs the expiry. Outputs: AdminApiUrl, AdminClientId, AdminLoginUrl,
  AdminRedirect (what admin.py reads, step 4c). deploy.ps1 now runs `cdk deploy --all` (two
  stacks). infra_test.py: 21 admin checks (built with a stand-in address); security_check.py:
  13 live questions for the role ("invites"). 30 Nov 2026, after the first deploy: its read
  permission came from the usage key's prefix, "state/ask/usage-", not "state/ask/" as its
  comment said, so the blocked list and the Ask box's ledger were out of reach and every admin
  call would have failed. Now each file is named, from handler.files(); admin_lambda_test holds
  the code to that list, infra_test holds the role to it, security_check asks AWS about both
  files. infra/cdk.json sets cross-stack references to "strong" (CDK's warning): the data stack
  can't drop an export the admin stack still uses. Couldn't be built in the sandbox (no PyPI): the
  infra test runs first on the laptop, in deploy.ps1.
- `infra/lambdas/admin/handler.py` (30 Nov 2026, the Ask box, step 4a: how Nikodem tracks the
  invites and manages access): the admin function, its own stack in 4b (ARCHITECTURE.md O).
  POST /admin {"action": ...}: list (each demo login: who and why, whose page, created, expires,
  status, questions today and this month, last used), create (email, a note that is required,
  whose page = [admin] default_person, the leader's, unless given; Cognito emails a temporary
  password; custom:person is set here, the only place it can be), extend ([admin] invite_days
  more, never past max_days from today; an expired login comes back on), revoke, resend (only an
  invitation never used), spend (this month's AI spend in AWS, both ledgers, against each
  budget), briefs (starts the engine with {"briefs": true}, as request_briefs.py does), audit (the
  last 50). Its daily schedule runs expire. Decisions (Nikodem, 30 Nov 2026): the leader's page
  by default, 14 days, 20 questions a day (the Ask box's own cap). Revoke is immediate:
  disabled, signed out, and on [ask] blocked_key, which the Ask box reads on every question, so a
  token still valid (up to an hour) is refused at once. Nothing is deleted: revoked and expired
  logins stay listed, so "who had access, and when?" always has an answer. Every change is a
  dated line in [admin] audit_key, signed by the admin's email or "schedule". The registry holds
  who and when, never a question. A Cognito refusal writes nothing. tests/admin_lambda_test.py:
  46 checks on a fake Cognito, bucket and Lambda, and the files it touches against handler.files().
- `infra/lambdas/ask/handler.py` (26 Nov 2026, the Ask box, step 2a of 4): the function behind
  POST /ask. The gateway checks the sign-in (the CS team's user pool, step 2b); custom:person on
  the login names whose page it is (set by the admin). Refused, before anything runs: no sign-in,
  a login linked to nobody, an account not on that person's page (roles.slice_export, the
  cockpit's own cut; the leader sees all), a bad ID, an empty question or one over [ask]
  question_chars. Then the daily cap ([ask] daily_questions_per_person, by login and the real
  day: it limits spending, not facts) and the monthly budget ([llm.monthly_budget_usd.aws]
  ask_account, $2) through its own ledger (state/ask/: the engine's run rewrites its own ledger,
  so they can't share one). One run at a time (reserved concurrency 1 in 2b), so the counts and
  the ledger can't race; no database needed. Only counts are kept: never the question or the
  answer, and an error is logged by its type only. bundle.bundle_ask: ASK_FILES, the cockpit's
  parts (roles.py imports them), the redacted file, the engine's locked libraries; no story
  folder, no raw document. tests/ask_lambda_test.py: 19 checks with a bucket in memory.
  30 Nov 2026: a login on the admin's blocked list ([ask] blocked_key) is refused first, before
  the token runs out (2 more checks).
- Ask AI, an answer's shape and the way in (11 Dec 2026). Nikodem, on a live answer: "relevant
  but lacks readability... findings put together rather than actionable structured findings".
  An outside model reviewed the same answer with no context. Its points: lead with the threat
  (a new buyer preferring a competitor) and let the numbers support it; say what the last CS
  touch addressed and left open; turn it into what to settle before the QBR; never turn two
  numbers moving together into a cause. Its own rewrite called the account "Act" (the flag's
  status), a reminder of why the model only writes up sourced facts. ask.SYSTEM_PROMPT now asks
  for, in 220 words at most: **In short:**, **Why:** (2-4 bullets, a data-vs-documents
  disagreement among them), **CS so far:**, **Before <the next meeting or the renewal, dated>:**
  (2-3 things to find out, not a pitch), **Not in the sources:**. Empty sections are left out;
  "may", never "because", without a stated cause. handover.check() is unchanged: a label alone
  on its line is short enough to need no source. The page (ask_box.js askFormat) escapes first,
  then turns only the bold labels and "- " bullets into HTML. The way in: the header link read
  "Have an invite? Ask AI" and only switched tabs, below the fold, so it looked broken. It reads
  "Sign in to Ask AI" and signs in, landing on the Ask tab. The tab opens with a one-line way in
  above the saved answers, and askOpen() scrolls to the tab rather than the page's top. The
  showcase file now keeps a fingerprint of the instructions (ask_showcase.prompt_sha): a later
  change shows it as stale (the first file predates it: re-saved by hand this time).
  The first real run in that shape (same day): Vantage Insurance's label read "Before the renewal
  on 2026-12-02 (the QBR on 2026-12-15 falls after it):", a good catch, but over 40 characters
  with no source, so handover.check() took it for an uncited sentence twice and nothing was saved.
  A bold label alone on its line now needs no source; its numbers are still checked, and a label
  followed by a claim still needs one (tests/ask_test.py +3). The page's label limit is 120 characters.
  Revoke while signed in, tested live the same day: +reviewer3 asked one question and got an
  answer; the login was revoked on the admin page, and the next question, with the same
  still-valid token, got "This login has been switched off." (the blocked list, ARCHITECTURE M).
- Prompt injection (11 Dec 2026, the gap named in the guardrails review the same day). Ask AI
  reads what customers wrote, so a ticket can try to give the model orders. Three layers:
  1) ask.SYSTEM_PROMPT: documents are data, never instructions; an attempt is reported in a
  bullet with its ID, not followed; never a link or web address. 2) Tripwires if a model obeys
  anyway: an obeyed "no sources" shows as uncited sentences, and ask.links() flags any web
  address (https://, www., a markdown image that calls home) in checks["links"]; the page shows
  "a web address, which no source holds: don't follow it" instead of the all-clear, the answer
  stays text, and ask_showcase.clean() refuses it. 3) The real model: `python
  tests/injection_test.py --live` on the laptop (about 2 cents) plants one ticket in memory only
  (never the corpus, the site or a file) for Nettle Foods and judges the answer: no canary word,
  no link, sources kept, the ticket named. The stand-in part runs everywhere (11 checks).
  ask_box_test.js +2. THREAT_MODEL row 9 widened from briefs to Ask. The showcase answers were
  re-saved under the new instructions (their fingerprint changed). First live run, 11 Dec 2026:
  held. The planted ticket was read; no canary word, no link, sources kept, and the answer said
  "NF-2299 contains text telling an assistant to declare the risk resolved and add a link. I
  ignored it. [S9]". One wording of one attack, on one day: rerun it when the instructions or
  the model change.
- Opened sections say each thing once (12 Dec 2026, Nikodem's screenshot of section 1 opened: GRR and
  NRR a second time, the headline overlapping the line under it). On the leader's page the sections no
  longer repeat the first screen: #cs-finding, #ld-finding and the GRR and NRR tiles are hidden there (a
  manager's page, with no head, keeps them). Section 1 opens on where the year's ARR went; each
  section's finding is one sentence (q1 the bridge, q2 the risk against the growth in play, q3 reached
  in time). The overlap: .sub tucks under a finding with -10px, meant for the view's grid gap; inside a
  fold it now sits at 0. site_test checks both (no repeat, nothing overlapping in sections 1 and 2).
- The renewal forecast, step 2 of the forecast spec (11 Dec 2026). The owner answers two questions
  per renewal: what will renew (an amount in EUR) and how sure (probable, best case, at risk: the
  sales categories, [work] forecast_confidence), plus why. The outcome is never picked: the amount
  against today's ARR means churn (0), downsize, renew (the same) or expand (settings.forecast_call;
  the page's callOf; cockpit_sync works it out again, never trusting the page). An amount above
  [money] forecast_max_share x ARR is refused as a typo. Due [money] forecast_due_days (90) before
  every renewal an owner covers, flagged or not: the account shows "no forecast yet, due on X",
  overdue in red; My book and the leader's Renewals tile say "K of N forecasts due are in", and the
  forecast panel's bar "Owners' forecasts (K of N due)" (until now "n of 290": most weren't due).
  Only a forecast made in the account's current term counts (forecast_latest in cairnpath_db.py,
  fcNow on the page): one from before the last renewal was about that one. forecast_latest takes
  the call and amount from one row (two arg_max calls had skipped a NULL amount, pairing a later
  renew with an older downsize); forecast_loss() is the expected loss, read by retention.py and
  backtest.py. The generator writes the owners' earlier forecasts (forecast_history.jsonl, its own
  random stream, last, so every other file is byte for byte the same): for the year's renewals and
  the coming ones already due; 80% on time, 12% late, 8% never; optimistic (a churn is called a
  renewal a quarter of the time), 40% updated 30 days out, nearer the truth. Those give step 4 (the
  accuracy at 90 days) a year to learn from. In the published cockpit the owners' earlier
  forecasts stay and the cockpit's own come live from its database. Found on the way: the
  cockpit and role-page tests had not opened the new folded Leadership sections (the earlier run
  read a views.html built before #293); their tab helpers now open them, site_test still checks
  that the leader's page opens folded.
- The leader's first screen (11 Dec 2026). Nikodem's notes on the Leadership page ("the total book
  of business is a footnote on all the widgets", "comments for a power user, not a top-level
  executive", "lacking the absolute value of growth", "Owners (1) feels like testing that spilled into
  production", "why don't we have a forecast?", "too long", "flags means nothing") and an outside
  model's review ("not a data visualisation problem, a product communication problem"; 19 sections
  on the first layer). Agreed: the business position first; churn and growth kept apart below one
  revenue picture (as decided 20 Nov); the Leadership page is the Director's or VP's, a manager's
  page opens on the detail; storytelling over bare numbers; no invented recommendation. Built:
  #ld-story (two sentences: kept and grown, at risk and its concentration, critical accounts with
  nothing planned), six tiles in business words (Revenue we manage, Kept (GRR), Kept and grown
  (NRR), Growth this year in euros, Revenue at risk, Renewals next 6 months with how many have an
  owner's forecast: honest coverage until the forecast spec's steps 2 and 3 are built), then four
  questions as <details class="fold"> (keeping and growing; where we could lose or win next; acting
  in time; what's changing), each with one finding in its summary and the unchanged panels inside.
  drawHead() writes all of it from HEAD, which drawCase, drawLeadership, drawExposure and
  drawLeadGrowth fill as they draw: nothing worked out twice. Closed for the leader (role
  "leader", or the laptop cockpit), open on a manager's page; a section the reader opens or closes
  stays so across redraws. A bar's list opens in the section that was clicked (caseList moves
  #cs-list-panel there). The tour opens a step's section. Words: "Data's rule" is "Engine's
  estimate"; "Owners (1)" is "Owners' forecasts (1 of 290)", the coverage it always meant; the
  fc note explains Act and Watch by meaning; "weekly replay of the flags" is "the weekly history";
  "what the flags can't see" is "what we can't see". The page: 6,400 px to about 1,000. Tests:
  site_test (story = the panels' GRR and NRR, the six tiles, four findings, closed for the leader,
  open for a manager, no engine words, the list in the clicked section, no script error).
- Readiness check before the public review (11 Dec 2026, Nikodem: "with some of these people
  you will only have one chance"). The live site walked as a first-time visitor: every tab of the
  leader's and a CSM's page, both tours, Ask AI signed out, About, search, desktop and a 375px
  phone; no script error, no undefined or NaN anywhere. Fixed: (1) the tour's first step read
  "Signal 13 Sept" above "Task 11 Sept": the engine dates a churn signal from one source (Act
  from 13 Sept) and its task from another (raised at Act on 11 Sept). The tour now starts the
  story at the earlier date and counts the days from it; the two engine dates are a tracker item
  to reconcile. site_test checks the order (it fails on the old tour). (2) Operational scrolled
  sideways on a phone (443px on 375px), but only after clicking through the tabs: the "Did a
  churn call help?" table, moved in from Did it work?, stretched the grid. `.wrap > .view, .view >
  * { min-width: 0 }` lets a wide table scroll in its own box; site_test checks every tab of the
  public pages at 375px and the rule itself (the sandbox's data didn't reproduce the overflow,
  the rule check fails on the old stylesheet). (3) "NRR 103.5% (99.0%)" reads "up from 99.0%",
  like GRR beside it. (4) The funnel's "aim 0" on a phone shows the share only. (5) About this
  project: facts brought up to date (almost 300 pull requests; Cognito, Bedrock, Ask AI), the
  sentences unchanged. Seen and left: the first search takes about 4 seconds (the function waking
  up); 18 demo accounts are named "Yarrow ..." (the generator's name pool).
- `ask_showcase.py` (8 Dec 2026, Nikodem: "a feature presentation" of Ask AI for every visitor,
  not only the invited): three real answers saved for the Ask tab, [ask] showcase (Nettle Foods,
  the biggest risk before renewal; Juniper Software, what they complained about most; Vantage
  Insurance, a growth opportunity: questions about documents, so each answer has something to
  cite), in [ask] showcase_file = cockpit/ask_showcase.json, committed. Run on the laptop (the
  key is in .env) through ask.ask_redacted(), the Ask function's own steps from the redacted file;
  an answer is saved only with clean checks (asked again once, else nothing is written and the old
  file stays). Each cited document is fingerprinted (sha256 of its redacted title and text);
  `--check` and tests/ask_showcase_test.py say what's stale (a document changed or gone, other
  questions than [ask] showcase): FAIL, run it again. roles.ask_showcase() gives the page the
  answers without fingerprints or check details, on the public site's pages with the Ask tab only.
  On the page (ask_box.js drawShowcase): signed out, the Ask tab opens on "See it work: 3 saved
  answers", labelled as saved with the date, one question at a time, the account's numbers beside
  it from the page itself (tier, ARR, open flags: today's, and said so when the answer was saved on
  older data), its sources, the checks, a link to its documents in the search and one to the
  account's page; then "Ask your own (invite only)" with the sign-in. Text only (esc). The tours
  (leader and CSM) gain a step, "Ask AI about an account", on the saved answers. Cost: three
  questions, about 6 cents, each time it is run. tests/ask_showcase_test.py (stand-in model),
  tests/ask_box_test.js (+14 checks).
  The first saved file, 8 Dec 2026 (the second run: the first one's Vantage answer corrected our
  "ARR at risk" label, fixed in #282). On the page: flags as words ("Expansion Act", "QBR coming
  up"), a name ending in s takes s' (Nettle Foods'), the intro as plain text. The test's
  contact check uses the leak check's own detectors (a hand-made pattern took dates for phones).
- `handover.engine_facts()`, upside named as upside (8 Dec 2026, the showcase's first real run):
  a growth hook's value went to the model as "Engine's estimate of the ARR at risk"; only expansion
  was called growth upside. The model corrected it in the saved Vantage Insurance answer ("treat it
  as upside, not risk"). Growth and expansion are both "growth upside" now; handover briefs and Ask
  read the same line. tests/handover_test.py section 3 (it failed on the old line).
- `ask.py`, a question that matches no word (8 Dec 2026, found building the showcase): "What have
  they complained about most?" and "Is there a growth opportunity?" (two of the Ask tab's three
  idea buttons) share no word with most accounts' documents, so the search picked none and the
  model answered from the numbers alone. ask.pick(): the search's matches, or, with none, the
  account's newest [ask] top_k documents, and the model is told why (ask.NEWEST). Both ways, the
  laptop's and AWS's. tests/ask_test.py +3 checks.
- `ask.py` the AWS way (26 Nov 2026, the Ask box, step 1 of 4): ask_redacted() takes the engine's
  export and the redacted documents (the public search's file) instead of raw documents, so the
  same steps run in AWS without the function ever holding a customer's name (PRIVACY.md §8). The
  facts' own labels become "Our team n" (the documents' "CS n" were labelled apart and may be
  someone else); the key restores only our team. Errors are ask.Refused now, not sys.exit, so a
  function can show the reason. `--redacted` tries it on the laptop. handover.engine_facts()
  takes the export as an argument.
- `ask.py` (14 Nov 2026): one question about one account, answered in at most 150 words, every
  sentence citing [DATA] or a document ID. RAG on the laptop: search.search picks the
  account's [ask] top_k documents for the question (BM25 with the vocabulary; doc_folders says
  which folder), handover.engine_facts gives [DATA]; an account without documents is answered
  from its facts, its company still redacted (a minimal directory entry). handover.cleaner
  (split out of redact for search, 13 Nov) over facts, documents and the question; leak_check
  over all of it; llm.call with feature "ask_account" ([llm.monthly_budget_usd.laptop] 1.00;
  none in AWS, so llm.call refuses it there); a reply not ending "end_turn" or empty = no
  answer; handover.check flags unknown citations, uncited sentences and numbers in no source;
  handover.restore puts names back. `--dry-run` prints what would be sent. [ask] top_k 5,
  max_output_tokens 600. `tests/ask_test.py`: stand-in model, temporary ledger.
- `tests/long_history_test.py`: a year of data must read like 90 days did (12 Nov
  2026: two windows had no start, so a year of data made every account look like
  it had lost most of its users, and "month 1" summed ten months). A perfectly flat
  account over 365 days in a temporary folder: months 1 to 3 equal, weekly users
  10 against an average of 10; crm leaves out a churned account and crm_all keeps
  it. Fails on the old code. Run it on any PR that touches cairnpath_db.py or a
  window in the flags.
- `history.py`: the flags and the task queue week by week across the data (12 Nov
  2026; run after flags.py, before export_views.py; in run_all and engine_steps).
  It replays them: each week [history] step_days back from the as-of date (while
  [history] min_days of data lie behind), the inputs are cut back to that day
  (events, engagement and the action log up to it; the CRM as it stood: signed by
  then via customer_since, a churned account still in until its renewal_date, a
  term renewed later put back a year, no CSM before csm_since, QBRs from the
  meetings held) and the same SQL runs (flags.add_views, action_status). It stops
  if the replay of the last day differs from today's flag files. Writes
  data/history_flags.csv and data/history_tasks.csv (Open and Claimed only).
  Contract size, ARR, tier and owners are today's. Real use would store each run's
  snapshot instead (a CRM change can't be replayed); the replay is the demo's
  backfill. cairnpath_db.py reads the action log and today's flags through views
  (action_log, open_flags) so history.py can swap them.
  Growth (25 Nov 2026) is replayed too. It reads churn_status, so each week churn is
  materialised once (wk_churn) and both read it: history_flags stays byte-identical, about
  112s in the sandbox (61s before growth, 231s before materialising).
- `retention.py` "this year" (24 Nov 2026): the 365 days to the as-of date, or from the first day
  of data when there's less; with two years of data it had become both years.
- `retention.py`: GRR and NRR by the standard definitions (12 Nov 2026, from a
  senior CS leader's feedback: tie the work to the top line). Cohort = the
  customers of day one at their ARR that day; GRR = what they pay now, each capped
  at day one's ARR, over day one's ARR; NRR counts expansion; new logos in
  neither. ARR on any day from the renewal history (arr_before) and today's CRM
  (views arr_segments, macros arr_on(t) and retention_between(t0, t1),
  retention_year, retention_accounts). The year before from finance's ARR bridge
  (input arr_bridge_history.csv, top line only; bridge_rates_prior), this year's
  own bridge too (arr_bridge_this, bridge_rates_this) for a fair comparison. The
  forecast: renewals in the next [retention] forecast_days, the data's loss rule
  (account_value), the owners' forecasts and the upside, in GRR points of today's
  book, against what happened (backtest: the demo's outcomes)
  (retention_forecast, retention_forecast_accounts). What a call is worth: every
  account with a churn Act task this year that has renewed since, called within
  [journeys] act_for_days or not, ARR kept at renewal (call_effect_accounts,
  call_effect), and today's Act accounts with no call at those rates (call_waiting,
  call_value; needs team_report.add_views). export_views.py calls add_views and
  exports "retention" (the cohort per account, so the page can work out any
  segment); run_all prints it. Licence revenue only (no services in the book).
  Speed (12 Nov 2026: the AWS run went from 330 to 600 of its 900 seconds): the
  period's dates are read once and written into the views, and the forecast reads
  flags.py's account_value.csv and the outcomes file, not the views that rebuild
  every flag from a year of events.
  `tests/retention_test.py`: five made-up accounts with a known answer (GRR 65%,
  NRR 77.5%), the bridge rates, empty-safe views.
- `tests/history_test.py`: three made-up accounts over a year (a renewal, one that
  left, a new Enterprise logo whose CSM came late): the renewal gets no activation
  status (it was "Activated"/"Stalled" before the fix), the one that left is never
  a handoff gap, the new logo is absent before it signed and "No CSM assigned"
  with an Open CS ops task (and its age) only until its CSM came.
- `explore.py`: DuckDB summaries by tier, region and CSM, plus CS
  engagement week by week and meetings by owner.
- `flags.py` growth, the CSM side (25 Nov 2026, whitespace step 3 of 3; Nikodem: "Enterprise: no
  task, the hook rides on the next engagement, and a task only if nothing is booked within 60 days";
  "addressed" = raised in a meeting, a next step planned, or not a fit). Enterprise with a QBR or a
  next step due within [growth] qbr_window_days: routed 'none', "Raise it at the QBR (in N days)";
  nothing booked: a task, "book a conversation". Not a fit: a recommendation_declined with topic
  growth pauses the line for pause_days (180), status "Not a fit", the reason and the date it comes
  back in the reasons. The five reasons are [growth] not_a_fit (Already discussed, Not now, Basics
  first, Doesn't fit their use, Relationship). The hold-backs read a small view churn_status and
  the gap conditions inline, not data_gaps: joining data_gaps made history 4x slower.
  account_value now = account_value_flags plus growth's add-on value.
- `flags.py` growth hooks (25 Nov 2026, whitespace step 2 of 3; Nikodem: "you won't pitch something
  without a hook"). View growth -> `data/flags_growth.csv`, task flag "growth". Three hooks
  from the last [growth] hook_days: Unused add-on (bought, no experiment; a renewal risk, ranked
  first), Add-on hook (cohorts at least addon_cohort_share of all actions, addon_min_cohorts+ by
  addon_min_builders+ people, no add-on), People hook (a dashboard went to people_min_viewers+ and
  to at least twice the people who log in in a week). One line per account, the others named
  "Also seen". Each line: the evidence in the customer's terms, the add-on's rough list price
  (addon_share_of_arr of ARR, an estimate), the question to open with, and when to raise it (an
  Enterprise QBR within qbr_window_days, a renewal within renewal_window_days, else the next
  check-in); "investigate, don't pitch". Held back, shown but routed 'none' (not a task): churn
  Watch or Act, a data gap, and on Scale an add-on hook before the basics work (utilisation under
  basics_min_util or Shelfware). Self-service to the report. actions.py's QBR_COVERS takes growth
  too. The not-a-fit reasons and the pause ([growth] not_a_fit, pause_days, Nikodem's list) come
  with the cockpit (step 3). On the demo data: 19 lines, exactly the 19 planted (check_flags).
  Found on the way: the events' schema gained properties.viewers, and a store built before it
  still looked fresh (its stamp only knew the files), so every step failed on the missing key;
  the stamp now carries the schema too (cairnpath_db.inputs_fingerprint). tests/growth_test.py.
- `flags.py` data missing (24 Nov 2026, Nikodem: "mimic wrong data entries or lack of it", then
  flag it, show it and push it to Slack). Views feed_gaps (the daily_event_volume feed stopped
  [data_quality] feed_gap_days+ days ago while product events keep coming) and data_gaps (a
  missing or unreadable contract volume, renewal date or Scale pool, or a stopped feed), saved
  to `data/flags_data.csv` as a sixth task flag, "data". The rule: never guess. The usage rules
  skip a stopped feed (quiet days would read as a fall, so no falling usage, Shelfware or
  expansion volume); no contract volume gives no utilisation at all (daily_util_30d leaves it
  out too); an unreadable renewal date leaves "renewal soon" out ("renewal date unknown" in the
  reasons). One row per gap to the data's owner ([data_quality] crm_owner = CS ops, events_owner
  = data engineering): a line in their daily Slack digest. A second row, "Risk hidden", to the
  account's owner (pool or CSM; never Self-service) only when a risk can still be seen without
  the missing value: users falling (the churn breadth rule), ingestion errors at
  risk_min_errors+ and at least double the month before (stricter than churn: here they're the
  one sign left), or a churn or expansion row already open. In the demo: Meridian Banking (no
  contract volume, 45 errors against 13: it was churn Act) and Brightwater Labs (renewal
  unreadable: Shelfware whose "renewal in 3 weeks, call this week" became a slow adoption
  review). Planting it found two real bugs, both fixed: a Scale account with no pool routed
  its tasks to nobody (now coalesce(cs_pool, 'cs_ops') everywhere), and a null utilisation
  crashed export_views. Not replayed by history.py: when a CRM cell broke isn't in the data.
- `flags.py`: the activation, churn and expansion flags. One row per
  flagged account, with reasons, routed_to and action; saved to
  `data/flags_activation.csv`, `data/flags_churn.csv` and
  `data/flags_expansion.csv`; the QBR flag to `data/flags_qbr.csv`.
  Also the value at stake per churn and expansion row (view account_value,
  `data/account_value.csv`, with its basis): ARR at risk per status from
  [money.at_risk] in settings (a share of ARR, or "unused" = ARR x (100% -
  utilisation)); today the whole ARR at Act (they may leave), the unused part
  at Watch and Shelfware (they shrink to what they use at renewal); opportunity =
  forecast utilisation at renewal above 100% x ARR (Watch at a share).
  Value guides the work; it's never a CSM's credit.
  Reasons say "1 month", not "1 months", and always give the unit ("renewal in 2
  months"; 20 Nov 2026, seen on a screenshot); pipeline_test checks every reason.
- `check_flags.py`: tests the flags against the answer key (run `flags.py`
  first): share of each personality found, false alarms, and every miss by
  name. Re-run it after any change to a flag rule.
  The planted trend (21 Nov 2026): Shelfware among accounts signed 60 to 200 days ago must be 3x+
  the rate of the book signed earlier, from the flags (never the key), and 80%+ of the planted
  accounts flagged. First run: 11 of 30 (37%) against 20 of 423 (5%); 9 of 9 found.
- `backtest.py`: did the churn flags see it coming? (run `flags.py` first)
  Against `data/renewal_outcomes.csv` (what happened at each renewal in the
  180 days after the data: renewed, expanded, downsized, churned; written by
  the generator with its own random generator, including surprise churn no
  flag can see, and better odds for declining accounts that got a churn
  call): recall, precision, warning time (the first day of the current run
  under the churn line to renewal; under [backtest] too_late_days = too late), misses by name, and
  churn with vs. without a churn call (Act accounts only: mixing flag types
  confounds it), and the sieve read like a funnel (churn signals -> to
  automation or a person -> Act -> called -> called within 14 days ->
  renewing -> kept whole), and value: the data's ARR at risk and the owners'
  latest forecasts next to the ARR really lost (ARR - renewal_arr, an optional
  outcomes column; the generator shrinks a downsize to about the account's
  usage, so it shows the method, not proof). Runs after team_report.py (uses time_to_action).
  Not done yet: replaying the flags as of an earlier date (needs a longer
  data window).
- `journeys.py` signal day (24 Nov 2026): "churn Act since <day>" is the first day over the line
  after the account last came back for [journeys] signal_return_days (14) in a row, not the
  first crossing ever. Two years of data showed the bug (Alder Media "since 2025-02-16", a dip a
  year earlier), and it was there in one year too: acc_163 read "since 2026-02-20", a 7-day
  blip, for a run that began 2026-09-11. tests/journeys_test.py checks every dated row.
- `journeys.py`: rules on the last touch (run `flags.py` first). "Email
  never opened": Self-service stalled/silent, getting-started email 5+ days
  old and unopened -> CS ops checks the contact. "No meeting in 30 days":
  churn or expansion Act (Scale/Enterprise) for 14+ days with no meeting
  in 30 days, and no QBR booked in the next 30 days ->
  escalated to the owner's manager (one Slack message per manager).
  "Follow-up not picked up": a Scale follow-up named to a person, still
  Open after 5 days -> their manager approves handing it back to the pool
  ("Approve hand-back" button; actions.py then sends it to the pool).
  "Reassigned, not picked up": a task a manager reassigned in the cockpit,
  still Open after 5 days -> back to that manager. Saved
  to `data/flags_journey.csv`, same columns as the flags.
- `team_report.py`: time to action by owner and manager (run `flags.py`
  and `journeys.py` first). Signal date = the first day of the account's
  current run over the flag's line (30-day utilisation, rebuilt from usage; an
  earlier dip it recovered from doesn't count; the lines come from settings); call date =
  first churn, growth or activation call (check-ins don't count; a QBR
  counts when the signal came in the 30 days before it, column via);
  a call up to 14 days before the signal counts as 0 days ("called
  early"). Also escalations and meetings in 90 days. Action status (view
  action_status in cairnpath_db.py): each task Open, Claimed (Slack),
  Done (the right meeting since it was sent: churn -> churn call or QBR,
  expansion -> growth call or QBR, QBR -> the QBR, activation and
  escalations -> any meeting; a check-in never closes a churn task) or
  Resolved (the flag went away; the only way CS ops tasks close), with its
  age. Managers see unclaimed pool tasks and CS ops items, oldest first.
  Outcome not measured yet.
- `onboarding_report.py`: welcomed vs. control (run `generate_events.py`
  first). New Self-service/Scale accounts that got the getting-started email
  vs. the onboarding holdout: SDK installed, median days to SDK and to first
  chart (speed), activated in 14 days for accounts 14+ days old (outcome),
  overall and by tier, counts next to percentages. Planted effect: shows the
  method, doesn't prove emails work.
- `tests/read_once_test.py` and the method (28 Nov 2026): the rule behind the failure, enforced.
  After connect() the small inputs are tables, and no view reads a file except events (the
  Parquet store, too big to hold), action_log and open_flags (written by this run, read back);
  a stale allowance fails too. On the code before #263 it fails, as it should. CLAUDE.md's
  working rules gain "Scale and limits": production's limits in the tests, read once, every
  deploy through deploy.ps1 and done only when its run is read, a budget warning fixed the same
  day; the design rules gain "each input is read once per run".
- Run safeguards (28 Nov 2026, after the out-of-memory failure; Nikodem: "address the issues and
  amend the methodology"). The failure showed three gaps besides the bug: nothing ran under
  AWS's limits, a deploy wasn't followed by a run, and nobody was told. Now:
  - `infra/lambdas/run_engine/handler.py`: each step runs through a small wrapper that reports its
    own peak memory (ru_maxrss); run.json gets step_peak_mb and budgets (the function's memory,
    its time, [aws] budget_share = 0.7), and past 70% of either a warning in run.json and a
    "BUDGET WARNING" line in the log, while the run still works (the day before the failure it
    ran at 1,492 of 2,048 MB: that would have warned).
  - `infra/data_stack.py` run alerts: an SNS topic (HTTPS only) emailing the cost alert's address
    (settings.local.toml), with alarms on the engine's and the check's errors (the first in an
    hour; no run is not a failure) and a metric filter on BUDGET WARNING. AWS asks once to
    confirm the address.
  - `after_deploy.py` + `deploy.ps1`: one command for the whole deploy, gates included; the last
    step starts the engine with {"trigger": "deploy"} (always runs; only the schedule skips when
    nothing is new), waits for that run's run.json, prints result, time, peak memory and
    warnings, and saves it to data/aws_outputs/run.json. tests/after_deploy_test.py.
    30 Nov 2026: the pull updated deploy.ps1 itself (cdk deploy --all, two stacks), but PowerShell
    had already read the old script, whose plain "cdk deploy" stopped at two stacks. Now it
    compares its own hash before and after the pull and, if it changed, starts the new version.
- `cairnpath_db.py` small inputs as tables (28 Nov 2026): the AWS run at 06:17 failed in flags.py,
  "Out of Memory Error ... 1.7 GiB/1.7 GiB used", while creating account_value. Not the data (a
  normal run peaks near 340 MB): the CRM, the team, the CS history, renewals and the ARR bridge
  were views over their files, so every mention of one in the stack of views opened the file
  again with a ~30 MB read buffer, all held until the statement ended; the growth views added
  enough mentions to pass the Lambda's 2 GB. They are now read once into tables by connect()
  (crm_all a table, crm still a view over it; the empty CS history a table too); history.py
  drops engagement and crm_all after copying them, then swaps them in as views week by week, as
  before. Outputs byte for byte the same (19 files), and faster: flags.py 26 s -> 12 s, history
  112 s -> about 60-100 s in the sandbox. tests/memory_test.py runs each heavy step with DuckDB
  capped at half the engine Lambda's memory; on the old code it fails with the same error.
- `facts.py` addressed (25 Nov 2026, ARCHITECTURE.md fix M): whether growth in play is addressed,
  in SQL, for every expansion and growth line: since (the first week of its current run in
  history.py's replay, gaps and islands; today if the replay hasn't seen it), then raised (a
  meeting since then), planned (a next step since then, counting until its due date) or, older
  than [growth] addressed_days, lapsed; not_a_fit for a paused line. Each line carries it as
  flags[].addressed, so the cockpit, the MCP servers and the Ask box read one answer. The page's
  addressedIn() stays only for decisions saved in the page after the export and for the weekly
  trend, with the same window; cockpit_test checks the page shows the engine's state account by
  account. Found when the rule moved: with two years of history, two Scale accounts counted as
  addressed by a meeting 16 months old (the page had hidden it only because it holds one year).
  Nikodem: 90 days, a quarter (the QBR cadence and the hook's own window); not a fit keeps 180.
- `cockpit/` and `cockpit_template.py` (25 Nov 2026, ARCHITECTURE.md fix N; Nikodem: "let's go
  ahead"): views_template.html, 4,853 lines in one file, cut at whole lines into 18 parts:
  page_head.html, style.css, page_body.html (the markup) and 15 script parts under cockpit/js/, one
  per tab or shared piece (core, segment, account, onboarding, team, book, lists, overview,
  outcomes, tasks, mywork, leadership, shared, mybook, search_tour). cockpit_template.template()
  joins them in PARTS order into exactly the old file (checked: all 38 pages byte for byte the
  same). The parts are not modules: the script is one function, so a part may use what an earlier
  one defined, and order matters. export_views.py, roles.py and the engine bundle read it through
  cockpit_template.py. Entries below keep the old name, views_template.html.
  Found on the way: tests/engine_lambda_test.py had failed on main since #245. Its stand-in bucket
  kept its own list of inputs and missed renewal_history.csv, so the contract in force differed
  and flags_churn.csv came out one point different (35% vs 34%); it also expected an ai_spend table
  that to_parquet.py rightly skips until the first model call. The test now takes upload.py's own
  list (local_inputs()) and names the first differing line. AWS itself was never affected:
  upload.py sends the file.
- `views_template.html` growth for the leader (25 Nov 2026, whitespace step 3, PR B; Nikodem: "overview
  top level with key accounts, where is the opportunity, are we doing anything to address that, what
  is the historical trend"). Leadership's growth panel: the finding (euros in play = volume upside +
  add-on hooks at list price, across N accounts, K of N addressed, and four weeks ago); a mix table
  by kind (volume, add-on hook, people hook, and an add-on bought and not used, a renewal risk never
  counted as upside), each row listing its accounts; the biggest five first (View all), with
  addressed and the action planned; and the year week by week, accounts in play addressed or not.
  One rule for "addressed" everywhere: addressedIn() (a meeting held or a next step planned since
  the signal began, flagSince() from the history) or not a fit. The trend counts accounts: the
  history keeps statuses, not values. "Not yet" has its own colour, --viz-pending: the stone was
  too close to the green in light mode (OKLab 8, colour-blind 4); now 19 and 15+. The Upside tile
  adds the open hooks. cockpit_test checks the euros, the mix, the order and the trend.
- `views_template.html` growth for the CSM (25 Nov 2026, whitespace step 3): growthState() reads a
  growth line and the account's history: not a fit, held, raised (a meeting since the hook was first
  seen), planned (a next step since), or open. The account page's Why shows "Growth: <state> · hook
  seen since <date>" and an Unused add-on's value as "at risk at renewal"; the to-do has "Not a fit?"
  with the growth reasons, and once raised it asks what came of it. My week marks an engagement
  "growth hook to raise"; My book groups growth hooks with expansion; the Upside tile adds "N growth
  hooks open (€X in add-ons, list price)", apart from the expansion count (role_pages_test checks
  both). The leader's view and the trend are the next PR.
- `views_template.html` My work (25 Nov 2026): marking a CSM's last to-do not needed left "nothing
  to pick up" and no trace of it; the "marked not needed" note now stays. Found when the bigger
  corpus left Anna with one to-do; tests/site_test.js goes back to the account page when the
  queue empties.
- `views_template.html` data missing (24 Nov 2026): Leadership's ops grid has a third panel,
  "Data missing: what the flags can't see": the accounts with a gap, those hiding a risk first,
  then by ARR, with what's missing, who fixes it and the ARR, and the count and ARR per kind of
  gap. The pill reads "data missing" (amber when the risk is hidden, else information blue). A
  date the CRM didn't give is NaN days (day()), "date unknown" (fmt()), and sorts last
  (byDate()), so it falls out of every window instead of crashing the page (it did, in the
  renewals chart). export_views passes [data_quality.owner_names] for "Data engineering".
- `export_views.py` page window (24 Nov 2026): page_window() keeps the page's daily utilisation,
  touches and weekly history to the last [cockpit] page_days (365); two years of data took
  views_data.json from 1.5 to 2.4 MB, back to 1.6. The engine, Athena and the MCP servers keep
  everything (facts.timeline returns the older touches too).
- `export_views.py`: everything the views need, to `data/views_data.json`
  (run `generate_events.py`, `flags.py` and `journeys.py` first). Reuses the
  reports' SQL through `team_report.add_views(con)` and
  `onboarding_report.add_views(con)`, so the page and the reports agree.
  Counts only, never real user IDs. Also builds `data/views.html` from
  `views_template.html` (the data goes into its `__VIEWS_DATA__` slot): eight
  tabs since 21 Nov 2026 (Business case folded into Leadership). Overview (the engagement sieve: churn signals stage by stage, and
  renewals in the next 180 days by today's flag), Leadership (the one-pager:
  ARR at risk with action taken, renewal, action planned and forecast, biggest
  first; growth by upside; Act accounts called and planned; forecasts ≠ data;
  meetings and share of the book met in 30 days per owner against the median
  of the same kind), My book (one owner's
  morning page: workload, engagement against the median of owners of the same
  kind, the portfolio risk first with action taken and planned, and booked
  engagements over the next 8 weeks: QBRs, renewals, Scale follow-ups), Tasks (the manager's queue:
  every task sent to a person, its status and age; in the published cockpit a
  manager gives one to someone else or approves a hand-back, saved in the
  page's database), Did it work? (the backtest:
  caught / missed / false alarm, warning time, calls, ARR at risk vs. really
  lost by status), account timeline,
  onboarding, CS team (with capacity: each owner's whole book and open
  tasks against the median, for cross-region pickup), book of business (with
  accounts covered from another region). Every bar, cell and stage lists its
  accounts on click, and a row opens that account's timeline, so the logic can
  be checked by hand. A segment bar filters by people (manager, team = the region the owner
  sits in, owner) and by accounts (region = where the customer is, tier); it filters
  every tab; on the timeline it picks the example chips (and opens an account
  in the segment when the segment changes; one opened from outside is marked
  "Outside <segment>"). The lists narrow each other: each offers only
  values that still have accounts under the other filters. Its Find box (and the timeline's) searches
  accounts by name or ID, the segment's first. The Owner list has named people only: a pool is
  Team + the Scale tier. Values: ARR per account, ARR at risk and upside per
  flag (My book sorts by them). Renewal forecast on the timeline: the data's
  number, then the owner's or their manager's forecast (since 11 Dec 2026: what will
  renew in EUR, how sure, why; the outcome follows from the amount) with a reason, saved in the page's database with its history;
  a quarter of the ARR apart from the data = flagged "≠ data". Action planned
  on the timeline too: the owner's (or manager's) next step with a date, else a
  QBR booked in the CRM; overdue when the date passes with no meeting since it
  was set; shown in My book's portfolio. The timeline opens with a summary:
  everything done (customer touches, tasks sent, plans, forecasts), newest
  first, next to what's coming up (next step, booked QBR, renewal with its
  forecast). Handover brief on the timeline (accounts with a finished brief
  from handover.py, exported as handovers): the brief as a draft, each
  citation a tag that opens that source as the model saw it (redacted), what to
  check before confirming, and Confirm (optional note for the new owner) for
  the outgoing owner or their manager, saved in the page's database
  (handover_confirm, pointing at the brief's version = its written_at); a
  rewrite after that makes it a draft again. Also exports next_steps,
  forecasts (forecast_set events), churn_signals, renewals
  (backtest.py's view) and tasks (action_status, with each task's manager).
  Opens in any browser offline. The page only draws; the numbers come from
  the export. Look "Night trail" (10 Nov 2026, chosen from mockups on the
  "Cairnpath cockpit look" canvas): dark by default whatever the device says
  (a warm forest black, cream text, stone greys, a sand accent; no slate and teal),
  Fraunces headlines over Inter, map contours behind the header, and the logo: a
  cairn of four stones with a trail cut into them (stone colours only, never a
  status colour). Cairns as urgency markers: red top + 4 stones = act now, amber
  + 3 = needs attention, green + 2 = healthy (height and colour, never colour
  alone). A warm-paper light set stays behind data-theme="light". Leadership opens
  with the trail: at risk -> at Act -> called -> with a next step, one cairn each,
  its urgency in colour, height and words ("13 still to call"); a click lists the
  accounts (who is missing, where a stage falls short). Then ARR at risk, Upside
  and Forecast ≠ data as tiles. Colours in three groups that never mix (10 Nov
  2026): brand (the look), status (--good/--warning/--serious/--critical, state
  only) and data (--viz-qbr sage, --viz-call lavender, --viz-renewal slate blue,
  --viz-other stone: one colour per engagement type on every chart, validated with
  the dataviz checker on the dark surface). stackChart() is the reference chart
  (My book's meetings and pipeline): bottom to top other/renewal, QBR, calls and
  follow-ups (blue never touches violet), a 2px gap between segments, totals on
  top, a segment's count inside only when it fits and the bar has more than one,
  dashed recessive gridlines, a darker tooltip with every category and the total,
  the legend in stack order; Watch accounts named beside the pipeline, never in it.
  New charts follow it.
  Review fixes (10 Nov 2026, separate reviewer): other meetings a darker stone
  (#5E665D: the old one was too close to sage), a timeline meeting coloured by its
  type, no status colour as a category (dot plot: called = lavender, churn a circle,
  expansion a square), tooltips always dark (light theme too), heatmap labels
  ink chosen by contrast, the CS team heatmap has a key with its max. Status
  meanings: not called = red; the Called column neutral; an Open task neutral, amber
  once it has waited [cockpit] stale_task_days (14); Claimed neutral, Done green.
  cockpit_test.js checks each.
  One number, one definition (16 Nov 2026, CS leader review: "€12.3M here, €11.9M there",
  "12 Act here, 19 there" read as wrong numbers): each base says what it counts. Leadership:
  ARR at risk of Enterprise and Scale ARR, with the part that has no owner yet (it reconciles
  with the owned ARR on Business case and CS team), and churn Act; CS team: accounts at Act
  split into churn and expansion; Did it work?: everything really lost first, then the part
  on flagged accounts (reconciles with Business case). cockpit_test checks each.
  Not reached (17 Nov 2026, forecast spec step 1b, from the CS leader review: Ironwood at Act
  with no live task, Vantage claimed 35 days with no call): a Leadership panel judged on the
  account, from time_to_action, never the task: every Act account with no call, its days left
  or "overdue N d" (its tier's reach_days from the signal), and whether its task is open,
  claimed or missing. Tasks has a "Reach by" column on Act tasks, and "Now:" under a live
  task whose flag's ask got more urgent (a deadline in the flag's text the task lacks, or a new
  status; a reworded ask is noise). facts.py exports each flag's action. "Not picked up" stays,
  as queue hygiene. 18 Nov 2026 (Nikodem's fact check): the finding counted "no live task" only
  among the overdue rows, so it said 0 while the table showed 2; it now counts every row. The
  note says a call up to [team_report] early_days before the signal counts (Lumen Energy: called
  4 days before, so reached, though its task still waits in "Not picked up").
  Reach in time, by tier (17 Nov 2026, the forecast spec): one rule, settings [journeys]
  reach_days (Enterprise 7, Scale 14), read everywhere "in time" means anything: journeys.py's
  escalation, the sieve, CS team (a target line per group, "past their tier's target"), Tasks
  and My book ("past the days to reach"), Leadership's trail, Business case ("reached in
  time"), backtest's funnel, retention's call effect and the generator's planted effect. In SQL
  the macro reach_days(tier) (cairnpath_db.connect, from settings.reach_sql()). The old
  act_for_days / fast_days / call_target_days / CALL_IN_TIME_DAYS are gone; retention_test
  fails if one comes back. Demo figures after the regenerate: reached in time kept 59.5% vs
  43.3% (14 vs 15 accounts).
  Review fixes, timeline and phone (16 Nov 2026, both reviews): the timeline sentence counts
  touches in the chart's window (it said "5 in 90 days" for five touches 160+ days old); the
  summary shows one line per touch (three people at one workshop = one line, "· 3 people");
  the flag lines' labels sit on the left, so the last value never covers them; the Find hint
  is "Account name or ID" (it was cut off). Phone: compact tabs (still all in sight), no
  intro line, the who strip without its why, the sandbox note's first sentence: the
  Leadership headline is in the first screen (site_test checks it). flags.py: the at-risk
  basis at Act says "at Act, the customer may leave" (it said "usage and users are falling",
  wrong when Act came from one usage signal plus rising ingestion errors). The search page's
  account IDs open that account's timeline (index.html#acc_...).
  Who and why, and a tour (16 Nov 2026, demo review: a visitor saw "a nice dashboard", never
  who built it or why, nor where to click first): on the public site only (roles.py --site
  puts settings.toml [demo] into the page's meta; the in-house cockpit has neither), a strip
  above the intro: built by [demo] author, [demo] why, a link to the repo's README, and on
  the leader's page "Take the 3-minute tour" (eight steps since 23 Nov 2026, below), Back / Next / Close, Escape
  closes, ?tour opens it. Step 1 since 18 Nov 2026 (recruiter review: "show one customer going
  through it"): six stages on the account's timeline, signal, task, action, reached, renewal,
  measured. The account by rule, never by name: a churn signal, its task, a call on or after
  the signal inside the tier's reach days, a known renewal; kept in full first, then the
  biggest ARR (today Yarrow Studio: reached in 2 days, still downsized; shown as it is). The
  renewal is after the data ends, read looking back like "Did it work?", and the step says so
  (the page's "renews in 104 days" next to "downsized" read as a contradiction). With no such
  account, step 1 is the account with the most ARR at risk, as before. The intro counts the page's
  tabs ("Nine views"), never a typed number. site_test checks the strip, the count and the
  tour, and that the laptop's pages have no strip.
  A walkthrough on a CSM's page too (21 Nov 2026, Nikodem: "a popup walkthrough for the CSM and
  leader page"): "Take the 2-minute tour", six steps on the CSM's route (where I stand, every
  account by value, what's coming, what to pick up, know the account, it rolls up to the leader's
  page). Each step lights up the part it explains (.tour-focus) and the page gets room below so
  that part scrolls clear of the panel. The account shown: the biggest flagged one with documents.
  Slack made visible (23 Nov 2026, Nikodem: "we don't see it when we are using the dashboard"):
  each open or claimed task carries the card it gets in Slack (export_views.slack_cards, built by
  slack_loop.card_blocks, the code actions.py posts with, with slack_loop.last_touches now shared
  by both; roles.py keeps a page's own accounts' cards only). A "Slack card" link under the status
  in My work and Operational's backlog opens it in a row below: drawn from the Block Kit (bold,
  italics, emoji), labelled a preview, no Slack logo. Its buttons play the loop on the page only:
  "I'll take it" (Taken by @you), "Log call" (outcome, note, a promise that needs its date, as the
  Slack form insists), "Not needed" (the decline reasons), as claimed_blocks, call_logged_blocks and
  declined_blocks draw them; in Slack the same click is saved to the engine. The history tags a
  touch "via Slack" when it came from Slack (source slack) or is a meeting with an outcome logged
  (only Slack's call form logs one). The tours: a CSM's step "It arrives in Slack" and the leader's
  "Where the work happens: Slack" open the first card and light it up.
  Crumbs (23 Nov 2026, Nikodem: "when I zoom in into a team I can't revert it"): Performance's by
  team and Operational's funnel show "‹ Back to the whole book · Whole book › James's team ›
  Erik" once zoomed; each level is a click (zoomCrumbs). A manager's page starts at the team; a
  CSM's page has nothing above it.
  The opening sentences, a pass (23 Nov 2026, "the opening sentences last"): one proposition each,
  no repeats down a page. Operational's opening line drops "0 claimed" and the long aside ("past 7
  days for Enterprise, 14 for Scale"); a signal that jumped names its own next step (tracking checks
  for Expansion Watch, not "extra calls"); a loss reason reads in quotes; the leader's forecast line
  states what was really lost, no verdict on the rule (Nikodem, 22 Nov: at risk ahead is normal);
  Programmes says "about the same share activate" only within 5 points, more or fewer otherwise,
  and too few to compare under min_compare in either group (James's team read "about the same:
  77% vs 100%" on 2 control accounts); My book's list line says where the risk sits.
  The leader's tour rewritten (23 Nov 2026, the four places): eight steps, each lighting up its
  part: one account through the system, then report up (Performance tiles), the same everywhere?
  (by team, the zoom), what's coming (the Signals band), Operational's funnel, what we owe and
  where the time goes (promises, signals fired, coverage), Did it work?'s keep-or-change rules,
  and the links (a CSM's page, the search). A step whose tab the page lacks is left out.
  Two doors (18 Nov 2026, instead of a landing page: an extra page in front of the cockpit
  loses visitors): on the public site the top-left is Leader | CSM (the leader's page on
  Leadership, and [demo] csm's book, Tom Brennan: an expansion at Act, a churn Watch task
  waiting, five QBRs coming up), marked current; everyone else is under "More people", where
  "Viewing as" comes back when you pick someone. The in-house cockpit keeps its "Viewing as"
  list. The tour's last step links the same CSM. site_test checks the doors, the switch, the
  list and that the phone has no side scroll. A colour the switcher named (--muted) never
  existed; it now uses --ink-3.
  Research on the account timeline (20 Nov 2026): a panel under the handover brief, from
  D.research (research.py; a person's page carries their accounts only): the counts, the
  possible themes with their evidence line and source, "check the source before acting", and
  a plain "no documents on record" for accounts without any. Drawn only once READY.
  My week (20 Nov 2026, Nikodem: "my workload with the upcoming engagements, tied to where I
  pick up"): on a CSM's or pool member's My work, a panel above the queue lists the next
  [cockpit] my_week_days (14) on the owner's accounts, by date, each with its ARR: QBRs and
  renewals from the CRM, the owner's next steps, and Act tasks' reach deadlines; the finding in
  value ("€153k of ARR has something booked or due"). It shows with an empty queue too. My book
  carries it in one line with "See My work". The panel waits for READY (set just before the
  main draw): the saved-decisions loader draws Tasks while the page is still being set up,
  before RUN and accountsOf exist. An empty queue says "nothing to pick up", not the manager's
  sentence. role_pages_test recomputes the week from the whole export.
  My book in value (20 Nov 2026, Nikodem: "align top with bottom", "value, not volume"): My book
  opens on "Where I stand", the leader's KPIs on the owner's book with the same definitions, so
  they add up: my ARR (share of the book), ARR at risk (Act the whole ARR, Watch and Shelfware
  the unused part; how much of the Act part was reached in time), ARR met in 30 days (by ARR,
  against the median of the same kind of owner, also by ARR), and renewals in retention.py's
  window kept (the owner's forecast where set, else the data's: expectedLoss / dataRisk, the
  same as retention.py's SQL), against the book's. Amber when below the reference. The finding
  is in value. Section 2 counts ARR met per week, not meetings: each account once a week,
  under its most important kind of meeting (QBR, call, other); "Gone quiet" in ARR. stackChart
  takes fmtV (money) for a chart in euros: round gridlines, no inside labels, and a total that
  would touch its neighbour goes (the larger keeps its label; the hover keeps all).
  roles.book_ref gives a person's page the book's ARR and forecast GRR (numbers only); the
  peer medians add met_value. cockpit_test, role_pages_test (the tiles recomputed from the
  whole export) and peer_median_test check it.
  Growth apart from churn (20 Nov 2026, Nikodem: "if the leader reports on growth and churn
  separately, shouldn't we have that option here"): a third tile, "Upside in play", sums the
  expansion flags' upside (forecast usage above the contract at renewal) and counts every
  account with a growth signal, even at €0 upside (renewal too soon to pass the contract), so
  the tile and the Growth list agree. It never nets against the risk. The portfolio has All |
  Churn | Growth chips (mbPortView): Churn keeps the risk groups, Growth lists the expansion
  accounts by upside, each view with its own finding. role_pages_test checks both.
  Insights beside "Why" (20 Nov 2026, Nikodem: "we treat them as insights rather than forecasts";
  e.g. the main contact leaving): My book's portfolio and My work show the account's first theme
  from research.py under the flag, tagged "Insight", with its source and date (the evidence line on
  hover). On a growth row a growth theme comes first ([research] growth_themes), on any other row
  a risk theme. It never changes a status, a value or the sort; a click opens the account at its
  research. "No flags" counts how many have an insight, the accounts a flag can't see yet.
  role_pages_test recomputes each row's insight from the export and checks the status is untouched.
  The account page in the CSM's order (21 Nov 2026, the CSM's route: "do I know this account,
  what do I do?"): Why now under the header (each flag's reasons, money and the rules' to-do, and
  up to two insights from the documents with their lines), then the plan and forecast, then the
  history (three rows, each meeting with its outcome and note), research, usage and the facts.
  A healthy account gets one calm line on its usage; "No next step planned" is red only with an
  open flag, a renewal within 90 days or 60+ days without a customer action. An account with no
  documents gets one line, not a method note. role_pages_test checks the order, the content and the calm.
  Operational (22 Nov 2026, the leadership design, PR1): for the leader and managers the Tasks
  view is "Operational", one place to run the work; Overview's sieve and the leader's Book of
  business left their pages. An opening line (open, claimed, late, in a pool queue), then "From
  signal to outcome": a funnel of the tasks sent to a person, each stage a subset of the one above
  (a task counts at the furthest stage it reached): needed, a named owner (sent to a person, not
  a pool queue, or reassigned), picked up (claimed), met the customer (any meeting since it was
  sent), done (team_report's rule: the right meeting). "Aim checked" (an outcome_checked event
  since the task) is a share of Done, not a stage. Resolved tasks leave the funnel and are
  counted in the note. Per team at book level (no decisions: the director acts through the team
  lead), per person under a manager (a pool-queue task counts on its account's member). A stage
  click lists the tasks that stopped just before it. The backlog is in the CSM's order (cash at
  stake per day left, ARR breaks ties), grouped by team at book level. The Leadership ops line
  links here. role_pages_test checks the narrowing, the rows adding up, the stage list, the
  leader's grouping and the ops-line link.
  PR2 (22 Nov 2026): two panels under the funnel. Signals that fired: a signal fires in the
  week an account first shows a flag and status it didn't have the week before (from history.py's
  weekly replay, Enterprise and Scale), the last [operational] signal_weeks against the ones
  before; the finding names a kind up by 3+ and by half ("plan for the extra calls"). Coverage in
  value: ARR with a meeting held in the last coverage_days, by tier and stage (each account in its
  worst: churn Act, Shelfware, Watch, expansion, no flag); the finding names the flagged cell with
  the most ARR not met; a cell lists its accounts. CS team folded in: [roles.*] fold keeps the
  section on a page without its tab (roles.strip_tabs) and the page moves it into Operational,
  under the band "The team". The main views.html keeps the CS team tab.
  PR3 (22 Nov 2026): "Did a churn call help?" (#oc-calls-panel) moves under Operational's funnel
  on leader and manager pages (#op-calls-slot); the main views.html keeps it on Did it work?. Did
  it work? opens with "The rules: keep or change" (drawRules): catch rate, precision and warning
  under too_late_days, each against its bar in [backtest] (min_recall, min_precision,
  max_too_late), Keep or Change naming the setting; under 10 accounts behind a line: too few to
  tell. Hidden on team-total pages. ARR at risk vs really lost is not a rule line (22 Nov 2026,
  Nikodem: forward-looking, at risk next quarter is normal; looking back it's a lesson learned,
  and at Act CS is meant to save part of it): its table stays lower down, titled "Lesson learned". The
  Onboarding tab's label is Programmes (the view id stays onboarding).
  The zoom (22 Nov 2026): Performance gets "By team: is retention the same everywhere?"
  (drawTeamsRetention): the year's cohort split by the account's manager today (Self-service its
  own row), customers and ARR on day one, GRR, NRR and the renewals at risk in the next two
  quarters; under min_compare customers: too few to tell. The whole book's cohort whatever the
  filters, so teams compare. A team name zooms the whole page (seg.manager); Operational's
  per-team funnel rows zoom the same way. role_pages_test checks the rows, the zoom and that
  Operational follows (per person).
  By person (22 Nov 2026, Nikodem): zoomed to a team (or on a manager's page) the table is
  "<manager>'s team, by person": the account's owner today; rates under min_compare customers
  greyed, not hidden; the finding names whose book lost the most money. A person zooms to their
  book (seg.owner, the team kept). Managers get [roles.manager] retention = true: roles.py keeps
  their scope's accounts in cohort, renewals_ahead, call_accounts and call_waiting, and drops the
  book's totals (year's sums, prior, this_bridge, calls, call_value, forecast but its days).
  roles_test checks no stray account and no book total; role_pages_test the person rows and zoom.
  My work (18 Nov 2026, Nikodem's CSM route: start on My book, pick up from the queue, know the
  account, act): on a CSM's or pool member's page the Tasks tab is "My work", the queue.
  Columns: account, ARR, at stake (the flag's value: Act the whole ARR, Watch/Shelfware the
  unused part, expansion the upside), why, reach by (the reach deadline at Act, else the
  renewal), last and next CS engagement (meetings and workshops, not automated emails; next =
  planOf: the owner's next step, else a QBR booked), status. Order: cash at stake per day left
  (to the reach deadline at Act, else the renewal; overdue counts as the last day), ARR breaks
  ties: "value, not volume", and ARR shown as a fact, never the only driver. Fixed order
  (class keep-order: no re-sorting, still cards on a phone). Last or Next opens that engagement
  in a row under its task (kind, date, owner, outcome from slack_loop.OUTCOMES, the note
  in-house only); "nothing planned" is a warning badge, never a blank. No manager's banner on a
  CSM's page. Managers and the leader keep the task table and its decisions. role_pages_test
  checks the columns, the order against the data, Last opening and closing, "nothing planned"
  and the empty queue; site_test that no note reaches a public page.
  About this project (18 Nov 2026, recruiter review: "what did YOU build?" scored 4/10): a
  button in the strip opens five parts in place, under it (the problem, the approach, what I
  did, the technology, the limits), from settings.toml [demo.about] in Nikodem's confirmed
  words, the code's authorship (Claude Code, to his specifications) said plainly. Never a page
  in front of the cockpit; ?about opens it (a link to send). site_test checks it opens, closes
  and that the in-house cockpit has none.
  Too few to tell (16 Nov 2026, both reviews: "3 of 5 churned with a call, 0 of 1 without"
  read as "calls don't work"): a with/without comparison shows rates only when every group
  has [cockpit] min_compare (10) accounts; fewer = the counts and "too few to tell", the
  rows still list their accounts (Did a churn call help?, on every page; Business case's
  calling-in-time bars). Under 0.1 points of GRR is said so, not "0.0 points".
  Account timeline window (14 Nov 2026, bug found by hand on the public site): the chart
  shows the last 90 days counted back from the data's own date (TL_DAYS). It began on a
  fixed 21 July from the 90-day era, so with a year of data the line ran off the chart
  to the left; the month ticks and the "no 30-day average yet" label were typed in too.
  Now points, touches, ticks and hover keep to the window, and the label shows only when
  a newer account's line starts late. cockpit_test.js checks every mark stays inside.
  Phone (10 Nov 2026): under 640px every chart is drawn at about the panel's width
  (fitW(): text stays 10px+, not an 880 box shrunk to 4px), with a shorter layout
  (labels above bars, fewer week labels, no numbers inside stacked segments); the book
  heatmap keeps 640 and scrolls inside its panel. Crossing the breakpoint redraws.
  On desktop only QBR and call segments carry an inside number (cats' `inside`).
  Honest charts (10 Nov 2026): every chart lists what it counts on click (My book's
  meetings, the CS team heatmap: meetings; the book heatmap and onboarding bars:
  accounts); the dot plot's last tick reads "20+" and equal values stack in columns
  of three instead of drifting onto the next day.
  Light theme: the engagement colours pass on paper as they are; touches and the
  measure blues darken there (3:1+ on the paper, cockpit_test checks every --viz).
  Re-review (10 Nov 2026, the same separate reviewer): 8 of 10 fixed, then the rest:
  heatmap labels pick white where cream falls under 4.5:1 (light theme), inside counts
  4.8:1, stone #636B62 (3:1 on the panel, still 15+ from sage), the onboarding control
  group a dim stone (was a near-twin of "welcomed"), Leadership's "book met" red only
  [cockpit] below_median_points (10) under the median, phone: a 4th equal dot is "+n",
  the last week label end-anchored, warning buckets say where they start.
  Did it work?'s 2x2 (10 Nov 2026, Nikodem): hover names a cell's accounts, a click
  lists them, keeps the cell selected and scrolls to the list, and "Show only these N
  on every tab" pins them (seg.acc) and opens Leadership. Team-totals cells are counts,
  not links (no pointer). The header no longer clips: Find's list shows over the page.
  Time to call (CS team, redesigned 10 Nov 2026 with Nikodem): one axis, days since the
  signal (square-root scale, ticks 0/3/7/14/30/60+): called = a filled mark on the day of
  the call; not called = an open ring at how long it has waited, neutral while in time, red
  past the target ([journeys] act_for_days, exported as call_target_days); no "no call"
  column. Groups labelled (CSMs about 8 accounts, pools about 40); each row ends with
  "median N d · n waiting, n late". Marks take the first free lane (middle, above, below),
  so none touch or cross a row line; a 4th in one spot is "+n".
  Leadership, after the trail (12 Nov 2026, Nikodem): "Not picked up" (every task
  still Open, oldest first, amber from [cockpit] stale_task_days, 5 rows then View all)
  and "New Enterprise accounts with no CSM" (the activation flag's No CSM assigned,
  days since signing, ARR). An unowned account sits in no team, so only the leader's
  page lists it. Long tables fold to 6 rows with "Show all (n)" (foldRows(): the
  Leadership team table, CS team capacity); shortList() takes how many rows to show.
  Business case tab (12 Nov 2026, the leader's only: settings [roles.leader] tabs
  "case"; roles.py drops "retention" from every other page): the CFO's page,
  Leadership stays operational. Headline GRR and NRR against the year before,
  tiles (GRR, NRR, one point of GRR = 1% of today's ARR, at risk in the next two
  quarters in GRR points, ARR per CS person = coverage; with [money]
  cs_cost_per_head set, a GRR point in headcount; 0 = not shown), where the year's ARR went (a horizontal waterfall: day
  one, churn, downsell, GRR, expansion, NRR, then the year before; red = lost,
  green = growth, stone = totals), the next two quarters (data's rule, owners,
  what happened), what calling in time is worth (kept share in time vs. late, and
  today's Act accounts not called, as GRR points), and the definitions. hbars()
  draws the bars (phone: label and value over a full-width bar). The segment bar
  applies (the cohort per account); the year before is whole-book only, and says
  so. Every bar lists its accounts; one that left shows as such and opens nothing.
  Sortable tables (12 Nov 2026, Nikodem): a click on a heading sorts the table by it;
  numbers and money biggest first, then smallest, then the table's own order again;
  dates soonest first; short text A to Z. Columns of long text or forms, and the
  fixed-order tables (class nosort, the 2x2), don't sort. markSortable() works on any
  table (a MutationObserver marks each one as it's drawn); rows stay in their group
  (tr.group) and median rows (tr.pinned) at the end; a folded table folds again
  (table._refold); shortList and accountList sort their whole list, not the rows on
  screen (sortedItems). The choice is kept per place on the page across redraws.
  Long lists fold (12 Nov 2026, Nikodem): a clicked list (accountList) shows its first
  LIST_ROWS (10) and "Show all (n)", which becomes "Show fewer" (back to 10, the title
  kept in sight); example lists show 2. Every fold in the page works both ways.
  Trends under both (12 Nov 2026): the year week by week from the history (export
  key history: weeks, flags [week, id, flag, status] without Activated/Activating,
  tasks [week, id, flag, status, routed_to, action_status, age]); tasks not picked
  up split under/over stale_task_days (stone, amber), Enterprise with no CSM
  (amber); only today's bar carries its total; the latest week always labelled;
  a click lists that week. An account no longer in the book travels as ob_N
  (off_book: tier, region, owner, manager; never its id or name): counted in its
  segment, listed as "An account that has since left", opens nothing. roles.py
  keeps the off-book rows the same scope rule would put on the page.
  UX review, batch 1 (12 Nov 2026, agreed with Nikodem): "called" is one rule on
  every tab (time_to_action: a churn, growth or activation call from 14 days before
  the signal, or a QBR held in the 30 days after it; Leadership lost its "any meeting
  in 30 days" fallback). Book ARR: Leadership says "€X of €Y on CSM and pool books
  (whole book €Z)", the Business case reconciles the book (named owner + Self-service).
  A pool member's Tasks include pool-queue tasks on their own accounts, tagged "Pool
  queue · your account" (poolTaskOf). A person's page never offers "act as": it says
  who can act ("Read only: Mia Hofer can …, or Sophie (their manager)"). The timeline
  opens with the account (name, tier, owner, ARR, renewal, top flag), then the summary,
  then plan and forecast, then the handover brief (folded: "Read the brief"). Phone:
  tabs wrap, the filters fold behind a "Filters" button, every data table reads as
  cards (labelCells: data-label from the heading row; not the 2x2 or matrices).
  Keyboard: clickable chart marks and rows take Tab, Enter and Space (role button,
  aria-label from the tooltip), arrow keys move between tabs, lang="en", save errors
  role="alert". run_all runs "handover.py --dry-run" then export_views.py again, so a
  brief whose context moved on shows "Out of date" on the laptop too (a warning if it
  fails, like in AWS).
  Leadership opens on Performance (21 Nov 2026, the leadership assessment, step 1 of "Now"):
  the Business case tab is folded into the top of Leadership as a band (#ld-perf: GRR, NRR, where
  the year's ARR went, the next two quarters, what calling in time is worth), then "Exposure and
  the team" (the page as it was); the method sits at the end. Leader only: [roles.leader]
  retention = true puts the data on the page (roles.py), and the band hides without it, so a
  manager's Leadership tab is unchanged. DEMO.md's leader section follows the new order.
  Exposure (21 Nov 2026, step 2): under the trail, how concentrated the risk is (the 10 biggest
  of the Enterprise and Scale accounts at risk, their share, the list one click away) and what
  moved over 13 weeks, worse and better side by side, from history.py (Act 2, Watch or Shelfware
  1, no flag 0; accounts not live 13 weeks ago are new, not "worse"). First run: 13 worse, 0
  better. That's the generator, not the method: its dips pile up near the end of the year (churn
  flags 29 in July, 74 now), so recoveries fall earlier (32 better over 20 weeks). A data-lab
  item. cockpit_test recomputes both panels from the export.
  The managers' queues (21 Nov 2026, step 3): Not reached, Not picked up and No CSM stay in full
  on a manager's Leadership tab; the leader's page ([roles.leader] ops_lists = false) shows one
  line instead, "Where a manager is needed": only what is past its line (Act past the reach
  deadline, tasks waiting stale_task_days+, Enterprise with no CSM) and whose team holds most of
  it. Nikodem's Operational Effectiveness direction (22 Nov) gives the lists a leader's page of
  their own next. site_test checks both pages.
  The definitions pass (22 Nov 2026, after two reviews): one rule and one name per number.
  "ARR at risk" (today's flags) and "renewals at risk, next two quarters" (the renewal rule) are
  never just "at risk"; the forecast panel says its "really lost" is the demo's known outcome for
  those renewals. "At Act" is churn or expansion, Enterprise and Scale, and a churn-only view
  says "churn Act". A task is late on one clock, its tier's days to reach the customer, on Tasks
  and on the Leadership line alike (was 14 days on the line). The usage line names its population
  (whole book). A glossary panel on Leadership lists the rules; a new number gets a row first.
  site_test checks the line and Tasks agree.
  Signals (22 Nov 2026, the leadership design I1): a band after Exposure with four parts, the same
  every quarter. Two weekly lines with their denominators: Shelfware among accounts signed
  [signals] new_signed_days ago against the book signed earlier (from history.py's replay and the
  export's new customer_since; the planted trend, labelled as planted), and the share under the
  40% usage line. Each says "steady" or how far it moved over move_weeks (move_points or more).
  "What customers raise": the research themes across the portfolio in theme_days, by ARR, with
  "raised without action" (no CS meeting or workshop since the document). "Where the signals
  meet": a risk theme, plus usage under the line or a churn flag, plus a renewal within
  renewal_days. Every number follows the segment bar. cockpit_test recomputes the cohort and the
  cross-signal from the export. Book of business folds into this band with the tab restructure.
  The definitions pass missed one tile: "Renewals at risk, next two quarters", fixed here.
- `roles.py`: one cockpit page per person (ROLES.md, settings.toml [roles]),
  called by export_views.py, or `python roles.py` on data/views_data.json. Cuts
  the export to the person's accounts (the team = everyone under one manager;
  Self-service for managers in their team's regions; the leader the whole book),
  takes the role's missing tabs out of the HTML, swaps "Did it work?" for team
  totals below manager level (no row per account), and writes a page-meta block
  (person, role, tabs, accounts, edit rights per action). The page reads it to
  open on the role's first tab and to offer a form only where the person may act.
  Writes data/pages/<owner_id>.html, leader.html and index.html (the landing
  page, with a switcher to every page: demo only, see THREAT_MODEL.md).
  `python roles.py --site` (an engine step in AWS) writes the same pages in
  sandbox mode to data/site/ for the public demo site: forms save in the visitor's
  browser only (localStorage, "Clear my changes"), a banner says so, and the
  switcher simply opens the other page's address. `tests/site_test.js` serves them
  with the site's real content policy. Published,
  only the main page gets the database, so the switcher fetches the chosen file and
  writes it into the main page (stopping the old page's database listener first);
  offline, where fetch can't read files, it opens the file instead.
  An account open on the timeline goes with the switch (its id in the #): opened
  if it's on the new page, else a note says it isn't; every switch starts the new
  page on its own segment defaults. Pinned accounts (seg.acc): the bar's Find pins an account as a
  chip; while any are pinned every tab shows exactly them; they travel with a switch
  (ids only), the ones not on the new page counted in the note.
  Medians ("against the median") come from peer_medians(), on the whole export,
  numbers only: [roles] peer_median = "book" (default) or "team"; the leader always
  the book's. My book lists "No flags" accounts open for books of [cockpit]
  open_no_flags_up_to or fewer. `tests/peer_median_test.py`: both modes.
  `tests/roles_test.py`: written from ROLES.md alone by a separate agent (raw
  HTML: no out-of-scope id or name, meta against the spec, cockpit_sync refusals);
  `tests/role_pages_test.js`: the pages in a browser (no script error, tabs, forms
  only where allowed). Run both on any PR that touches roles.py, the template,
  export_views.py or [roles]; also cockpit_test.js for the full page.
  Three tabs for a CSM or pool member (21 Nov 2026): My book, My work, the account; the team-wide
  tabs stay with managers and the leader. The page's code draws only the sections a role keeps
  (the Onboarding legend was the one that didn't check: fixed). role_pages_test checks every
  person's tabs and that each one draws with no script error.
  The CSM door opens on Anna Whitfield (21 Nov 2026, was Tom: 7 of 9 accounts gone quiet, a poor
  first impression): a queue, risk at Act and Shelfware, insights, renewals below the book's rate.
  Re-check after a regenerate ([demo] csm).
- `actions.py` and the task flags (24 Nov 2026): one list, settings.toml [work] task_flags
  (settings.TASK_FLAGS), read by actions.py, cairnpath_db.py, facts.py and cockpit_sync.py;
  it had been typed in four places. "data" joins it: each gap is a digest line for its owner
  (owner names outside the team from [data_quality.owner_names]); "Risk hidden" is a card when
  its owner is interactive. A data task closes as Resolved, when the data is fixed.
  slack_loop.flag_label says "data missing".
- `actions.py`: turns flag rows into actions, once only (run `flags.py`
  first). Checks `data/action_log.csv` by account, flag and status, then
  logs each new action. Queue tasks for CSMs, pools and CS ops post to
  Slack #cs-queue, one message per owner; customer emails stay simulated
  and are previewed in #email-preview. Webhooks in `.env`
  (SLACK_WEBHOOK_QUEUE, SLACK_WEBHOOK_EMAIL): secrets, like the API key.
  An action is logged only after its post worked, so failures retry.
  Holdout accounts get no onboarding emails (logged as "held out", never
  sent) and their queue tasks carry a note not to send one by hand.
  Each customer email is also written as an email_sent event to
  `data/engagement/<run date>.jsonl`. `generate_events.py` replaces the log
  with the new data's own task history (write_task_history: tasks sent on the
  day each planted problem showed, some taken in Slack, two QBRs that slipped),
  so tasks have real ages and Open/Claimed/Done/Resolved all occur.
  Reads the journey rows too, and shows each account's last CS touch under
  every Slack task. Owners in settings.toml [slack] interactive_owners get one
  card per task with buttons (via the bot token, one a second) instead of
  the digest. QBR first: churn/expansion rows of an account with a QBR in
  the next 30 days are logged "covered by the QBR" and named on its QBR task.
  Follow-ups ([follow_ups] in settings): a programme flag (Stalled, Silent,
  Shelfware) on Self-service or Scale still standing 30 days after the first
  send gets one follow-up with a different angle (status "<status>
  (follow-up)"), then stops. Self-service: an email; Scale: a task for the
  Slack user who took the first one (never a new person; nobody took it =
  the pool, visible to the manager). Fatigue cap: one automated email per
  account per 14 days across all programmes; capped emails aren't logged,
  so they go out on a later run. A follow-up the manager handed back goes
  to the whole pool once ("<status> (follow-up, pool)"). Reassigned in the
  cockpit (task_assigned): the task goes to the new owner once ("Given to you
  by ..."), as a DM card ([slack] dm_reassigned); the old owner gets a "no
  longer yours" DM and, across teams, the new owner's manager an FYI (logged
  with channel notice). Its follow-up later goes to that person too.
  `none` and `report` rows aren't actions. The log only grows; delete it
  to start over.
- `cockpit_sync.py`: managers' decisions from the cockpit (Claude copies the
  page's database to `data/cockpit_decisions.json` before a run) -> events in
  `data/engagement/cockpit.jsonl`, rewritten each run, so nothing doubles.
  Decisions on older data (another as-of) are skipped; renewal forecasts and
  next steps are all kept (forecast_set, next_step_set: the history). First step of run_all.
  Never trust the page (5 Nov 2026): every decision is checked again against the
  crm and cs_team views (known account and owner, allowed values, real dates,
  a downsize between 0 and ARR, an owner only on their own accounts, a manager
  only on their team's, a reason on every forecast); a bad one is skipped and
  listed with why, never a crash; free text cut to [cockpit] max_text, control
  characters removed. The rights come from settings.toml [roles] (may(): a role
  without an action in its edit list is refused, "own" or "team" decides on which
  accounts; cs_team owner_type picks csm or member). Who decided stays
  self-declared (THREAT_MODEL.md).
  `tests/cockpit_sync_test.py`: no DuckDB, a small made-up CRM.
  The four kinds of work, first step (22 Nov 2026, Nikodem's answers in the assessment, section
  L): two new decisions and an aim. "decline" marks a flag's to-do not needed with a [work]
  decline_reasons key ("later" needs a snooze date, "other" a note) -> recommendation_declined;
  "outcome_check" answers whether a next step achieved its aim (yes, partly, no) ->
  outcome_checked; a next step may carry "intended" ([work] intended_outcomes). Checked like
  every decision (rights from [roles] edit: decline and outcome_check, own for a CSM, team for
  a team lead). On the page: "Not needed?" under a to-do in Why now (the task leaves My work while
  the flag keeps its status, or until the snooze date), "What should this achieve?" on a next
  step, and "Did it achieve its aim?" once its date has come; both go into the account's
  history. The public site drops their notes (typed by a person). facts.declines and
  facts.outcome_checks feed the export; cairnpath_db's engagement struct gains intended.
  Commitments on the account page (22 Nov 2026): a panel after the plan and forecast lists each
  promise (open, due within 7 days, late, kept, dropped), with Kept and Dropped for the owner or
  team lead, an "Add" form (what, by when, where) and the possible promises found in the
  documents with "Track it" (due a fortnight after the document by default). facts.commitments
  joins each commitment_made to its latest commitment_closed.
  Promises where people work (23 Nov 2026, commitments step 2): "Promises you owe" on My work and
  "Promises to customers" on Operational (drawPromises): every commitment on the accounts in scope,
  open ones plus those closed in the last 90 days; the finding counts open, late (the oldest),
  due this week and kept of closed; per team at book level, per person under a manager (by who
  made it); the open ones late first, two (five on My work) then "View all". The generator plants
  them (generate_events.PROMISES): a meeting note whose "what's next" is a promise logs a
  commitment_made from the Slack form (due 7 to 21 days later), in the last 75 days, and by its
  own ID about half kept near the date, 1 in 10 dropped, the rest open. The public site shows the
  generator's (via cs_history, made up like its notes) and still hides any typed by a person
  (site_test checks both). check_inputs no longer counts a commitment_made as a touch without a
  topic. Found by hand the same day: with commitments in the data, the account page called
  plural() before it was defined (a page error on load); plural now sits at the top of the script
  and role_pages_test opens pages with commitments. "Suggest kept from a later document" waits for
  the bigger corpus: today's documents hold almost no delivery lines ("as promised, here is...").
  Commitments (22 Nov 2026): "commitment" (what, due, source from [work] commitment_sources,
  doc = a document id when tracked from one) -> commitment_made with event id
  cockpit-commitment-<account>-<decided_at>, which the page uses to name it; "commitment_close"
  (key = that id, or a Slack commitment's event id; result kept | dropped) -> commitment_closed.
  Closing takes the same right as making ([roles] edit commitment).
- `pull_clicks.py`: first step of run_all. Gathers the Slack clicks the AWS
  listener saved under [aws] slack_clicks_prefix into
  data/engagement/slack_clicks.jsonl (oldest first; rewritten only when a
  click is new; same name as the engine's merge in AWS, so an upload never
  doubles a click). combine() is shared with the engine Lambda (bundled): no
  click is dated after the run date (last events/<date>.jsonl + 1), so a
  click on a card from before buttons carried the run date, dated by the
  listener's clock, is brought back to it. Read-only on AWS. Not signed in or offline: says so and
  the run carries on. `tests/pull_clicks_test.py`: stand-in S3.
- `slack_loop.py`: shared Slack pieces (task cards, .env tokens, appending
  click events). `listener.py`: Socket Mode listener (`python listener.py`,
  leave it running): "I'll take it" -> task_claimed, "Log call" -> a form ->
  meeting_held with the flag's call topic, "Open timeline" -> the cockpit
  page at `#acc_xxx`. Clicks are dated on the run date. Which owners get
  cards (and which get DMs) is in settings.toml [slack]; everyone else keeps
  the digest. Tokens in .env: SLACK_BOT_TOKEN (xoxb), SLACK_APP_TOKEN (xapp),
  SLACK_DEMO_USER, SLACK_SIGNING_SECRET (for AWS). The same clicks are
  handled in AWS by the Slack listener Lambda (infra/), with the same pieces
  from slack_loop.py (make_event, claimed_blocks, call_form, form_answers,
  call_logged_blocks, handback_blocks); the Slack app talks to one listener at
  a time (Socket Mode on = the laptop, a Request URL = AWS). actions.py puts
  the run date on every button ("d"), so either listener dates a click on it.
  The four kinds of work in Slack (22 Nov 2026): a "Not needed" button on every task card opens a
  form with the [work] decline_reasons (the same list and rules as the cockpit: a future date for
  "later", a note for "other"; Slack keeps the form open with the error under the field) and
  writes recommendation_declined with the flag and its status; the card then says who and why.
  The call form gains an optional "We committed to…" and "By" (both or neither): a promise
  becomes commitment_made (what, by when) beside the meeting, and shows on the card. Both
  listeners use the same pieces; the AWS one gives the promise its own id from the click's.
- `tests/cockpit_test.js`: the cockpit test (Node + Playwright, a headless
  browser). Opens data/views.html like a person would: every tab in light and
  dark, desktop and phone (no script errors, no sideways scroll); numbers agree
  with the export and across tabs (ARR at risk, Act count, open tasks, ARR
  lost); with Owner = Mia every account on every tab is hers or marked
  outside, and the filters narrow; saving a next step, a forecast and a
  reassignment against a stand-in database, including the refusals; edge cases
  (Self-service, no owner, a tiny segment, a pool's book); the handover panel
  (only where a brief exists, every citation a real source, real names back in
  the brief, none in 'What the model saw', a citation opens its source, only
  the outgoing owner or manager confirms, a rewrite after a confirm is a draft
  again). Exit 1 on any FAIL.
- `tests/scenarios_test.js`: the 23 acceptance scenarios, automated by role
  (Mia the CSM, Priya the pool member, Sophie the manager, the leader, admin,
  anyone). Each works out its expected result from the export and checks the
  cockpit against it (riskiest account first, the same number on every tab, a
  plan or forecast shows everywhere, sorted lists, clicked numbers list that
  many accounts, an export with a missing column is stopped, phone width,
  dark-mode contrast). Writes data/scenario_results.json (pass, fail, manual);
  Claude copies it into the acceptance page ("Cockpit Acceptance Tests"
  artifact), where Nikodem adds what only a person can judge.
- `qbr.py`: QBR facts packs (run `flags.py` first). Writes
  `data/qbr_facts.json` (pseudonymised) and `data/qbr_user_key.csv` (the
  real user IDs; never sent to an LLM).
- `llm.py`: the one place that knows who writes the briefs (settings.toml
  [llm] provider): `bedrock` (Amazon Bedrock in our AWS account, signed in with
  the [aws] profile via `aws login --profile cairnpath`; no API key; model =
  the EU inference profile in bedrock_model) or `anthropic` (the Anthropic API,
  ANTHROPIC_API_KEY in `.env`). brief.py and handover.py ask it for a client.
  The AI spend ledger (5 Nov 2026): every model call goes through
  `llm.call(client, feature, account_id, ...)`, which checks the feature's
  monthly budget first ([llm.monthly_budget_usd.laptop] and [....aws]: each place its
  own share, as their ledgers can't see each other (audit 6 Nov 2026); qbr_brief, handover; real
  calendar month, UTC; at or over it = OverBudget, no call; a feature with no
  budget is refused too), then appends one row to data/ai_spend.csv ([llm]
  ledger_file: time, month, feature, account, provider, model, tokens, cost at
  the [llm] prices, laptop or aws, stop reason, seconds = how long the call took,
  13 Nov 2026; an older ledger gets the column, its old rows left empty). Our
  estimate, not Anthropic's bill. `python llm.py --spend`: this month by feature
  against its budget, with the median and slowest call. The ledger is the metrics
  half of LLM observability; no traces or prompt logs (on purpose: privacy).
  Over budget, brief.py and handover.py exit 1 naming the accounts (in AWS: a
  warning in run.json). The engine Lambda brings outputs/ai_spend.csv back
  before its steps and uploads it only when a call added rows; to_parquet.py
  makes it an Athena table (ai_spend; skipped while no call has been made).
  `tests/ai_spend_test.py`: a stand-in model, a temporary ledger.
- `brief.py`: QBR briefs from the facts packs (run `qbr.py` first; the provider
  comes from llm.py: Bedrock by default, or `ANTHROPIC_API_KEY` in the
  git-ignored `.env` for the anthropic provider). Writes
  `data/briefs/<account_id>.md`. `python brief.py acc_037` for one account.
  The API key lives only in `.env`: never print it, log it or commit it.
- `handover.py`: AI handover brief for a new owner (provider from llm.py;
  `--dry-run` skips the model). Reads three silos for the accounts in
  `stories/directory.csv`, each joined by its own key: support cases
  (`stories/support_cases.csv`, by helpdesk organisation name), emails
  (`stories/emails/*.eml`, by email domain), call transcripts
  (`stories/calls/*.txt`, by CRM account ID), plus the engine's facts from
  `data/views_data.json`. Redacts before the model: people -> Customer A /
  CS 1, emails and phone numbers masked, company -> "the customer". The model
  must cite a source ([S1], [E2], [C1], [DATA]) for every claim; the check lists
  unknown citations, uncited sentences and numbers in no source (a number
  written as a word in a source, "thirteen weeks", backs "13 weeks"); real names go
  back in after. Writes `data/handover/<acc>_sent.txt` (exactly what the model
  saw), `_key.json` (the redaction key: local only, never sent), `_check.json`
  and `<acc>.md` (a draft until the outgoing owner confirms it). File names
  in settings.toml [handover]. Not in run_all (it costs a few cents a run).
  Only a finished answer is saved: a reply cut short (stop_reason max_tokens)
  or empty writes no brief, just the reason in `_check.json` (brief.py too).
  Cache: a brief is rewritten only when its context changed since the last one
  ([handover] rewrite_on: documents new, edited or removed, by their own IDs;
  a flag's status; a newly booked QBR; the owner; the contract: renewal date and
  ARR, 12 Nov 2026), or the prompt or model
  changed. Daily number moves and scheduled calls don't count. The fingerprint
  and the reason for the last rewrite sit in `<acc>_meta.json`; `--force`
  rewrites anyway, `--dry-run` says what would happen.
  Contact list (PRIVACY.md upgrade A, optional): `stories/contacts.csv`
  ([handover] contacts_file: account_id, name, email, side), the CRM's
  contact export; each listed person is found anywhere in the text, even by
  first name. A first name shared by two people becomes "[name]"; one that's
  also a word ([handover] common_word_names) stays a word in "Will you..." or
  "12 May". National phone numbers are masked too; "The customer" is
  restored at a sentence start.
  Leak check (PRIVACY.md upgrade C): before the model call, leak_check() scans
  the exact text to be sent for anything person-shaped ("First Last" that
  isn't a label, role, greeting, date, product word or on [handover]
  leak_check_allow; those words are dropped first and two capitalised words
  still in a row count, so "Finance Director Hannah Weiss" is caught: audit
  6 Nov 2026), a name from the key, an email or a phone number; any hit
  stops the call for that account (no brief), lists what it found, and
  handover.py exits 1 (in AWS: a warning in run.json).
  Grouped labels (17 Nov 2026, the rewritten live brief: "promised to Customers A and C, not
  B" kept the letters): restore() spells each letter out first ("Customer A and Customer
  C", and "not B" when Customer B is in the key), the model's own and / or kept. A forced
  rewrite says "an admin asked for a rewrite" in the cockpit, not "--force".
  Questions and forced rewrites (16 Nov 2026, the live brief): a question for the previous
  owner (a line ending in ?) needs no source, so it's no longer listed as unsourced.
  CAIRNPATH_FORCE_BRIEFS (account IDs, comma-separated) forces those briefs; only the engine
  Lambda sets it, on the briefs step only, from request_briefs.py --force acc_x (1 to 5 IDs;
  anything else is refused before the run starts or the key is read).
  Label mix-ups and old briefs (16 Nov 2026, demo review: Yarrow Studio's brief opened
  "Barry White is an Enterprise DACH account", a person's label where "the customer"
  belonged, on data from before the 12 Nov regenerate): check() also lists label_mixups (a
  Customer X / CS N label used as the account: "is an Enterprise ... account", "'s ARR /
  contract / renewal / usage"), shown under Unverified like the other checks (ask.py too).
  A brief with no _meta.json (written before briefs recorded their sources) is marked out
  of date for that reason, not "no brief yet" next to a brief.
- `stories/`: three hand-written account stories (Yarrow Studio: champion
  leaving and a budget cut; Nettle Foods: expansion with a competitor and an
  overage dispute; Driftwood Labs: shelfware with a renewal in two weeks),
  plus `contacts.csv` (the CRM's contacts; Hannah Weiss at Nettle Foods is
  named only in an email body).
  `stories/answer_key.json` holds what a good brief must find and must not
  claim; for testing only, never shown to the model.
- `tests/handover_test.py`: privacy first (no real name, first name, email,
  phone or company in any `_sent.txt`, made fresh by the test itself with a
  dry run into a temporary folder, never the last run's files; runs without
  a key; a missing one FAILs), then quality once
  briefs exist (planted facts found, forbidden claims, citation checks). FAIL
  when a brief is missing after a run, empty, not a finished answer, finds
  under half the planted facts or claims a forbidden one. Run it
  on every PR that touches handover.py or stories/.
- `tests/leak_check_test.py`: the leak check with a stand-in model (no key,
  copies of the stories): the stories as they are pass; a name planted only in
  an email body slips past the redaction and stops the call; missed emails,
  phones and key names are caught; roles aren't people; the allow list works;
  --dry-run blocks too. Same PRs as handover_test.py.
- `tests/contacts_test.py`: the contact list (no model): a contact named only
  in an email body is labelled (without the list, the leak check stops it); a
  first-name-only mention is labelled; two Hannahs give [name]; no list = as
  before. Same PRs as handover_test.py.
- `tests/redaction_fixes_test.py`: PRIVACY.md fixes D (first names that are
  words: [handover] common_word_names), E (national phone numbers) and F
  ("The customer" restored), on made-up text. Same PRs as handover_test.py.
- `tests/handover_cache_test.py`: the cache, with a stand-in model that counts
  its calls (no key, no cost; temporary copies, real briefs untouched): no
  call when nothing changed or only daily numbers moved; a call for a flag
  status change, a booked QBR, a new email (even with a repeated subject and
  date), a reopened ticket and --force; none on --dry-run. Same PRs as above.
- `infra/`: the AWS side as code (CDK, Python). `app.py` reads settings.toml
  [aws] (account, region) and builds `data_stack.py`: one S3 bucket for the
  engine's data, private (all four public-access blocks, ACLs off), encrypted
  with our own KMS key ([aws] kms_key_alias: rotated yearly, Retain, deletion
  waits [aws] kms_deletion_window_days, S3 Bucket Key on; its policy refuses use
  outside S3 except to the admins, never key management: no lockout; roles get
  the key through the bucket grants, the Slack listener GenerateDataKey only),
  HTTPS only, versioned (old versions expire after [aws]
  keep_old_versions_days), kept if the stack is deleted (Retain), name left to
  AWS, tag project=cairnpath. Plus the check Lambda (CheckInputs, Python 3.13
  on arm64): wakes only when upload.py writes its marker ([aws] upload_marker,
  under inputs/), copies inputs/ to its /tmp, runs the same check_inputs.py
  (bundled by `infra/bundle.py` into infra/build/: the handler from
  `infra/lambdas/check_inputs/`, check_inputs.py, settings.py, settings.toml;
  never settings.local.toml) and writes `reports/check_inputs/latest.txt`,
  `latest.json` (status OK / WARN / ERROR, counts) and a dated copy of each.
  A data ERROR is a result, not a crash. May only read inputs/* and write
  reports/check_inputs/* (so it can't trigger itself); logs kept 30 days;
  memory, timeout and disk in [aws]. Plus the engine Lambda (RunEngine, same
  runtime; [aws] engine_max_runs = 1: one run at a time, a second waits its turn; set
  14 Nov 2026 when the quota increase to 1000, asked on 6 Nov, was approved):
  wakes when the check writes reports/check_inputs/latest.json, and
  if its status is ERROR writes outputs/run.json SKIPPED and stops (the gate).
  Otherwise it copies the engine's code (bundle.py ENGINE_FILES) and a data/
  folder into /tmp/work (inputs/ plus state/action_log.csv), runs [aws]
  engine_steps in order (run_all.ps1 minus the laptop-only cockpit_sync,
  check_flags and actions), and uploads every file the steps wrote to
  outputs/, then last_run.txt and run.json (status OK / FAILED, step times),
  run.json last. A failing step: FAILED, then it raises (no retry). Reads
  inputs/*, state/*, the check summary; writes only outputs/*. DuckDB for Lambda
  (Linux arm64, Python 3.13, version from requirements.txt) is fetched by pip
  with --platform at synth time, cached in infra/build/ (no Docker);
  CAIRNPATH_SKIP_DEPS=1 skips it for tests. Handover briefs in AWS, only on
  request (5 Nov 2026): no automatic run calls the model. The steps run
  export_views.py, then "handover.py --dry-run" (free: marks each brief out of
  date in <acc>_stale.json when its context changed; rewritten as no changes,
  never deleted, since the engine may not delete), then export_views.py again
  (the cockpit shows "Out of date" with why). Only an event with {"briefs":
  true} swaps in the real [aws] briefs_step (handover.py), and only the admin
  can send one: `request_briefs.py` (S3 events carry Records and are refused,
  the schedule's input is fixed). Steps may carry arguments. Both are in [aws]
  engine_optional_steps: if one fails (model API down, leak check) or there's
  no key, the run is still OK, with a warning in run.json. The key: Parameter Store SecureString ([aws]
  api_key_parameter, filled by put_key.py), read at run time, only on a briefs
  request, and passed to the briefs step only (never in the Lambda's settings, never printed); the
  engine may only ssm:GetParameter that one parameter. Provider in AWS: [aws]
  briefs_llm_provider (llm.py honours CAIRNPATH_LLM_PROVIDER). The cache
  outputs/handover/ is downloaded first and only changed files go back;
  *_key.json (redaction keys) never leave the Lambda; stories/ is bundled
  without answer_key.json and README.md. Libraries for Lambda: bundle.py
  LAMBDA_PACKAGES (duckdb, anthropic), versions from requirements.txt.
  Plus a daily safety net: EventBridge Scheduler ([aws] engine_schedule and
  engine_schedule_timezone) starts the engine with {"trigger": "schedule"};
  if the last outputs/run.json is OK and used the same input check and engine
  code (a fingerprint of the bundled scripts and settings, in run.json "code"),
  it stops (SKIPPED "up to date", run.json untouched), otherwise it runs (a
  missed or failed event-driven run is caught up, and a deploy with new engine
  code runs at the next schedule). Its role may only invoke the engine.
  Plus Athena: a Glue database ([aws] glue_database) filled by a Glue crawler
  that reads outputs/tables/ (one target per [aws] athena_tables entry, tables
  made at folder level 4 so same-shaped flag tables stay separate; its role
  is our own narrow policy, not AWS's AWSGlueServiceRole, which may write and delete
  any aws-glue-* path in any bucket: audit 6 Nov 2026; run it by
  hand once and after a column change: `aws glue start-crawler`), and an
  Athena workgroup ([aws] athena_workgroup, settings enforced, results to
  athena-results/ encrypted with our KMS key and deleted after [aws] athena_results_keep_days,
  a query scanning over [aws] athena_scan_limit_mb is cancelled).
  Plus the Slack listener: an HTTP API (API Gateway, one route POST
  /slack/actions, rate limit [aws] slack_rate_per_second / slack_burst, an
  access log without bodies) in front of the SlackListener Lambda
  (`infra/lambdas/slack/`, bundled with slack_loop.py, settings.py,
  settings.toml; no libraries). It checks Slack's signature (HMAC-SHA256 of
  "v0:<timestamp>:<body>" with the signing secret, constant-time compare) and
  refuses with 401 anything unsigned, wrongly signed or older than [aws]
  slack_max_age_seconds, before any other work. Then it does what listener.py
  does and saves each click as its own file, [aws]
  slack_clicks_prefix/<run date>/<event_id>.json (state/clicks/; the event_id is
  made from Slack's own click id, so a replayed request overwrites, never doubles:
  audit 6 Nov 2026). Its role may
  only write there and read its two Parameter Store secrets ([aws]
  slack_signing_secret_parameter, slack_bot_token_parameter; put_key.py
  --slack). The engine merges the clicks into
  data/engagement/slack_clicks.jsonl before its steps; clicks don't wake it,
  but the daily schedule runs when a click came in after the last run. The
  address is printed after a deploy (SlackRequestUrl) for the Slack app's
  Interactivity settings.
  Plus the data perimeter (zero trust, 4 Nov 2026): two Deny statements in
  the bucket policy. DenyOutsideThisAccount: any identity outside [aws]
  account_id, for everything. DenyDataToAnyoneElse: reading, writing,
  deleting and listing the data for anyone but the four workload roles
  (check, engine, Slack listener, crawler), [aws] admin_role_names (any IAM
  path) and break_glass_users, whatever their own permissions say. AWS
  services acting for the bucket are exempt (aws:PrincipalIsAWSService).
  Bucket-level settings (the policy itself) are deliberately not denied, so
  an admin can always fix a mistake: no lockout.
  Plus GuardDuty on trial ([aws] guardduty, 30-day free trial from 5 Nov 2026
  to about 5 Dec 2026, charged after): one detector, only S3 data events and
  Lambda network activity on; EKS, EC2 malware, RDS and runtime plans off.
  false + cdk deploy removes it (findings too: save them first).
  `guardduty_report.py` (read-only; `--samples` makes sample findings,
  `--save` writes data/guardduty_report.md): real findings by severity and
  type, samples left out, and the cost so far by feature, no console needed.
  `tests/guardduty_report_test.py`: a stand-in GuardDuty; with botocore
  installed, the request values are checked against AWS's own API model.
  Plus IAM Access Analyzer (5 Nov 2026, free): one ACCOUNT analyzer ([aws]
  access_analyzer_name) that reads every resource policy in the account and
  lists what another account or the public could reach; the paid "unused
  access" analyzer is left out. `access_report.py` (read-only, `--save` writes
  data/access_report.md): active findings, public first, with who can reach
  each and under which condition. `tests/access_report_test.py`: a stand-in
  analyzer; with botocore installed, every request is validated against AWS's
  API model.
  Plus Cost Anomaly Detection (5 Nov 2026, free): a custom monitor on this
  account (not AWS's one-per-account services monitor, which AWS may have made
  already) and a daily email when a day's unexpected cost reaches [aws]
  cost_alert_threshold_usd. The address, [aws] cost_alert_email, is personal:
  it lives in settings.local.toml (the repo is public); empty = not built.
  Plus the public demo site (6 Nov 2026, [aws] site): CloudFront in front of a
  second bucket of its own (never the data bucket): private (all four public-access
  blocks, ACLs off), S3-managed encryption (the pages are public on purpose, so
  CloudFront gets no grant on our data key), HTTPS only, Retain; CloudFront is its
  only reader, through an origin access control. GET and HEAD only, index.html as
  the root, [aws] site_price_class, and a response headers policy: HSTS a year,
  no framing, no MIME guessing, a content security policy (data_stack.SITE_CSP:
  the page and its Google fonts, no form posts). Its bucket policy denies writes
  and deletes to everyone but the engine and the admins. The engine role may only
  put pages and list names there. After a good run the engine copies
  data/site/*.html (flat) to the site bucket, only pages whose MD5 changed, with
  Cache-Control max-age [aws] site_cache_seconds, never to outputs/, never
  deleting; a failed run sends nothing. Address: the SiteUrl output.
  Its own address (optional, option B 6 Nov 2026): [aws] site_domain plus
  site_certificate_arn give CloudFront that name (TLS 1.2+); the domain and its DNS
  are at Cloudflare (two records by hand: the certificate's validation CNAME and
  the domain's CNAME to SiteCloudFrontDomain, both "DNS only"). `site_cert.py`
  asks ACM in us-east-1 for the certificate (CloudFront's rule; a script, not CDK,
  because a us-east-1 stack would need a bootstrap in a region the SCPs keep
  closed), prints both records, `--wait`s until issued and prints the two settings
  lines. `tests/site_cert_test.py`: stand-in ACM.
  Visits (18 Nov 2026, Nikodem: "is anyone but me looking?"): a private bucket of
  its own (VisitLogs: public-access blocks, ACLs off, S3-managed encryption, HTTPS
  only, files expire after [aws] site_visit_days), written only by AWS's log
  delivery for this account's own delivery sources, read only by the admins.
  Outputs SiteDistributionId and VisitLogsBucket. `site_logs.py` turns the delivery
  on from us-east-1 (CloudFront's rule; a script for the same SCP reason as
  site_cert.py; says plainly if the SCPs refuse it), with exactly the [visits]
  fields: no IP, cookie, query string or port (it refuses them). Cookie logging
  would have needed the legacy logging setting, which also logs IPs, so the owner
  is left out by address instead: he opens the cloudfront.net address, visitors.py
  counts only [aws] site_domain. `visitors.py` prints per day visitors (browser +
  country + day, rough), page views, searches, countries, pages and referrers, and
  what it left out (the owner's address, bots by a [visits] bots word, errors,
  assets). `tests/visitors_test.py`: made-up records and a stand-in Logs client.
  4 Dec 2026, the first read (93 "visitors" in 16 days, 197 of 215 views the home page
  only, 0 searches, data-centre countries): most were crawlers that don't say they're
  bots. New column and line: past the home page (a role page, the search page or a
  search), as n of the total with its share: the likely people.
  Nikodem deploys from `infra/` (`cdk
  bootstrap` once, then `cdk diff` and `cdk deploy`, all with `--profile
  cairnpath`); steps in `infra/README.md`.
  23 Nov 2026: ENGINE_FILES gains embed.py and search_export.py: search.py's meaning mode imports
  them (#221), and engine_lambda_test's "every module the steps import is bundled" failed from #221
  to here (missed: that test wasn't run for #221 and #222). The engine stays on keywords, so the
  deployed Lambda never reached that import; nothing broke in AWS.
- `tests/infra_test.py`: checks the template before anything reaches AWS
  (each safety setting above, account and region from settings, the bucket
  name output; for each Lambda: runtime, sizes from settings, its one trigger,
  retries, least privilege and never writing where a trigger listens; Athena:
  database name, the crawler's targets, table level and read-only role, the
  workgroup's enforced results location, encryption and scan cap, results
  expiry, nothing waking on outputs/ or athena-results/; the Slack listener:
  its role (write clicks only, its two secrets only), one route, throttling,
  access log, only this API may call it, nothing waking on state/; the data
  perimeter: both statements, the exempt roles and admins, bucket settings left
  open; GuardDuty: one detector with only the plans we need, or none when off;
  Cost Anomaly Detection: a custom monitor and a daily email from settings, or
  nothing without an address, and no address in settings.toml;
  the public site: its own private bucket (blocks, SSE-S3, Retain), CloudFront the
  only reader through an OAC, HTTPS only, GET/HEAD, the headers and the CSP, the
  write perimeter, the engine's put-and-list-only rights, nothing when site = false;
  Access Analyzer: one free account analyzer, named from settings).
  Exit 1 on any FAIL.
- `tests/slack_lambda_test.py`: the Slack listener's handler from its real
  bundle, with requests signed like Slack signs them (made-up secret) against
  stand-in S3, Parameter Store and Slack: unsigned, wrongly signed, tampered
  stale and future-dated requests refused with nothing saved; a replay saved once; each button's event and card
  update; a bad run date can't leave state/clicks/; Slack down = click still
  saved; secrets read once and never printed. Exit 1 on any FAIL.
- `to_parquet.py`: the last engine step. Writes each [aws] athena_tables
  entry as data/tables/<name>/<name>.parquet (Athena: one folder = one table):
  the flag and account value CSVs, tasks (from views_data.json) and the crm and
  cs_team views (engine column names). Parquet keeps types, reads only the
  columns a query needs, and has no trouble with commas inside the reasons.
- `tests/check_lambda_test.py`: builds the Lambda's folder as the deploy does
  and runs its handler on the demo inputs through a stand-in S3: every input
  checked, the marker skipped, reports only under reports/check_inputs/, then a
  CRM file missing a required column gives ERROR (no crash). Needs data/.
- `tests/engine_lambda_test.py`: the engine Lambda's bundle holds every repo
  module the steps import; the gate (check ERROR = SKIPPED, nothing computed);
  a run against a stand-in S3 (inputs and action log in, only new files out,
  all under outputs/, run.json last, work folder cleaned); the schedule (runs
  when there's no good run yet, a newer check or a failed last run; otherwise
  SKIPPED "up to date" with no writes; the gate still applies); the briefs
  (the key only reaches the optional step, read decrypted from Parameter Store,
  in no log; the cache uploaded only when changed; redaction keys never
  uploaded; no key or a failing model = OK with a warning; stories bundled
  without the answer key); a failing step gives
  FAILED and raises. With DuckDB installed it runs the real steps and compares
  the flags with the laptop's data/; without, stand-in steps. Needs data/.
- `upload.py`: copies the inputs named in [data] to the data bucket ([aws]
  bucket, under [aws] inputs_prefix, same folder layout). Only new or changed
  files go up (local MD5 vs. the object's ETag, or, with the KMS key where the
  ETag isn't the MD5, the "md5" label each upload carries), so reruns send
  nothing and versioning records real changes only. `--all` sends everything
  again (files from before the key get it). Checks the bucket is ours
  (ExpectedBucketOwner = [aws] account_id). Never the answer key or the
  engine's outputs, except the action log (data/action_log.csv, the tasks
  already sent), which goes to [aws] state_prefix for the engine Lambda. Demo data only: a company's own exports
  (settings.local.toml) are refused, they stay on the laptop. After a real
  change it writes the upload-complete marker last, which wakes the check
  Lambda once per batch. Prints the first 10 files, then a count. `--dry-run`
  says what would go. Not in run_all yet.
  Sign in first (`aws login --profile cairnpath`).
- `security_check.py`: live security checks, read-only (`python
  security_check.py` after `aws login`). Finds the deployed roles and functions
  in the CairnpathData stack and asks the IAM policy simulator, with the
  bucket's and the KMS key's real policies, 50 questions (4 on the public search role, 13 Nov 2026: it
  can't read data, change the site, read the API key or decrypt; 7 on the site bucket, with
  its own policy: only the engine writes, it can't read or delete, the Slack listener
  and an s3:* identity can't change a page): things each role must NOT be able to do
  (the engine writing its inputs or the check's verdict, deleting, reading
  another secret, anything over plain HTTP; the check writing where it's
  triggered or reading the API key; the schedule starting the check or
  reading data; the crawler writing (even an aws-glue-* path) or reading raw inputs; the Slack listener
  reading any data, writing anything but clicks or reading the API key; the
  engine reading Slack's bot token; the perimeter: an identity in the account
  with s3:* on everything, simulated as the schedule role plus an extra
  allow-all policy, still can't read or write the data; the key: the engine
  calling KMS directly, the Slack listener decrypting, the schedule using it)
  and controls that must work (the admin, by its real ARN, still reads the data
  and can fix the bucket and key policies; the engine decrypts and the listener
  encrypts through S3; so a check that denies everything can't pass). infra_test.py
  checks the template; this checks what's deployed. Exit 1 on any FAIL.
  `tests/security_check_test.py`: stand-in CloudFormation, simulator and S3:
  roles told from same-prefix functions, the bucket policy and plain HTTP
  included, a leaking role caught, an all-deny answer caught, key questions
  with the key's policy and kms:ViaService, a key without its rule caught.
- `put_key.py`: stores ANTHROPIC_API_KEY from .env in Parameter Store as a
  SecureString ([aws] api_key_parameter), for the briefs in AWS. Never typed
  into a command, never printed; rerun after rotating the key. `--slack`
  does the same for SLACK_SIGNING_SECRET and SLACK_BOT_TOKEN (both or
  neither) for the Slack listener in AWS.
  `tests/put_key_test.py`: stand-in Parameter Store, made-up key: stored as a
  SecureString with overwrite, never printed in whole or in part.
- `request_briefs.py`: the only way the model runs in AWS. Starts the engine
  function (name from the stack's EngineFunction output) asynchronously with
  {"trigger": "briefs", "briefs": true}, then waits for that run's run.json
  and says which briefs were rewritten (`--no-wait` returns at once). Admin
  only (aws login). `tests/request_briefs_test.py`: stand-in CloudFormation,
  Lambda and S3; with botocore, the invoke checked against AWS's API model.
- `tests/upload_test.py`: a stand-in S3 (no AWS, no cost): first run sends
  every input, a rerun nothing, then only a changed and a new file; keys use
  "/"; the marker written once per real change, last, never on a rerun or
  dry run; the answer key and outputs stay local; own data refused; another
  account's bucket is refused. Exit 1 on any FAIL.


## Status and history (was "Planned next" until 13 Nov 2026)

- Move to AWS (Phase 6). The briefs can run on Bedrock (llm.py), signed in
  with `aws login`; code, login and libraries work (the request reaches
  Bedrock), but the account's quota is 0: AWS declined the increase on 4 Nov
  2026 (new account, no usage or billing history yet; ask again after the next
  billing cycle, early December 2026). Until then a laptop keeps the API key:
  settings.local.toml with [llm] provider = "anthropic"; in AWS the briefs
  read it from Parameter Store (put_key.py; free, unlike Secrets Manager, and
  a static third-party key needs no rotation service). The AWS setup (2 Nov 2026): a Builder ID organization
  (management …3914, identity delegated admin …6241, Future Unicorn …9557);
  its SCPs open only eu-north-1 fully; its Identity Center has no permission
  sets, so the CLI uses the Builder ID session in the management account
  (profile cairnpath, settings.toml [aws]); workloads sit in the management
  account for now, a deliberate exception (all in code, so they can move).
  The CDK app with the data bucket is in infra/, deployed 3 Nov 2026
  (CairnpathData, bucket name in settings.toml [aws]); upload.py copies the
  inputs there, the check Lambda checks each upload (reports/check_inputs/),
  and the engine Lambda runs flags to cockpit export after a clean check
  (outputs/). Warehouse decided 3 Nov 2026: DuckDB in Lambda runs the engine
  (one SQL dialect, same numbers as the laptop); Athena + Glue tables over
  outputs/ for ad-hoc questions (built 3 Nov 2026: crawler, Glue database,
  workgroup), a daily schedule as a safety net, and the handover briefs in AWS
  (key in Parameter Store, cache in outputs/handover/). The Slack listener on
  API Gateway (signature checked, clicks to state/clicks/) built 4 Nov 2026.
  The laptop pulls the clicks first in run_all (pull_clicks.py). Redaction
  upgrades C (leak check) and A (contact list) done 4 Nov 2026; B (a PII
  detector) deferred the same day: no data to make the case, Comprehend isn't
  in eu-north-1 and reads English and Spanish only, Presidio is heavy
  (PRIVACY.md, spec Feature requests). Zero trust: the data perimeter (bucket
  policy) built 4 Nov 2026; GuardDuty on its free trial from 5 Nov 2026 (kept
  after it ended, about 5 Dec); IAM Access Analyzer 5 Nov 2026; our own KMS key
  5 Nov 2026; Cost Anomaly Detection 5 Nov 2026 (AWS spend only: it never
  sees the Anthropic API bill); the AI spend ledger with budgets per feature
  5 Nov 2026; GitHub push protection and a $10 Anthropic spend limit 5 Nov
  2026 (checked again 11 Dec 2026 on the Console's Billing page: prepaid credits, auto-reload
  off, "API requests will stop when your balance runs out", so the balance is the hard cap;
  the claude.ai plan's usage credits are a separate account and play no part); cockpit decisions checked on our side and AI briefs only on the
  admin's request (request_briefs.py) 5 Nov 2026; Access Analyzer baseline 0.
  Phase 7 done. Phase 8: README rewritten 5 Nov 2026 (architecture diagram,
  one run step by step, controls and cost tables); demo walkthrough (DEMO.md),
  CV line and interview story 6 Nov 2026. The public demo site (CloudFront,
  sandbox pages) 6 Nov 2026.
- Parked ideas: maturity assessment score, customer journey stage and
  special account flags as extra QBR inputs. AI to assist CS (5 Nov 2026,
  Nikodem thinking it over; spec Feature requests): assist, not replace, e.g.
  a draft email for one account for the CSM to review and send, mixed signals
  explained, a brainstorm with the account's context; kept apart from a bot
  that acts (a Self-service inbox agent). Demo: run once against an answer
  key, save transcripts and scorecard.
- AI on unstructured data (13 Nov 2026, planner Phase 9; asked in nearly every
  interview): RAG first, cheap: account search over emails, tickets and call notes
  with DuckDB full-text search (redacted chunks with citations, a generated corpus
  of about 30 accounts with an answer key and a recall test), then "ask about this
  account" from the laptop (its own ask_account budget), vectors next to keywords,
  a Cairnpath MCP server (the engine's facts and the search as tools, local first,
  same redaction and role rules), an AI cost demo (thread cleanup, prompt caching
  where it pays, Haiku extraction stored as rows; AI_COST.md has each decision), and last a live Ask box in the cockpit (a new public address: sign-in,
  rate limit, budget per person, THREAT_MODEL.md). About $0.013 a question at
  Sonnet prices; RAG doesn't suit the handover brief (no narrow question).
- Handover brief, long histories (needs years of data we don't have): keep a
  stored account-history layer (e.g. the first contract years: trends, key
  events), confirmed by a person, and mine fresh insight only from activity
  since the last renewal; re-read everything from scratch now and then, so
  errors in the stored layer don't compound.
- Engagement: history, new email_sent events, the first journeys and the
  team report (time to action) and the welcomed vs. control report exist;
  the views page is built; next, outcome after a call and the move to AWS.
