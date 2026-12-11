"""
Export everything the four views need to one file: data/views_data.json,
and build the views page from it: data/views.html (cockpit/, joined by cockpit_template.py, with
the data inside, so it opens in any browser, offline).

The views page only draws; every number is computed here, in SQL, with the
same views the reports use (cairnpath_db.py, team_report.py and
onboarding_report.py), so the page and the reports can never disagree.

What goes in:
  accounts        every CRM account: tier, region, owner, ARR, contract and QBR dates,
                  30-day utilisation for each day it can be measured, weekly
                  active users for each of the 13 weeks, and its open flags
                  (activation, churn, expansion, QBR, journeys), churn and
                  expansion with their value (ARR at risk, opportunity)
  touches         every CS touch on the timeline (emails, opens, workshops,
                  meetings), with owner and topic
  onboarding      welcomed vs. control, one row per new account
  time_to_action  one row per churn or expansion Act account with an owner
  team            the CS team (owners, types, managers)
  churn_signals   every churn flag row, with its first call (the overview's sieve)
  renewals        every renewal after the data ends, with its outcome and
                  whether it was flagged (backtest.py's view; empty without outcomes)
  tasks           every task sent to a person (action_status): who has it,
                  its manager, Open/Claimed/Done/Resolved and its age, and
                  whether a manager reassigned it (empty before actions.py runs)
  handovers       finished AI handover briefs (handover.py), per account: the
                  brief with real names back in, its sources, what is unverified,
                  what the model saw (redacted) and when and why it was written.
                  The redaction key (<acc>_key.json) is never exported.
  settings        the few thresholds the page labels with

Real user IDs never leave this script: weekly active users are counts.

Run generate_events.py, flags.py and journeys.py first, then:
    python export_views.py
"""

import csv
import json
import sys
from pathlib import Path

import backtest
import facts
import onboarding_report
import research
import retention
import roles
import slack_loop          # the meeting outcome labels (a plain import, so engine_lambda_test sees it)
import team_report
from settings import SETTINGS, out_sql, output_file
from cairnpath_db import connect

sys.stdout.reconfigure(encoding="utf-8")

DATA = Path(__file__).resolve().parent / "data"


def handovers():
    """Finished handover briefs from data/handover/ (empty until handover.py runs).
    Only a finished answer is shown: a cut-short or unchecked brief stays out."""
    folder, out = DATA / "handover", {}
    stories = Path(__file__).resolve().parent / SETTINGS["handover"]["stories_folder"] / "directory.csv"
    if not stories.exists():
        return out
    with stories.open(encoding="utf-8") as f:
        for entry in csv.DictReader(f):
            acc = entry["account_id"]
            md, check, meta, sent = (folder / f"{acc}{s}" for s in (".md", "_check.json", "_meta.json", "_sent.txt"))
            if not (md.exists() and check.exists() and sent.exists()):
                continue
            checks = json.loads(check.read_text(encoding="utf-8"))
            if checks.get("stop_reason") != "end_turn":
                continue
            m = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
            stale_file = folder / f"{acc}_stale.json"   # handover.py --dry-run: the context moved on since
            stale = json.loads(stale_file.read_text(encoding="utf-8")) if stale_file.exists() else None
            text = md.read_text(encoding="utf-8")
            body, _, tail = text.partition("\n---\n")
            sources = [{"id": i, "title": t} for i, t in
                       ((l.split("**")[1], l.split("**", 2)[2].strip()) for l in tail.splitlines() if l.startswith("- **"))]
            unverified = []
            if checks.get("unknown_citations"):
                unverified.append("Citations to sources that don't exist: " + ", ".join(checks["unknown_citations"]))
            if checks.get("unverified_numbers"):
                unverified.append("Numbers found in no source: " + ", ".join(checks["unverified_numbers"]))
            unverified += [f"No source: {u}" for u in checks.get("uncited_sentences", [])]
            # a version stamp the confirm points at (older briefs: the file's time)
            from datetime import datetime, timezone
            version = m.get("written_at") or datetime.fromtimestamp(md.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
            out[acc] = {"from": entry["handover_from"], "to": entry["handover_to"], "brief": body.strip(),
                        "sources": sources, "unverified": unverified, "sent": sent.read_text(encoding="utf-8"),
                        "version": version, "written_as_of": m.get("written_as_of"), "why": m.get("why", []),
                        "stale": stale["changes"] if stale else []}
    return out


def rows(con, sql):
    """Run a query and return a list of dicts, dates as text."""
    rel = con.sql(sql)
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in zip(rel.columns, r)}
            for r in rel.fetchall()]


