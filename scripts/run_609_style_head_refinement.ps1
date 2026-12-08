param(
    [string]$Workspace = "D:\workspace\ming-dynasty-portrait"
)

$ErrorActionPreference = "Stop"
$production = Join-Path $Workspace "productions\609_882_head_style_refinement_20261207"
$manifestDir = Join-Path $production "manifests"
$outputDir = Join-Path $production "candidates"
$stateDir = Join-Path $production "generation"
$logPath = Join-Path $stateDir "full_run.log"

New-Item -ItemType Directory -Force -Path $outputDir, $stateDir | Out-Null

$waves = @(
    "609_620",
    "621_630",
    "631_700",
    "701_750",
    "751_810",
    "811_882"
)

foreach ($wave in $waves) {
    "* wave $wave start $(Get-Date -Format o)" | Out-File -FilePath $logPath -Append -Encoding utf8
    & py -3 `
        (Join-Path $Workspace "scripts\generate_images.py") `
        --manifest (Join-Path $manifestDir "wave_$wave.csv") `
        --output-dir $outputDir `
        --state-file (Join-Path $stateDir "wave_$wave.jsonl") `
        --max-concurrent 3 `
        --min-interval 5 `
        --timeout 300 `
        --retries 2 `
        --max-consecutive-failures 3 *>> $logPath
    if ($LASTEXITCODE -ne 0) {
        "* wave $wave failed exit=$LASTEXITCODE $(Get-Date -Format o)" |
            Out-File -FilePath $logPath -Append -Encoding utf8
        exit $LASTEXITCODE
    }
    "* wave $wave complete $(Get-Date -Format o)" |
        Out-File -FilePath $logPath -Append -Encoding utf8
}

exit 0
