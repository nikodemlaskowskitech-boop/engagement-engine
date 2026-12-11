# Cairnpath engagement engine

**A sandbox for designing a Customer Success operating model that scales.**

Built by a former CS leader as the tool he wished he'd had: a way to test how
the team works, then put the changes straight into the system.

Every CS leader asks the same question: *am I using the people I have to get
the best results?* Few can answer it with data. The CRM was built for sales: it knows
contracts and opportunities, not how customers use the product or what CS did
about it.

This engine answers it. Product usage and CS activity go in. Out come flags
that say which accounts need attention, why, and who should act, and a check
of whether acting worked.

**Try it on simulated data, then replay it on your own history.** The demo runs
on about 500 generated customers of Cairnpath, a fictional product analytics
SaaS. Point it at your own CRM, team and usage exports and the same rules run
on your book, on your laptop: your files never leave it.

**A template, not a platform.** Coverage models (self-service, pooled, named
CSM), routing, thresholds and who sees what all live in one settings file.
Change the operating model by editing settings, not code, rerun, and compare
the work it creates before you change the team.

What a CS team gets:

- **A page per person.** A CSM sees her book, a manager his team's queue, the
  leader the whole book. Each page holds only what that role may see.
- **People where they count.** Automation takes the many accounts that only
  need a nudge; people get the ones that need a conversation.
- **Nothing on trust.** Every flag shows its numbers, and every number clicks
  through to the accounts behind it.
- **"Did it work?"** The flags are tested against what happened at renewal:
  what they caught, what they missed, how much warning they gave.

It doesn't replace CSMs. It's an engagement funnel, measured at every stage:
signal (flags), task (actions), action taken (time to action), outcome at
renewal (backtest).

Below: what it does, how it's built, and how it's secured and tested. The
technical depth is the proof.

**Try it:** the live demo at https://cairnpath.nikodem-laskowski.com. The data is fake.
Switch between Leader and CSM at the top (anyone else is under "More people"). On a manager's or CSM's page you can plan next steps
and set forecasts, and what you save stays in your own browser. The **Ask AI** tab shows three real
answers about demo accounts, saved with their sources; asking your own takes an invite (the model
costs money per question).

A 3-minute walkthrough of the cockpit, with what to click and say: [DEMO.md](DEMO.md).

What we do, and don't do, to keep AI costs down, with the reason for each: [AI_COST.md](AI_COST.md).

## What it does today

| Flag | Looks for | Who acts |
| --- | --- | --- |
| Activation | New customers who are activated, stalled or silent, plus gaps in our own records (no CRM entry, no CSM assigned) | Automation, regional pools, named CSMs, CS ops |
| Churn risk | Utilisation falling for two months, weekly active users dropping, and rising ingestion errors as a sign of a technical cause; plus Shelfware: live 60+ days and never above 40% utilisation (the rollout never happened) | Same routing, with Watch and Act levels; Shelfware asks for an adoption review (Self-service: a use-case inspiration email) |
| Expansion | Accounts heading over their contract with a growing team, plus volume rising without users (often over-tracking) | CSMs and pools investigate and build the growth case; Sales only signs |
| QBR | Enterprise QBRs in the next 30 days (with a facts pack per account) and QBRs overdue with nothing booked | Named CSMs |
| Growth | Whitespace with a hook, never "they don't use it, sell it": an add-on's precursor behaviour, dashboards read by far more people than log in, an add-on bought and never used | Raised at the next QBR or meeting; a task only when nothing is booked; "not a fit" pauses it for six months |
| Data missing | A gap in an account's own data (contract volume, renewal date, a feed that stopped): the flags that need it skip the account rather than guess | CS ops or data engineering, and the owner when a risk is hidden |

