$ErrorActionPreference = 'Stop'
$ProjectRoot = (Get-Location).Path
$ZipPath = Join-Path $ProjectRoot 'phase2_fasttrack_patch_20261118.zip'
if (-not (Test-Path $ZipPath)) { throw "Patch ZIP not found: $ZipPath. Copy it into the project root first." }
$RequiredExisting = @('production\phase2_pipeline_v1.py')
$PatchFiles = @('production\phase2_pipeline_v1.py','tests\test_phase2_generation_failure_status.py')
foreach ($Relative in $RequiredExisting) {
    if (-not (Test-Path (Join-Path $ProjectRoot $Relative))) {
        throw "Required project path missing: $Relative. No files changed."
    }
}
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$Backup = Join-Path $ProjectRoot "backups\phase2_fasttrack_patch_$Stamp"
$Temp = Join-Path $env:TEMP "phase2_fasttrack_patch_$Stamp"
New-Item -ItemType Directory -Force -Path $Backup,$Temp | Out-Null
try {
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $Temp -Force
    foreach ($Relative in $PatchFiles) {
        $Source = Join-Path $Temp $Relative
        if (-not (Test-Path $Source)) { throw "Patch archive missing required file: $Relative" }
        $Target = Join-Path $ProjectRoot $Relative
        if (Test-Path $Target) {
            $BackupTarget = Join-Path $Backup $Relative
            New-Item -ItemType Directory -Force -Path (Split-Path $BackupTarget -Parent) | Out-Null
            Copy-Item -LiteralPath $Target -Destination $BackupTarget -Force
        }
    }
    foreach ($Relative in $PatchFiles) {
        $Source = Join-Path $Temp $Relative
        $Target = Join-Path $ProjectRoot $Relative
        Copy-Item -LiteralPath $Source -Destination $Target -Force
    }
    $Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $Python)) { throw 'Project .venv Python not found; files copied but validation could not run.' }
    & $Python -m py_compile (Join-Path $ProjectRoot 'production\phase2_pipeline_v1.py')
    if ($LASTEXITCODE -ne 0) { throw 'Python compilation failed.' }
    & $Python (Join-Path $ProjectRoot 'production\phase2_pipeline_v1.py') --self-test
    if ($LASTEXITCODE -ne 0) { throw 'Phase 2 pipeline self-test failed.' }
    & $Python -m pytest -q --import-mode=importlib (Join-Path $ProjectRoot 'tests\test_phase2_safety_integration_v1.py') (Join-Path $ProjectRoot 'tests\test_phase2_generation_failure_status.py') (Join-Path $ProjectRoot 'tests\test_script_completeness_gate_v1.py')
    if ($LASTEXITCODE -ne 0) { throw 'Targeted Phase 2 regression tests failed.' }
    Write-Host "PATCH INSTALLED AND VALIDATED" -ForegroundColor Green
    Write-Host "Backup: $Backup"
    Write-Host 'Research decision unchanged. No Gemini generation, render, or upload executed.'
}
catch {
    Write-Host "PATCH/VALIDATION ERROR: $_" -ForegroundColor Red
    Write-Host "Backup retained at: $Backup" -ForegroundColor Yellow
    throw
}
finally {
    if (Test-Path $Temp) { Remove-Item -LiteralPath $Temp -Recurse -Force }
}
