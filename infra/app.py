"""
The AWS side of the engine, as code (AWS CDK, Phase 6).

`cdk deploy` (run from this folder, see infra/README.md) builds what the
stacks describe, in the account and region from settings.toml [aws]. Nothing
here names an account, region or bucket directly: another team edits
settings.toml, never this file.
"""

import sys
from pathlib import Path

import aws_cdk as cdk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # the repo root, for settings.py
from settings import SETTINGS          # noqa: E402
from data_stack import DataStack       # noqa: E402
from admin_stack import AdminStack     # noqa: E402

AWS = SETTINGS["aws"]

app = cdk.App()
env = cdk.Environment(account=str(AWS["account_id"]), region=AWS["region"])
data = DataStack(app, "CairnpathData", env=env,
                 description="Cairnpath engagement engine: the data bucket (Phase 6)")
# the admin side (30 Nov 2026): its own stack, its own sign-in, its own function (ARCHITECTURE.md O).
# Only with the Ask box on and an admin address in settings.local.toml.
if data.team is not None and SETTINGS["admin"].get("email"):
    AdminStack(app, "CairnpathAdmin", data=data, admin_email=SETTINGS["admin"]["email"], env=env,
               description="Cairnpath: the admin side (demo logins, AI spend, briefs)")
cdk.Tags.of(app).add("project", "cairnpath")        # every resource says what it belongs to (cost reports)
app.synth()
