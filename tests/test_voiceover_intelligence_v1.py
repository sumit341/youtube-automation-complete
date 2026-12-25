from app.voiceover_intelligence_v1 import build_voiceover_status

def test_empty_project_has_no_fabricated_voice_success(tmp_path):
    result = build_voiceover_status(tmp_path)
    assert result["audio_count"] == 0
    assert result["report_count"] == 0
    assert result["mode"] == "READ_ONLY"

def test_audio_without_report_remains_unknown(tmp_path):
    folder = tmp_path / "production" / "runs" / "run-a"
    folder.mkdir(parents=True)
    (folder / "voiceover.mp3").write_bytes(b"audio")

    result = build_voiceover_status(tmp_path)
    item = result["audio"][0]
    assert item["run_id"] == "run-a"
    assert item["evidence_status"] == "NOT_LINKED"
    assert item["voice_stage_status"] == "UNKNOWN"

def test_audio_links_to_matching_voice_report(tmp_path):
    folder = tmp_path / "production" / "runs" / "run-a"
    folder.mkdir(parents=True)
    (folder / "voiceover.wav").write_bytes(b"audio")
    (folder / "voice_report.json").write_text(
        '{"status":"PASS"}', encoding="utf-8"
    )

    result = build_voiceover_status(tmp_path)
    item = result["audio"][0]
    assert item["report_count"] == 1
    assert item["voice_stage_status"] == "PASS"

def test_multiple_reports_are_not_arbitrarily_selected(tmp_path):
    folder = tmp_path / "production" / "runs" / "run-a"
    folder.mkdir(parents=True)
    (folder / "voiceover.wav").write_bytes(b"audio")
    (folder / "voice_report_a.json").write_text(
        '{"status":"PASS"}', encoding="utf-8"
    )
    (folder / "voice_report_b.json").write_text(
        '{"status":"FAIL"}', encoding="utf-8"
    )

    result = build_voiceover_status(tmp_path)
    assert result["audio"][0]["voice_stage_status"] == "AMBIGUOUS"

def test_unreadable_json_does_not_become_pass(tmp_path):
    folder = tmp_path / "production" / "runs" / "run-a"
    folder.mkdir(parents=True)
    (folder / "voice_report.json").write_text("{invalid", encoding="utf-8")

    result = build_voiceover_status(tmp_path)
    assert result["reports"][0]["readability"] == "UNREADABLE"
    assert result["reports"][0]["status"] == "UNKNOWN"