class OffBook:
    """Accounts no longer in today's book (they left, or never had a CRM row) are on
    no page, so they travel under a key of their own (ob_1, ...) with only what the
    segment bar needs: tier, region, owner and manager, never their id or name.
    The trends and the retention numbers share one set of keys (history.off_book)."""

    def __init__(self, con, on_book):
        self.on_book, self.key, self.rows = on_book, {}, []
        self.churned = {r[0]: r for r in con.sql("""
            SELECT c.account_id, c.tier, c.region, coalesce(c.csm_owner, c.pool_owner, c.cs_pool) AS owner_id,
                   c.cs_pool AS pool, t.manager
            FROM crm_all c LEFT JOIN cs_team t ON t.owner_id = coalesce(c.csm_owner, c.pool_owner, c.cs_pool)
            WHERE coalesce(c.status, 'active') = 'churned'""").fetchall()}

    def ref(self, a):
        if a in self.on_book:
            return a
        if a not in self.key:
            self.key[a] = f"ob_{len(self.key) + 1}"
            r = self.churned.get(a)
            self.rows.append({"account_id": self.key[a], "why": "left" if r else "not in the CRM",
                              "tier": r[1] if r else None, "region": r[2] if r else None,
                              "owner_id": r[3] if r else None, "pool": r[4] if r else None,
                              "manager": r[5] if r else None})
        return self.key[a]


def history(off):
    """The weekly history (history.py) for the trends: the flags that ask for action
    and the queue (tasks Open or Claimed), one row per week and account. Empty
    without history.py's files."""
    if not output_file("history_flags").exists() or not output_file("history_tasks").exists():
        return {"weeks": [], "off_book": off.rows, "flags": [], "tasks": []}
    with output_file("history_flags").open(encoding="utf-8") as f:
        hf = [r for r in csv.DictReader(f) if r["status"] not in ("Activated", "Activating")]
    with output_file("history_tasks").open(encoding="utf-8") as f:
        ht = list(csv.DictReader(f))
    weeks = sorted({r["week"] for r in hf} | {r["week"] for r in ht})
    wi = {w: i for i, w in enumerate(weeks)}
    for a in sorted({r["account_id"] for r in hf + ht}):
        off.ref(a)                                   # keys in id order, so they don't move between runs
    return {"weeks": weeks, "off_book": off.rows,
            # [week, account, flag, status]
            "flags": [[wi[r["week"]], off.ref(r["account_id"]), r["flag"], r["status"]] for r in hf],
            # [week, account, flag, status, routed_to, action_status, age_days]
            "tasks": [[wi[r["week"]], off.ref(r["account_id"]), r["flag"], r["status"], r["routed_to"],
                       r["action_status"], int(r["age_days"])] for r in ht]}


def retention_export(con, off):
    """GRR and NRR (retention.py's views) for the business case page: this year
    against the year before, the forecast and what a call is worth, with the
    accounts behind each number (in-book ids, or off-book keys)."""
    def one(sql):
        rel = con.sql(sql)
        row = rel.fetchone()
        return {k: (str(v) if hasattr(v, "isoformat") else v) for k, v in zip(rel.columns, row)} if row else {}
    return {
        "year": one("SELECT * FROM retention_year"),
        "prior": one("SELECT * FROM bridge_rates_prior") if con.sql("SELECT count(*) FROM arr_bridge").fetchone()[0] else None,
        "this_bridge": one("SELECT grr, nrr FROM bridge_rates_this"),
        "forecast": one("SELECT * FROM retention_forecast"),
        "calls": rows(con, "SELECT * FROM call_effect ORDER BY grp"),
        "call_value": one("SELECT * FROM call_value"),
        "licence_only": True,     # all ARR here is licence (volume and add-ons); no services in the book
        # the year's cohort, so the page can work out GRR and NRR for any segment:
        # [account, movement (churned/contraction/expansion/flat), ARR at the start, ARR now]
        "cohort": [[off.ref(a), m, s0, s1] for a, m, s0, s1 in con.sql(
            "SELECT account_id, movement, start_arr, end_arr FROM retention_accounts ORDER BY account_id").fetchall()],
        # [account, ARR, renewal date, the data's loss, the owner's, upside, actual loss, actual gain]
        "renewals_ahead": [[a, arr, str(d), dl, ol, up, al, ag] for a, arr, d, dl, ol, up, al, ag in con.sql(
            "SELECT account_id, arr, renewal_date, data_loss, owner_loss, upside, actual_loss, actual_gain "
            "FROM retention_forecast_accounts ORDER BY renewal_date, account_id").fetchall()],
        # [account, group, outcome, ARR before, ARR after]
        "call_accounts": [[off.ref(a), g, o, b, r] for a, g, o, b, r in con.sql(
            "SELECT account_id, grp, outcome, arr_before, renewal_arr FROM call_effect_accounts ORDER BY account_id").fetchall()],
        "call_waiting": [a for (a,) in con.sql("SELECT account_id FROM call_waiting ORDER BY account_id").fetchall()],
    }


