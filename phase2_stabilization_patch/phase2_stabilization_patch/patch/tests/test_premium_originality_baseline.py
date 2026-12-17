from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "production" / "premium_originality_gate_v1_3.py"
SPEC = importlib.util.spec_from_file_location("premium_originality_gate_v1_3_baseline_test", MODULE)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


def test_first_project_script_seeds_corpus_without_claiming_global_originality():
    result = GATE.classify_script_corpus([], [], 0.35, 0.65)
    assert result == "BASELINE_SEED_NO_PRIOR_TOPIC_SCRIPTS"


def test_reuse_similarity_still_holds():
    result = GATE.classify_script_corpus(
        [{"topic_id": "OTHER"}],
        [{"jaccard_similarity": 0.4, "sequence_similarity": 0.2}],
        0.35,
        0.65,
    )
    assert result == "HOLD_POSSIBLE_REUSE"


def test_clear_comparison_passes():
    result = GATE.classify_script_corpus(
        [{"topic_id": "OTHER"}],
        [{"jaccard_similarity": 0.1, "sequence_similarity": 0.2}],
        0.35,
        0.65,
    )
    assert result == "COMPARISON_CLEAR"
