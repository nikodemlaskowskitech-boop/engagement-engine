"""
Lambda: the admin side (30 Nov 2026, the Ask box step 4; ARCHITECTURE.md O: its own function,
its own stack, its own door). One person signs in to its API: Nikodem, in the admin pool (one
user, no sign-up, MFA every time). The page that calls it isn't published anywhere: admin.py
serves it on the laptop.

What it does, one POST /admin with {"action": ...}:
  list     the demo logins: who and why (the note), whose page, created, expires, status
           (invited, active, expired, revoked), questions today and this month, last used
  create   a demo login in the CS team's pool: {email, person?, note, days?}; AWS emails a
           temporary password; whose page = [admin] default_person unless given
  extend   {sub, days?}: a later expiry (at most [admin] max_days from today), back on if expired
  revoke   {sub}: switched off now: disabled, signed out, and on the Ask box's blocked list,
           so even a token still valid is refused at its next question
  resend   {sub}: the invitation again (only while it was never used)
  spend    this month's AI spend in AWS against each budget
  briefs   start the engine with {"briefs": true} (the only way the model runs in the engine)
  audit    the last 50 admin actions
And, from its daily schedule (not the API), expire: logins past their date are switched off.

Every change is a line in the audit log (state/admin/audit.jsonl). It never deletes a login:
revoked and expired ones stay listed, so "who had access, and when?" always has an answer.
One run at a time (reserved concurrency 1): the registry and the audit log are read and
written back whole, as the Ask box does.
"""
import csv
import io
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BUCKET = os.environ.get("BUCKET", "")
OWNER = os.environ.get("ACCOUNT_ID", "")
TEAM_POOL = os.environ.get("TEAM_POOL_ID", "")
ENGINE = os.environ.get("ENGINE_FUNCTION", "")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}")
PERSON_RE = re.compile(r"leader|[a-z]+_[a-z0-9_]{1,40}")
SUB_RE = re.compile(r"[0-9a-f-]{36}")
_clients = {}


def _client(name):
    if name not in _clients:
        import boto3
        _clients[name] = boto3.client(name)
    return _clients[name]


def _answer(status, body):
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "no-store"},
            "body": json.dumps(body, ensure_ascii=False, default=str)}


def _get(s3, key, default=None):
    try:
        return s3.get_object(Bucket=BUCKET, Key=key, ExpectedBucketOwner=OWNER)["Body"].read()
    except Exception as e:                       # NoSuchKey: the role may list its own folders
        if (getattr(e, "response", None) or {}).get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return default
        raise


def _put(s3, key, body):
    s3.put_object(Bucket=BUCKET, Key=key, Body=body if isinstance(body, bytes) else body.encode("utf-8"),
                  ExpectedBucketOwner=OWNER)


def files(month="2026-11"):
    """Every file in the bucket this function reads or writes, for one month: its role must
    reach each one (tests/infra_test.py), and the code touches nothing else
    (tests/admin_lambda_test.py). 30 Nov 2026: a role that missed two of them."""
    from settings import SETTINGS
    conf, ask, aws = SETTINGS["admin"], SETTINGS["ask"], SETTINGS["aws"]
    return {"read": [conf["logins_key"], conf["audit_key"], ask["usage_key"].format(month=month), ask["blocked_key"],
                     ask["ledger_key"], aws["outputs_prefix"] + SETTINGS["llm"]["ledger_file"]],
            "write": [conf["logins_key"], conf["audit_key"], ask["blocked_key"]]}


