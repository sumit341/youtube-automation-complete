# Phase 2 English-USA Fast Track Patch

## What this patch changes

- Rewrites the offline pilot script and creative package in American English.
- Keeps the pilot-specific research claims, populations, numeric findings, evidence limitations, and claim mappings.
- Keeps C03 excluded from narration and creative claim mappings.
- Produces a 1,070-word long-form narration and a 108-word Short with the current configured ranges (900–1,200 and 85–110).
- Replaces the misleading hard-coded completeness `PASS` in the draft manifest with a calculated status.
- Changes the Edge TTS default voice configuration to `en-US-GuyNeural` / `en-US`. This is a configurable default, not a verified voice audition; no TTS request is made by the installer.
- Updates the stale Hindi voice-locale test and adds English script-contract tests.

## Important current approval state

The latest user-provided terminal output showed the canonical decision for pilot `E1irX9cDX8U` as `PENDING` ("Awaiting independent research review; not approved."). This patch does not change that decision. The installer reads the canonical decision and refuses to run the offline pilot unless it is exactly `APPROVE`.

## Apply from PowerShell

1. Extract this folder into `F:\youtube automation` so the folder is:
   `F:\youtube automation\phase2_english_fasttrack\`
2. Open PowerShell and run:

```powershell
Set-Location "F:\youtube automation"
powershell -NoProfile -ExecutionPolicy Bypass -File ".\phase2_english_fasttrack\apply_phase2_english_fasttrack.ps1"
```

The installer:
- Checks that the local files match the reviewed baseline; if not, it stops without changes.
- Backs up only the four files it replaces.
- Applies the patch.
- Compiles changed Python files.
- Runs the complete local `tests` suite.
- Rolls back only the touched files if compilation or tests fail.
- Reads the canonical research decision without changing it.
- Does not run the pilot while the decision is `PENDING`.

If, after independent research review, the canonical decision is explicitly changed to `APPROVE`, and you want to run the offline pilot, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ".\phase2_english_fasttrack\apply_phase2_english_fasttrack.ps1" -RunOfflinePilot
```

The offline pilot makes no Gemini/API call and does not run Edge TTS, render or upload.

## Validation performed while building this patch

- Python compilation: passed for all changed Python files.
- Targeted regression tests against the supplied handoff source tree: 18 passed.
- A full-suite run against the handoff ZIP could not collect four tests because that ZIP intentionally omitted the `app/` and `publishing/` source trees. The installer therefore runs the full suite against the actual local project after applying the patch.

## Explicit limitations and authorization locks

- `en-US-GuyNeural` is the default US-English voice setting; no audio audition or availability check was performed. The voice can be changed before an explicitly authorized TTS run.
- Edge TTS uses an external Microsoft service and requires internet access. It remains behind `--execute-edge-tts`.
- Gemini/API generation remains behind its explicit authorization flag.
- Rendering remains behind `--authorize-render`.
- Production approval and upload/public-upload authorization remain false. No public upload is enabled.
- This offline script template remains specific to pilot `E1irX9cDX8U`; it is not a general-purpose generator for new topics.
