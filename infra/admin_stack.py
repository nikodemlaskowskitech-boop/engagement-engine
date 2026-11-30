"""
The admin side, as code (30 Nov 2026, the Ask box step 4b; ARCHITECTURE.md O).

Its own stack, its own door, its own function. Nothing here is on the public site:
- a user pool with one login, Nikodem's (made by this deploy; MFA every time; no sign-up);
- an HTTP API, POST /admin, that only that login's token gets through (checked at the gateway),
  and that a browser may call only from the laptop page (admin.py on localhost);
- the admin function (infra/lambdas/admin/handler.py), with a narrow role under a fixed name:
  it manages the CS team's logins, reads the Ask box's counts and the AI ledgers, writes the
  registry, the audit log and the blocked list, and may start the engine. Nothing else;
- a daily rule that switches off logins past their date.

It builds on the data stack (the team's pool, the bucket, its key, the engine) and the data
stack names its role by name, so neither waits on the other.
"""

import json

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

from bundle import bundle_admin
from settings import SETTINGS


class AdminStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, data, admin_email: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        aws, conf, ask = SETTINGS["aws"], SETTINGS["admin"], SETTINGS["ask"]
        page = f"http://localhost:{conf['page_port']}"          # the only page that may call it

        # --- the admin's own sign-in: one login, MFA every time ---
        pool = cognito.UserPool(
            self, "AdminUsers",
            user_pool_name="cairnpath-admin",
            self_sign_up_enabled=False,
            sign_in_aliases=cognito.SignInAliases(email=True),
            auto_verify=cognito.AutoVerifiedAttrs(email=True),
            password_policy=cognito.PasswordPolicy(min_length=14, require_lowercase=True, require_uppercase=True,
                                                   require_digits=True, require_symbols=True,
                                                   temp_password_validity=Duration.days(3)),
            mfa=cognito.Mfa.REQUIRED,                             # an authenticator app, every sign-in
            mfa_second_factor=cognito.MfaSecondFactor(sms=False, otp=True),
            account_recovery=cognito.AccountRecovery.EMAIL_ONLY,
            removal_policy=RemovalPolicy.DESTROY)
        cognito.CfnUserPoolUser(                                  # the one login: AWS emails its temporary password
            self, "Admin", user_pool_id=pool.user_pool_id, username=admin_email,
            desired_delivery_mediums=["EMAIL"],
            user_attributes=[cognito.CfnUserPoolUser.AttributeTypeProperty(name="email", value=admin_email),
                             cognito.CfnUserPoolUser.AttributeTypeProperty(name="email_verified", value="true")])
        client = pool.add_client(
            "AdminPage",
            generate_secret=False,                                # a page can't keep a secret: PKCE
            auth_flows=cognito.AuthFlow(user_srp=True),
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID, cognito.OAuthScope.EMAIL],
                callback_urls=[page + "/"], logout_urls=[page + "/"]),
            supported_identity_providers=[cognito.UserPoolClientIdentityProvider.COGNITO],
            prevent_user_existence_errors=True,
            id_token_validity=Duration.hours(1), access_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.hours(1))           # an hour, then sign in again
        login = pool.add_domain("AdminLogin", cognito_domain=cognito.CognitoDomainOptions(
            domain_prefix=conf["login_prefix"]))

        # --- the function, under a fixed role name (the data bucket names it) ---
        role = iam.Role(self, "AdminFnRole", role_name=conf["role_name"],
                        assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
                        description="The Cairnpath admin function: demo logins, counts, ledgers, briefs")
        log_group = logs.LogGroup(self, "AdminLogs", retention=logs.RetentionDays.ONE_MONTH,
                                  removal_policy=RemovalPolicy.DESTROY)
        log_group.grant_write(role)
        fn = lambda_.Function(
            self, "AdminFn",
            description="The admin side: demo logins (create, extend, revoke, resend, expire), AI spend, briefs",
            runtime=lambda_.Runtime.PYTHON_3_13,
            architecture=lambda_.Architecture.ARM_64,
            handler="handler.handler",
            code=lambda_.Code.from_asset(str(bundle_admin())),
            memory_size=256, timeout=Duration.seconds(30),
            reserved_concurrent_executions=1,                     # the registry and the audit log are written back whole
            role=role, log_group=log_group,
            environment={"BUCKET": data.bucket.bucket_name, "ACCOUNT_ID": str(aws["account_id"]),
                         "TEAM_POOL_ID": data.team.user_pool_id,
                         "ENGINE_FUNCTION": data.engine.function_name})

        mine = conf["logins_key"].rsplit("/", 1)[0] + "/"          # state/admin/
        counts = ask["usage_key"].split("{")[0]                    # state/ask/usage- (one file a month)
        spend = aws["outputs_prefix"] + SETTINGS["llm"]["ledger_file"]
        # Written out by hand, each file it reads named (30 Nov 2026: "state/ask/" taken from the
        # usage key was really "state/ask/usage-", so the blocked list and the Ask box's ledger
        # were out of reach). Read: its own folder, the counts, the blocked list, the two ledgers.
        reads = [mine + "*", counts + "*", ask["blocked_key"], ask["ledger_key"], spend]
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:GetObject"], resources=[data.bucket.arn_for_objects(k) for k in reads]))
        # Write: its own folder, and the one file in state/ask/ it owns, the blocked list.
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:PutObject"],
            resources=[data.bucket.arn_for_objects(mine + "*"), data.bucket.arn_for_objects(ask["blocked_key"])]))
        # List only those, so a file not written yet reads as missing, not denied
        role.add_to_policy(iam.PolicyStatement(
            actions=["s3:ListBucket"], resources=[data.bucket.bucket_arn],
            conditions={"StringLike": {"s3:prefix": reads}}))
        role.add_to_policy(iam.PolicyStatement(                   # the key, for S3 to use on its behalf
            actions=["kms:Decrypt", "kms:GenerateDataKey"], resources=[data.key.key_arn]))
        # The CS team's logins: make, switch off and on, sign out, list. Never delete, never change
        # a password, never touch the admin's own pool.
        role.add_to_policy(iam.PolicyStatement(
            actions=["cognito-idp:AdminCreateUser", "cognito-idp:AdminDisableUser", "cognito-idp:AdminEnableUser",
                     "cognito-idp:AdminUserGlobalSignOut", "cognito-idp:ListUsers"],
            resources=[data.team.user_pool_arn]))
        role.add_to_policy(iam.PolicyStatement(                   # the briefs: start the engine, nothing else
            actions=["lambda:InvokeFunction"], resources=[data.engine.function_arn]))

        # --- the API: POST /admin, the admin's token only, from the laptop page only ---
        api = apigwv2.HttpApi(
            self, "AdminApi", description="The admin side (the admin's sign-in checked at the gateway)",
            create_default_stage=False,
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_origins=[page], allow_methods=[apigwv2.CorsHttpMethod.POST],
                allow_headers=["Authorization", "Content-Type"], max_age=Duration.hours(1)))
        api.add_routes(
            path="/admin", methods=[apigwv2.HttpMethod.POST],
            integration=integrations.HttpLambdaIntegration("AdminActions", fn),
            authorizer=authorizers.HttpUserPoolAuthorizer("AdminSignIn", pool, user_pool_clients=[client]))
        api_logs = logs.LogGroup(self, "AdminApiAccessLogs", retention=logs.RetentionDays.ONE_MONTH,
                                 removal_policy=RemovalPolicy.DESTROY)
        stage = api.add_stage(
            "AdminStage", stage_name="$default", auto_deploy=True,
            throttle=apigwv2.ThrottleSettings(rate_limit=conf["rate_per_second"], burst_limit=conf["burst"]))
        # when, which route, our answer: never the body (it holds reviewers' addresses and notes)
        stage.node.default_child.access_log_settings = apigwv2.CfnStage.AccessLogSettingsProperty(
            destination_arn=api_logs.log_group_arn,
            format=json.dumps({"requestId": "$context.requestId", "time": "$context.requestTime",
                               "route": "$context.routeKey", "status": "$context.status",
                               "latencyMs": "$context.responseLatency"}))

        # --- the daily expiry: logins past their date switched off ---
        minute, hour, dom, month, dow, year = conf["expire_cron"].split()
        events.Rule(self, "DailyExpiry", description="Switches off demo logins past their date",
                    schedule=events.Schedule.cron(minute=minute, hour=hour, month=month, week_day=dow, year=year)
                    if dom == "?" else events.Schedule.cron(minute=minute, hour=hour, day=dom, month=month, year=year),
                    targets=[targets.LambdaFunction(fn, retry_attempts=2)])

        # what admin.py reads to build the page (nothing secret: addresses and an ID)
        CfnOutput(self, "AdminApiUrl", value=api.api_endpoint + "/admin")
        CfnOutput(self, "AdminClientId", value=client.user_pool_client_id)
        CfnOutput(self, "AdminLoginUrl", value=login.base_url())
        CfnOutput(self, "AdminRedirect", value=page + "/")
