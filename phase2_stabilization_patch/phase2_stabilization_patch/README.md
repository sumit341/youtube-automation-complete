# Phase 2 Stabilization Patch — YouTube Automation

## What this package fixes

1. **Completeness gate is now mandatory.** The pipeline and central production gate both verify long-form (900–1,200 words) and Shorts (85–110 words). A QA PASS cannot override a failed word-count gate.
2. **Offline pilot generation is available.** `--offline-pilot-draft` uses the existing hand-authored controlled template for pilot `E1irX9cDX8U`, adds a creative package, and creates a fresh draft folder. It makes no Gemini/API request.
3. **First-script corpus handling is explicit.** If no earlier project scripts exist, the pilot is marked as the project-corpus baseline. This is not a claim of global or external originality. Later scripts are compared against this baseline.
4. **Central production gate checks completeness independently.**
5. **Source-verification claims are accurately described.** The fact checker checks source-review metadata and evidence links; it does not independently fetch or authenticate sources or prove scientific truth.
6. **External TTS is opt-in.** Microsoft Edge TTS is skipped unless `--execute-edge-tts` is supplied. The default voice is a Hindi neural voice (`hi-IN-MadhurNeural`).
7. Existing safety locks remain: production approval false, render not authorized by default, upload/public upload false.

## Apply patch and run the offline pilot

Save this ZIP in `F:\youtube automation`, extract it there, then run these commands in PowerShell:

```powershell
Set-Location "F:\youtube automation"
Expand-Archive -LiteralPath ".\phase2_stabilization_patch.zip" -DestinationPath ".\phase2_stabilization_patch" -Force
& ".\phase2_stabilization_patch\apply_and_run_phase2.ps1"
```

The script will:
- Back up every replaced file under `backups\phase2_stabilization_<timestamp>`.
- Apply the patch.
- Compile the changed Python files.
- Run the full project pytest suite.
- Roll back the patch files automatically if compile or regression tests fail.
- If tests pass, run the local-only pilot workflow.

The offline workflow does **not** pass `--execute-gemini`, `--execute-edge-tts`, or `--authorize-render`. It does not upload anything.

## Expected offline result

If the current research workspace passes its gates, the local workflow should create:
- A new pilot long script (the controlled template is 1,169 words).
- A new pilot Short (95 words).
- A new creative package.
- New local procedural still graphics (not photorealistic AI scenes).
- Fresh completeness, fact-check, QA, visual originality and central-gate reports.

The expected final status is `HOLD_VOICEOVER_NOT_AUTHORIZED`: this means the local gates passed and the pipeline intentionally stopped before contacting the external TTS service. The wrapper reports this as a successful offline run.

If the real research workspace produces a HOLD or FAIL, the wrapper prints the failure queue and report path. It does not bypass the gate.

## Important limits — please read

- The offline script template is **specific to pilot `E1irX9cDX8U`**. It is not a general-purpose script generator for new topics.
- Without a local language model or an explicitly configured generation provider, the project cannot create genuinely new, research-grounded scripts at scale for other topics. The offline template must not be reused as if it were unique content for other videos.
- The current visual engine creates local procedural still graphics. It does not generate photorealistic AI images or motion footage. The premium image-provider adapter still requires a configured provider and credentials.
- The source checker validates local review-status metadata and claim/evidence consistency. It does not independently authenticate the research sources or establish scientific truth.
- The first-script baseline only means there was no earlier project script to compare with. It is not an external plagiarism/originality check.
- Edge TTS requires the `edge-tts` Python package and internet access. It uses an external Microsoft service even though no API key is required. Do not use `--execute-edge-tts` unless you explicitly accept that connection.
- MP4 assembly remains a separate explicit step using `--authorize-render`. Public upload remains disabled and requires separate authorization.

## Optional later steps (not run by the installer)

To use the free external Hindi TTS service after accepting its network connection:

```powershell
.\.venv\Scripts\python.exe -m pip install "edge-tts>=7.2,<8"
.\.venv\Scripts\python.exe .\production\phase2_pipeline_v1.py --topic-id E1irX9cDX8U --offline-pilot-draft --execute-edge-tts
```

Do not add `--authorize-render` unless you separately want local MP4 assembly. Do not use any upload command without explicit public-upload authorization.
