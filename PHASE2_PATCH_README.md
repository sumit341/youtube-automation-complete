# Phase 2 integration patch — operator notes

## What this patch changes

- Adds a fail-closed canonical research decision guard. The authoritative file is
  `data/research/youtube_universe_v33/research_review_decisions_v33.csv`.
  A topic must have exactly one row with `APPROVE` or `APPROVE_RESEARCH`.
  Missing, duplicate, blank, `PENDING`, or any other decision blocks generation.
- Enforces the decision before Gemini generation, fact-check, script QA, visual
  generation, voiceover, central production checks, and rendering.
- Adds the long-script completeness stage to the main Phase 2 pipeline.
- Connects the main pipeline to the central production gate and voiceover stage.
- Aligns the voice with the channel's `en-US` setting and strips headings,
  claim mappings, and draft notes from narration text.
- Adds a bounded regeneration queue worker. It is dry-run by default; `--execute`
  is required before it makes a Gemini request.
- Adds an optional FFmpeg still-scene MP4 assembler. It requires both passing
  automated gates and the explicit `--authorize-render` switch.
- Extends the local n8n bridge with an opt-in `phase2` action. It requires
  `confirm_paid_generation: true`; optional rendering additionally requires
  `authorize_render: true` and `confirm_render: true`.
- No upload endpoint or public-upload authorization is added.

## Important limitations

- The renderer is a still-image slideshow with voiceover, not generated motion
  footage. It does not add captions, music, or advanced transitions.
- Edge TTS pronunciation and semantic accuracy are not independently verified.
- Fact-checking is deterministic claim/evidence traceability; it is not a
  scientific truth verifier.
- Visual checks validate technical integrity and declared provenance; they do
  not prove that each image semantically matches narration.
- Gemini generation, Edge TTS and FFmpeg execution were not run while preparing
  this patch. No API request, render, or upload was made.
- The current pilot's canonical research decision remains `PENDING`; the patch
  deliberately blocks its production pipeline until a human reviewer updates
  that one canonical decision.

## Local commands after applying

Run offline tests/self-tests first:

```powershell
py -3.12 -m compileall -q .\app .\production .\tests
py -3.12 -m unittest tests.test_phase2_safety_integration_v1 -v
py -3.12 .\production\gemini_draft_generator_v1.py --self-test
py -3.12 .\production\phase2_pipeline_v1.py --self-test
py -3.12 .\production\automated_visual_engine_v1.py --self-test
py -3.12 .\production\automated_voiceover_engine_v1.py --self-test
py -3.12 .\production\phase2_integrated_gate_v1.py --self-test
```

The pilot preflight should currently stop with `HOLD_RESEARCH_APPROVAL`:

```powershell
py -3.12 .\production\phase2_pipeline_v1.py --topic-id E1irX9cDX8U
```

Do not change the decision to APPROVE just to test the software. A reviewer must
make that decision based on the research.

The queue worker is dry-run by default:

```powershell
py -3.12 .\production\script_regeneration_worker_v1.py --topic-id E1irX9cDX8U
```

Only when you intentionally authorize a Gemini regeneration request:

```powershell
py -3.12 .\production\script_regeneration_worker_v1.py --topic-id E1irX9cDX8U --execute
```

The full pipeline may make Gemini requests. Run it only when you explicitly
accept the provider's usage/quota implications. To authorize local MP4 rendering
after all gates pass, add `--authorize-render`:

```powershell
py -3.12 .\production\phase2_pipeline_v1.py --topic-id E1irX9cDX8U --authorize-render
```

This does not upload to YouTube. Public upload remains separately disabled and
requires a future explicit publishing workflow and authorization.

## n8n bridge request contract

POST to the bridge `/run` endpoint with the existing `X-Bridge-Token` header.

Phase 2 generation (requires explicit paid-generation confirmation):

```json
{
  "action": "phase2",
  "topic_id": "E1irX9cDX8U",
  "confirm_paid_generation": true
}
```

Add both flags only when local rendering is also explicitly authorized:

```json
{
  "action": "phase2",
  "topic_id": "E1irX9cDX8U",
  "confirm_paid_generation": true,
  "authorize_render": true,
  "confirm_render": true
}
```

Keep the bridge token in n8n credentials/secret storage; never hard-code it in a
workflow export or paste it into chat.
