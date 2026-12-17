$ErrorActionPreference = "Stop"

$PatchRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = (Get-Location).Path

$required = @(
    "production\automated_visual_engine_v1.py",
    "production\phase2_pipeline_v1.py",
    "production\premium_originality_gate_v1_3.py",
    "tests"
)

foreach ($item in $required) {
    if (-not (Test-Path (Join-Path $PatchRoot $item))) {
        throw "Patch file missing: $item"
    }
}

if (-not (Test-Path (Join-Path $ProjectRoot "production\phase2_pipeline_v1.py"))) {
    throw "Run this script from the project root: G:\youtube automation"
}
if (-not (Test-Path (Join-Path $ProjectRoot "config\channel.yaml"))) {
    throw "Project config/channel.yaml not found. Wrong project directory."
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$backup = Join-Path $ProjectRoot "backups\phase3_visual_patch_$stamp"
New-Item -ItemType Directory -Force $backup | Out-Null

$targets = @(
    "production\automated_visual_engine_v1.py",
    "production\phase2_pipeline_v1.py"
)
foreach ($relative in $targets) {
    $source = Join-Path $ProjectRoot $relative
    if (Test-Path $source) {
        $destination = Join-Path $backup $relative
        New-Item -ItemType Directory -Force (Split-Path -Parent $destination) | Out-Null
        Copy-Item -LiteralPath $source -Destination $destination
    }
}

foreach ($relative in @(
    "production\automated_visual_engine_v1.py",
    "production\phase2_pipeline_v1.py",
    "production\premium_originality_gate_v1_3.py",
    "tests\test_phase3_visual_pipeline.py"
)) {
    $source = Join-Path $PatchRoot $relative
    $destination = Join-Path $ProjectRoot $relative
    New-Item -ItemType Directory -Force (Split-Path -Parent $destination) | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Force
}

Write-Host "`nPHASE 3 PATCH APPLIED" -ForegroundColor Green
Write-Host "Backup: $backup"
Write-Host "USA audience configuration was not changed."
Write-Host "Production approval: False"
Write-Host "Render authorization: False"
Write-Host "Upload authorization: False"
