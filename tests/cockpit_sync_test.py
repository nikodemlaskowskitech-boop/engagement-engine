"""
cockpit_sync.py test: is every decision from the cockpit checked again on our
side, and does a bad one get skipped instead of stopping the run?

    python tests/cockpit_sync_test.py

No DuckDB needed: the checks run on a small made-up CRM and CS team. The
cockpit's forms check what people type, but anyone with edit access can write
to the page's database directly, so nothing the page sends is trusted.
Exit 1 on any FAIL.
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cockpit_sync as cs   # noqa: E402

failed = 0


def check(ok, name, detail=""):
    global failed
    failed += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ->  {detail}" if not ok and detail else ""))


ACCOUNTS = {"acc_024": {"arr": 234400.0, "owners": {"csm_mia"}},                 # Enterprise: Mia
            "acc_100": {"arr": 50000.0, "owners": {"pool_dach", "mem_priya"}},   # Scale: DACH pool, Priya
            "acc_300": {"arr": 5000.0, "owners": set()}}                         # Self-service: nobody
TEAM = {"csm_mia": "mgr_sophie", "csm_tom": "mgr_james", "pool_dach": "mgr_sophie",
        "mem_priya": "mgr_sophie", "mgr_sophie": "", "mgr_james": ""}
AS_OF, RUN = "2026-10-18", "2026-10-19"
AT = "2026-10-30T13:49:35.179Z"

# the three real decisions from the laptop's cockpit (as saved by the page)
REAL = [
    {"kind": "forecast", "account_id": "acc_024", "amount": 100000, "as_of": AS_OF, "by": "csm_mia", "call": "downsize",
     "data_at_risk": 234400, "decided_at": AT, "reason": "Client quote a lower utilization than forecasted", "role": "owner"},
    {"kind": "next_step", "account_id": "acc_024", "as_of": AS_OF, "by": "csm_mia", "decided_at": "2026-10-30T14:20:44.461Z",
     "due": "2026-10-31", "note": "Covering the latest utilisation numbers", "role": "owner", "type": "call"},
    {"kind": "assign", "account_id": "acc_100", "flag": "churn", "status": "Act", "from_owner": "pool_dach",
     "to_owner": "mem_priya", "manager": "mgr_sophie", "as_of": AS_OF, "decided_at": AT},
]


def run(decisions):
    return cs.build(decisions, AS_OF, RUN, ACCOUNTS, TEAM)


print("\ncockpit_sync.py: real decisions still go through")
events, skipped, stale = run(REAL)
check(len(events) == 3 and not skipped, "the page's own decisions all pass", skipped)
check({e["event_name"] for e in events} == {"forecast_set", "next_step_set", "task_assigned"},
      "and become the same events as before")

print("\nNever trust the page: each of these is skipped, with the reason")
bad = {
    "an account that doesn't exist": {**REAL[0], "account_id": "acc_999"},
    "a forecast that isn't renew, downsize or churn": {**REAL[0], "call": "maybe"},
    "an amount written as text": {**REAL[0], "amount": "lots"},
    "a downsize bigger than the ARR": {**REAL[0], "amount": 999999999},
    "a negative downsize": {**REAL[0], "amount": -5},
    "an amount on a 'renew'": {**REAL[0], "call": "renew", "amount": 1},
    "a forecast with no reason": {**REAL[0], "reason": "   "},
    "a forecast as an owner on someone else's account": {**REAL[0], "by": "csm_tom"},
    "a forecast as the wrong manager": {**REAL[0], "by": "mgr_james", "role": "manager"},
    "a role the page never sends": {**REAL[0], "role": "admin"},
    "a forecast on a Self-service account (no owner)": {**REAL[0], "account_id": "acc_300", "amount": 100},
    "a next step type the page doesn't have": {**REAL[1], "type": "dinner"},
    "a due date that isn't a date": {**REAL[1], "due": "next Tuesday"},
    "an impossible date": {**REAL[1], "due": "2026-02-30"},
    "a reassignment to someone not in the team": {**REAL[2], "to_owner": "evil_bob"},
    "a reassignment by someone who isn't a manager": {**REAL[2], "manager": "csm_tom"},
    "a missing decided_at": {k: v for k, v in REAL[1].items() if k != "decided_at"},
    "an unknown kind": {**REAL[0], "kind": "delete_everything"},
    "not even a decision": "DROP TABLE accounts;",
    # found by the independent audit, 6 Nov 2026
    "a kind that's a list": {**REAL[0], "kind": ["forecast"]},
    "an account that's a dict": {**REAL[0], "account_id": {}},
    "a role that's a list": {**REAL[0], "role": []},
    "a 'by' that's a list": {**REAL[0], "by": ["csm_mia"]},
    "an impossible time": {**REAL[1], "decided_at": "2026-13-45T99:99:99Z"},
    "a reassignment by another team's manager": {**REAL[2], "manager": "mgr_james"},
    "a reassignment on a flag that doesn't exist": {**REAL[2], "flag": "anything"},
}
for name, d in bad.items():
    try:
        events, skipped, _ = run([d])
        check(not events and len(skipped) == 1, f"skipped: {name}", (events, skipped))
    except Exception as e:                       # the old script crashed here, stopping run_all
        check(False, f"skipped: {name}", f"crashed: {e!r}")

events, skipped, _ = run([REAL[0], bad["an amount written as text"], REAL[1]])
check(len(events) == 2 and len(skipped) == 1, "one bad decision doesn't take the good ones with it")
check(run({"not": "a list"})[1] == [("the file", "isn't a list of decisions")], "a file that isn't a list: said, no crash")

print("\nFree text is cleaned, never trusted")
long_note = {**REAL[1], "note": "x" * 5000 + "\x00\x07<script>alert(1)</script>"}
note = run([long_note])[0][0]["properties"]["note"]
check(len(note) == cs.MAX_TEXT and "\x00" not in note and "\x07" not in note,
      f"notes cut to {cs.MAX_TEXT} characters ([cockpit] max_text), control characters removed")
nul = run([{**REAL[0], "reason": "Budget cut\x00 confirmed"}])[0][0]["properties"]["note"]
check(nul == "Budget cut confirmed", "a control character inside the text is dropped", nul)
html = run([{**REAL[1], "note": "<img src=x onerror=alert(1)>"}])[0][0]["properties"]["note"]
check(html == "<img src=x onerror=alert(1)>",
      "markup is kept as plain text (the page escapes it when it shows it: stored as typed, shown safely)")

print("\nThe rest behaves as before")
events, _, stale = run([{**REAL[2], "as_of": "2026-09-01"}])
check(not events and stale == 1, "a reassignment on older data is skipped as stale, not as invalid")
confirm = {"kind": "handover_confirm", "account_id": "acc_024", "by": "csm_mia", "role": "owner", "decided_at": AT}
check(run([confirm]) == ([], [], 0), "a handover confirmation by the owner (the page's own) is neither applied nor flagged")
check(not run([{**confirm, "by": "csm_tom"}])[0] and len(run([{**confirm, "by": "csm_tom"}])[1]) == 1,
      "a confirmation by someone else (written straight to the database) is listed as refused (review 6 Nov 2026)")
check(len(run([{**confirm, "by": "mgr_james", "role": "manager"}])[1]) == 1, "...and so is one by another team's manager")
twice = json.dumps(run(REAL)[0]) == json.dumps(run(REAL)[0])
check(twice, "the same decisions always give the same events (a re-run doubles nothing)")

print("\nThe rights come from settings.toml [roles] (ROLES.md), not from the script")
real = cs.SETTINGS["roles"]
cs.SETTINGS["roles"] = {**real, "csm": {**real["csm"], "edit": {k: v for k, v in real["csm"]["edit"].items() if k != "forecast"}}}
check(not run([REAL[0]])[0], "take forecasts away from CSMs in [roles]: Mia's forecast is refused")
check(len(run([REAL[1]])[0]) == 1, "...and her next step still goes through")
cs.SETTINGS["roles"] = {**real, "manager": {**real["manager"], "edit": {}}}
check(not run([REAL[2]])[0], "managers with no edit rights: a reassignment is refused")
cs.SETTINGS["roles"] = {**real, "csm": {**real["csm"], "edit": {**real["csm"]["edit"], "forecast": "team"}}}
lukas = {**REAL[0], "by": "csm_lukas"}
team2 = {**TEAM, "csm_lukas": "mgr_sophie"}
check(len(cs.build([lukas], AS_OF, RUN, ACCOUNTS, team2)[0]) == 1, "forecast = \"team\": a teammate may forecast Mia's account")
check(not cs.build([{**REAL[0], "by": "csm_tom"}], AS_OF, RUN, ACCOUNTS, TEAM)[0], "...but not someone from another team")
cs.SETTINGS["roles"] = real
check(not cs.build([{**REAL[0], "by": "mem_priya"}], AS_OF, RUN, ACCOUNTS, TEAM, {"mem_priya": "member"})[0],
      "a pool member's rights come from [roles.member]: not their account, refused")

print("\nThe four kinds of work (22 Nov 2026): declines, aims and outcome checks")
DEC = {"kind": "decline", "account_id": "acc_024", "flag": "churn", "status": "Act", "reason": "handled",
       "by": "csm_mia", "role": "owner", "as_of": AS_OF, "decided_at": AT}
ev = run([DEC])[0]
check(len(ev) == 1 and ev[0]["event_name"] == "recommendation_declined" and ev[0]["properties"]["outcome"] == "handled"
      and ev[0]["properties"]["topic"] == "churn" and ev[0]["properties"]["status"] == "Act",
      "Mia declines the churn Act to-do on her account: one recommendation_declined event with the reason", ev)
check(not run([{**DEC, "reason": "lazy"}])[0], "an unknown reason is refused")
check(not run([{**DEC, "reason": "later"}])[0] and run([{**DEC, "reason": "later", "due": "2026-11-15"}])[0][0]["properties"]["due"] == "2026-11-15",
      "\"not now\" needs a snooze date, and carries it")
check(not run([{**DEC, "reason": "other"}])[0] and len(run([{**DEC, "reason": "other", "note": "Merger pending"}])[0]) == 1,
      "\"other\" needs a note")
check(not run([{**DEC, "by": "csm_tom"}])[0], "someone else's account: refused")
check(len(run([{**DEC, "by": "mgr_sophie", "role": "manager"}])[0]) == 1 and not run([{**DEC, "by": "mgr_james", "role": "manager"}])[0],
      "the team lead may decline on their team's account, another team's lead may not")
check(not run([{**DEC, "flag": "gossip"}])[0], "an unknown flag is refused")
GDEC = {**DEC, "flag": "growth", "status": "Add-on hook", "reason": "not_now"}
check(len(run([GDEC])[0]) == 1 and run([GDEC])[0][0]["properties"]["outcome"] == "not_now",
      "a growth hook takes a \"not a fit\" reason ([growth] not_a_fit, 25 Nov 2026)")
check(not run([{**DEC, "reason": "not_now"}])[0], "...which a churn to-do doesn't")
STEP = {**REAL[1], "intended": "volume"}
ev = run([STEP])[0]
check(len(ev) == 1 and ev[0]["properties"]["intended"] == "volume", "a next step carries what it should achieve", ev)
check(not run([{**STEP, "intended": "world peace"}])[0], "...an unknown aim is refused")
check(run([REAL[1]])[0][0]["properties"]["intended"] is None, "...and a next step with no aim still goes through (it's optional)")
CHK = {"kind": "outcome_check", "account_id": "acc_024", "intended": "volume", "result": "partly", "note": "Agreed 80% of volume",
       "by": "csm_mia", "role": "owner", "as_of": AS_OF, "decided_at": AT}
ev = run([CHK])[0]
check(len(ev) == 1 and ev[0]["event_name"] == "outcome_checked" and ev[0]["properties"]["status"] == "partly"
      and ev[0]["properties"]["intended"] == "volume", "the owner checks the aim: one outcome_checked event", ev)
check(not run([{**CHK, "result": "maybe"}])[0] and not run([{**CHK, "intended": None}])[0], "an unknown result, or no aim: refused")
check(not run([{**CHK, "by": "csm_tom"}])[0], "...and not on someone else's account")

print("\nCommitments (22 Nov 2026): tracked from a document or added, then kept or dropped")
COM = {"kind": "commitment", "account_id": "acc_024", "what": "Hold the price per event if they renew by 31 January",
       "due": "2027-01-31", "source": "call", "doc": "C1", "by": "csm_mia", "role": "owner", "as_of": AS_OF, "decided_at": AT}
ev = run([COM])[0]
check(len(ev) == 1 and ev[0]["event_name"] == "commitment_made" and ev[0]["properties"]["due"] == "2027-01-31"
      and ev[0]["properties"]["status"] == "C1" and ev[0]["properties"]["outcome"] == "call"
      and ev[0]["event_id"] == f"cockpit-commitment-acc_024-{AT}", "a promise tracked from call C1: what, by when, where, and an id the page can name", ev)
check(not run([{**COM, "what": "  "}])[0] and not run([{**COM, "due": "soon"}])[0] and not run([{**COM, "source": "rumour"}])[0]
      and not run([{**COM, "doc": "../etc"}])[0], "no text, no date, an unknown source or a strange document id: refused")
check(not run([{**COM, "by": "csm_tom"}])[0], "...and not on someone else's account")
CLO = {"kind": "commitment_close", "account_id": "acc_024", "key": f"cockpit-commitment-acc_024-{AT}", "result": "kept",
       "by": "csm_mia", "role": "owner", "as_of": AS_OF, "decided_at": "2026-11-02T09:00:00.000Z"}
ev = run([CLO])[0]
check(len(ev) == 1 and ev[0]["event_name"] == "commitment_closed" and ev[0]["properties"]["topic"] == CLO["key"]
      and ev[0]["properties"]["status"] == "kept", "closing it: commitment_closed, naming the commitment, kept", ev)
check(not run([{**CLO, "result": "forgotten"}])[0] and not run([{**CLO, "key": "a b; drop"}])[0], "an unknown result or a malformed id: refused")

print("\nThe forecast form since 11 Dec 2026: an amount, how sure, why; the outcome follows from the amount")
NEW = {"kind": "forecast", "account_id": "acc_024", "amount": 234400, "confidence": "probable", "call": "churn",
       "reason": "Sponsor confirmed", "by": "csm_mia", "role": "owner", "as_of": AS_OF, "decided_at": AT}
ev = run([NEW])[0]
check(len(ev) == 1 and ev[0]["properties"]["status"] == "renew" and ev[0]["properties"]["confidence"] == "probable"
      and ev[0]["properties"]["amount"] == 234400, "today's ARR means renew, whatever 'call' the page sent (never trusted)", ev)
for amount, call in ((0, "churn"), (100000, "downsize"), (300000, "expand")):
    e = run([{**NEW, "amount": amount}])[0]
    check(len(e) == 1 and e[0]["properties"]["status"] == call, f"{amount:,} against 234,400 ARR means {call}", e)
for label, bad in (("an unknown 'how sure'", {**NEW, "confidence": "certain"}),
                   ("no amount", {**NEW, "amount": None}), ("a negative amount", {**NEW, "amount": -1}),
                   ("an amount past the cap (a typo)", {**NEW, "amount": 234400 * cs.MAX_SHARE + 1}),
                   ("an amount that's text", {**NEW, "amount": "200000"}), ("no reason", {**NEW, "reason": ""})):
    check(not run([bad])[0], f"refused: {label}")
check(len(run([REAL[0]])[0]) == 1, "a forecast saved before 11 Dec 2026 (no 'how sure') still goes through")

print("\nFAILED" if failed else "\nOK")
sys.exit(1 if failed else 0)