con = connect()
team_report.add_views(con)          # time_to_action, meetings_90d
onboarding_report.add_views(con)    # onboarding
backtest.add_views(con)             # backtest (empty without renewal outcomes)
retention.add_views(con)            # GRR, NRR, the forecast, what a call is worth

# The book's facts come from the facts layer (facts.py), the same functions the MCP
# server and the Ask box call, so the cockpit and they can't disagree.
as_of = facts.as_of(con)
util_dates = facts.util_dates(con)
week_ends = facts.week_ends(con)
accounts = facts.accounts(con)
touches = facts.touches(con)

off = OffBook(con, {a["account_id"] for a in accounts})
def slack_cards(con, export):
    """The Slack card each open or claimed task gets (23 Nov 2026, Slack made visible): built by
    slack_loop.card_blocks, the very code actions.py posts with, so the cockpit's preview can't
    drift from Slack. Keyed "account|flag|status"; the reasons are the account's flag row's."""
    accounts = {a["account_id"]: a for a in export["accounts"]}
    names = {t["owner_id"]: t["owner_name"] for t in export["team"]}
    touch = slack_loop.last_touches(con)
    day = con.sql("SELECT as_of_date + 1 FROM as_of").fetchone()[0]
    cards = {}
    for t in export["tasks"]:
        if t["action_status"] not in ("Open", "Claimed"):
            continue
        a = accounts.get(t["account_id"], {})
        row = next((f for f in a.get("flags", []) if f["flag"] == t["flag"] and f["status"] == t["status"]), {})
        task = {**t, "account_name": a.get("account_name"), "reasons": row.get("reasons", "")}
        cards[f"{t['account_id']}|{t['flag']}|{t['status']}"] = slack_loop.card_blocks(
            task, names.get(t["routed_to"], t["routed_to"]), touch.get(t["account_id"]), day)
    return cards


export = {
    "as_of": as_of,
    "util_dates": util_dates,
    "week_ends": week_ends,
    "accounts": accounts,
    "touches": touches,
    # renewal forecasts set in the cockpit (cockpit_sync.py), oldest first: the
    # offline page shows them; the published page reads its own database
    "forecasts": facts.forecasts(con),
    # next steps planned in the cockpit ("action planned"), oldest first
    "next_steps": facts.next_steps(con),
    # the four kinds of work (22 Nov 2026): recommendations declined, aims checked
    "declines": facts.declines(con),
    "outcome_checks": facts.outcome_checks(con),
    "commitments": facts.commitments(con),              # promises to customers, and how they ended
    "onboarding": rows(con, "SELECT * FROM onboarding ORDER BY account_id"),
    "time_to_action": facts.time_to_action(con),
    "team": rows(con, "SELECT * FROM cs_team ORDER BY owner_type, owner_id"),
    # the overview's sieve: every churn signal with who it went to and whether
    # (and how fast) a person acted on it
    "churn_signals": rows(con, f"""
        SELECT f.account_id, c.tier, f.status, f.routed_to, f.reasons,
               t.signal_date, t.call_date, t.days_to_call, t.via
        FROM read_csv('{out_sql('flags_churn')}', all_varchar = true) f
        JOIN crm c USING (account_id)
        LEFT JOIN time_to_action t ON t.account_id = f.account_id AND t.flag = 'churn'
        ORDER BY f.account_id"""),
    # "did it work?": every renewal after the data ends, flagged or not
    "renewals": rows(con, "SELECT * EXCLUDE (account_name) FROM backtest ORDER BY renewal_date, account_id"),
    # the manager's queue: every task sent to a person and what became of it.
    # Its manager is the owner's manager; a manager's own task (an escalation,
    # a hand-back to approve) is theirs; CS ops items go to the account's manager
    "tasks": facts.tasks(con),
    "handovers": handovers(),
    # what the documents say, per account (research.py): redacted documents only (20 Nov 2026)
    "research": research.build(as_of),
    "history": history(off),
    "retention": retention_export(con, off),
    "settings": {"reach_days": SETTINGS["journeys"]["reach_days"], "reach_days_other": SETTINGS["journeys"]["reach_days_other"],
                 "stale_task_days": SETTINGS["cockpit"]["stale_task_days"],
                 "early_days": SETTINGS["team_report"]["early_days"],
                 # the outcome labels a CSM picks in Slack, one list for both (slack_loop.py)
                 "meeting_outcomes": slack_loop.OUTCOMES,
                 "decline_labels": slack_loop.REASONS,
                 "below_median_points": SETTINGS["cockpit"]["below_median_points"],
                 "min_compare": SETTINGS["cockpit"]["min_compare"],
                 "my_week_days": SETTINGS["cockpit"]["my_week_days"],
                 "research_days": SETTINGS["research"]["days"],
                 "research_growth_themes": SETTINGS["research"]["growth_themes"],
                 "work": SETTINGS["work"],
                 "growth": {k: SETTINGS["growth"][k] for k in ("not_a_fit", "pause_days", "qbr_window_days", "addon", "addressed_days")},
                 "signals": SETTINGS["signals"], "operational": SETTINGS["operational"],    # Leadership's Signals band (22 Nov 2026)          # decline reasons, intended outcomes, results (22 Nov 2026)
                 "too_late_days": SETTINGS["backtest"]["too_late_days"], "rule_bars": {k: SETTINGS["backtest"][k] for k in ("min_recall", "min_precision", "max_too_late")},
                 "churn_line": SETTINGS["churn"]["util_below"],
                 "follow_up_days": SETTINGS["follow_ups"]["after_days"],
                 "currency": SETTINGS["money"]["currency"],
                 "data_owner_names": SETTINGS["data_quality"].get("owner_names", {}),   # data engineering, ...
                 "cs_cost_per_head": SETTINGS["money"].get("cs_cost_per_head", 0),
                 "forecast_gap_share": SETTINGS["money"]["forecast_gap_share"],
                 "forecast_due_days": SETTINGS["money"]["forecast_due_days"],      # the forecast spec, step 2
                 "forecast_max_share": SETTINGS["money"]["forecast_max_share"],
                 "open_no_flags_up_to": SETTINGS["cockpit"].get("open_no_flags_up_to", 15)},
}
export["slack_cards"] = slack_cards(con, export)     # the preview of each open task's Slack card


