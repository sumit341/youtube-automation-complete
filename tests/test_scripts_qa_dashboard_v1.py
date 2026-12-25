from pathlib import Path

from app.scripts_qa_dashboard_v1 import build_scripts_qa_status
from app.control_room_dashboard_v4 import build_v4_status, build_html


def test_empty_project_reports_unknown_without_fabricating_pass(tmp_path):
    result = build_scripts_qa_status(tmp_path)
    assert result["script_count"] == 0
    assert result["qa_report_count"] == 0
    assert result["scripts_with_linked_qa"] == 0
    assert result["mode"] == "READ_ONLY"


def test_script_without_matching_qa_is_unknown(tmp_path):
    script = tmp_path / "production" / "runs" / "run-a" / "draft_script.txt"
    script.parent.mkdir(parents=True)
    script.write_text("Example script", encoding="utf-8")

    result = build_scripts_qa_status(tmp_path)
    record = result["scripts"][0]

    assert record["run_id"] == "run-a"
    assert record["qa_evidence"] == "NOT_LINKED"
    assert record["script_gate"] == "UNKNOWN"
    assert record["fact_check_gate"] == "UNKNOWN"


def test_matching_qa_report_is_linked_and_status_extracted(tmp_path):
    run = tmp_path / "production" / "runs" / "run-a"
    run.mkdir(parents=True)
    (run / "draft_script.txt").write_text("Script body", encoding="utf-8")
    (run / "script_qa_report.json").write_text(
        '{"status":"PASS","script_qa_gate":"PASS","fact_check_status":"BLOCKED"}',
        encoding="utf-8"
    )

    result = build_scripts_qa_status(tmp_path)
    record = result["scripts"][0]

    assert record["qa_reports_linked"] == 1
    assert record["script_gate"] == "PASS"
    assert record["fact_check_gate"] == "BLOCKED"


def test_v4_includes_scripts_intelligence_and_ui(tmp_path):
    result = build_v4_status(tmp_path)
    html = build_html()

    assert result["dashboard_version"] == "V4"
    assert "scripts_intelligence" in result
    assert "Script inventory" in html
    assert "QA and fact-check reports" in html
    assert "renderScripts(d.scripts_intelligence)" in html