"""
The Ask AI showcase (8 Dec 2026): three real answers, saved, for every visitor of the demo site.

Ask AI itself is invite only (it costs money per question). A visitor who isn't invited still
sees what it does: the Ask tab shows these three answers, each with the account's numbers, its
sources and the checks, labelled as saved. Nikodem's ask: "a feature presentation", not the
working version.

    python ask_showcase.py            # on the laptop (the key is in .env): ask the three, save the file
    python ask_showcase.py --check    # no model: is the saved file still true to the documents?

Same steps as the Ask function in AWS: ask.ask_redacted(), from the redacted documents the public
search carries and the engine's export, so nothing a customer wrote leaves unredacted. An answer
is saved only when its checks are clean (every sentence cited, every number in a source, no
made-up source): the showcase is what a reviewer judges the feature by. Up to [ask] showcase
tries each; otherwise nothing is written and the old file stays.

Stale = a document an answer cites has changed or gone (search_export.py rewrote the redacted
file). tests/ask_showcase_test.py fails then: run this again on the laptop. The engine's numbers
are shown live beside each answer, from the page, with the data's date the answer was saved on.
"""
import datetime
import hashlib
import json
import sys
from pathlib import Path

import ask
import handover
import llm
from settings import SETTINGS

REPO = Path(__file__).resolve().parent
CONF = SETTINGS["ask"]
OUT = REPO / CONF["showcase_file"]
TRIES = 2


def site_rows():
    """The redacted documents the public search and the Ask function carry."""
    path = REPO / SETTINGS["search"]["site_documents_file"]
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def doc_sha(row):
    """A short fingerprint of one redacted document, as the model read it."""
    return hashlib.sha256((row["title"] + "\n" + row["text"]).encode("utf-8")).hexdigest()[:16]


def prompt_sha():
    """The instructions the answers were written under (11 Dec 2026: a new answer shape made the
    saved ones look unlike a live answer; now that shows as stale)."""
    return hashlib.sha256(ask.SYSTEM_PROMPT.encode("utf-8")).hexdigest()[:16]


def clean(checks):
    return not any(checks.get(k) for k in ("unknown_citations", "uncited_sentences", "unverified_numbers", "label_mixups", "links"))


def stale(saved, rows, export):
    """What no longer holds, in words; [] = the saved answers still stand on today's documents."""
    by = {(r["account_id"], r["id"]): r for r in rows}
    names = {a["account_id"]: a["account_name"] for a in export["accounts"]}
    wanted = [tuple(x) for x in CONF["showcase"]]
    problems = []
    have = [(a["account_id"], a["question"]) for a in saved.get("answers", [])]
    if have != wanted:
        problems.append(f"the questions saved {have} aren't [ask] showcase {wanted}")
    if saved.get("prompt") and saved["prompt"] != prompt_sha():
        problems.append("ask.py's instructions changed since the answers were saved")
    for a in saved.get("answers", []):
        if a["account_id"] not in names:
            problems.append(f"{a['account_id']} is not in the engine's export")
        for s in a["sources"]:
            if s["id"] == "DATA":
                continue
            row = by.get((a["account_id"], s["id"]))
            if row is None:
                problems.append(f"{a['account_id']} {s['id']}: the document is gone from the redacted file")
            elif doc_sha(row) != s["sha"]:
                problems.append(f"{a['account_id']} {s['id']}: the document changed since the answer was saved")
    return problems


def build(export, rows, client):
    """The three answers, each with clean checks, or SystemExit with the reason."""
    answers = []
    by = {(r["account_id"], r["id"]): r for r in rows}
    for account_id, question in CONF["showcase"]:
        for attempt in range(1, TRIES + 1):
            r = ask.ask_redacted(account_id, question, export, rows, client=client)
            if clean(r["checks"]):
                break
            print(f"  {account_id}: try {attempt} had unverified parts {r['checks']}; asking again")
        else:
            sys.exit(f"{account_id}: no clean answer in {TRIES} tries. Nothing saved; the old file stays.")
        answers.append({
            "account_id": account_id,
            "account_name": next(a["account_name"] for a in export["accounts"] if a["account_id"] == account_id),
            "question": question, "answer": r["answer"].strip(), "checks": r["checks"],
            "sources": [{**s, "sha": doc_sha(by[(account_id, s["id"])])} if s["id"] != "DATA" else s
                        for s in r["sources"]]})
        print(f"  {account_id}: saved ({len(r['sources']) - 1} documents)")
    return {"saved": datetime.date.today().isoformat(), "as_of": export["as_of"], "model": llm.MODEL,
            "prompt": prompt_sha(), "answers": answers}


def load():
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    export = json.loads(handover.VIEWS.read_text(encoding="utf-8"))
    rows = site_rows()
    if "--check" in sys.argv:
        problems = stale(load(), rows, export) if OUT.exists() else [f"{OUT.name} is missing"]
        sys.exit("Stale, run python ask_showcase.py:\n  - " + "\n  - ".join(problems) if problems
                 else f"{OUT.name}: the saved answers still stand on today's documents.")
    try:
        result = build(export, rows, llm.client())
    except ask.Refused as e:
        sys.exit(f"Not asked: {e}")
    except llm.OverBudget as e:
        sys.exit(f"Not asked, over budget: {e} (python llm.py --spend)")
    OUT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {OUT.relative_to(REPO).as_posix()}: {len(result['answers'])} answers, data as of {result['as_of']}.")
