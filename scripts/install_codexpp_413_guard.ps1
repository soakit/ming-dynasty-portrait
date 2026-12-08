[CmdletBinding(SupportsShouldProcess)]
param()

$ErrorActionPreference = "Stop"

$sourceRoot = Join-Path $PSScriptRoot "codexpp\413-body-guard"
$userScriptsRoot = Join-Path $env:APPDATA "Codex++\user_scripts"
$targetRoot = Join-Path $userScriptsRoot "413-body-guard"

if (-not (Test-Path -LiteralPath $sourceRoot -PathType Container)) {
    throw "Extension source not found: $sourceRoot"
}

if ($PSCmdlet.ShouldProcess($targetRoot, "Install Codex++ 413 body guard")) {
    New-Item -ItemType Directory -Path $targetRoot -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $sourceRoot "codexpp.json") -Destination $targetRoot -Force
    Copy-Item -LiteralPath (Join-Path $sourceRoot "README.md") -Destination $targetRoot -Force

    $sourceGateway = Join-Path $sourceRoot "gateway"
    $sourceLib = Join-Path $sourceRoot "lib"
    $targetGateway = Join-Path $targetRoot "gateway"
    $targetLib = Join-Path $targetRoot "lib"

    New-Item -ItemType Directory -Path $targetGateway, $targetLib -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $sourceGateway "request.mjs") -Destination $targetGateway -Force
    Copy-Item -LiteralPath (Join-Path $sourceLib "deinline-images.mjs") -Destination $targetLib -Force

    Write-Host "Installed Codex++ 413 guard at $targetRoot"
    Write-Host "Reload Codex++ user scripts or restart Codex++ to activate it."
}
