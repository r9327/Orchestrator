[CmdletBinding()]
param(
    [string]$Repo, [string]$Prompt, [string]$Branch, [string]$Policy,
    [string]$Resume, [string]$Status, [switch]$DryRun, [switch]$Help,
    [switch]$Install, [switch]$Uninstall, [string]$EccArchive, [string]$PolicyHash
)
$ErrorActionPreference = 'Stop'
function Invoke-HostPython([string]$Module, [string[]]$Arguments) {
    Push-Location -LiteralPath $PSScriptRoot
    try {
        if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
            & py -3 -B -m $Module @arguments
        } else {
            & python -B -m $Module @arguments
        }
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        Pop-Location
    }
}

if ($Install -or $Uninstall) {
    $directory = Join-Path $HOME '.agent-orchestrator'
    if ($Install -and $Uninstall) { throw 'Choose one installation action' }
    $link = Join-Path $directory 'Orchestrator.ps1'
    $marker = '# Managed Orchestrator V1 launcher'
    $profileLine = '# Profile {}'
    foreach ($item in $directory,$link) {
        if ((Get-Item -Force -LiteralPath $item -ErrorAction SilentlyContinue).Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw 'Linked launcher or directory refused'
        }
    }
    if (Test-Path -LiteralPath $link) {
        $header = @(Get-Content -LiteralPath $link -TotalCount 2)
        if ($header[0] -ne $marker) { throw 'Existing unmanaged launcher preserved' }
        if ($header[1] -like '# Profile *') { $profileLine = $header[1] }
    }
    if ($DryRun -or $env:ORCHESTRATOR_CHILD) { throw 'Installation disabled' }
    $options = @('install')
    if ($Uninstall) { $options = @('uninstall') }
    if ($EccArchive) { $options += "--archive=$((Resolve-Path -LiteralPath $EccArchive).Path)" }
    if ($Install -and $Policy) {
        $path = (Resolve-Path -LiteralPath $Policy).Path
        $digest = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
        $profileLine = '# Profile ' + (@{path=$path; hash=$digest} | ConvertTo-Json -Compress)
    }
    Invoke-HostPython 'src.ecc_install' $options
    if ($Uninstall) {
        if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    } else {
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
        $source = $PSCommandPath.Replace("'", "''")
        if ($PSCommandPath -eq $link) { exit 0 }
        $definition = Get-Content -Raw -LiteralPath $PSCommandPath
        $parameters = $definition.Substring(0, $definition.IndexOf('$ErrorActionPreference'))
        $binding = @'
if (!$Policy -and !$Install -and !$Uninstall -and !$Status -and !$Help) {
    $saved = (Get-Content -LiteralPath $PSCommandPath -TotalCount 2)[1].Substring(10) | ConvertFrom-Json
    if ($saved.path) {
        $PSBoundParameters['Policy'] = $saved.path
        $PSBoundParameters['PolicyHash'] = $saved.hash
    }
}
'@
        Set-Content -LiteralPath $link -Encoding UTF8 -Value "$marker`n$profileLine`n$parameters`n$binding`n& '$source' @PSBoundParameters`nexit `$LASTEXITCODE"
    }
    exit 0
}
$arguments = @()
foreach ($key in 'Repo','Prompt','Branch','Policy','Resume','Status') {
    $value = Get-Variable -Name $key -ValueOnly
    if ($value) {
        if ($key -in 'Repo','Policy') { $value = (Resolve-Path -LiteralPath $value).Path }
        $arguments += "--$($key.ToLowerInvariant())=$value"
    }
}
if ($DryRun) { $arguments += '--dry-run' }
if ($Help) { $arguments += '--help' }
if ($PolicyHash) { $arguments += "--policy-hash=$PolicyHash" }
Invoke-HostPython 'src.cli' $arguments
exit 0
