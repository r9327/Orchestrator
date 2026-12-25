[CmdletBinding()]
param(
    [string]$Repo, [string]$Prompt, [string]$Branch, [string]$Policy,
    [string]$Resume, [string]$Status, [switch]$DryRun, [switch]$Help,
    [switch]$Install, [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
if ($Install -or $Uninstall) {
    $directory = Join-Path $HOME '.agent-orchestrator'
    if ($Install -and $Uninstall) { throw 'Choose one installation action' }
    $link = Join-Path $directory 'Orchestrator.ps1'
    $marker = '# Managed Orchestrator V1 launcher'
    if ((Test-Path -LiteralPath $link) -and (Get-Content -LiteralPath $link -TotalCount 1) -ne $marker) {
        throw 'Existing unmanaged launcher preserved'
    }
    if ($Uninstall) {
        if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link }
    } else {
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
        $source = $PSCommandPath.Replace("'", "''")
        if ($PSCommandPath -eq $link) { exit 0 }
        $definition = Get-Content -Raw -LiteralPath $PSCommandPath
        $parameters = $definition.Substring(0, $definition.IndexOf('$ErrorActionPreference'))
        Set-Content -LiteralPath $link -Encoding UTF8 -Value "$marker`n$parameters`n& '$source' @PSBoundParameters`nexit `$LASTEXITCODE"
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
Push-Location -LiteralPath $PSScriptRoot
try {
    if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
        & py -3 -B -m src.cli @arguments
    } else {
        & python -B -m src.cli @arguments
    }
    $result = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $result
