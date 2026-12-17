from __future__ import annotations

import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_module("research_approval_guard_v1", ROOT / "production" / "research_approval_guard_v1.py")
pipeline = load_module("phase2_pipeline_v1", ROOT / "production" / "phase2_pipeline_v1.py")
voiceover = load_module("automated_voiceover_engine_v1", ROOT / "production" / "automated_voiceover_engine_v1.py")
generator = load_module("gemini_draft_generator_v1", ROOT / "production" / "gemini_draft_generator_v1.py")
renderer = load_module("video_renderer_v1", ROOT / "production" / "video_renderer_v1.py")


class ApprovalGateTests(unittest.TestCase):
    def make_csv(self, directory, rows):
        path = Path(directory) / "decisions.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["video_id", "research_decision", "reviewer_notes", "decided_at"],
            )
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_pending_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [{
                "video_id": "pilot", "research_decision": "PENDING",
                "reviewer_notes": "Awaiting review", "decided_at": "",
            }])
            with self.assertRaisesRegex(guard.ResearchApprovalError, "NOT_APPROVED:PENDING"):
                guard.read_research_decision("pilot", path)

    def test_exact_approval_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [{
                "video_id": "pilot", "research_decision": "APPROVE",
                "reviewer_notes": "Reviewed and approved", "decided_at": "2026-11-18",
            }])
            result = guard.read_research_decision("pilot", path)
            self.assertEqual(result["research_decision"], "APPROVE")

    def test_duplicate_decisions_are_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            row = {"video_id": "pilot", "research_decision": "APPROVE"}
            path = self.make_csv(directory, [row, row])
            with self.assertRaisesRegex(guard.ResearchApprovalError, "FOUND_2"):
                guard.read_research_decision("pilot", path)

    def test_missing_decision_is_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [])
            with self.assertRaisesRegex(guard.ResearchApprovalError, "FOUND_0"):
                guard.read_research_decision("pilot", path)

    def test_pipeline_preflight_blocks_pending(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [{
                "video_id": "pilot", "research_decision": "PENDING",
            }])
            original = pipeline.DECISIONS_FILE
            pipeline.DECISIONS_FILE = path
            try:
                status, detail = pipeline.canonical_research_decision("pilot")
            finally:
                pipeline.DECISIONS_FILE = original
            self.assertEqual(status, "HOLD")
            self.assertIn("NOT_APPROVED:PENDING", detail)

    def test_generator_blocks_pending_before_api(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [{
                "video_id": "pilot", "research_decision": "PENDING",
            }])
            original = generator.DECISIONS_FILE
            generator.DECISIONS_FILE = path
            try:
                with self.assertRaisesRegex(RuntimeError, "PENDING"):
                    generator.require_research_approval("pilot")
            finally:
                generator.DECISIONS_FILE = original

    def test_pipeline_requires_explicit_gemini_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_csv(directory, [{
                "video_id": "pilot", "research_decision": "APPROVE",
            }])
            original = pipeline.DECISIONS_FILE
            pipeline.DECISIONS_FILE = path
            try:
                result = pipeline.run("pilot", execute_gemini=False)
            finally:
                pipeline.DECISIONS_FILE = original
            self.assertEqual(result, 2)


class VoiceAndRenderTests(unittest.TestCase):
    def test_voiceover_extracts_narration_only(self):
        text = """# Long script
Topic: Example
Status: DRAFT ONLY

## HOOK

This is the opening narration.

Claim mapping: C01

## CONTEXT

This is context narration.

## Draft notes

- Internal note that must not be spoken.
"""
        result = voiceover.extract_narration(text)
        self.assertIn("opening narration", result)
        self.assertIn("context narration", result)
        self.assertNotIn("Claim mapping", result)
        self.assertNotIn("Internal note", result)
        self.assertNotIn("DRAFT ONLY", result)

    def test_voice_matches_channel_locale(self):
        self.assertTrue(voiceover.VOICE.startswith("hi-IN-"))

    def test_renderer_rejects_path_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "package"
            root.mkdir()
            escaped = root.parent / "outside.jpg"
            self.assertFalse(renderer.inside(escaped, root))


if __name__ == "__main__":
    unittest.main(verbosity=2)
