from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "production" / "phase2_pipeline_v1.py"
SPEC = importlib.util.spec_from_file_location("phase2_pipeline_generation_test", MODULE)
PIPELINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PIPELINE)


def test_bounded_completeness_failure_is_classified():
    result = PIPELINE.classify_generation_failure("pilot", {
        "video_id": "pilot",
        "status": "NEEDS_REGENERATION",
        "reason": "LONG_SCRIPT_COMPLETENESS_RANGE_NOT_MET",
        "long_script_word_count": 295,
        "minimum_words": 900,
        "maximum_words": 1200,
        "generation_attempts": 3,
    })
    assert result is not None
    assert result["status"] == "GENERATION_RETRIES_EXHAUSTED"
    assert result["long_script_word_count"] == 295
    assert result["generation_attempts"] == 3
    assert result["production_approved"] is False
    assert result["render_authorized"] is False
    assert result["upload_authorized"] is False


def test_mismatched_topic_is_rejected():
    assert PIPELINE.classify_generation_failure("pilot", {
        "video_id": "another-topic",
        "status": "NEEDS_REGENERATION",
        "long_script_word_count": 295,
        "generation_attempts": 3,
    }) is None


def test_malformed_failure_report_is_rejected():
    assert PIPELINE.classify_generation_failure("pilot", {
        "video_id": "pilot",
        "status": "NEEDS_REGENERATION",
        "long_script_word_count": -1,
        "generation_attempts": 3,
    }) is None


def test_non_completeness_failure_is_not_relabelled():
    assert PIPELINE.classify_generation_failure("pilot", {
        "video_id": "pilot",
        "status": "API_ERROR",
        "long_script_word_count": 295,
        "generation_attempts": 3,
    }) is None
