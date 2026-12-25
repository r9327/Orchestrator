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
@{ repo=$repo; branch='work/demo'; paths=@('sample.py'); commands=@(,@('python','--version')) } |
    ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $policy -Encoding utf8
& pwsh -NoProfile -File $managed -Repo $repo -Policy $policy -Branch work/demo -DryRun
if ($LASTEXITCODE -ne 0) { throw 'Dry run failed' }

foreach ($i in 1,2) {
    & pwsh -NoProfile -File $launcher -Uninstall
    if ($LASTEXITCODE -ne 0 -or (Test-Path $managed)) { throw 'Uninstall failed' }
}
if ((Get-Content $existing) -ne '# existing') { throw 'Configuration changed' }