class Admin:
    """The actions, over the CS team's pool, the bucket and the engine (each passed in, for tests)."""

    def __init__(self, cognito, s3, lam, now, who):
        from settings import SETTINGS
        self.conf, self.ask, self.aws = SETTINGS["admin"], SETTINGS["ask"], SETTINGS["aws"]
        self.budgets = SETTINGS["llm"]["monthly_budget_usd"].get("aws", {})
        self.cognito, self.s3, self.lam, self.now, self.who = cognito, s3, lam, now, who
        self.today = now.date()
        self.logins = json.loads(_get(s3, self.conf["logins_key"], b"{}"))
        self.blocked = set(json.loads(_get(s3, self.ask["blocked_key"], b"[]")))
        self.audit_lines = []

    # --- the record: every change dated, kept whole ---
    def log(self, action, sub=None, **detail):
        if sub in self.logins:                    # whose login, in words, on every line about one
            detail.setdefault("email", self.logins[sub]["email"])
        self.audit_lines.append(json.dumps({"time": self.now.strftime("%Y-%m-%dT%H:%M:%SZ"), "by": self.who,
                                            "action": action, "login": sub, **detail}, ensure_ascii=False))

    def save(self):
        _put(self.s3, self.conf["logins_key"], json.dumps(self.logins, indent=1, sort_keys=True))
        _put(self.s3, self.ask["blocked_key"], json.dumps(sorted(self.blocked)))
        if self.audit_lines:
            old = (_get(self.s3, self.conf["audit_key"], b"") or b"").decode("utf-8")
            _put(self.s3, self.conf["audit_key"], old + "".join(line + "\n" for line in self.audit_lines))

    def _expiry(self, days, start=None):
        days = int(days or self.conf["invite_days"])
        start = max(start or self.today, self.today)
        return min(start + timedelta(days=days), self.today + timedelta(days=int(self.conf["max_days"])))

    def _switch_off(self, sub, why):
        entry = self.logins[sub]
        self.cognito.admin_disable_user(UserPoolId=TEAM_POOL, Username=entry["email"])
        self.cognito.admin_user_global_sign_out(UserPoolId=TEAM_POOL, Username=entry["email"])
        self.blocked.add(sub)
        entry["status"] = why

    # --- the actions ---
    def create(self, body):
        email = str(body.get("email") or "").strip().lower()
        person = str(body.get("person") or self.conf["default_person"])
        note = str(body.get("note") or "").strip()[:200]
        if not EMAIL_RE.fullmatch(email):
            return 400, {"error": "Not an email address."}
        if not PERSON_RE.fullmatch(person):
            return 400, {"error": "Whose page: an owner_id from the team, or leader."}
        if not note:
            return 400, {"error": "Add a note: who it's for and why (it's how you'll recognise it later)."}
        if any(e["email"] == email and e["status"] in ("invited", "active") for e in self.logins.values()):
            return 409, {"error": "That address already has a login: extend it instead."}
        try:
            made = self.cognito.admin_create_user(
                UserPoolId=TEAM_POOL, Username=email, DesiredDeliveryMediums=["EMAIL"],
                UserAttributes=[{"Name": "email", "Value": email}, {"Name": "email_verified", "Value": "true"},
                                {"Name": "custom:person", "Value": person}])
        except Exception as e:                    # 4 Dec 2026: re-inviting a revoked address showed AWS's error name
            if (getattr(e, "response", None) or {}).get("Error", {}).get("Code") == "UsernameExistsException" \
                    or "UsernameExists" in str(e):
                return 409, {"error": "AWS already has a login for that address (revoked ones are kept, so the record "
                                      "stays true). Invite this person under another address, e.g. name+demo@..."}
            raise
        sub = next(a["Value"] for a in made["User"]["Attributes"] if a["Name"] == "sub")
        self.logins[sub] = {"email": email, "person": person, "note": note, "status": "invited",
                            "created": str(self.today), "expires": str(self._expiry(body.get("days")))}
        self.log("create", sub, email=email, person=person, note=note, expires=self.logins[sub]["expires"])
        return 200, {"sub": sub, **self.logins[sub]}

    def _known(self, body):
        sub = str(body.get("sub") or "")
        return sub if SUB_RE.fullmatch(sub) and sub in self.logins else None

    def extend(self, body):
        sub = self._known(body)
        if not sub:
            return 404, {"error": "No such login."}
        e = self.logins[sub]
        if e["status"] == "revoked":
            return 409, {"error": "Revoked logins stay off: create a new one if you mean it."}
        e["expires"] = str(self._expiry(body.get("days"), date.fromisoformat(e["expires"])))
        if e["status"] == "expired":
            self.cognito.admin_enable_user(UserPoolId=TEAM_POOL, Username=e["email"])
            self.blocked.discard(sub)
            e["status"] = "active"
        self.log("extend", sub, expires=e["expires"])
        return 200, {"sub": sub, **e}

    def revoke(self, body):
        sub = self._known(body)
        if not sub:
            return 404, {"error": "No such login."}
        self._switch_off(sub, "revoked")
        self.log("revoke", sub)
        return 200, {"sub": sub, **self.logins[sub]}

    def resend(self, body):
        sub = self._known(body)
        if not sub:
            return 404, {"error": "No such login."}
        e = self.logins[sub]
        if e["status"] != "invited":
            return 409, {"error": "Only an invitation never used can be sent again."}
        self.cognito.admin_create_user(UserPoolId=TEAM_POOL, Username=e["email"], MessageAction="RESEND",
                                       DesiredDeliveryMediums=["EMAIL"])
        self.log("resend", sub)
        return 200, {"sub": sub, **e}

    def expire(self):
        gone = []
        for sub, e in self.logins.items():
            if e["status"] in ("invited", "active") and date.fromisoformat(e["expires"]) < self.today:
                self._switch_off(sub, "expired")
                self.log("expire", sub, expires=e["expires"])
                gone.append(sub)
        return 200, {"expired": gone}

    def list(self):
        """Each login as the admin page shows it: its record, its Cognito state, its questions."""
        month = self.now.strftime("%Y-%m")
        usage = json.loads(_get(self.s3, self.ask["usage_key"].format(month=month), b"{}"))
        state = {}
        token = None
        while True:                                   # every user in the team's pool, a page at a time
            page = self.cognito.list_users(UserPoolId=TEAM_POOL, **({"PaginationToken": token} if token else {}))
            for u in page.get("Users", []):
                sub = next((a["Value"] for a in u.get("Attributes", []) if a["Name"] == "sub"), None)
                state[sub] = {"enabled": u.get("Enabled", True), "user_status": u.get("UserStatus")}
            token = page.get("PaginationToken")
            if not token:
                break
        rows = []
        for sub, e in self.logins.items():
            days = usage.get(sub, {})
            st = state.get(sub, {})
            status = e["status"]
            if status == "invited" and st.get("user_status") == "CONFIRMED":
                status = e["status"] = "active"          # the first sign-in turns an invitation into a login
            rows.append({"sub": sub, **e, "status": status,
                         "questions_today": days.get(str(self.today), 0), "questions_month": sum(days.values()),
                         "last_used": max(days) if days else None, "in_pool": sub in state})
        unknown = [s for s in state if s not in self.logins]     # made outside this page (by hand): shown, not hidden
        rows.sort(key=lambda r: (r["status"] not in ("invited", "active"), r["expires"]))
        return 200, {"logins": rows, "not_made_here": len(unknown), "as_of": str(self.today),
                     "defaults": {"person": self.conf["default_person"], "days": int(self.conf["invite_days"]),
                                  "daily_questions": int(self.ask["daily_questions_per_person"])}}

    def spend(self):
        """This month's AI spend in AWS, per feature, against its budget (both ledgers in the bucket)."""
        month = self.now.strftime("%Y-%m")
        totals = {}
        for key in (self.aws["outputs_prefix"] + "ai_spend.csv", self.ask["ledger_key"]):
            text = (_get(self.s3, key, b"") or b"").decode("utf-8")
            for r in csv.DictReader(io.StringIO(text)):
                if r.get("month") == month:
                    totals[r["feature"]] = totals.get(r["feature"], 0.0) + float(r.get("cost_usd") or 0)
        return 200, {"month": month, "features": [
            {"feature": f, "spent_usd": round(totals.get(f, 0.0), 4), "budget_usd": float(b)}
            for f, b in sorted(self.budgets.items())]}

    def briefs(self):
        self.lam.invoke(FunctionName=ENGINE, InvocationType="Event",
                        Payload=json.dumps({"trigger": "briefs", "briefs": True}).encode("utf-8"))
        self.log("briefs")
        return 200, {"started": True, "note": "The engine writes the briefs that changed; see the spend in a few minutes."}

    def audit(self):
        text = (_get(self.s3, self.conf["audit_key"], b"") or b"").decode("utf-8")
        return 200, {"actions": [json.loads(x) for x in text.splitlines()[-50:]][::-1]}


