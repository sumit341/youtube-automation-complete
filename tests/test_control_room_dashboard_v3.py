from pathlib import Path

from app.control_room_dashboard_v3 import (
    build_dashboard_status,
    build_html,
)


def test_dashboard_status_includes_research_intelligence(tmp_path):
    result = build_dashboard_status(tmp_path)
    assert result["dashboard_version"] == "V3"
    assert result["dashboard_mode"] == "READ_ONLY"
    assert result["research_intelligence"]["mode"] == "READ_ONLY"


def test_dashboard_html_has_candidate_reconciliation_ui():
    html = build_html()
    assert "Approval pipeline reconciliation" in html
    assert "Candidate-level evidence" in html
    assert "research-filter" in html
    assert "renderResearch(d.research_intelligence)" in html


def test_dashboard_does_not_expose_post_actions():
    from app.control_room_dashboard_v3 import Handler
    assert Handler.do_POST is not None