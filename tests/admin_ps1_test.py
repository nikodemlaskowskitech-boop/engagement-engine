"""
admin.ps1 (11 Dec 2026), read as text: the sandbox has no PowerShell, so the order of its steps
and what it must never do are checked here; Nikodem's double-click is the live test.

Run: python tests/admin_ps1_test.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from settings import SETTINGS                       # noqa: E402

text = (ROOT / "admin.ps1").read_text(encoding="utf-8")
code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
failed = 0


def check(ok, what, detail=""):
    global failed
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" + (f"  ->  {detail}" if detail and not ok else ""))
    failed += not ok


def at(s):
    i = code.find(s)
    return i if i >= 0 else 10 ** 9


print("admin.ps1: one double-click")
check(all(ord(c) < 128 for c in text), "ASCII only (Windows PowerShell 5.1 reads a file without a BOM as ANSI)")
check('$ErrorActionPreference = "Continue"' in code and '"Stop"' not in code,
      "judged by exit codes: \"Stop\" would end the script on the expired-sign-in check's own error output")
check("SETTINGS['admin']['page_port']" in code and "8765" not in code, "the port from settings, never typed in")
check(at("Activate.ps1") < at("python -c") < at("Invoke-WebRequest") < at("aws sts get-caller-identity --profile cairnpath")
      < at("aws login --profile cairnpath") < at("python admin.py"),
      "order: the env, the port, already open?, still signed in?, sign in, the page")
check(re.search(r"if \(\$up\) \{ Start-Process \$url; exit 0 \}", code) is not None, "already open: shows it, starts nothing twice")
check(re.search(r"aws login --profile cairnpath\s*\n\s*if \(\$LASTEXITCODE -ne 0\) \{ Done 1", code) is not None,
      "a sign-in that didn't finish starts nothing, and says so")
check("Read-Host" in code, "an error waits for Enter (a shortcut's window would vanish with the reason)")
check(not re.search(r"Set-ExecutionPolicy|password|secret|token|\.env", code, re.I),
      "never changes the machine's policy, never handles a password, key or secret")

print("\n-Install: the desktop shortcut")
check('GetFolderPath("Desktop")' in code, "the real desktop (follows OneDrive's)")
check("-NoProfile -ExecutionPolicy Bypass -File `\"$PSCommandPath`\"" in code,
      "runs this one file: Bypass for that run only, not for the computer")
check(at("if ($Install)") < at("Activate.ps1") and re.search(r"\$link\.Save\(\)\s*\n.*\n\s*exit 0", code) is not None,
      "installing only makes the shortcut: no sign-in, no page")

print("\nThe friendly name")
name = SETTINGS["admin"]["page_name"]
check(name.endswith(".test") and name.count(".") >= 2, f"[admin] page_name = {name}: under .test (reserved, never a real domain)")

print(f"\n{'All passed' if not failed else f'{failed} FAILED'}")
sys.exit(1 if failed else 0)
