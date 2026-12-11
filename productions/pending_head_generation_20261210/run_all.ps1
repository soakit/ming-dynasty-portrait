$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = (Get-Command py).Source
$statusPath = Join-Path $PSScriptRoot "status.json"

$jobs = @(
    @{
        Label = "609_882_round1"
        Run = "productions\609_pending_head_candidates_20261210"
        Round = 1
    },
    @{
        Label = "1_608_round1"
        Run = "productions\1_608_pending_head_candidates_20261210"
        Round = 1
    },
    @{
        Label = "609_882_round2"
        Run = "productions\609_pending_head_candidates_20261210"
        Round = 2
    },
    @{
        Label = "1_608_round2"
        Run = "productions\1_608_pending_head_candidates_20261210"
        Round = 2
    },
    @{
        Label = "609_882_round3"
        Run = "productions\609_pending_head_candidates_20261210"
        Round = 3
    },
    @{
        Label = "1_608_round3"
        Run = "productions\1_608_pending_head_candidates_20261210"
        Round = 3
    }
)

function Write-Status {
    param(
        [string]$Status,
        [string]$Label,
        [string]$Message
    )

    [pscustomobject]@{
        status = $Status
        label = $Label
        message = $Message
        updated_at = [DateTimeOffset]::Now.ToString("o")
    } | ConvertTo-Json | Set-Content -Encoding utf8 -LiteralPath $statusPath
}

function Get-ActiveGeneration {
    Get-CimInstance Win32_Process |
        Where-Object {
            $_.CommandLine -like "*pending_head_candidates_20261210*round*.csv*" -and
            ($_.Name -match "^(python|py)")
        }
}

$active = Get-ActiveGeneration
while ($active) {
    Write-Status -Status "waiting" -Label "609_882_round1" `
        -Message "Waiting for the already-running round to finish."
    Start-Sleep -Seconds 20
    $active = Get-ActiveGeneration
}

Push-Location $projectRoot
try {
    foreach ($job in $jobs) {
        $manifest = Join-Path $projectRoot "$($job.Run)\manifests\round$($job.Round).csv"
        $candidates = Join-Path $projectRoot "$($job.Run)\candidates\round$($job.Round)"
        $state = Join-Path $projectRoot "$($job.Run)\generation\round$($job.Round).jsonl"
        $stdout = Join-Path $projectRoot "$($job.Run)\generation\round$($job.Round).stdout.log"
        $stderr = Join-Path $projectRoot "$($job.Run)\generation\round$($job.Round).stderr.log"

        New-Item -ItemType Directory -Force -Path $candidates, (Split-Path $state) |
            Out-Null

        $args = @(
            "scripts\generate_images.py",
            "--manifest", $manifest,
            "--output-dir", $candidates,
            "--state-file", $state,
            "--max-concurrent", "3",
            "--min-interval", "5",
            "--timeout", "300",
            "--retries", "2",
            "--max-consecutive-failures", "3"
        )

        $succeeded = $false
        for ($attempt = 1; $attempt -le 3; $attempt++) {
            Write-Status -Status "running" -Label $job.Label `
                -Message "Attempt $attempt of 3."
            & $python @args 1>> $stdout 2>> $stderr
            if ($LASTEXITCODE -eq 0) {
                $succeeded = $true
                break
            }
            Write-Status -Status "retrying" -Label $job.Label `
                -Message "Attempt $attempt exited with code $LASTEXITCODE."
            Start-Sleep -Seconds 30
        }
        if (-not $succeeded) {
            Write-Status -Status "failed" -Label $job.Label `
                -Message "Three sequential resumable attempts failed."
            exit 1
        }
    }
    Write-Status -Status "completed" -Label "all" `
        -Message "All six generation rounds completed."
}
finally {
    Pop-Location
}
