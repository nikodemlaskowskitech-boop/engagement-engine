"""
Live security checks: asks AWS whether each deployed role can do what it
shouldn't. Read-only: nothing is created, changed or run.

    python security_check.py

infra_test.py checks the *template* before a deploy. This checks what is
*actually deployed*, with the IAM policy simulator: for each case it asks AWS
"would this role be allowed to do this, on this resource?", using the role's
real policies and the real resource policy: the bucket's for S3 questions, our
KMS key's for key questions. Every "should be denied" case must
come back denied, and a few "should be allowed" cases must come back allowed
(a check that denies everything would prove nothing).

The simulator knows nothing about the request beyond what it's told. So each
question also says which region it's made in (aws:RequestedRegion) and whether
it uses HTTPS (aws:SecureTransport), like a real request would. Without the
region, the organization's region guardrail (an SCP that denies everything
outside the allowed regions) matches every question and denies it all.

Sign in first: aws login --profile cairnpath. Exit 1 on any FAIL.
"""

import json
import sys

from settings import SETTINGS

AWS = SETTINGS["aws"]
STACK = "CairnpathData"
DENY, ALLOW = "denied", "allowed"
# CloudFormation logical ID prefix -> short name used in the cases
WANTED = {"CheckInputsServiceRole": "check", "RunEngineServiceRole": "engine",
          "ScheduleRole": "schedule", "CrawlerRole": "crawler",
          "SlackListenerServiceRole": "slack", "SearchServiceRole": "search", "AskServiceRole": "ask",
          "CheckInputs": "check_fn", "RunEngine": "engine_fn"}


def find(cfn):
    """The deployed roles and functions, by short name: {name: physical id}; plus "key",
    the data key's ID, and "site", the public site's bucket (when [aws] site is on)."""
    found = {}
    for r in cfn.describe_stack_resources(StackName=STACK)["StackResources"]:
        kind = r["ResourceType"]
        if kind == "AWS::KMS::Key" and r["LogicalResourceId"].startswith("DataKey"):
            found["key"] = r["PhysicalResourceId"]
            continue
        if kind == "AWS::S3::Bucket" and r["LogicalResourceId"].startswith("Site"):
            found["site"] = r["PhysicalResourceId"]
            continue
        if kind not in ("AWS::IAM::Role", "AWS::Lambda::Function"):
            continue
        for prefix, name in WANTED.items():
            # longest prefix wins: "CheckInputsServiceRole..." is the role, "CheckInputs..." the function
            is_role_name = name in ("check", "engine", "schedule", "crawler", "slack", "search", "ask")
            if r["LogicalResourceId"].startswith(prefix) and name not in found and (
                    (kind == "AWS::IAM::Role") == is_role_name):
                found[name] = r["PhysicalResourceId"]
                break
    # the public search exists only with the site
    wanted = set(WANTED.values()) - (set() if AWS.get("site") else {"search"}) - (set() if AWS.get("ask") else {"ask"})
    missing = (wanted | {"key"} | ({"site"} if AWS.get("site") else set())) - set(found)
    if missing:
        sys.exit(f"Not found in stack {STACK}: {', '.join(sorted(missing))}. Deployed?")
    return found


