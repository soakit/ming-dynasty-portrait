param(
    [int]$Port = 8765,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$arguments = @(
    "-3",
    "scripts\head_review_app.py",
    "--port",
    "$Port"
)

if ($NoBrowser) {
    $arguments += "--no-browser"
}

& py @arguments