Every flag shows the numbers behind it (for example *"Utilisation 52%, then
39%, then 27%"*), who it is routed to and what to do next.

On top of the flags: a **cockpit** (one HTML page per person: the leader's four places,
Leadership, Operational, Did it work? and the account; a CSM's three, My book, My work and the
account), **Slack task cards** with buttons that flow back as CS history, and **AI features**, all
privacy-first, every claim cited and checked:

- **Ask AI**: one question about one account, answered from the engine's numbers and the account's
  own tickets, emails and call notes (retrieval, then the model). People's names are removed before
  the model reads anything. The answer comes in a set shape: in short, why, what CS has done so
  far, what to settle before the next meeting. Invite only, 20 questions a day each; every visitor
  sees three saved answers.
- **Briefs**: a one-page QBR brief and a handover brief for a new account owner, written only when
  the admin asks.
- **Search** over the documents (keywords and meaning), on the site and as an MCP server.

## Architecture

It runs in two places with the same code: a laptop (Windows, `run_all.ps1`) and
AWS (eu-north-1, all of it as code in [`infra/`](infra/), CDK in Python). Both
run the same steps, in the order of one list in `settings.toml` ([pipeline]).
Redrawn 25 Nov 2026; the review behind it is in [ARCHITECTURE.md](ARCHITECTURE.md).

**1. The engine: data in, flags and pages out.**

```mermaid
flowchart TB
  subgraph laptop["Laptop"]
    direction LR
    gen["generate_events.py<br/>generate_documents.py<br/>(or your own exports)"]
    run["run_all.ps1<br/>the same engine, locally"]
    up["upload.py<br/>only what changed"]
    rb["request_briefs.py<br/>(admin only)"]
    key["put_key.py"]
    mcp["mcp_server.py<br/>local MCP, one person's view"]
    adm["Admin page<br/>localhost only"]
  end
  subgraph aws["AWS, eu-north-1"]
    direction LR
    s3[("Data bucket<br/>own KMS key, versioned,<br/>data perimeter")]
    chk["Check Lambda<br/>check_inputs.py"]
    eng["Engine Lambda<br/>ingest, flags, journeys, history,<br/>reports, cockpit export"]
    sch["Daily schedule<br/>(safety net)"]
    sl["Slack Lambda, behind<br/>API Gateway POST /slack/actions<br/>signature checked"]
    ask["Ask Lambda, behind<br/>API Gateway POST /ask<br/>CS team sign-in (Cognito)"]
    adf["Admin Lambda (own stack), behind<br/>API Gateway POST /admin<br/>admin sign-in + MFA; daily expiry"]
    ssm["Parameter Store<br/>API key, Slack secrets"]
    ath["Athena + Glue<br/>ad-hoc SQL"]
    sec["GuardDuty, Access Analyzer,<br/>Cost Anomaly Detection"]
    alarm["Run alerts: engine or check<br/>failed, or past 70% of its<br/>memory or time"]
  end
  slack(("Slack"))
  llm(("Claude API<br/>briefs, on request"))
  desk(("Claude Desktop"))

  gen --> run
  gen --> up -->|"inputs/ + marker"| s3
  s3 -->|marker| chk -->|verdict| s3
  s3 -->|"verdict OK or WARN"| eng
  sch --> eng
  rb -->|"briefs: true"| eng
  eng -->|"outputs/"| s3
  eng -.->|"redacted text only"| llm
  key --> ssm
  ssm -.-> eng
  ssm -.-> sl
  run -->|"task cards (actions.py)"| slack
  slack -->|button clicks| sl -->|"state/clicks/"| s3
  s3 --> ath
  eng -.->|"errors, BUDGET WARNING"| alarm -->|email| owner(("Owner"))
  run --> mcp --> desk
  team(("CS team<br/>signed in")) -->|"a question"| ask
  s3 -->|"the export only"| ask -->|"counts only"| s3
  ask -.->|"redacted text only"| llm
  adm -->|"invites, extend, revoke"| adf
  adf -->|"logins, audit log,<br/>blocked list"| s3
  adf -->|"briefs: true"| eng
```

**2. The public demo: what anyone with the address can reach.** Nothing here
can read the data bucket.

```mermaid
flowchart LR
  subgraph laptop["Laptop"]
    exp["search_export.py<br/>the demo documents,<br/>redacted, committed"]
    emb["embed.py<br/>one vector per<br/>redacted document"]
  end
  subgraph aws["AWS"]
    eng["Engine Lambda"]
    site[("Site bucket<br/>sandbox role pages")]
    cf["CloudFront<br/>HTTPS, security headers,<br/>cached answers"]
    gw["API Gateway<br/>GET /search, POST /mcp<br/>throttled"]
    fn["Search Lambda<br/>/search: keywords + meaning<br/>/mcp: keywords only<br/>no bucket, key or secret"]
    logs[("Visit logs<br/>no IP, no cookie")]
  end
  titan(("Bedrock Titan<br/>embeddings"))
  web(("Visitors"))
  mcpc(("MCP clients"))

  eng -->|"roles.py --site:<br/>write pages only"| site --> cf
  exp -->|"bundled at cdk deploy"| fn
  emb -.->|"redacted text"| titan
  emb -->|"vectors, bundled"| fn
  web --> cf
  mcpc --> cf
  cf -->|"/search, /mcp"| gw --> fn
  fn -.->|"/search only:<br/>the question's vector"| titan
  cf --> logs
```

**One run, step by step.**
1. `upload.py` sends only new or changed input files, then a small marker file.
2. The marker wakes the **check Lambda**: missing columns, bad dates, unknown
   tiers. ERROR stops everything downstream (the gate).
3. The check's verdict wakes the **engine Lambda**. It reads the events once
   into a Parquet store (`ingest.py`), then runs the same steps as the laptop:
   flags (activation, churn, expansion, QBR, data missing, growth), journeys,
   team report, backtest, onboarding, the year replayed week by week
   (`history.py`), and the cockpit export. It checks for free whether each AI
   brief is out of date, writes the public site's sandbox pages and Parquet
   tables for Athena. `run.json` is written last, with each step's seconds, so
   whoever reads it sees a finished run.
4. A deploy is one command, `.\deploy.ps1`: the infrastructure test (a FAIL deploys
   nothing), the deploy, the live security check, then a real engine run on the new code,
   with its time and peak memory printed. A run that fails, or passes 70% of its memory or
   time, sends an email.
5. A **daily schedule** reruns the engine only if a run was missed or failed,
   or Slack clicks came in since.
6. **Slack clicks** ("I'll take it", "Log call") go to their own small Lambda
   behind API Gateway and become CS history on the next run.
7. **AI briefs** are written only when the admin asks (`request_briefs.py`).
   Nothing a user clicks, uploads or saves can make a brief run. A visitor's search turns
   into a vector (Titan, a tiny fraction of a cent), throttled, cached, and with a kill
   switch in settings.
8. **Ask AI** has its own API and function behind a sign-in (Cognito, invite only). The
   admin makes each login from a laptop page with its own MFA sign-in; a revoke is refused
   on the very next question. The function holds only the redacted documents, keeps counts,
   never the question or the answer.

## Run it

Windows / PowerShell, from the repo root. The quick way, after the one-time
setup below: `.\run_all.ps1` pulls the latest code and runs everything in
order (`-Regenerate` for fresh data, `-Actions` to post to Slack); the output
goes to `data\last_run.txt`. Step by step:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python generate_events.py   # ~500 accounts, two years of events
python check_inputs.py      # are the inputs complete? what will and won't work
# your own data instead of the fake one: see "Running on your own data" in DATA_CONTRACT.md
python explore.py           # the book of business at a glance
python flags.py             # activation, churn, expansion and QBR flags, plus work queues
python check_flags.py       # test the flags against the generator's answer key
python backtest.py          # did the flags see churn coming? recall, precision, warning time
python journeys.py          # follow-ups based on the last CS touch (unopened emails, no meeting in 30 days)
python team_report.py       # how fast each CSM and pool acts on churn and expansion Act accounts
python onboarding_report.py # does the getting-started email help? welcomed vs. control group
python export_views.py      # the views page: open data/views.html in a browser
node tests/cockpit_test.js  # optional: tests the cockpit in a headless browser (needs Node + Playwright)
node tests/scenarios_test.js # optional: the 23 acceptance scenarios by role, automated
python actions.py           # tasks to Slack: digests, plus cards with buttons for the demo owners
python listener.py          # in a second window: handles the buttons; clicks flow back as events
python qbr.py               # facts pack for each QBR in the next 30 days
python brief.py             # LLM-written QBR brief per pack (Bedrock: run aws login --profile cairnpath first;
                            #   or provider = "anthropic" in settings.toml with ANTHROPIC_API_KEY in .env)
python handover.py          # AI handover brief from support cases, emails and calls (--dry-run: no model;
                            #   rewrites only when the context changed, --force to rewrite anyway)
python tests/handover_test.py # privacy: no real name, email or phone reaches the model; then brief quality
```

To tune the engine, edit `settings.toml` (every threshold and time window,
with a comment on each), then rerun `flags.py` and `check_flags.py`.

In AWS (after `aws login --profile cairnpath`; deploying is in
[infra/README.md](infra/README.md)):

```
python upload.py            # new or changed inputs to the bucket; the check and the engine run by themselves
python request_briefs.py    # the AI handover briefs, only when you ask (changed ones only, within budget)
python security_check.py    # live: 80 questions on what each deployed role can and can't do
python access_report.py     # anything reachable from outside the account (baseline: 0)
python guardduty_report.py  # threat findings and the cost so far
python admin.py             # the admin page on localhost: demo logins for the Ask box, AI spend, briefs
python llm.py --spend       # this month's AI spend by feature, against its budget
python visitors.py          # who looks at the demo site: counts by day and country, no IP or cookie kept
```

## How each tier is handled

[ENGAGEMENT_LOGIC.md](ENGAGEMENT_LOGIC.md) shows the logic as diagrams: who
covers each tier, the Self-service email journey, the Scale shared queue with
its hand-back, Enterprise's QBR-first rule, and what "done" means.

## Running it on your own data

[DATA_CONTRACT.md](DATA_CONTRACT.md) lists the five inputs (events, CRM, CS team,
engagement history, onboarding holdout), their columns, and which flags stop
working when one is missing.

## Security, in one table

Every control is code, and every one has a test. The full list, with what each
leaves open, is in [THREAT_MODEL.md](THREAT_MODEL.md) (27 threats).

| Control | What it stops | Proven by |
| --- | --- | --- |
| One role per job, least privilege | A stolen workload credential doing more than its one job | `security_check.py`: 80 questions to AWS's policy simulator, on what's deployed |
| Data perimeter (bucket policy) | Anyone else in the account, even with `s3:*`, reading or writing the data | `security_check.py` |
| Own KMS key, usable only through S3 | A copied file decrypted outside the bucket's rules | `security_check.py` |
| Public access blocked, HTTPS only, versioned | Exposure, eavesdropping, a bad run you can't undo | `tests/infra_test.py` (87 checks on the template) |
| Slack signature check, rate limit | Forged or replayed clicks, floods | `tests/slack_lambda_test.py` |
| Never trust the page | Bad or forged cockpit decisions; one bad row stopping the pipeline | `tests/cockpit_sync_test.py` |
| Redaction + leak check before the model | People's names, emails or phones reaching the model | `tests/handover_test.py`, `tests/leak_check_test.py` ([PRIVACY.md](PRIVACY.md)) |
| Secrets in `.env` / Parameter Store only; push protection | A key in the code, a log or the public repo | `tests/put_key_test.py`, GitHub push protection |
| Ask AI: invite-only sign-in, a blocked list read on every question, 20 a day each | A stranger or a revoked reviewer asking, or running up the bill | `tests/ask_lambda_test.py`, `tests/admin_lambda_test.py`; revoke tested live (11 Dec 2026) |
| Prompt injection: documents are data, an attempt is reported, links flagged, text only | A ticket that tells the model to say all is well, drop its sources or add a link | `tests/injection_test.py` (a planted ticket; held against the real model, 11 Dec 2026) |
| IAM Access Analyzer, GuardDuty | Something reachable from outside; odd activity in the account | `access_report.py` (baseline: 0), `guardduty_report.py` |

No console access for anyone: everything is deployed with `cdk deploy` and read
back with scripts.

## Cost

| What | Cost | Control |
| --- | --- | --- |
| AWS (Lambdas, S3, API Gateway, Athena, KMS key) | About $2 a month | Cost Anomaly Detection emails when a day's spend jumps (from $5); Athena cancels a query scanning over 1 GB |
| GuardDuty | Kept after its free trial (about 5 Dec 2026) | Only the plans this stack needs; its cost shows in the bill and the anomaly emails |
| AI briefs (Claude API) | About 3 cents per handover brief | A budget per feature checked **before** every call ($2 QBR, $3 handover a month); every call in the AI spend ledger (`python llm.py --spend`, Athena table `ai_spend`); briefs only on the admin's request; a cache that rewrites only when the context changed; a $10 limit on the Anthropic account as the ceiling |
| Ask AI (Claude API) | About 2 cents a question | Invite only, 20 questions a day each, its own budget and ledger; the Anthropic account is prepaid with auto-reload off, so the balance is a hard cap |

AWS's anomaly emails can't see the Anthropic bill, which is why the AI spend has
its own ledger and budgets.

## Design choices

- **SQL computes the facts; the LLM only writes them up.** The model gets a
  facts pack with pseudonymised users, never raw data. Every number in its
  draft is checked against the pack, and anything it can't trace is listed
  as "unverified" for the CSM to check. Real user IDs go back in afterwards,
  outside the model.
- **Every alert explains itself** and comes with an action. Alerts that only
  show a score get ignored.
- **Actions happen once only.** Flags are raised again on every run, so
  `actions.py` checks an action log before doing anything and records what
  it did. A daily run never emails the same customer twice, and facts the
  pipeline creates ("welcome sent") stay out of the CRM.
- **The rules are tested against an answer key.** The generator records
  which behaviour it gave each account; `check_flags.py` checks that every
  flag finds the accounts it should and lists each miss and false alarm.
  It caught a 2-person account flagged as churn risk because one user had a
  quiet week ("-48%"), so a drop now has to be at least one whole user.
- **False alarms are treated as a bug.** Rising errors on their own flagged
  41 healthy accounts, so they now only count alongside a usage signal. A
  straight-line forecast flagged 32 healthy accounts as "heading over the
  cap", so forecasts now only count for accounts already at 80% and
  clearly climbing.
- **It's a CSM cockpit, not an org-wide tool.** Customer messaging triggered
  by usage or plan limits belongs to Product. When a utilisation flag fires,
  the CS job is to investigate and analyse, so churn and expansion never
  email customers; Self-service rows go to a report for pattern analysis.
- **Automation supplements CSMs; it doesn't replace them.** Rules catch the
  long tail across hundreds of accounts. They will always miss edge cases:
  healthy accounts that dip, and churners that look fine until they leave.
  Catching more of those is a constant effort as CS scales, and it's the
  main reason the top tier keeps a named CSM, whose judgement covers what
  the signals miss.
- **AI runs only when a person with the right role asks.** Background
  automation does the free work (flags, reports, "this brief is out of date");
  anything that costs money waits for the admin. The trade-off: briefs can go
  stale, and the cockpit says so.
- **Default deny, for money too.** An AI feature without a budget in
  settings is refused, so a new feature can't be added without a limit.
- **Identity over network.** No VPC or NAT gateway: identity and policies check
  every call, and the NAT alone would cost more than the whole project.
  Accepted, written down, revisitable.


## Honest limits of the demo

The data is generated with clear account "personalities", so good and bad
accounts separate more cleanly than in real life. The flags look more
accurate here than they would on real customer data.

What a real deployment would add: sign-in for the cockpit (SSO) with each login
mapped to an owner, the workloads moved out of the management account, the
model on Amazon Bedrock (the code is ready; the account's quota isn't yet), and
a monthly reconciliation of the AI ledger against the provider's bill.
