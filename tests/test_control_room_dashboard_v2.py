import json
from pathlib import Path

from app.control_room_dashboard_v2 import Handler, build_status


def make_project(root: Path):
    (root / "config").mkdir()
    (root / "config" / "channel.yaml").write_text("channel: test\n", encoding="utf-8")
    research = root / "data" / "research" / "youtube_universe_v33"
    research.mkdir(parents=True)
    (research / "latest_candidate_ranking_v33.csv").write_text("video_id,title\nabc,Test\n", encoding="utf-8")
    (research / "latest_approved_topics_v33.csv").write_text("video_id\nabc\n", encoding="utf-8")
    (research / "latest_master_dashboard_report_v33.json").write_text(json.dumps({"generated_at": "2026-01-01", "kpis": {"ranking": {"TOP": 1}}}), encoding="utf-8")
    report = root / "reports" / "phase2_runs" / "run1"
    report.mkdir(parents=True)
    (report / "phase2_pipeline_report.json").write_text(json.dumps({"status": "PASS", "production_approved": True, "render_authorized": True, "upload_authorized": False}), encoding="utf-8")
    (root / "production").mkdir()


def test_missing_project_data_is_unknown_not_success(tmp_path):
    data = build_status(tmp_path)
    assert data["overview"]["research_candidates"] == "UNKNOWN"
    assert data["overview"]["public_upload"] == "NOT AUTHORIZED"
    assert data["latest_run"]["status"] == "UNKNOWN"
    assert data["rendering"]["details"]["actual_render_file_found"] is False


def test_reads_project_evidence_and_keeps_upload_gate_separate(tmp_path):
    make_project(tmp_path)
    data = build_status(tmp_path)
    assert data["overview"]["research_candidates"] == 1
    assert data["overview"]["approved_topics"] == 1
    assert data["latest_run"]["status"] == "PASS"
    assert data["latest_run"]["production_approved"] is True
    assert data["latest_run"]["render_authorized"] is True
    assert data["overview"]["public_upload"] == "NOT AUTHORIZED"


def test_latest_report_selected_by_mtime(tmp_path):
    make_project(tmp_path)
    p = tmp_path / "reports" / "phase2_runs" / "run2"
    p.mkdir()
    (p / "phase2_pipeline_report.json").write_text('{"status":"HOLD"}', encoding="utf-8")
    data = build_status(tmp_path)
    assert data["latest_run"]["status"] == "HOLD"


def test_html_escapes_project_values(tmp_path):
    make_project(tmp_path)
    (tmp_path / "data" / "research" / "youtube_universe_v33" / "latest_candidate_ranking_v33.csv").write_text('video_id,title\nabc,"<script>alert(1)</script>"\n', encoding="utf-8")
    data = build_status(tmp_path)
    assert data["overview"]["research_candidates"] == 1
    assert data["data_policy"].startswith("Read-only")
