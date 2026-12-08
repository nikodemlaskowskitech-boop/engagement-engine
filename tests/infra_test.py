"""
Infrastructure test: does the CDK code describe a safe bucket, before anything
reaches AWS? Builds the CloudFormation template in memory (no AWS login, no
deploy, no cost) and checks it.

    python tests/infra_test.py

Needs aws-cdk-lib and constructs (requirements.txt) and Node.js (CDK runs on
it). Exit 1 on any FAIL. Run it on every PR that touches infra/.
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "infra")]
import os                                               # noqa: E402
os.environ.setdefault("CAIRNPATH_SKIP_DEPS", "1")       # build the template without fetching DuckDB

import aws_cdk as cdk                                   # noqa: E402
from aws_cdk.assertions import Match, Template          # noqa: E402

from admin_stack import AdminStack                      # noqa: E402
from data_stack import DataStack                        # noqa: E402
from settings import SETTINGS                           # noqa: E402

failed = 0


def check(ok, name, detail=""):
    global failed
    failed += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ->  {detail}" if not ok and detail else ""))


def has(template, kind, props):
    """True when the template has a resource of this kind with these properties."""
    try:
        template.has_resource_properties(kind, props)
        return True
    except Exception as e:           # the assertion error explains what differed
        return str(e)[:300]


app = cdk.App()
stack = DataStack(app, "Test", env=cdk.Environment(account=str(SETTINGS["aws"]["account_id"]),
                                                   region=SETTINGS["aws"]["region"]))
t = Template.from_stack(stack)
buckets = t.find_resources("AWS::S3::Bucket")
data_buckets = {k: v for k, v in buckets.items() if k.startswith("Data")}
data_id, bucket = next(iter(data_buckets.items()), (None, {}))
site_buckets = {k: v for k, v in buckets.items() if k.startswith("Site")}
visit_buckets = {k: v for k, v in buckets.items() if k.startswith("VisitLogs")}

print("\nData bucket: safe by default")
check(len(data_buckets) == 1 and len(buckets) == 1 + len(site_buckets) + len(visit_buckets)
      and len(site_buckets) == int(bool(SETTINGS["aws"].get("site")))
      and len(visit_buckets) == int(bool(SETTINGS["aws"].get("site") and SETTINGS["aws"].get("site_visits"))),
      "one data bucket (plus the public site's own bucket, and its visit logs, when on), nothing else", sorted(buckets))
keys = t.find_resources("AWS::KMS::Key")
key_id = next(iter(keys), None)
r = has(t, "AWS::S3::Bucket", {"BucketEncryption": {"ServerSideEncryptionConfiguration": [
    {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "aws:kms",
                                       "KMSMasterKeyID": {"Fn::GetAtt": [key_id, "Arn"]}},
     "BucketKeyEnabled": True}]}})
check(r is True, "encrypted at rest with our own KMS key, Bucket Key on (few KMS calls, cost near zero)", r)
r = has(t, "AWS::S3::Bucket", {"PublicAccessBlockConfiguration": {
    "BlockPublicAcls": True, "BlockPublicPolicy": True, "IgnorePublicAcls": True, "RestrictPublicBuckets": True}})
check(r is True, "all four public-access blocks on", r)
r = has(t, "AWS::S3::Bucket", {"VersioningConfiguration": {"Status": "Enabled"}})
check(r is True, "versioned (an overwrite keeps the old copy)", r)
r = has(t, "AWS::S3::Bucket", {"OwnershipControls": {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}})
check(r is True, "ACLs off (access only by policy)", r)
r = has(t, "AWS::S3::BucketPolicy", {"PolicyDocument": {"Statement": Match.array_with([Match.object_like({
    "Effect": "Deny", "Condition": {"Bool": {"aws:SecureTransport": "false"}}})])}})
check(r is True, "plain HTTP refused (HTTPS only)", r)
keep = SETTINGS["aws"]["keep_old_versions_days"]
r = has(t, "AWS::S3::Bucket", {"LifecycleConfiguration": {"Rules": Match.array_with([Match.object_like({
    "NoncurrentVersionExpiration": {"NoncurrentDays": keep}, "Status": "Enabled"})])}})
check(r is True, f"old versions expire after {keep} days (settings.toml [aws])", r)
check(bucket.get("DeletionPolicy") == "Retain" and bucket.get("UpdateReplacePolicy") == "Retain",
      "kept if the stack is deleted (Retain)", f"{bucket.get('DeletionPolicy')}/{bucket.get('UpdateReplacePolicy')}")
check("BucketName" not in bucket.get("Properties", {}), "name left to AWS (no hard-coded bucket name)")
check(stack.region == SETTINGS["aws"]["region"] and stack.account == str(SETTINGS["aws"]["account_id"]),
      f"account and region from settings.toml ({stack.account}, {stack.region})")
check("BucketName" in t.find_outputs("*"), "prints the bucket name after deploy")

aws = SETTINGS["aws"]
groups = t.find_resources("AWS::Logs::LogGroup")
# the Ask box (26 Nov 2026): its function and API logs; only with the site and its own address
ASK = bool(SETTINGS["aws"].get("ask") and SETTINGS["aws"].get("site") and SETTINGS["aws"].get("site_domain"))
check(len(groups) == 4 + 2 * int(bool(SETTINGS["aws"].get("site"))) + 2 * int(ASK)
      and all(g["Properties"].get("RetentionInDays") == 30 for g in groups.values()),
      "every log (the Lambdas, the APIs' access logs) kept 30 days, then deleted (no cost pile-up)",
      {k: g["Properties"].get("RetentionInDays") for k, g in groups.items()})
notes = t.find_resources("Custom::S3BucketNotifications")
lam = next(iter(notes.values()), {}).get("Properties", {}).get("NotificationConfiguration", {}) \
    .get("LambdaFunctionConfigurations", [])
check(len(lam) == 2, "the bucket wakes exactly two functions", lam)
ours = {k: v for k, v in t.find_resources("AWS::Lambda::Function").items()
        if v["Properties"].get("Handler") == "handler.handler"}


def actions_of(stmt):
    return [stmt["Action"]] if isinstance(stmt["Action"], str) else stmt["Action"]


def lambda_checks(title, env_key, prefix, trigger, may_read, may_write, never_write, output, retries):
    """One of our Lambdas: runtime, sizes from settings, its single trigger, least privilege."""
    print(f"\n{title}")
    found = {k: v for k, v in ours.items() if env_key in v["Properties"]["Environment"]["Variables"]}
    fn_id, fn = next(iter(found.items()), (None, {}))
    props = fn.get("Properties", {})
    check(len(found) == 1, "one function", f"{len(found)} found")
    check(props.get("Runtime") == "python3.13" and props.get("Architectures") == ["arm64"],
          "Python 3.13 on Graviton (arm64)", f"{props.get('Runtime')} {props.get('Architectures')}")
    check(props.get("MemorySize") == aws[prefix + "_memory_mb"] and props.get("Timeout") == aws[prefix + "_timeout_seconds"]
          and props.get("EphemeralStorage", {}).get("Size") == aws[prefix + "_disk_mb"],
          "memory, timeout and disk from settings.toml [aws]")
    env = props.get("Environment", {}).get("Variables", {})
    check(env.get("ACCOUNT_ID") == str(aws["account_id"]) and "Ref" in str(env.get("BUCKET")),
          "told the bucket (not hard-coded) and the account")
    mine = [c for c in lam if c["LambdaFunctionArn"].get("Fn::GetAtt", [None])[0] == fn_id]
    check(len(mine) == 1 and mine[0]["Events"] == ["s3:ObjectCreated:*"]
          and mine[0]["Filter"]["Key"]["FilterRules"] == [{"Name": "prefix", "Value": trigger}],
          f"wakes only on {trigger}", mine)
    cfg = [v for v in t.find_resources("AWS::Lambda::EventInvokeConfig").values()
           if v["Properties"]["FunctionName"] == {"Ref": fn_id}]
    check(cfg and cfg[0]["Properties"].get("MaximumRetryAttempts") == retries, f"retries after a crash: {retries}")
    role = props.get("Role", {}).get("Fn::GetAtt", [None])[0]
    stmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
             if any(r.get("Ref") == role for r in v["Properties"].get("Roles", []))
             for st in v["Properties"]["PolicyDocument"]["Statement"]]
    acts = [a for st in stmts for a in actions_of(st)]
    check(bool(stmts) and "s3:*" not in acts and not any(a.startswith("s3:Delete") for a in acts),
          "its role has no s3:* and no delete", acts)
    text = json.dumps(stmts)
    check(all('/' + r + '"' in text for r in may_read), f"may read {', '.join(may_read)}")
    puts = [st for st in stmts if any(a.startswith("s3:PutObject") for a in actions_of(st))]
    put_text = json.dumps([st["Resource"] for st in puts])
    check(bool(puts) and all('/' + w + '"' in put_text for w in may_write)
          and not any('"/' + w in put_text for w in never_write),
          f"writes only {', '.join(may_write)}; never {', '.join(never_write)} (no loops)", put_text)
    check(output in t.find_outputs("*"), "prints the function name after deploy")


reports = aws["reports_prefix"] + "check_inputs/"
lambda_checks("Check Lambda: wakes on the upload marker, least privilege", "REPORTS_PREFIX",
              "check", aws["inputs_prefix"] + aws["upload_marker"],
              may_read=[aws["inputs_prefix"] + "*"], may_write=[reports + "*"],
              never_write=[aws["inputs_prefix"]], output="CheckFunction", retries=1)
lambda_checks("Engine Lambda: wakes on the check's verdict, least privilege", "ENGINE_STEPS",
              "engine", reports + "latest.json",
              may_read=[aws["inputs_prefix"] + "*", aws["state_prefix"] + "*", reports + "latest.json",
                        aws["outputs_prefix"] + "run.json", aws["outputs_prefix"] + "handover/*",
                        aws["outputs_prefix"] + SETTINGS["llm"]["ledger_file"]],
              may_write=[aws["outputs_prefix"] + "*"],
              never_write=[aws["inputs_prefix"], aws["reports_prefix"], aws["state_prefix"]],
              output="EngineFunction", retries=0)

print("\nAthena: tables over outputs/tables/, results kept 7 days, a scan cap per query")
dbs = t.find_resources("AWS::Glue::Database")
check([v["Properties"]["DatabaseInput"]["Name"] for v in dbs.values()] == [aws["glue_database"]],
      f"one Glue database, {aws['glue_database']} (name from settings)")
crawlers = t.find_resources("AWS::Glue::Crawler")
cr = next(iter(crawlers.values()), {}).get("Properties", {})
paths = [json.dumps(tg["Path"]) for tg in cr.get("Targets", {}).get("S3Targets", [])]
check(len(crawlers) == 1 and len(paths) == len(aws["athena_tables"])
      and all(f'/{aws["outputs_prefix"]}tables/{n}/' in p for n, p in zip(aws["athena_tables"], paths)),
      "the crawler reads one folder per table in [aws] athena_tables, under outputs/tables/", paths)
check(json.loads(cr.get("Configuration", "{}")).get("Grouping", {}).get("TableLevelConfiguration") == 4,
      "tables made at the folder level (the 5 same-shaped flag tables stay 5 tables, not merged)")
crole = cr.get("Role", {}).get("Fn::GetAtt", [None])[0]
cstmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
          if any(r.get("Ref") == crole for r in v["Properties"].get("Roles", []))
          for st in v["Properties"]["PolicyDocument"]["Statement"]]
cacts = [a for st in cstmts for a in actions_of(st)]
check(bool(cstmts) and not any(a.startswith(("s3:Put", "s3:Delete")) or a == "s3:*" for a in cacts)
      and '/' + aws["outputs_prefix"] + 'tables/*"' in json.dumps(cstmts),
      "the crawler may read outputs/tables/* only, never write to the bucket", cacts)
crole_res = t.find_resources("AWS::IAM::Role").get(crole, {}).get("Properties", {})
check(not crole_res.get("ManagedPolicyArns"),
      "the crawler has no AWS managed policy (AWSGlueServiceRole lets it write any aws-glue-* path)",
      crole_res.get("ManagedPolicyArns"))
glue_res = json.dumps([st["Resource"] for st in cstmts if any(a.startswith("glue:") for a in actions_of(st))])
check(all(a.startswith(("s3:Get", "s3:List", "glue:", "logs:", "kms:")) for a in cacts)
      and f'database/{aws["glue_database"]}' in glue_res and '"*"' not in glue_res
      and all('/aws-glue/crawlers' in json.dumps(st["Resource"]) for st in cstmts
              if any(a.startswith("logs:") for a in actions_of(st))),
      f"its Glue rights cover only the {aws['glue_database']} database, its logs only /aws-glue/crawlers", cacts)
wgs = t.find_resources("AWS::Athena::WorkGroup")
wg = next(iter(wgs.values()), {}).get("Properties", {})
wcfg = wg.get("WorkGroupConfiguration", {})
check(wg.get("Name") == aws["athena_workgroup"] and wcfg.get("EnforceWorkGroupConfiguration") is True,
      "one Athena workgroup, its settings enforced (a query can't send results elsewhere)")
check(wcfg.get("BytesScannedCutoffPerQuery") == aws["athena_scan_limit_mb"] * 1024 * 1024,
      f"a query scanning over {aws['athena_scan_limit_mb']} MB is cancelled (cost guard)")
check(f'/{aws["athena_results_prefix"]}' in json.dumps(wcfg.get("ResultConfiguration", {}).get("OutputLocation"))
      and wcfg["ResultConfiguration"].get("EncryptionConfiguration", {}).get("EncryptionOption") == "SSE_KMS"
      and "DataKey" in json.dumps(wcfg["ResultConfiguration"]["EncryptionConfiguration"].get("KmsKey")),
      "query results go to athena-results/ in our bucket, encrypted with our own key")
r = has(t, "AWS::S3::Bucket", {"LifecycleConfiguration": {"Rules": Match.array_with([Match.object_like({
    "Prefix": aws["athena_results_prefix"], "ExpirationInDays": aws["athena_results_keep_days"]})])}})
check(r is True, f"query results deleted after {aws['athena_results_keep_days']} days", r)
check(not any(c["Filter"]["Key"]["FilterRules"][0]["Value"].startswith((aws["outputs_prefix"], aws["athena_results_prefix"]))
              for c in lam), "nothing wakes on outputs/ or athena-results/ (no loops)")

print("\nEngine Lambda: the API key for the briefs")
eng = next(v for v in ours.values() if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"])
check(eng["Properties"].get("ReservedConcurrentExecutions") == (aws["engine_max_runs"] or None),
      f"engine runs at once from settings ([aws] engine_max_runs = {aws['engine_max_runs']}: one run at a time, a second waits)")
evars = eng["Properties"]["Environment"]["Variables"]
check(evars.get("API_KEY_PARAMETER") == aws["api_key_parameter"] and evars.get("LLM_PROVIDER") == aws["briefs_llm_provider"]
      and json.loads(evars.get("OPTIONAL_STEPS", "[]")) == aws["engine_optional_steps"],
      "told the key's name (not the key), the provider and the optional steps, from settings")
check(evars.get("BRIEFS_STEP") == aws["briefs_step"] and aws["briefs_step"] not in aws["engine_steps"]
      and aws["briefs_step"] + " --dry-run" in aws["engine_steps"],
      "no automatic run calls the model: the steps only check the briefs (--dry-run); the real one is on request")
check(not any("sk-ant" in str(v) or "ANTHROPIC_API_KEY" in str(k) for k, v in evars.items()),
      "no API key in its settings (it reads it at run time)")
erole = eng["Properties"]["Role"]["Fn::GetAtt"][0]
ssm_stmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
             if any(r.get("Ref") == erole for r in v["Properties"].get("Roles", []))
             for st in v["Properties"]["PolicyDocument"]["Statement"]
             if any(a.startswith("ssm:") for a in actions_of(st))]
check(len(ssm_stmts) == 1 and actions_of(ssm_stmts[0]) == ["ssm:GetParameter"]
      and f"parameter{aws['api_key_parameter']}" in json.dumps(ssm_stmts[0]["Resource"]),
      "may read that one parameter, nothing else in Parameter Store, and never write it", ssm_stmts)

print("\nSchedule: a daily safety net for the engine")
scheds = t.find_resources("AWS::Scheduler::Schedule")
sc = next(iter(scheds.values()), {}).get("Properties", {})
engine_id = next(k for k, v in ours.items() if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"])
check(len(scheds) == 1 and sc.get("ScheduleExpression") == aws["engine_schedule"]
      and sc.get("ScheduleExpressionTimezone") == aws["engine_schedule_timezone"],
      f"one schedule, {aws['engine_schedule']} in {aws['engine_schedule_timezone']} (from settings)")
tg = sc.get("Target", {})
check(tg.get("Arn") == {"Fn::GetAtt": [engine_id, "Arn"]} and json.loads(tg.get("Input", "{}")) == {"trigger": "schedule"}
      and tg.get("RetryPolicy", {}).get("MaximumRetryAttempts") == 0,
      "wakes the engine Lambda with {\"trigger\": \"schedule\"}, no retries")
srole = tg.get("RoleArn", {}).get("Fn::GetAtt", [None])[0]
trust = t.find_resources("AWS::IAM::Role").get(srole, {}).get("Properties", {}).get("AssumeRolePolicyDocument", {})
check("scheduler.amazonaws.com" in json.dumps(trust) and "aws:SourceAccount" in json.dumps(trust),
      "its role is for EventBridge Scheduler, only on schedules in our own account")
sstmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
          if any(r.get("Ref") == srole for r in v["Properties"].get("Roles", []))
          for st in v["Properties"]["PolicyDocument"]["Statement"]]
check(bool(sstmts) and {a for st in sstmts for a in actions_of(st)} == {"lambda:InvokeFunction"}
      and all(engine_id in json.dumps(st["Resource"]) for st in sstmts),
      "and it may only start the engine, nothing else", sstmts)

engine_env = next(v for v in ours.values() if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"])
check(json.loads(engine_env["Properties"]["Environment"]["Variables"]["ENGINE_STEPS"]) == aws["engine_steps"],
      "runs the steps in [aws] engine_steps, in order")

print("\nSlack listener: one public address, signature checked, least privilege")
slk = {k: v for k, v in ours.items() if "SIGNING_SECRET_PARAMETER" in v["Properties"]["Environment"]["Variables"]}
slk_id, slk_fn = next(iter(slk.items()), (None, {"Properties": {"Environment": {"Variables": {}}}}))
sp = slk_fn["Properties"]
svars = sp["Environment"]["Variables"]
check(len(slk) == 1 and sp.get("Runtime") == "python3.13" and sp.get("Architectures") == ["arm64"]
      and sp.get("MemorySize") == aws["slack_memory_mb"] and sp.get("Timeout") == aws["slack_timeout_seconds"],
      "one function, Python 3.13 on arm64, memory and timeout from settings")
check(svars.get("SIGNING_SECRET_PARAMETER") == aws["slack_signing_secret_parameter"]
      and svars.get("BOT_TOKEN_PARAMETER") == aws["slack_bot_token_parameter"]
      and svars.get("CLICKS_PREFIX") == aws["slack_clicks_prefix"]
      and svars.get("MAX_AGE_SECONDS") == str(aws["slack_max_age_seconds"]),
      "told the secrets' names (not the secrets), where clicks go and the replay window, from settings")
check(not any(str(v).startswith(("xoxb-", "xapp-")) or "SECRET" in k and "PARAMETER" not in k for k, v in svars.items()),
      "no token or secret in its settings (read at run time)")
check(not any(c["LambdaFunctionArn"].get("Fn::GetAtt", [None])[0] == slk_id for c in lam),
      "never woken by the bucket: only by API Gateway")
lrole = sp.get("Role", {}).get("Fn::GetAtt", [None])[0]
lstmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
          if any(r.get("Ref") == lrole for r in v["Properties"].get("Roles", []))
          for st in v["Properties"]["PolicyDocument"]["Statement"]]
s3_stmts = [st for st in lstmts if any(a.startswith("s3:") for a in actions_of(st))]
s3_acts = {a for st in s3_stmts for a in actions_of(st)}
check(bool(s3_stmts) and all(a.startswith("s3:PutObject") or a == "s3:Abort*" for a in s3_acts)
      and all(f'/{aws["slack_clicks_prefix"]}*"' in json.dumps(st["Resource"]) for st in s3_stmts),
      f"may only write under {aws['slack_clicks_prefix']}: no reads, no lists, no deletes", sorted(s3_acts))
ssm_l = [st for st in lstmts if any(a.startswith("ssm:") for a in actions_of(st))]
res = json.dumps([st["Resource"] for st in ssm_l])
check(len(ssm_l) == 1 and actions_of(ssm_l[0]) == ["ssm:GetParameter"]
      and f"parameter{aws['slack_signing_secret_parameter']}" in res and f"parameter{aws['slack_bot_token_parameter']}" in res
      and aws["api_key_parameter"] not in res and "*" not in res,
      "may read its two secrets only (not the API key), and never write them", ssm_l)
check(not any(a not in ("ssm:GetParameter", "kms:GenerateDataKey") and not a.startswith(("s3:", "logs:", "xray:"))
              for st in lstmts for a in actions_of(st)),
      "nothing else in its role", [a for st in lstmts for a in actions_of(st)])
all_apis = t.find_resources("AWS::ApiGatewayV2::Api")
apis = {k: v for k, v in all_apis.items() if "Slack" in v["Properties"].get("Description", "")}
slack_api = next(iter(apis), None)
on_api = lambda kind, api: [v["Properties"] for v in t.find_resources(kind).values()   # noqa: E731
                            if v["Properties"].get("ApiId") == {"Ref": api}]
routes = [r["RouteKey"] for r in on_api("AWS::ApiGatewayV2::Route", slack_api)]
check(len(apis) == 1 and routes == ["POST /slack/actions"], "one Slack API, one route: POST /slack/actions", routes)
check(len(all_apis) == 1 + int(bool(aws.get("site"))) + int(ASK), "no other API but the site's search and the Ask box", sorted(all_apis))
stages = on_api("AWS::ApiGatewayV2::Stage", slack_api)
st0 = stages[0] if stages else {}
thr = st0.get("DefaultRouteSettings", {})
check(len(stages) == 1 and st0.get("StageName") == "$default" and st0.get("AutoDeploy") is True
      and thr.get("ThrottlingRateLimit") == aws["slack_rate_per_second"]
      and thr.get("ThrottlingBurstLimit") == aws["slack_burst"],
      f"rate limit {aws['slack_rate_per_second']}/s, burst {aws['slack_burst']} (a flood stops at the gateway)", thr)
fmt = st0.get("AccessLogSettings", {}).get("Format", "")
check("DestinationArn" in st0.get("AccessLogSettings", {}) and "$context.status" in fmt and "body" not in fmt.lower(),
      "every request in an access log (who, when, our answer), never the body")
perms = [v["Properties"] for v in t.find_resources("AWS::Lambda::Permission").values()
         if v["Properties"].get("FunctionName", {}).get("Fn::GetAtt", [None])[0] == slk_id]
api_id = next(iter(apis), None)
check(len(perms) == 1 and perms[0]["Principal"] == "apigateway.amazonaws.com"
      and api_id in json.dumps(perms[0].get("SourceArn")) and "/slack/actions" in json.dumps(perms[0].get("SourceArn")),
      "only this API's route may call the function", perms)
check({"SlackRequestUrl", "SlackListenerFunction"} <= set(t.find_outputs("*")),
      "prints the address for the Slack app after deploy")
check(aws["slack_clicks_prefix"].startswith(aws["state_prefix"])
      and engine_env["Properties"]["Environment"]["Variables"].get("CLICKS_PREFIX") == aws["slack_clicks_prefix"]
      and not any(c["Filter"]["Key"]["FilterRules"][0]["Value"].startswith(aws["state_prefix"]) for c in lam),
      "clicks land in state/ (the engine reads them), and nothing wakes on state/ (no run per click)")

if ASK:
    print("\nThe Ask box (26 Nov 2026): its own sign-in, its own API, a narrow role")
    asks = {k: v for k, v in ours.items() if "EXPORT_KEY" in v["Properties"]["Environment"]["Variables"]}
    ask_id, af = next(iter(asks.items()), (None, {}))
    ap = af.get("Properties", {})
    check(len(asks) == 1 and ap.get("Runtime") == "python3.13" and ap.get("Architectures") == ["arm64"]
          and ap.get("MemorySize") == aws["ask_memory_mb"] and ap.get("Timeout") == aws["ask_timeout_seconds"]
          and ap.get("ReservedConcurrentExecutions") == 1,
          "one function, sizes from settings, one run at a time (its counts and ledger never race)", ap.get("ReservedConcurrentExecutions"))
    aenv = ap.get("Environment", {}).get("Variables", {})
    check(aenv.get("EXPORT_KEY") == aws["outputs_prefix"] + "views_data.json" and aenv.get("KEY_PARAMETER") == aws["api_key_parameter"]
          and "ANTHROPIC_API_KEY" not in aenv, "told the export's and the key's names, never the key", sorted(aenv))
    arole = ap.get("Role", {}).get("Fn::GetAtt", [None])[0]
    ast_ = [st for v in t.find_resources("AWS::IAM::Policy").values()
            if any(r.get("Ref") == arole for r in v["Properties"].get("Roles", []))
            for st in v["Properties"]["PolicyDocument"]["Statement"]]
    aacts = [a for st in ast_ for a in actions_of(st)]
    atext = json.dumps(ast_)
    ask_state = SETTINGS["ask"]["usage_key"].split("{")[0]
    s3_res = json.dumps([st["Resource"] for st in ast_ if any(a.startswith("s3:GetObject") for a in actions_of(st))])
    put_res = json.dumps([st["Resource"] for st in ast_ if any(a.startswith("s3:PutObject") for a in actions_of(st))])
    check("s3:*" not in aacts and not any(a.startswith("s3:Delete") for a in aacts)
          and set(a for a in aacts if a.startswith("s3:")) == {"s3:GetObject", "s3:PutObject", "s3:ListBucket"},
          "no s3:*, no delete: read, write and list, nothing more", aacts)
    # every file the function touches is in reach, from its own list (held to the code by
    # ask_lambda_test.py). 4 Dec 2026: "state/ask/usage-*" left out the blocked list and the ledger,
    # and the old checks here passed on it (they looked for that same prefix)
    import fnmatch
    import importlib.util
    aspec = importlib.util.spec_from_file_location("ask_handler", REPO / "infra" / "lambdas" / "ask" / "handler.py")
    ask_handler = importlib.util.module_from_spec(aspec)
    aspec.loader.exec_module(ask_handler)
    aneed = ask_handler.files()

    def areach(action):
        return [x for st in ast_ if action in actions_of(st) for x in json.dumps(st["Resource"]).split('"') if x.startswith("/")]
    for action, kind in (("s3:GetObject", "read"), ("s3:PutObject", "write")):
        gap = [k for k in aneed[kind] if not any(fnmatch.fnmatchcase("/" + k, pat) for pat in areach(action))]
        check(not gap, f"may {kind} every file the function {kind}s ({len(aneed[kind])}, from handler.files())", gap)
    check("/" + aws["inputs_prefix"] not in s3_res and "/" + aws["outputs_prefix"] + '*"' not in s3_res
          and "/" + aws["outputs_prefix"] not in put_res and "/" + aws["inputs_prefix"] not in put_res,
          "no inputs, nothing else in outputs/, never writes outputs/", (s3_res, put_res))
    check(not any(fnmatch.fnmatchcase("/" + SETTINGS["ask"]["blocked_key"], pat) for pat in areach("s3:PutObject")),
          "can't write the blocked list: a login can't switch itself back on", put_res)
    lists = [st for st in ast_ if any(a.startswith("s3:List") for a in actions_of(st))]
    lprefixes = lists[0].get("Condition", {}).get("StringLike", {}).get("s3:prefix", []) if len(lists) == 1 else []
    check(len(lists) == 1 and actions_of(lists[0]) == ["s3:ListBucket"]
          and all(any(fnmatch.fnmatchcase(k, pat) for pat in lprefixes) for k in aneed["read"] if not k.startswith(aws["outputs_prefix"]))
          and not any(pat.endswith("/*") and pat.count("/") <= 1 for pat in lprefixes),
          "lists only the files it reads in state/ask/, never the bucket's file names (a missing file reads as missing)", lists)
    akms = sorted(a for st in ast_ for a in actions_of(st) if a.startswith("kms:"))
    check(akms == ["kms:Decrypt", "kms:GenerateDataKey"], "the key: decrypt and a data key, for S3 to use (nothing else)", akms)
    assm = [st for st in ast_ if any(a.startswith("ssm:") for a in actions_of(st))]
    check(len(assm) == 1 and actions_of(assm[0]) == ["ssm:GetParameter"] and aws["api_key_parameter"] in json.dumps(assm[0]["Resource"]),
          "may read the API key, nothing else in Parameter Store", assm)
    check(not any(a.startswith(("bedrock:", "lambda:", "iam:", "cognito")) for a in aacts),
          "can't call Bedrock, start a function, change a role or a login", aacts)
    ask_api = next((k for k, v in all_apis.items() if "Ask box" in v["Properties"].get("Description", "")), None)
    cors = all_apis.get(ask_api, {}).get("Properties", {}).get("CorsConfiguration", {})
    check(cors.get("AllowOrigins") == ["https://" + aws["site_domain"]] and cors.get("AllowMethods") == ["POST"],
          "a browser may call it from the demo site only, POST only", cors)
    aroutes = on_api("AWS::ApiGatewayV2::Route", ask_api)
    check([r["RouteKey"] for r in aroutes] == ["POST /ask"] and all(r.get("AuthorizationType") == "JWT" for r in aroutes),
          "one route, POST /ask, behind the sign-in (JWT)", aroutes)
    auths = on_api("AWS::ApiGatewayV2::Authorizer", ask_api)
    jwt = auths[0].get("JwtConfiguration", {}) if auths else {}
    check(len(auths) == 1 and auths[0].get("AuthorizerType") == "JWT" and "cognito-idp" in json.dumps(jwt.get("Issuer"))
          and len(jwt.get("Audience", [])) == 1, "the gateway trusts the CS team's pool, for the cockpit's client only", auths)
    astg = on_api("AWS::ApiGatewayV2::Stage", ask_api)
    athr = astg[0].get("DefaultRouteSettings", {}) if astg else {}
    afmt = astg[0].get("AccessLogSettings", {}).get("Format", "") if astg else ""
    check(athr.get("ThrottlingRateLimit") == aws["ask_rate_per_second"] and athr.get("ThrottlingBurstLimit") == aws["ask_burst"]
          and "$context.status" in afmt and "body" not in afmt.lower(),
          "throttled at the gateway; an access log without the body (the question)", athr)
    pools = list(t.find_resources("AWS::Cognito::UserPool").values())
    pp = pools[0]["Properties"] if pools else {}
    check(len(pools) == 1 and pp.get("AdminCreateUserConfig", {}).get("AllowAdminCreateUserOnly") is True
          and any(a.get("Name") == "person" for a in pp.get("Schema", [])),
          "one user pool, no sign-up (the admin makes each login), with the person it sees", pp.get("AdminCreateUserConfig"))
    tclients = [v["Properties"] for v in t.find_resources("AWS::Cognito::UserPoolClient").values()]
    scoped = [c for c in tclients if "email" in c.get("AllowedOAuthScopes", [])]
    check(scoped and all({"email", "email_verified"} <= set(c.get("ReadAttributes", ["email", "email_verified"])) for c in scoped),
          "a client asking for the email scope may read email and email_verified (else every sign-in is invalid_grant, 4 Dec 2026)",
          [c.get("ReadAttributes") for c in scoped])
    invite = pp.get("AdminCreateUserConfig", {}).get("InviteMessageTemplate", {})
    ibody = json.dumps(invite.get("EmailMessage", ""))
    check(f"https://{aws['site_domain']}/#ask" in ibody and "{username}" in ibody and "{####}" in ibody
          and "{site}" not in ibody and "{days}" not in ibody and invite.get("EmailSubject") == SETTINGS["ask"]["invite_subject"],
          "the invitation says where to go (the Ask tab), with the username and temporary password (4 Dec 2026)", invite)
    check(pp.get("Policies", {}).get("PasswordPolicy", {}).get("TemporaryPasswordValidityDays") == SETTINGS["ask"]["temp_password_days"],
          f"its temporary password lasts [ask] temp_password_days ({SETTINGS['ask']['temp_password_days']})")
    clients = list(t.find_resources("AWS::Cognito::UserPoolClient").values())
    cp = clients[0]["Properties"] if clients else {}
    check(len(clients) == 1 and cp.get("GenerateSecret") is False and cp.get("AllowedOAuthFlows") == ["code"]
          and "custom:person" not in cp.get("WriteAttributes", []) and "custom:person" in cp.get("ReadAttributes", [])
          and cp.get("CallbackURLs") == ["https://" + aws["site_domain"] + "/"],
          "the cockpit's client: code flow with PKCE, no secret; reads whose page, can't change it", cp)
    eng_vars = next((v["Properties"]["Environment"]["Variables"] for v in ours.values()
                     if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"]), {})
    check({"ASK_URL", "ASK_CLIENT_ID", "ASK_LOGIN_URL", "ASK_REDIRECT"} <= set(eng_vars)
          and eng_vars.get("ASK_REDIRECT") == "https://" + aws["site_domain"] + "/",
          "the engine is told where the pages ask and sign in, straight from this deploy (no copying)", sorted(eng_vars))
    check({"AskUrl", "AskUserPoolId", "AskClientId", "AskLoginUrl"} <= set(t.find_outputs("*")),
          "prints the Ask box's address, pool, client and sign-in page after deploy")

if ASK:
    print("\nThe admin side (30 Nov 2026): its own stack, one login with MFA, a narrow role")
    adm = SETTINGS["admin"]
    saved_email = adm.get("email")
    adm["email"] = "admin@example.com"         # the real one lives in settings.local.toml, never here
    try:
        app2 = cdk.App()
        env2 = cdk.Environment(account=str(aws["account_id"]), region=aws["region"])
        d2 = DataStack(app2, "TestAdminData", env=env2)
        ta = Template.from_stack(AdminStack(app2, "TestAdmin", data=d2, admin_email="admin@example.com", env=env2))
        td = Template.from_stack(d2)
    finally:
        if saved_email is None:
            adm.pop("email", None)
        else:
            adm["email"] = saved_email
    page = f"http://localhost:{adm['page_port']}"
    apools = list(ta.find_resources("AWS::Cognito::UserPool").values())
    app_ = apools[0]["Properties"] if apools else {}
    check(len(apools) == 1 and app_.get("AdminCreateUserConfig", {}).get("AllowAdminCreateUserOnly") is True
          and app_.get("MfaConfiguration") == "ON" and app_.get("EnabledMfas") == ["SOFTWARE_TOKEN_MFA"],
          "its own pool: no sign-up, MFA every time, an authenticator app (no SMS)", app_.get("MfaConfiguration"))
    users = list(ta.find_resources("AWS::Cognito::UserPoolUser").values())
    check(len(users) == 1 and users[0]["Properties"].get("Username") == "admin@example.com",
          "one login, the admin's, from settings.local (the repo never holds the address)", users)
    aclients = list(ta.find_resources("AWS::Cognito::UserPoolClient").values())
    acp = aclients[0]["Properties"] if aclients else {}
    check(len(aclients) == 1 and acp.get("GenerateSecret") is False and acp.get("AllowedOAuthFlows") == ["code"]
          and acp.get("CallbackURLs") == [page + "/"],
          "the page's client: code flow with PKCE, back to the laptop page only", acp.get("CallbackURLs"))
    roles_ = ta.find_resources("AWS::IAM::Role")
    arole_id, arole = next(((k, v) for k, v in roles_.items() if v["Properties"].get("RoleName") == adm["role_name"]), (None, {}))
    check(arole_id is not None, f"its role has the fixed name {adm['role_name']} (the bucket names it)", list(roles_))
    afns = list(ta.find_resources("AWS::Lambda::Function").values())
    afp = next((f["Properties"] for f in afns if f["Properties"].get("Handler") == "handler.handler"), {})
    check(afp.get("ReservedConcurrentExecutions") == 1 and afp.get("Role", {}).get("Fn::GetAtt", [None])[0] == arole_id
          and "ANTHROPIC_API_KEY" not in json.dumps(afp) and "KEY_PARAMETER" not in json.dumps(afp),
          "one function, one run at a time, that role, no API key", afp.get("ReservedConcurrentExecutions"))
    adst = [st for v in ta.find_resources("AWS::IAM::Policy").values()
            if any(r.get("Ref") == arole_id for r in v["Properties"].get("Roles", []))
            for st in v["Properties"]["PolicyDocument"]["Statement"]]
    aact = [a for st in adst for a in actions_of(st)]
    mine = adm["logins_key"].rsplit("/", 1)[0] + "/"
    puts = json.dumps([st["Resource"] for st in adst if "s3:PutObject" in actions_of(st)])
    check(set(a for a in aact if a.startswith("s3:")) == {"s3:GetObject", "s3:PutObject", "s3:ListBucket"},
          "S3: read, write, list; never delete (the audit log can't be erased by it)", aact)
    check("/" + mine + '*"' in puts and SETTINGS["ask"]["blocked_key"] in puts and puts.count('"/') == 2
          and "usage" not in puts and aws["outputs_prefix"] not in puts,
          "writes its own folder and the blocked list only: never the counts, never outputs/", puts)
    # every file the function touches (its own list, held to the code by admin_lambda_test.py) is
    # in reach: 30 Nov 2026, "state/ask/usage-*" left out the blocked list and the Ask box's ledger
    import fnmatch
    import importlib.util
    spec = importlib.util.spec_from_file_location("admin_handler", REPO / "infra" / "lambdas" / "admin" / "handler.py")
    admin_handler = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(admin_handler)
    need = admin_handler.files()

    def reach(action):
        return [s for st in adst if action in actions_of(st) for s in json.dumps(st["Resource"]).split('"') if s.startswith("/")]
    for action, kind in (("s3:GetObject", "read"), ("s3:PutObject", "write")):
        gap = [k for k in need[kind] if not any(fnmatch.fnmatchcase("/" + k, pat) for pat in reach(action))]
        check(not gap, f"may {kind} every file the function {kind}s ({len(need[kind])}, from handler.files())", gap)
    lst = next((st for st in adst if "s3:ListBucket" in actions_of(st)), {})
    prefixes = lst.get("Condition", {}).get("StringLike", {}).get("s3:prefix", [])
    gap = [k for k in need["read"] if not any(fnmatch.fnmatchcase(k, pat) for pat in prefixes)]
    check(not gap, "...and may list each one, so a file not written yet reads as missing, not denied", gap)
    check(sorted(a for a in aact if a.startswith("cognito")) == sorted(
          ["cognito-idp:AdminCreateUser", "cognito-idp:AdminDisableUser", "cognito-idp:AdminEnableUser",
           "cognito-idp:AdminUserGlobalSignOut", "cognito-idp:ListUsers"]),
          "logins: make, switch off and on, sign out, list; never delete or set a password", aact)
    inv = [st for st in adst if "lambda:InvokeFunction" in actions_of(st)]
    check(len(inv) == 1 and "RunEngine" in json.dumps(inv[0]["Resource"]),
          "may start the engine (the briefs), no other function", inv)
    check(not any(a.startswith(("ssm:", "bedrock:", "iam:", "kms:Encrypt", "s3:Delete")) or a.endswith("*") for a in aact),
          "no secret, no model, no role changes, no wildcards", aact)
    aapis = ta.find_resources("AWS::ApiGatewayV2::Api")
    acors = next(iter(aapis.values()), {}).get("Properties", {}).get("CorsConfiguration", {})
    check(len(aapis) == 1 and acors.get("AllowOrigins") == [page] and acors.get("AllowMethods") == ["POST"],
          "one API; a browser may call it from the laptop page only", acors)
    aroutes = [v["Properties"] for v in ta.find_resources("AWS::ApiGatewayV2::Route").values()]
    check([r["RouteKey"] for r in aroutes] == ["POST /admin"] and all(r.get("AuthorizationType") == "JWT" for r in aroutes),
          "one route, POST /admin, behind the admin's sign-in", aroutes)
    aauth = [v["Properties"] for v in ta.find_resources("AWS::ApiGatewayV2::Authorizer").values()]
    check(len(aauth) == 1 and "TestAdminData" not in json.dumps(aauth[0].get("JwtConfiguration", {}).get("Issuer")),
          "the gateway trusts the admin's own pool, not the CS team's", aauth)
    astg = [v["Properties"] for v in ta.find_resources("AWS::ApiGatewayV2::Stage").values()]
    afmt2 = astg[0].get("AccessLogSettings", {}).get("Format", "") if astg else ""
    check(astg and astg[0].get("DefaultRouteSettings", {}).get("ThrottlingRateLimit") == adm["rate_per_second"]
          and "body" not in afmt2.lower() and "$context.status" in afmt2,
          "throttled; an access log without the body (it holds reviewers' addresses)", astg)
    rules = [v["Properties"] for v in ta.find_resources("AWS::Events::Rule").values()]
    check(len(rules) == 1 and rules[0].get("ScheduleExpression") == f"cron({adm['expire_cron']})",
          "a daily rule switches off logins past their date", rules)
    check(all(g["Properties"].get("RetentionInDays") == 30 for g in ta.find_resources("AWS::Logs::LogGroup").values()),
          "its logs kept 30 days")
    check({"AdminApiUrl", "AdminClientId", "AdminLoginUrl", "AdminRedirect"} <= set(ta.find_outputs("*")),
          "prints what the laptop page needs (addresses and an ID, nothing secret)")
    dexempt = json.dumps([st for v in td.find_resources("AWS::S3::BucketPolicy").values()
                          for st in v["Properties"]["PolicyDocument"]["Statement"] if st.get("Sid") == "DenyDataToAnyoneElse"])
    check(f"role/{adm['role_name']}" in dexempt, "the data bucket exempts it by name (no loop between the stacks)")

print("\nData perimeter: the bucket refuses everyone but our roles and the admin")
bp = next((v for v in t.find_resources("AWS::S3::BucketPolicy").values()
           if v["Properties"].get("Bucket") == {"Ref": data_id}), {}).get("Properties", {})
stmts = {st.get("Sid"): st for st in bp.get("PolicyDocument", {}).get("Statement", [])}
outside, others = stmts.get("DenyOutsideThisAccount", {}), stmts.get("DenyDataToAnyoneElse", {})
check(outside.get("Effect") == "Deny" and outside.get("Principal") == {"AWS": "*"} and outside.get("Action") == "s3:*"
      and outside.get("Condition", {}).get("StringNotEquals", {}).get("aws:PrincipalAccount") == str(aws["account_id"]),
      "refuses any identity outside this account, for everything", outside)
check(outside.get("Condition", {}).get("BoolIfExists", {}).get("aws:PrincipalIsAWSService") == "false"
      and others.get("Condition", {}).get("BoolIfExists", {}).get("aws:PrincipalIsAWSService") == "false",
      "AWS services acting for the bucket (lifecycle rules) aren't caught by it")
acts = actions_of(others) if others else []
check(others.get("Effect") == "Deny" and {"s3:GetObject*", "s3:PutObject*", "s3:DeleteObject*", "s3:ListBucket*"} <= set(acts),
      "refuses reading, writing, deleting and listing the data to anyone not exempt", acts)
check(not any(a.startswith(("s3:PutBucket", "s3:DeleteBucket", "s3:GetBucket")) or a == "s3:*" for a in acts),
      "leaves the bucket's own settings to admins, so a mistake can always be fixed (no lockout)", acts)
exempt = others.get("Condition", {}).get("ArnNotLike", {}).get("aws:PrincipalArn", [])
exempt_text = json.dumps(exempt)
role_ids = {}
for k, v in ours.items():
    var = v["Properties"]["Environment"]["Variables"]
    kind = ("check" if "REPORTS_PREFIX" in var else "engine" if "ENGINE_STEPS" in var
            else "search" if "TOP_K" in var else "ask" if "EXPORT_KEY" in var else "slack")
    role_ids[kind] = v["Properties"]["Role"]["Fn::GetAtt"][0]
role_ids["crawler"] = crole
ADMIN_ON = ASK and bool(SETTINGS["admin"].get("email"))    # the admin stack is deployed (settings.local)
check(len(exempt) == 4 + int(ASK) + int(ADMIN_ON) + len(aws["admin_role_names"]) + len(aws["break_glass_users"])
      and all(rid in exempt_text for k, rid in role_ids.items() if k != "search"),
      "exempt: the check, engine, Slack listener and crawler roles (and the Ask box's, when on)", sorted(role_ids))
check((f"role/{SETTINGS['admin']['role_name']}" in exempt_text) == ADMIN_ON,
      "...the admin function's by name only when the admin side is on (an Ask box and an admin address)")
check("search" not in role_ids or role_ids["search"] not in exempt_text,
      "...never the public search's role: the bucket refuses it everything, whatever its policy says")
check(all(f"role/*{n}" in exempt_text for n in aws["admin_role_names"])
      and all(f"user/{n}" in exempt_text for n in aws["break_glass_users"])
      and "ScheduleRole" not in exempt_text,
      "...plus the admin from settings and the break-glass user; nobody else (not even the schedule)", exempt)

print("\nOur own KMS key: two locks on the data, no lockout")
key = keys.get(key_id, {})
kp = key.get("Properties", {})
check(len(keys) == 1, "one key", len(keys))
check(kp.get("EnableKeyRotation") is True, "rotated yearly by AWS (old data stays readable)")
check(kp.get("PendingWindowInDays") == aws["kms_deletion_window_days"]
      and key.get("DeletionPolicy") == "Retain" and key.get("UpdateReplacePolicy") == "Retain",
      "kept if the stack is deleted; a deletion waits the days in settings (data without its key is lost)",
      (kp.get("PendingWindowInDays"), key.get("DeletionPolicy")))
aliases = [v["Properties"] for v in t.find_resources("AWS::KMS::Alias").values()]
check(len(aliases) == 1 and aliases[0].get("AliasName") == aws["kms_key_alias"]
      and aliases[0].get("TargetKeyId") == {"Fn::GetAtt": [key_id, "Arn"]},
      "a readable name from settings ([aws] kms_key_alias)", aliases)
kstmts = kp.get("KeyPolicy", {}).get("Statement", [])
root = [st for st in kstmts if st.get("Effect") == "Allow" and st.get("Action") == "kms:*"
        and ":root" in json.dumps(st.get("Principal"))]
check(len(root) == 1, "the account may manage it through IAM, so the admin can always fix it (no lockout)", kstmts)
deny = next((st for st in kstmts if st.get("Sid") == "DenyUseOutsideS3"), {})
dacts = actions_of(deny) if deny else []
cond = deny.get("Condition", {})
check(deny.get("Effect") == "Deny" and {"kms:Decrypt", "kms:GenerateDataKey*"} <= set(dacts)
      and cond.get("StringNotEquals", {}).get("kms:ViaService") == f"s3.{aws['region']}.amazonaws.com",
      "refuses decrypting or making data keys except through S3 (a stolen role key can't decrypt directly)", deny)
check(not any(a.startswith(("kms:Put", "kms:Enable", "kms:Disable", "kms:Schedule", "kms:Cancel")) or a == "kms:*"
              for a in dacts),
      "never denies managing the key (policy, rotation, deletion): no lockout", dacts)
kexempt = json.dumps(cond.get("ArnNotLike", {}).get("aws:PrincipalArn", []))
check(all(f"role/*{n}" in kexempt for n in aws["admin_role_names"])
      and all(f"user/{n}" in kexempt for n in aws["break_glass_users"])
      and cond.get("BoolIfExists", {}).get("aws:PrincipalIsAWSService") == "false",
      "...except the admins, and AWS services acting for the key", cond)
role_kms = {}
for v in t.find_resources("AWS::IAM::Policy").values():
    for r_ in v["Properties"].get("Roles", []):
        for st in v["Properties"]["PolicyDocument"]["Statement"]:
            if any(a.startswith("kms:") for a in actions_of(st)):
                role_kms.setdefault(r_.get("Ref"), []).append(st)
check(all(rid in role_kms for k, rid in role_ids.items() if k != "search"),
      "the check, engine, Slack listener and crawler roles may use the key (through S3)", sorted(role_kms))
check("search" not in role_ids or role_ids["search"] not in role_kms,
      "the public search's role has no key permission at all", sorted(role_kms))
check(all(st.get("Resource") == {"Fn::GetAtt": [key_id, "Arn"]} for sts in role_kms.values() for st in sts),
      "each role's key permission is for this key only, never kms on *", role_kms)
check([a for st in role_kms.get(role_ids["slack"], []) for a in actions_of(st)] == ["kms:GenerateDataKey"],
      "the Slack listener can encrypt its clicks but not decrypt anything",
      [actions_of(st) for st in role_kms.get(role_ids["slack"], [])])
check(srole not in role_kms, "the schedule role has no key permission at all")
check("DataKeyArn" in t.find_outputs("*"), "prints the key's ARN after deploy")

print("\nCost Anomaly Detection: an email when a day's spend jumps")
monitors = [v["Properties"] for v in t.find_resources("AWS::CE::AnomalyMonitor").values()]
subs = [v["Properties"] for v in t.find_resources("AWS::CE::AnomalySubscription").values()]
if aws.get("cost_alert_email"):
    spec = json.loads(monitors[0].get("MonitorSpecification", "{}")) if monitors else {}
    check(len(monitors) == 1 and monitors[0].get("MonitorType") == "CUSTOM"
          and spec == {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [str(aws["account_id"])]}},
          "one custom monitor for this account (doesn't clash with AWS's default services monitor)", monitors)
    th = json.loads(subs[0].get("ThresholdExpression", "{}")) if subs else {}
    check(len(subs) == 1 and subs[0].get("Frequency") == "DAILY"
          and subs[0].get("Subscribers") == [{"Type": "EMAIL", "Address": aws["cost_alert_email"]}]
          and th.get("Dimensions", {}).get("Key") == "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
          and th["Dimensions"].get("Values") == [str(aws["cost_alert_threshold_usd"])],
          "a daily email to the address in settings, from the threshold in settings", subs)
else:
    check(not monitors and not subs, "no address in settings.local.toml: no monitor (nothing half-built)")
import subprocess                                              # noqa: E402
tracked = subprocess.run(["git", "-C", str(REPO), "show", "HEAD:settings.toml"], capture_output=True, text=True).stdout
check(not tracked or 'cost_alert_email = ""' in tracked,
      "the address isn't in settings.toml (a public repo): only in the git-ignored settings.local.toml")

print("\nRun alerts (28 Nov 2026): an email when a run fails or nears its limits")
topics = t.find_resources("AWS::SNS::Topic")
alarms = {k: v["Properties"] for k, v in t.find_resources("AWS::CloudWatch::Alarm").items()}
if aws.get("cost_alert_email"):
    tsubs = [v["Properties"] for v in t.find_resources("AWS::SNS::Subscription").values()]
    check(len(topics) == 1 and len(tsubs) == 1 and tsubs[0].get("Protocol") == "email"
          and tsubs[0].get("Endpoint") == aws["cost_alert_email"], "one topic, emailing the cost alert's address", tsubs)
    tpol = json.dumps(t.find_resources("AWS::SNS::TopicPolicy"))
    check("aws:SecureTransport" in tpol, "the topic refuses plain HTTP", tpol[:200])
    def alarm_on(fn_kind):
        return [a for a in alarms.values() if a.get("MetricName") == "Errors"
                and fn_kind in json.dumps(a.get("Dimensions", []))]
    check(len(alarm_on("RunEngine")) == 1 and len(alarm_on("CheckInputs")) == 1,
          "an alarm on the engine's and the check's errors", sorted(alarms))
    errs = alarm_on("RunEngine") + alarm_on("CheckInputs")
    check(all(a.get("Threshold") == 1 and a.get("ComparisonOperator") == "GreaterThanOrEqualToThreshold"
              and a.get("TreatMissingData") == "notBreaching" and a.get("Period") == 3600 for a in errs),
          "...each on the first failure in an hour; no run is not a failure", errs)
    filters = [v["Properties"] for v in t.find_resources("AWS::Logs::MetricFilter").values()]
    check(len(filters) == 1 and "BUDGET" in filters[0].get("FilterPattern", "") and "WARNING" in filters[0]["FilterPattern"]
          and filters[0]["MetricTransformations"][0]["MetricName"] == "BudgetWarnings",
          "the engine's log is watched for its BUDGET WARNING line", filters)
    near = [a for a in alarms.values() if a.get("MetricName") == "BudgetWarnings"]
    check(len(near) == 1 and near[0].get("Threshold") == 1, "...and an alarm when one appears", near)
    check(len(alarms) == 3 and all(len(a.get("AlarmActions", [])) == 1 and "RunAlerts" in json.dumps(a["AlarmActions"])
                                   for a in alarms.values()), "all three alarms email through the topic, nothing else", alarms)
    eng_env = next((v["Properties"]["Environment"]["Variables"] for v in ours.values()
                    if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"]), {})
    check(eng_env.get("BUDGET_SHARE") == str(aws["budget_share"]), "the engine warns at [aws] budget_share", eng_env.get("BUDGET_SHARE"))
else:
    check(not topics and not alarms, "no address in settings.local.toml: no topic, no alarms (nothing half-built)")

print("\nGuardDuty: kept after its trial, only the plans this stack needs")
dets = t.find_resources("AWS::GuardDuty::Detector")
if aws.get("guardduty"):
    feats = {f["Name"]: f["Status"] for f in next(iter(dets.values()), {}).get("Properties", {}).get("Features", [])}
    check(len(dets) == 1, "one detector ([aws] guardduty = true)", len(dets))
    check(feats.get("S3_DATA_EVENTS") == "ENABLED" and feats.get("LAMBDA_NETWORK_LOGS") == "ENABLED",
          "watches the bucket's data events and the Lambdas' network activity", feats)
    check(all(feats.get(n) == "DISABLED" for n in ("EKS_AUDIT_LOGS", "EBS_MALWARE_PROTECTION",
                                                   "RDS_LOGIN_EVENTS", "RUNTIME_MONITORING")),
          "plans for services we don't run are off, so they can't add cost", feats)
else:
    check(not dets, "[aws] guardduty = false: no detector (switched off, nothing charged)")

print("\nIAM Access Analyzer: anything reachable from outside the account")
analyzers = [v["Properties"] for v in t.find_resources("AWS::AccessAnalyzer::Analyzer").values()]
check(len(analyzers) == 1 and analyzers[0].get("Type") == "ACCOUNT"
      and analyzers[0].get("AnalyzerName") == aws["access_analyzer_name"]
      and "AnalyzerConfiguration" not in analyzers[0],
      "one free external-access analyzer for this account, named from settings (not the paid unused-access kind)",
      analyzers)
check("AccessAnalyzerArn" in t.find_outputs("*"), "prints its ARN after deploy")

print("\nPublic demo site: CloudFront in front of a private bucket of its own")
from data_stack import SITE_CSP                         # noqa: E402
dists = t.find_resources("AWS::CloudFront::Distribution")
if aws.get("site"):
    site_id, site = next(iter(site_buckets.items()), (None, {}))
    sp = site.get("Properties", {})
    check(site_id and site_id != data_id, "its own bucket, never the data bucket")
    check(sp.get("PublicAccessBlockConfiguration") == {"BlockPublicAcls": True, "BlockPublicPolicy": True,
                                                       "IgnorePublicAcls": True, "RestrictPublicBuckets": True}
          and sp.get("OwnershipControls") == {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]},
          "private: all four public-access blocks on, ACLs off (the bucket itself is never public)", sp)
    check(sp.get("BucketEncryption", {}).get("ServerSideEncryptionConfiguration", [{}])[0]
          .get("ServerSideEncryptionByDefault", {}).get("SSEAlgorithm") == "AES256"
          and "BucketName" not in sp and site.get("DeletionPolicy") == "Retain",
          "S3-managed encryption (CloudFront gets no grant on our data key), name left to AWS, kept", sp.get("BucketEncryption"))
    sbp = next((v for v in t.find_resources("AWS::S3::BucketPolicy").values()
                if v["Properties"].get("Bucket") == {"Ref": site_id}), {}).get("Properties", {})
    sst = sbp.get("PolicyDocument", {}).get("Statement", [])
    allows = [st for st in sst if st.get("Effect") == "Allow"]
    check(len(allows) == 1 and allows[0].get("Principal") == {"Service": "cloudfront.amazonaws.com"}
          and actions_of(allows[0]) == ["s3:GetObject"] and "AWS:SourceArn" in json.dumps(allows[0].get("Condition"))
          and (len(dists) == 1 and next(iter(dists)) in json.dumps(allows[0].get("Condition"))),
          "its only reader: CloudFront, for this one distribution (origin access control), GetObject only", allows)
    check(any(st.get("Effect") == "Deny" and st.get("Condition") == {"Bool": {"aws:SecureTransport": "false"}} for st in sst),
          "plain HTTP refused", sst)
    walls = [st for st in sst if st.get("Sid") == "DenyWritesToAnyoneElse"]
    wall_text = json.dumps(walls)
    check(walls and walls[0]["Effect"] == "Deny" and {"s3:PutObject*", "s3:DeleteObject*"} <= set(actions_of(walls[0]))
          and role_ids["engine"] in wall_text and all(f"role/*{n}" in wall_text for n in aws["admin_role_names"])
          and not any(role_ids[k] in wall_text for k in ("check", "slack", "crawler", "search")),
          "its own perimeter: only the engine and the admins may write or delete a page", walls)
    dist = next(iter(dists.values()), {}).get("Properties", {}).get("DistributionConfig", {})
    beh = dist.get("DefaultCacheBehavior", {})
    origin = next((o for o in dist.get("Origins", []) if "OriginAccessControlId" in o), {})   # the bucket's
    check(dist.get("DefaultRootObject") == "index.html" and beh.get("ViewerProtocolPolicy") == "redirect-to-https"
          and sorted(beh.get("AllowedMethods", [])) == ["GET", "HEAD"],
          "opens on index.html, HTTPS only (HTTP is redirected), read-only methods", beh)
    oacs = t.find_resources("AWS::CloudFront::OriginAccessControl")
    oac = next(iter(oacs.values()), {}).get("Properties", {}).get("OriginAccessControlConfig", {})
    check(len(oacs) == 1 and oac.get("SigningBehavior") == "always" and oac.get("OriginAccessControlOriginType") == "s3"
          and "OriginAccessControlId" in origin and site_id in json.dumps(origin.get("DomainName")),
          "the bucket is reached through an origin access control (signed requests), not a public website", origin)
    check(dist.get("PriceClass") == aws["site_price_class"], f"price class from settings ({aws['site_price_class']})")
    rhps = t.find_resources("AWS::CloudFront::ResponseHeadersPolicy")
    sec = next(iter(rhps.values()), {}).get("Properties", {}).get("ResponseHeadersPolicyConfig", {}).get("SecurityHeadersConfig", {})
    check(len(rhps) == 1 and next(iter(rhps)) in json.dumps(beh.get("ResponseHeadersPolicyId"))
          and sec.get("StrictTransportSecurity", {}).get("AccessControlMaxAgeSec") == 31536000
          and sec.get("FrameOptions", {}).get("FrameOption") == "DENY" and sec.get("ContentTypeOptions", {}).get("Override")
          and (sec.get("ContentSecurityPolicy", {}).get("ContentSecurityPolicy") == SITE_CSP if not ASK else True),
          "security headers on every page: HSTS a year, no framing, no MIME guessing, the content policy", sec)
    if ASK:     # the Ask box (26 Nov 2026): the pages may also call its API and its sign-in page, nothing else
        csp_text = json.dumps(sec.get("ContentSecurityPolicy", {}).get("ContentSecurityPolicy"))
        head, tail = SITE_CSP.split("connect-src 'self'")
        check(json.dumps(head)[1:-1] in csp_text and json.dumps(tail)[1:-1] in csp_text and "AskApi" in csp_text
              and "amazoncognito.com" in csp_text and csp_text.count("connect-src") == 1,
              "...and with the Ask box on, the pages may also call its API and its sign-in page, nothing else", csp_text[:300])
    check("frame-ancestors 'none'" in SITE_CSP and "default-src 'none'" in SITE_CSP and "form-action 'none'" in SITE_CSP,
          "the content policy starts from nothing allowed, and no form posts anywhere")
    estmts = [st for v in t.find_resources("AWS::IAM::Policy").values()
              if any(r.get("Ref") == role_ids["engine"] for r in v["Properties"].get("Roles", []))
              for st in v["Properties"]["PolicyDocument"]["Statement"]]
    on_site = [st for st in estmts if site_id in json.dumps(st.get("Resource"))]
    site_acts = sorted({a for st in on_site for a in actions_of(st)})
    check(on_site and any(a.startswith("s3:PutObject") for a in site_acts) and "s3:ListBucket" in site_acts
          and not any(a.startswith(("s3:Get", "s3:Delete")) or a == "s3:*" for a in site_acts),
          "the engine may write pages and list their names there; never read or delete", site_acts)
    others_on_site = [st for v in t.find_resources("AWS::IAM::Policy").values()
                      if not any(r.get("Ref") == role_ids["engine"] for r in v["Properties"].get("Roles", []))
                      for st in v["Properties"]["PolicyDocument"]["Statement"] if site_id in json.dumps(st.get("Resource"))]
    check(not others_on_site, "no other role has any right on the site bucket", others_on_site)
    eenv = ours[next(k for k, v in ours.items() if "ENGINE_STEPS" in v["Properties"]["Environment"]["Variables"])]
    ev = eenv["Properties"]["Environment"]["Variables"]
    check(ev.get("SITE_BUCKET") == {"Ref": site_id} and ev.get("SITE_FOLDER") == aws["site_folder"]
          and ev.get("SITE_CACHE_SECONDS") == str(aws["site_cache_seconds"]),
          "the engine is told the site bucket, folder and cache time (from settings)", {k: ev.get(k) for k in ("SITE_BUCKET", "SITE_FOLDER", "SITE_CACHE_SECONDS")})
    check({"SiteUrl", "SiteBucket"} <= set(t.find_outputs("*")), "prints the site's address after deploy")
    check("roles.py --site" in aws["engine_steps"], "the engine builds the sandbox pages each run (roles.py --site)")

    print("\nPublic search: /search on the site's address, a function with no data access")
    srch = {k: v for k, v in ours.items() if "TOP_K" in v["Properties"]["Environment"]["Variables"]}
    s_id, s_fn = next(iter(srch.items()), (None, {"Properties": {"Environment": {"Variables": {}}}}))
    fp = s_fn["Properties"]
    fv = fp["Environment"]["Variables"]
    check(len(srch) == 1 and fp.get("Runtime") == "python3.13" and fp.get("Architectures") == ["arm64"]
          and fp.get("MemorySize") == aws["search_memory_mb"] and fp.get("Timeout") == aws["search_timeout_seconds"],
          "one function, Python 3.13 on arm64, memory and timeout from settings")
    check(fp.get("ReservedConcurrentExecutions") == (aws["search_max_runs"] or None),
          f"at most {aws['search_max_runs']} at once: a flood can't take the engine's or the Slack listener's capacity")
    hybrid = fv.get("MODE") == "hybrid"
    expect = {"TOP_K": str(SETTINGS["search"]["site_top_k"]), "MAX_CHARS": str(aws["search_max_chars"]),
              "CACHE_SECONDS": str(aws["search_cache_seconds"]), "MODE": "hybrid" if hybrid else "keywords",
              "MCP": "on" if aws.get("mcp_public") else "off"}
    if hybrid:
        expect.update({"MODEL": SETTINGS["embed"]["model"], "DIMS": str(SETTINGS["embed"]["dimensions"]),
                       "REGION": aws["region"]})
    print(f"  (this build: {'hybrid, the vectors are up to date' if hybrid else 'keywords only'})")
    check(fv == expect, "told only how many results, the longest question, the cache time and how it ranks "
                        "(no bucket, no secret)", fv)
    check(not hybrid or aws.get("search_meaning"), "hybrid only when [aws] search_meaning is on (the kill switch)")
    s_role = fp.get("Role", {}).get("Fn::GetAtt", [None])[0]
    s_pols = [v for v in t.find_resources("AWS::IAM::Policy").values()
              if any(r.get("Ref") == s_role for r in v["Properties"].get("Roles", []))]
    s_stmts = [st for v in s_pols for st in v["Properties"]["PolicyDocument"]["Statement"]]
    titan = f"arn:aws:bedrock:{aws['region']}::foundation-model/{SETTINGS['embed']['model']}"
    if hybrid:
        check(s_role and len(s_stmts) == 1 and s_stmts[0].get("Action") == "bedrock:InvokeModel"
              and s_stmts[0].get("Resource") == titan and s_stmts[0].get("Effect") == "Allow",
              "its role's only policy: call Titan, one model, one action (no bucket, no key, no secret)", s_stmts)
    else:
        check(s_role and not s_pols, "its role has no policy of its own: no bucket, no key, no secret", s_pols)
    managed = json.dumps(t.find_resources("AWS::IAM::Role").get(s_role, {}).get("Properties", {}).get("ManagedPolicyArns"))
    check("AWSLambdaBasicExecutionRole" in managed and managed.count("arn:") <= 1,
          "...only AWS's basic one: write its own logs", managed)
    check(not any(c["LambdaFunctionArn"].get("Fn::GetAtt", [None])[0] == s_id for c in lam),
          "never woken by the bucket")
    s_api = next((k for k, v in all_apis.items() if "search" in v["Properties"].get("Description", "").lower()), None)
    mcp_on = bool(aws.get("mcp_public"))
    check(sorted(r["RouteKey"] for r in on_api("AWS::ApiGatewayV2::Route", s_api)) == ["GET /search"] + (["POST /mcp"] if mcp_on else []),
          "its own API: GET /search" + (", and POST /mcp for the public MCP server (24 Nov 2026)" if mcp_on else " (no POST, nothing else)"))
    s_stage = (on_api("AWS::ApiGatewayV2::Stage", s_api) or [{}])[0]
    s_thr = s_stage.get("DefaultRouteSettings", {})
    check(s_thr.get("ThrottlingRateLimit") == aws["search_rate_per_second"]
          and s_thr.get("ThrottlingBurstLimit") == aws["search_burst"],
          f"one rate limit for everyone: {aws['search_rate_per_second']}/s, burst {aws['search_burst']}", s_thr)
    if mcp_on:
        m_thr = s_stage.get("RouteSettings", {}).get("POST /mcp", {})
        check(m_thr.get("ThrottlingRateLimit") == aws["mcp_rate_per_second"]
              and m_thr.get("ThrottlingBurstLimit") == aws["mcp_burst"]
              and aws["mcp_rate_per_second"] <= aws["search_rate_per_second"],
              f"MCP has its own, lower limit: {aws['mcp_rate_per_second']}/s, burst {aws['mcp_burst']}", m_thr)
        m_route = next((k for k, v in t.find_resources("AWS::ApiGatewayV2::Route").items()
                        if v["Properties"].get("RouteKey") == "POST /mcp"), None)
        s_stage_id = next((k for k, v in t.find_resources("AWS::ApiGatewayV2::Stage").items()
                           if v["Properties"].get("ApiId", {}).get("Ref") == s_api), None)
        deps = t.to_json()["Resources"].get(s_stage_id, {}).get("DependsOn", [])
        check(m_route and m_route in (deps if isinstance(deps, list) else [deps]),
              "...and the stage waits for the route (a limit on a route that doesn't exist yet fails the deploy)", deps)
    s_fmt = s_stage.get("AccessLogSettings", {}).get("Format", "")
    check("DestinationArn" in s_stage.get("AccessLogSettings", {}) and "$context.routeKey" in s_fmt
          and not any(x in s_fmt.lower() for x in ("querystring", "$context.path", "body", "$request")),
          "an access log that never holds the question (no query string, no path, no body)", s_fmt)
    s_perms = [v["Properties"] for v in t.find_resources("AWS::Lambda::Permission").values()
               if v["Properties"].get("FunctionName", {}).get("Fn::GetAtt", [None])[0] == s_id]
    check(len(s_perms) == 1 + mcp_on and all(p["Principal"] == "apigateway.amazonaws.com"
                                             and s_api in json.dumps(p.get("SourceArn")) for p in s_perms),
          "only its own API may call it (one permission per route)", s_perms)
    cbs = dist.get("CacheBehaviors", [])
    s_beh = next((b for b in cbs if b.get("PathPattern") == "/search"), {})
    s_origin = next((o for o in dist.get("Origins", []) if o.get("Id") == s_beh.get("TargetOriginId")), {})
    check(len(cbs) == 1 + mcp_on and s_beh and sorted(s_beh.get("AllowedMethods", [])) == ["GET", "HEAD"]
          and s_beh.get("ViewerProtocolPolicy") == "redirect-to-https"
          and s_origin.get("CustomOriginConfig", {}).get("OriginProtocolPolicy") == "https-only"
          and s_api in json.dumps(s_origin.get("DomainName")),
          "CloudFront sends /search (and only that) to the search API, HTTPS all the way, GET and HEAD only", s_beh)
    if mcp_on:
        m_beh = next((b for b in cbs if b.get("PathPattern") == "/mcp"), {})
        orps = {k: v["Properties"]["OriginRequestPolicyConfig"] for k, v in t.find_resources("AWS::CloudFront::OriginRequestPolicy").items()}
        orp = orps.get(next((k for k in orps if k in json.dumps(m_beh.get("OriginRequestPolicyId"))), None), {})
        check(m_beh and m_beh.get("TargetOriginId") == s_beh.get("TargetOriginId") and "POST" in m_beh.get("AllowedMethods", [])
              and m_beh.get("ViewerProtocolPolicy") == "https-only"
              and m_beh.get("CachePolicyId") == "4135ea2d-6df8-44a3-9df3-4b5a84be39ad"
              and next(iter(rhps)) in json.dumps(m_beh.get("ResponseHeadersPolicyId")),
              "/mcp goes to the same API, POST allowed, HTTPS only, never cached, the same security headers", m_beh)
        check(sorted(orp.get("HeadersConfig", {}).get("Headers", [])) == sorted(
                  ["Accept", "Content-Type", "Mcp-Protocol-Version", "Mcp-Session-Id"])
              and orp.get("CookiesConfig", {}).get("CookieBehavior") == "none"
              and orp.get("QueryStringsConfig", {}).get("QueryStringBehavior") == "none",
              "...passing on the body and MCP's own headers only: no cookies, no query string", orp)
        check("McpUrl" in t.find_outputs("*"), "prints the MCP address after deploy")
    check(next(iter(rhps)) in json.dumps(s_beh.get("ResponseHeadersPolicyId")),
          "answers get the same security headers as the pages")
    cps = {k: v["Properties"]["CachePolicyConfig"] for k, v in t.find_resources("AWS::CloudFront::CachePolicy").items()}
    cp = cps.get(next((k for k in cps if k in json.dumps(s_beh.get("CachePolicyId"))), None), {})
    keys = cp.get("ParametersInCacheKeyAndForwardedToOrigin", {})
    check(keys.get("QueryStringsConfig") == {"QueryStringBehavior": "whitelist", "QueryStrings": ["q"]}
          and keys.get("CookiesConfig", {}).get("CookieBehavior") == "none"
          and keys.get("HeadersConfig", {}).get("HeaderBehavior") == "none"
          and cp.get("MaxTTL") == aws["search_cache_seconds"] and cp.get("DefaultTTL") == 0,
          "cached by the question only (no cookies, no headers passed on), at most [aws] search_cache_seconds", cp)
    check("connect-src 'self'" in SITE_CSP, "the page may call its own address only: /search is on it, nothing else is")
    check({"SearchFunction", "SearchUrl"} <= set(t.find_outputs("*")), "prints the search address after deploy")
    check(not dist.get("Aliases") and "AcmCertificateArn" not in json.dumps(dist.get("ViewerCertificate", {}))
          if not aws.get("site_domain") else True,
          "no [aws] site_domain: the xxxx.cloudfront.net address with CloudFront's own certificate")
    check("SiteCloudFrontDomain" in t.find_outputs("*"), "prints the CloudFront address (the target for the domain's CNAME)")
    # our own address: built again with a domain and a certificate from us-east-1
    saved = (aws.get("site_domain", ""), aws.get("site_certificate_arn", ""))
    cert = "arn:aws:acm:us-east-1:%s:certificate/test-123" % aws["account_id"]
    env = cdk.Environment(account=str(aws["account_id"]), region=aws["region"])
    try:
        aws["site_domain"], aws["site_certificate_arn"] = "cairnpath.example.com", cert
        t3 = Template.from_stack(DataStack(cdk.App(), "TestDomain", env=env))
        d3 = next(iter(t3.find_resources("AWS::CloudFront::Distribution").values()))["Properties"]["DistributionConfig"]
        vc = d3.get("ViewerCertificate", {})
        check(d3.get("Aliases") == ["cairnpath.example.com"] and vc.get("AcmCertificateArn") == cert
              and vc.get("SslSupportMethod") == "sni-only" and vc.get("MinimumProtocolVersion") == "TLSv1.2_2021",
              "with [aws] site_domain: that address, the us-east-1 certificate, TLS 1.2 or newer only", vc)
        url = t3.find_outputs("SiteUrl")
        check("https://cairnpath.example.com" in json.dumps(url), "...and SiteUrl is the domain", url)
        for dom, arn, why in (("cairnpath.example.com", "", "a domain without a certificate"),
                              ("cairnpath.example.com", cert.replace("us-east-1", "eu-north-1"),
                               "a certificate outside us-east-1 (CloudFront refuses it)")):
            aws["site_domain"], aws["site_certificate_arn"] = dom, arn
            try:
                DataStack(cdk.App(), "TestBad", env=env)
                check(False, f"{why}: stops the build with a clear message")
            except ValueError:
                check(True, f"{why}: stops the build with a clear message")
    finally:
        aws["site_domain"], aws["site_certificate_arn"] = saved
    aws["site"] = False                                   # switched off: built again without it
    try:
        t2 = Template.from_stack(DataStack(cdk.App(), "TestNoSite", env=stack.environment and cdk.Environment(
            account=str(aws["account_id"]), region=aws["region"])))
        check(not t2.find_resources("AWS::CloudFront::Distribution")
              and not [k for k in t2.find_resources("AWS::S3::Bucket") if k.startswith(("Site", "VisitLogs"))]
              and "SITE_BUCKET" not in json.dumps(t2.find_resources("AWS::Lambda::Function"))
              and "TOP_K" not in json.dumps(t2.find_resources("AWS::Lambda::Function"))
              and len(t2.find_resources("AWS::ApiGatewayV2::Api")) == 1,
              "[aws] site = false: no distribution, no site bucket, no search, the engine isn't told one")
        check(not t2.find_resources("AWS::Cognito::UserPool")
              and "EXPORT_KEY" not in json.dumps(t2.find_resources("AWS::Lambda::Function")),
              "...and no Ask box either: no sign-in, no Ask API, no Ask function (it lives on the site's pages)")
    finally:
        aws["site"] = True
else:
    check(not dists and not site_buckets, "[aws] site = false: no distribution, no site bucket")

print("\nVisits (18 Nov 2026): CloudFront's access logs, nothing that identifies a visitor")
if aws.get("site") and aws.get("site_visits"):
    vid, vb = next(iter(visit_buckets.items()), (None, {}))
    vp = vb.get("Properties", {})
    check(vp.get("PublicAccessBlockConfiguration") == {"BlockPublicAcls": True, "BlockPublicPolicy": True,
                                                       "IgnorePublicAcls": True, "RestrictPublicBuckets": True}
          and vp.get("OwnershipControls") == {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}
          and vp.get("BucketEncryption", {}).get("ServerSideEncryptionConfiguration", [{}])[0]
          .get("ServerSideEncryptionByDefault", {}).get("SSEAlgorithm") == "AES256"
          and vid not in (data_id,) and vb.get("DeletionPolicy") == "Retain",
          "its own private bucket: public-access blocks on, ACLs off, S3-managed encryption, kept", vp)
    rules = vp.get("LifecycleConfiguration", {}).get("Rules", [])
    check(any(r.get("ExpirationInDays") == aws["site_visit_days"] and r.get("Status") == "Enabled" for r in rules),
          f"logs deleted after {aws['site_visit_days']} days ([aws] site_visit_days)", rules)
    vst = next((p for p in t.find_resources("AWS::S3::BucketPolicy").values()
                if p["Properties"].get("Bucket") == {"Ref": vid}), {}).get("Properties", {}) \
        .get("PolicyDocument", {}).get("Statement", [])
    vallow = [st for st in vst if st.get("Effect") == "Allow"]
    check(len(vallow) == 2 and all(st.get("Principal") == {"Service": "delivery.logs.amazonaws.com"} for st in vallow)
          and sorted(a for st in vallow for a in actions_of(st)) == ["s3:GetBucketAcl", "s3:PutObject"]
          and all("aws:SourceAccount" in json.dumps(st.get("Condition")) and "delivery-source" in json.dumps(st.get("Condition"))
                  for st in vallow),
          "only AWS's log delivery may write, for this account's own delivery sources (add files, check the ACL)", vallow)
    check(any(st.get("Sid") == "DenyVisitsToAnyoneElse" and st.get("Effect") == "Deny" for st in vst)
          and any(st.get("Condition") == {"Bool": {"aws:SecureTransport": "false"}} for st in vst),
          "nobody else reads or writes (the admins only), plain HTTP refused", vst)
    outs = t.find_outputs("*")
    check("VisitLogsBucket" in outs and "SiteDistributionId" in outs,
          "prints the bucket and the distribution ID (site_logs.py and visitors.py read them)", sorted(outs))
else:
    check(not visit_buckets, "[aws] site_visits off: no visit logs bucket", sorted(visit_buckets))

print("\nFAILED" if failed else "\nOK")
sys.exit(1 if failed else 0)
