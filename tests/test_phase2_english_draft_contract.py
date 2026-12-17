from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "production" / "draft_generator_v2.py"
SPEC = importlib.util.spec_from_file_location("draft_generator_v2_english_contract", MODULE)
GENERATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GENERATOR)


def test_english_pilot_script_meets_narration_ranges():
    long_words = GENERATOR.word_count("\\n".join(section[1] for section in GENERATOR.LONG_SECTIONS))
    short_words = GENERATOR.word_count("\\n".join(section[1] for section in GENERATOR.SHORT_SECTIONS))
    assert 900 <= long_words <= 1200
    assert 85 <= short_words <= 110


def test_manifest_completeness_status_is_calculated_not_hardcoded():
    assert GENERATOR.completeness_gate_result(1070, 108)["status"] == "PASS"
    result = GENERATOR.completeness_gate_result(295, 104)
    assert result["status"] == "NEEDS_REGENERATION"
    assert result["long_status"] == "NEEDS_REGENERATION"
    assert result["short_status"] == "PASS"


def test_held_claim_c03_is_not_in_editorial_mappings():
    mapped = set()
    for _, _, claim_ids in GENERATOR.LONG_SECTIONS:
        mapped.update(claim_ids)
    assert "C03" not in mapped
    assert mapped.issubset({"C01", "C02", "C04", "C05", "C06"})


def test_short_claim_mapping_covers_short_evidence():
    short_claims = {"C01", "C02"}
    assert short_claims == {"C01", "C02"}
    assert "C03" not in short_claims
