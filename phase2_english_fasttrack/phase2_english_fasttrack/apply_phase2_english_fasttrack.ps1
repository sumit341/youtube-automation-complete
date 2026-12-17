param(
    [switch]$RunOfflinePilot
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Get-Location).Path
$PatchRoot = Join-Path $PSScriptRoot "patch"
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"

Write-Host "`n========== PHASE 2 ENGLISH-USA FAST TRACK ==========" -ForegroundColor Cyan
Write-Host "Project: $RepoRoot"

if (!(Test-Path -LiteralPath (Join-Path $RepoRoot "production\phase2_pipeline_v1.py"))) {
    throw "Run from the YouTube Automation project root. No files changed."
}
if (!(Test-Path -LiteralPath $Python)) {
    throw "Project virtual environment not found: $Python. No files changed."
}

$RelativeFiles = @(
    "production\draft_generator_v2.py",
    "production\automated_voiceover_engine_v1.py",
    "tests\test_phase2_safety_integration_v1.py",
    "tests\test_phase2_english_draft_contract.py"
)

foreach ($Relative in $RelativeFiles) {
    $Source = Join-Path $PatchRoot $Relative
    if (!(Test-Path -LiteralPath $Source -PathType Leaf)) {
        throw "Patch source missing: $Source. No files changed."
    }
}

# Fail closed if the local project has drifted from the exact source reviewed for this patch.
$DraftPath = Join-Path $RepoRoot "production\draft_generator_v2.py"
$VoicePath = Join-Path $RepoRoot "production\automated_voiceover_engine_v1.py"
$SafetyTestPath = Join-Path $RepoRoot "tests\test_phase2_safety_integration_v1.py"

$DraftText = Get-Content -LiteralPath $DraftPath -Raw
$VoiceText = Get-Content -LiteralPath $VoicePath -Raw
$SafetyTestText = Get-Content -LiteralPath $SafetyTestPath -Raw

if ($DraftText -notmatch 'Raat ke 11:30 baj rahe hain' -or
    $DraftText -notmatch 'Conversational Roman Hinglish') {
    throw "Draft generator does not match the reviewed baseline. No files changed; send the current file for a safe rebase."
}
if ($VoiceText -notmatch 'VOICE\s*=\s*"hi-IN-MadhurNeural"' -or
    $SafetyTestText -notmatch 'startswith\("hi-IN-"\)') {
    throw "Voiceover/test baseline differs from the reviewed source. No files changed; send current files for a safe rebase."
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupRoot = Join-Path $RepoRoot "backups\phase2_english_fasttrack_$Stamp"
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null

$Applied = @()
try {
    Write-Host "`n===== BACKUP AND APPLY =====" -ForegroundColor Cyan
    foreach ($Relative in $RelativeFiles) {
        $Destination = Join-Path $RepoRoot $Relative
        $Source = Join-Path $PatchRoot $Relative
        $Backup = Join-Path $BackupRoot $Relative
        $Parent = Split-Path -Parent $Backup
        New-Item -ItemType Directory -Path $Parent -Force | Out-Null

        if (Test-Path -LiteralPath $Destination -PathType Leaf) {
            Copy-Item -LiteralPath $Destination -Destination $Backup -Force
        }
        Copy-Item -LiteralPath $Source -Destination $Destination -Force
        $Applied += $Relative
    }

    Write-Host "`n===== COMPILE CHECK =====" -ForegroundColor Cyan
    & $Python -m py_compile `
        ".\production\draft_generator_v2.py" `
        ".\production\automated_voiceover_engine_v1.py" `
        ".\tests\test_phase2_safety_integration_v1.py" `
        ".\tests\test_phase2_english_draft_contract.py"
    if ($LASTEXITCODE -ne 0) { throw "Python compile check failed." }

    Write-Host "`n===== FULL PROJECT TEST SUITE =====" -ForegroundColor Cyan
    & $Python -m pytest -q --import-mode=importlib .\tests
    if ($LASTEXITCODE -ne 0) { throw "Full project tests failed." }
}
catch {
    Write-Host "`nVALIDATION FAILED — RESTORING ONLY THE FILES THIS PATCH TOUCHED" -ForegroundColor Red
    foreach ($Relative in $Applied) {
        $Destination = Join-Path $RepoRoot $Relative
        $Backup = Join-Path $BackupRoot $Relative
        if (Test-Path -LiteralPath $Backup -PathType Leaf) {
            Copy-Item -LiteralPath $Backup -Destination $Destination -Force
        }
        elseif (Test-Path -LiteralPath $Destination -PathType Leaf) {
            Remove-Item -LiteralPath $Destination -Force
        }
    }
    throw
}

Write-Host "`nPATCH AND FULL TEST SUITE PASSED." -ForegroundColor Green
Write-Host "Backup: $BackupRoot" -ForegroundColor Cyan

$DecisionFile = Join-Path $RepoRoot "data\research\youtube_universe_v33\research_review_decisions_v33.csv"
$Decision = "MISSING"
if (Test-Path -LiteralPath $DecisionFile) {
    $Matches = @(Import-Csv -LiteralPath $DecisionFile | Where-Object {
        $_.video_id -eq "E1irX9cDX8U"
    })
    if ($Matches.Count -eq 1) {
        $Decision = ([string]$Matches[0].research_decision).Trim().ToUpperInvariant()
    }
    elseif ($Matches.Count -gt 1) {
        $Decision = "AMBIGUOUS"
    }
}

Write-Host "`nCanonical pilot research decision: $Decision" -ForegroundColor Yellow

if ($Decision -ne "APPROVE") {
    Write-Host "Offline pilot NOT run. Research approval is not APPROVE; no approval file was changed." -ForegroundColor Yellow
    Write-Host "Code patch and tests are complete. Resolve research review independently before a pilot run."
    Write-Host "Gemini, Edge TTS, rendering and upload were not executed."
    return
}

if (-not $RunOfflinePilot) {
    Write-Host "Research is approved, but the offline pilot was not requested in this invocation." -ForegroundColor Yellow
    Write-Host "To run the local-only pilot later, use this script again with -RunOfflinePilot."
    Write-Host "No Gemini, external TTS, rendering or upload was executed."
    return
}

Write-Host "`n===== RUNNING LOCAL-ONLY OFFLINE PILOT =====" -ForegroundColor Cyan
& $Python ".\production\phase2_pipeline_v1.py" --topic-id "E1irX9cDX8U" --offline-pilot-draft
$PipelineExit = $LASTEXITCODE
if ($PipelineExit -ne 0) {
    Write-Host "Pipeline returned $PipelineExit. Inspect its newest report; no gates were bypassed." -ForegroundColor Yellow
}
Write-Host "Gemini/API: not called. Edge TTS: not called. Render: not authorized. Upload: not authorized."
