"""
Shared DuckDB setup for the Cairnpath scripts.

Every script calls connect() to get a connection with the same views:
  events       the daily JSON event files, with the agreed schema declared
  engagement   the CS history: emails, workshops and meetings, same schema
               (event_type 'engagement'; properties.owner_id and .topic)
  crm          the CRM table
  cs_team      named CSMs and regional pools
  as_of        the data's own 'today': the last day we have data for
  utilisation  last-30-day utilisation per CRM account (see the comments)
  monthly_usage  utilisation and active users in each of the three 30-day
                 months, for accounts live for the full 90 days
  daily_util_30d per account and day: utilisation over the 30 days up to
                 that day, rounded like the flags (when did a line get crossed?)
  last_touch     per account: the last CS touch (what and when), the last
                 meeting, and whether the getting-started email was opened
  qbr_schedule   Enterprise accounts with their QBR timing: coming up in the
                 next 30 days, or overdue (live 4+ months, last QBR 120+ days
                 ago or never, nothing booked in the next 30 days)
  qbr_slips      flags handed to a QBR whose date passed with no QBR held
                 (from the action log; empty before the first actions.py run)
  action_status  every task sent to a person: Open, Claimed, Done or Resolved,
                 and its age (from the action log, engagement and the flags)

Keeping this in one place means the schema and the utilisation rule are
defined once, not copied into every script.
"""

import glob
import os

import duckdb

import json
from pathlib import Path

import settings
from settings import OUTPUTS, SETTINGS, input_path, reach_sql


USAGE_EVENT = SETTINGS["utilisation"]["usage_event"]   # what counts as usage (settings.toml)


def _sql_path(p):
    return str(p).replace("\\", "/").replace("'", "''")


def _renames(section):
    """[columns.<section>] in settings: your column names -> the engine's, as a RENAME clause."""
    pairs = SETTINGS.get("columns", {}).get(section, {})
    if not pairs:
        return ""
    return " RENAME (" + ", ".join(f'"{mine}" AS {theirs}' for mine, theirs in pairs.items()) + ")"


# The product events, read with the agreed schema. We spell it out instead of
# letting DuckDB guess: a file that breaks it fails loudly instead of quietly.
def events_from_json():
    return f"""
        SELECT *, "timestamp"::DATE AS event_date
        FROM read_json('{_sql_path(input_path("events_glob"))}', format = 'newline_delimited', columns = {{
            event_id:   'VARCHAR',
            event_name: 'VARCHAR',
            event_type: 'VARCHAR',
            timestamp:  'TIMESTAMP',
            account_id: 'VARCHAR',
            user_id:    'VARCHAR',
            properties: 'STRUCT(event_count BIGINT, invited_user VARCHAR, error_code VARCHAR, viewers INTEGER)',
            context:    'STRUCT(sdk_version VARCHAR, source VARCHAR)'
        }})"""


# The events store (ingest.py, ARCHITECTURE.md fix A): the same rows, read once per
# run into one typed Parquet file, plus the list of input files it was built from.
def store_paths():
    store = settings.OUTPUTS / SETTINGS["data"]["store_folder"]
    return store, store / "events.parquet", store / "events_inputs.json"


def event_files():
    return sorted(glob.glob(str(input_path("events_glob"))))


def inputs_fingerprint(files=None):
    """Each event file's name, size and time changed: any edit, new or missing file shows.
    The schema too (25 Nov 2026: a new property in the schema left a store built before it
    looking fresh, and every step failed on the missing key)."""
    import hashlib
    out = [["schema", hashlib.md5(events_from_json().encode()).hexdigest()[:12], 0]]
    for f in (event_files() if files is None else files):
        st = os.stat(f)
        out.append([Path(f).name, st.st_size, st.st_mtime_ns])
    return out


def store_is_fresh():
    _, parquet, stamp = store_paths()
    if not (parquet.exists() and stamp.exists()):
        return False
    try:
        return json.loads(stamp.read_text(encoding="utf-8")) == inputs_fingerprint()
    except (ValueError, OSError):
        return False


