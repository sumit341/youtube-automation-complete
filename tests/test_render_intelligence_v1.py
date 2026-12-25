
from app.render_intelligence_v1 import _fps, _authorization

def test_fps_fraction():
    assert _fps("30/1") == 30.0

def test_fps_invalid():
    assert _fps("0/0") is None
    assert _fps("invalid") is None

def test_authorization_unknown_when_no_evidence(tmp_path):
    media = tmp_path / "video.mp4"
    media.touch()
    assert _authorization(media, "render_authorized") == "UNKNOWN"
    assert _authorization(media, "upload_authorized") == "UNKNOWN"

def test_authorization_explicit_false(tmp_path):
    folder = tmp_path / "draft"
    folder.mkdir()
    (folder / "render_report.json").write_text(
        '{"render_authorized": false, "upload_authorized": false}',
        encoding="utf-8"
    )
    media = folder / "video.mp4"
    media.touch()
    assert _authorization(media, "render_authorized") == "FALSE"
    assert _authorization(media, "upload_authorized") == "FALSE"
