import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "production" / "script_completeness_gate_v1.py"
SPEC = importlib.util.spec_from_file_location("script_completeness_gate_v1", MODULE)
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)


class TestScriptCompletenessGate(unittest.TestCase):

    def test_ignores_headings_and_claim_mapping(self):
        text = "# HOOK\nHello world.\n\nClaim mapping: C01\n"
        self.assertEqual(GATE.count_narration(text), 2)

    def test_295_words_fails_minimum(self):
        words = GATE.count_narration(" ".join(["word"] * 295))
        self.assertEqual(words, 295)
        self.assertFalse(900 <= words <= 1200)

    def test_1000_words_passes(self):
        words = GATE.count_narration(" ".join(["word"] * 1000))
        self.assertTrue(900 <= words <= 1200)

    def test_1300_words_fails_maximum(self):
        words = GATE.count_narration(" ".join(["word"] * 1300))
        self.assertFalse(900 <= words <= 1200)

    def test_short_form_95_words_passes(self):
        words = GATE.count_narration(" ".join(["word"] * 95))
        self.assertTrue(85 <= words <= 110)

    def test_short_form_80_words_fails(self):
        words = GATE.count_narration(" ".join(["word"] * 80))
        self.assertFalse(85 <= words <= 110)

    def test_manifest_path_escape_is_rejected(self):
        with self.assertRaises(ValueError):
            GATE.safe_script_path(Path("C:/draft"), "../outside.md")


if __name__ == "__main__":
    unittest.main(verbosity=2)
