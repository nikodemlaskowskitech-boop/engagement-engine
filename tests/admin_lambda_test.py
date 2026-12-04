"""
The admin function (infra/lambdas/admin, 30 Nov 2026), on fakes: no AWS, no network.
Who may call it, each action, the record it keeps, and that revoking is immediate:
the login is disabled, signed out and on the Ask box's blocked list.
Run: python tests/admin_lambda_test.py
"""
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "infra" / "lambdas" / "admin"))
os.environ.update(BUCKET="b", ACCOUNT_ID="111122223333", TEAM_POOL_ID="eu-west-1_team", ENGINE_FUNCTION="engine")
import handler  # noqa: E402
from settings import SETTINGS  # noqa: E402

CONF, ASK = SETTINGS["admin"], SETTINGS["ask"]
NOW = datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)
failed = 0


def check(ok, what, detail=""):
    global failed
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" + (f"  ->  {str(detail)[:300]}" if detail and not ok else ""))
    failed += not ok


class Missing(Exception):
    def __init__(self):
        self.response = {"Error": {"Code": "NoSuchKey"}}


TOUCHED = {"read": set(), "write": set()}     # every key any test bucket saw


class FakeS3:
    def __init__(self, objects=None, deny=()):
        self.objects, self.deny = dict(objects or {}), set(deny)

    def get_object(self, Bucket, Key, ExpectedBucketOwner=None):
        assert ExpectedBucketOwner == "111122223333", "every call names the bucket's owner"
        TOUCHED["read"].add(Key)
        if Key in self.deny:
            e = Exception("AccessDenied"); e.response = {"Error": {"Code": "AccessDenied"}}; raise e
        if Key not in self.objects:
            raise Missing()
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ExpectedBucketOwner=None):
        assert ExpectedBucketOwner == "111122223333", "every call names the bucket's owner"
        TOUCHED["write"].add(Key)
        self.objects[Key] = Body

    def json(self, key, default=None):
        return json.loads(self.objects[key]) if key in self.objects else default


class Refused(Exception):
    pass


class FakeCognito:
    def __init__(self):
        self.users, self.calls, self.n = {}, [], 0

    def admin_create_user(self, UserPoolId, Username, DesiredDeliveryMediums=None, UserAttributes=None, MessageAction=None):
        assert UserPoolId == "eu-west-1_team", "only the CS team's pool"
        self.calls.append(("create", Username, MessageAction))
        if MessageAction == "RESEND":
            return {"User": self.users[Username]}
        if Username in self.users:
            raise Refused("UsernameExistsException")
        self.n += 1
        sub = f"{self.n:08d}-0000-4000-8000-000000000000"
        self.users[Username] = {"Username": Username, "Enabled": True, "UserStatus": "FORCE_CHANGE_PASSWORD",
                                "Attributes": [{"Name": "sub", "Value": sub}, *UserAttributes]}
        return {"User": self.users[Username]}

    def admin_disable_user(self, UserPoolId, Username):
        self.calls.append(("disable", Username))
        self.users[Username]["Enabled"] = False

    def admin_enable_user(self, UserPoolId, Username):
        self.calls.append(("enable", Username))
        self.users[Username]["Enabled"] = True

    def admin_user_global_sign_out(self, UserPoolId, Username):
        self.calls.append(("sign_out", Username))

    def list_users(self, UserPoolId, PaginationToken=None):
        users = list(self.users.values())
        return {"Users": users[1:] if PaginationToken else users[:1], **({} if PaginationToken or len(users) < 2 else {"PaginationToken": "p2"})}


class FakeLambda:
    def __init__(self):
        self.invoked = []

    def invoke(self, FunctionName, InvocationType, Payload):
        self.invoked.append((FunctionName, InvocationType, json.loads(Payload)))


def call(body, cog, s3, lam=None, now=NOW, signed_in=True, raw=None):
    event = {"body": raw if raw is not None else json.dumps(body)}
    if signed_in:
        event["requestContext"] = {"authorizer": {"jwt": {"claims": {"sub": "admin-sub", "email": "nikodem@example.com"}}}}
    r = handler.handler(event, None, cognito=cog, s3=s3, lam=lam or FakeLambda(), now=now)
    return r["statusCode"], json.loads(r["body"])


def audit(s3):
    return [json.loads(x) for x in s3.objects.get(CONF["audit_key"], b"").decode().splitlines()]


print("Who may call it")
cog, s3 = FakeCognito(), FakeS3()
check(call({"action": "list"}, cog, s3, signed_in=False)[0] == 401, "no sign-in: refused")
check(call({"action": "delete_everyone"}, cog, s3)[0] == 400, "an unknown action: refused")
check(call(None, cog, s3, raw="{not json")[0] == 400, "not JSON: refused")
check(not s3.objects, "a refused call writes nothing")

