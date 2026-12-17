$ErrorActionPreference = "Stop"

# Run from the YouTube Automation project root.
$RepoRoot = (Get-Location).Path
$ScriptRoot = $PSScriptRoot
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot "production\phase2_pipeline_v1.py"))) {
    throw "Run this installer from the YouTube Automation project root."
}
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Project virtual environment not found: $Python"
}

# The ZIP contains a top-level phase2_stabilization_patch folder.
# Support both the extracted ZIP layout and a patch folder beside this script.
$PatchCandidates = @(
    (Join-Path $ScriptRoot "phase2_stabilization_patch\phase2_stabilization_patch\patch"),
    (Join-Path $ScriptRoot "phase2_stabilization_patch\patch"),
    (Join-Path $ScriptRoot "patch"),
    (Join-Path (Split-Path -Parent $ScriptRoot) "patch")
)
$PatchRoot = $null
foreach ($Candidate in $PatchCandidates) {
    if (Test-Path -LiteralPath (Join-Path $Candidate "production\phase2_pipeline_v1.py")) {
        $PatchRoot = $Candidate
        break
    }
}
if (-not $PatchRoot) {
    Write-Host "Patch folder was not found. Checked these locations:" -ForegroundColor Red
    $PatchCandidates | ForEach-Object { Write-Host $_ }
    throw "Extract phase2_stabilization_patch.zip into the project root and retry. No project files were changed."
}

$RelativeFiles = @(
    "production\phase2_pipeline_v1.py",
    "production\script_completeness_gate_v1.py",
    "production\draft_generator_v2.py",
    "production\premium_originality_gate_v1_3.py",
    "production\central_production_gate_v1.py",
    "production\automated_fact_check_v2.py",
    "production\automated_voiceover_engine_v1.py",
    "tests\test_script_completeness_gate_v1.py",
    "tests\test_phase2_safety_integration_v1.py",
    "tests\test_phase2_completeness_enforcement.py",
    "tests\test_premium_originality_baseline.py"
)

# Validate every source before creating a backup or modifying the project.
$Missing = @()
foreach ($Relative in $RelativeFiles) {
    $Source = Join-Path $PatchRoot $Relative
    if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) {
        $Missing += $Source
    }
}
if ($Missing.Count -gt 0) {
    Write-Host "Patch package is incomplete:" -ForegroundColor Red
    $Missing | ForEach-Object { Write-Host $_ }
    throw "Preflight failed. No project files were changed."
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupRoot = Join-Path $RepoRoot "backups\phase2_stabilization_$Stamp"
New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
$NewFiles = @()
$AppliedFiles = @()

try {
    Write-Host "`n===== APPLYING PHASE 2 STABILIZATION PATCH =====" -ForegroundColor Cyan
    Write-Host "Patch source: $PatchRoot"

    foreach ($Relative in $RelativeFiles) {
        $Source = Join-Path $PatchRoot $Relative
        $Destination = Join-Path $RepoRoot $Relative
        $DestinationParent = Split-Path -Parent $Destination
        New-Item -ItemType Directory -Path $DestinationParent -Force | Out-Null

        if (Test-Path -LiteralPath $Destination -PathType Leaf) {
            $BackupPath = Join-Path $BackupRoot $Relative
            New-Item -ItemType Directory -Path (Split-Path -Parent $BackupPath) -Force | Out-Null
            Copy-Item -LiteralPath $Destination -Destination $BackupPath -Force
        }
        else {
            $NewFiles += $Relative
        }

        Copy-Item -LiteralPath $Source -Destination $Destination -Force
        $AppliedFiles += $Relative
    }

    Write-Host "`n===== PYTHON COMPILE CHECK =====" -ForegroundColor Cyan
    $ProductionFiles = @($RelativeFiles | Where-Object { $_ -like "production\*.py" })
    $CompileArgs = @("-m", "py_compile") + @($ProductionFiles | ForEach-Object { ".\$_" })
    & $Python @CompileArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Python compile check failed."
    }

    Write-Host "`n===== FULL PROJECT REGRESSION TESTS =====" -ForegroundColor Cyan
    & $Python -m pytest -q --import-mode=importlib .\tests
    if ($LASTEXITCODE -ne 0) {
        throw "Regression tests failed."
    }
}
catch {
    Write-Host "`nPATCH VALIDATION FAILED - ROLLING BACK PATCH FILES" -ForegroundColor Red
    foreach ($Relative in $AppliedFiles) {
        $Destination = Join-Path $RepoRoot $Relative
        $BackupPath = Join-Path $BackupRoot $Relative
        if (Test-Path -LiteralPath $BackupPath -PathType Leaf) {
            Copy-Item -LiteralPath $BackupPath -Destination $Destination -Force
        }
        elseif ($NewFiles -contains $Relative) {
            Remove-Item -LiteralPath $Destination -Force -ErrorAction SilentlyContinue
        }
    }
    throw
}

