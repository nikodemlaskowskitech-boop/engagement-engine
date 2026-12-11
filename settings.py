"""
Reads settings.toml (every threshold and time window) once, for every script.

    from settings import SETTINGS
    SCOPE_DAYS = SETTINGS["activation"]["scope_days"]

TOML is a plain-text settings format that Python reads without any extra
library. Edit settings.toml, not the scripts, to tune the engine.

Your own company's settings go in settings.local.toml (git-ignored, so a
pull never overwrites them): anything in it replaces the same key in
settings.toml, section by section. settings.local.example.toml shows how to
point the engine at your own exports.

    from settings import SETTINGS, input_path
    input_path("crm_file")      # the CRM export, wherever [data] says it is
"""

import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent


def _merge(base, extra):
    """Deep-merge extra into base: a key in extra wins, sections merge."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


with (REPO / "settings.toml").open("rb") as f:
    SETTINGS = tomllib.load(f)
LOCAL = REPO / "settings.local.toml"
if LOCAL.exists():
    with LOCAL.open("rb") as f:
        _merge(SETTINGS, tomllib.load(f))

# Where the inputs live ([data] inputs). Relative paths are from the repo.
INPUTS = Path(SETTINGS["data"]["inputs"])
if not INPUTS.is_absolute():
    INPUTS = REPO / INPUTS
OUTPUTS = REPO / "data"             # what the engine writes always goes here
DEMO = INPUTS.resolve() == OUTPUTS.resolve()   # the generated demo data, or a company's own


TASK_FLAGS = tuple(SETTINGS["work"]["task_flags"])   # the flags whose rows become tasks ([work])


def input_path(key):
    """The full path of one input named in [data] (crm_file, team_file, ...)."""
    return INPUTS / SETTINGS["data"][key]


# --- The files one step hands to the next (ARCHITECTURE.md fix B, 13 Nov 2026) ---
# Every step asks for a file by name, never by a path typed into its SQL, so a
# file is renamed or moved in one place: settings.toml [outputs].
def output_file(name):
    """The full path of one file the engine writes, by its name in [outputs]."""
    return OUTPUTS / SETTINGS["outputs"][name]


def out_sql(name):
    """The same path, spelled for DuckDB (forward slashes, even on Windows)."""
    return str(output_file(name)).replace("\\", "/")


# --- One pipeline list (fix B): run_all.ps1 and the engine Lambda read the same steps ---
def pipeline(place, regenerate=False, actions=False):
    """The steps for one place ("laptop" or "aws"), in order, from [pipeline] steps."""
    out = []
    for s in SETTINGS["pipeline"]["steps"]:
        if s.get("where", "both") not in ("both", place):
            continue
        if (s.get("when") == "regenerate" and not regenerate) or (s.get("when") == "actions" and not actions):
            continue
        out.append(s["step"])
    return out


def optional_steps():
    """Steps whose failure is a warning, not a stop (an outside API, the leak check)."""
    return [s["step"] for s in SETTINGS["pipeline"]["steps"] if s.get("optional")]


# --- Reaching the customer: N days by tier ([journeys] reach_days, 17 Nov 2026) ---
def reach_days(tier):
    """Days to reach an Act account's customer after its signal, for its tier."""
    return SETTINGS["journeys"]["reach_days"].get(tier, SETTINGS["journeys"]["reach_days_other"])


def reach_sql():
    """The same rule as a SQL expression on a tier named t (cairnpath_db makes it a macro)."""
    cases = " ".join(f"WHEN '{t}' THEN {int(d)}" for t, d in SETTINGS["journeys"]["reach_days"].items())
    return f"CASE t {cases} ELSE {int(SETTINGS['journeys']['reach_days_other'])} END"


def reach_text():
    """For people: "7 days for Enterprise, 14 for Scale"."""
    items = list(SETTINGS["journeys"]["reach_days"].items())
    return ", ".join(f"{d} days for {t}" if i == 0 else f"{d} for {t}" for i, (t, d) in enumerate(items))


# --- The owner's renewal forecast ([money] forecast_due_days, the forecast spec step 2) ---
def forecast_call(amount, arr):
    """The outcome a forecast amount means, never picked by hand (11 Dec 2026): 0 = churn,
    below today's ARR = downsize, the same = renew, above = expand. The page has the same rule."""
    if amount <= 0:
        return "churn"
    return "downsize" if amount < arr else "renew" if amount == arr else "expand"


# The Lambda's lists come from the same pipeline, so the laptop and AWS can't drift apart
# (they had: retention.py was in one list only).
SETTINGS["aws"]["engine_steps"] = pipeline("aws")
SETTINGS["aws"]["engine_optional_steps"] = optional_steps() + [SETTINGS["aws"]["briefs_step"]]


if __name__ == "__main__":
    import sys
    # run_all.ps1 asks for its steps: python settings.py --steps laptop [regenerate] [actions]
    # one per line; an optional step starts with "?"
    if len(sys.argv) > 2 and sys.argv[1] == "--steps":
        opt = set(optional_steps())
        for step in pipeline(sys.argv[2], "regenerate" in sys.argv, "actions" in sys.argv):
            print(("?" if step in opt else "") + step)
