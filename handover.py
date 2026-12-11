"""
Handover brief: everything a new owner needs to know about an account, from
data scattered across separate systems, in one page with its sources.

    python handover.py acc_024            one account (writes data/handover/)
    python handover.py acc_024 --dry-run  everything but the model call: shows
                                          exactly what would be sent
    python handover.py                    every account in the stories directory
    python handover.py --force            rewrite even when nothing changed

A brief is rewritten only when its context changed (settings.toml [handover]
rewrite_on): new or changed documents, a flag's status, a newly booked QBR or
an owner change, plus any change to the prompt or model. Daily number moves
don't count. Otherwise the stored brief is kept and the model isn't called.

The steps, and who does what:

  1. Gather (code)    the engine's own facts from data/views_data.json (flags
                      and their reasons, ARR, usage trend, CS touches, the
                      owner's forecast and next step), plus three silos joined
                      to the account: helpdesk tickets (by organisation name),
                      emails (by email domain) and call transcripts (by CRM
                      account ID). See stories/README.md.
  2. Redact (code)    every person becomes a label (Customer A, CS 1), every
                      email address and phone number is masked, the company
                      becomes "the customer". The key to undo it stays in
                      data/handover/ and is never sent.
  3. Write (model)    the LLM writes a short brief from the redacted sources;
                      every sentence must cite its source, e.g. [C1] or [DATA].
  4. Check (code)     citations that don't exist, sentences with no citation
                      and numbers found in no source are listed as unverified
                      at the bottom, like brief.py does for QBR briefs.
  5. Restore (code)   the real names go back in, outside the model.

Outputs in data/handover/ (git-ignored): <account>.md (the brief),
<account>_sent.txt (exactly what the model saw), <account>_key.json (the
redaction key: local only), <account>_check.json (the checks) and
<account>_meta.json (the fingerprint the last brief was written from).
tests/handover_test.py grades a brief against stories/answer_key.json.

Uses the provider in settings.toml [llm] via llm.py (Bedrock: `aws login --profile cairnpath` first;
anthropic: ANTHROPIC_API_KEY in .env). Nothing needed with --dry-run.
"""

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import documents                              # tickets, emails and call notes, one shape (fix D)
import llm                                    # which provider and model: settings.toml [llm]
from settings import SETTINGS

sys.stdout.reconfigure(encoding="utf-8")

REPO = Path(__file__).resolve().parent
CONF = SETTINGS["handover"]
STORIES = REPO / CONF["stories_folder"]
OUT = REPO / "data" / "handover"
VIEWS = REPO / "data" / "views_data.json"      # the engine's export (module-level so tests can point elsewhere)
LLM = SETTINGS["llm"]

SYSTEM_PROMPT = """You write handover briefs for a Customer Success manager taking over an
account from a colleague. You get the account's data and documents from
several systems, with people, companies, emails and phone numbers already
replaced by labels (Customer A, CS 1, [email], [phone], the customer).

Write at most 350 words of plain, direct English in Markdown, with these
headings: Where things stand; People; Promises and open commitments; Risks;
What's next; Ask the previous owner (3 questions).

Rules:
- Every sentence ends with the source IDs it rests on, e.g. [C1] or [E2, S1]
  or [DATA]. Use only the IDs you are given.
- Use only facts in the sources. If something important is unknown, say so
  ("Not in the sources: ..."). Never guess names, dates or amounts.
- Keep the labels exactly as given (Customer A, CS 1); never try to work out
  real names.
- Prefer the newest source when two disagree, and say that they disagree.
- Point out where the data and the documents tell different stories.
"""


# --- 1. Gather ---------------------------------------------------------------------

def directory():
    return documents.directory(STORIES)      # the stories folder is module-level so tests can point elsewhere


def contacts(account_id, stories=None):
    """The CRM's contacts for this account ([handover] contacts_file: account_id, name,
    email, side), or [] when there's no contact list. Optional: without it,
    people are found by position only (and the leak check catches the rest).
    stories = another folder in the same shape (search reads the corpus too)."""
    path = Path(stories or STORIES) / CONF.get("contacts_file", "contacts.csv")
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["account_id"] == account_id and r["name"].strip()]


