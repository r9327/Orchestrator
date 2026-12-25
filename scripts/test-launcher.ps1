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
    $options = @('-Install')
    if ($env:ORCH_TEST_ECC_ZIP) { $options += @('-EccArchive', $env:ORCH_TEST_ECC_ZIP) }
    & pwsh -NoProfile -File $launcher @options
    if ($LASTEXITCODE -ne 0 -or !(Test-Path $managed)) { throw 'Install failed' }
}
& pwsh -NoProfile -File $managed -Help
if ($LASTEXITCODE -ne 0) { throw 'Help failed' }
$repo = Join-Path $root 'test repo'
$policy = Join-Path $root 'policy.json'
git init -q -b work/demo $repo
git -C $repo -c user.name=Test -c user.email=test@example.invalid commit --allow-empty -qm seed
@{ repo=$repo; branch='work/demo'; paths=@('sample.py'); commands=@(,@('python','--version')) } |
    ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $policy -Encoding utf8
& pwsh -NoProfile -File $launcher -Install -Policy $policy
if ($LASTEXITCODE -ne 0) { throw 'Profile install failed' }
& pwsh -NoProfile -File $managed -Prompt 'Create sample.py' -DryRun
if ($LASTEXITCODE -ne 0) { throw 'Dry run failed' }
# Keep fixture scripts and their database entirely inside the disposable checkout.
$copy = Join-Path $root 'pilot'
New-Item -ItemType Directory -Path $copy | Out-Null
Copy-Item -LiteralPath $launcher -Destination $copy
Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../src') -Destination $copy -Recurse
$env:CODEX_BIN = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$env:CLAUDE_BIN = Join-Path $root 'missing.exe'
$env:XDG_DATA_HOME = Join-Path $root 'data'
$env:XDG_CONFIG_HOME = Join-Path $root 'config'
$env:FIXTURE_COUNT = Join-Path $root 'calls.txt'
Set-Content -LiteralPath (Join-Path $copy 'login') -Value 'print("Logged in using ChatGPT")'
@'
import json, os, sys
from pathlib import Path
with open(os.environ["FIXTURE_COUNT"], "a") as log:
    print("call", file=log)
if "workspace-write" in sys.argv:
    Path("sample.py").write_text("value = 42")
result = "Create sample.py"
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
$run = @('-NoProfile','-File',$managed,'-Prompt','Create sample.py')
$output = & pwsh @run
if ($LASTEXITCODE -ne 0) { throw 'Fixture run failed' }
$result = $output[-1] | ConvertFrom-Json
if ($result.status.ecc.mode -ne 'ADVISORY' -or $result.status.ecc.selected.dev -notcontains 'python-patterns') { throw 'ECC missing' }
if ($result.status.audit.status -ne 'PASS' -or $result.status.delivery -ne 'STAGED' -or $result.status.roles.mode -ne 'rescue') { throw 'Unexpected result' }
& pwsh @run -Resume $result.task
if ($LASTEXITCODE -ne 0 -or @(Get-Content $env:FIXTURE_COUNT).Count -ne 3) { throw 'Resume repeated work' }
if ((Get-Content (Join-Path $repo 'sample.py')) -ne 'value = 42') { throw 'Wrong staged file' }


Add-Content -LiteralPath $policy -Value ' '
& pwsh @run -DryRun
if ($LASTEXITCODE -ne 3) { throw 'Changed policy accepted' }

Move-Item -LiteralPath $policy -Destination "$policy.saved"
foreach ($item in $managed,$launcher) {
    & pwsh -NoProfile -File $item -Uninstall
    if ($LASTEXITCODE -ne 0 -or (Test-Path $managed)) { throw 'Uninstall failed' }
}
if ((Get-Content $existing) -ne '# existing') { throw 'Configuration changed' }
