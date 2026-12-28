$ErrorActionPreference = 'Stop'
$root = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$env:USERPROFILE = $root
$env:HOME = $root
$launcher = Join-Path $PSScriptRoot '../Orchestrator.ps1'
$managed = Join-Path $root '.agent-orchestrator/Orchestrator.ps1'
$existing = Join-Path $root '.codex/config.toml'
New-Item -ItemType Directory -Force -Path (Split-Path $existing) | Out-Null
Set-Content -LiteralPath $existing -Value '# existing'
foreach ($i in 1,2) {
    & pwsh -NoProfile -File $launcher -Install
    if ($LASTEXITCODE -ne 0 -or !(Test-Path $managed)) { throw 'Install failed' }
}
& pwsh -NoProfile -File $managed -Help
if ($LASTEXITCODE -ne 0) { throw 'Help failed' }
$repo = Join-Path $root 'test repo'
$policy = Join-Path $root 'policy.json'
git init -q -b work/demo $repo
git -C $repo -c user.name=Test -c user.email=test@example.invalid commit --allow-empty -qm seed
@{ repo=$repo; branch='work/demo'; paths=@('sample.py'); commands=@(,@('python','--version')); ecc='auto' } |
    ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $policy -Encoding utf8
& pwsh -NoProfile -File $launcher -Install -Policy $policy
if ($LASTEXITCODE -ne 0) { throw 'Profile install failed' }
& pwsh -NoProfile -File $managed -Prompt 'Create authentication sample.py' -DryRun
if ($LASTEXITCODE -ne 0) { throw 'Dry run failed' }
# Keep fixture scripts and their database entirely inside the disposable checkout.
$copy = Join-Path $root 'pilot'
New-Item -ItemType Directory -Path $copy | Out-Null
Copy-Item -LiteralPath $launcher -Destination $copy
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../src') -Destination $copy -Recurse
$env:CODEX_BIN = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$env:ORCHESTRATOR_CODEX_EXTRA_USAGE_DISABLED = '1'
$env:CLAUDE_BIN = $env:CODEX_BIN
$env:ORCHESTRATOR_CLAUDE_EXTRA_USAGE_DISABLED = '1'
$env:XDG_DATA_HOME = Join-Path $root 'data'
$env:XDG_CONFIG_HOME = Join-Path $root 'config'
$env:FIXTURE_COUNT = Join-Path $root 'calls.txt'
Set-Content -LiteralPath (Join-Path $copy 'login') -Value 'print("Logged in using ChatGPT")'
Set-Content -LiteralPath (Join-Path $copy 'auth') -Value 'print("{\"loggedIn\": true, \"authMethod\": \"claude.ai\", \"subscriptionType\": \"pro\"}")'
# The developer is a script too. The other provider reviews its change.
$developer = Join-Path $copy 'developer.py'
@'
import json, os
from pathlib import Path
with open(os.environ["FIXTURE_COUNT"], "a") as log:
    print("call", file=log)
Path("sample.py").write_text("value = 42")
print(json.dumps({"type": "result", "subtype": "success", "result": "done"}))
'@ | Set-Content -LiteralPath $developer
$settings = Join-Path $env:XDG_CONFIG_HOME 'agent-orchestrator'
New-Item -ItemType Directory -Force -Path $settings | Out-Null
@{ agents=@{ claude=@{ args=@{ implement=@($developer) } } } } | ConvertTo-Json -Depth 8 |
    Set-Content -LiteralPath (Join-Path $settings 'config.json')
@'
import json
import sys
identity = {"account": {"type": "chatgpt", "planType": "plus"}, "userId": "fixture-user"}
windows = {"accountId": "fixture-account", "ordinaryUsageAllowed": True,
           "rateLimits": {"primary": {"usedPercent": 0, "windowDurationMins": 300}, "secondary": None,
                          "credits": {"hasCredits": False, "unlimited": False}}}
replies = {"initialize": {}, "account/read": identity, "account/rateLimits/read": windows}
for line in sys.stdin:
    message = json.loads(line)
    if "id" in message:
        print(json.dumps({"id": message["id"], "result": replies[message["method"]]}), flush=True)
'@ | Set-Content -LiteralPath (Join-Path $copy 'app-server') -Encoding utf8
@'
import json, os, sys
with open(os.environ["FIXTURE_COUNT"], "a") as log:
    print("call", file=log)
result = "Create authentication sample.py"
prompt = sys.argv[-1]
if prompt.startswith("Read-only technical audit"):
    import subprocess
    tree = subprocess.check_output(["git","write-tree"], text=True).strip()
    areas = "objective compliance regressions dead_code duplication complexity performance".split()
    result = json.dumps(dict(tree=tree, status="PASS", findings="",
                             evidence={k: "sample.py fixture covers " + k for k in areas}))
print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":result}}))
print(json.dumps({"type":"turn.completed"}))
'@ | Set-Content -LiteralPath (Join-Path $repo 'exec') -Encoding utf8
git -C $repo add exec
git -C $repo -c user.name=Test -c user.email=test@example.invalid commit -qm fixture
$pilot = Join-Path $copy 'Orchestrator.ps1'
& pwsh -NoProfile -File $pilot -Install -Policy $policy
if ($LASTEXITCODE -ne 0) { throw 'Pilot install failed' }
& pwsh -NoProfile -File $pilot -Install
if ($LASTEXITCODE -ne 0) { throw 'Profile update failed' }
$run = @('-NoProfile','-File',$managed,'-Prompt','Create authentication sample.py')
$output = & pwsh @run
if ($LASTEXITCODE -ne 0) { throw 'Fixture run failed' }
$result = $output[-1] | ConvertFrom-Json
if ($result.status.ecc_review.mode -ne 'ADVISORY' -or $result.status.ecc_review.selected -notcontains 'security') { throw 'ECC missing' }
$quota = $result.status.quotas.codex.windows | Where-Object { $_.window -eq 'primary' }
if (!$quota -or $quota.used -ne 0 -or $quota.minutes -ne 300) { throw 'Fixture quota missing' }
if ($result.status.audit.status -ne 'PASS' -or $result.status.delivery -ne 'STAGED' -or $result.status.roles.mode -ne 'pair' -or $result.status.audit.reviewer -ne 'codex') { throw 'Unexpected result' }
& pwsh @run -Resume $result.task
if ($LASTEXITCODE -ne 0 -or @(Get-Content $env:FIXTURE_COUNT).Count -ne 3) { throw 'Resume repeated work' }
if ((Get-Content (Join-Path $repo 'sample.py')) -ne 'value = 42') { throw 'Wrong staged file' }

& pwsh -NoProfile -File $managed -ConfirmQuota claude:five_hour
if ($LASTEXITCODE -ne 3) { throw 'Unknown quota window confirmed' }

Add-Content -LiteralPath $policy -Value ' '
& pwsh @run -DryRun
if ($LASTEXITCODE -ne 3) { throw 'Changed policy accepted' }

Move-Item -LiteralPath $policy -Destination "$policy.saved"
foreach ($item in $managed,$launcher) {
    & pwsh -NoProfile -File $item -Uninstall
    if ($LASTEXITCODE -ne 0 -or (Test-Path $managed)) { throw 'Uninstall failed' }
}
if ((Get-Content $existing) -ne '# existing') { throw 'Configuration changed' }
