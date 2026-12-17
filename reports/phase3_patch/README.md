# Phase 3 Visual Pipeline Patch

## Scope
- Scene-aware local procedural visual motifs for finance, psychology, power, habits/time, and social/phone scenes.
- Removes the hardcoded pilot topic from the visual engine. A topic ID is required for production runs.
- Adds path traversal validation.
- Adds explicit provenance support for project-authored local procedural assets.
- Makes manifest/topic mismatch a hard failure.
- Integrates visual generation and the originality gate after Phase 2 script gates pass.
- Adds 8 regression tests.

## Safety
This patch does not enable production approval, rendering, YouTube upload, or public upload.
It does not modify `config/channel.yaml`; the existing USA/American-English channel configuration is preserved.
Procedural artwork is not photorealistic AI imagery. Semantic scene matching is keyword-driven, not vision-model verification.
The originality gate may HOLD when the cross-topic script corpus is insufficient. This is intentional.

## Apply
Extract the ZIP into a folder under the project, then from `G:\youtube automation` run:
`powershell -ExecutionPolicy Bypass -File ".\reports\phase3_patch\APPLY_PHASE3.ps1"`

The script creates a timestamped backup before replacing the two existing production files.