Write-Host "`nPATCH APPLIED; REGRESSION TESTS PASSED." -ForegroundColor Green
Write-Host "Backup: $BackupRoot" -ForegroundColor Cyan

# Offline pilot only. No Gemini, external TTS, render, or upload authorization.
Write-Host "`n===== OFFLINE PILOT PHASE 2 RUN =====" -ForegroundColor Cyan
& $Python .\production\phase2_pipeline_v1.py --topic-id E1irX9cDX8U --offline-pilot-draft
$PipelineExitCode = $LASTEXITCODE

$LatestRun = Get-ChildItem ".\reports\phase2_runs" -Directory |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
if (-not $LatestRun) {
    throw "Pipeline report directory was not created. Pipeline exit code: $PipelineExitCode"
}
$ReportPath = Join-Path $LatestRun.FullName "phase2_pipeline_report.json"
if (-not (Test-Path -LiteralPath $ReportPath -PathType Leaf)) {
    throw "Pipeline report missing: $ReportPath"
}
$Report = Get-Content -LiteralPath $ReportPath -Raw | ConvertFrom-Json

$LocalGatesPassed = (
    $Report.script_completeness_status -eq "PASS" -and
    $Report.fact_check_status -eq "PASS" -and
    $Report.script_qa_status -eq "PASS" -and
    $Report.visual_originality_status -eq "PASS_ORIGINALITY_GATE" -and
    $Report.central_production_gate_status -eq "PASS_TO_RENDER"
)
$SafeHold = (
    $LocalGatesPassed -and
    $Report.status -eq "HOLD_VOICEOVER_NOT_AUTHORIZED" -and
    $Report.render_authorized -eq $false -and
    $Report.upload_authorized -eq $false -and
    $Report.public_upload_authorization -eq $false
)

if ($SafeHold) {
    Write-Host "`n===== OFFLINE PHASE 2 LOCAL GATES PASSED =====" -ForegroundColor Green
    Write-Host "Long script words: $($Report.long_script_words)"
    Write-Host "Short script words: $($Report.short_script_words)"
    Write-Host "Fact-check: $($Report.fact_check_status)"
    Write-Host "Script QA: $($Report.script_qa_status)"
    Write-Host "Visual originality: $($Report.visual_originality_status)"
    Write-Host "Central production gate: $($Report.central_production_gate_status)"
    Write-Host "Voiceover skipped; external TTS not authorized."
    Write-Host "Render authorized: False"
    Write-Host "Upload authorized: False"
    Write-Host "Report: $ReportPath" -ForegroundColor Cyan
    Write-Host "Backup: $BackupRoot" -ForegroundColor Cyan
}
else {
    Write-Host "`nOFFLINE PIPELINE DID NOT REACH THE EXPECTED SAFE HOLD." -ForegroundColor Red
    Write-Host "Pipeline status: $($Report.status)"
    Write-Host "Pipeline exit code: $PipelineExitCode"
    Write-Host "Failure queue:"
    $Report.failure_queue | ConvertTo-Json -Depth 8
    Write-Host "Report: $ReportPath" -ForegroundColor Yellow
    Write-Host "Patch remains installed because compile and regression tests passed."
    throw "Offline pipeline did not reach the expected safe hold. Review the report above."
}
