from pathlib import Path

import pytest

from app.video_language import (
    LanguageProfileError,
    load_yaml,
    resolve_video_language,
    resolve_manifest_language,
)

ROOT = Path(__file__).resolve().parents[1]


def channel_config():
    return load_yaml(ROOT / "config" / "channel.yaml")


def test_channel_default_resolves_to_hinglish():
    result = resolve_video_language(channel_config())
    assert result["profile_id"] == "hinglish"
    assert result["script"] == "Roman"
    assert result["selection_source"] == "channel_default"


def test_explicit_video_profile_overrides_channel_default():
    result = resolve_video_language(
        channel_config(),
        requested_profile="en",
    )
    assert result["profile_id"] == "en"
    assert result["locale"] == "en-US"
    assert result["selection_source"] == "command_line"


def test_manifest_profile_overrides_channel_default():
    result = resolve_video_language(
        channel_config(),
        video_manifest={"language_profile_id": "hi"},
    )
    assert result["profile_id"] == "hi"
    assert result["script"] == "Devanagari"
    assert result["selection_source"] == "video_manifest"


def test_explicit_profile_overrides_manifest_profile():
    result = resolve_video_language(
        channel_config(),
        requested_profile="en",
        video_manifest={"language_profile_id": "hi"},
    )
    assert result["profile_id"] == "en"
    assert result["selection_source"] == "command_line"


def test_unknown_profile_is_rejected():
    with pytest.raises(LanguageProfileError, match="Unsupported language profile"):
        resolve_video_language(channel_config(), requested_profile="unknown")


def test_profiles_are_not_claimed_production_ready_yet():
    for profile_id in ("hi", "hinglish", "en"):
        result = resolve_video_language(
            channel_config(),
            requested_profile=profile_id,
        )
        assert result["production_ready"] is False
        assert result["production_status"] == "HOLD_PROFILE_VALIDATION_REQUIRED"

def test_legacy_en_us_manifest_resolves_exact_english_profile():
    result = resolve_manifest_language(
        channel_config(),
        {"language": "en-US"},
    )
    assert result["profile_id"] == "en"
    assert result["locale"] == "en-US"
    assert result["selection_source"] == "legacy_exact_locale"


def test_manifest_without_language_metadata_is_rejected():
    with pytest.raises(LanguageProfileError, match="no language_profile_id"):
        resolve_manifest_language(channel_config(), {})


def test_unknown_manifest_locale_is_rejected():
    with pytest.raises(LanguageProfileError, match="no unique exact profile"):
        resolve_manifest_language(
            channel_config(),
            {"language": "fr-FR"},
        )


def test_requested_profile_must_match_manifest_profile():
    manifest = {
        "language_profile_id": "hi",
        "language_code": "hi",
        "locale": "hi-IN",
        "script": "Devanagari",
    }
    with pytest.raises(LanguageProfileError, match="does not match"):
        resolve_manifest_language(
            channel_config(),
            manifest,
            requested_profile="en",
        )


def test_manifest_metadata_must_match_selected_profile():
    manifest = {
        "language_profile_id": "en",
        "language_code": "en",
        "locale": "en-US",
        "script": "Devanagari",
    }
    with pytest.raises(LanguageProfileError, match="script mismatch"):
        resolve_manifest_language(channel_config(), manifest)


def test_resolved_profiles_remain_held_until_production_validation():
    manifest = {
        "language_profile_id": "en",
        "language_code": "en",
        "locale": "en-US",
        "script": "Latin",
    }
    result = resolve_manifest_language(channel_config(), manifest)
    assert result["production_ready"] is False
    assert result["production_status"] == "HOLD_PROFILE_VALIDATION_REQUIRED"


def test_generate_audio_uses_explicit_voice_id(monkeypatch, tmp_path):
    import asyncio
    import sys
    from types import SimpleNamespace

    from production.automated_voiceover_engine_v1 import generate_audio

    captured = {}

    class FakeCommunicate:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def save(self, output_path):
            captured["output_path"] = output_path

    monkeypatch.setitem(
        sys.modules,
        "edge_tts",
        SimpleNamespace(Communicate=FakeCommunicate),
    )

    output = tmp_path / "voice.mp3"
    asyncio.run(
        generate_audio(
            "This is a test narration.",
            output,
            voice_id="hi-IN-MadhurNeural",
        )
    )

    assert captured["voice"] == "hi-IN-MadhurNeural"
    assert captured["text"] == "This is a test narration."


def test_unvalidated_language_profile_is_not_tts_ready():
    from production.automated_voiceover_engine_v1 import (
        is_language_profile_production_ready,
    )

    for profile_id in ("hi", "hinglish", "en"):
        profile = resolve_video_language(
            channel_config(),
            requested_profile=profile_id,
        )
        assert is_language_profile_production_ready(profile) is False


def test_only_explicit_boolean_true_marks_profile_tts_ready():
    from production.automated_voiceover_engine_v1 import (
        is_language_profile_production_ready,
    )

    assert is_language_profile_production_ready({"production_ready": True}) is True
    assert is_language_profile_production_ready({"production_ready": False}) is False
    assert is_language_profile_production_ready({"production_ready": 1}) is False
    assert is_language_profile_production_ready({}) is False


def test_voiceover_readiness_gate_precedes_edge_tts_import():
    source = (
        ROOT / "production" / "automated_voiceover_engine_v1.py"
    ).read_text(encoding="utf-8")

    gate = "if not is_language_profile_production_ready(language_profile):"
    external_import = "import edge_tts  # noqa: F401"

    assert gate in source
    assert external_import in source
    assert source.index(gate) < source.index(external_import)


def test_phase2_voiceover_command_forwards_selected_language_profile():
    from production.phase2_pipeline_v1 import build_voiceover_command

    command = build_voiceover_command(
        "python-test",
        "TEST_TOPIC",
        "hinglish",
    )

    assert command[-2:] == ["--video-language-profile", "hinglish"]
    assert "--execute-edge-tts" in command


def test_phase2_voiceover_command_omits_optional_profile_when_unselected():
    from production.phase2_pipeline_v1 import build_voiceover_command

    command = build_voiceover_command("python-test", "TEST_TOPIC")

    assert "--video-language-profile" not in command
    assert "--execute-edge-tts" in command
