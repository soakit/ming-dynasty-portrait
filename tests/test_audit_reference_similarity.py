from __future__ import annotations

import unittest

from scripts import audit_reference_similarity as module


class ReferenceSimilarityTests(unittest.TestCase):
    def test_low_similarity_and_non_single_face_are_quarantined(self) -> None:
        self.assertEqual(
            module.classify_candidate(0.61, 1, threshold=0.65),
            ["identity_similarity_below_threshold"],
        )
        self.assertEqual(
            module.classify_candidate(0.91, 2, threshold=0.65),
            ["face_count_2"],
        )

    def test_single_matching_face_is_accepted(self) -> None:
        self.assertEqual(module.classify_candidate(0.81, 1, threshold=0.65), [])


if __name__ == "__main__":
    unittest.main()