print("\nCreate")
code, made = call({"action": "create", "email": " Reviewer@Example.com ", "note": "Acme hiring panel, CV link"}, cog, s3)
check(code == 200 and made["email"] == "reviewer@example.com", "a demo login, the address tidied", made)
check(made["person"] == "leader" and made["expires"] == "2026-12-14" and made["status"] == "invited",
      "defaults: the leader's page, 14 days, invited", made)
attrs = {a["Name"]: a["Value"] for a in cog.users["reviewer@example.com"]["Attributes"]}
check(attrs.get("custom:person") == "leader" and attrs.get("email_verified") == "true",
      "Cognito gets whose page it is (the Ask box reads it from the token)", attrs)
check(call({"action": "create", "email": "x@example.com"}, cog, s3)[0] == 400, "no note: refused (it's how you'll recognise it later)")
check(call({"action": "create", "email": "not-an-email", "note": "n"}, cog, s3)[0] == 400, "not an address: refused")
check(call({"action": "create", "email": "y@example.com", "note": "n", "person": "Robert'); DROP"}, cog, s3)[0] == 400,
      "whose page must look like an owner_id")
check(call({"action": "create", "email": "reviewer@example.com", "note": "again"}, cog, s3)[0] == 409,
      "the same address twice: extend instead")
code, csm = call({"action": "create", "email": "peer@example.com", "note": "ex-colleague", "person": "csm_1", "days": 7}, cog, s3)
check(code == 200 and csm["person"] == "csm_1" and csm["expires"] == "2026-12-07", "a chosen page and length", csm)
sub, sub2 = made["sub"], csm["sub"]

cog2x = FakeCognito()                    # AWS already has the address (a revoked login), our registry doesn't
cog2x.users["x@example.com"] = {"Username": "x@example.com", "Enabled": False, "UserStatus": "CONFIRMED", "Attributes": [{"Name": "sub", "Value": "x"}]}
s3x = FakeS3()
code, out = call({"action": "create", "email": "x@example.com", "note": "again, after a revoke"}, cog2x, s3x)
check(code == 409 and "another address" in out["error"] and "Exception" not in out["error"],
      "an address AWS already has (a revoked login): a clear refusal, not AWS's error name (4 Dec 2026)", out)

print("\nList")
cog.users["reviewer@example.com"]["UserStatus"] = "CONFIRMED"
s3.objects[ASK["usage_key"].format(month="2026-11")] = json.dumps({sub: {"2026-11-29": 3, "2026-11-30": 2}}).encode()
code, out = call({"action": "list"}, cog, s3)
rows = {r["sub"]: r for r in out["logins"]}
check(code == 200 and len(rows) == 2, "both logins, across Cognito's pages", out)
r = rows[sub]
check(r["status"] == "active" and r["questions_today"] == 2 and r["questions_month"] == 5,
      "first sign-in made it active; today's and the month's questions", r)
check(r["last_used"] == "2026-11-30", "last used = the latest day with a question", r)
check(s3.json(CONF["logins_key"])[sub]["status"] == "active", "the registry remembers it's active")
check(out["defaults"] == {"person": "leader", "days": 14, "daily_questions": 20}, "the page shows the defaults", out["defaults"])
check("questions" not in json.dumps(s3.json(CONF["logins_key"])), "the registry holds no questions, only who and when")

print("\nExtend")
code, ext = call({"action": "extend", "sub": sub}, cog, s3)
check(code == 200 and ext["expires"] == "2026-12-28", "14 days more, from the old expiry", ext)
code, ext = call({"action": "extend", "sub": sub, "days": 90}, cog, s3)
check(ext["expires"] == "2027-01-29", "never beyond 60 days from today", ext)
check(call({"action": "extend", "sub": "nobody"}, cog, s3)[0] == 404, "an unknown login: 404")

print("\nRevoke: immediate")
code, rev = call({"action": "revoke", "sub": sub2}, cog, s3)
check(code == 200 and rev["status"] == "revoked", "revoked", rev)
check(("disable", "peer@example.com") in cog.calls and ("sign_out", "peer@example.com") in cog.calls,
      "disabled and signed out everywhere", cog.calls)
check(sub2 in s3.json(ASK["blocked_key"], []), "on the Ask box's blocked list: refused at its next question")
check(call({"action": "extend", "sub": sub2}, cog, s3)[0] == 409, "a revoked login can't be extended back")
check(any(r["sub"] == sub2 for r in call({"action": "list"}, cog, s3)[1]["logins"]), "still listed: who had access stays answerable")

print("\nResend")
check(call({"action": "resend", "sub": sub}, cog, s3)[0] == 409, "an active login: no new invitation")
cog2, s3b = FakeCognito(), FakeS3()
fresh = call({"action": "create", "email": "late@example.com", "note": "never opened it"}, cog2, s3b)[1]["sub"]
check(call({"action": "resend", "sub": fresh}, cog2, s3b)[0] == 200 and ("create", "late@example.com", "RESEND") in cog2.calls,
      "an unused invitation: sent again")

