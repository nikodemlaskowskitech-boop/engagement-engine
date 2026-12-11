"""
The Ask AI showcase (ask_showcase.py, 8 Dec 2026), with a stand-in model: no key, no cost.

  - saving: three answers, the AWS way (the redacted file only), each document fingerprinted;
    an answer with unverified parts is asked again, and never saved;
  - staleness: a cited document changed or gone, or other questions in [ask] showcase, is said
    in words; the committed file must still stand on today's redacted documents (FAIL = run
    python ask_showcase.py on the laptop);
  - privacy: the committed answers carry no email address or phone number, and the page gets
    them without fingerprints;
  - the page: the public site's pages carry the showcase where the Ask tab is, never elsewhere.

Needs data/ (views_data.json). Run: python tests/ask_showcase_test.py
"""
import copy
import json
import os
import re
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ask_showcase                                 # noqa: E402
import handover                                     # noqa: E402
import llm                                          # noqa: E402
import roles                                        # noqa: E402
from settings import SETTINGS                       # noqa: E402

failed = 0


def check(ok, what, detail=""):
    global failed
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" + (f"  ->  {str(detail)[:300]}" if detail and not ok else ""))
    failed += not ok


class StandIn:
    """Answers from what it was sent: one sentence citing the first document, or a bad one first."""
    def __init__(self, bad_first=0):
        self.bad_left, self.calls = bad_first, 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        sent = kw["messages"][0]["content"]
        ids = re.findall(r"^\[([A-Z]\d+)\]", sent, flags=re.M)
        if self.bad_left:
            self.bad_left -= 1
            text = "The customer says many things about the product and nobody wrote down where it came from."
        else:
            text = f"The customer raised this in writing and asked for a follow-up [{ids[0] if ids else 'DATA'}]."
        return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text=text)],
                                     usage=types.SimpleNamespace(input_tokens=3_000, output_tokens=60))


tmp = Path(tempfile.mkdtemp())
llm.LEDGER = tmp / "ai_spend.csv"                   # never the real ledger
export = json.loads(handover.VIEWS.read_text(encoding="utf-8"))
rows = ask_showcase.site_rows()
wanted = [tuple(x) for x in SETTINGS["ask"]["showcase"]]

print("Saving: three answers, the AWS way")
check(len(wanted) == 3 and len({a for a, _ in wanted}) == 3, "[ask] showcase: three questions, three accounts", wanted)
has_docs = {r["account_id"] for r in rows}
check(all(a in has_docs for a, _ in wanted), "each showcase account has documents in the redacted file (something to cite)",
      [a for a, _ in wanted if a not in has_docs])
model = StandIn(bad_first=1)
saved = ask_showcase.build(export, rows, model)
check(model.calls == 4, "an answer with an uncited sentence is asked again (4 calls for 3 answers)", model.calls)
check([(a["account_id"], a["question"]) for a in saved["answers"]] == wanted, "the three questions, in order")
check(saved["as_of"] == export["as_of"] and re.fullmatch(r"\d{4}-\d\d-\d\d", saved["saved"]), "the data's date and the day saved")
docs = [s for a in saved["answers"] for s in a["sources"] if s["id"] != "DATA"]
check(docs and all(re.fullmatch(r"[0-9a-f]{16}", s.get("sha", "")) for s in docs), "every cited document is fingerprinted")
check(all(ask_showcase.clean(a["checks"]) for a in saved["answers"]), "every saved answer's checks are clean")
check(ask_showcase.stale(saved, rows, export) == [], "fresh: nothing stale", ask_showcase.stale(saved, rows, export))
check(all(n not in json.dumps(saved) for n in ("Customer A's email", "@")), "no email address in what's saved")

print("\nNever saved: an answer that stays unverified")
try:
    ask_showcase.build(export, rows, StandIn(bad_first=99))
    check(False, "two unclean tries stop the save")
except SystemExit as e:
    check("Nothing saved" in str(e), "two unclean tries stop the save, in words", e)

