from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "phase2_pipeline_completeness_test",
    ROOT / "production" / "phase2_pipeline_v1.py",
)
PIPELINE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PIPELINE)


def fixtures():
    topic = "PILOT123"
    draft = (ROOT / "production" / "runs" / topic / "drafts" / "test").resolve()
    fact = {
        "report_version": "2.4", "status": "PASS", "topic_id": topic,
        "draft_directory": str(draft), "blockers": [],
    }
    qa = {
        "qa_version": PIPELINE.SCRIPT_QA_VERSION, "status": "PASS",
        "topic_id": topic, "draft_directory": str(draft),
        "passed_checks": 23, "total_checks": 23,
        "safety": {
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
        },
    }
    completeness = {
        "gate_version": "1.1", "video_id": topic,
        "draft_directory": str(draft), "status": "PASS",
        "word_count": 1000, "minimum_words": 900, "maximum_words": 1200,
        "short_word_count": 95, "short_minimum_words": 85, "short_maximum_words": 110,
        "safety": {
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
            "public_upload_authorized": False,
        },
    }
    return topic, draft, fact, qa, completeness


def test_valid_completeness_report_passes():
    topic, draft, fact, qa, completeness = fixtures()
    assert PIPELINE.evaluate_reports(topic, draft, fact, qa, completeness) == []


def test_short_script_out_of_range_blocks():
    topic, draft, fact, qa, completeness = fixtures()
    completeness["short_word_count"] = 80
    problems = PIPELINE.evaluate_reports(topic, draft, fact, qa, completeness)
    assert "SHORT_SCRIPT_WORD_COUNT_OUT_OF_RANGE" in problems


def test_completeness_report_missing_or_stale_version_blocks():
    topic, draft, fact, qa, completeness = fixtures()
    completeness["gate_version"] = "1.0"
    problems = PIPELINE.evaluate_reports(topic, draft, fact, qa, completeness)
    assert "SCRIPT_COMPLETENESS_VERSION_INVALID" in problems


def test_completeness_safety_flag_must_remain_false():
    topic, draft, fact, qa, completeness = fixtures()
    completeness["safety"]["public_upload_authorized"] = True
    problems = PIPELINE.evaluate_reports(topic, draft, fact, qa, completeness)
    assert "COMPLETENESS_SAFETY_LOCK_NOT_FALSE:public_upload_authorized" in problems