def page_window(export, days):
    """The page shows the last [cockpit] page_days of the series (24 Nov 2026: two years of data
    took the page from 1.5 to 2.4 MB). The engine, Athena and the MCP servers keep everything;
    the page's daily utilisation, its touches and its weekly history start at the cutoff."""
    if not days:
        return export
    from datetime import date, timedelta
    cut = (date.fromisoformat(export["as_of"]) - timedelta(days=int(days) - 1)).isoformat()
    first = next((i for i, d in enumerate(export["util_dates"]) if d >= cut), len(export["util_dates"]))
    export["util_dates"] = export["util_dates"][first:]
    for a in export["accounts"]:
        a["util"] = a["util"][first:]
    export["touches"] = [t for t in export["touches"] if str(t["date"]) >= cut]
    h = export["history"]
    w0 = next((i for i, d in enumerate(h["weeks"]) if str(d) >= cut), len(h["weeks"]))
    h["weeks"] = h["weeks"][w0:]
    h["flags"] = [[r[0] - w0, *r[1:]] for r in h["flags"] if r[0] >= w0]
    h["tasks"] = [[r[0] - w0, *r[1:]] for r in h["tasks"] if r[0] >= w0]
    return export


export = page_window(export, SETTINGS["cockpit"].get("page_days"))

out = DATA / "views_data.json"
data_json = json.dumps(export, separators=(",", ":"))
out.write_text(data_json, encoding="utf-8")

# The page: the template with the data dropped into its <script> tag ("</" is
# escaped so no account name can ever close the tag early)
from cockpit_template import template as cockpit_template   # cockpit/: the page in parts
template = cockpit_template()
page = DATA / "views.html"
page.write_text("<!doctype html>\n<meta charset=\"utf-8\">\n"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
                + template.replace("__VIEWS_DATA__", data_json.replace("</", "<\\/"))
                          .replace("__PAGE_META__", "null").replace("__PAGE_OPTIONS__", ""),
                encoding="utf-8")
# One page per person (ROLES.md): each holds only what their role may see
pages = roles.build(export, template)
print(f"\nViews data as of {as_of}: {len(accounts)} accounts, {len(touches)} touches, "
      f"{len(export['onboarding'])} onboarding rows, {len(export['time_to_action'])} Act accounts, "
      f"{len(export['tasks'])} tasks")
print(f"Saved {out.relative_to(DATA.parent)} ({out.stat().st_size // 1024} KB)")
print(f"Saved {page.relative_to(DATA.parent)}: open it in a browser")
print(f"Saved data/pages/: {len(pages)} pages, one per person; index.html = the leader's (ROLES.md)")