def connect():
    con = duckdb.connect()
    # reach_days(tier): days to reach an Act account's customer, by tier (settings [journeys])
    con.sql(f"CREATE MACRO reach_days(t) AS {reach_sql()}")
    # CS history: your export (if any) plus what the engine itself wrote to
    # data/engagement (emails, Slack clicks, cockpit decisions). The same
    # folder once when you run on the demo data.
    eng = {_sql_path(input_path("engagement_glob")), _sql_path(OUTPUTS / "engagement" / "*.jsonl")}
    eng_globs = [g for g in sorted(eng) if glob.glob(g)]
    eng_list = "[" + ", ".join(f"'{g}'" for g in eng_globs) + "]"
    crm_file, team_file = _sql_path(input_path("crm_file")), _sql_path(input_path("team_file"))

    # Treat the files as tables. The events come from the store when ingest.py built
    # it from these very files; otherwise (a script run on its own, inputs changed
    # since) straight from the JSON: slower, never stale.
    _, parquet, _ = store_paths()
    events_src = (f"SELECT * FROM read_parquet('{_sql_path(parquet)}')" if store_is_fresh()
                  else events_from_json())
    con.sql(f"CREATE VIEW events AS {events_src}")
    # What CS did and how customers responded. Same schema as the product
    # events, but its own properties: who owns the touch and what it was about.
    if eng_globs:
        con.sql(f"""
            CREATE TABLE engagement AS
            SELECT *, "timestamp"::DATE AS event_date
            FROM read_json({eng_list}, format = 'newline_delimited', columns = {{
                event_id:   'VARCHAR',
                event_name: 'VARCHAR',
                event_type: 'VARCHAR',
                timestamp:  'TIMESTAMP',
                account_id: 'VARCHAR',
                user_id:    'VARCHAR',
                -- status and manager: a manager's decision in the cockpit (cockpit_sync.py);
                -- amount: a renewal forecast's value (forecast_set); due: a next step's
                -- date (next_step_set); both from the cockpit; intended: what a next step
                -- should achieve, or the aim an outcome check is about ([work], 22 Nov 2026);
                -- confidence: how sure a renewal forecast is ([work] forecast_confidence, 11 Dec 2026)
                properties: 'STRUCT(owner_id VARCHAR, topic VARCHAR, outcome VARCHAR, note VARCHAR, slack_user VARCHAR, status VARCHAR, manager VARCHAR, amount DOUBLE, due VARCHAR, intended VARCHAR, confidence VARCHAR)',
                context:    'STRUCT(source VARCHAR)'
            }})
        """)
    else:
        # no CS history yet (a company's first run): an empty table with the same
        # columns, so flags still run; journeys and time to action stay empty
        con.sql("""
            CREATE TABLE engagement AS
            SELECT NULL::VARCHAR AS event_id, NULL::VARCHAR AS event_name, NULL::VARCHAR AS event_type,
                   NULL::TIMESTAMP AS "timestamp", NULL::VARCHAR AS account_id, NULL::VARCHAR AS user_id,
                   NULL::STRUCT(owner_id VARCHAR, topic VARCHAR, outcome VARCHAR, note VARCHAR, slack_user VARCHAR, status VARCHAR, manager VARCHAR, amount DOUBLE, due VARCHAR, intended VARCHAR, confidence VARCHAR) AS properties,
                   NULL::STRUCT(source VARCHAR) AS context, NULL::DATE AS event_date
            WHERE false
        """)
    # The CRM, with your tier names mapped to the engine's three coverage models
    # (settings.toml [tiers]) and your commitment column read as
    # contracted_events ([utilisation]). Your own tier name stays in crm_tier.
    # Everything downstream speaks the engine's names, so a new team edits
    # settings.toml, not the SQL.
    t, u, money = SETTINGS["tiers"], SETTINGS["utilisation"], SETTINGS["money"]
    # ARR from the CRM; without that column, an estimate from the list price
    # ([money] in settings.toml), so the value views still work
    crm_raw = f"SELECT *{_renames('crm')} FROM read_csv_auto('{crm_file}')"   # your column names -> the engine's
    crm_cols = {r[0] for r in con.sql(f"DESCRIBE {crm_raw}").fetchall()}
    price = "CASE tier " + " ".join(f"WHEN '{t[k]}' THEN {money['price_per_1k'][n]}" for k, n in
                                     (("tech_touch", "Self-service"), ("pooled", "Scale"), ("named_csm", "Enterprise"))) + " END"
    arr = (f"try_cast({money['arr_column']} AS DOUBLE)" if money["arr_column"] in crm_cols
           else f"round({u['contract_column']} / 1000.0 * {price}, -2)")
    arr_exclude = f", {money['arr_column']}" if money["arr_column"] in crm_cols else ""
    con.sql(f"""
        CREATE TABLE crm_all AS
        WITH raw AS ({crm_raw})
        -- dates and numbers read with try_cast: one cell typed '26/06/2027' or '300,000,000'
        -- turns the whole column into text, and every renewal sum after it would fail. The bad
        -- cell becomes empty, and flags.py's data_gaps says so (24 Nov 2026)
        SELECT * EXCLUDE (tier, {u['contract_column']}{arr_exclude})
                 REPLACE (try_cast(contract_start AS DATE) AS contract_start,
                          try_cast(renewal_date AS DATE) AS renewal_date),
               {arr}                                 AS arr,
               {'false' if money['arr_column'] in crm_cols else 'true'} AS arr_estimated,
               CASE tier WHEN '{t['tech_touch']}' THEN 'Self-service'
                         WHEN '{t['pooled']}'     THEN 'Scale'
                         WHEN '{t['named_csm']}'  THEN 'Enterprise'
                         ELSE tier END              AS tier,
               tier                                 AS crm_tier,
               try_cast({u['contract_column']} AS BIGINT) AS contracted_events
               {'' if 'pool_owner' in crm_cols else ', NULL::VARCHAR AS pool_owner'}  -- optional: a Scale account's named owner
               {'' if 'status' in crm_cols else ", 'active' AS status"}  -- optional: churned = left at its renewal
               -- optional, for the trends (history.py): when the account first signed, and
               -- when its CSM took it. Missing = the current term's start / always had one.
               {'' if 'customer_since' in crm_cols else ', NULL::DATE AS customer_since'}
               {'' if 'csm_since' in crm_cols else ', NULL::DATE AS csm_since'}
        FROM raw
    """)
    # The small inputs (the CRM, the team, the CS history, renewals, the ARR bridge) are read
    # once into tables (28 Nov 2026): as views, every mention in the stack of views re-read the
    # file and held a ~30 MB read buffer until the statement ended, and with the growth views
    # creating account_value needed more than the engine Lambda's 2 GB (it failed there).
    # crm = today's book (what the flags and the cockpit work on); crm_all keeps the
    # accounts that churned too, so their old events aren't mistaken for a handoff gap
    con.sql("CREATE VIEW crm AS SELECT * FROM crm_all WHERE coalesce(status, 'active') <> 'churned'")
    # the pool column is optional (a pool member's pool); without it, no members
    team_raw = f"SELECT *{_renames('team')} FROM read_csv_auto('{team_file}')"
    team_cols = {r[0] for r in con.sql(f"DESCRIBE {team_raw}").fetchall()}
    con.sql(f"CREATE TABLE cs_team AS SELECT *{'' if 'pool' in team_cols else ', NULL::VARCHAR AS pool'} FROM ({team_raw})")

    # Closed renewals with the ARR before and after (optional), and the year before
    # the data as finance's quarterly ARR bridge (optional): retention.py's inputs.
    # Missing = empty views with the same columns.
    hist_file, bridge_file = input_path("renewal_history_file"), input_path("arr_bridge_file")
    if hist_file.exists():
        con.sql(f"""CREATE TABLE renewal_history AS
                   SELECT account_id, renewal_date::DATE AS renewal_date, outcome,
                          renewal_arr::DOUBLE AS renewal_arr, arr_before::DOUBLE AS arr_before
                   FROM read_csv('{_sql_path(hist_file)}', all_varchar = true)""")
    else:
        con.sql("""CREATE VIEW renewal_history AS SELECT NULL::VARCHAR AS account_id, NULL::DATE AS renewal_date,
                   NULL::VARCHAR AS outcome, NULL::DOUBLE AS renewal_arr, NULL::DOUBLE AS arr_before WHERE false""")
    # The contract volume in force on any day (24 Nov 2026, two years of data). The CRM holds
    # only today's term, so an account that expanded in January looked, in every week before
    # it, as if it used a fraction of a contract it hadn't bought yet: history.py showed Yarrow
    # Studio as Shelfware for all of 2025. A closed renewal's ARR before and after gives the
    # term before it: volume x arr_before / today's ARR (list price per event, so ARR moves
    # with the volume). Terms run [valid_from, valid_to); with no renewal history, one term.
    con.sql("""
        CREATE VIEW contract_terms AS
        WITH r AS (
            SELECT h.account_id, h.renewal_date, h.arr_before,
                   lag(h.renewal_date) OVER (PARTITION BY h.account_id ORDER BY h.renewal_date) AS prev
            FROM renewal_history h
            WHERE h.arr_before > 0
        )
        SELECT r.account_id, coalesce(r.prev, DATE '1900-01-01') AS valid_from, r.renewal_date AS valid_to,
               CASE WHEN c.arr > 0 THEN round(c.contracted_events * r.arr_before / c.arr)
                    ELSE c.contracted_events END AS contracted_events
        FROM r JOIN crm_all c USING (account_id)
        UNION ALL
        SELECT c.account_id,
               coalesce((SELECT max(h.renewal_date) FROM renewal_history h
                         WHERE h.account_id = c.account_id AND h.arr_before > 0), DATE '1900-01-01'),
               DATE '9999-12-31', c.contracted_events
        FROM crm_all c
    """)
    # The owner's (or manager's) latest forecast for each account's coming renewal, one row each
    # (11 Dec 2026). Only forecasts made in the current term count: one made before the last
    # renewal was about that renewal. One struct per row, so the call and its amount always come
    # from the same forecast (two arg_max calls skipped a NULL amount and paired a later "renew"
    # with an older downsize).
    con.sql("""
        CREATE VIEW forecast_latest AS
        SELECT account_id, f.call, f.amount, f.confidence, f.decided_at, f.by
        FROM (SELECT e.account_id,
                     arg_max({'call': e.properties.status, 'amount': e.properties.amount,
                              'confidence': e.properties.confidence, 'decided_at': e."timestamp",
                              'by': e.properties.owner_id}, e."timestamp") AS f
              FROM engagement e JOIN crm_all c USING (account_id)
              WHERE e.event_name = 'forecast_set' AND e.event_date >= c.contract_start
              GROUP BY e.account_id)
    """)
    # What a forecast expects to lose at renewal: today's ARR less the amount (since 11 Dec 2026
    # every forecast has one); before that, a churn had no amount (all of it) and a renew none.
    con.sql("""CREATE MACRO forecast_loss(arr, call, amount) AS
               coalesce(greatest(0, arr - amount), CASE call WHEN 'churn' THEN arr ELSE 0 END)""")

    cols = "period_start, period_end, starting_arr, new_logo_arr, expansion_arr, contraction_arr, churned_arr, ending_arr"
    if bridge_file.exists():
        con.sql(f"""CREATE TABLE arr_bridge AS
                   SELECT period_start::DATE AS period_start, period_end::DATE AS period_end,
                          {', '.join(f'{c}::DOUBLE AS {c}' for c in cols.split(', ')[2:])}
                   FROM read_csv('{_sql_path(bridge_file)}', all_varchar = true)""")
    else:
        con.sql("CREATE VIEW arr_bridge AS SELECT NULL::DATE AS period_start, NULL::DATE AS period_end, "
                + ", ".join(f"NULL::DOUBLE AS {c}" for c in cols.split(", ")[2:]) + " WHERE false")

    # Utilisation per account, kept as a view so later queries (and the flags)
    # can reuse it instead of copying the logic.
    con.sql(f"""
        CREATE VIEW utilisation AS
        WITH as_of AS (
            -- the data's own 'today': the last day we have data for
            SELECT max(event_date) AS as_of_date FROM events
        ),
        first_seen AS (
            -- go-live date = the first day we saw anything from the account
            SELECT account_id, min(event_date) AS go_live_date
            FROM events
            GROUP BY account_id
        ),
        last_30 AS (
            -- total volume the account sent in the last 30 days
            SELECT account_id, sum(properties.event_count) AS events_30d
            FROM events, as_of
            WHERE event_name = '{USAGE_EVENT}'
              AND event_date > as_of_date - 30
            GROUP BY account_id
        )
        SELECT c.account_id,
               c.tier,
               c.region,
               f.go_live_date,
               -- days live in the window: 30 at most, fewer for new accounts.
               -- Quiet days after go-live still count, so a customer who
               -- goes silent shows a drop instead of hiding it.
               -- Accounts that never went live get no value (least() would
               -- otherwise ignore the empty go-live date and return 30).
               CASE WHEN f.go_live_date IS NOT NULL
                    THEN least(30, a.as_of_date - f.go_live_date + 1)
               END AS days_measured,
               round(l.events_30d * 365
                     / least(30, a.as_of_date - f.go_live_date + 1)
                     / t.contracted_events * 100) AS utilisation_pct
        FROM crm c
        CROSS JOIN as_of a
        -- the term in force today (a join: the per-row macro made history.py 2.4x slower)
        LEFT JOIN contract_terms t ON t.account_id = c.account_id
                                  AND a.as_of_date >= t.valid_from AND a.as_of_date < t.valid_to
        LEFT JOIN first_seen f ON f.account_id = c.account_id
        LEFT JOIN last_30 l    ON l.account_id = c.account_id
    """)
    con.sql("CREATE VIEW as_of AS SELECT max(event_date) AS as_of_date FROM events")

    # Month by month, for accounts live for the whole 90-day window.
    # m1 = 90 to 61 days ago, m2 = 60 to 31 days ago, m3 = the last 30 days.
    # Used by the churn and expansion flags, so both read the same numbers.
    con.sql(f"""
        CREATE VIEW monthly_usage AS
        WITH live AS (
            SELECT c.account_id, c.contracted_events, a.as_of_date
            FROM crm c
            CROSS JOIN as_of a
            JOIN (SELECT account_id, min(event_date) AS go_live_date
                  FROM events GROUP BY account_id) f ON f.account_id = c.account_id
            WHERE f.go_live_date <= a.as_of_date - 89
        ),
        sums AS (
            SELECT l.account_id, l.contracted_events,
                   -- month 1 has a start too: with more than 90 days of data, "older than
                   -- 60 days" was the whole history, not one month (found 12 Nov 2026)
                   sum(e.properties.event_count / t.contracted_events) FILTER (WHERE e.event_name = '{USAGE_EVENT}'
                       AND e.event_date > l.as_of_date - 90 AND e.event_date <= l.as_of_date - 60) AS share_m1,
                   sum(e.properties.event_count / t.contracted_events) FILTER (WHERE e.event_name = '{USAGE_EVENT}'
                       AND e.event_date > l.as_of_date - 60 AND e.event_date <= l.as_of_date - 30) AS share_m2,
                   sum(e.properties.event_count / t.contracted_events) FILTER (WHERE e.event_name = '{USAGE_EVENT}'
                       AND e.event_date > l.as_of_date - 30) AS share_m3,
                   count(DISTINCT e.user_id) FILTER (WHERE e.event_date > l.as_of_date - 90
                                                       AND e.event_date <= l.as_of_date - 60) AS users_m1,
                   count(DISTINCT e.user_id) FILTER (WHERE e.event_date > l.as_of_date - 30) AS users_m3
            FROM live l
            JOIN events e ON e.account_id = l.account_id
                         AND e.event_date > l.as_of_date - 90   -- every sum below is in the last 90 days
            -- each day's volume as a share of the contract in force that day (contract_terms):
            -- a renewal that changed the volume isn't a fall or a jump in usage
            LEFT JOIN contract_terms t ON t.account_id = e.account_id
                                      AND e.event_date >= t.valid_from AND e.event_date < t.valid_to
            GROUP BY l.account_id, l.contracted_events
        )
        SELECT account_id,
               round(share_m1 * 365 / 30 * 100) AS util_m1,
               round(share_m2 * 365 / 30 * 100) AS util_m2,
               round(share_m3 * 365 / 30 * 100) AS util_m3,
               users_m1,
               users_m3
        FROM sums
    """)

    # Active users this week vs. the average week of the last 13 (the churn flag's breadth
    # signal). The 13 weeks have a start: with a longer export, all of it divided by 13
    # made every account look like it had lost most of its users (found 12 Nov 2026,
    # tests/long_history_test.py).
    con.sql("""
        CREATE VIEW weekly_users AS
        SELECT e.account_id,
               count(DISTINCT e.user_id) FILTER (WHERE e.event_date > a.as_of_date - 7) AS wau_now,
               count(DISTINCT e.user_id || '|' || CAST((a.as_of_date - e.event_date) // 7 AS VARCHAR)) / 13.0 AS wau_avg
        FROM events e CROSS JOIN as_of a
        WHERE e.user_id IS NOT NULL AND e.event_date > a.as_of_date - 91
        GROUP BY e.account_id
    """)

    # QBR timing comes from settings.toml
    up, overdue = SETTINGS["qbr"]["coming_up_days"], SETTINGS["qbr"]["overdue_after_days"]
    con.sql(f"""
        CREATE VIEW qbr_schedule AS
        SELECT c.account_id, c.account_name, c.tier, c.region, c.csm_owner,
               c.contract_start, c.last_qbr_date, c.next_qbr_date,
               a.as_of_date - c.last_qbr_date  AS days_since_last_qbr,
               c.next_qbr_date - a.as_of_date  AS days_to_next_qbr,
               c.next_qbr_date > a.as_of_date AND c.next_qbr_date <= a.as_of_date + {up} AS qbr_coming_up,
               a.as_of_date - c.contract_start >= {overdue}
                   AND (c.last_qbr_date IS NULL OR a.as_of_date - c.last_qbr_date > {overdue})
                   AND NOT coalesce(c.next_qbr_date > a.as_of_date
                                    AND c.next_qbr_date <= a.as_of_date + {up}, false) AS qbr_overdue
        FROM crm c
        CROSS JOIN as_of a
        WHERE c.tier = 'Enterprise'
    """)

    # 30-day utilisation on every day, measured the way the flags measure it
    # (rounded, full 30 days only), so reports and journeys can find the day
    # an account first crossed a flag's line.
    con.sql(f"""
        CREATE VIEW daily_util_30d AS
        WITH daily AS (
            SELECT account_id, event_date, properties.event_count AS vol
            FROM events
            WHERE event_name = '{USAGE_EVENT}'
        ),
        rolling AS (
            SELECT account_id, event_date,
                   sum(vol) OVER w   AS vol_30d,
                   count(*) OVER w   AS days_in_window
            FROM daily
            WINDOW w AS (PARTITION BY account_id ORDER BY event_date
                         ROWS BETWEEN 29 PRECEDING AND CURRENT ROW)
        )
        SELECT r.account_id, r.event_date,
               round(r.vol_30d * 365.0 / 30 / t.contracted_events * 100) AS util
        FROM rolling r
        JOIN crm c USING (account_id)
        -- the contract in force that day (contract_terms), not today's
        JOIN contract_terms t ON t.account_id = r.account_id
                             AND r.event_date >= t.valid_from AND r.event_date < t.valid_to
        WHERE r.days_in_window = 30          -- a full 30 days, or it isn't comparable
          AND t.contracted_events > 0        -- no contract volume, no utilisation (flags.py's data_gaps says so)
    """)

    # The last touch per account, for journeys ("no meeting in 30 days") and
    # for context on every task ("last touch: QBR on 12 Sep"). Customer-facing
    # touches only: a task claimed, reassigned or a forecast is internal work.
    con.sql("""
        CREATE VIEW last_touch AS
        SELECT account_id,
               max(event_date)                                  AS last_touch_date,
               arg_max(replace(properties.topic, '_', ' ') || ' ('
                       || replace(event_name, '_', ' ') || ')', "timestamp") AS last_touch,
               max(event_date) FILTER (WHERE event_name = 'meeting_held') AS last_meeting_date,
               min(event_date) FILTER (WHERE event_name = 'email_sent'
                                         AND properties.topic = 'getting_started') AS getting_started_sent,
               count(*) FILTER (WHERE event_name = 'email_opened'
                                  AND properties.topic = 'getting_started') > 0  AS getting_started_opened
        FROM engagement
        WHERE event_name IN ('email_sent', 'email_opened', 'workshop_attended', 'meeting_held')
        GROUP BY account_id
    """)

    # QBR slips: flags handed to a QBR ("covered by the QBR on <date>" in the
    # action log) whose date has passed with no QBR held since. A QBR that keeps
    # moving must not hide a flag for ever: actions.py raises these as normal
    # tasks (never folded into a QBR again) and journeys.py escalates them.
    # The action log as a view (line = the log's own order), so every view below
    # reads it the same way and history.py can replay it as of an earlier day.
    if settings.output_file("action_log").exists():
        con.sql(f"""CREATE VIEW action_log AS
                   SELECT *, row_number() OVER () AS line
                   FROM read_csv('{settings.out_sql("action_log")}', all_varchar = true)""")
    if settings.output_file("action_log").exists():
        con.sql("""
            CREATE VIEW qbr_slips AS
            WITH covered AS (
                SELECT account_id, flag, status, logged_on::DATE AS logged_on,
                       regexp_extract(outcome, '(\\d{4}-\\d{2}-\\d{2})$', 1)::DATE AS promised_qbr
                FROM action_log
                WHERE channel = 'qbr'
            )
            SELECT c.*
            FROM covered c, as_of a
            WHERE c.promised_qbr <= a.as_of_date      -- its day has come and gone
              AND NOT EXISTS (SELECT 1 FROM engagement e
                              WHERE e.account_id = c.account_id AND e.event_name = 'meeting_held'
                                AND e.properties.topic = 'qbr' AND e.event_date >= c.logged_on)
        """)
    else:   # no actions yet, so nothing can have slipped
        con.sql("""CREATE VIEW qbr_slips AS
                   SELECT NULL::VARCHAR AS account_id, NULL::VARCHAR AS flag, NULL::VARCHAR AS status,
                          NULL::DATE AS logged_on, NULL::DATE AS promised_qbr WHERE false""")

    # Action status: the action log says a task was SENT; this says what happened
    # since, worked out from the data (nobody has to tick anything):
    #   Done      the owner met the account about it after the task was sent:
    #             churn -> churn call or QBR, expansion -> growth call or QBR,
    #             QBR -> the QBR, activation and escalations -> any meeting.
    #             A check-in doesn't close a churn task: the problem has to be raised.
    #   Resolved  the flag went away on its own (usage recovered, CRM fixed).
    #             CS ops tasks can only end this way: the CRM record is fixed.
    #             So can data gaps (flag data): the data is fixed.
    #   Claimed   someone took it in Slack ("I'll take it"), nothing since
    #   (a manager can give a task to someone else in the cockpit: routed_to is then
    #    the new owner, assigned_from the old one, assigned_by the manager)
    #   (a manager's "Follow-up not picked up" task is Done once they approve the hand-back)
    #   Open      sent, nothing since
    flag_names = settings.TASK_FLAGS            # settings.toml [work]
    if settings.output_file("action_log").exists() and all(
            settings.output_file("flags_" + f).exists() for f in flag_names):
        # the flags standing today (history.py swaps in the flags as of an earlier day)
        con.sql("CREATE VIEW open_flags AS " + " UNION ALL ".join(
            f"SELECT account_id, '{f}' AS flag, status FROM read_csv('{settings.out_sql('flags_' + f)}', all_varchar = true)"
            for f in flag_names))
        con.sql("""
            CREATE VIEW action_status AS
            WITH tasks AS (
                -- tasks for people (cards and Slack digests); the latest send of each
                SELECT account_id, flag, status,
                       arg_max(routed_to, line)      AS routed_to,
                       arg_min(routed_to, line)      AS first_owner,   -- before any reassignment
                       arg_max(action, line)         AS action,
                       max(logged_on)::DATE          AS sent_on
                -- line: the log's own order, so two sends on one day still have a last one
                FROM action_log
                WHERE channel IN ('card', 'queue')
                  AND account_id IN (SELECT account_id FROM crm)   -- not accounts that left the book
                GROUP BY account_id, flag, status
            ),
            done AS (
                SELECT t.account_id, t.flag, t.status, min(e.event_date) AS done_on
                FROM tasks t
                JOIN engagement e ON e.account_id = t.account_id AND e.event_date >= t.sent_on
                WHERE t.routed_to <> 'cs_ops'
                  -- a data gap closes only when the data is fixed (Resolved); "Risk hidden" is a
                  -- customer conversation, so a meeting does it
                  AND NOT (t.flag = 'data' AND t.status <> 'Risk hidden')
                  AND CASE WHEN t.status = 'Follow-up not picked up'
                               THEN e.event_name = 'handback_approved'
                           WHEN e.event_name <> 'meeting_held' THEN false
                           ELSE CASE t.flag
                          WHEN 'churn'     THEN e.properties.topic IN ('churn_call', 'qbr')
                          WHEN 'expansion' THEN e.properties.topic IN ('growth_call', 'qbr')
                          WHEN 'qbr'       THEN e.properties.topic = 'qbr'
                          ELSE true                         -- activation, escalations
                      END END
                GROUP BY ALL
            ),
            claimed AS (
                SELECT t.account_id, t.flag, t.status, min(e.event_date) AS claimed_on,
                       arg_min(e.properties.slack_user, e."timestamp") AS claimed_by
                FROM tasks t
                JOIN engagement e ON e.account_id = t.account_id AND e.event_date >= t.sent_on
                WHERE e.event_name = 'task_claimed' AND e.properties.topic = t.flag
                GROUP BY ALL
            ),
            assigned AS (
                -- a manager gave the task to someone else in the cockpit: the latest decision wins
                SELECT t.account_id, t.flag, t.status,
                       arg_max(e.properties.owner_id, e."timestamp") AS assigned_to,
                       arg_max(e.properties.manager, e."timestamp")  AS assigned_by
                FROM tasks t
                JOIN engagement e ON e.account_id = t.account_id AND e.event_date >= t.sent_on
                WHERE e.event_name = 'task_assigned' AND e.properties.topic = t.flag
                  AND e.properties.status = t.status
                GROUP BY ALL
            )
            SELECT t.account_id, t.flag, t.status,
                   coalesce(g.assigned_to, t.routed_to) AS routed_to,   -- who has it now
                   t.action, t.sent_on,
                   CASE WHEN d.done_on IS NOT NULL      THEN 'Done'
                        WHEN o.account_id IS NULL       THEN 'Resolved'
                        WHEN c.claimed_on IS NOT NULL   THEN 'Claimed'
                        ELSE 'Open' END                 AS action_status,
                   d.done_on, c.claimed_by,
                   a.as_of_date + 1 - t.sent_on         AS age_days,  -- days since it was sent
                   g.assigned_by,                                     -- the manager, if reassigned
                   CASE WHEN g.assigned_to IS NOT NULL AND g.assigned_to <> t.first_owner
                        THEN t.first_owner END          AS assigned_from
            FROM tasks t
            CROSS JOIN as_of a
            LEFT JOIN done d     USING (account_id, flag, status)
            LEFT JOIN claimed c  USING (account_id, flag, status)
            LEFT JOIN assigned g USING (account_id, flag, status)
            -- a follow-up ("Shelfware (follow-up)") is resolved when its original flag is gone
            LEFT JOIN (SELECT DISTINCT * FROM open_flags) o
                   ON o.account_id = t.account_id AND o.flag = t.flag
                  AND o.status = regexp_replace(t.status, ' \\(follow-up.*\\)$', '')
        """)
    else:   # actions.py hasn't run yet: no tasks
        con.sql("""CREATE VIEW action_status AS
                   SELECT NULL::VARCHAR AS account_id, NULL::VARCHAR AS flag, NULL::VARCHAR AS status,
                          NULL::VARCHAR AS routed_to, NULL::VARCHAR AS action, NULL::DATE AS sent_on, NULL::VARCHAR AS action_status,
                          NULL::DATE AS done_on, NULL::VARCHAR AS claimed_by, NULL::INTEGER AS age_days,
                          NULL::VARCHAR AS assigned_by, NULL::VARCHAR AS assigned_from
                   WHERE false""")
    return con