# an extra identity policy for the perimeter cases: "this identity may do anything in S3"
ALLOW_ALL_S3 = json.dumps({"Version": "2012-10-17", "Statement": [
    {"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]})
PERIMETER = {"policy": ALLOW_ALL_S3}
VIA_S3 = {"via": "s3"}        # a key question asked as S3 asks it, on the role's behalf (kms:ViaService)


def cases(account, region):
    """(role, action, resource, expected, why, plain_http[, options: {"policy": an extra identity
    policy, "via": "s3" for a key use made through S3}])"""
    b = f"arn:aws:s3:::{AWS['bucket']}"
    i, r, o, st = AWS["inputs_prefix"], AWS["reports_prefix"] + "check_inputs/", AWS["outputs_prefix"], AWS["state_prefix"]
    api_key = f"arn:aws:ssm:{region}:{account}:parameter{AWS['api_key_parameter']}"
    other = f"arn:aws:ssm:{region}:{account}:parameter/cairnpath/some-other-secret"
    signing = f"arn:aws:ssm:{region}:{account}:parameter{AWS['slack_signing_secret_parameter']}"
    bot = f"arn:aws:ssm:{region}:{account}:parameter{AWS['slack_bot_token_parameter']}"
    clicks = AWS["slack_clicks_prefix"]
    fn = lambda name: f"arn:aws:lambda:{region}:{account}:function:{{{name}}}"   # filled in later
    key = f"arn:aws:kms:{region}:{account}:key/{{key}}"                              # filled in later
    return [
        # the engine
        ("engine", "s3:PutObject", f"{b}/{i}events/forged.jsonl", DENY, "can't change its own inputs", False),
        ("engine", "s3:PutObject", f"{b}/{r}latest.json", DENY, "can't fake the input check's verdict", False),
        ("engine", "s3:DeleteObject", f"{b}/{o}run.json", DENY, "can't delete anything", False),
        ("engine", "ssm:GetParameter", other, DENY, "can read the API key, but no other secret", False),
        ("engine", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "plain HTTP refused, even for its own inputs", True),
        ("engine", "s3:PutObject", f"{b}/{o}run.json", ALLOW, "control: it can write its results", False),
        ("engine", "ssm:GetParameter", api_key, ALLOW, "control: it can read the API key", False),
        # the input check
        ("check", "s3:PutObject", f"{b}/{i}_upload_complete.json", DENY, "can't write where it's triggered (no loop)", False),
        ("check", "s3:PutObject", f"{b}/{o}run.json", DENY, "can't write the engine's results", False),
        ("check", "ssm:GetParameter", api_key, DENY, "can't read the API key", False),
        ("check", "s3:PutBucketPolicy", b, DENY, "can't change the bucket's rules", False),
        ("check", "s3:PutObject", f"{b}/{r}latest.json", ALLOW, "control: it can write its report", False),
        # the schedule
        ("schedule", "lambda:InvokeFunction", fn("check_fn"), DENY, "can start the engine, nothing else", False),
        ("schedule", "s3:GetObject", f"{b}/{st}action_log.csv", DENY, "no access to the data at all", False),
        ("schedule", "lambda:InvokeFunction", fn("engine_fn"), ALLOW, "control: it can start the engine", False),
        # the Glue crawler
        ("crawler", "s3:PutObject", f"{b}/{o}tables/x/x.parquet", DENY, "read-only", False),
        ("crawler", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "reads the result tables, not the raw inputs", False),
        ("crawler", "s3:PutObject", f"{b}/{o}aws-glue-x/x.json", DENY,
         "can't write an aws-glue-* path either (AWS's managed Glue policy allowed it)", False),
        ("crawler", "s3:DeleteObject", f"{b}/{o}aws-glue-x/x.json", DENY, "...nor delete one", False),
        ("crawler", "s3:GetObject", f"{b}/{o}tables/crm/crm.parquet", ALLOW, "control: it can read the tables", False),
        # the Slack listener: public-facing, so the narrowest of all
        ("slack", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "can't read any data", False),
        ("slack", "s3:PutObject", f"{b}/{i}events/forged.jsonl", DENY, "can't write the inputs", False),
        ("slack", "s3:PutObject", f"{b}/{st}action_log.csv", DENY, "can't touch the action log, only add clicks", False),
        ("slack", "s3:PutObject", f"{b}/{o}run.json", DENY, "can't write the engine's results", False),
        ("slack", "ssm:GetParameter", api_key, DENY, "can't read the API key", False),
        ("slack", "s3:PutObject", f"{b}/{clicks}2026-10-19/test.json", ALLOW, "control: it can save a click", False),
        ("slack", "ssm:GetParameter", signing, ALLOW, "control: it can read Slack's signing secret", False),
        ("engine", "ssm:GetParameter", bot, DENY, "the engine can't read Slack's bot token", False),
        # the data perimeter (bucket policy): even an identity in this account with s3:* on
        # everything (simulated: the schedule role plus an extra allow-all policy) is refused
        ("schedule", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY,
         "perimeter: another identity with s3:* still can't read the data", False, PERIMETER),
        ("schedule", "s3:PutObject", f"{b}/{o}run.json", DENY,
         "perimeter: ...nor write it", False, PERIMETER),
        ("admin", "s3:GetObject", f"{b}/{i}crm_accounts.csv", ALLOW, "control: the admin can still read the data", False),
        ("admin", "s3:PutBucketPolicy", b, ALLOW, "control: the admin can still fix the bucket's rules (no lockout)", False),
        # our KMS key: the second lock. Roles use it only through S3, never by calling KMS
        ("engine", "kms:Decrypt", key, DENY,
         "key: the engine can't decrypt by calling KMS directly (a stolen credential can't either)", False),
        ("slack", "kms:Decrypt", key, DENY, "key: the Slack listener can't decrypt anything, even via S3", False, VIA_S3),
        ("schedule", "kms:Decrypt", key, DENY, "key: the schedule has no use of the key at all", False, VIA_S3),
        ("engine", "kms:Decrypt", key, ALLOW, "control: the engine reads its data through S3", False, VIA_S3),
        ("slack", "kms:GenerateDataKey", key, ALLOW, "control: the Slack listener can encrypt a click via S3", False, VIA_S3),
        ("admin", "kms:Decrypt", key, ALLOW, "control: the admin can still use the key directly", False),
        ("admin", "kms:PutKeyPolicy", key, ALLOW, "control: the admin can still fix the key's policy (no lockout)", False),
    ] + (site_cases() + search_cases(b, i, api_key, key, region) if AWS.get("site") else []) \
      + (ask_cases(b, i, o, st, api_key, other, signing, key) if AWS.get("ask") else []) \
      + (admin_cases(b, i, o, api_key, key, fn) if ADMIN_ON else [])


ADMIN_ON = bool(AWS.get("ask") and SETTINGS["admin"].get("email"))    # the CairnpathAdmin stack (30 Nov 2026)


def admin_cases(b, i, o, api_key, key, fn):
    """The admin function (30 Nov 2026): it manages the CS team's logins, so its role keeps the
    registry, the audit log and the blocked list, reads the counts and the ledgers, and may start
    the engine. It can't change the Ask box's counts, read the data, erase its own audit log or
    read a secret. Its role has a fixed name: "invites" here (the human admin is "admin")."""
    conf, ask = SETTINGS["admin"], SETTINGS["ask"]
    usage = ask["usage_key"].format(month="2026-11")
    return [
        ("invites", "s3:PutObject", f"{b}/{conf['logins_key']}", ALLOW, "control: admin fn: keeps the registry", False),
        ("invites", "s3:PutObject", f"{b}/{ask['blocked_key']}", ALLOW, "control: admin fn: writes the blocked list", False),
        ("invites", "s3:GetObject", f"{b}/{usage}", ALLOW, "control: admin fn: reads the Ask box's counts", False),
        ("invites", "s3:GetObject", f"{b}/{ask['blocked_key']}", ALLOW, "control: admin fn: reads the blocked list", False),
        ("invites", "s3:GetObject", f"{b}/{ask['ledger_key']}", ALLOW, "control: admin fn: reads the Ask box's AI ledger", False),
        ("invites", "lambda:InvokeFunction", fn("engine_fn"), ALLOW, "control: admin fn: starts the engine (briefs)", False),
        ("invites", "s3:PutObject", f"{b}/{usage}", DENY, "admin fn: can't change the Ask box's counts", False),
        ("invites", "s3:DeleteObject", f"{b}/{conf['audit_key']}", DENY, "admin fn: can't erase its own audit log", False),
        ("invites", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "admin fn: can't read the inputs", False),
        ("invites", "s3:GetObject", f"{b}/{o}views_data.json", DENY, "admin fn: can't read the engine's export", False),
        ("invites", "ssm:GetParameter", api_key, DENY, "admin fn: can't read the API key", False),
        ("invites", "lambda:InvokeFunction", fn("check_fn"), DENY, "admin fn: no other function", False),
        ("invites", "kms:Decrypt", key, DENY, "admin fn: can't use the key outside S3", False),
    ]


def ask_cases(b, i, o, st, api_key, other, signing, key):
    """The Ask box (26 Nov 2026): reachable by any signed-in CS login, so its role reads the
    export and its own state/ask/ and writes only there: no inputs, no other output, no
    delete, one secret. Controls first, so an all-deny mistake shows as a FAIL too."""
    ask = SETTINGS["ask"]
    usage = ask["usage_key"].format(month="2026-11")
    return [
        ("ask", "s3:GetObject", f"{b}/{o}views_data.json", ALLOW, "control: Ask box: reads the engine's export", False),
        ("ask", "s3:PutObject", f"{b}/{usage}", ALLOW, "control: Ask box: writes its own counts", False),
        # 4 Dec 2026: the blocked list and the ledger were out of reach (its role had state/ask/usage-* only)
        ("ask", "s3:GetObject", f"{b}/{ask['blocked_key']}", ALLOW, "control: Ask box: reads the blocked list", False),
        ("ask", "s3:PutObject", f"{b}/{ask['ledger_key']}", ALLOW, "control: Ask box: writes its AI ledger", False),
        ("ask", "s3:PutObject", f"{b}/{ask['blocked_key']}", DENY, "Ask box: can't write the blocked list (no switching itself back on)", False),
        ("ask", "ssm:GetParameter", api_key, ALLOW, "control: Ask box: reads the API key", False),
        ("ask", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "Ask box: can't read the inputs", False),
        ("ask", "s3:GetObject", f"{b}/{o}flags_churn.csv", DENY, "Ask box: nothing else in outputs/", False),
        ("ask", "s3:GetObject", f"{b}/{st}action_log.csv", DENY, "Ask box: nothing else in state/", False),
        ("ask", "s3:PutObject", f"{b}/{o}views_data.json", DENY, "Ask box: can't change the export", False),
        ("ask", "s3:PutObject", f"{b}/{st}action_log.csv", DENY, "Ask box: can't write outside state/ask/", False),
        ("ask", "s3:DeleteObject", f"{b}/{usage}", DENY, "Ask box: can't delete, even its own counts", False),
        ("ask", "s3:GetObject", f"{b}/{o}views_data.json", DENY, "Ask box: plain HTTP refused", True),
        ("ask", "ssm:GetParameter", signing, DENY, "Ask box: can't read the Slack secrets", False),
        ("ask", "ssm:GetParameter", other, DENY, "Ask box: no other secret", False),
        ("ask", "kms:Decrypt", key, DENY, "Ask box: can't use the key outside S3", False),
    ]


def search_cases(b, i, api_key, key, region):
    """The public search (13 Nov 2026): it answers anyone on the internet, so its role can do
    nothing at all with our data, keys, secrets or site. No control case on purpose: its one
    possible right (Titan, when the site searches by meaning, 23 Nov 2026) depends on the deploy,
    and the all-deny guard is the other roles' controls. Any other model is refused either way."""
    other_model = f"arn:aws:bedrock:{region}::foundation-model/anthropic.claude-sonnet-4-5-20250929-v1:0"
    return [
        ("search", "bedrock:InvokeModel", other_model, DENY, "public search: can't call any other model", False),
        ("search", "s3:GetObject", f"{b}/{i}crm_accounts.csv", DENY, "public search: can't read any data", False),
        ("search", "s3:PutObject", "arn:aws:s3:::{site}/index.html", DENY, "public search: can't change the site", False),
        ("search", "ssm:GetParameter", api_key, DENY, "public search: can't read the API key", False),
        ("search", "kms:Decrypt", key, DENY, "public search: can't decrypt anything, even via S3", False, VIA_S3),
    ]


def site_cases():
    """The public demo site's bucket: only the engine writes pages there (it can't read or delete
    them), and nobody else can change the site, even with s3:* on everything."""
    page = "arn:aws:s3:::{site}/index.html"
    return [
        ("engine", "s3:PutObject", page, ALLOW, "control: site: the engine can publish a page", False),
        ("engine", "s3:GetObject", page, DENY, "site: the engine writes pages, it can't read them", False),
        ("engine", "s3:DeleteObject", page, DENY, "site: ...nor delete one", False),
        ("engine", "s3:PutObject", page, DENY, "site: plain HTTP refused", True),
        ("slack", "s3:PutObject", page, DENY, "site: the Slack listener can't change the site", False),
        ("schedule", "s3:PutObject", page, DENY,
         "site perimeter: another identity with s3:* still can't change the site", False, PERIMETER),
        ("admin", "s3:PutObject", page, ALLOW, "control: site: the admin can still fix a page", False),
    ]


def is_root_delegation(st, account):
    """The key policy's "let IAM decide" statement: Allow, to this account's root."""
    principal = json.dumps(st.get("Principal", {}))
    return st.get("Effect") == "Allow" and f":iam::{account}:root" in principal


def for_simulator(key_policy, key_arn, account):
    """The key policy, as KMS really reads it, in a form the simulator takes. Two changes,
    both found on the first live run (5 Nov 2026):
    - Resource "*" (in a key policy that means "this key") spelled out as the key's ARN:
      the simulator only takes ARNs there (InvalidInput).
    - The statement that allows the account root dropped. In KMS it grants nobody anything:
      it only lets IAM policies decide (a role still needs its own kms permission). The
      simulator reads it like a bucket policy instead, as "every role in the account may",
      and so answered "allowed" for roles with no key permission at all."""
    doc = json.loads(key_policy)
    doc["Statement"] = [st for st in doc.get("Statement", []) if not is_root_delegation(st, account)]
    for st in doc["Statement"]:
        if st.get("Resource") in ("*", ["*"]):
            st["Resource"] = key_arn
    return json.dumps(doc)


def run(cfn, iam, s3, account, region, kms):
    names = find(cfn)
    arns = {k: f"arn:aws:iam::{account}:role/{v}" for k, v in names.items()}
    # the admin role (what aws login gives you): its real ARN, path included
    arns["admin"] = iam.get_role(RoleName=AWS["admin_role_names"][0])["Role"]["Arn"]
    arns["invites"] = f"arn:aws:iam::{account}:role/{SETTINGS['admin']['role_name']}"   # its fixed name
    bucket_policy = s3.get_bucket_policy(Bucket=AWS["bucket"], ExpectedBucketOwner=account)["Policy"]
    site_policy = (s3.get_bucket_policy(Bucket=names["site"], ExpectedBucketOwner=account)["Policy"]
                   if "site" in names else None)
    key_arn = f"arn:aws:kms:{region}:{account}:key/{names['key']}"
    key_policy = for_simulator(kms.get_key_policy(KeyId=names["key"], PolicyName="default")["Policy"],
                               key_arn, account)
    results = []
    for case in cases(account, region):
        role, action, resource, expected, why, plain_http = case[:6]
        resource = resource.format(**names)
        kw = {"PolicySourceArn": arns[role],
              "ActionNames": [action], "ResourceArns": [resource],
              # what a real request carries: its region, whether it uses HTTPS, and who's asking
              # (the bucket's perimeter decides on aws:PrincipalArn: without it, it denies everyone)
              "ContextEntries": [{"ContextKeyName": "aws:SecureTransport", "ContextKeyType": "boolean",
                                  "ContextKeyValues": ["false" if plain_http else "true"]},
                                 {"ContextKeyName": "aws:RequestedRegion", "ContextKeyType": "string",
                                  "ContextKeyValues": [region]},
                                 {"ContextKeyName": "aws:PrincipalArn", "ContextKeyType": "string",
                                  "ContextKeyValues": [arns[role]]},
                                 {"ContextKeyName": "aws:PrincipalAccount", "ContextKeyType": "string",
                                  "ContextKeyValues": [account]},
                                 {"ContextKeyName": "aws:PrincipalIsAWSService", "ContextKeyType": "boolean",
                                  "ContextKeyValues": ["false"]}]}
        options = case[6] if len(case) > 6 else {}
        if options.get("policy"):             # an extra identity policy (the perimeter cases)
            kw["PolicyInputList"] = [options["policy"]]
        if options.get("via"):                # S3 using the key for the role: S3 says so (kms:ViaService)
            kw["ContextEntries"].append({"ContextKeyName": "kms:ViaService", "ContextKeyType": "string",
                                         "ContextKeyValues": [f"{options['via']}.{region}.amazonaws.com"]})
        if action.startswith("s3:"):          # the bucket's own policy counts too (e.g. HTTPS only)
            on_site = "site" in names and resource.startswith(f"arn:aws:s3:::{names['site']}")
            kw.update(ResourcePolicy=site_policy if on_site else bucket_policy,
                      ResourceOwner=f"arn:aws:iam::{account}:root")
        if action.startswith("kms:"):         # and the key's own policy for key questions
            kw.update(ResourcePolicy=key_policy, ResourceOwner=f"arn:aws:iam::{account}:root")
        result = iam.simulate_principal_policy(**kw)["EvaluationResults"][0]
        decision = result["EvalDecision"]
        got = ALLOW if decision == "allowed" else DENY
        # which policy decided it (an SCP, the role's own policy, the bucket policy): for the report
        by = sorted({f"{m.get('SourcePolicyType', '?')} {m.get('SourcePolicyId', '')}".strip()
                     for m in result.get("MatchedStatements", [])})
        results.append({"role": role, "action": action, "resource": resource.split(":::")[-1].split(":")[-1],
                        "expected": expected, "got": got, "aws_said": decision, "decided_by": by,
                        "why": why, "ok": got == expected})
    return results


def report(results):
    print(f"\nLive security checks on stack {STACK} (IAM policy simulator, nothing changed)\n")
    for r in results:
        print(f"  {'PASS' if r['ok'] else 'FAIL'}  {r['role']:<8} {r['action']:<22} {r['expected']:<8} "
              f"{r['why']}" + ("" if r["ok"] else f"  ->  AWS said {r['aws_said']} ({', '.join(r['decided_by']) or 'no statement matched'}): {r['resource']}"))
    bad = sum(not r["ok"] for r in results)
    denied = sum(r["expected"] == DENY for r in results)
    print(f"\n{len(results) - bad} of {len(results)} as expected ({denied} things that must be refused, "
          f"{len(results) - denied} controls that must work).")
    print("\nFAILED" if bad else "\nOK")
    return bad


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    import boto3
    session = boto3.Session(profile_name=AWS.get("profile") or None, region_name=AWS["region"])
    results = run(session.client("cloudformation"), session.client("iam"), session.client("s3"),
                  str(AWS["account_id"]), AWS["region"], session.client("kms"))
    sys.exit(1 if report(results) else 0)
