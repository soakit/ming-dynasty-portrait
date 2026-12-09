param(
    [int]$StartOffset = 0,
    [int]$BatchSize = 100,
    [int]$Workers = 4,
    [int]$MaxBatches = 30
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot "audit_review_candidate_quality.py"
$offset = [Math]::Max(0, $StartOffset)
$batchSize = [Math]::Max(1, $BatchSize)
$workers = [Math]::Max(1, $Workers)

for ($index = 0; $index -lt $MaxBatches; $index++) {
    Write-Host "Scoring candidates at offset $offset..."
    $output = & py -3 $script --job-offset $offset --max-candidates $batchSize --workers $workers
    if ($LASTEXITCODE -notin @(0, 1)) {
        throw "Candidate scoring failed at offset $offset with exit code $LASTEXITCODE"
    }
    $report = $output | ConvertFrom-Json
    Write-Host ("  candidates={0}, reused={1}, measured={2}, rejected={3}" -f `
        $report.candidate_count, `
        $report.reused_previous_count, `
        $report.measured_now, `
        $report.hard_rejected_count)
    if ($report.candidate_count -eq 0) {
        break
    }
    $offset += $batchSize
}

Write-Host "Finalizing complete quality manifest..."
& py -3 $script --workers $workers
if ($LASTEXITCODE -notin @(0, 1)) {
    throw "Final candidate quality report failed with exit code $LASTEXITCODE"
}