print("\nStale: said in words")
first = next(s for s in saved["answers"][0]["sources"] if s["id"] != "DATA")
acc = saved["answers"][0]["account_id"]
changed = [dict(r, text=r["text"] + " (edited)") if (r["account_id"], r["id"]) == (acc, first["id"]) else r for r in rows]
problems = ask_showcase.stale(saved, changed, export)
check(any("changed" in p and first["id"] in p for p in problems), "a cited document edited", problems)
gone = [r for r in rows if (r["account_id"], r["id"]) != (acc, first["id"])]
problems = ask_showcase.stale(saved, gone, export)
check(any("gone" in p for p in problems), "a cited document removed", problems)
check(saved.get("prompt") == ask_showcase.prompt_sha(), "the instructions' fingerprint is saved")
old_prompt = dict(saved, prompt="0" * 16)
check(any("instructions" in p for p in ask_showcase.stale(old_prompt, rows, export)), "ask.py's instructions changed since")
other = copy.deepcopy(saved); other["answers"][0]["question"] = "Something else?"
check(any("showcase" in p for p in ask_showcase.stale(other, rows, export)), "other questions than [ask] showcase")

print("\nThe committed file")
if not ask_showcase.OUT.exists():
    print(f"  NOTE  {SETTINGS['ask']['showcase_file']} not saved yet: the Ask tab shows the invite only. "
          "Run python ask_showcase.py on the laptop.")
else:
    committed = ask_showcase.load()
    problems = ask_showcase.stale(committed, rows, export)
    check(not problems, "still stands on today's redacted documents (else: python ask_showcase.py on the laptop)", problems)
    check(all(ask_showcase.clean(a["checks"]) for a in committed["answers"]), "every answer's checks were clean")
    text = " ".join(a["answer"] for a in committed["answers"])
    # the leak check's own detectors (a hand-made pattern took the dates 2026-12-02 for phones)
    check(not handover.EMAIL_RE.findall(text) and not handover.phones(text), "no email address or phone number in the answers",
          handover.EMAIL_RE.findall(text) + handover.phones(text))
    check(handover.phones("call +44 20 7946 0958") and handover.EMAIL_RE.findall("a@b.com"), "...detectors that do find one")
    page = roles.ask_showcase()
    check(page and "sha" not in json.dumps(page) and "checks" not in json.dumps(page),
          "the page gets the answers without fingerprints or check details")

print("\nThe page: only where the Ask tab is")
real = ask_showcase.OUT
tmp_file = tmp / "ask_showcase.json"
tmp_file.write_text(json.dumps(saved), encoding="utf-8")
SETTINGS["ask"]["showcase_file"] = str(tmp_file)          # an absolute path wins over the repo's in Path /
out = tmp / "site"
roles.build(export, out=out, sandbox=True)
meta = lambda f: json.loads(re.search(r'id="page-meta"[^>]*>(.*?)</script>', (out / f).read_text(encoding="utf-8"), re.S).group(1))   # noqa: E731
check(not meta("leader.html").get("ask_showcase"), "no Ask settings (the laptop): no showcase")
for k, v in {"ASK_URL": "https://ask.example.test/ask", "ASK_CLIENT_ID": "c", "ASK_LOGIN_URL": "https://login.example.test",
             "ASK_REDIRECT": "https://site.example.test/"}.items():
    os.environ[k] = v
roles.build(export, out=out, sandbox=True)
m = meta("leader.html")
check(m.get("ask_showcase") and [a["question"] for a in m["ask_showcase"]["answers"]] == [q for _, q in wanted],
      "on the public site's pages, with the Ask tab: the three saved answers")
roles.build(export, out=tmp / "pages", sandbox=False)
check(not json.loads(re.search(r'id="page-meta"[^>]*>(.*?)</script>', (tmp / "pages" / "leader.html").read_text(encoding="utf-8"), re.S).group(1)).get("ask_showcase"),
      "the in-house cockpit: never")
SETTINGS["ask"]["showcase_file"] = str(real.relative_to(ROOT))

print(f"\n{'All passed' if not failed else f'{failed} FAILED'}")
sys.exit(1 if failed else 0)