def engine_facts(account_id, d=None):
    """The engine's own facts for the account, from the export (no model involved).
    d = the export already read (the Ask function in AWS reads it from the bucket)."""
    d = d or json.loads(VIEWS.read_text(encoding="utf-8"))
    a = next((x for x in d["accounts"] if x["account_id"] == account_id), None)
    if not a:
        sys.exit(f"{account_id} is not in data/views_data.json: run .\\run_all.ps1 first")
    names = {t["owner_id"]: t["owner_name"] for t in d["team"]}
    util = [u for u in a["util"] if u is not None]
    touches = [t for t in d["touches"] if t["account_id"] == account_id
               and t["event"] in ("meeting_held", "email_sent", "workshop_attended")]
    lines = [
        f"Account: {a['account_name']}, {a['tier']}, {a['region']}. Owner: {a['owner'] or 'none'}.",
        f"ARR {a['arr']:,.0f} {SETTINGS['money']['currency']}; contract {a['contract_start']} to {a['renewal_date']} (renewal).",
        f"30-day utilisation of the contract: {util[0] if util else 'n/a'}% on {d['util_dates'][0]}, "
        f"{util[-1] if util else 'n/a'}% on {d['as_of']} (the data's latest day).",
        f"Weekly active users: {a['wau'][0]} thirteen weeks ago, {a['wau'][-1]} last week.",
    ]
    for f in a["flags"]:
        kind = "growth upside" if f["flag"] in ("expansion", "growth") else "ARR at risk"   # growth hooks are upside too (8 Dec 2026)
        basis = f" ({f['value_basis']})" if f.get("value_basis") else ""      # why it isn't the whole ARR
        v = f" Engine's estimate of the {kind}: {f['value']:,.0f}{basis}." if f.get("value") else ""
        lines.append(f"Engine flag: {f['flag']} {f['status']}: {f['reasons']}.{v}")
    if a.get("next_qbr_date"):
        lines.append(f"Next QBR booked: {a['next_qbr_date']}.")
    # say who did what: "by UK&I Scale team" on a workshop read as if only our team attended
    did = {"meeting_held": "meeting held ({topic}) by {who}",
           "email_sent": "email ({topic}) sent by {who}",
           "workshop_attended": "the customer attended a workshop ({topic}) hosted by {who}"}
    for t in touches[-6:]:
        what = did[t["event"]].format(topic=(t["topic"] or "").replace("_", " "),
                                      who=names.get(t["owner_id"], t["owner_id"]))
        lines.append(f"CS touch on {t['date']}: {what}.")
    for fc in [x for x in d.get("forecasts", []) if x["account_id"] == account_id][-1:]:
        lines.append(f"Owner's renewal forecast: {fc['call']}{' to ' + format(fc['amount'], ',.0f') if fc.get('amount') else ''} "
                     f"({fc.get('reason') or 'no reason given'}).")
    for ns in [x for x in d.get("next_steps", []) if x["account_id"] == account_id][-1:]:
        lines.append(f"Next step planned: {ns['type']} by {ns['due']} ({ns.get('note') or ''}).")
    return a, d["team"], "\n".join(lines)


# The documents themselves (tickets, emails, call notes) are read by documents.py:
# one shape, one way, shared with search and the MCP server (ARCHITECTURE.md fix D).


def gather(account_id):
    entry = directory().get(account_id)
    if not entry:
        sys.exit(f"{account_id} has no story in {STORIES / 'directory.csv'}")
    account, team, facts = engine_facts(account_id)
    docs = documents.for_account(account_id, STORIES, entry)   # oldest first, IDs S1, E1, C1 ...
    return entry, account, team, facts, docs


