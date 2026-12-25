import csv
import json
from pathlib import Path

from app.research_dashboard_v1 import build_research_status


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_root(tmp_path: Path) -> Path:
    folder = tmp_path / "data" / "research" / "youtube_universe_v33"
    folder.mkdir(parents=True)
    return tmp_path


def test_reconciles_independent_approval_stages(tmp_path):
    root = make_root(tmp_path)
    folder = root / "data" / "research" / "youtube_universe_v33"

    write_csv(folder / "latest_candidate_ranking_v33.csv", [
        {"video_id": "A1", "title": "Topic A", "ranking_status": "TOP",
         "relevance_score": "90", "content_quality_status": "NOT_EVALUATED"}
    ])
    write_csv(folder / "latest_human_review_audit_v33.csv", [
        {"video_id": "A1", "decision": "APPROVE"}
    ])
    write_csv(folder / "latest_research_workbench_queue_v33.csv", [
        {"video_id": "A1", "topic_decision": "APPROVE",
         "research_gate": "BLOCKED"}
    ])
    write_csv(folder / "research_review_decisions_v33.csv", [
        {"video_id": "A1", "research_decision": "APPROVE"}
    ])
    write_csv(folder / "latest_research_package_queue_v33.csv", [
        {"video_id": "A1", "package_status": "DRAFT"}
    ])
    write_csv(folder / "latest_final_audit_v33.csv", [
        {"video_id": "A1", "production_approval": "NO",
         "final_audit_status": "METADATA_AUDIT_ONLY"}
    ])

    result = build_research_status(root)
    item = result["reconciliation"][0]

    assert item["research_decision"] == "APPROVE"
    assert item["research_gate"] == "BLOCKED"
    assert item["production_approval"] == "NO"
    assert result["mode"] == "READ_ONLY"


def test_missing_evidence_is_not_recorded(tmp_path):
    root = make_root(tmp_path)
    folder = root / "data" / "research" / "youtube_universe_v33"
    write_csv(folder / "latest_candidate_ranking_v33.csv", [
        {"video_id": "A1", "title": "Topic A"}
    ])

    result = build_research_status(root)
    item = result["reconciliation"][0]

    assert item["human_decision"] == "NOT_RECORDED"
    assert item["research_gate"] == "NOT_RECORDED"
    assert item["production_approval"] == "NOT_RECORDED"
    assert "A1" in result["integrity"]["missing_linked_records"]["human_review"]


def test_duplicate_ids_are_not_joined_arbitrarily(tmp_path):
    root = make_root(tmp_path)
    folder = root / "data" / "research" / "youtube_universe_v33"
    write_csv(folder / "latest_candidate_ranking_v33.csv", [
        {"video_id": "A1", "title": "Topic A"}
    ])
    write_csv(folder / "latest_human_review_audit_v33.csv", [
        {"video_id": "A1", "decision": "APPROVE"},
        {"video_id": "A1", "decision": "REJECT"},
    ])

    result = build_research_status(root)

    assert result["reconciliation"][0]["human_decision"] == "NOT_RECORDED"
    assert result["integrity"]["duplicate_ids"]["human"] == ["A1"]


def test_orphan_research_decision_is_reported(tmp_path):
    root = make_root(tmp_path)
    folder = root / "data" / "research" / "youtube_universe_v33"
    write_csv(folder / "latest_candidate_ranking_v33.csv", [
        {"video_id": "A1", "title": "Topic A"}
    ])
    write_csv(folder / "research_review_decisions_v33.csv", [
        {"video_id": "ORPHAN", "research_decision": "APPROVE"}
    ])

    result = build_research_status(root)

    assert result["integrity"]["orphan_research_decision_ids"] == ["ORPHAN"]


def test_report_is_not_assumed_to_exist(tmp_path):
    root = make_root(tmp_path)
    result = build_research_status(root)

    assert result["report"]["generated_at"] == "UNKNOWN"
    assert result["sources"]["report"]["freshness"] == "MISSING"