from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import audit_review_candidate_quality as quality


GOOD_STYLE = {
    "width": 1792,
    "height": 1024,
    "flat_ratio": 0.78,
    "edge_density": 0.052,
    "palette_80": 6,
}


class CandidateQualityTests(unittest.TestCase):
    def test_scores_identity_style_and_face_with_transparent_components(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.93,
            face_area=18_000,
            identity_similarity=0.64,
            identity_reference="reference.png",
            style_metrics=GOOD_STYLE,
        )

        self.assertEqual(result["grade"], "excellent")
        self.assertEqual(result["score_basis"], "identity_style_face")
        self.assertGreaterEqual(result["components"]["identity"], 75)
        self.assertGreaterEqual(result["components"]["style"], 75)
        self.assertGreaterEqual(result["components"]["face"], 75)
        self.assertEqual(result["hard_failures"], [])

    def test_marks_clear_face_identity_and_style_failures_for_pruning(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=2,
            detection_score=0.62,
            face_area=1_200,
            identity_similarity=0.08,
            identity_reference="reference.png",
            style_metrics={
                **GOOD_STYLE,
                "flat_ratio": 0.31,
                "edge_density": 0.19,
                "palette_80": 42,
            },
        )

        self.assertEqual(result["grade"], "reject")
        self.assertEqual(
            set(result["hard_failures"]),
            {
                "face_count_not_one",
                "face_area_below_floor",
                "identity_below_positive_floor",
                "flat_ratio_below_positive_floor",
                "edge_density_above_positive_ceiling",
                "palette_80_above_positive_ceiling",
            },
        )

    def test_uses_style_and_face_basis_when_no_identity_face_exists(self) -> None:
        result = quality._quality_payload(
            kind="head",
            face_count=1,
            detection_score=0.88,
            face_area=14_000,
            identity_similarity=None,
            identity_reference="",
            style_metrics=GOOD_STYLE,
        )

        self.assertEqual(result["score_basis"], "style_face")
        self.assertIsNone(result["components"]["identity"])
        self.assertGreater(result["score"], 70)

    def test_uses_vertical_figure_profile_without_head_size_rejection(self) -> None:
        result = quality._quality_payload(
            kind="figure",
            face_count=1,
            detection_score=0.90,
            face_area=900,
            identity_similarity=0.55,
            identity_reference="head-master.png",
            style_metrics={
                "width": 736,
                "height": 1312,
                "flat_ratio": 0.61,
                "edge_density": 0.069,
                "palette_80": 12,
            },
        )

        self.assertEqual(result["kind"], "figure")
        self.assertNotIn("image_size_not_1792x1024", result["hard_failures"])
        self.assertNotIn("face_area_below_floor", result["hard_failures"])

    def test_finalized_and_formal_paths_are_protected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "review/head_review/state").mkdir(parents=True)
            (root / "character_refs").mkdir(parents=True)
            (root / "review/head_review/state/finalizations.json").write_text(
                json.dumps(
                    {
                        "assets": {
                            "asset": {
                                "source_path": "candidate/kept.png",
                                "sha256": "abc",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            (root / "character_refs/_release_approvals.json").write_text(
                json.dumps(
                    {
                        "approvals": [
                            {
                                "path": "assets/character_heads/final.png",
                                "sha256": "def",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            paths, hashes = quality._protected_assets(root)

        self.assertTrue(
            quality._is_protected(
                {"relative_path": "candidate/kept.png", "sha256": "abc"},
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )
        self.assertTrue(
            quality._is_protected(
                {
                    "relative_path": "assets/character_heads/final.png",
                    "sha256": "def",
                },
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )
        self.assertFalse(
            quality._is_protected(
                {
                    "relative_path": "candidate/rejected.png",
                    "sha256": "ghi",
                },
                protected_paths=paths,
                protected_hashes=hashes,
            )
        )


if __name__ == "__main__":
    unittest.main()
