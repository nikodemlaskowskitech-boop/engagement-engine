# The admin page in one double-click (11 Dec 2026, Nikodem: "sign in to Amazon, run the python,
# the terminal: a bit clunky").
#   .\admin.ps1            sign in to AWS only if the sign-in has expired, start the page, open it
#   .\admin.ps1 -Install   put a "Cairnpath admin" shortcut on the desktop that runs this
# The AWS sign-in stays a real sign-in (a browser tab, about an hour): short-lived keys are the
# point, so this skips it only while the last one is still valid. Nothing is stored, no password
# or key passes through here. Close the window to stop the page.
param([switch]$Install)
# "Continue", not "Stop": in Windows PowerShell 5.1, a program's error output sent to $null under
# "Stop" ends the script, so the expired-sign-in check would crash exactly when it matters.
# Each step is judged by its exit code instead.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

if ($Install) {
  # a shortcut, not a change to the machine: -ExecutionPolicy Bypass applies to this one run of
  # this one file, the computer's own policy is never changed
  $desktop = [Environment]::GetFolderPath("Desktop")          # follows OneDrive's desktop too
  $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $desktop "Cairnpath admin.lnk"))
  $link.TargetPath = "$env:WINDIR\System32\WindowsPowerShell\v1.0\powershell.exe"
  $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
  $link.WorkingDirectory = $PSScriptRoot
  $link.Description = "Cairnpath admin page: AWS sign-in if needed, then the page on localhost"
  $link.Save()
  Write-Host "Shortcut on the desktop: Cairnpath admin. Double-click it to open the admin page." -ForegroundColor Green
  exit 0
}

function Done($code, $message) {
  if ($message) { Write-Host $message -ForegroundColor Red }
  Read-Host "Press Enter to close"                             # a shortcut's window would vanish with the reason
  exit $code
}

& .venv\Scripts\Activate.ps1
$port = python -c "from settings import SETTINGS; print(SETTINGS['admin']['page_port'])"
$url = "http://localhost:$port/"

# 1. already open in another window? Then just show it.
$up = $false
try { $up = (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { }
if ($up) { Start-Process $url; exit 0 }

# 2. the AWS sign-in, only if the last one has expired
aws sts get-caller-identity --profile cairnpath *> $null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Signing in to AWS: a browser tab opens, approve it there." -ForegroundColor Cyan
  aws login --profile cairnpath
  if ($LASTEXITCODE -ne 0) { Done 1 "The AWS sign-in didn't finish: nothing started." }
}

# 3. the page itself (it opens the browser; the admin sign-in with MFA happens there)
Write-Host "Starting the admin page. Close this window to stop it." -ForegroundColor Cyan
python admin.py
if ($LASTEXITCODE -ne 0) { Done $LASTEXITCODE "" }