# --- 2. Redact ---------------------------------------------------------------------

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Phone numbers: international (+44 20 7946 0958) and national (020 7946 0958, 01632 960123,
# 06 12 34 56 78, (0)89 1234 5678). A national number starts with 0 and has 9 to 13 digits, so
# dates (2026-10-05), versions (3.0.1), amounts and short IDs stay.
PHONE_RE = re.compile(r"\+\d[\d ()-]{7,}\d"
                      r"|(?<![\w/.:-])\(?0\)?\d{1,4}\)?(?:[ -]\d{2,6}){1,4}(?![\w/:-]|\.\d)"
                      r"|(?<![\w/.:-])0\d{8,12}(?![\w/:-]|\.\d)")


def phones(text):
    """The phone numbers in a text (national ones must have 9 to 13 digits)."""
    return [m.group(0) for m in PHONE_RE.finditer(text)
            if m.group(0).startswith("+") or 9 <= sum(c.isdigit() for c in m.group(0)) <= 13]


def mask_phones(text):
    for number in sorted(set(phones(text)), key=len, reverse=True):
        text = text.replace(number, "[phone]")
    return text


# First names that are also everyday words (PRIVACY.md fix D): "Will you send it?" and "on
# 12 May" must stay words. Such a name alone is kept as a word at a sentence start before a word
# like "you" or "we", or next to a number (a date); anywhere else it's still the person.
FUNCTION_WORDS = {"you", "we", "i", "they", "he", "she", "it", "be", "have", "not", "need", "the",
                  "this", "that", "there", "our", "your", "a", "an", "all", "also"}


def first_name_alone(first, label, text):
    """Replace a first name on its own with its label, except where it's plainly a word."""
    if first not in set(CONF.get("common_word_names", [])):
        return re.sub(rf"\b{re.escape(first)}\b", label, text)

    def swap(m):
        before, after = text[:m.start()], text[m.end():]
        next_word = re.match(r"\s+([A-Za-z']+)", after)
        sentence_start = re.search(r"(^|[.!?:]\s+|\n\s*)$", before)
        if sentence_start and next_word and next_word.group(1).lower() in FUNCTION_WORDS:
            return m.group(0)                  # "Will you ...", "May we ..."
        if re.search(r"\d\s*$", before) or re.match(r"\s*\d", after):
            return m.group(0)                  # "12 May", "May 2026"
        return label
    return re.sub(rf"\b{re.escape(first)}\b", swap, text)
NAME_RE = r"[A-Z][a-z]+(?: [A-Z][a-z]+)+"


def people_in(entry, team, docs, extra="", known=()):
    """Every person named anywhere: the account's CRM contacts (wherever they appear,
    even only in an email body or by first name), email headers, ticket requesters
    and agents, call participants, the CS team. Customer side vs. ours by email
    domain or label."""
    found = {}
    alltext = " ".join(d["text"] + " " + d["title"] for d in docs)
    for c in known:                          # the contact list: found by name, not by position
        name = c["name"].strip()
        titled = "|".join(re.escape(x) for x in CONF.get("titles", []))
        by_title = rf"|(?:{titled})\.? {re.escape(name.split()[-1])}" if titled and " " in name else ""
        if re.search(rf"\b({re.escape(name)}|{re.escape(name.split()[0])}{by_title})\b", alltext + " " + extra):
            found[name] = "cs" if c.get("side", "").strip() == "cs" else "customer"
    for t in team:                           # our own people, only those who appear
        if " " in t["owner_name"] and t["owner_type"] != "pool" and t["owner_name"] in alltext + " " + extra:
            found[t["owner_name"]] = "cs"
    for doc in docs:
        for name, addr in re.findall(r"(" + NAME_RE + r") <([^>]+)>", doc["text"]):
            found.setdefault(name, "customer" if addr.endswith(entry["email_domain"]) else "cs")
        for name in re.findall(r"\(agent (" + NAME_RE + r")\)", doc["text"]):
            found.setdefault(name, "cs")
        for name, org in re.findall(r"(" + NAME_RE + r") \(([^,)]+)", doc["text"]):
            found.setdefault(name, "cs" if org == "Cairnpath" else "customer")
        for name in re.findall(r"^\[[\d:]+\] (" + NAME_RE + r"):", doc["text"], re.M):
            found.setdefault(name, "customer")
    return found


def redact(entry, team, facts, docs):
    """Replace people, contact details and the company. Returns the redacted
    text and the key (label -> real value), which never leaves the laptop."""
    clean, key = cleaner(entry, team, facts, docs, contacts(entry["account_id"]))
    parts = [f"[DATA] The engine's own data (usage, flags, CS touches, forecast):\n{clean(facts)}"]
    for doc in docs:
        parts.append(f"[{doc['id']}] {clean(doc['title'])} ({doc['date']})\n{clean(doc['text'])}")
    return "\n\n---\n\n".join(parts), key


def cleaner(entry, team, facts, docs, known):
    """The redaction itself, for one account: a function that cleans any text of it, and
    the key (label -> real value; local only). The handover brief and the search results
    (search.py) both use it, so there's one way to redact. known = the contact list."""
    people = people_in(entry, team, docs, facts, known)
    key, labels, n = {}, {}, {"customer": 0, "cs": 0}
    for name, side in sorted(people.items(), key=lambda x: (x[1], x[0])):
        n[side] += 1
        label = f"Customer {chr(64 + n[side])}" if side == "customer" else f"CS {n[side]}"
        labels[name] = label
        key[label] = name
    company = entry["company"]
    org = entry["helpdesk_org"]
    firsts = Counter(name.split()[0] for name in labels)

    def clean(text):
        text = EMAIL_RE.sub("[email]", text)
        text = mask_phones(text)
        for name in sorted(labels, key=len, reverse=True):      # full names first, then first names alone
            text = text.replace(name, labels[name])
        for name in sorted(labels, key=len, reverse=True):
            first = name.split()[0]
            # a first name alone is only replaced when one person has it; two Annas = "[name]"
            # (privacy first: the model can't tell who, but never sees the name)
            text = first_name_alone(first, labels[name] if firsts[first] == 1 else "[name]", text)
        for name in sorted(labels, key=len, reverse=True):
            # a surname after a title ("Dear Mr Brenner", found by the search held-out set,
            # 13 Nov 2026): the leak check caught it, now the redaction does it itself
            titles = "|".join(re.escape(x) for x in CONF.get("titles", []))
            if titles and " " in name:
                text = re.sub(rf"\b(?:{titles})\.? {re.escape(name.split()[-1])}\b", labels[name], text)
        for c in sorted({org, company, company.split()[0]}, key=len, reverse=True):
            text = re.sub(rf"\b{re.escape(c)}\b", "the customer", text)
        return text

    key["the customer"] = company
    return clean, key


# --- 3. Leak check: the last look before anything leaves --------------------------
# Redaction finds people by position (headers, participant lists, speaker lines). A
# person named anywhere else ("loop in Hannah Weiss from procurement") is in neither
# the key nor the privacy test. So, before the model call, scan exactly what would be
# sent for anything still shaped like a person: "First Last" that isn't a label, a
# role ("Head of Data"), a greeting or a known non-person in [handover]
# leak_check_allow. Anything found stops the call for that account and is listed for
# a person to look at. It can't catch a first name on its own ("ask Hannah"): the PII
# detector (PRIVACY.md upgrade B) is for that.

WORD = r"[A-ZÀ-Þ][a-zß-ÿ]+(?:[-'][A-ZÀ-Þ][a-zß-ÿ]+)?"
PERSON_SHAPED = re.compile(rf"\b{WORD}(?: {WORD})+\b")
NOT_A_NAME = {   # words that make a capitalised pair something other than a person
    "Customer", "Cs", "Hi", "Hello", "Dear", "Thanks", "Thank", "Regards", "Best", "Cheers", "Kind",
    "Re", "Fwd", "Fw", "Subject", "From", "To", "Cc", "Date", "The", "A", "An", "Our", "Your", "We",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December", "Q1", "Q2", "Q3", "Q4",
    "Head", "Lead", "Manager", "Director", "Analyst", "Engineer", "Partner", "Officer", "Editor",
    "Admin", "Administrator", "Owner", "Specialist", "Architect", "Consultant", "Coordinator",
    "Chief", "Vp", "Senior", "Junior", "Principal", "Staff", "Associate", "Assistant", "Intern",
    "Success", "Product", "Data", "Finance", "Financial", "Business", "Marketing", "Sales", "Analytics",
    "Platform", "Team", "Operations", "Ops", "Support", "Engineering", "Procurement", "Legal",
    "Security", "Growth", "Customer", "Account", "Accounts", "Executive", "Technical", "Solutions",
    "Cairnpath", "Self", "Scale", "Enterprise", "Experiments", "Dashboard", "Dashboards", "Workspace",
    "Workspaces", "Cohort", "Cohorts", "Chart", "Charts", "Export", "Exports", "Service", "Role",
}


BLOCKED = []                                 # accounts the leak check stopped this run
OVER_BUDGET = []                             # accounts the monthly budget stopped this run (llm.call)


def leak_check(sent, key):
    """What in the text about to be sent still looks like a person. [] = safe to send."""
    allow = set(CONF.get("leak_check_allow", []))
    found = set()
    for match in PERSON_SHAPED.finditer(sent):
        if match.group(0) in allow:
            continue
        # Drop the words that aren't names (roles, greetings, dates, product words) and look at
        # what's left: two or more capitalised words still in a row look like a person.
        # (Audit 6 Nov 2026: skipping the whole match on one such word let "Finance Director
        # Hannah Weiss" and "Thanks Hannah Weiss" through.)
        run = []
        for w in match.group(0).split() + [None]:
            if w is not None and w.capitalize() not in NOT_A_NAME:
                run.append(w)
                continue
            if len(run) >= 2 and " ".join(run) not in allow:
                found.add(" ".join(run))
            run = []
    # belt and braces: a name redaction knew about must never be in the text
    for label, real in key.items():
        if label != "the customer" and real in sent:
            found.add(real)
    found |= set(EMAIL_RE.findall(sent)) | set(phones(sent))
    return sorted(found)


# --- 5. Check ----------------------------------------------------------------------

_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
          "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
NUMBER_WORDS = {w: i for i, w in enumerate(_UNITS)} | {w: 10 * i for i, w in enumerate(_TENS) if w}
_WORD_RE = re.compile(r"\b(" + "|".join(t for t in _TENS if t) + r")[- ](" + "|".join(_UNITS[1:10]) + r")\b"
                      r"|\b(" + "|".join(NUMBER_WORDS) + r")\b", re.I)


def as_digits(text):
    """Numbers written as words become digits ("thirteen weeks" -> "13 weeks"), so a
    source that spells a number out still backs the brief that writes it in digits
    (found 5 Nov 2026: "13 weeks" flagged against "thirteen weeks ago")."""
    def word(m):
        if m.group(1):
            return str(NUMBER_WORDS[m.group(1).lower()] + NUMBER_WORDS[m.group(2).lower()])
        return str(NUMBER_WORDS[m.group(3).lower()])
    return _WORD_RE.sub(word, text)


def numbers_in(text):
    found = set()
    for n in re.findall(r"\d+(?:\.\d+)?", as_digits(text).replace(",", "")):
        v = float(n)
        found.add(str(int(v)) if v == int(v) else str(v))
    return found


def check(brief, sent, ids):
    cited = set(re.findall(r"\[([A-Z]+\d*)(?:,|\])", brief)) | {c.strip() for g in re.findall(r"\[([A-Z0-9, ]+)\]", brief) for c in g.split(",")}
    unknown = sorted(c for c in cited if c and c not in ids)
    uncited = []
    for line in brief.splitlines():
        s = line.strip(" -*")
        honest_gap = s.lower().startswith("not in the sources")   # saying what's missing needs no source
        honest_gap = honest_gap or s.rstrip().endswith("?")       # a question for the previous owner asserts nothing (16 Nov 2026)
        # a bold label alone on its line ("**Before the renewal on 2026-12-02 (the QBR falls after
        # it):**") heads the bullets under it; its numbers are still checked below (11 Dec 2026)
        honest_gap = honest_gap or re.fullmatch(r"\*\*[^*]+:\*\*", line.strip()) is not None
        if len(s) > 40 and not s.startswith("#") and not honest_gap and not re.search(r"\[[A-Z0-9, ]+\]", s):
            uncited.append(s[:120])
    numbers = sorted((x for x in numbers_in(brief) - numbers_in(sent) if float(x) > 3), key=float)
    # a person's label used for the account (16 Nov 2026: a brief opened "Barry White is an
    # Enterprise DACH account": the model wrote a contact's label where "the customer" belonged)
    mixups = sorted({m.group(0) for m in LABEL_AS_ACCOUNT.finditer(brief)})
    return {"unknown_citations": unknown, "uncited_sentences": uncited, "unverified_numbers": numbers,
            "label_mixups": mixups}


LABEL_AS_ACCOUNT = re.compile(
    r"\b(?:Customer [A-Z]|CS \d+)(?:'s)?\s+(?:(?:is|was)\s+an?\s+(?:[A-Z&][\w&]*\s+){1,4}account\b"
    r"|(?:ARR|contract|renewal|utilisation|usage|commitment|add-ons?)\b)")


GROUPED = re.compile(r"\bCustomers ((?:[A-Z](?:, | and | & | or ))+[A-Z])\b")


def restore(text, key):
    """Real values back in, longest label first. "the customer" also comes back when the
    model starts a sentence with it ("The customer ...", PRIVACY.md fix F). Grouped labels are
    spelled out first: "Customers A and C" -> "Customer A and Customer C" (17 Nov 2026: a live
    brief kept "Customers A and C, not B", since only the full label is in the key)."""
    def spell(m):          # each letter becomes its full label; the model's own "and" / "or" stay
        return re.sub(r"\b([A-Z])\b", r"Customer \1", m.group(1))
    text = GROUPED.sub(spell, text)
    text = re.sub(r"\bnot ([A-Z])\b(?=[.,;)]|$)", lambda m: f"not Customer {m.group(1)}"
                  if f"Customer {m.group(1)}" in key else m.group(0), text)
    for label in sorted(key, key=len, reverse=True):
        text = text.replace(label, key[label])
        if label[0].islower():
            text = text.replace(label[0].upper() + label[1:], key[label])
    return text


# --- run ---------------------------------------------------------------------------

# --- fingerprint: has the context changed since the last brief? -------------------

def _h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def fingerprint(account_id, entry, docs):
    """What the brief depends on, part by part (settings.toml [handover] rewrite_on).
    Daily numbers (utilisation, users, the date) are left out on purpose."""
    d = json.loads(VIEWS.read_text(encoding="utf-8"))
    a = next(x for x in d["accounts"] if x["account_id"] == account_id)
    parts = {
        # one entry per document, by its own ID in its system (E2-style IDs renumber when one
        # is added; titles repeat, e.g. two replies with the same subject on the same day).
        # The hash covers the title too, so a ticket changing status counts as changed.
        "documents": {doc["source"]: _h(doc["title"] + doc["text"]) for doc in docs},
        "flag_status": sorted(f"{f['flag']} {f['status']}" for f in a["flags"]),
        "qbr_booked": a.get("next_qbr_date") or "",
        "owner": f"{entry['handover_from']} -> {entry['handover_to']}",
        # the contract: a renewal, an upsell or a downsize changes what the new owner inherits
        "contract": f"renews {a.get('renewal_date') or '?'}, ARR {round(a.get('arr') or 0)}",
    }
    parts = {k: v for k, v in parts.items() if k in CONF["rewrite_on"]}
    parts["prompt"] = _h(SYSTEM_PROMPT + llm.MODEL + str(CONF["max_output_tokens"]))   # always: new prompt = new brief
    return parts


def what_changed(old, new):
    """Plain words for why a brief is being rewritten."""
    if not old:
        return ["no brief yet"]
    out = []
    for part in new:
        if part == "documents":
            added = [t for t in new[part] if t not in old.get(part, {})]
            edited = [t for t in new[part] if t in old.get(part, {}) and old[part][t] != new[part][t]]
            gone = [t for t in old.get(part, {}) if t not in new[part]]
            out += [f"new {t}" for t in added] + [f"changed {t}" for t in edited] + [f"removed {t}" for t in gone]
        elif old.get(part) != new[part]:
            out.append(f"{part.replace('_', ' ')}: {old.get(part) or 'none'} -> {new[part] or 'none'}")
    return out


def kept_brief_ok(account_id):
    """The stored brief exists and was a finished answer."""
    check = OUT / f"{account_id}_check.json"
    return ((OUT / f"{account_id}.md").exists() and check.exists()
            and json.loads(check.read_text(encoding="utf-8")).get("stop_reason") == "end_turn")


def run(account_id, dry_run, force=False):
    entry, account, team, facts, docs = gather(account_id)
    sent, key = redact(entry, team, facts, docs)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{account_id}_sent.txt").write_text(sent, encoding="utf-8")
    (OUT / f"{account_id}_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    kinds = {k: sum(d["kind"] == k for d in docs) for k in "SEC"}
    print(f"  {account_id}  {entry['company']:<16} {kinds['S']} tickets, {kinds['E']} emails, {kinds['C']} calls; "
          f"{len(key) - 1} people redacted -> data/handover/{account_id}_sent.txt")
    leaks = leak_check(sent, key)
    if leaks:                                # nothing is sent: a person looks at it first
        BLOCKED.append(account_id)
        print(f"           BLOCKED, nothing sent to the model: {len(leaks)} thing(s) in {account_id}_sent.txt still look "
              f"like a person or a contact detail: {', '.join(leaks)}. If one isn't a person, add it to "
              f"settings.toml [handover] leak_check_allow; if it is, fix the redaction (PRIVACY.md).")
        return 0, 0
    meta_path = OUT / f"{account_id}_meta.json"
    new = fingerprint(account_id, entry, docs)
    old = json.loads(meta_path.read_text(encoding="utf-8"))["parts"] if meta_path.exists() else {}
    changes = what_changed(old, new) if kept_brief_ok(account_id) else ["no finished brief yet"]
    if kept_brief_ok(account_id) and not meta_path.exists():
        # a brief from before briefs recorded what they were written from (5 Nov 2026): it may
        # rest on an older data set entirely, so say that, not "no brief yet" next to a brief
        changes = ["it was written before briefs recorded their sources, possibly on older data"]
    # "Out of date" marker for the cockpit. Never deleted, only rewritten: the engine in AWS may
    # not delete anything, so a removed file would live on in the bucket. Current = no changes.
    stale = OUT / f"{account_id}_stale.json"
    current = lambda: stale.write_text(json.dumps({"changes": []}), encoding="utf-8") if stale.exists() else None
    if not changes and not force:
        current()
        print(f"           unchanged since the last brief: kept, no model call")
        return 0, 0
    print(f"           {'would rewrite' if dry_run else 'rewriting'}: " + "; ".join(changes or ["--force"]))
    if dry_run:
        if changes and kept_brief_ok(account_id):  # a brief exists, but its context has moved on
            stale.write_text(json.dumps({"changes": changes, "checked_as_of": json.loads(
                VIEWS.read_text(encoding="utf-8"))["as_of"]}, indent=1), encoding="utf-8")
        return 0, 0
    client = llm.client()                   # Anthropic API or Bedrock, per settings.toml [llm]
    # the previous owner by label only: the model never sees a real name
    previous = {t["owner_id"]: t["owner_name"] for t in team}.get(entry["handover_from"], "")
    previous = next((label for label, name in key.items() if name == previous), "the previous owner")
    try:
        # through llm.call: the monthly budget is checked first, and the call goes in the ledger
        response = llm.call(
            client, "handover", account_id,
            model=llm.MODEL, max_tokens=CONF["max_output_tokens"], system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content":
                       f"The account is moving from {previous} to a new owner. Sources:\n\n{sent}"}])
    except llm.OverBudget as e:              # no call made; the kept brief (if any) stays as it was
        OVER_BUDGET.append(account_id)
        print(f"           NOT WRITTEN, over budget: {e}")
        return 0, 0
    draft = "".join(b.text for b in response.content if b.type == "text")
    usage = (response.usage.input_tokens, response.usage.output_tokens)
    # Only a finished answer counts. "max_tokens" = cut short; an empty draft = nothing written.
    # Either way, save no brief: an empty or half brief would pass every citation check.
    if response.stop_reason != "end_turn" or not draft.strip():
        problem = {"incomplete": f"model stopped with '{response.stop_reason}' after {usage[1]} tokens, "
                                 f"{len(draft)} characters written"}
        (OUT / f"{account_id}.md").unlink(missing_ok=True)
        (OUT / f"{account_id}_check.json").write_text(json.dumps(problem, indent=1), encoding="utf-8")
        print(f"           NO BRIEF: {problem['incomplete']} (raise [handover] max_output_tokens?)")
        return usage
    checks = check(draft, sent, {"DATA"} | {d["id"] for d in docs})
    checks["stop_reason"] = response.stop_reason
    brief = restore(draft, key)
    sources = "\n".join(f"- **{d['id']}** {d['title']} ({d['date']})" for d in docs)
    flags = []
    if checks["unknown_citations"]:
        flags.append("Citations to sources that don't exist: " + ", ".join(checks["unknown_citations"]))
    if checks["unverified_numbers"]:
        flags.append("Numbers found in no source: " + ", ".join(checks["unverified_numbers"]))
    if checks["uncited_sentences"]:
        flags.append(f"{len(checks['uncited_sentences'])} sentence(s) without a source")
    if checks["label_mixups"]:
        flags.append("A person's label used for the account (the names put back may be wrong there): "
                     + "; ".join(checks["label_mixups"]))
    brief += "\n\n---\n**Sources**\n- **DATA** the engine's own data\n" + restore(sources, {})
    brief += ("\n\n**Unverified** (check before relying on it):\n- " + "\n- ".join(flags)) if flags else "\n\nAll sentences cite a source; every number traces back to one."
    brief += "\n\n_Draft: the previous owner confirms it before the new owner relies on it._\n"
    (OUT / f"{account_id}.md").write_text(brief, encoding="utf-8")
    (OUT / f"{account_id}_check.json").write_text(json.dumps(checks, indent=1), encoding="utf-8")
    # remember what this brief was written from, so an unchanged account isn't rewritten
    from datetime import datetime, timezone      # when this version was written: the cockpit's confirm points at it
    meta_path.write_text(json.dumps({"written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                     "written_as_of": json.loads(VIEWS.read_text(encoding="utf-8"))["as_of"], "why": changes or ["an admin asked for a rewrite"],
                                     "parts": new}, indent=1), encoding="utf-8")
    current()                                    # just rewritten: current again
    print(f"           brief -> data/handover/{account_id}.md"
          + (f"  ({'; '.join(flags)})" if flags else "  (all checks passed)"))
    return usage


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    force = "--force" in sys.argv
    # AWS: request_briefs.py --force acc_x reaches here as an environment variable on this step only
    forced = {a for a in os.environ.get("CAIRNPATH_FORCE_BRIEFS", "").split(",") if a}
    ids = args or list(directory())
    tin = tout = 0
    for account_id in ids:
        i, o = run(account_id, dry, force or account_id in forced)
        tin, tout = tin + i, tout + o
    if not dry:
        print(f"Written with {llm.describe()}")
        print(f"\n{len(ids)} accounts, {tin:,} tokens in, {tout:,} out, about ${llm.cost(tin, tout):.3f} "
              f"(ledger: data/{llm.LEDGER.name})")
    if OVER_BUDGET:                          # a failed step, like the leak check: visible in run_all and run.json
        sys.exit(f"\nMonthly budget stopped {len(OVER_BUDGET)} brief(s): {', '.join(OVER_BUDGET)} (python llm.py --spend)")
    if BLOCKED:                              # a failed step: run_all and the AWS run.json both show it
        sys.exit(f"\nLeak check stopped {len(BLOCKED)} brief(s): {', '.join(BLOCKED)} (see above)")
