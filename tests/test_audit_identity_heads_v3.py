from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from scripts import audit_identity_heads_v3 as audit
from scripts import identity_qa


class StageRegistryTests(unittest.TestCase):
    def test_build_stage_entries_preserves_bible_stage_order(self) -> None:
        bible = {
            "roles": {
                "zhu_yuanzhang": {
                    "display_name": "朱元璋",
                    "first_episode": 1,
                    "stages": {
                        "monk": {},
                        "rebel": {},
                        "emperor": {},
                        "elder": {},
                    },
                }
            }
        }

        entries = audit.build_stage_entries(bible)

        self.assertEqual(
            [entry.head_name for entry in entries],
            [
                "zhu_yuanzhang_monk",
                "zhu_yuanzhang_rebel",
                "zhu_yuanzhang_emperor",
                "zhu_yuanzhang_elder",
            ],
        )
        self.assertEqual(
            [entry.stage_id for entry in entries],
            ["monk", "rebel", "emperor", "elder"],
        )


class SimilarityClassificationTests(unittest.TestCase):
    def test_cross_role_gate_rejects_values_above_limit(self) -> None:
        pairs = audit.classify_cross_role_pairs(
            {
                ("a", "b"): 0.55,
                ("a", "c"): 0.5501,
            },
            role_by_head={
                "a": "role_a",
                "b": "role_b",
                "c": "role_c",
            },
            max_similarity=0.55,
        )

        self.assertEqual(pairs[0]["heads"], ["a", "c"])
        self.assertEqual(pairs[0]["status"], "rejected")
        self.assertEqual(pairs[1]["status"], "accepted")

    def test_same_role_stage_pairs_use_adjacent_and_distant_thresholds(self) -> None:
        entries = (
            audit.StageEntry("role", "朱元璋", 1, "young", "role_young", 0),
            audit.StageEntry("role", "朱元璋", 1, "prime", "role_prime", 1),
            audit.StageEntry("role", "朱元璋", 1, "elder", "role_elder", 2),
        )

        result = audit.classify_stage_pairs(
            {
                ("role_young", "role_prime"): 0.59,
                ("role_prime", "role_elder"): 0.61,
                ("role_young", "role_elder"): 0.49,
            },
            entries,
            adjacent_min=0.60,
            distant_min=0.50,
        )

        by_pair = {
            tuple(item["heads"]): item
            for item in result
        }
        self.assertEqual(
            by_pair[("role_young", "role_prime")]["status"],
            "review_required",
        )
        self.assertEqual(
            by_pair[("role_prime", "role_elder")]["status"],
            "accepted",
        )
        self.assertEqual(
            by_pair[("role_young", "role_elder")]["status"],
            "review_required",
        )
        self.assertEqual(
            by_pair[("role_young", "role_elder")]["stage_distance"],
            2,
        )


class StatusTests(unittest.TestCase):
    def test_cross_role_violation_hard_rejects_audit(self) -> None:
        status, issues = audit.classify_audit_status(
            missing_heads=[],
            detection_issues=[],
            cross_role_violations=[
                {
                    "heads": ["a", "b"],
                    "similarity": 0.61,
                    "status": "rejected",
                }
            ],
            stage_issues=[],
            reference_issues=[],
        )

        self.assertEqual(status, "rejected")
        self.assertEqual(issues[0]["code"], "cross_role_similarity")

    def test_clean_audit_is_accepted(self) -> None:
        status, issues = audit.classify_audit_status(
            missing_heads=[],
            detection_issues=[],
            cross_role_violations=[],
            stage_issues=[],
            reference_issues=[],
        )

        self.assertEqual(status, "accepted")
        self.assertEqual(issues, [])


class ReferenceRankingTests(unittest.TestCase):
    def test_target_reference_must_rank_first(self) -> None:
        accepted = audit.evaluate_reference_ranking(
            "yan_song",
            {"yan_song": 0.41, "zhang_cong": 0.35},
        )
        rejected = audit.evaluate_reference_ranking(
            "jiajing",
            {"yan_song": 0.46, "jiajing": 0.31},
        )

        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(rejected["status"], "review_required")
        self.assertEqual(rejected["best_reference"], "yan_song")
        self.assertAlmostEqual(rejected["margin"], -0.15)


class ExtractionTests(unittest.TestCase):
    def test_extract_measurement_uses_configured_detector_score(self) -> None:
        embedding = np.array([1.0, 0.0], dtype=np.float32)
        detection = identity_qa.FaceDetection(
            bbox=(1.0, 2.0, 31.0, 42.0),
            landmarks=(
                (10.0, 12.0),
                (20.0, 12.0),
                (15.0, 20.0),
                (11.0, 28.0),
                (21.0, 28.0),
            ),
            score=0.42,
        )
        source = Image.new("RGB", (64, 64), (0, 0, 0))
        with mock.patch.object(
            audit.identity_qa,
            "detect_faces",
            return_value=[detection],
        ) as detect_faces, mock.patch.object(
            audit.identity_qa,
            "align_face",
            return_value=source,
        ), mock.patch.object(
            audit.identity_qa,
            "_sface_embedding",
            return_value=embedding,
        ):
            actual_embedding, actual_metadata = audit._extract_measurement(
                source,
                model_dir=Path("models"),
                detector=mock.sentinel.detector,
                recognizer=mock.sentinel.recognizer,
                detector_score=0.35,
            )

        np.testing.assert_array_equal(actual_embedding, embedding)
        self.assertEqual(actual_metadata["face_count"], 1)
        self.assertEqual(actual_metadata["detection"]["score"], 0.42)
        self.assertEqual(detect_faces.call_args.kwargs["score_threshold"], 0.35)


class DetectionTests(unittest.TestCase):
    def test_primary_detection_prefers_largest_face(self) -> None:
        small = identity_qa.FaceDetection(
            bbox=(0.0, 0.0, 10.0, 10.0),
            landmarks=(),
            score=0.9,
        )
        large = identity_qa.FaceDetection(
            bbox=(0.0, 0.0, 20.0, 20.0),
            landmarks=(),
            score=0.4,
        )

        selected = audit.select_primary_detection([small, large])

        self.assertIs(selected, large)


if __name__ == "__main__":
    unittest.main()