ACTIONS = {"list": "list", "create": "create", "extend": "extend", "revoke": "revoke", "resend": "resend",
           "spend": "spend", "briefs": "briefs", "audit": "audit"}
CHANGES = {"create", "extend", "revoke", "resend", "briefs"}


def handler(event, context, cognito=None, s3=None, lam=None, now=None):
    now = now or datetime.now(timezone.utc)
    cognito, s3, lam = cognito or _client("cognito-idp"), s3 or _client("s3"), lam or _client("lambda")
    if event.get("source") == "aws.events":           # the daily schedule: expiries only, no API
        a = Admin(cognito, s3, lam, now, "schedule")
        code, body = a.expire()
        a.save()
        print(f"expired: {len(body['expired'])}")
        return body
    claims = (((event.get("requestContext") or {}).get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    if not claims.get("sub"):                         # the gateway lets only the admin's sign-in through
        return _answer(401, {"error": "Sign in first."})
    try:
        body = json.loads(event.get("body") or "{}")
    except ValueError:
        return _answer(400, {"error": "Send JSON: {\"action\": ...}"})
    action = ACTIONS.get(str(body.get("action")))
    if not action:
        return _answer(400, {"error": f"Unknown action. One of: {', '.join(ACTIONS)}."})
    try:
        a = Admin(cognito, s3, lam, now, claims.get("email") or claims["sub"])
        code, out = getattr(a, action)(*([body] if action in ("create", "extend", "revoke", "resend") else []))
    except Exception as e:                            # Cognito's own refusals (e.g. a user that exists)
        print(f"admin {action} failed: {type(e).__name__}")
        return _answer(502, {"error": f"AWS refused it ({type(e).__name__}). Nothing was changed."})
    if action in CHANGES or action == "list":         # list may turn invitations into active logins
        a.save()
    return _answer(code, out)