print("\nExpire (the daily schedule)")
later = datetime(2027, 2, 1, 6, 0, tzinfo=timezone.utc)
body = handler.handler({"source": "aws.events"}, None, cognito=cog2, s3=s3b, lam=FakeLambda(), now=later)
check(body["expired"] == [fresh] and fresh in s3b.json(ASK["blocked_key"]), "past its date: switched off and blocked", body)
check(s3b.json(CONF["logins_key"])[fresh]["status"] == "expired", "marked expired, not deleted")
check(handler.handler({"source": "aws.events"}, None, cognito=cog2, s3=s3b, lam=FakeLambda(), now=later)["expired"] == [],
      "run again: nothing new")
code, back = call({"action": "extend", "sub": fresh}, cog2, s3b, now=later)
check(code == 200 and back["status"] == "active" and fresh not in s3b.json(ASK["blocked_key"]) and ("enable", "late@example.com") in cog2.calls,
      "extending an expired login turns it back on", back)
check(back["expires"] == "2027-02-15", "from today, not from the old date", back)

print("\nSpend and briefs")
s3.objects["outputs/ai_spend.csv"] = b"time_utc,month,feature,cost_usd\nx,2026-11,qbr_brief,0.20\nx,2026-10,qbr_brief,9\n"
s3.objects[ASK["ledger_key"]] = b"time_utc,month,feature,cost_usd\nx,2026-11,ask_account,0.03\nx,2026-11,ask_account,0.02\n"
code, sp = call({"action": "spend"}, cog, s3)
by = {f["feature"]: f for f in sp["features"]}
check(code == 200 and by["qbr_brief"]["spent_usd"] == 0.2 and by["ask_account"]["spent_usd"] == 0.05,
      "this month only, both ledgers", sp)
check(by["ask_account"]["budget_usd"] == float(SETTINGS["llm"]["monthly_budget_usd"]["aws"]["ask_account"]), "against AWS's budget")
lam = FakeLambda()
check(call({"action": "briefs"}, cog, s3, lam=lam)[0] == 200 and lam.invoked == [("engine", "Event", {"trigger": "briefs", "briefs": True})],
      "briefs: the engine started once, in the background", lam.invoked)

print("\nThe record")
acts = [a["action"] for a in audit(s3)]
check(acts == ["create", "create", "extend", "extend", "revoke", "briefs"], "every change, in order (list and spend aren't changes)", acts)
check(all(a["by"] == "nikodem@example.com" and a["time"].endswith("Z") for a in audit(s3)), "who and when on each line")
check(all(a.get("email") for a in audit(s3) if a["login"]), "every line about a login names its address (readable later)")
check([a["action"] for a in audit(s3b)][-2:] == ["expire", "extend"] and audit(s3b)[-2]["by"] == "schedule", "the schedule signs its own lines")
code, au = call({"action": "audit"}, cog, s3)
check(code == 200 and au["actions"][0]["action"] == "briefs", "audit: newest first")

print("\nAWS says no")


class Broken(FakeCognito):
    def admin_create_user(self, **kw):
        raise Refused("TooManyRequests")


s3c = FakeS3()
code, out = call({"action": "create", "email": "z@example.com", "note": "n"}, Broken(), s3c)
check(code == 502 and "Nothing was changed" in out["error"] and not s3c.objects, "a refusal from Cognito: nothing written", out)

s3d = FakeS3(deny=[ASK["blocked_key"]])
code, out = call({"action": "list"}, FakeCognito(), s3d)
check(code == 502 and "Nothing was changed" in out["error"] and not s3d.objects,
      "a file its role can't read: our own refusal, nothing written (30 Nov 2026: the blocked list was out of reach)", out)

print("\nThe files it touches (its role must reach each one: tests/infra_test.py)")
months = {"2026-11"}                         # the month the list calls ran in
listed = {k: set().union(*(handler.files(m)[k] for m in months)) for k in ("read", "write")}
check(TOUCHED["read"] <= listed["read"], "reads only the files handler.files() lists", sorted(TOUCHED["read"] - listed["read"]))
check(TOUCHED["write"] <= listed["write"], "writes only the files handler.files() lists", sorted(TOUCHED["write"] - listed["write"]))
check(listed["read"] <= TOUCHED["read"] and listed["write"] <= TOUCHED["write"], "...and every listed file is used (no stale entry)",
      sorted((listed["read"] - TOUCHED["read"]) | (listed["write"] - TOUCHED["write"])))

print(f"\n{'All passed' if not failed else f'{failed} failed'}")
sys.exit(1 if failed else 0)
